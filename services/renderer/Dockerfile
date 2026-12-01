# --- shared base: Python + runtime dependencies --------------------------------
FROM python:3.12-slim AS base
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PYTHONPATH=/app \
    WORKSPACE_DIR=/workspace
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# --- test image: adds pytest/ruff; compose mounts the source over /app ----------
FROM base AS test
COPY requirements-dev.txt pyproject.toml ./
RUN pip install --no-cache-dir -r requirements-dev.txt
COPY app ./app
COPY tests ./tests
COPY scripts ./scripts
CMD ["python", "-m", "pytest", "-v", "-p", "no:cacheprovider"]

# --- runtime image (default, last stage) ----------------------------------------
FROM base AS runtime
COPY app ./app
# Same uid as the transcriber so both can read each other's files on the volume
RUN useradd --uid 1000 --create-home appuser \
    && mkdir -p /workspace \
    && chown appuser:appuser /workspace
USER appuser
# Queue worker (no HTTP server)
CMD ["python", "-m", "app.consumer"]