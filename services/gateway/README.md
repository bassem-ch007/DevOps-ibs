# Gateway (FastAPI)

**Working branch:** `feature/backend` (Gateway implementation). The only public backend.

Roles: login/session JWT cookie, user ownership, audio upload validation and staging, job state API, RabbitMQ `audio.ready` publisher, `document.ready` consumer, SMTP attachment delivery, cleanup. Gateway is **one app container**, including supervised background work. Implement reconnect and avoid blocking FastAPI event loop.

Compose expects `uvicorn app.main:app --host 0.0.0.0 --port 8000 --workers 1` and `GET /health/ready`. Coordinate with DevOps before changing the image's entrypoint. Write audio under `/workspace/gateway/<job_uuid>/`, read Markdown from `/workspace/renderer/<job_uuid>/`.

See `deployment/README.md` and `shared/contracts/README.md`. No file download endpoint.

## Implementation

The existing Sofien authentication code and tests are preserved. The upload/status API, durable outbox publisher, RabbitMQ consumers and SMTP recovery live in `app/api/routes/jobs.py`, `app/jobs/service.py` and `app/pipeline.py`.

**Start here:** [docs/PIPELINE_HANDOFF.md](docs/PIPELINE_HANDOFF.md) — full contract, run commands and verification requirements; no Notion access needed.

Image: build from `services/gateway/Dockerfile` with context `services/gateway`. Apply migrations first (from an environment containing Alembic), then start the single-worker Gateway. Do not expose the broker or database publicly.

**Nagios:** `docker compose exec -T gateway python -m app.monitoring` returns aggregate PostgreSQL counters (including outbox backlog), without exposing a public monitoring endpoint. RabbitMQ metrics and service logs are separate. Restrict access to Docker daemon and monitoring credentials.

**Release gate:** new pipeline code still needs real PostgreSQL/RabbitMQ/SMTP integration testing; passing authentication tests alone is not enough.
