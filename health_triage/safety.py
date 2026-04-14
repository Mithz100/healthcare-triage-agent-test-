import re

DISCLAIMER = (
    "This is not medical advice and does not replace evaluation by a qualified clinician. "
    "If you believe you may be having a medical emergency, call emergency services immediately."
)


def with_disclaimer(text: str) -> str:
    if DISCLAIMER in text:
        return text
    return f"{text.strip()}\n\n{DISCLAIMER}"


def block_diagnosis_language(text: str) -> str:
    """Light guard: avoid definitive diagnostic phrasing (not yes/no triage questions)."""
    lowered = text.lower()
    # "Do you have shortness of breath?" is fine; "you have pneumonia" is not.
    if re.search(r"(?<!do )\byou have\b", lowered) or re.search(
        r"\byou('ve| have) got\b", lowered
    ):
        if "not a diagnosis" in lowered or "discuss with a clinician" in lowered:
            return text
        return (
            f"{text}\n\n"
            "Reminder: I cannot diagnose conditions. "
            "Please speak with a licensed healthcare professional about what you're experiencing."
        )
    if "you suffer from" in lowered and "clinician" not in lowered:
        return (
            f"{text}\n\n"
            "Reminder: I cannot diagnose conditions. "
            "Please speak with a licensed healthcare professional about what you're experiencing."
        )
    return text
