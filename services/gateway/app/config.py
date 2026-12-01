from functools import lru_cache
from pathlib import Path
from typing import Annotated, Literal

from pydantic import Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        case_sensitive=False,
        extra="ignore",
    )

    # Infrastructure
    database_url: SecretStr
    rabbitmq_url: SecretStr

    # Shared workspace
    workspace_dir: Path = Path("/workspace")
    gateway_work_dir: Path = Path("/workspace/gateway")

    # Uploads: deployment may lower, but never exceed, the project limit.
    max_upload_bytes: int = Field(
        default=25 * 1024 * 1024,
        ge=1,
        le=25 * 1024 * 1024,
    )

    # Authentication
    jwt_secret_key: Annotated[SecretStr, Field(min_length=32)]
    jwt_algorithm: Literal["HS256"] = "HS256"
    session_lifetime_days: int = Field(default=7, ge=1, le=30)

    # Browser access
    allowed_origins: Annotated[list[str], NoDecode] = Field(
        default_factory=lambda: ["https://app.lithoapp.online"]
    )

    # SMTP delivery
    smtp_host: str
    smtp_port: int = Field(default=587, ge=1, le=65535)
    smtp_username: str
    smtp_password: SecretStr
    smtp_from_address: str

    @field_validator("allowed_origins", mode="before")
    @classmethod
    def parse_allowed_origins(cls, value: str | list[str]) -> list[str]:
        if isinstance(value, str):
            value = value.split(",")

        origins = [origin.strip().rstrip("/") for origin in value if origin.strip()]

        if not origins:
            raise ValueError("At least one allowed origin must be configured")

        if "*" in origins:
            raise ValueError("Wildcard CORS origins are not allowed")

        return origins


@lru_cache
def get_settings() -> Settings:
    return Settings()
