# Gateway (FastAPI) — contributor entry point

**Approved end-to-end requirements:** [SERVICE_SPEC.md](SERVICE_SPEC.md) · **Required code corrections:** [CORRECTIONS.md](CORRECTIONS.md). These supersede older planning guidance in [GATEWAY_IMPLEMENTATION.md](GATEWAY_IMPLEMENTATION.md) wherever it conflicts. Preserve the existing authentication implementation under `app/auth/`, `app/api/routes/auth.py`, `app/middleware/`, historical migrations and tests. [Auth handoff](docs/AUTHENTICATION_HANDOFF.md).

The Gateway is the sole public FastAPI backend and only **business application** PostgreSQL client. It handles login/session, 24,000,000-byte English audio submissions in four formats, transactional job+audio.ready outbox, q.status/q.delivery consumers, strict job transitions, Gmail SMTP retries and file cleanup only after SENT commit. It uses one Uvicorn worker; no separate delivery or outbox container. Workers handle Groq processing via RabbitMQ and shared volume.

**Code paths:** `app/api/routes/jobs.py` upload/GET job; `app/jobs/service.py` state; `app/pipeline.py` AMQP outbox/status and Gmail; `app/config.py` settings; `app/api/routes/auth.py` existing IAM.

**Runtime:** `uvicorn app.main:app --host 0.0.0.0 --port 8000 --workers 1`. Local unit tests with project dev dependencies (`pytest -q`). Database schema initialization on a fresh deployment is owned by PostgreSQL container init SQL under [deployment](../../devops/deployment/SYSTEM_SPEC.md), not an automatic Gateway Alembic job.

**Attention:** existing code still permits eight formats/25MiB/five language codes, has insufficient ordering protection and lacks approved post-SENT cleanup. Do not claim those items fixed until [CORRECTIONS.md](CORRECTIONS.md) tests pass.
