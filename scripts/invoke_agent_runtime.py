#!/usr/bin/env python3
"""Invoke a deployed AgentCore Runtime (SigV4 via boto3)."""

from __future__ import annotations

import argparse
import json
import uuid

import boto3


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--agent-runtime-arn", required=True)
    parser.add_argument("--prompt", required=True, help="User message / symptoms text")
    parser.add_argument("--region", default=None)
    parser.add_argument(
        "--session-id",
        default=None,
        help="Session id for conversation continuity (default: random 64-char id)",
    )
    args = parser.parse_args()

    region = args.region or boto3.session.Session().region_name or "us-east-1"
    sid = args.session_id or (uuid.uuid4().hex + uuid.uuid4().hex)
    if len(sid) < 33:
        sid = (sid + "x" * 40)[:64]

    client = boto3.client("bedrock-agentcore", region_name=region)
    # HTTP protocol uses top-level "prompt"; nested "input" also supported by our app.
    payload = json.dumps({"prompt": args.prompt, "session_id": sid}).encode("utf-8")

    resp = client.invoke_agent_runtime(
        agentRuntimeArn=args.agent_runtime_arn,
        runtimeSessionId=sid,
        payload=payload,
        qualifier="DEFAULT",
    )

    body = resp.get("response")
    if hasattr(body, "read"):
        raw = body.read()
    else:
        raw = body
    if isinstance(raw, str):
        raw = raw.encode("utf-8")
    print(json.dumps(json.loads(raw.decode("utf-8")), indent=2))


if __name__ == "__main__":
    main()
