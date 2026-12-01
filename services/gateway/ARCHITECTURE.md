# Gateway — mock service structure and runtime contract

**Owner:** backend branch. **Only** application container with PostgreSQL credentials. This is an integration specification, not implemented business logic.

```text
services/gateway/
├── Dockerfile.example
├── requirements.example.txt
├── app/
│   ├── main.py              # FastAPI instance + lifespan / consumer supervision
│   ├── config.py            # Environment validation
│   ├── api/                 # auth, upload, job status endpoints
│   ├── auth/                # password hashing, JWT cookies, authorization
│   ├── jobs/                # job state, SQL models, migrations
│   ├── messaging/           # publisher, q.delivery and q.status consumers
│   └── delivery/            # SMTP attachment sender + cleanup
└── tests/
```

## Role

1. `POST /jobs`: authenticate user, validate audio, write `/workspace/gateway/<job_uuid>/source.<ext>` atomically, commit job `QUEUED` + internal outbox event record in PostgreSQL, respond HTTP 202.
2. Internal reliable publisher sends `audio.ready` to RabbitMQ, with publisher confirms and resend of unpublished records after crash/reconnect. **No separate gateway-outbox container.**
3. Supervised background consumer of `q.status` updates only this service's PostgreSQL job states. Process out-of-order status events monotonically and idempotently.
4. Supervised background consumer of `q.delivery` receives `document.ready`, attaches `/workspace/renderer/<job_uuid>/result.md`, sends it to user's registered email via SMTP TLS, records email state and cleans up job files.
5. Expose `GET /health/live`, `GET /health/ready` and authenticated `GET /jobs/{id}` status-only. **Never return Markdown bytes or a download URL.**

## Runtime dependencies and Compose

- Docker Hub image: `<namespace>/devops-ibs-gateway:<sha-tag>`.
- Entrypoint: `uvicorn app.main:app --host 0.0.0.0 --port 8000 --workers 1`. One worker avoids multiple background consumers accidentally starting; supervisor must handle failures and shutdown safely.
- Docker networks: `edge` (Cloudflare Tunnel to port 8000), `backend` (RabbitMQ + PostgreSQL).
- Inject: `DATABASE_URL`, `RABBITMQ_URL`, `JWT_SECRET_KEY`, `ALLOWED_ORIGINS`, `SMTP_HOST`, `SMTP_PORT`, `SMTP_USERNAME`, `SMTP_PASSWORD`, `SMTP_FROM_ADDRESS`, `GATEWAY_WORK_DIR`.
- Shared file volume: `pipeline_work:/workspace`.
- Uses PostgreSQL on `postgres:5432`, RabbitMQ on `rabbitmq:5672`, outgoing SMTP to provider. Does **not** need `GROQ_API_KEY`.
- Dependencies: FastAPI, Uvicorn, Pydantic, PostgreSQL driver/ORM, async RabbitMQ client, JWT/password-hashing library, SMTP client. Final pins owned by backend team.

## Events and payloads

Publishes `audio.ready`: `{event_id,event_type,job_id,render_type,audio_filename,schema_version,attempt,created_at}`. Only validated filename, never user-controlled absolute file path.

Consumes `job.status`: `{event_id,event_type,job_id,stage,status,attempt,error_code,schema_version,created_at}`. No worker DB access: gateway maps this into `jobs`/optional `job_events` tables.

Consumes `document.ready`: `{event_id,event_type,job_id,schema_version,attempt,created_at}`. The gateway retrieves email address from its DB, not from the message.

Examples: [devops/deployment/EVENT_CONTRACT.md](../../devops/deployment/EVENT_CONTRACT.md). The RabbitMQ broker is not a durable job log; database status is authoritative. If SMTP fails, retry delivery without restarting Whisper/LLM. SMTP accepted does not prove final inbox delivery; retries can duplicate email after ambiguous remote acceptance.

## Frontend contract

`POST /auth/login`, `POST /auth/logout`, `GET /auth/me`, optional `POST /auth/register`, `POST /jobs`, `GET /jobs/{id}`, `GET /health/live`, `GET /health/ready`.

JWT in `Secure; HttpOnly` host-only cookie, explicit credentialed CORS, CSRF defenses, rate limits and owner checks. No file retrieval route.

**Implementation owner:** Sofien/backend team decides exact package layout and migrations, while keeping the interface stable or coordinating any changes through a PR.
