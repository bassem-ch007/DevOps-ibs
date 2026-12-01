FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    WORKSPACE_DIR=/workspace

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY app ./app

# Non-root user with a fixed id so every service can share files on the volume
RUN useradd --uid 1000 --create-home appuser \
    && mkdir -p /workspace \
    && chown appuser:appuser /workspace
USER appuser

# Queue worker: no HTTP port. docker-compose.yaml runs the same command.
CMD ["python", "-m", "app.consumer"]
