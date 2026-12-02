# Gateway (FastAPI) — backend entry point

**Status (2026-12-02): final backend for frontend integration.** Verified end to end in Docker: upload → m4a conversion → transcriber → renderer → email with `result.md` (Mailpit), post-SENT cleanup, broker outage during upload, out-of-order events. 119 unit tests; Postman collection green.

**Frontend developers: start with [FRONTEND_REQ.md](FRONTEND_REQ.md)** (API, schemas, states, edge cases; OpenAPI in [openapi.json](openapi.json)).

Requirements: [SERVICE_SPEC.md](SERVICE_SPEC.md) (authoritative) · what was corrected: [CORRECTIONS.md](CORRECTIONS.md) · event contract: [../docs/EVENT_CONTRACT.md](../docs/EVENT_CONTRACT.md) · manual API testing: [postman/POSTMAN_GUIDE.md](postman/POSTMAN_GUIDE.md). [GATEWAY_IMPLEMENTATION.md](GATEWAY_IMPLEMENTATION.md) is historical. Sofien's authentication (`app/auth/`, `app/api/routes/auth.py`, `app/middleware/cors.py`, `csrf.py`) is unchanged.

The gateway is the only public service and the only PostgreSQL client. In **one process** (one Uvicorn worker) it serves the API, converts uploads to `source.m4a`, writes the job and its `audio.ready` event in one transaction (outbox), publishes the outbox to RabbitMQ, consumes `q.status` and `q.delivery`, emails `result.md` over SMTP and deletes the job's files once the email is SENT.

```
browser ──HTTP──▶ gateway ──audio.ready──▶ transcriber ──transcript.ready──▶ renderer
                    ▲  │                         │ job.status                   │ job.status, document.ready
                    │  └── PostgreSQL            ▼                              ▼
                    └────────────── q.status / q.delivery ◀────────────────────┘
                    └── SMTP (Gmail) ──▶ user's registered email (result.md attached)
```

## API for the frontend

Base URL: `https://api.lithoapp.online` (production), `http://localhost:8000` (local compose). Interactive docs: `/docs`.

**Every request** from the browser: `fetch(url, { credentials: "include", ... })` so the session cookie is sent.
**Every POST** additionally needs:
- the browser's own `Origin` header, which must be listed in `ALLOWED_ORIGINS` (otherwise `403`);
- an `X-CSRF-Token` header with any non-empty value (only its presence is checked — accepted MVP limitation, GW-12).

Errors are always JSON: `{"detail": "<message>"}` (FastAPI validation errors: `{"detail": [ ... ]}`).

| Method & path | Body | Success | Errors |
|---|---|---|---|
| `POST /auth/register` | JSON `{email, password (12–128 chars), full_name?}` | `201 {id, email, is_active}` | `409` email exists, `422` |
| `POST /auth/login` | JSON `{email, password}` | `200 {id, email, is_active}` + cookie `access_token` (HttpOnly, Secure, SameSite=Lax, 7 days) | `401` |
| `GET /auth/me` | – | `200 {id, email, is_active}` | `401` |
| `POST /auth/logout` | – | `204`, cookie cleared | – |
| `POST /jobs` | multipart: `audio` (file), `render_type` = `course`\|`discussion`, optional `language` (only `en`) | `202 {"job_id": "<uuid>", "status": "QUEUED"}` | `401`, `403`, `413` over 24,000,000 bytes, `422` format / content / language / render type / undecodable |
| `GET /jobs/{job_id}` | – | `200` job (below), owner only | `401`, `404` (unknown or someone else's) |
| `GET /health/live` | – | `200 {"status": "alive"}` | – |
| `GET /health/ready` | – | `200 {"status": "ready", "checks": {database, message_broker}}` | `503` database down |

Accepted audio: English `.mp3`, `.wav`, `.m4a`, `.flac`, at most **24,000,000 bytes**. The file is checked (signature), then converted with ffmpeg to `source.m4a` (AAC, mono, 16 kHz) before the job is queued; anything ffmpeg cannot decode is refused with `422`.

`GET /jobs/{job_id}` response:

```json
{
  "job_id": "bbef280f-00c1-489a-8cf8-57532162b72f",
  "render_type": "course",
  "status": "PROCESSING",
  "stage": "RENDERING",
  "error_code": null,
  "email_status": "PENDING",
  "email_error_code": null,
  "created_at": "2026-12-02T01:41:53.512988+00:00",
  "updated_at": "2026-12-02T01:42:00.101000+00:00",
  "completed_at": null,
  "email_sent_at": null
}
```

| Field | Values | Show the user |
|---|---|---|
| `status` | `QUEUED`, `PROCESSING`, `SUCCEEDED`, `FAILED` | overall state |
| `stage` | `QUEUED`, `TRANSCRIBING`, `RENDERING`, `COMPLETED` (on `FAILED`: the stage that failed) | progress step |
| `error_code` | `null` or a short code; while `PROCESSING` it is the reason of a pending retry | "retrying…" / failure reason |
| `email_status` | `PENDING`, `SENDING`, `SENT`, `FAILED` | `SENT` = accepted by the mail server: "Check your inbox or spam folder" |
| `email_error_code` | `null` or a short code | email problem (processing still succeeded) |

Poll `GET /jobs/{id}` every 3–5 s until `status == "FAILED"` or `email_status` is `SENT`/`FAILED`. There is no list endpoint, download route or document preview (not approved); the document is only emailed.

## Configuration

`gateway/.env` (copy [.env.example](.env.example); it documents every variable). In compose, `DATABASE_URL` and `RABBITMQ_URL` come from the root `.env`; everything else from `gateway/.env`:

| Variable | Default | Meaning |
|---|---|---|
| `JWT_SECRET_KEY` | **required** (32+ chars) | session signing key |
| `ALLOWED_ORIGINS` | `https://app.lithoapp.online` | comma-separated frontend origins (no `*`) |
| `SMTP_HOST`, `SMTP_PORT` | **required**, `587` | Gmail: `smtp.gmail.com`, `587` |
| `SMTP_USERNAME`, `SMTP_PASSWORD` | empty | Gmail address + Google App Password (empty for Mailpit) |
| `SMTP_FROM_ADDRESS`, `SMTP_FROM_NAME` | **required**, `DevOps-ibs` | sender |
| `APP_NAME`, `APP_URL` | `DevOps-ibs`, `https://app.lithoapp.online` | product name and "Back to …" link in the email |
| `SMTP_SECURITY` | `auto` | `auto` (SSL on 465, else STARTTLS), `starttls`, `ssl`, `none` (local test server) |
| `EMAIL_MAX_ATTEMPTS` | `3` | then `email_status=FAILED` |
| `MAX_UPLOAD_BYTES` | `24000000` | may be lowered, never raised |
| `AUDIO_BITRATE`, `CONVERSION_TIMEOUT_SECONDS` | `32k`, `180` | m4a conversion |
| `EVENT_MAX_ATTEMPTS` | `3` | gateway retries of a q.status / q.delivery message before its DLQ |
| `SESSION_LIFETIME_DAYS` | `7` | 1–30 |
| `DATABASE_URL`, `RABBITMQ_URL` | from compose | `postgresql+psycopg://…`, `amqp://…` |
| `WORKSPACE_DIR`, `GATEWAY_WORK_DIR` | `/workspace`, `/workspace/gateway` | shared volume |

## Run

```powershell
docker compose --profile mail up -d --build
```

Starts PostgreSQL, RabbitMQ, gateway (port `GATEWAY_PORT`, default 8000), transcriber, renderer and Mailpit (http://localhost:8025, local email testing only; drop `--profile mail` with real SMTP). Then follow [postman/POSTMAN_GUIDE.md](postman/POSTMAN_GUIDE.md).

**Database schema.** No Alembic at startup (SERVICE_SPEC). [db/init/01_gateway_schema.sql](db/init/01_gateway_schema.sql), generated from the migrations with `alembic upgrade head --sql`, is mounted into PostgreSQL's init folder and runs when the data volume is created. For an existing volume apply it once (command in the file header). After adding a migration: regenerate the file and run `alembic upgrade head` on existing databases (`docker compose run --rm gateway alembic upgrade head`); `alembic check` confirms models and database match.

## Tests

```powershell
docker compose --profile test run --rm gateway-tests
```

Runs in the image with ffmpeg (real conversions of the four formats, exact 24,000,000 / 24,000,001 boundary). Lint: `docker compose --profile test run --rm gateway-tests ruff check app tests`. No database or broker needed: they are mocked; the cross-service behaviour is covered by the Postman/Newman run.

## How it behaves

- **Upload:** stream to `.upload.part` (limit checked while streaming; bodies over the limit are cut off before parsing) → signature check → ffmpeg → `source.m4a` → job row + outbox row in one commit → `202`. Any failure removes the job folder and rolls back.
- **Outbox:** a background loop publishes unpublished `audio.ready` rows with publisher confirms; uploads keep working while RabbitMQ is down (`/health/ready` stays 200 and reports the broker).
- **Job state** ([app/jobs/service.py](app/jobs/service.py)): monotonic. Final jobs never change; stages never go back; within a stage an older worker attempt never overrides a newer one, and STARTED never overrides its attempt's outcome; a stage that SUCCEEDED ignores later reports. `document.ready` completes the job only if `result.md` is a valid non-empty UTF-8 file, and may arrive before `RENDERING SUCCEEDED`. Duplicates are skipped through `processed_events`.
- **Event retries:** a temporary failure (database down, `result.md` not visible) republishes the message to its own queue with an `x-gateway-retry` AMQP header — the worker's `attempt` in the payload is never changed — and dead-letters it after `EVENT_MAX_ATTEMPTS`. Malformed or unknown-job events go straight to the DLQ.
- **Email:** SUCCEEDED/COMPLETED jobs are claimed (`FOR UPDATE SKIP LOCKED`), sent to the user's registered address as HTML + plain text ([app/email_template.py](app/email_template.py): greeting, `result.md` attached, link back to the app, thank-you; no job id or technical detail) with a stable hashed `Message-ID` per job, retried with backoff, `FAILED` after `EMAIL_MAX_ATTEMPTS`; a crash while `SENDING` is retried after 3 minutes (a rare duplicate email is accepted).
- **Cleanup:** after `SENT` is committed, the job's `gateway/`, `transcriber/` and `renderer/` folders are deleted (`files_cleaned_at`); failures are retried every cycle. Database rows are kept.
- **Monitoring:** `python -m app.monitoring` prints aggregate counters (queued, stuck stages, email failures, outbox backlog) for Nagios.

## Code map

| Path | Role |
|---|---|
| `app/main.py` | app, lifespan, middleware, health |
| `app/config.py` | settings (env) |
| `app/api/routes/auth.py`, `app/auth/` | authentication (unchanged) |
| `app/api/routes/jobs.py` | `POST /jobs`, `GET /jobs/{id}` |
| `app/jobs/audio.py` | signature check, ffmpeg conversion |
| `app/jobs/service.py` | job state machine, event consumption |
| `app/pipeline.py` | RabbitMQ topology, outbox, consumers, retries, SMTP, cleanup |
| `app/middleware/` | CORS, CSRF (unchanged), upload size guard |
| `app/monitoring.py` | Nagios counters |
| `migrations/`, `db/init/` | Alembic history, generated init SQL |
| `postman/` | Postman collection and guide |
| `tests/` | unit tests |
