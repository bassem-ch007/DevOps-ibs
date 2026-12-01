# DevOps-ibs — Product Requirements Document (Approved Baseline)
**Version:** 1.0 — 2026-12-02 | **Status:** 32/32 integration decisions approved; implementation and acceptance NOT complete.
**Source precedence:** (1) 32 explicit user decisions (Q1–Q32); (2) actual merged main code; (3) shared/contracts and existing architecture; (4) academic Project description.pdf; (5) unanswered question inventory devops_questions(1).txt. Where sources conflict, record a gap rather than invent approval.
**Related docs:** [Validation](docs/prd/VALIDATION_AND_GAPS.md) · [Requirements decisions](docs/prd/DECISION_REGISTER.md) · [Product & frontend](docs/prd/PRODUCT_FRONTEND.md) · [Gateway & auth](docs/prd/GATEWAY_AUTH_UPLOAD.md) · [Messaging & workers](docs/prd/MESSAGING_WORKERS.md) · [Data & lifecycle](docs/prd/DATA_DELIVERY.md) · [Platform](docs/prd/INFRASTRUCTURE_DEPLOYMENT.md) · [CI/CD](docs/prd/CICD_SECURITY.md) · [Monitoring](docs/prd/MONITORING.md) · [Acceptance](docs/prd/ACCEPTANCE_PLAN.md).
## Product objective
An authenticated user submits one existing English-language audio file and chooses `course` or `discussion`. The FastAPI Gateway persists a job and an outbox event; Groq Whisper transcribes; the Groq Renderer produces structured Markdown; Gateway delivers `result.md` as a Gmail SMTP attachment to the registered email. The browser shows job stage, status, error codes and email delivery status, but **never previews or downloads Markdown**. Work continues independently of the browser.
## In-scope MVP
- One-file multipart upload; `.mp3`, `.wav`, `.m4a`, `.flac`; maximum exactly **24,000,000 bytes**, HTTP 413 on overflow; English only.
- Render policies `course` and `discussion`; secure per-job shared paths and atomic files.
- FastAPI auth and sessions **unchanged**: Argon2, JWT HS256 via secure HttpOnly cookie, existing Origin/header CSRF measures; owner-only job status. A dedicated CSRF token is *not* added in MVP.
- PostgreSQL exactly **five business tables**: users, sessions, jobs, outbox_events, processed_events. Keep records indefinitely for MVP. No automatic Alembic migrations.
- RabbitMQ exchanges `pipeline.events` topic + `pipeline.dlx` direct, four quorum processing queues + four corresponding DLQs; preserve all existing event fields, including the Gateway's compatibility fields and schema_version 1.
- Three total processing attempts with bounded backoff; publisher confirms, delayed retry, terminal FAILED status before DLQ where job ID is known; at-least-once replay with idempotency.
- Gateway hosts the status/delivery consumers, outbox publisher and asynchronous Gmail SMTP supervisor; SMTP retries do not redo Groq work. Gmail acceptance, not inbox delivery, means SENT.
- Automatic retryable removal of the audio, transcript and Markdown only **after** email SENT is committed. Do not delete files needed by incomplete, failed or pending-email jobs.
- One Gateway, one Transcriber, one Renderer on one Proxmox Ubuntu VM; worker concurrency one each; existing runtime users retained, permission fixes only if needed.
- One canonical Compose at `deployment/compose.yaml`; retire `services/docker-compose.yaml`. Terraform Proxmox provisioning, Ansible Vault/configuration, Jenkins Credentials/CI/CD, Docker Hub commit-SHA images, Nagios independent SQL aggregate views plus RabbitMQ read-only management.
- Manual end-to-end and resilience acceptance; Jenkins mandatory unit tests and successful Docker builds only.
## Required user experience
Users authenticate, upload valid audio with render type, receive 202 with job ID, poll their own job, see QUEUED/PROCESSING/SUCCEEDED/FAILED and QUEUED/TRANSCRIBING/RENDERING/COMPLETED stages, see email PENDING/SENDING/SENT/FAILED and safe error codes. Completed documents are delivered only by email. Do not imply percentage progress or time estimate without separate approval.
## System sequence
```mermaid
sequenceDiagram
  participant U as Browser
  participant G as Gateway
  participant DB as PostgreSQL
  participant MQ as RabbitMQ
  participant T as Transcriber
  participant R as Renderer
  participant M as Gmail
  U->>G: POST /jobs (authenticated, English audio, render_type)
  G->>DB: Atomic job + audio.ready outbox
  G-->>U: 202 QUEUED + job_id
  G->>MQ: audio.ready (publisher confirm)
  MQ->>T: audio.ready
  T->>MQ: job.status / transcript.ready
  MQ->>R: transcript.ready
  R->>MQ: job.status / document.ready
  MQ->>G: status and document.ready
  G->>DB: Idempotent state transitions
  G->>M: SMTP attachment result.md
  M-->>G: Accepted or ambiguous/error
  G->>DB: Commit email SENT or retry
  G->>G: Retryable cleanup after SENT
  U->>G: GET /jobs/{id}
```
The broker carries JSON metadata, not raw audio or Markdown. Workers do not receive application DB credentials; the dedicated Nagios observer is read-only.
## High-priority delivery gaps (not falsely marked complete)
1. **Academic compliance:** supplied project brief explicitly mandates **Vagrant**; Q30 selected Terraform. Obtain instructor approval or implement a Vagrant demonstration. Also the academic brief mandates a **containerized frontend**; the current frontend directory is only a skeleton and describes Cloudflare Workers hosting. Decide/deploy a compliant container without silently changing the approved app design.
2. **Fresh DB:** Q28 selected PostgreSQL's `/docker-entrypoint-initdb.d` schema bootstrap + `pg_isready` health on a fresh volume, with NO separate schema verification; current Compose lacks the init SQL mount. A healthy DB does not prove tables exist; preserve this accepted risk and test initial bootstrap manually.
3. **Upload drift:** currently eight formats, 25 MiB, multi-language form. Must enforce 4 formats, 24,000,000 bytes, English-only.
4. **State ordering:** current Gateway rank-based transition is insufficient to prevent late same-stage failure; implement Q8 state machine without changing current event payload shape. Reconcile retry-attempt identity and duplicate IDs with Q13/Q16.
5. **Mail & files:** SMTP loop exists; Gmail settings, ambiguous retry acceptance, safe cleanup and terminal replay guards need validation.
6. **Nagios:** aggregate SQL monitoring views/read-only role and RabbitMQ management read-only user require implementation. Current rabbitmq image is non-management `rabbitmq:4-alpine`.
7. **CI/CD & infrastructure:** Terraform .tf, Ansible playbooks/Vault, Jenkinsfile, Nagios checks, frontend, real live E2E results absent at the static audit.
8. **Legacy docs conflicting:** older Notion Chatgpt PRD describes frontend Markdown downloads, worker DB access, separate Gateway delivery container; these are superseded and must not be implemented.
## Non-goals and open decisions
No gRPC requirement has been approved; RabbitMQ is the existing communication path. No download endpoint, WebSocket, automatic stale-job republish, auto DB cleanup, or auto Alembic on boot. Registration verification/reset/profile, audio duration, checksum, dedup by file hash, account deletion, API paging/history, frontend framework, backup/restore RPO, and TLS details for internal services remain **unanswered in the supplied questionnaire**. They are not approved by completing 32 questions.
## Definition of done
The application meets the scope, user-facing frontend exists and is containerized or an academic deviation is approved, all mandatory Jenkins unit/build gates pass, deployment starts from fresh state, Nagios produces real check results, and **manual** functional and resilience tests recorded in [Acceptance](docs/prd/ACCEPTANCE_PLAN.md) pass. Documentation-only commits do not prove functional validation.
