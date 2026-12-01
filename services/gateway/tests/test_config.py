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
