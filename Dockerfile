# Amazon Bedrock AgentCore Runtime requires linux/arm64.
# Build: docker buildx build --platform linux/arm64 -t health-triage-agent:latest --load .

FROM --platform=linux/arm64 python:3.12-slim-bookworm

WORKDIR /app

ENV PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    LLM_PROVIDER=bedrock \
    BEDROCK_MODEL_ID=us.anthropic.claude-sonnet-4-5-20250929-v1:0 \
    AWS_REGION=us-east-1 \
    AWS_DEFAULT_REGION=us-east-1

COPY pyproject.toml ./
COPY health_triage ./health_triage/

RUN pip install --upgrade pip && pip install .

EXPOSE 8080

CMD ["uvicorn", "health_triage.agentcore_app:app", "--host", "0.0.0.0", "--port", "8080"]
