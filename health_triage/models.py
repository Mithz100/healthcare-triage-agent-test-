from typing import Literal

from pydantic import BaseModel, Field

RiskLevel = Literal["low", "moderate", "high", "emergency"]


class AnalyzeSymptomsRequest(BaseModel):
    symptoms: list[str] = Field(..., min_length=1)


class AnalyzeSymptomsResponse(BaseModel):
    possible_conditions: list[str] = Field(
        ...,
        description="Broad categories to discuss with a clinician — not a diagnosis.",
    )
    severity: Literal["low", "moderate", "high"]


class EvaluateRiskRequest(BaseModel):
    symptoms: list[str] = Field(default_factory=list)
    duration: str | None = None
    severity_user_reported: str | None = None
    has_shortness_of_breath: bool | None = None


class EvaluateRiskResponse(BaseModel):
    risk_level: RiskLevel
    action: str
    rationale: str | None = None


class UserContext(BaseModel):
    age: int | None = None
    medical_history_notes: str | None = None
    allergies: list[str] = Field(default_factory=list)


class TriageTurnRequest(BaseModel):
    session_id: str
    message: str
    user_context: UserContext | None = None


class TriageTurnResponse(BaseModel):
    reply: str
    structured: dict
    state_snapshot: dict
