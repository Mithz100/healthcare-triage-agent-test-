"""
Symptom → broad categories for discussion with a clinician (not diagnoses).
"""

from __future__ import annotations

import re
from collections import defaultdict

from health_triage.models import AnalyzeSymptomsRequest, AnalyzeSymptomsResponse


def _norm(s: str) -> str:
    return re.sub(r"\s+", " ", s.strip().lower())


# Keyword buckets → educational categories (not definitive labels)
_RULES: list[tuple[tuple[str, ...], str]] = [
    (("chest", "heart", "cardiac"), "cardiopulmonary concerns to discuss with a clinician"),
    (("shortness of breath", "sob", "breathless", "can't breathe"), "breathing difficulty"),
    (("dizzy", "vertigo", "lightheaded"), "balance / inner-ear or cardiovascular symptoms"),
    (("nausea", "vomit"), "gastrointestinal upset"),
    (("headache", "migraine"), "head pain / neurological symptoms"),
    (("fever", "chills"), "infectious or inflammatory symptoms"),
    (("anxiety", "panic"), "stress-related symptoms (still worth medical review if new/severe)"),
    (("rash", "hives"), "skin reaction"),
    (("abdominal", "stomach", "belly"), "abdominal symptoms"),
]


def _severity(symptoms: list[str]) -> str:
    text = " ".join(_norm(s) for s in symptoms)
    if any(
        w in text
        for w in ("chest pain", "can't breathe", "crushing", "worst headache", "fainting")
    ):
        return "high"
    if any(w in text for w in ("severe", "sudden", "worsening")):
        return "moderate"
    return "low"


def analyze_symptoms(req: AnalyzeSymptomsRequest) -> AnalyzeSymptomsResponse:
    text = " ".join(_norm(s) for s in req.symptoms)
    hits: defaultdict[str, int] = defaultdict(int)
    for keywords, label in _RULES:
        if any(k in text for k in keywords):
            hits[label] += 1

    possible = list(hits.keys()) if hits else ["non-specific symptoms — discuss details with a clinician"]
    possible = sorted(set(possible))[:8]
    return AnalyzeSymptomsResponse(possible_conditions=possible, severity=_severity(req.symptoms))
