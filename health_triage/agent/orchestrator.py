from __future__ import annotations

import json
from typing import Any

from health_triage.agent.prompts import REPLY_GUIDANCE, SYSTEM_TRIAGE
from health_triage.agent.session_store import get_session_store
from health_triage.agent.state import ConversationState
from health_triage.llm.client import ExtractionResult, get_llm_client
from health_triage.models import (
    AnalyzeSymptomsRequest,
    EvaluateRiskRequest,
    TriageTurnResponse,
    UserContext,
)
from health_triage.safety import block_diagnosis_language, with_disclaimer
from health_triage.tools.risk_evaluator import evaluate_risk
from health_triage.tools.symptom_checker import analyze_symptoms


def get_or_create_state(session_id: str) -> ConversationState:
    return get_session_store().get_or_create(session_id)


def _prior_summary(state: ConversationState) -> str:
    parts = [
        f"Known symptoms: {state.symptoms}",
        f"Duration: {state.duration}",
        f"Shortness of breath: {state.has_shortness_of_breath}",
        f"Severity note: {state.severity_note}",
    ]
    return "\n".join(parts)


def _merge_extraction(state: ConversationState, ex: ExtractionResult) -> None:
    if ex.symptoms:
        state.merge_symptoms(ex.symptoms)
    if ex.duration:
        state.duration = ex.duration
    if ex.severity_note:
        state.severity_note = ex.severity_note
    if ex.has_shortness_of_breath is not None:
        state.has_shortness_of_breath = ex.has_shortness_of_breath


def _needs_critical_followup(state: ConversationState) -> str | None:
    blob = " ".join(s.lower() for s in state.symptoms)
    if state.last_risk and state.last_risk.risk_level == "emergency":
        return None
    if "chest pain" in blob and state.has_shortness_of_breath is None:
        return "Do you have shortness of breath or difficulty breathing?"
    if not state.duration and any(
        k in blob for k in ("chest", "breath", "dizzy", "faint", "severe", "sudden")
    ):
        return "How long has this been going on, and did it start suddenly or gradually?"
    return None


def _template_guidance(risk_text: str, analysis: str) -> str:
    return (
        f"Based on what you shared, the triage rules flag this as: {risk_text}.\n\n"
        f"Symptom pattern notes (not a diagnosis): {analysis}\n\n"
        "If anything feels rapidly worse, new, or unlike anything you've had before, seek in-person care."
    )


def run_turn(
    session_id: str,
    message: str,
    user_context: UserContext | None = None,
) -> TriageTurnResponse:
    store = get_session_store()
    state = store.get_or_create(session_id)
    llm = get_llm_client()

    try:
        ex = llm.extract(message, prior_summary=_prior_summary(state))
        _merge_extraction(state, ex)

        if not state.symptoms:
            reply = with_disclaimer(
                block_diagnosis_language(
                    "I could not identify specific symptoms yet. "
                    "Briefly list what you feel (for example: chest pain, dizziness, nausea), "
                    "and whether anything started suddenly."
                )
            )
            return TriageTurnResponse(
                reply=reply,
                structured={"symptoms": [], "note": "no_symptoms_extracted"},
                state_snapshot=state.model_dump(),
            )

        risk = evaluate_risk(
            EvaluateRiskRequest(
                symptoms=state.symptoms,
                duration=state.duration,
                severity_user_reported=state.severity_note,
                has_shortness_of_breath=state.has_shortness_of_breath,
            )
        )
        state.last_risk = risk

        structured: dict[str, Any] = {
            "symptoms": list(state.symptoms),
            "risk": risk.model_dump(),
            "user_context": user_context.model_dump() if user_context else None,
        }

        if risk.risk_level == "emergency":
            reply = (
                "🚨 Seek immediate medical attention — if you could be having a life-threatening problem, "
                "call emergency services or go to the nearest emergency department now.\n\n"
                f"Triage routing note: {risk.action}"
            )
            reply = with_disclaimer(block_diagnosis_language(reply))
            return TriageTurnResponse(
                reply=reply,
                structured=structured,
                state_snapshot=state.model_dump(),
            )

        follow = _needs_critical_followup(state)
        if follow:
            state.pending_followup = follow
            q = follow
            if llm.enabled:
                q = llm.compose_reply(
                    SYSTEM_TRIAGE,
                    f"Ask exactly ONE follow-up question. Question intent: {follow}\n"
                    f"User said: {message}\n"
                    "Do not diagnose.",
                )
            reply = with_disclaimer(block_diagnosis_language(q))
            return TriageTurnResponse(
                reply=reply,
                structured={**structured, "follow_up_needed": True},
                state_snapshot=state.model_dump(),
            )

        sc = analyze_symptoms(AnalyzeSymptomsRequest(symptoms=state.symptoms or ["unspecified symptoms"]))
        structured["symptom_analysis"] = sc.model_dump()

        ctx_extra = ""
        if user_context:
            ctx_extra = json.dumps(user_context.model_dump(), ensure_ascii=False)

        if llm.enabled:
            payload = {
                "risk": risk.model_dump(),
                "symptom_analysis": sc.model_dump(),
                "user_context": ctx_extra,
            }
            reply = llm.compose_reply(
                SYSTEM_TRIAGE,
                REPLY_GUIDANCE + json.dumps(payload, ensure_ascii=False),
            )
        else:
            reply = _template_guidance(
                f"{risk.risk_level} — {risk.action}",
                ", ".join(sc.possible_conditions),
            )

        reply = with_disclaimer(block_diagnosis_language(reply))
        return TriageTurnResponse(
            reply=reply,
            structured=structured,
            state_snapshot=state.model_dump(),
        )
    finally:
        store.save(state)
