# Gateway image. Targets:
#   runtime (default): uvicorn, one worker (the RabbitMQ consumers and SMTP loop live in it)
#   test: runtime + dev dependencies, runs pytest (docker compose run --rm gateway-tests)
FROM python:3.12-slim AS base

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

# ffmpeg converts every upload to source.m4a (team decision 2026-12-02); curl for the healthcheck.
RUN apt-get update \
    && apt-get install -y --no-install-recommends ffmpeg curl \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /srv/gateway
COPY pyproject.toml ./
COPY app ./app
RUN pip install .

# Schema tooling stays in the image for operators (alembic upgrade / --sql); it never runs at startup.
COPY alembic.ini ./
COPY migrations ./migrations


FROM base AS test
RUN pip install ".[dev]"
COPY tests ./tests
CMD ["python", "-m", "pytest", "-q"]


FROM base AS runtime
EXPOSE 8000
HEALTHCHECK --interval=15s --timeout=5s --start-period=20s --retries=5 \
    CMD curl -fsS http://127.0.0.1:8000/health/live || exit 1
# The runtime user stays as before (root) per SERVICE_SPEC.md; workers run as uid 1000.
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--workers", "1", "--proxy-headers"]
