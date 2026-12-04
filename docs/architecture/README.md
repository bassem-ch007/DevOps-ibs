# Implemented architecture — LithoApp / DevOps-ibs

This page is a **current deployment map**, not a hypothetical cluster. The application consists of a static React SPA deployed to Cloudflare Workers and **three Python backend services** in Docker Compose on a single Ubuntu guest VM (ID 200) under Proxmox. PostgreSQL and RabbitMQ are supporting containers.

## 1. Public request path and application topology

~~~mermaid
flowchart TD
  U[User browser]
  W[Cloudflare Worker: React SPA assets]
  C[Cloudflare edge / HTTPS]
  X[Cloudflare Tunnel connector on edge Docker network]
  G[FastAPI Gateway :8000]
  DB[(PostgreSQL)]
  MQ[(RabbitMQ: pipeline.events)]
  T[Transcriber / Groq Whisper]
  R[Renderer / Groq LLM]
  S[(Shared pipeline_work volume)]
  EMAIL[Gmail SMTP delivery]
  U -->|GET frontend pages| W
  U -->|API requests to api.lithoapp.online| C
  C -->|Tunnel route| X
  X -->|HTTP to gateway:8000| G
  G <-->|SQL: users, sessions, jobs, outbox, events| DB
  G <-->|publish/consume metadata| MQ
  MQ -->|audio.ready| T
  T -->|transcript.ready| MQ
  MQ -->|transcript.ready| R
  T -->|job.status| MQ
  R -->|job.status, document.ready| MQ
  G --- S
  T --- S
  R --- S
  G -->|result.md attachment| EMAIL
~~~

**Important:** The browser downloads the frontend from the Cloudflare Worker, then separately calls <code>https://api.lithoapp.online</code>. The frontend Worker is **not** a proxy hop into the Tunnel. Cloudflare Tunnel terminates its route at the Gateway through the Docker <code>edge</code> network.

### Service responsibilities

| Component | Responsibility | Not responsible for |
|---|---|---|
| Frontend | Login, upload, progress polling, display job/email status | SQL queries, token storage, rendering documents, serving result file |
| Gateway | Auth, upload conversion, SQL job/outbox, broker publication/consumption, SMTP email, cleanup | Groq transcription/rendering |
| Transcriber | RabbitMQ <code>audio.ready</code>, transcribe English audio, persist transcript, publish event/status | SQL, HTTP, SMTP |
| Renderer | RabbitMQ <code>transcript.ready</code>, generate structured Markdown, publish event/status | SQL, HTTP, SMTP |
| PostgreSQL | Five application tables and technical migration state | Message delivery |
| RabbitMQ | v1 events, retry/dead-letter routing | File bytes or job business source of truth |
| Cloudflare | Frontend asset delivery and ingress tunnel | Running the database or processing Groq jobs |

## 2. Physical and virtual infrastructure

~~~mermaid
flowchart TB
  DEV[Operator laptop / WSL]
  P[Proxmox host: lenovo-server]
  API[Proxmox API :8006]
  VM[Ubuntu VM 200: devops-ibs-app]
  D[Docker Compose: devops-ibs]
  DEV -->|Tailscale SSH alias| P
  P -->|Terraform| API
  API -->|VM allocation| VM
  P -->|Ansible SSH as devops| VM
  VM --> D
  D --> G2[Gateway + workers + DB + broker]
~~~

The controller stores Terraform configuration and the Ansible venv/roles under <code>/opt/devops-ibs</code>; the guest stores its application runtime in <code>/opt/devops-ibs/runtime</code>. Terraform is for VM lifecycle, Ansible is for guest configuration/deployment, and Docker Compose is for containers.

## 3. Two Docker bridge networks

~~~mermaid
flowchart LR
  X2[Standalone cloudflared bootstrap] --- E[edge]
  E --- G3[Gateway]
  G3 --- B[backend]
  B --- P3[(PostgreSQL)]
  B --- Q3[(RabbitMQ)]
  B --- T3[Transcriber]
  B --- R3[Renderer]
~~~

- <code>devops-ibs_edge</code> connects Cloudflare Tunnel to the Gateway.
- <code>devops-ibs_backend</code> connects Gateway, PostgreSQL, RabbitMQ and both workers.
- Gateway is the **only application service** attached to both. Neither DB nor broker has a published VM port in the canonical Compose.
- Current standalone cloudflared is attached to <code>edge</code>. The optional <code>cloudflared</code> service under Compose profile <code>public</code> is an alternative connector, not an extra component required for every release.
- Network separation is Docker-level reachability isolation, not an assurance of complete security against host compromise.

## 4. Three flows to understand

1. **User plane:** browser → Cloudflare frontend files; browser → API Tunnel → Gateway; Gateway returns statuses, not Markdown.
2. **Asynchronous work:** Gateway creates SQL job/outbox → RabbitMQ → Transcriber → RabbitMQ → Renderer → RabbitMQ → Gateway email supervisor; file payloads move on the shared volume, not through the broker.
3. **Control/release plane:** WSL/operator → Proxmox → Terraform (VM); GitHub Actions → Docker Hub (immutable SHA images); Proxmox Ansible → VM Compose (manual backend deploy).

Follow the [sequence diagram](INTEGRATION.md), [Compose networks and volumes](../../devops/deployment/README.md), and [release flow](../operations/RELEASES.md).

## Verified deployment snapshot

On 2026-12-03 the Gateway image <code>bassem00/devops-ibs-gateway:8d8f5e80db7124947502e2898798e6bfc4c686ae</code> was observed healthy on VM 200. Public Gateway readiness returned HTTP 200 with database and message broker reported ready. Preflight accepted <code>app</code>, root and <code>www</code> LithoApp origins. These checks do not by themselves establish full end-to-end browser/Gmail acceptance.
