from functools import lru_cache

from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    anthropic_api_key: str | None = None
    # anthropic | bedrock | none (heuristic-only)
    llm_provider: str = "anthropic"
    aws_region: str | None = None
    # Anthropic API model id, or Bedrock inference profile / model id (e.g. us.anthropic....)
    llm_model: str = "claude-sonnet-4-5-20250929"
    bedrock_model_id: str | None = None
    agent_name: str = "HealthTriageAgent"
    # DynamoDB table for conversation state (optional; in-memory if unset)
    session_table_name: str | None = None

    @field_validator("session_table_name", mode="before")
    @classmethod
    def _empty_session_table(cls, v: object) -> str | None:
        if v is None:
            return None
        if isinstance(v, str) and not v.strip():
            return None
        return str(v)


@lru_cache
def get_settings() -> Settings:
    return Settings()
