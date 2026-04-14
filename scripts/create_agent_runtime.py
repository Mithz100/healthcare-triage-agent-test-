#!/usr/bin/env python3
"""Create (or replace) an Amazon Bedrock AgentCore Runtime from an ECR image."""

from __future__ import annotations

import argparse
import os
import uuid

import boto3
from botocore.exceptions import ClientError


def main() -> None:
    parser = argparse.ArgumentParser(description="Register HealthTriage container with AgentCore Runtime")
    parser.add_argument("--region", default=None, help="AWS region (default: session region)")
    parser.add_argument(
        "--agent-runtime-name",
        default="health_triage_agent",
        help="Agent runtime name (alphanumeric / underscore)",
    )
    parser.add_argument(
        "--ecr-uri",
        required=True,
        help="Full image URI including tag, e.g. 123.dkr.ecr.us-east-1.amazonaws.com/repo:latest",
    )
    parser.add_argument("--role-arn", required=True, help="IAM execution role ARN from CloudFormation output")
    parser.add_argument("--session-table-name", required=True, help="DynamoDB table name for sessions")
    parser.add_argument(
        "--bedrock-model-id",
        default=os.environ.get(
            "BEDROCK_MODEL_ID", "us.anthropic.claude-sonnet-4-5-20250929-v1:0"
        ),
        help="Bedrock model or inference profile id",
    )
    args = parser.parse_args()

    region = args.region or boto3.session.Session().region_name or "us-east-1"
    client = boto3.client("bedrock-agentcore-control", region_name=region)

    env_vars = {
        "LLM_PROVIDER": "bedrock",
        "SESSION_TABLE_NAME": args.session_table_name,
        "BEDROCK_MODEL_ID": args.bedrock_model_id,
        "AWS_REGION": region,
        "AWS_DEFAULT_REGION": region,
    }

    kwargs = {
        "agentRuntimeName": args.agent_runtime_name,
        "agentRuntimeArtifact": {
            "containerConfiguration": {
                "containerUri": args.ecr_uri,
            }
        },
        "roleArn": args.role_arn,
        "networkConfiguration": {"networkMode": "PUBLIC"},
        "lifecycleConfiguration": {
            "idleRuntimeSessionTimeout": 300,
            "maxLifetime": 1800,
        },
        "environmentVariables": env_vars,
        "clientToken": str(uuid.uuid4()),
    }

    try:
        resp = client.create_agent_runtime(**kwargs)
    except ClientError as e:
        code = e.response.get("Error", {}).get("Code", "")
        if code == "ValidationException" and "protocolConfiguration" not in kwargs:
            kwargs["protocolConfiguration"] = {"serverProtocol": "HTTP"}
            resp = client.create_agent_runtime(**kwargs)
        else:
            print(f"create_agent_runtime failed: {code}: {e}")
            if code in ("ConflictException", "ResourceConflictException"):
                print(
                    "An agent runtime with this name may already exist. "
                    "Delete it in the console or use a different --agent-runtime-name."
                )
            raise

    print("Agent runtime created.")
    print("agentRuntimeArn:", resp.get("agentRuntimeArn"))
    print("status:", resp.get("status"))


if __name__ == "__main__":
    main()
