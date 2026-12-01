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
from app.pipeline import GatewayPipeline
from app.config import get_settings
from app.db.session import create_database_engine, create_session_factory
from app.middleware.cors import SettingsCORSMiddleware
from app.middleware.csrf import CSRFMiddleware

logger = logging.getLogger(__name__)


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
    settings = get_settings()

    # Prepare the Gateway's dedicated workspace directory.
    settings.gateway_work_dir.mkdir(parents=True, exist_ok=True)

    # Initialize PostgreSQL infrastructure.
    engine = create_database_engine(settings)
    app.state.db_engine = engine
    app.state.db_session_factory = create_session_factory(engine)
    app.state.settings = settings

    # RabbitMQ readiness will be implemented with broker integration.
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
    """Report whether required backend dependencies are ready."""
    database_ready = await check_database_connection(
        request.app.state.db_engine
    )
    broker_ready = request.app.state.broker_ready

    checks = {
        "database": "ready" if database_ready else "unavailable",
        "message_broker": "ready" if broker_ready else "not_configured",
    }

    if not database_ready or not broker_ready:
        return JSONResponse(
            status_code=503,
            content={
                "status": "not_ready",
                "checks": checks,
            },
        )

    return JSONResponse(
        status_code=200,
        content={
            "status": "ready",
            "checks": checks,
        },
    )
