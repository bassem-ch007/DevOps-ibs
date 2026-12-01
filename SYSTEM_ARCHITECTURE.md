# DevOps-ibs — Full System Architecture and Operational Baseline

**Source:** repository `main`, inspected 2026-12-01. This is the **intended integrated architecture as supported by merged source**; implementation is not proof that a production environment works. Read [INTEGRATION_AUDIT.md](INTEGRATION_AUDIT.md) for actual defects, outstanding tests, and release gates.

## 1. Product scope

DevOps-ibs converts an existing uploaded audio file into a Markdown document. An authenticated user chooses `course` (study notes with revision questions) or `discussion` (meeting/discussion notes); Gateway stages the audio, Transcriber uses Groq Whisper, Renderer uses a Groq text model, and Gateway emails `result.md` to the **registered user email address** using SMTP. The browser displays job state and email state only. **No microphone capture, result preview/download, public RabbitMQ, direct worker SQL, self-hosted inference, or extra object storage.**

Frontend target: `https://app.lithoapp.online` (Cloudflare Workers/static site). Gateway API: `https://api.lithoapp.online` via Cloudflare Tunnel, and only the Gateway exposes an HTTP application port behind the tunnel. Tailscale provides private administration. Frontend has not yet been implemented beyond directory/integration documentation.

## 2. Components and responsibility boundaries

| Component | Current code | Responsibility and boundaries |
| --- | --- | --- |
| Gateway | `services/gateway/app` | FastAPI HTTP API, existing JWT-cookie authentication/session persistence, audio staging, owner-only job status, single DB writer, transactional outbox publisher, RabbitMQ `q.status` / `q.delivery` consumers, SMTP with retry |
| Transcriber | `services/transcriber/transcript_service/app` | Reads `audio.ready` from RabbitMQ, obtains audio from shared volume, Groq Whisper, atomically writes transcript, publishes `job.status` and `transcript.ready`; no DB secrets |
| Renderer | `services/renderer/app` | Reads `transcript.ready`, loads transcript, selects server-side `course`/`discussion` policy, invokes Groq LLM, atomically writes Markdown, publishes `job.status` and `document.ready`; no DB secrets |
| PostgreSQL 17 | `deployment/compose.yaml` | Users, sessions, authoritative current jobs, Gateway outbox, processed-event deduplication |
| RabbitMQ 4 | `deployment/compose.yaml` | Durable event queues and DLQs; **transport**, not authoritative job history |
| SMTP provider | external | Accepts Markdown attachment from Gateway; an accepted send is **not** confirmed inbox delivery |
| Cloudflare Tunnel | optional Compose public profile | Outbound-only connector between public API name and Gateway internal port |
| Terraform / Ansible / Jenkins / Nagios | mostly placeholders | Planned VM provisioning, guest config, image CI/CD, system monitoring; not complete |

**Canonical runtime Compose:** `deployment/compose.yaml`. `services/docker-compose.yaml` is an incomplete developer-only draft and must **not** be used as the release deployment definition. Exactly three application services: `gateway`, `transcriber`, `renderer` (plus `postgres`, `rabbitmq`, optional `cloudflared`). The Gateway uses **one Uvicorn worker** because its lifespan starts internal background consumers and publisher; do not scale Uvicorn workers without redesigning supervision.

## 3. Network and deployment topology

```mermaid
flowchart TB
  Browser[Browser on app.lithoapp.online]
  CF[Cloudflare Tunnel]
  Gateway[Gateway FastAPI]
  DB[(PostgreSQL 17)]
  MQ[(RabbitMQ 4)]
  T[Transcriber worker]
  R[Renderer worker]
  FS[(pipeline_work at /workspace)]
  Groq[Groq APIs]
  Mail[SMTP provider]
  Browser -->|HTTPS| CF
  CF -->|Internal HTTP| Gateway
  Gateway <-->|SQL| DB
  Gateway <-->|AMQP| MQ
  T <-->|AMQP| MQ
  R <-->|AMQP| MQ
  Gateway --- FS
  T --- FS
  R --- FS
  T -->|HTTPS Whisper| Groq
  R -->|HTTPS LLM| Groq
  Gateway -->|SMTP TLS| Mail
```

`edge` and `backend` Docker networks are separate. Gateway joins both; PostgreSQL, RabbitMQ, and workers join backend; cloudflared joins edge. **No host `ports:` on the app database or broker.** Docker Compose defines `postgres_data` and `rabbitmq_data` for internal state plus **one application workspace volume** `pipeline_work`.

Work files are deterministic and per job:

```text
/workspace/
  gateway/<job_uuid>/source.<validated-ext>
  transcriber/<job_uuid>/transcript.txt
  renderer/<job_uuid>/result.md
```

The worker implementations rely on these fixed paths and atomic file replacement; RabbitMQ messages never include raw audio, transcript, Markdown, user emails, credentials or untrusted file paths. Shared-volume filesystem permissions must allow the Gateway (currently container root) and worker UID 1000 to exchange files. Secure path resolution and cleanup are mandatory; end-to-end cleanup scheduling is still incomplete.

## 4. PostgreSQL schema and relationships

```mermaid
erDiagram
  users ||--o{ sessions : has
  users ||--o{ jobs : submits
  jobs ||--o{ outbox_events : dispatches
  jobs ||--o{ processed_events : deduplicates
```

**Existing tables, keep all five:**

1. `users`: UUID, normalized unique email, optional full_name, password hash, is_active and timestamps.
2. `sessions`: UUID, user FK, stored token hash, expires_at, revoked_at, created_at. JWT sent as Secure HttpOnly SameSite=Lax cookie. Maintain Sofien's existing auth code/migrations/tests.
3. `jobs`: **one row per audio upload**, FK user_id, render_type, safe audio_filename; current `status=QUEUED|PROCESSING|SUCCEEDED|FAILED` and `stage=QUEUED|TRANSCRIBING|RENDERING|COMPLETED`; error_code; independent `email_status=PENDING|SENDING|SENT|FAILED`, email_error_code, email_attempts, stage_started_at, email_claimed_at, next_email_retry_at, email_sent_at, timestamps.
4. `outbox_events`: immutable logical initial `audio.ready` event ID, job FK, JSONB payload, attempt_count, next_attempt_at, last_error, created_at, published_at; unique(job_id,event_type). It bridges DB commit and RabbitMQ publication; **not a job history log**.
5. `processed_events`: processed event IDs keyed by UUID, FK job ID, event type and timestamp. Used to deduplicate redelivered status and document messages. **Not a business audit trail** and not a replacement for the current jobs row.

**Indexes** (on the branch): `jobs(user_id)`, `jobs(status,stage)`, `jobs(email_status)`, `jobs(user_id,created_at)`, partial `jobs(stage_started_at)` WHERE processing, partial `jobs(next_email_retry_at)` WHERE email pending and job succeeded; `outbox_events(job_id)`, `outbox_events(published_at,next_attempt_at)`, partial `outbox_events(next_attempt_at,created_at)` where unpublished; `processed_events(job_id)`. Test indexes and migrations against PostgreSQL, not by inspection alone.

Alembic revision order: `d24cdd3e9504 → 60b2e346bd0f → 970a1d903dfe → 3c6f7b4d2a11`. **Canonical Compose does not currently run migrations automatically**. DevOps must introduce a controlled, ordered migration step before deploying Gateway; do not recreate historical revisions or run destructive `create_all` at runtime.

## 5. HTTP API and security

- `POST /auth/register`, `POST /auth/login`, `GET /auth/me`, `POST /auth/logout`: implemented Gateway auth.
- `POST /jobs` multipart `audio` and `render_type`, optional `language`; authenticated, 202 after job+outbox commit.
- `GET /jobs/{job_id}`: only owner can see job stage, status, error_code, email status, timestamps; no Markdown bytes.
- `GET /health/live`, `GET /health/ready`: process liveness / DB and broker readiness.

Current Gateway upload limit is 25 MiB with extension allowlist and lightweight signature checking; Transcriber validates real decode through Groq. Gateway's `language` form field currently allows `en/fr/ar/es/de`, **but merged Transcriber is configured to transcribe English only and Renderer writes English only**. This is a real product/API mismatch: restrict the API to English for MVP or agree and implement multilingual behavior end-to-end before public use.

Cookies: Secure, HttpOnly, same-site Lax, host-only, signed JWT backed by DB session; browser uses `credentials: "include"`. CORS exact trusted origin. **Security review needed:** current `X-CSRF-Token` middleware only requires header presence plus trusted Origin; it does not verify a bound CSRF token. Do not bypass or remove it; strengthen by coordinated change if exposed publicly. API ownership checks must hold for every job. Never put credentials in code, logs, worker messages or frontend.

## 6. RabbitMQ exchanges, queue contracts and events

`pipeline.events` is a durable TOPIC exchange. `pipeline.dlx` is a durable DIRECT dead-letter exchange. Each main queue and DLQ is durable **quorum**, and main queues use `x-delivery-limit=2`, `x-dead-letter-exchange=pipeline.dlx`, `x-dead-letter-routing-key=<queue>.dlq` (worker MAX_ATTEMPTS=3). Declarations must match across all publishers and consumers or RabbitMQ raises PRECONDITION_FAILED.

| Event | Queue | Producer | Consumer |
| --- | --- | --- | --- |
| `audio.ready` | `q.transcribe` | Gateway outbox | Transcriber |
| `transcript.ready` | `q.render` | Transcriber | Renderer |
| `job.status` | `q.status` | Both workers | Gateway |
| `document.ready` | `q.delivery` | Renderer | Gateway |

Common envelope `event_id`, `event_type`, `job_id`, `schema_version=1`, `attempt>=1`, `created_at`; `audio.ready` contains `render_type` and `audio_filename`; `transcript.ready` carries `render_type`; `document.ready` needs only envelope/job ID; `job.status` carries `stage`, status STARTED/SUCCEEDED/RETRY_PENDING/FAILED and a bounded error_code. Producers publish persistent messages and wait for publisher confirms; consumers ACK only after safe state changes or downstream confirmed events. Unknown schema → DLQ, not silent drop.

**Important audited distinction:** the merged Transcriber and Renderer **now agree with the shared-contract JSON examples**. Gateway still includes **obsolete extra compatibility keys** `file_path`, `language`, `input_type`, `output_type` in `audio.ready`; Pydantic ignores them under its current default behavior, but remove after contract verification to reduce confusion. The old Gateway handoff text calling the worker contract incompatible is stale.

## 7. End-to-end processing sequence

```mermaid
sequenceDiagram
  autonumber
  actor Browser
  participant Gateway
  participant DB as PostgreSQL
  participant Broker as RabbitMQ
  participant Transcriber
  participant Renderer
  participant SMTP
  Browser->>Gateway: POST /jobs audio and render_type
  Gateway->>Gateway: Validate and stage audio
  Gateway->>DB: BEGIN transaction
  Gateway->>DB: Insert job QUEUED
  Gateway->>DB: Insert pending audio.ready outbox event
  Gateway->>DB: COMMIT transaction
  Gateway-->>Browser: 202 with job_id
  Gateway->>DB: Read due outbox rows
  Gateway->>Broker: Publish persistent audio.ready
  Broker-->>Gateway: Publisher confirm
  Gateway->>DB: Set published_at
  Broker->>Transcriber: Deliver audio.ready
  Transcriber->>Broker: job.status TRANSCRIBING STARTED
  Broker->>Gateway: Deliver status update
  Gateway->>DB: Update same job to PROCESSING
  Transcriber->>Transcriber: Groq Whisper and write transcript
  Transcriber->>Broker: transcript.ready and status SUCCEEDED
  Broker->>Renderer: Deliver transcript.ready
  Renderer->>Broker: job.status RENDERING STARTED
  Broker->>Gateway: Deliver status update
  Gateway->>DB: Update same job stage to RENDERING
  Renderer->>Renderer: Groq render and write result.md
  Renderer->>Broker: document.ready and status SUCCEEDED
  Broker->>Gateway: Deliver document.ready
  Gateway->>Gateway: Verify fixed result.md exists
  Gateway->>DB: Mark completed and record processed event
  Gateway->>DB: Claim pending email
  Gateway->>SMTP: Send Markdown attachment
  SMTP-->>Gateway: SMTP accepted
  Gateway->>DB: Mark email_status SENT
  Browser->>Gateway: GET /jobs/id
  Gateway->>DB: Read job after ownership check
  Gateway-->>Browser: Current stage and email state
```

Different queues are **not globally ordered**. A renderer success status may arrive after `document.ready`; Gateway must apply **monotonic** state transitions and deduplicate by event ID. `jobs.status=SUCCEEDED` means rendering finished and `result.md` is available; `email_status=SENT` means the SMTP provider accepted it. Do not equate these with inbox receipt. Failed SMTP must not rerun inference.

## 8. Failure boundaries to exercise

| Failure | Expected behavior |
| --- | --- |
| SQL commit fails after file staging | No job or outbox, remove failed upload file |
| RabbitMQ unavailable during upload | Job+outbox committed; 202, queued; publisher retries after reconnect |
| Outbox publish confirmed but DB mark fails | Republish possible; Transcriber must be idempotent |
| Worker crashes between file write and publish | Redelivery, stable file detection, confirmed re-publish |
| Worker permanently fails or exhausts attempts | Publish terminal job.status FAILED; Gateway sets stage/code, DLQ signals operations |
| Status messages reordered or duplicated | Never regress a completed job or overwrite terminal success; dedup processed_events |
| Document ready but file missing | Retry bounded and DLQ, never send missing attachment |
| SMTP temporarily fails | Job stays SUCCEEDED; retry email independently |
| SMTP acceptance ambiguous during crash | Retry can duplicate mail; not exactly-once guarantee |
| SQL/broker connectivity lost | Gateway readiness reports dependency state; Nagios alert |
| Stale processing/outbox backlog | Nagios correlates DB current-state counts and RabbitMQ queue metrics |

**Known bug to correct before E2E:** Gateway `app/jobs/service.py` currently accepts `FAILED` for equal-rank stage after `SUCCEEDED` event because stage remains PROCESSING; it also needs proper retry-attempt ordering and explicit recovery semantics. See audit. Further dedup and progress transition tests required.

## 9. DevOps plan and remaining artifacts

**Academic brief:** CI/CD, Dockerfiles, Jenkins, Docker Compose, infrastructure automation (Vagrant is stated in brief; Terraform substitution needs instructor approval), Nagios, documented architecture and pipeline. Current infra folders contain **READMEs only** (plus example `terraform.tfvars.example`): no Terraform `.tf`, Ansible YAML, Jenkinsfile, Nagios configuration, or GitHub workflows is present on audited `main`.

Proxmox planned target from verified example: node `lenovo-server`, template VM 9000, VM 200 `devops-ibs-app`, 4 vCPU, 5 GiB RAM, 65 GiB disk local-lvm, bridge `vmbr0`, Ubuntu guest + guest agent, DHCP. Host resource constraints require a resource-conscious build/deploy approach (especially Jenkins executor count, image builds and the JVM).

**Deployment order to implement:**
1. Agree Terraform vs Vagrant course acceptance and verify Proxmox template, storage/bridge, DHCP, SSH and capacity.
2. Implement Terraform IaC with safe state/least-privilege API user; validate plan from Tailscale operator.
3. Write Ansible/Vault playbooks for VM packages, Docker Engine/Compose, app directories, Jenkins, Nagios, tunnel/token injection and firewall.
4. Choose **one canonical** production Compose: `deployment/compose.yaml`; remove/quarantine incomplete `services/docker-compose.yaml` after owner review. Build/push three images from their **actual build contexts**.
5. Add sequential, one-shot Alembic `upgrade head` deployment before Gateway rollout; verify DB backup/export and rollback plan.
6. Build Jenkins pipeline: lint/tests with service dependencies; Docker builds; tag images by commit SHA; push to Docker Hub; deploy by Compose with secrets; readiness smoke test, rollback image version if needed.
7. Add Nagios: VM, Docker, PostgreSQL, RabbitMQ (queues/unacked/consumers/DLQs), Gateway ready, jobs stuck, outbox age, SMTP failures, Cloudflare tunnel, Jenkins. `docker compose exec -T gateway python -m app.monitoring` provides private aggregate job/dispatch stats; ensure command works in deployment and monitoring agent has least privilege.
8. Test E2E with real disposable PostgreSQL/RabbitMQ and fake SMTP, mocked Groq first; then one controlled real Groq test. Exercise restart/outage, duplicates/out-of-order, job ownership, and sustained load appropriate for host.
9. Publish a final demo runbook and architecture diagram, protect admin routes with Tailscale, and collect screenshots/logged evidence without secrets.

## 10. Where to read

- [INTEGRATION_AUDIT.md](INTEGRATION_AUDIT.md): prioritized discovered issues and verification matrix
- [README.md](README.md): project entry point
- [shared/contracts/README.md](shared/contracts/README.md): cross-service HTTP / event contract
- [services/gateway/GATEWAY_IMPLEMENTATION.md](services/gateway/GATEWAY_IMPLEMENTATION.md): Gateway implementation instructions; review stale pre-merge compatibility notes before treating every statement as current
- [services/gateway/docs/AUTHENTICATION_HANDOFF.md](services/gateway/docs/AUTHENTICATION_HANDOFF.md): existing authentication (preserve it)
- [deployment/README.md](deployment/README.md): canonical deployment instructions, with audit corrections in progress
- [services/transcriber/transcript_service/README.md](services/transcriber/transcript_service/README.md): Transcriber design/code
- [services/renderer/README.md](services/renderer/README.md): Renderer design/code

**Status:** Architecture and most Python services are implemented in Git; operational integration, several Gateway consistency fixes, frontend, and the actual DevOps automation remain to be completed and tested.
