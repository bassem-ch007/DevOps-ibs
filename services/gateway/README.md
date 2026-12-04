# Gateway — FastAPI public backend and pipeline coordinator

The Gateway is the **only public backend HTTP service** and the **only application component with PostgreSQL access**. It manages authentication, job creation, durable RabbitMQ dispatch, status/delivery consumers, SMTP email and file cleanup in **one container, one Uvicorn worker**.

Production API: <https://api.lithoapp.online>. Current deployment architecture: [docs/architecture/README.md](../../docs/architecture/README.md). Worker integration: [end-to-end sequence](../../docs/architecture/INTEGRATION.md).

## Component responsibilities

~~~mermaid
flowchart TD
  B[Browser] -->|HTTPS via Tunnel| A[Gateway HTTP]
  A --> AUTH[Auth / sessions]
  A --> UP[Audio validation + ffmpeg]
  A --> JOB[Jobs + transactional outbox]
  AUTH <--> DB[(PostgreSQL)]
  JOB <--> DB
  JOB --> PUB[Outbox publisher]
  PUB --> MQ[(RabbitMQ)]
  MQ --> CONS[q.status and q.delivery consumers]
  CONS --> DB
  CONS --> MAIL[SMTP email supervisor]
  MAIL --> CLEAN[Post-SENT file cleanup]
  UP --- V[(Shared /workspace)]
  CLEAN --- V
~~~

### Inside the Gateway

- **HTTP and auth:** Register, login, me and logout; Argon2 password hashing, signed JWT in a Secure HttpOnly SameSite=Lax cookie, stored server-side sessions and revocation. Mutation requests require trusted Origin and the presence of <code>X-CSRF-Token</code>. This is not a cryptographically bound CSRF token.
- **Upload:** Validate one English audio file (mp3/wav/m4a/flac, max **24,000,000 decimal bytes**), check file signature, normalize with ffmpeg to <code>/workspace/gateway/&lt;job_id&gt;/source.m4a</code>, and commit one <code>jobs</code> row with one initial <code>outbox_events</code> row.
- **Broker:** Async outbox publisher sends <code>audio.ready</code> with confirms; the same process consumes <code>q.status</code> and <code>q.delivery</code>. Stage state is monotonic and events are deduplicated in <code>processed_events</code>.
- **Email:** On valid <code>document.ready</code>, register successful processing and allow the internal SMTP supervisor to send <code>result.md</code> to the user's stored email. Commit email state; clean up all three per-job workspace folders only after <code>SENT</code>.
- **Operational health:** <code>/health/live</code> says the process is alive; <code>/health/ready</code> requires PostgreSQL and separately reports broker availability (a down broker does not force HTTP 503, because the outbox persists work).

## Public API contract

| Method | Path | Result |
|---|---|---|
| POST | <code>/auth/register</code> | 201 user; does not implicitly authenticate |
| POST | <code>/auth/login</code> | 200 user + session cookie |
| GET | <code>/auth/me</code> | Current user / 401 |
| POST | <code>/auth/logout</code> | 204 and cookie removal |
| POST | <code>/jobs</code> | 202 <code>{job_id,status:QUEUED}</code> |
| GET | <code>/jobs/{job_id}</code> | Only that user's job, including stage, status, error and email fields |
| GET | <code>/health/live</code> | 200 alive |
| GET | <code>/health/ready</code> | 200 or 503; separate database and broker checks |

The Gateway has **no Markdown download or preview route**, no arbitrary file access, and no job listing API. See [OpenAPI JSON](openapi.json) and [API summary](../../docs/api/README.md) for the frontend contract.

### Job and email states

A job has status <code>QUEUED</code>, <code>PROCESSING</code>, <code>SUCCEEDED</code> or <code>FAILED</code>, and stage <code>QUEUED</code>, <code>TRANSCRIBING</code>, <code>RENDERING</code> or <code>COMPLETED</code>. Email status is tracked independently as <code>PENDING</code>, <code>SENDING</code>, <code>SENT</code> or <code>FAILED</code>. A successful conversion or render does not imply the mail was accepted; <code>SENT</code> means SMTP acceptance, **not inbox delivery**.

## Database and messaging

The five application tables are <code>users</code>, <code>sessions</code>, <code>jobs</code>, <code>outbox_events</code>, and <code>processed_events</code>. <code>alembic_version</code> is migration metadata, not a sixth business table.

~~~mermaid
erDiagram
  users ||--o{ sessions : has
  users ||--o{ jobs : submits
  jobs ||--o{ outbox_events : publishes
  jobs ||--o{ processed_events : deduplicates
~~~

The Gateway publishes <code>audio.ready</code> and consumes <code>job.status</code> and <code>document.ready</code> through RabbitMQ. Transcriber and Renderer own their Groq tasks and have **no database credentials**. Message payloads are metadata; the three workers share a Docker volume for the actual audio/transcript/Markdown files. See [v1 event contract](../../devops/deployment/EVENT_CONTRACT.md).

### Database initialization is not automatic migration

The production Compose mounts [db/init/01_gateway_schema.sql](db/init/01_gateway_schema.sql) into the Postgres init directory. It runs on **first database volume initialization only**. Existing volumes do not rerun bootstrap SQL after restart. Alembic revisions exist under [migrations](migrations/); the deployed Ansible role does **not** run <code>alembic upgrade head</code>. Plan backups and data migrations explicitly for schema-changing releases.

## Production configuration and deployment

Production runtime values are rendered from Ansible Vault into the VM's root-owned <code>/opt/devops-ibs/runtime/.env</code>. Gateway connects to <code>postgres:5432</code>, <code>rabbitmq:5672</code>, and outbound SMTP; it runs on both Docker <code>edge</code> and <code>backend</code> networks. The tunnel route is <code>api.lithoapp.online</code> → <code>gateway:8000</code>. Only Gateway's port 8000 is exposed to its Docker networks, not published on the guest host interface.

The production allowlist is three HTTPS origins: <code>https://app.lithoapp.online</code>, <code>https://lithoapp.online</code>, and <code>https://www.lithoapp.online</code>. Cookie-based browser access requires frontend <code>credentials: include</code> and the header/origin policy.

The **manual** GitHub Actions backend CI builds/tests the selected service and pushes **only full SHA-tagged images**. Ansible can deploy Gateway only, with either an explicit SHA or <code>image_tag=latest</code> (resolved on the controller to the most recently published SHA). The latter does *not* request a Docker <code>:latest</code> tag. See the [release runbook](../../docs/operations/RELEASES.md).

## Code map

| Code | Responsibility |
|---|---|
| [app/main.py](app/main.py) | FastAPI, middleware, lifespan, health |
| [app/config.py](app/config.py) | Validated environment settings |
| [app/api/routes/auth.py](app/api/routes/auth.py), [app/auth/](app/auth/) | Authentication and session ownership |
| [app/api/routes/jobs.py](app/api/routes/jobs.py) | Audio upload, job status endpoints |
| [app/jobs/audio.py](app/jobs/audio.py) | File validation and ffmpeg normalization |
| [app/jobs/service.py](app/jobs/service.py) | State ordering, status consumption, result validation |
| [app/pipeline.py](app/pipeline.py) | Outbox, RabbitMQ consumers, SMTP, retries and cleanup |
| [app/middleware/](app/middleware/) | CORS, Origin/CSRF header, upload limit |
| [app/monitoring.py](app/monitoring.py) | Read-only aggregate counters for optional monitoring |
| [db/init/](db/init/), [migrations/](migrations/) | Fresh DB bootstrap SQL, Alembic revisions |
| [tests/](tests/) | Unit and contract tests |

## Tests and operational checks

GitHub CI builds the Gateway test Docker target and runs its tests before publishing a runtime image. For local testing the Python project is in [pyproject.toml](pyproject.toml); tests use mocks for DB/broker under [tests/](tests/).

From the **Proxmox Ansible controller**:

~~~bash
source /opt/devops-ibs/ansible-venv/bin/activate
cd /opt/devops-ibs/ansible
ansible app_servers -b -m shell \
  -a 'cd /opt/devops-ibs/runtime && docker compose ps gateway'
ansible app_servers -b -m shell \
  -a 'cd /opt/devops-ibs/runtime && docker compose logs --tail=30 gateway'
curl -fsS https://api.lithoapp.online/health/ready
~~~

The live Gateway SHA <code>8d8f5e80db7124947502e2898798e6bfc4c686ae</code> was confirmed healthy on VM 200, with public readiness HTTP 200 and three accepted CORS preflights, on 2026-12-03. Those facts alone do not prove login, Groq and Gmail work for every production job. No deployed Nagios server, Jenkins pipeline, automatic migration or automatic rollback is evidenced by this repository.

For design history, see [GATEWAY_IMPLEMENTATION.md](GATEWAY_IMPLEMENTATION.md) and [AUTHENTICATION_HANDOFF.md](docs/AUTHENTICATION_HANDOFF.md); source and current contracts take precedence over superseded implementation proposals.
