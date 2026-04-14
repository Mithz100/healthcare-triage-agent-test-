#!/usr/bin/env bash
# Deploy DynamoDB + IAM (CloudFormation), push ARM64 image to ECR, register AgentCore Runtime.
set -euo pipefail

REGION="${AWS_REGION:-${AWS_DEFAULT_REGION:-us-east-1}}"
PROJECT="${PROJECT_NAME:-health-triage}"
STACK_NAME="${STACK_NAME:-health-triage-agentcore}"
ECR_REPO="${ECR_REPO:-${PROJECT}-agent}"

echo "Using region=${REGION} project=${PROJECT} stack=${STACK_NAME}"

aws cloudformation deploy \
  --template-file "$(dirname "$0")/../infra/cloudformation-agentcore.yaml" \
  --stack-name "${STACK_NAME}" \
  --parameter-overrides "ProjectName=${PROJECT}" \
  --capabilities CAPABILITY_NAMED_IAM \
  --region "${REGION}"

ROLE_ARN="$(aws cloudformation describe-stacks --stack-name "${STACK_NAME}" \
  --query "Stacks[0].Outputs[?OutputKey=='AgentCoreExecutionRoleArn'].OutputValue" \
  --output text --region "${REGION}")"
TABLE_NAME="$(aws cloudformation describe-stacks --stack-name "${STACK_NAME}" \
  --query "Stacks[0].Outputs[?OutputKey=='SessionTableName'].OutputValue" \
  --output text --region "${REGION}")"

ACCOUNT_ID="$(aws sts get-caller-identity --query Account --output text)"
ECR_URI="${ACCOUNT_ID}.dkr.ecr.${REGION}.amazonaws.com/${ECR_REPO}:latest"

if ! aws ecr describe-repositories --repository-names "${ECR_REPO}" --region "${REGION}" &>/dev/null; then
  aws ecr create-repository --repository-name "${ECR_REPO}" --region "${REGION}"
fi

aws ecr get-login-password --region "${REGION}" | docker login --username AWS --password-stdin "${ACCOUNT_ID}.dkr.ecr.${REGION}.amazonaws.com"

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "${ROOT}"
docker buildx build --platform linux/arm64 -t "${ECR_URI}" --push .

python3 "${ROOT}/scripts/create_agent_runtime.py" \
  --region "${REGION}" \
  --ecr-uri "${ECR_URI}" \
  --role-arn "${ROLE_ARN}" \
  --session-table-name "${TABLE_NAME}"

echo "Done. Save the printed agentRuntimeArn and invoke with:"
echo "  python3 scripts/invoke_agent_runtime.py --agent-runtime-arn <ARN> --prompt 'I have chest pain'"
