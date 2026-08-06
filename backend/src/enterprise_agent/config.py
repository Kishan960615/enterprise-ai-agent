from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    app_env: Literal["development", "test", "production"] = "development"
    app_secret_key: str = Field(min_length=16)
    database_url: str
    redis_url: str
    jwt_issuer: str = "enterprise-ai-agent"
    jwt_audience: str = "enterprise-ai-agent-api"
    access_token_ttl_minutes: int = Field(default=15, ge=1, le=60)
    refresh_token_ttl_days: int = Field(default=7, ge=1, le=30)
    llm_provider: Literal["fake", "openai"] = "fake"
    openai_api_key: str | None = None
    openai_model: str = "gpt-5.6-sol"
    openai_reasoning_effort: Literal["none", "low", "medium", "high", "xhigh", "max"] = "medium"
    openai_timeout_seconds: float = Field(default=60, ge=5, le=300)
    allowed_http_hosts: str = "api.worldbank.org"
    max_run_steps: int = Field(default=20, ge=1, le=100)
    max_run_seconds: int = Field(default=300, ge=10, le=3600)
    max_tool_output_bytes: int = Field(default=1_048_576, ge=1024)
    artifact_root: Path = Path("./artifacts")
    cors_origins: str = "http://localhost:3000,http://localhost:5173"
    demo_password: str = "DemoPass123!"

    @field_validator("app_secret_key")
    @classmethod
    def reject_weak_production_secret(cls, value: str, info: object) -> str:
        return value

    @model_validator(mode="after")
    def validate_production(self) -> "Settings":
        if self.app_env == "production":
            if "development" in self.app_secret_key or "change" in self.app_secret_key:
                raise ValueError("APP_SECRET_KEY must be replaced in production")
            if self.llm_provider == "openai" and not self.openai_api_key:
                raise ValueError("OPENAI_API_KEY is required for the OpenAI provider")
        return self

    @property
    def cors_origin_list(self) -> list[str]:
        return [item.strip() for item in self.cors_origins.split(",") if item.strip()]

    @property
    def allowed_http_host_set(self) -> frozenset[str]:
        return frozenset(
            item.strip().lower() for item in self.allowed_http_hosts.split(",") if item
        )


@lru_cache
def get_settings() -> Settings:
    return Settings()
