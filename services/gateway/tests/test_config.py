import pytest
from pydantic import ValidationError

from app.config import Settings


@pytest.fixture
def required_settings_env(monkeypatch):
    values = {
        "DATABASE_URL": "postgresql+psycopg://test:test@localhost:5432/test",
        "RABBITMQ_URL": "amqp://test:test@localhost:5672/test",
        "JWT_SECRET_KEY": "x" * 32,
        "SMTP_HOST": "localhost",
        "SMTP_USERNAME": "test",
        "SMTP_PASSWORD": "test",
        "SMTP_FROM_ADDRESS": "test@example.com",
    }

    for key, value in values.items():
        monkeypatch.setenv(key, value)


def test_session_lifetime_defaults_to_seven_days(required_settings_env):
    settings = Settings(_env_file=None)

    assert settings.session_lifetime_days == 7


@pytest.mark.parametrize("days", [0, 31])
def test_session_lifetime_rejects_out_of_range_values(
    required_settings_env,
    monkeypatch,
    days,
):
    monkeypatch.setenv("SESSION_LIFETIME_DAYS", str(days))

    with pytest.raises(ValidationError):
        Settings(_env_file=None)


def test_upload_limit_defaults_to_24_million_bytes(required_settings_env):
    assert Settings(_env_file=None).max_upload_bytes == 24_000_000


def test_upload_limit_cannot_exceed_the_project_limit(required_settings_env, monkeypatch):
    monkeypatch.setenv("MAX_UPLOAD_BYTES", "24000001")
    with pytest.raises(ValidationError):
        Settings(_env_file=None)


def test_smtp_credentials_are_optional_for_a_local_test_server(required_settings_env, monkeypatch):
    monkeypatch.delenv("SMTP_USERNAME")
    monkeypatch.delenv("SMTP_PASSWORD")
    settings = Settings(_env_file=None)
    assert settings.smtp_username == ""
    assert settings.smtp_security == "auto"
