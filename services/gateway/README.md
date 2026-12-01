# Gateway (FastAPI)

**Branch:** `feature/backend`. Gateway is the only public backend and the only application service with PostgreSQL credentials.

**Start here:** [GATEWAY_IMPLEMENTATION.md](GATEWAY_IMPLEMENTATION.md) — complete stand-alone architecture, exact ORM and index design, APIs, RabbitMQ topology, SMTP recovery, security constraints, implementation steps and test requirements. No Notion access needed.

**Preserve Sofien's authentication:** `app/auth/`, `app/api/routes/auth.py`, `app/middleware/`, `users`/`sessions`, existing migrations and tests. The [auth handoff](docs/AUTHENTICATION_HANDOFF.md) documents current security behavior.

**Runtime:** one `gateway` container with FastAPI + outbox publisher + RabbitMQ status/delivery consumers + SMTP retry supervisor. `POST /jobs` creates one job + outbox event transaction; `GET /jobs/{id}` returns owner-only processing and email status. No Markdown download or preview.

**Database:** `users`, `sessions`, `jobs`, `outbox_events`, `processed_events`. No historical `job_events` table. New job/outbox indexes are added by append-only migration `3c6f7b4d2a11`. Never re-create historical migration revisions.

**Health/monitoring:** `/health/live`, `/health/ready`, and private `python -m app.monitoring` inside Gateway for Nagios statistics.

**Run locally (after configuring PostgreSQL, RabbitMQ and test SMTP):**

```bash
cd services/gateway
python3.12 -m venv .venv && source .venv/bin/activate
pip install -e '.[dev]'
alembic upgrade head
pytest -q
ruff check app tests
uvicorn app.main:app --host 0.0.0.0 --port 8000 --workers 1
```

**Integration warning:** the current Transcriber branch still lacks `job.status` publication; worker event field conventions differ from the older shared README. The full specification documents the temporary compatibility mapping and ownership. Do not claim integration is complete before testing against the actual worker branches.
