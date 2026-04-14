"""
Rule-based risk triage. Replace or augment with ML later.
Does not diagnose — only coarse routing for urgency.
"""

from __future__ import annotations

import re
from typing import Iterable

from health_triage.models import EvaluateRiskRequest, EvaluateRiskResponse, RiskLevel


def _norm(s: str) -> str:
    return re.sub(r"\s+", " ", s.strip().lower())


def _symptom_text(symptoms: Iterable[str]) -> str:
    return " ".join(_norm(s) for s in symptoms)


# High-acuity keywords (non-exhaustive demo rules)
_EMERGENCY_ANY = (
    "crushing chest",
    "crushing chest pain",
    "can't breathe",
    "cannot breathe",
    "gasping",
    "unresponsive",
    "lost consciousness",
    "passed out",
    "fainting",
    "stroke",
    "face drooping",
    "slurred speech",
    "severe bleeding",
    "coughing blood",
    "suicidal",
    "kill myself",
)

_EMERGENCY_COMBOS = (
    ("chest pain", "shortness of breath"),
    ("chest pain", "sob"),
    ("chest pain", "can't breathe"),
    ("chest pain", "difficulty breathing"),
    ("chest pain", "dizzy"),
    ("chest pain", "dizziness"),
)


def _has_combo(text: str, a: str, b: str) -> bool:
    return a in text and b in text


def evaluate_risk(req: EvaluateRiskRequest) -> EvaluateRiskResponse:
    blob = _symptom_text(req.symptoms)
    if req.duration:
        blob += " " + _norm(req.duration)
    if req.severity_user_reported:
        blob += " " + _norm(req.severity_user_reported)

    for phrase in _EMERGENCY_ANY:
        if phrase in blob:
            return EvaluateRiskResponse(
                risk_level="emergency",
                action="Seek immediate in-person emergency care or call emergency services now.",
                rationale=f"Matched high-acuity pattern: {phrase!r}",
            )

    for a, b in _EMERGENCY_COMBOS:
        if _has_combo(blob, a, b):
            return EvaluateRiskResponse(
                risk_level="emergency",
                action="Seek immediate in-person emergency care or call emergency services now.",
                rationale=f"Matched combination: {a!r} + {b!r}",
            )

    if "chest pain" in blob:
        return EvaluateRiskResponse(
            risk_level="high",
            action="Seek urgent same-day medical evaluation (urgent care or emergency department).",
            rationale="Chest pain requires prompt clinician assessment.",
        )

    if req.has_shortness_of_breath is True and ("chest" in blob or "breath" in blob):
        return EvaluateRiskResponse(
            risk_level="high",
            action="Seek urgent medical evaluation today.",
            rationale="Shortness of breath with cardiopulmonary symptoms.",
        )

    severe = ("severe", "worst", "sudden", "thunderclap")
    if any(x in blob for x in severe) and any(
        x in blob for x in ("headache", "head pain", "abdomen", "abdominal")
    ):
        return EvaluateRiskResponse(
            risk_level="high",
            action="Seek urgent medical evaluation today.",
            rationale="Severe or sudden symptom pattern.",
        )

    if any(x in blob for x in ("dizzy", "dizziness", "nausea", "vomit")):
        return EvaluateRiskResponse(
            risk_level="moderate",
            action="Consider prompt clinician contact if symptoms worsen or new red flags appear.",
            rationale="Moderate acuity symptom cluster.",
        )

    return EvaluateRiskResponse(
        risk_level="low",
        action="Self-care and routine follow-up may be reasonable; contact a clinician if uncertain.",
        rationale="No emergency patterns matched in rule set.",
    )
