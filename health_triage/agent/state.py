from __future__ import annotations

from pydantic import BaseModel, Field

from health_triage.models import EvaluateRiskResponse


class ConversationState(BaseModel):
    session_id: str
    symptoms: list[str] = Field(default_factory=list)
    duration: str | None = None
    severity_note: str | None = None
    has_shortness_of_breath: bool | None = None
    last_risk: EvaluateRiskResponse | None = None
    pending_followup: str | None = None

    def merge_symptoms(self, new: list[str]) -> None:
        seen = {s.strip().lower(): s for s in self.symptoms}
        for s in new:
            key = s.strip().lower()
            if key and key not in seen:
                seen[key] = s.strip()
        self.symptoms = list(seen.values())
