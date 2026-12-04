# HTTP API and event interfaces

The **only public backend HTTP API** belongs to [FastAPI Gateway](../../services/gateway/README.md), via <https://api.lithoapp.online>. There is no direct browser connection to PostgreSQL, RabbitMQ, Transcriber or Renderer. The React frontend is published to a separate Cloudflare Worker.

## Browser endpoints

| Method | Path | Responsibility | Response |
|---|---|---|---|
| POST | <code>/auth/register</code> | Create account | 201 user identity; does not log in |
| POST | <code>/auth/login</code> | Validate password, create stored session | 200 user + Secure HttpOnly access_token cookie |
| GET | <code>/auth/me</code> | Validate logged-in session | 200 user or 401 |
| POST | <code>/auth/logout</code> | Revoke session / clear cookie | 204 |
| POST | <code>/jobs</code> | Validate audio, convert to m4a, commit job+outbox | 202 queued + job_id |
| GET | <code>/jobs/{job_id}</code> | Read only the logged-in user's job | Status/stage/email fields; 404 on unknown/foreign job |
| GET | <code>/health/live</code> | Process liveness | 200 alive |
| GET | <code>/health/ready</code> | PostgreSQL readiness; broker informational | 200 ready or 503 if DB unavailable |

Upload limits: one English <code>.mp3</code>, <code>.wav</code>, <code>.m4a</code> or <code>.flac</code>, maximum **24,000,000 decimal bytes**, <code>render_type=course|discussion</code>. The API returns job/email status; there is **no user-facing Markdown preview or download endpoint**. The result is emailed as an attachment to the account's registered address.

The source-of-truth implementation is [Gateway routes](../../services/gateway/app/api/routes/) and its checked-in [OpenAPI JSON](../../services/gateway/openapi.json). Use that schema and tests for exact payload fields/errors, rather than copying a historical handoff example.

## Authentication and browser CORS

The frontend includes <code>credentials: include</code> in HTTP requests. Browser POST requests need an allowed <code>Origin</code> and the <code>X-CSRF-Token</code> header. This is a **header presence check**, not a cryptographically bound CSRF token; do not overstate its strength. The current production allowlist includes:

~~~text
https://app.lithoapp.online
https://lithoapp.online
https://www.lithoapp.online
~~~

The Vite build for production sets <code>VITE_API_URL=https://api.lithoapp.online</code>. See [Frontend guide](../../frontend/README.md) and [CORS troubleshooting](../operations/TROUBLESHOOTING.md).

## Worker-to-worker interface (not HTTP)

| Routing key | Queue | Producer → consumer | Shared artifact |
|---|---|---|---|
| <code>audio.ready</code> | <code>q.transcribe</code> | Gateway → Transcriber | <code>gateway/&lt;job_id&gt;/source.m4a</code> |
| <code>transcript.ready</code> | <code>q.render</code> | Transcriber → Renderer | <code>transcriber/&lt;job_id&gt;/transcript.txt</code> |
| <code>job.status</code> | <code>q.status</code> | Workers → Gateway | Job status fields in PostgreSQL |
| <code>document.ready</code> | <code>q.delivery</code> | Renderer → Gateway | <code>renderer/&lt;job_id&gt;/result.md</code> |

Read [EVENT_CONTRACT.md](../../devops/deployment/EVENT_CONTRACT.md) for schema v1 fields, quorum queues, DLQs, retries and idempotency. Event messages carry only metadata; file bytes live on <code>pipeline_work</code>.

## API acceptance is not an integration test

A 200 response from <code>/health/ready</code> and three successful CORS preflights were observed on 2026-12-03. Verify actual cookie login, upload, job transitions, Groq calls and mail attachment independently before declaring a complete end-to-end test.
