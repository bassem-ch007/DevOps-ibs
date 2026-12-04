> **Current deployment guide (2026-12-04):** This 2026-12-02 handoff is preserved for design and review history. Its references to pending integration, old origins, missing specs or a feature/backend-only branch are **not authoritative for the running release**. Use [current Gateway README](README.md), [architecture](../../docs/architecture/README.md), [events](../../devops/deployment/EVENT_CONTRACT.md), and [Ansible/CI runbook](../../docs/operations/RELEASES.md). In particular, the Gateway CORS deployment now accepts app, root and www LithoApp origins.

> **HISTORICAL IMPLEMENTATION NOTES — NOT THE CURRENT APPROVED REQUIREMENTS (2026-12-02).**\n> Use [PRD](../../PRD.md) for the complete approved Gateway behavior and [current Gateway README](README.md) for code-specific fixes. Some older recommendations below conflict with approved 24,000,000-byte/four-format/English-only uploads, keeping event extra fields, preserving current CSRF, PostgreSQL init SQL instead of Alembic startup, and retaining current container users. The code and tests are unchanged by this documentation update.\n\n# Gateway implementation specification — DevOps-ibs

**Canonical Gateway implementation handoff.** The implementation branch is `feature/backend`. This document is sufficient for a collaborator (or an AI coding assistant) without access to Notion. **Use the checked-in source and migrations as ground truth for what is implemented**, and the acceptance requirements here for what remains to be completed. Do not silently rewrite other contributors' branches.

## 1. Scope and invariants

- Preserve the existing working security/authentication implementation. **Do not replace or reimplement** `app/auth/*`, `app/api/routes/auth.py`, `app/middleware/*`, `users`, `sessions`, their tests or historical Alembic revisions. Reuse `get_current_user`, `get_db`, `Settings`, and FastAPI lifespan.
- One user audio upload = **one `jobs` row**, updated by stage status and email state. Do not create individual job records per worker and **do not create a `job_events` business-history table**.
- Retain `processed_events`: this table contains event IDs needed to deduplicate RabbitMQ redeliveries; it is **not** a stage history table. Retain `outbox_events`: technical reliable publication for Gateway's initial `audio.ready`.
- **Only Gateway connects to PostgreSQL.** Transcriber and Renderer communicate using RabbitMQ and files on the ONE shared app volume `pipeline_work:/workspace`.
- Gateway FastAPI, outbox publisher, `q.status` consumer, `q.delivery` consumer and SMTP retry supervisor operate in **one application container**, one Uvicorn worker. No separate outbox or delivery service/container.
- Three application containers in all: `gateway`, `transcriber`, `renderer`; infrastructure containers: PostgreSQL, RabbitMQ, optionally cloudflared.
- Generated `result.md` is emailed to the **registered account email**. Frontend receives only processing and SMTP-submission status. **No Markdown preview, file-download URL, or `/jobs/{id}/download`.**
- Production frontend origin: `https://app.lithoapp.online`; API via Cloudflare Tunnel: `https://api.lithoapp.online` → `http://gateway:8000`. Tailscale is private operator access.

## 2. Preserve Sofien's existing authentication layer

Already implemented on this branch: `POST /auth/register`, `POST /auth/login`, `GET /auth/me`, `POST /auth/logout`; Argon2id through `pwdlib`, email normalization and DB uniqueness, signed HS256 JWT stored in Secure/HttpOnly/SameSite=Lax host-only cookie, DB-backed session verification/revocation, trusted CORS origin and a CSRF-header check. `docs/AUTHENTICATION_HANDOFF.md` explains actual request/response shapes. Do not break existing auth tests.

**Security caveat to fix deliberately, not by removing protection:** current `app/middleware/csrf.py` verifies trusted Origin and the **presence** of `X-CSRF-Token`, not a cryptographic/linked token value. Review the threat model and coordinate a stronger CSRF strategy before a public release. Keep the existing frontend request contract until a coordinated change.

Reuse these dependencies in every new job route:

```python
from app.api.routes.auth import get_current_user, DbSession
# user: Annotated[User, Depends(get_current_user)]
# db: DbSession
```

Never bypass ownership checks. Never log password, JWT, session token hash, SMTP password, audio contents or Markdown contents.

## 3. Gateway database schema — preserve and extend existing migrations

The **five existing tables** remain: `users`, `sessions`, `jobs`, `outbox_events`, `processed_events`. `alembic_version` is Alembic internal metadata, not an application table. No `job_events` table and no separate email-delivery table in this MVP.

```mermaid
erDiagram
    users ||--o{ sessions : has
    users ||--o{ jobs : submits
    jobs ||--o{ outbox_events : dispatches
    jobs ||--o{ processed_events : deduplicates
```

### users / sessions: DO NOT CHANGE

`users`: `id` UUID PK, `email` unique normalized max 320, `full_name` nullable max 120, `password_hash`, `is_active`, `created_at`, `updated_at`.

`sessions`: `id` UUID PK, `user_id` FK → users with CASCADE, `token_hash` unique SHA-256 digest, `expires_at`, `revoked_at`, `created_at`. Existing named constraints and migrations are important to Sofien's auth implementation.

### jobs: ONE row per uploaded audio

| Column | Purpose |
| --- | --- |
| `id` UUID PK | Opaque job ID; also used to construct safe paths |
| `user_id` UUID FK → users RESTRICT | Owner; all read/update API operations require owner authorization |
| `render_type` | Currently `course` or `discussion` on Gateway |
| `audio_filename` | Server-generated `source.<ext>`, not user-supplied path |
| `status` | `QUEUED`, `PROCESSING`, `SUCCEEDED`, `FAILED` |
| `stage` | `QUEUED`, `TRANSCRIBING`, `RENDERING`, `COMPLETED` |
| `error_code` | Sanitized processing failure code; nullable |
| `email_status` | `PENDING`, `SENDING`, `SENT`, `FAILED` |
| `email_error_code` | SMTP-specific error; do not overwrite processing error |
| `email_attempts` | Nonnegative attempt counter |
| `stage_started_at` | Supports stuck-stage monitoring |
| `email_claimed_at` | Delivery lease/stale-SENDING recovery |
| `next_email_retry_at` | Backoff scheduling |
| `email_sent_at` | SMTP accepted timestamp (**not** inbox-delivered proof) |
| `created_at`, `updated_at`, `completed_at` | Lifecycle timestamps |

**Indexes**: retain `ix_jobs_user_id`, `ix_jobs_status_stage`, `ix_jobs_email_status`. Add composite `ix_jobs_owner_created(user_id,created_at)` for authorized recent-jobs queries; partial `ix_jobs_processing_started(stage_started_at)` WHERE status=PROCESSING for stale-stage checks; partial `ix_jobs_email_retry(next_email_retry_at)` WHERE status=SUCCEEDED AND email_status=PENDING for SMTP retry scanning. Do not duplicate legacy index names or recreate tables. Maintain `updated_at` in every explicit update; `stage_started_at` changes only when moving stages.

**Semantics**: job processing may be `SUCCEEDED/COMPLETED` while email is `FAILED`; never rerun Groq for SMTP failure. A FAILED terminal stage must carry the stage that failed, not fake COMPLETED. Ignore/ACK stale statuses; a delayed `TRANSCRIBING STARTED` must not overwrite `COMPLETED`. For `RETRY_PENDING`, preserve current processing stage and show processing (with optional safe error code). Do not regress terminal successes or failures.

### outbox_events: only Gateway's audio.ready reliable dispatch

`event_id` UUID PK, `job_id` FK → jobs CASCADE, `event_type='audio.ready'`, `payload` JSONB, `attempt_count`, `next_attempt_at`, `last_error`, `created_at`, `published_at` nullable.

- Enforce **UNIQUE(job_id,event_type)**: exactly one logical initial dispatch per job.
- Retain existing `ix_outbox_events_job_id` and `ix_outbox_events_pending`; add partial `ix_outbox_due(next_attempt_at,created_at)` WHERE published_at IS NULL.
- A single DB transaction creates `jobs` + `outbox_events` **after** successful validated audio staging. Return HTTP 202 only after commit.
- Background Gateway publisher selects due rows using `FOR UPDATE SKIP LOCKED`, publishes persistent `audio.ready` with publisher confirms and mandatory routing, then commits `published_at`. Transient failure increments attempts and schedules backoff. Outbox is not an event-history/log table.
- Publication can succeed while the subsequent DB commit fails; the same event may be published again. Transcriber must be idempotent (existing files and broker duplicate safety). Never claim exactly-once delivery.

### processed_events: technical idempotency, NOT business history

`event_id` UUID PK, `job_id` FK → jobs CASCADE, `event_type`, `processed_at`. Gateway inserts an event ID **in the same DB transaction** as the associated job transition before ACKing the RabbitMQ delivery. Duplicate `event_id` must produce no second state mutation. Keep `ix_processed_events_job_id` and plan bounded retention; don't delete recent deduplication records while broker redeliveries are possible.

### Migration chain

Keep these revisions exactly intact:

```text
d24cdd3e9504  create initial schema including auth/jobs/outbox/processed
   ↓
60b2e346bd0f  add users.full_name
   ↓
970a1d903dfe  add delivery/stage fields and existing status indexes
   ↓
3c6f7b4d2a11  add job monitoring indexes and outbox uniqueness
```

Run `alembic upgrade head` through controlled deployment. If a non-empty DB contains duplicate outbox events for the same job, reconcile duplicates **before** applying the unique constraint. Test downgrade on disposable data, never destructive migration on production without backup.

## 4. HTTP contract — what the frontend actually calls

| Method | Route | Auth | Behavior |
| --- | --- | --- | --- |
| POST | `/auth/register` | Public (trusted Origin/CSRF middleware) | Existing Sofien implementation; don't change |
| POST | `/auth/login` | Public (trusted Origin/CSRF middleware) | Sets HTTP-only session cookie |
| GET | `/auth/me` | Cookie | Identifies authenticated user |
| POST | `/auth/logout` | Cookie | Revokes session, clears cookie |
| POST | `/jobs` | Cookie | Multipart `audio`, `render_type`, optional `language`; HTTP 202 with job ID |
| GET | `/jobs/{job_id}` | Cookie + owner | Reads only this user's job status and independent email status |
| GET | `/health/live` | Public minimal | Process alive |
| GET | `/health/ready` | Public minimal | Required dependency readiness |

Current upload types: `course` and `discussion`; `language` defaults to `en` and currently allows `en`, `fr`, `ar`, `es`, `de`. 25 MiB upload limit; a fixed allowlist of audio extensions; bounded streaming to a temporary file; basic header/signature sniffing before atomic rename. Header-sniffing is **not full audio decoding**: Transcriber must detect corrupted/unsupported codecs and report failure, and edge/Ingress size rules must also enforce limits. Never concatenate arbitrary user paths. Server path: `/workspace/gateway/<job_uuid>/source.<ext>`.

Example accepted response:

```json
{"job_id":"<uuid>","status":"QUEUED"}
```

Example polling response (status-only, no generated file):

```json
{
  "job_id":"<uuid>",
  "status":"SUCCEEDED",
  "stage":"COMPLETED",
  "email_status":"SENT",
  "error_code":null,
  "email_error_code":null,
  "created_at":"2026-12-01T18:00:00Z",
  "updated_at":"2026-12-01T18:05:00Z"
}
```

Frontend sends `credentials:"include"`, trusted Origin, and the agreed CSRF header on mutations. Recommend polling every 3–5 seconds while active (no SSE/WebSocket in MVP). `SENT` means SMTP provider accepted, not verified delivery to inbox; UI says “Your document was sent. Check your inbox or spam folder.”

Do not add cancel/retry endpoints, download/preview, per-stage job IDs, arbitrary recipient email form field, or a database endpoint accessible by workers.

## 5. RabbitMQ topology — exact worker compatibility

**Critical:** the current `feature/transcriber` and `feature/renderer` code declares durable **quorum** queues with these precise parameters. Keep them consistent or RabbitMQ fails declarations with PRECONDITION_FAILED.

- Exchange `pipeline.events`: durable TOPIC
- Dead letter exchange `pipeline.dlx`: durable DIRECT
- Each main queue `q.transcribe`, `q.render`, `q.delivery`, `q.status`: durable, `x-queue-type=quorum`, `x-delivery-limit=2`, `x-dead-letter-exchange=pipeline.dlx`, `x-dead-letter-routing-key=<queue>.dlq`.
- Each `<queue>.dlq`: durable quorum bound to `pipeline.dlx` with routing key equal to its own name.
- MAX_ATTEMPTS=3 across all workers; one worker job at a time for limited VM resources.

| Routing key | Queue | Publisher | Consumer |
| --- | --- | --- | --- |
| `audio.ready` | `q.transcribe` | Gateway outbox | Transcriber |
| `transcript.ready` | `q.render` | Transcriber | Renderer |
| `job.status` | `q.status` | Workers | Gateway status consumer |
| `document.ready` | `q.delivery` | Renderer | Gateway delivery consumer |

Event envelope common: `event_id` UUID, `event_type`, `job_id` UUID, `schema_version=1`, `attempt>=1`, `created_at` UTC. The shared volume carries **file bytes**; RabbitMQ carries **metadata only** (no password, email, audio or Markdown). Use persistent delivery, publisher confirms, manual ACK after safe work and confirmed downstream event publication. Invalid or unsupported schemas dead-letter with bounded error code; never silently drop.

### Worker message-field mismatch: existing code vs older shared README

**Historical note (superseded after merge):** earlier worker feature branches used these extra fields. The current merged worker source now accepts the shared `render_type` / `audio_filename` contract. Example below shows the old Gateway payload, which contains unnecessary compatibility fields:

```json
{
  "event_id":"<uuid>",
  "event_type":"audio.ready",
  "job_id":"<uuid>",
  "schema_version":1,
  "attempt":1,
  "created_at":"2026-12-01T18:00:00Z",
  "render_type":"course",
  "audio_filename":"source.mp3",
  "file_path":"gateway/<uuid>/source.mp3",
  "language":"fr",
  "input_type":"lecture",
  "output_type":"summary"
}
```

Gateway **still emits extra compatibility fields**, but current merged workers do not use them; the following mapping is legacy-only and must be removed after agreement:

| Upload render_type | Worker input_type | Worker output_type |
| --- | --- | --- |
| course | lecture | summary |
| discussion | meeting | key_points |

**Merged Renderer policies are now `course` and `discussion`.** `transcript.ready` carries `render_type`, while `document.ready` carries the common event envelope; both use deterministic job-ID paths on the shared volume. Gateway must never trust arbitrary event paths.

**Merged status contract:** Both Transcriber and Renderer now publish `job.status` STARTED, SUCCEEDED, RETRY_PENDING and FAILED. The remaining problem is Gateway transition ordering: it must not apply a stale same-stage FAILED message after a confirmed stage success. See root INTEGRATION_AUDIT.md.

## 6. End-to-end sequence

```mermaid
sequenceDiagram
  autonumber
  actor Browser
  participant Gateway
  participant Postgres
  participant RabbitMQ
  participant Transcriber
  participant Renderer
  participant SMTP
  Browser->>Gateway: POST /jobs (audio,render_type,language)
  Gateway->>Gateway: validate + stage audio atomically
  Gateway->>Postgres: BEGIN transaction
  Gateway->>Postgres: INSERT jobs QUEUED
  Gateway->>Postgres: INSERT outbox audio.ready
  Gateway->>Postgres: COMMIT transaction
  Gateway-->>Browser: 202 job_id
  Gateway->>Postgres: read due outbox
  Gateway->>RabbitMQ: publish persistent audio.ready + await confirm
  Gateway->>Postgres: set published_at
  RabbitMQ->>Transcriber: audio.ready
  Transcriber->>RabbitMQ: job.status TRANSCRIBING STARTED (required)
  RabbitMQ->>Gateway: job.status
  Gateway->>Postgres: update existing job PROCESSING
  Transcriber->>Transcriber: write transcript
  Transcriber->>RabbitMQ: transcript.ready + status SUCCEEDED (required)
  RabbitMQ->>Renderer: transcript.ready
  Renderer->>RabbitMQ: job.status RENDERING STARTED
  RabbitMQ->>Gateway: job.status
  Gateway->>Postgres: update same job RENDERING
  Renderer->>Renderer: write result.md atomically
  Renderer->>RabbitMQ: document.ready + status SUCCEEDED
  RabbitMQ->>Gateway: document.ready
  Gateway->>Postgres: transaction marks job COMPLETED and records dedup ID
  Gateway->>Postgres: claim email PENDING as SENDING
  Gateway->>SMTP: send result.md attachment
  SMTP-->>Gateway: accepted
  Gateway->>Postgres: email_status SENT
  Browser->>Gateway: GET /jobs/{id}
  Gateway->>Postgres: owner-restricted job lookup
  Gateway-->>Browser: SUCCEEDED,COMPLETED,SENT
```

Event arrival across queues is not totally ordered: `document.ready` may precede `job.status RENDERING SUCCEEDED`. Gateway must implement monotonic stage transitions, deduplication, no terminal-state regression, and must never mark a job complete solely on a claim if the final file does not exist. Acknowledge consumed status/delivery messages **only after the associated DB transaction commits**. Keep renderer result stable until SMTP is accepted and cleanup is safe.

## 7. Failure / retry behavior

| Scenario | Required behavior |
| --- | --- |
| PostgreSQL INSERT fails during upload | Roll back transaction, clean partially staged audio, do not publish work |
| RabbitMQ unavailable after DB commit | Keep outbox event pending; HTTP 202 remains valid, retry automatically when broker returns |
| Gateway crashes after publishing but before marking published | Republish same event ID on recovery; Transcriber must avoid duplicate Groq work |
| Transcriber Groq call fails after retries | Transcriber publishes `job.status` stage TRANSCRIBING FAILED; Gateway persists FAILED + bounded error code; relevant queue may dead-letter |
| Renderer fails after retries | Renderer publishes stage RENDERING FAILED; Gateway persists it; no SMTP |
| Status event duplicated/out of order | Check processed_events key and legal forward transitions; do not regress COMPLETED or overwrite prior stage |
| Unknown RabbitMQ schema version | Dead-letter, operational log and Nagios DLQ alert; do not ACK-and-ignore silently |
| SMTP fails temporarily | Keep completed job SUCCEEDED, email stays PENDING with next retry; do **not** restart Groq |
| SMTP fails permanently / retries exhausted | Mark email_status FAILED and email_error_code; processing remains SUCCEEDED |
| Gateway crashes during SMTP | Recover stale SENDING lease and retry; ambiguous acceptance can duplicate email—at-least-once only |
| No broker consumers / stuck job | Nagios correlates queue depth, consumer count, old job stages and Gateway logs |

A critical implementation rule: **a worker's database write is never part of its local transaction**, because workers do not access PostgreSQL. For workers, a completed file write and RabbitMQ publisher confirm + input ACK are separate operations; ensure idempotent reprocessing and atomic file renames. For Gateway, outbox bridges **only** its initial PostgreSQL job commit and `audio.ready` publish.

## 8. SMTP handling and cleanup

Gateway `q.delivery` consumes `document.ready`, verifies `/workspace/renderer/<job_id>/result.md` exists and is safely within the shared volume, marks `jobs.status=SUCCEEDED,stage=COMPLETED` once, and allows the in-process SMTP task to send it. Recipient is the registered `users.email`, obtained through Gateway DB. No email address in a worker event.

The SMTP task claims eligible jobs with `FOR UPDATE SKIP LOCKED` and `email_status=PENDING`, assigns `SENDING`, increments `email_attempts`, and uses configured TLS SMTP. On accepted response: `SENT`, `email_sent_at`. On temporary failure: backoff, return to `PENDING` and set `next_email_retry_at`; after three total attempts: `FAILED`. On crash: recover stale `SENDING` claim using `email_claimed_at` lease. Avoid double send during concurrent tasks; the email outcome must not mutate processing success.

**Do not claim email inbox delivery.** `SENT` means SMTP server accepted the message. Stable Message-ID can help tracing but does **not** guarantee inbox deduplication. Keep attachment for retries; cleanup old audio/transcript/Markdown only after documented retention conditions. Current branch has no complete cleanup scheduler: implement and test one before declaring production ready.

## 9. Logging and Nagios (who owns what)

- Application emits lightweight structured JSON logs to stdout/stderr: UTC timestamp, service, severity, job_id, event_id, stage, attempt, duration, bounded error_code. Never log JWTs, emails/PII, passwords, Groq keys, raw transcript/audio or rendered Markdown.
- `jobs` is the **business status** source of truth; `outbox_events` is technical pending-dispatch state; `processed_events` is a dedup key store; RabbitMQ is a transport, **not** a permanent job log.
- DevOps Nagios monitors: Gateway live/ready, VM CPU/memory/disk, Docker containers, PostgreSQL health, RabbitMQ queue ready/unacked counts, consumer counts, DLQ depth, broker resource alarms, old pending outbox rows, jobs stuck per stage and SMTP retry failures.
- The existing private command `python -m app.monitoring` runs **inside the Gateway container** with its own DB credentials and returns aggregate counts only; DevOps can run `docker compose exec -T gateway python -m app.monitoring` through trusted administration. Do not open a public `/internal/monitoring/jobs` endpoint or grant Nagios DB credentials.
- Distinguish “8 jobs QUEUED and q.transcribe has 0 consumers” (worker down) from “8 jobs QUEUED, outbox older than threshold, broker unreachable” (initial dispatch failure). Correlation is a Nagios check/runbook, not automatic AI root cause.
- Health liveness should not depend on remote services; readiness must reflect DB and broker/subscriber availability. Don't leak broker URLs or credentials from health responses.

## 10. Files, Compose and ownership

All three app services mount `pipeline_work:/workspace`. Gateway stages `gateway/<uuid>/source.<ext>`, merged Transcriber writes `transcriber/<uuid>/transcript.txt`, and merged Renderer writes `renderer/<uuid>/result.md`. Do not unilaterally change the Transcriber path without updating its producer/consumer and tests. Each event uses relative paths; validate all paths are within `WORKSPACE_DIR` and refuse symlink traversal.

Keep existing Docker Compose env names (do not change secrets committed to source): `DATABASE_URL`, `RABBITMQ_URL`, `WORKSPACE_DIR`, `GATEWAY_WORK_DIR`, `JWT_SECRET_KEY`, `ALLOWED_ORIGINS`, `SMTP_HOST`, `SMTP_PORT`, `SMTP_USERNAME`, `SMTP_PASSWORD`, `SMTP_FROM_ADDRESS`. Gateway does not need `GROQ_API_KEY`; worker containers do. Build image using `services/gateway/Dockerfile`, run one Uvicorn worker. PostgreSQL and RabbitMQ have separate internal state volumes; those do not count as extra application workspace volumes.

Owners: Sofien = Gateway + its DB models/migrations/tests. Other collaborators = worker implementations, schemas and LLM calls. DevOps = Terraform, Ansible/Vault, Docker Compose, Docker Hub/Jenkins CI/CD, Nagios, Cloudflare Tunnel, Tailscale. Frontend = auth/upload/poll UI.

## 11. Exact implementation order for Sofien's AI assistant

1. First read the **current code** under `app/auth/`, `app/api/routes/auth.py`, `app/middleware/`, `app/db/`, `app/jobs/`, `app/messaging/`, `app/pipeline.py`, `app/monitoring.py`, `migrations/`, and `tests/`. Do not regenerate authentication or replace migrations.
2. Apply/test migrations against a disposable PostgreSQL 17 DB. Validate the complete five-table schema, indexes and outbox uniqueness, including repeat-run idempotence and existing auth test compatibility.
3. Test POST /jobs and GET /jobs/{id}: valid auth, CSRF, ownership, invalid files, 25 MiB cap, DB rollback, atomic staging, job+outbox transaction, actual JSON contract, file cleanup on failure.
4. Test RabbitMQ 4 quorum topology **with the actual worker branches**; exact arguments/DLX bindings; publisher confirms + durable pending outbox replay after broker outage; late/duplicate events and DLQ.
5. Verify the now-implemented Transcriber `job.status` and shared render_type contract against a real broker; remove obsolete Gateway compatibility fields and reconcile the English-only language policy with frontend. Do not edit other branches without coordination.
6. Test Renderer document.ready arrives before status: verify completed job and attachment; test malformed events and safe file-path validation.
7. Test SMTP with Mailpit or equivalent test SMTP and controlled failures: one success, temporary errors, exhausted attempts, restart during SENDING, attachment present throughout retries and eventual cleanup.
8. Run existing auth tests **unchanged**, plus new integration tests and `ruff check app tests`. Validate `alembic upgrade head`, `alembic check` (when supported), `docker build`, application boot and health endpoints.
9. Confirm monitoring command returns aggregates; ensure logs omit secrets, and service remains healthy with expected background supervisors. Establish reasonable warning thresholds only after measuring throughput.
10. Open a review PR into main after green integration tests. Do not force push, rebase away Sofien's auth work, or change shared contracts silently.

### Developer commands

```bash
cd services/gateway
python3.12 -m venv .venv
source .venv/bin/activate
pip install -e '.[dev]'
# Export safe values for DATABASE_URL, RABBITMQ_URL, JWT_SECRET_KEY,
# SMTP_*, WORKSPACE_DIR, GATEWAY_WORK_DIR and ALLOWED_ORIGINS.
alembic upgrade head
pytest -q
ruff check app tests
uvicorn app.main:app --host 0.0.0.0 --port 8000 --workers 1
# Within deployed Gateway container:
python -m app.monitoring
```

### Release acceptance

Auth endpoints/security remain intact, all migrations apply and match ORM, no public DB/broker route, one row/job, durable initial dispatch through outbox, status consumers update job row, stable downstream worker events, SMTP-only output, private monitoring counts, healthchecks pass, proper failure/retry behavior, no secrets in logs, real Postgres/RabbitMQ/SMTP tests green.

**Current status as of this revision:** Code exists for API, broker and SMTP orchestration but has **not been demonstrated end-to-end with the live worker branches**. The Gateway status-transition ordering, obsolete compatibility fields, language mismatch, robust cleanup, deployment and comprehensive integration tests are genuine open work. Never state that the application is production-ready merely because it builds or the auth tests pass.
