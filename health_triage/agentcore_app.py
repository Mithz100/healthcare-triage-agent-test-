"""
Amazon Bedrock AgentCore Runtime HTTP contract:
- POST /invocations — flexible JSON (runtime may send `prompt`, nested `input`, `messages`, etc.)
- GET  /ping
"""

from __future__ import annotations

import json
import logging
import time
from typing import Any

from fastapi import FastAPI, Header, HTTPException, Request

# Uvicorn configures this logger; use it for lines that must show up in container logs.
_uvicorn = logging.getLogger("uvicorn.error")

from health_triage import __version__
from health_triage.agent.orchestrator import run_turn
from health_triage.models import UserContext

app = FastAPI(title="HealthTriageAgent", version=__version__, root_path="")


def _str_or_empty(v: Any) -> str:
    if v is None:
        return ""
    if isinstance(v, str):
        return v
    return str(v)


def _parse_body(data: Any) -> tuple[str, str | None, UserContext | None]:
    if isinstance(data, str):
        return data.strip(), None, None

    if not isinstance(data, dict):
        raise ValueError("Expected a JSON object")

    inp = data.get("input") if isinstance(data.get("input"), dict) else {}

    prompt = (
        _str_or_empty(data.get("prompt"))
        or _str_or_empty(data.get("message"))
        or _str_or_empty(inp.get("prompt"))
        or _str_or_empty(inp.get("message"))
    ).strip()

    if not prompt and isinstance(data.get("messages"), list):
        for m in data["messages"]:
            if isinstance(m, dict) and m.get("role") == "user":
                c = m.get("content")
                if isinstance(c, str):
                    prompt = c.strip()
                    break
                if isinstance(c, list) and c and isinstance(c[0], dict) and "text" in c[0]:
                    prompt = str(c[0]["text"]).strip()
                    break

    sid = (
        _str_or_empty(data.get("session_id")).strip()
        or _str_or_empty(inp.get("session_id")).strip()
        or None
    )

    uc_raw = inp.get("user_context") if isinstance(inp.get("user_context"), dict) else data.get("user_context")
    user_context = UserContext.model_validate(uc_raw) if isinstance(uc_raw, dict) else None

    return prompt, sid, user_context


@app.get("/ping")
def ping() -> dict[str, Any]:
    return {"status": "Healthy", "time_of_last_update": int(time.time())}


@app.post("/invocations")
async def invocations(
    request: Request,
    x_session: str | None = Header(
        default=None,
        alias="X-Amzn-Bedrock-AgentCore-Runtime-Session-Id",
    ),
) -> dict[str, Any]:
    raw = await request.body()
    if not raw:
        raise HTTPException(status_code=400, detail="Empty request body")

    try:
        data = json.loads(raw)
    except json.JSONDecodeError:
        data = {"prompt": raw.decode("utf-8", errors="replace")}

    try:
        prompt, sid_body, user_context = _parse_body(data)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e)) from e

    session_id = (sid_body or (x_session.strip() if x_session else "") or "default-session").strip()
    _uvicorn.info(
        "POST /invocations session_id=%s prompt_len=%d",
        session_id,
        len(prompt),
    )

    if not prompt:
        raise HTTPException(
            status_code=400,
            detail="Provide prompt (or messages) in the JSON body.",
        )

    try:
        tr = run_turn(session_id=session_id, message=prompt, user_context=user_context)
    except Exception:
        _uvicorn.exception(
            "run_turn failed (session_id=%s, prompt_len=%d)",
            session_id,
            len(prompt),
        )
        raise HTTPException(
            status_code=500,
            detail="Agent turn failed; see runtime logs for details.",
        ) from None

    return {
        "response": tr.reply,
        "status": "success",
        "structured": tr.structured,
        "state_snapshot": tr.state_snapshot,
        "agent": "HealthTriageAgent",
    }
