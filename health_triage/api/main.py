from __future__ import annotations

from fastapi import FastAPI

from health_triage import __version__
from health_triage.models import (
    AnalyzeSymptomsRequest,
    AnalyzeSymptomsResponse,
    EvaluateRiskRequest,
    EvaluateRiskResponse,
    TriageTurnRequest,
    TriageTurnResponse,
)
from health_triage.agent.orchestrator import run_turn
from health_triage.tools.risk_evaluator import evaluate_risk
from health_triage.tools.symptom_checker import analyze_symptoms

app = FastAPI(
    title="HealthTriageAgent",
    version=__version__,
    description="Symptom triage orchestration and tool endpoints (not medical diagnosis).",
)


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok", "service": "health-triage"}


@app.post("/analyze-symptoms", response_model=AnalyzeSymptomsResponse)
def post_analyze_symptoms(body: AnalyzeSymptomsRequest) -> AnalyzeSymptomsResponse:
    return analyze_symptoms(body)


@app.post("/evaluate-risk", response_model=EvaluateRiskResponse)
def post_evaluate_risk(body: EvaluateRiskRequest) -> EvaluateRiskResponse:
    return evaluate_risk(body)


@app.post("/agent/triage", response_model=TriageTurnResponse)
def post_agent_triage(body: TriageTurnRequest) -> TriageTurnResponse:
    return run_turn(
        session_id=body.session_id,
        message=body.message,
        user_context=body.user_context,
    )
