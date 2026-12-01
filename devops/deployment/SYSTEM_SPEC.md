# Deployment — canonical Compose and system integration
**Owner:** DevOps team. **Approved baseline, not deploy-ready.** Source of truth runtime definition: [compose.yaml](compose.yaml). Backend service targets: [Gateway](../../services/gateway/SERVICE_SPEC.md), [Transcriber](../../services/transcriber/SERVICE_SPEC.md), [Renderer](../../services/renderer/SERVICE_SPEC.md), [Frontend](../../frontend/SERVICE_SPEC.md). Code-vs-requirements: [CORRECTIONS.md](CORRECTIONS.md).
## Runtime topology
One Proxmox Ubuntu VM. Exactly one Gateway Uvicorn worker (FastAPI + own outbox/pipeline/SMTP), one Transcriber and one Renderer with concurrency/prefetch one job each; PostgreSQL 17; RabbitMQ 4; optional cloudflared public profile. Frontend is user-facing at app.lithoapp.online and must have an academic container deliverable or instructor-approved deviation. Jenkins/Nagios can be configured by Ansible separately, not additional business-service workers.
```mermaid
flowchart LR
  UI[Frontend / Browser] -->|HTTPS cookie, upload, job status| CF[Cloudflare Tunnel]
  CF --> GW[Gateway FastAPI]
  GW <-->|SQL read write| DB[(PostgreSQL)]
  GW <-->|RabbitMQ events| MQ[(RabbitMQ)]
  MQ -->|audio.ready| T[Transcriber]
  T -->|transcript.ready| MQ
  MQ -->|transcript.ready| R[Renderer]
  R -->|document.ready, job.status| MQ
  T -->|job.status| MQ
  MQ -->|q.status + q.delivery| GW
  GW -->|SMTP STARTTLS result.md| GM[Gmail]
  GW --- FS[(pipeline_work)]
  T --- FS
  R --- FS
```
## Networking
Compose `edge`: cloudflared + gateway; `backend`: gateway, workers, PostgreSQL, RabbitMQ. Only Gateway is publicly routed via tunnel; no host ports exposed for DB/broker/Nagios. Outbound Groq HTTPS from workers and smtp.gmail.com:587 STARTTLS from Gateway. Tailscale is private management of Proxmox/VM.
## Files and state
Exactly one shared app volume `pipeline_work` → `/workspace` in all three applications; paths gateway/<job>/source.<ext>, transcriber/<job>/transcript.txt, renderer/<job>/result.md. PostgreSQL `postgres_data` and RabbitMQ `rabbitmq_data` distinct volumes. Keep existing user identities (Gateway currently root, workers UID 1000); repair permissions **only if tests show issues**. Gateway cleans all three job files after `email_status=SENT` DB commit, retried idempotently; database rows retained indefinitely for MVP.
## RabbitMQ
Topic exchange `pipeline.events`; direct DLX `pipeline.dlx`; durable quorum queues `q.transcribe,q.render,q.status,q.delivery` plus four matching `.dlq` queues; x-delivery-limit=2. Schema v1, including legacy Gateway `audio.ready` fields. Three processing attempts with bounded backoff; confirmed FAILED before DLQ for identifiable jobs; invalid unidentifiable message directly DLQ; no gRPC.
## PostgreSQL start
Fresh **empty** `postgres_data` volume → official image executes **approved SQL** in `/docker-entrypoint-initdb.d`, provisioning exactly five application tables + needed indexes/constraints. `pg_isready` health then Gateway start. **No Alembic migration job, automatic Alembic upgrade, create_all, or separate schema-verification service**. `pg_isready` does not validate schema; initialized volume never reruns init scripts. Any future schema change needs controlled plan, not hidden boot-time DDL.
## Gmail and failure handling
Gateway performs asynchronous sending internally (no separate delivery container/queue). Gmail smtp.gmail.com port 587 STARTTLS, dedicated App Password injected securely, 3 attempts, stale SENDING recovery; SMTP accepted is SENT, rare duplicate possible on crash. Broker outage: Gateway persists job/outbox, returns 202; ensure ingress can reach Gateway despite broker-readiness policy. Retain source/outputs until Gmail SENT.
## Delivery from CI/CD
Canonical deployment images: `$DOCKERHUB_NAMESPACE/devops-ibs-{gateway,transcriber,renderer}:$IMAGE_TAG` where IMAGE_TAG is an immutable Git commit SHA shared across all three. Jenkins mandatory unit tests and Docker build success before push; Ansible deploys controlled tag through Compose; rollback deploys earlier tag. Full Groq/Gmail, broker, DLQ, cleanup and Nagios tests **manual**; see [ACCEPTANCE.md](ACCEPTANCE.md).
## Dependencies and management
Terraform provisions VM through Proxmox API, Ansible installs/configures Docker/Compose and loads Vault-protected secrets, Jenkins handles CI/CD credentials and builds, Nagios independently monitors SQL aggregate views and RabbitMQ read-only management API (private). No implementation claims until tested.
## Academic constraints
Original assignment demands Vagrant plus a containerized frontend. Terraform was deliberately chosen instead of Vagrant; instructor approval or alternate Vagrant demonstration is **not established**. Frontend container also outstanding. Do not state academic compliance until resolved.
