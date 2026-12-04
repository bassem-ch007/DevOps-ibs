# DevOps-ibs / LithoApp

**Audio recording → English transcription → structured Markdown → Gmail attachment**, with an asynchronous backend, containerized workers, and a manually controlled DevOps release process.

**Documentation snapshot:** 2026-12-04. The backend stack is deployed on Ubuntu VM 200 in Proxmox, and the React frontend is deployed as static assets on Cloudflare Workers. **Do not confuse a live deployment with proof that every end-to-end business scenario has passed.** Read the [documentation map](docs/README.md) to find the appropriate guide.

## Start here

| Audience | First document | You will learn |
|---|---|---|
| New contributor | [System architecture](docs/architecture/README.md) | Physical topology, services, two Docker networks, ownership |
| Application developer | [Job integration sequence](docs/architecture/INTEGRATION.md) | How one recording moves from upload to SMTP delivery |
| DevOps / operator | [DevOps implementation](devops/README.md) | What Terraform, Ansible, Compose and GitHub Actions each do |
| Releasing an update | [CI/CD release runbook](docs/operations/RELEASES.md) | Manual builds, per-service SHA deploy, latest resolution, rollback |
| Troubleshooting | [Operational diagnostics](docs/operations/TROUBLESHOOTING.md) | Health, logs, CORS, SQL, connectivity |
| Integrating with the app | [HTTP API](docs/api/README.md) and [event contract](devops/deployment/EVENT_CONTRACT.md) | Auth, upload/job status, RabbitMQ wire fields |
| Understanding original decisions | [Approved PRD](PRD.md) | Scope, requirements and historical academic concerns |

## What the product does

A registered user uploads one existing English audio file (<code>.mp3</code>, <code>.wav</code>, <code>.m4a</code> or <code>.flac</code>, maximum **24,000,000 bytes**) and selects <code>course</code> or <code>discussion</code>. The Gateway normalizes the recording to <code>source.m4a</code>, commits a job with a transactional outbox, and publishes the work to RabbitMQ. Transcriber calls Groq Whisper and writes <code>transcript.txt</code>; Renderer calls Groq's text model and writes <code>result.md</code>. Gateway persists status, emails the Markdown attachment to the registered user and cleans up temporary files only after mail-server acceptance. The frontend shows job/email state **without previewing or downloading Markdown**.

~~~mermaid
flowchart LR
  B[Browser] -->|Frontend pages| F[Cloudflare Worker assets]
  B -->|API via Cloudflare Tunnel| G[FastAPI Gateway]
  G <-->|job data| DB[(PostgreSQL)]
  G -->|audio.ready| Q[(RabbitMQ)]
  Q --> T[Transcriber]
  T -->|transcript.ready| Q
  Q --> R[Renderer]
  R -->|document.ready + status| Q
  Q -->|q.status + q.delivery| G
  G -->|result.md via SMTP| EMAIL[Gmail]
  G --- V[(pipeline_work)]
  T --- V
  R --- V
~~~

## Responsibility map

| Part | Responsibility | Implementation |
|---|---|---|
| Frontend | Session-aware React SPA, uploads, progress, status UI | [frontend/](frontend/README.md) |
| Gateway | Authentication, upload normalization, PostgreSQL, outbox, RabbitMQ consumers, Gmail/cleanup | [services/gateway/](services/gateway/README.md) |
| Transcriber | <code>audio.ready</code> → Groq Whisper → <code>transcript.ready</code> | [service](services/transcriber/transcript_service/README.md) |
| Renderer | <code>transcript.ready</code> → Groq text model → <code>document.ready</code> | [service](services/renderer/README.md) |
| Infrastructure | Proxmox VM via Terraform | [Terraform](devops/infra/terraform/README.md) |
| Guest configuration / backend CD | Ansible on Proxmox (Vault, Docker, selected release) | [Ansible](devops/ansible/README.md) |
| Containers | PostgreSQL, RabbitMQ, three app services, optional cloudflared | [Compose](devops/deployment/README.md) |
| CI and frontend delivery | Manual GitHub Actions, Docker Hub immutable SHA tags, Wrangler Worker deployment | [Release runbook](docs/operations/RELEASES.md) |

## Deployed endpoints and boundaries

- Frontend: <https://app.lithoapp.online> (also root and <code>www</code> custom domains configured in Cloudflare).
- Public API: <https://api.lithoapp.online>; <code>/health/ready</code> checks PostgreSQL and reports broker status.
- Backend: Proxmox <code>lenovo-server</code> → Ubuntu guest <code>devops-ibs-app</code> (VM 200) → Docker Compose.
- Only Gateway is on both <code>edge</code> and <code>backend</code> Docker bridge networks. Workers have no application database credentials.
- Cloudflare Tunnel currently uses an existing standalone connector on <code>devops-ibs_edge</code>; the Compose <code>public</code> profile is an optional alternative.

## Delivery strategy and verified evidence

The backend CI workflow is **manually dispatched** for one service or all services; tests gate Docker Hub publication under the **full Git commit SHA only**. The operator separately synchronizes the automation on Proxmox and runs Ansible CD. For example, <code>deploy_service=gateway image_tag=latest</code> means **Ansible resolves the newest published SHA on Docker Hub, then pins it**, not that Docker pulls <code>:latest</code>. Other service versions stay pinned. The frontend has a separate manually dispatched Cloudflare Worker deployment workflow.

**Observed on 2026-12-03:** successful Gateway-only Ansible CD, deployed Gateway image <code>8d8f5e80db7124947502e2898798e6bfc4c686ae</code> healthy, public readiness HTTP 200 with database and broker ready, and three accepted browser CORS preflights (<code>app</code>, root, <code>www</code>). Full browser authentication, Groq processing and Gmail delivery should be independently tested as part of end-to-end release acceptance.

**Not an implemented pipeline:** Jenkins, a Nagios server, automatic GitHub-to-VM CD, automatic Alembic migration and automatic rollback. The original PRD also records Vagrant and frontend Docker-image academic requirements; those are not substitutes for what currently runs.

## Working with the repository

Contribute in topic branches and coordinate changes to [wire contracts](devops/deployment/EVENT_CONTRACT.md), [Compose](devops/deployment/compose.yaml), and public API with all affected owners. Keep secrets, Vault password files, runtime <code>.env</code> and Terraform state outside Git. Documentation changes must describe reality accurately and not quietly change service configuration or release behavior.
