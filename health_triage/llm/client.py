from __future__ import annotations

import json
import re
from functools import lru_cache
from typing import Any

from pydantic import BaseModel, Field

from health_triage.config import get_settings
from health_triage.llm import bedrock as bedrock_llm


class ExtractionResult(BaseModel):
    symptoms: list[str] = Field(default_factory=list)
    duration: str | None = None
    has_shortness_of_breath: bool | None = None
    severity_note: str | None = None
    answered_followup: str | None = None


class LlmClient:
    def __init__(
        self,
        *,
        provider: str,
        api_key: str | None,
        model: str,
        bedrock_model_id: str,
        aws_region: str | None,
    ) -> None:
        self._provider = provider
        self._api_key = api_key
        self._model = model
        self._bedrock_model_id = bedrock_model_id
        self._aws_region = aws_region

    @property
    def enabled(self) -> bool:
        if self._provider == "anthropic":
            return bool(self._api_key)
        if self._provider == "bedrock":
            return True
        return False

    def extract(self, user_message: str, prior_summary: str | None) -> ExtractionResult:
        if self.enabled and self._provider == "anthropic":
            return self._extract_anthropic(user_message, prior_summary)
        if self.enabled and self._provider == "bedrock":
            return self._extract_bedrock(user_message, prior_summary)
        return _heuristic_extract(user_message)

    def compose_reply(self, system: str, user_prompt: str) -> str:
        if self.enabled and self._provider == "anthropic":
            return self._complete_anthropic(system, user_prompt)
        if self.enabled and self._provider == "bedrock":
            return self._complete_bedrock(system, user_prompt)
        return user_prompt.strip()

    def _extract_anthropic(self, user_message: str, prior_summary: str | None) -> ExtractionResult:
        from anthropic import Anthropic

        from health_triage.agent.prompts import EXTRACT_JSON_INSTRUCTION, SYSTEM_TRIAGE

        client = Anthropic(api_key=self._api_key)
        ctx = f"Prior conversation summary:\n{prior_summary}\n\n" if prior_summary else ""
        text = client.messages.create(
            model=self._model,
            max_tokens=1024,
            system=f"{SYSTEM_TRIAGE}\n\n{EXTRACT_JSON_INSTRUCTION}",
            messages=[{"role": "user", "content": f"{ctx}User message:\n{user_message}"}],
        )
        raw = "".join(b.text for b in text.content if b.type == "text")
        data = _parse_json_loose(raw)
        return ExtractionResult.model_validate(data)

    def _complete_anthropic(self, system: str, user_prompt: str) -> str:
        from anthropic import Anthropic

        client = Anthropic(api_key=self._api_key)
        text = client.messages.create(
            model=self._model,
            max_tokens=1200,
            system=system,
            messages=[{"role": "user", "content": user_prompt}],
        )
        return "".join(b.text for b in text.content if b.type == "text").strip()

    def _extract_bedrock(self, user_message: str, prior_summary: str | None) -> ExtractionResult:
        from health_triage.agent.prompts import EXTRACT_JSON_INSTRUCTION, SYSTEM_TRIAGE

        ctx = f"Prior conversation summary:\n{prior_summary}\n\n" if prior_summary else ""
        raw = bedrock_llm.converse_text(
            model_id=self._bedrock_model_id,
            region=self._aws_region,
            system_text=f"{SYSTEM_TRIAGE}\n\n{EXTRACT_JSON_INSTRUCTION}",
            user_text=f"{ctx}User message:\n{user_message}",
            max_tokens=1024,
        )
        data = _parse_json_loose(raw)
        return ExtractionResult.model_validate(data)

    def _complete_bedrock(self, system: str, user_prompt: str) -> str:
        return bedrock_llm.converse_text(
            model_id=self._bedrock_model_id,
            region=self._aws_region,
            system_text=system,
            user_text=user_prompt,
            max_tokens=1200,
        )


def _parse_json_loose(raw: str) -> dict[str, Any]:
    raw = raw.strip()
    if raw.startswith("```"):
        raw = re.sub(r"^```[a-zA-Z]*\n?", "", raw)
        raw = re.sub(r"\n?```$", "", raw)
    return json.loads(raw)


def _heuristic_extract(message: str) -> ExtractionResult:
    m = message.lower()
    symptoms: list[str] = []

    phrase_map = [
        ("chest pain", "chest pain"),
        ("shortness of breath", "shortness of breath"),
        ("can't breathe", "shortness of breath"),
        ("cannot breathe", "shortness of breath"),
        ("difficulty breathing", "shortness of breath"),
        ("dizzy", "dizziness"),
        ("dizziness", "dizziness"),
        ("nausea", "nausea"),
        ("nauseous", "nausea"),
        ("headache", "headache"),
        ("fever", "fever"),
        ("abdominal pain", "abdominal pain"),
        ("stomach pain", "abdominal pain"),
    ]
    for needle, canonical in phrase_map:
        if needle in m:
            symptoms.append(canonical)

    if not symptoms:
        parts = re.split(r",|\.|;|\band\b", message)
        for p in parts:
            p = p.strip()
            if len(p) > 2:
                symptoms.append(p[:80])
    seen: dict[str, str] = {}
    for s in symptoms:
        seen.setdefault(s.lower(), s)
    symptoms = list(seen.values())[:12]

    sob: bool | None = None
    if any(x in m for x in ("shortness of breath", "can't breathe", "cannot breathe", "difficulty breathing")):
        sob = True
    elif "no trouble breathing" in m or "no shortness of breath" in m:
        sob = False

    duration: str | None = None
    dm = re.search(
        r"(for|since)\s+([^\.]+?)(\.|$)",
        message,
        flags=re.IGNORECASE,
    )
    if dm:
        duration = dm.group(2).strip()[:120]
    dm2 = re.search(r"\b(\d+\s*(?:minute|minutes|hour|hours|day|days|week|weeks))\b", m)
    if dm2:
        duration = (duration + "; " if duration else "") + dm2.group(1)

    sev: str | None = None
    if any(w in m for w in ("severe", "worst", "mild", "moderate")):
        sev = next(w for w in ("severe", "worst", "mild", "moderate") if w in m)

    return ExtractionResult(
        symptoms=symptoms,
        duration=duration,
        has_shortness_of_breath=sob,
        severity_note=sev,
    )


@lru_cache
def get_llm_client() -> LlmClient:
    s = get_settings()
    bid = s.bedrock_model_id or "us.anthropic.claude-sonnet-4-5-20250929-v1:0"
    return LlmClient(
        provider=s.llm_provider,
        api_key=s.anthropic_api_key,
        model=s.llm_model,
        bedrock_model_id=bid,
        aws_region=s.aws_region,
    )
