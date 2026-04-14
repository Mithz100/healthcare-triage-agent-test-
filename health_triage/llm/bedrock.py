"""Amazon Bedrock Converse API for Claude (IAM credentials, no API key)."""

from __future__ import annotations

import os
from functools import lru_cache
from typing import Any

import boto3
from botocore.config import Config


def _resolved_region(region: str | None) -> str:
    if region:
        return region
    return (
        os.environ.get("AWS_REGION")
        or os.environ.get("AWS_DEFAULT_REGION")
        or boto3.session.Session().region_name
        or "us-east-1"
    )


@lru_cache(maxsize=8)
def _runtime_client(region: str):
    return boto3.client(
        "bedrock-runtime",
        region_name=region,
        config=Config(retries={"max_attempts": 5, "mode": "adaptive"}),
    )


def converse_text(
    *,
    model_id: str,
    user_text: str,
    system_text: str | None = None,
    region: str | None = None,
    max_tokens: int = 1200,
) -> str:
    r = _resolved_region(region)
    client = _runtime_client(r)
    kwargs: dict[str, Any] = {
        "modelId": model_id,
        "messages": [{"role": "user", "content": [{"text": user_text}]}],
        "inferenceConfig": {"maxTokens": max_tokens},
    }
    if system_text:
        kwargs["system"] = [{"text": system_text}]
    resp = client.converse(**kwargs)
    msg = resp.get("output", {}).get("message", {})
    parts: list[str] = []
    for block in msg.get("content", []):
        if isinstance(block, dict) and "text" in block:
            parts.append(block["text"])
    return "".join(parts).strip()
