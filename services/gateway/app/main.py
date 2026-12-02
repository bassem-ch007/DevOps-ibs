import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncEngine

from app.api.routes.auth import router as auth_router
from app.api.routes.jobs import router as jobs_router
from app.config import get_settings
from app.db.session import create_database_engine, create_session_factory
from app.middleware.cors import SettingsCORSMiddleware
from app.middleware.csrf import CSRFMiddleware
from app.middleware.upload_limit import UploadSizeLimitMiddleware
from app.pipeline import GatewayPipeline

logger = logging.getLogger(__name__)


def configure_logging() -> None:
    """Show the gateway's own INFO logs next to uvicorn's (no secrets or contents are logged)."""
    app_logger = logging.getLogger("app")
    if not app_logger.handlers:
        handler = logging.StreamHandler()
        handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(name)s %(message)s"))
        app_logger.addHandler(handler)
        app_logger.setLevel(logging.INFO)
        app_logger.propagate = False


async def check_database_connection(engine: AsyncEngine) -> bool:
    """Check PostgreSQL connectivity with a lightweight query."""
    try:
        async with engine.connect() as connection:
            await connection.execute(text("SELECT 1"))
        return True
    except SQLAlchemyError:
        logger.warning("Database readiness check failed", exc_info=True)
        return False


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    configure_logging()
    settings = get_settings()

    # Prepare the Gateway's dedicated workspace directory.
    settings.gateway_work_dir.mkdir(parents=True, exist_ok=True)

    # Initialize PostgreSQL infrastructure.
    engine = create_database_engine(settings)
    app.state.db_engine = engine
    app.state.db_session_factory = create_session_factory(engine)
    app.state.settings = settings

    # Set by the pipeline once RabbitMQ consumers run; informational in /health/ready.
    app.state.broker_ready = False
    pipeline = GatewayPipeline(app)
    pipeline.start()
    try:
        yield
    finally:
        await pipeline.stop()
        await engine.dispose()


app = FastAPI(
    title="DevOps-ibs Gateway",
    description="Public API for the audio transcription pipeline.",
    version="0.1.0",
    lifespan=lifespan,
)

# Innermost: rejects oversized uploads before the multipart body is buffered (inside CORS,
# so the browser can read the 413).
app.add_middleware(UploadSizeLimitMiddleware)
app.add_middleware(CSRFMiddleware)
app.add_middleware(SettingsCORSMiddleware)

app.include_router(auth_router)
app.include_router(jobs_router)


@app.get("/health/live", tags=["health"])
async def health_live() -> dict[str, str]:
    """Report whether the application process is running."""
    return {"status": "alive"}


@app.get("/health/ready", tags=["health"])
async def health_ready(request: Request) -> JSONResponse:
    """Ready when PostgreSQL answers.

    RabbitMQ is reported but does not make the API unready: uploads are committed to the
    outbox and published when the broker comes back (SERVICE_SPEC.md, GW-08).
    """
    database_ready = await check_database_connection(request.app.state.db_engine)
    broker_ready = request.app.state.broker_ready

    checks = {
        "database": "ready" if database_ready else "unavailable",
        "message_broker": "ready" if broker_ready else "unavailable",
    }

    if not database_ready:
        return JSONResponse(status_code=503, content={"status": "not_ready", "checks": checks})

    return JSONResponse(status_code=200, content={"status": "ready", "checks": checks})
