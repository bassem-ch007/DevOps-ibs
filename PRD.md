# DevOps-ibs — approved product architecture and team handoff
**Approved baseline:** 2026-12-02. **Status:** specifications agreed; implementation and live release acceptance NOT yet complete.

## What the application does
A user logs in, uploads one existing **English** audio recording (.mp3, .wav, .m4a, .flac; max **24,000,000 decimal bytes**) and chooses `course` or `discussion`. FastAPI Gateway writes audio and a transactional PostgreSQL job+outbox, publishes `audio.ready` through RabbitMQ. Transcriber (Groq Whisper) creates `transcript.txt`; Renderer (Groq LLM) creates `result.md`; Gateway updates job/email states, sends **Gmail SMTP** attachment to the registered address and safely removes files *after* `email_status=SENT` commits. Frontend displays only job and email status, **no Markdown preview/download**.

## Architecture
```mermaid
flowchart TD
  U[Browser frontend] -->|cookie-auth HTTPS| G[Gateway]
  G <-->|business SQL| DB[(PostgreSQL: 5 tables)]
  G -->|audio.ready| MQ[(RabbitMQ)]
  MQ -->|q.transcribe| T[Transcriber / Groq Whisper]
  T -->|transcript.ready| MQ
  MQ -->|q.render| R[Renderer / Groq LLM]
  R -->|job.status + document.ready| MQ
  T -->|job.status| MQ
  MQ -->|q.status + q.delivery| G
  G -->|SMTP TLS result.md| E[Gmail]
  G --- W[(pipeline_work shared volume)]
  T --- W
  R --- W
```
One Gateway (one Uvicorn worker), one Transcriber (concurrency=1), one Renderer (concurrency=1) on a single Proxmox Ubuntu VM with PostgreSQL and RabbitMQ containers. Gateway internal async outbox, consumers and SMTP supervisor — **no separate delivery container**. Workers have no database credentials; Nagios independently reads restricted aggregate SQL views and RabbitMQ read-only management API. One canonical Compose at `devops/deployment/compose.yaml`. Terraform manages VM, Ansible/Vault guest config+secrets, Jenkins Credentials/image builds and Docker Hub commit-SHA images, Nagios alerts. No automatic Alembic; fresh PostgreSQL volume initializes schema through approved SQL entrypoint scripts and gates with pg_isready (availability, not schema verification). PostgreSQL five application tables: users, sessions, jobs, outbox_events, processed_events; no automatic deletion of DB rows.

RabbitMQ existing event schema version 1 and compatibility fields are **preserved**. Topic `pipeline.events`, direct DLX `pipeline.dlx`; q.transcribe, q.render, q.status, q.delivery with four DLQs, durable quorum, x-delivery-limit 2; three total attempts and bounded backoff, confirmed FAILED before DLQ for identifiable work, at-least-once replay. Strict monotonic status/attempt ordering prevents stale failures; status RETRY_PENDING remains PROCESSING. No automatic stuck-job recovery. Existing auth/CSRF code remains unchanged, with documented CSRF limitation. SMTP Gmail smtp.gmail.com:587 STARTTLS; stale SENDING retries may produce rare duplicate mail; SENT means provider acceptance, not inbox arrival.

## Where each team must work (authoritative local documents)
| Owner / directory | Service or subsystem requirements | Implementation correction list |
|---|---|---|
| Gateway — `services/gateway/` | [SERVICE_SPEC](services/gateway/SERVICE_SPEC.md) | [CORRECTIONS](services/gateway/CORRECTIONS.md) |
| Transcriber — `services/transcriber/` | [SERVICE_SPEC](services/transcriber/SERVICE_SPEC.md) | [CORRECTIONS](services/transcriber/CORRECTIONS.md) |
| Renderer — `services/renderer/` | [SERVICE_SPEC](services/renderer/SERVICE_SPEC.md) | [CORRECTIONS](services/renderer/CORRECTIONS.md) |
| Frontend — `frontend/` | [SERVICE_SPEC](frontend/SERVICE_SPEC.md) | [CORRECTIONS](frontend/CORRECTIONS.md) |
| Compose/DevOps — `devops/deployment/` | [SYSTEM_SPEC](devops/deployment/SYSTEM_SPEC.md) | [CORRECTIONS](devops/deployment/CORRECTIONS.md) |
| Terraform — `devops/infrastructure/terraform/` | [SPEC](devops/infrastructure/terraform/SPEC.md) | [CORRECTIONS](devops/infrastructure/terraform/CORRECTIONS.md) |
| Ansible — `devops/infrastructure/ansible/` | [SPEC](devops/infrastructure/ansible/SPEC.md) | [CORRECTIONS](devops/infrastructure/ansible/CORRECTIONS.md) |
| Nagios — `devops/infrastructure/monitoring/` | [SPEC](devops/infrastructure/monitoring/SPEC.md) | [CORRECTIONS](devops/infrastructure/monitoring/CORRECTIONS.md) |
| Jenkins / Docker Hub | [CICD](devops/deployment/CICD.md) | [Deployment corrections](devops/deployment/CORRECTIONS.md) |
| Cross-system evidence | [Manual acceptance plan](devops/deployment/ACCEPTANCE.md) | [Shared wire contract](devops/deployment/EVENT_CONTRACT.md) |

## Integration and ownership rules
Each collaborator reads their own `SERVICE_SPEC.md`/`SPEC.md`, fixes items from `CORRECTIONS.md`, and coordinates changes to `devops/deployment/EVENT_CONTRACT.md` or Compose with other owners. Preserve existing auth, worker processing, user boundaries and the v1 wire fields; no unrelated refactoring. Work in feature branch; submit PR into main; never overwrite parallel changes. Specifications are target behavior, not evidence of tests passing.

## Open/compliance concerns
Academic assignment explicitly mentions **Vagrant** and containerized frontend. Q30 chooses Terraform; Vagrant substitution requires instructor approval or a Vagrant demonstration. Frontend implementation remains incomplete and a frontend Docker artifact must be delivered or explicitly exempted. Other questionnaire questions (account password reset, audio duration, SHA file dedup, job list, cancellation, gRPC, backup RPO, UI framework) were **not** agreed; do not fabricate requirements.

## Definition of ready for DevOps work
Gateway and workers meet their local correction specifications, canonical Compose is consistent, fresh Postgres init is implemented, and manually executed [acceptance tests](devops/deployment/ACCEPTANCE.md) demonstrate normal pipeline and fault recovery. Jenkins **only requires unit tests and successful Docker builds**, not automatic live Groq/Gmail integration tests. Never claim operational validation from markdown alone.

**Notion approved reference:** [DevOps-ibs current PRD](https://app.notion.com/p/42950d342a3c817fa3cfc22576debb6c).
