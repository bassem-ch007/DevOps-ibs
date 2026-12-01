# Gateway implementation handoff — continue after authentication

This page is self-contained: no Notion access is required.

## What is preserved

The existing authentication implementation in \`app/auth/\`, \`app/api/routes/auth.py\`, \`app/middleware/\`, user/session ORM models and Alembic revisions \`d24cdd3e9504\` and \`60b2e346bd0f\` are **not rewritten**. They already implement account registration, Argon2 password hashing, JWT Secure HttpOnly cookie sessions, session revocation, trusted-Origin + CSRF header check, and authentication tests. Retain all of that. The current CSRF middleware checks the header's presence rather than verifying a cryptographic token; strengthen it with team coordination before a public production launch.

## Runtime architecture (agreed)

Three application containers: \`gateway\`, \`transcriber\`, \`renderer\`. **Only Gateway has PostgreSQL credentials**. Every service uses \`pipeline_work:/workspace\`; the other two workers communicate through RabbitMQ, never database queries. Gateway's API, internal broker consumers, SMTP task and outbox publisher run **inside the same single-uvicorn-worker container**. No \`gateway-outbox\` or \`gateway-delivery\` container. Final Markdown is **SMTP attachment only**; no download or preview route.

Use: \`https://app.lithoapp.online\` frontend, \`https://api.lithoapp.online\` Gateway via Cloudflare Tunnel. Keep the Compose command \`uvicorn app.main:app --host 0.0.0.0 --port 8000 --workers 1\`.

## What was added on this branch

- \`app/api/routes/jobs.py\`: authenticated POST /jobs multipart \`audio\` + \`render_type\`; stream to a bounded temporary file, signature sniffing, server-owned \`source.<ext>\` path, SQL job+outbox transaction, HTTP 202. GET /jobs/{id} checks owner and reports current job/email states.
- \`app/jobs/service.py\`: one-job-row current-state updates with monotonic stage progression and terminal-state protection. \`processed_events\` (already on this branch) is for deduplicating RabbitMQ deliveries; it is **not** a per-stage activity/audit log.
- \`app/pipeline.py\`: supervised RabbitMQ connection, durable topic exchange + queues, outbox publisher confirms/replay, q.status and q.delivery consumers, bounded retries + DLQs, restart-recoverable SMTP scanner. No worker DB credentials.
- \`migrations/versions/970a1d903dfe_add_job_delivery_recovery_fields.py\`: additive job/email stage timestamps and retry counters, preserving existing auth migration chain.
- A small upload signature/stage ordering contract test is added; auth tests remain unchanged.

## Postgres tables and relations

\`users\` (1) → (N) \`sessions\`; \`users\` (1) → (N) \`jobs\`; \`jobs\` (1) → (N) \`outbox_events\` (currently one audio.ready per job); \`jobs\` (1) → (N) \`processed_events\` (deduplication keys only).

- \`jobs\`: current \`status=QUEUED|PROCESSING|SUCCEEDED|FAILED\`, \`stage=QUEUED|TRANSCRIBING|RENDERING|COMPLETED\`, \`error_code\`; independent \`email_status=PENDING|SENDING|SENT|FAILED\`, \`email_error_code\`, \`email_attempts\`, \`stage_started_at\`. **One row per audio upload**, never one row per worker event.
- \`outbox_events\`: \`audio.ready\` saved in same transaction as job. Gateway sends to broker and marks \`published_at\`; pending rows are retried after broker outage. This is a delivery mechanism, not job history.
- \`processed_events\`: event IDs to avoid duplicate state mutation across redeliveries.

## RabbitMQ contract

Durable topic exchange \`pipeline.events\`:

| Routing key | Queue | Producer | Consumer |
| --- | --- | --- | --- |
| \`audio.ready\` | \`q.transcribe\` | Gateway outbox | Transcriber |
| \`transcript.ready\` | \`q.render\` | Transcriber | Renderer |
| \`job.status\` | \`q.status\` | Both workers | Gateway |
| \`document.ready\` | \`q.delivery\` | Renderer | Gateway |

Envelope: \`event_id, event_type, job_id, schema_version=1, attempt, created_at\`. Audio adds \`render_type\` and \`audio_filename\`; status adds \`stage\`, \`status=STARTED|SUCCEEDED|RETRY_PENDING|FAILED\`, \`error_code\`. Workers write \`/workspace/transcriber/<job_id>/transcript.txt\` and \`/workspace/renderer/<job_id>/result.md\` atomically. The Gateway checks result.md before accepting document.ready. Never publish file bytes or user email in events. Producer confirms, manual ACK and idempotency required. Unknown versions get dead-lettered, not ignored.

## Operational sequence and failure handling

1. User logs in using unchanged auth API; POST /jobs stages file and atomically creates \`jobs\` + \`outbox_events\`. HTTP 202 after DB commit, even if broker is down.
2. Gateway publishes \`audio.ready\` from outbox (publisher confirm), Transcriber emits STARTED/SUCCEEDED \`job.status\` and \`transcript.ready\`.
3. Renderer emits RENDERING STARTED/SUCCEEDED status and writes \`result.md\`, then emits \`document.ready\`. Gateway consumes status events into same jobs row, and accepts document.ready only if result file exists.
4. Gateway uses a separate in-container SMTP task to claim \`PENDING\` deliveries, send attachment and set SENT/FAILED. Browser polls GET /jobs/{id}. SENT means SMTP **accepted** the message, not guaranteed delivery to inbox.
5. Broker down: outbox retains pending audio.ready; reconnect and replay. Renderer failure: worker emits status FAILED with stage=RENDERING/error_code; Gateway updates same job and frontend sees failure. SMTP fails: retry independently, do not rerun Groq.
6. Worker queues use DLQs; no infinite automatic processing retries. The SMTP process recovers stale SENDING jobs after restart; repeated email after an ambiguous SMTP timeout is possible.

## Developer commands

\`\`\`bash
cd services/gateway
python3.12 -m venv .venv
source .venv/bin/activate
pip install -e '.[dev]'
# Export DATABASE_URL, RABBITMQ_URL, JWT_SECRET_KEY, SMTP_* and workspace paths.
alembic upgrade head
pytest -q
ruff check app tests
uvicorn app.main:app --host 0.0.0.0 --port 8000 --workers 1
\`\`\`

Use the existing authentication handoff at \`docs/AUTHENTICATION_HANDOFF.md\` for actual auth behavior and CSRF header details. Do not expose PostgreSQL/RabbitMQ ports publicly. Inject secrets through runtime configuration; never commit real .env values.

## Verification and unfinished production hardening

The implementation is supplied as a branch integration, **not a claim of passing real-service end-to-end tests**. Before merging into main, run Alembic against PostgreSQL, an actual RabbitMQ broker, and an SMTP test server. Confirm duplicate/out-of-order messages, broker shutdown during upload, worker restarts, q.delivery retry, SMTP timeout, and CSRF/ownership protections. The audio signature check is deliberately lightweight; successful decoding must be confirmed by Transcriber, with an appropriate failed status for corrupt audio. Set a sensible audio retention/cleanup policy and a private aggregate monitoring endpoint for Nagios. Tune DLQ retry behavior for production and verify environment configuration with DevOps. Keep the user/session security implementation intact.

**Responsibility split:** Sofien owns Gateway internals and DB schema, transcriber/renderer owners build their worker consumers and Groq integrations, DevOps owns Terraform/Ansible/Compose/Jenkins/Nagios and Cloudflare Tunnel, frontend owns browser UI. Coordinate shared event or API changes with the other branches by PR.
