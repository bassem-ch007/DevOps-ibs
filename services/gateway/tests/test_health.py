from unittest.mock import AsyncMock, MagicMock

from fastapi.testclient import TestClient
from sqlalchemy.exc import OperationalError

import app.main as gateway_main
from app.config import get_settings
from app.main import app, check_database_connection


def test_health_endpoints_and_workspace_creation(monkeypatch, tmp_path):
    workspace = tmp_path / "workspace"
    gateway_workspace = workspace / "gateway"

    monkeypatch.setenv(
        "DATABASE_URL",
        "postgresql+psycopg://test:test@localhost:5432/test",
    )
    monkeypatch.setenv(
        "RABBITMQ_URL",
        "amqp://test:test@localhost:5672/test",
    )
    monkeypatch.setenv("JWT_SECRET_KEY", "x" * 32)
    monkeypatch.setenv("SMTP_HOST", "localhost")
    monkeypatch.setenv("SMTP_USERNAME", "test")
    monkeypatch.setenv("SMTP_PASSWORD", "test")
    monkeypatch.setenv("SMTP_FROM_ADDRESS", "test@example.com")
    monkeypatch.setenv("WORKSPACE_DIR", str(workspace))
    monkeypatch.setenv("GATEWAY_WORK_DIR", str(gateway_workspace))

    get_settings.cache_clear()

    async def database_unavailable(engine):
        return False

    async def database_available(engine):
        return True

    try:
        with TestClient(app) as client:
            assert gateway_workspace.is_dir()

            live = client.get("/health/live")
            assert live.status_code == 200
            assert live.json() == {"status": "alive"}

            monkeypatch.setattr(
                gateway_main,
                "check_database_connection",
                database_unavailable,
            )

            not_ready = client.get("/health/ready")
            assert not_ready.status_code == 503
            assert not_ready.json() == {
                "status": "not_ready",
                "checks": {
                    "database": "unavailable",
                    "message_broker": "unavailable",
                },
            }

            monkeypatch.setattr(
                gateway_main,
                "check_database_connection",
                database_available,
            )

            # GW-08: a broker outage must not make the API unready (uploads go to the outbox).
            broker_down = client.get("/health/ready")
            assert broker_down.status_code == 200
            assert broker_down.json() == {
                "status": "ready",
                "checks": {
                    "database": "ready",
                    "message_broker": "unavailable",
                },
            }

            app.state.broker_ready = True
            all_ready = client.get("/health/ready")
            assert all_ready.status_code == 200
            assert all_ready.json()["checks"]["message_broker"] == "ready"
    finally:
        get_settings.cache_clear()


async def test_database_connection_success():
    connection = AsyncMock()
    engine = MagicMock()
    engine.connect.return_value.__aenter__ = AsyncMock(return_value=connection)
    engine.connect.return_value.__aexit__ = AsyncMock(return_value=None)

    result = await check_database_connection(engine)

    assert result is True
    connection.execute.assert_awaited_once()


async def test_database_connection_failure():
    engine = MagicMock()
    engine.connect.side_effect = OperationalError(
        "SELECT 1",
        {},
        Exception("Database unavailable"),
    )

    result = await check_database_connection(engine)

    assert result is False
