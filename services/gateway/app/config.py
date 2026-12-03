from functools import lru_cache
from pathlib import Path
from typing import Annotated, Literal

from pydantic import Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict

# Project upload limit (decimal bytes, SERVICE_SPEC.md): 24,000,000 is accepted, 24,000,001 is not.
MAX_UPLOAD_BYTES = 24_000_000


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
        default=MAX_UPLOAD_BYTES,
        ge=1,
        le=MAX_UPLOAD_BYTES,
    )

    # Audio normalisation: every upload is converted to source.m4a (AAC, mono, 16 kHz).
    ffmpeg_binary: str = "ffmpeg"
    audio_bitrate: str = "32k"
    conversion_timeout_seconds: float = Field(default=180, gt=0)

    # Authentication
    jwt_secret_key: Annotated[SecretStr, Field(min_length=32)]
    jwt_algorithm: Literal["HS256"] = "HS256"
    session_lifetime_days: int = Field(default=7, ge=1, le=30)

    # Browser access
    allowed_origins: Annotated[list[str], NoDecode] = Field(
        default_factory=lambda: [
            "https://app.lithoapp.online",
            "https://lithoapp.online",
            "https://www.lithoapp.online",
        ]
    )

    # SMTP delivery (Gmail: smtp.gmail.com, 587, STARTTLS, dedicated App Password)
    smtp_host: str
    smtp_port: int = Field(default=587, ge=1, le=65535)
    smtp_username: str = ""
    smtp_password: SecretStr = SecretStr("")
    smtp_from_address: str
    smtp_from_name: str = "DevOps-ibs"
    # Shown in the email: product name and the frontend link of the "Back to ..." button.
    app_name: str = "DevOps-ibs"
    app_url: str = "https://app.lithoapp.online"
    # auto: implicit TLS on port 465, STARTTLS otherwise. "none" is for a local test
    # server such as Mailpit only.
    smtp_security: Literal["auto", "starttls", "ssl", "none"] = "auto"
    smtp_timeout_seconds: float = Field(default=20, gt=0)
    email_max_attempts: int = Field(default=3, ge=1, le=10)

    # Gateway handling of q.status / q.delivery messages (transport retries, not worker attempts)
    event_max_attempts: int = Field(default=3, ge=1, le=10)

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
