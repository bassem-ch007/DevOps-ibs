from collections.abc import Generator
from unittest.mock import AsyncMock, MagicMock

import pytest
from fastapi.testclient import TestClient

from app.config import Settings
from app.db.dependencies import get_db
from app.main import app


@pytest.fixture(autouse=True)
def no_background_pipeline(monkeypatch):
    """API tests never connect to RabbitMQ/SMTP; the pipeline has its own tests."""
    from app.pipeline import GatewayPipeline

    monkeypatch.setattr(GatewayPipeline, "start", lambda self: None)
    monkeypatch.setattr(GatewayPipeline, "stop", AsyncMock())


@pytest.fixture
def api_client(tmp_path, monkeypatch) -> Generator[TestClient, None, None]:
    settings = Settings(
        database_url="postgresql+psycopg://test:test@localhost:5432/test",
        rabbitmq_url="amqp://test:test@localhost:5672/test",
        jwt_secret_key="x" * 32,
        smtp_host="localhost",
        smtp_username="test",
        smtp_password="test",
        smtp_from_address="test@example.com",
        gateway_work_dir=tmp_path / "gateway",
    )

    engine = MagicMock()
    engine.dispose = AsyncMock()

    session_factory = MagicMock()
    session = MagicMock()
    session.rollback = AsyncMock()
    session_factory.return_value.__aenter__ = AsyncMock(return_value=session)
    session_factory.return_value.__aexit__ = AsyncMock(return_value=None)

    async def override_get_db():
        yield session

    monkeypatch.setattr(
        "app.main.get_settings",
        lambda: settings,
    )
    monkeypatch.setattr(
        "app.main.create_database_engine",
        lambda configured_settings: engine,
    )

    app.dependency_overrides[get_db] = override_get_db

    with TestClient(app) as client:
        app.state.db_session_factory = session_factory
        yield client

    app.dependency_overrides.clear()
