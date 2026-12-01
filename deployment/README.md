# DevOps-ibs — Docker Compose deployment and team contract

This is the **infrastructure contract**, not finished application code. Compose can launch the stack only after developers implement and publish the three Python application images. Nothing here installs Docker on the Proxmox host: run Compose inside the Ubuntu guest provisioned with Terraform and Ansible.

## Architecture

```mermaid
flowchart TB
  User[User browser] --> CF[Cloudflare Worker frontend]
  CF -->|HTTPS auth upload status| Tunnel[Cloudflare Tunnel]
  Tunnel --> API[FastAPI gateway-api]
  API --> DB[(PostgreSQL)]
  API --> V[(ONE shared volume pipeline_work)]
  API -->|audio.ready| Broker[(RabbitMQ pipeline.events)]
  Broker -->|q.transcribe| Transcriber[Python transcriber]
  Transcriber -->|Groq Whisper| Groq[Groq API]
  Transcriber --> V
  Transcriber -->|transcript.ready| Broker
  Broker -->|q.render| Renderer[Python renderer]
  Renderer -->|Groq LLM| Groq
  Renderer --> V
  Renderer -->|document.ready| Broker
  Broker -->|q.delivery| Delivery[Gateway delivery consumer]
  Delivery --> V
  Delivery -->|SMTP TLS with .md| Email[User email]
  Outbox[Gateway outbox publisher] --> Broker
  Outbox --> DB
```

**Delivery only by email.** There is no Markdown preview, direct download, document-fetch endpoint, or browser document URL. Browser polls the gateway for job status; the SMTP worker emails the resulting Markdown attachment to the user's verified registered email address. `COMPLETED` should mean the SMTP server has **accepted** the message (not guaranteed inbox delivery).

## Services and expected Python commands

| Compose service | Image | Required application command |
| --- | --- | --- |
| `gateway-api` | `<namespace>/devops-ibs-gateway:<tag>` | `uvicorn app.main:app --host 0.0.0.0 --port 8000` |
| `gateway-delivery` | Same gateway image | `python -m app.delivery` |
| `gateway-outbox` | Same gateway image | `python -m app.outbox` |
| `transcriber` | `<namespace>/devops-ibs-transcriber:<tag>` | `python -m app.consumer` |
| `renderer` | `<namespace>/devops-ibs-renderer:<tag>` | `python -m app.consumer` |
| `postgres` | `postgres:17-alpine` | Official image |
| `rabbitmq` | `rabbitmq:4-alpine` | Official image |
| `cloudflared` | `cloudflare/cloudflared:latest` | Public-profile tunnel connector |

**Developers must implement the Python modules shown above**, matching these commands, plus the gateway's `GET /health/ready` route (HTTP 200 when ready). Dockerfiles must contain a Python interpreter, non-root runtime users, and dependencies. If entrypoints differ, coordinate Compose edits through a PR. Infrastructure image tags are major-version floating and should be pinned to digests for a hardened deployment.

**Three codebases/images, five application processes.** The gateway has API, SMTP delivery, and outbox publishing runtime modes. Compose does not include Jenkins or Nagios; Ansible manages those as private guest services.

## One shared file volume

The **same Docker named volume** `pipeline_work` is mounted at `/workspace` by `gateway-api`, `gateway-delivery`, `transcriber`, and `renderer`:

```text
/workspace/jobs/<job_uuid>/
├── audio/source.mp3
├── transcript/raw.txt
└── output/result.md
```

Gateway stages the validated audio atomically. Transcriber writes the transcript. Renderer writes validated Markdown. Delivery attaches and sends the final `.md` and, after successful send status is recorded, safely removes that job's temporary files. A cleanup task must handle abandoned jobs, within a team-agreed retention interval. Configure matching UID/GID and directory permissions; sharing one volume **does not** isolate files from other services. Never mount workspace to a public static web server.

PostgreSQL and RabbitMQ have **separate internal named volumes** (`postgres_data` and `rabbitmq_data`); these are not additional application working volumes. The architecture deliberately has no second Proxmox data disk and no separate disaster recovery design.

## Queue and worker contract

All event payloads are small and do not contain raw files, transcripts, Markdown or credentials. Topic exchange: `pipeline.events` (durable). Bindings:

| Event | Queue | Consumer |
| --- | --- | --- |
| `audio.ready` | `q.transcribe` | transcriber |
| `transcript.ready` | `q.render` | renderer |
| `document.ready` | `q.delivery` | gateway-delivery |

The **application team** must implement idempotent RabbitMQ topology declarations (or an initializer), manual ACKs, publisher confirms, retries/DLQ, duplicate-event handling, and a PostgreSQL transactional outbox. Compose does not automatically create exchanges or queues. Outbox publishes each committed stage event; consumers ACK only after durable results are recorded. Do not re-run Groq calls because SMTP failed.

State sequence: `QUEUED -> TRANSCRIBING -> TRANSCRIBED -> RENDERING -> DOCUMENT_READY -> EMAIL_SENDING -> COMPLETED`, with bounded retry/FAILED branches. PostgreSQL is authoritative for state; broker messages are work triggers. SMTP cannot guarantee exactly-once sending after ambiguous network failures.

## API / frontend contract

- `POST /auth/register` (if enabled), `POST /auth/login`, `POST /auth/logout`, `GET /auth/me`
- `POST /jobs`: authenticated multipart audio and allowlisted render type; returns HTTP 202 and `job_id`.
- `GET /jobs/{id}`: authenticated owner-only status, stage, email delivery status and bounded error code. **Never document content.**
- `GET /health/live`, `GET /health/ready` for infrastructure probes.

Cloudflare frontend `https://app.lithoapp.online` sends browser requests to `https://api.lithoapp.online` with `credentials: "include"`. Auth uses Secure HttpOnly host-only JWT cookie, restricted credentialed CORS, CSRF protection, session revocation, and server-side job ownership. SMTP recipient is the authenticated user's verified account email, not an arbitrary upload form value.

## Deployment procedure (Ubuntu VM)

1. Install Docker Engine + Compose v2 plugin using **Ansible** inside the VM. Keep Proxmox OS free of Docker/Jenkins application dependencies.
2. Copy `deployment/.env.example` to `deployment/.env`; replace **all** placeholders with actual values provided from Ansible Vault / Jenkins credentials. No secrets in Git or Docker build arguments. `DATABASE_URL` and `RABBITMQ_URL` must use passwords consistent with the server variables, URL-encoding any special characters.
3. Developers build/push the three application images to Docker Hub using the namespace and immutable tag configured as `DOCKERHUB_NAMESPACE` and `IMAGE_TAG`. Authenticate with `docker login` if repositories are private.
4. Run from repository root:

```bash
docker compose --env-file deployment/.env -f deployment/compose.yaml config --quiet
docker compose --env-file deployment/.env -f deployment/compose.yaml pull
docker compose --env-file deployment/.env -f deployment/compose.yaml up -d
docker compose --env-file deployment/.env -f deployment/compose.yaml ps
```

5. Cloudflare Tunnel is optional for **private testing** and enabled for public service. Configure a Cloudflare public hostname to reach `http://gateway-api:8000` from the connector on the `edge` network, then:

```bash
docker compose --env-file deployment/.env -f deployment/compose.yaml --profile public up -d
```

6. Run smoke tests: API readiness, queue connections and 3 event stages, successful email, job-owner authorization, and controlled worker failure/retry. Inspect logs without dumping user contents: `docker compose --env-file deployment/.env -f deployment/compose.yaml logs --tail 100 gateway-api`.

No database, broker, workers, Jenkins or Nagios ports are published on host interfaces. `expose: 8000` is internal Docker network metadata, not a public port. The Cloudflare tunnel token must be restricted and the public tunnel must point **only** to gateway.

## DevOps roles

- **Terraform** from Tailscale-authorized admin workstation: VM provisioning on Proxmox (Terraform-for-Vagrant substitution remains subject to academic approval).
- **Ansible / Vault**: guest config, daemon installation, Docker Engine, cloudflared configuration, Jenkins, Nagios, scoped runtime secret provisioning.
- **Jenkins** inside VM with one local executor: test → build three separate images → tag by commit SHA → Docker Hub push → Compose pull/up and smoke tests; Wrangler deploys frontend independently.
- **Docker Compose**: app containers, one shared application volume, DB/broker internal volumes, networks, process restart and health checks.
- **Nagios**: VM CPU/RAM/disk, API health, broker queues, PostgreSQL, workers, CI and SMTP delivery failure signals.

**Resource constraint:** Lenovo i5-8350U, 7.5 GiB physical RAM; start with one transcriber and one renderer process, workers at concurrency 1, Jenkins executor 1. Jenkins image builds may compete with active inference jobs. Profile using real memory readings and enforce resource controls if needed.

## Required integration tests before team demo

1. Gateway + two workers all access the **same** mounted `pipeline_work` and can create their own job-path files.
2. Valid upload produces `audio.ready`, `transcript.ready`, and `document.ready`, then an SMTP email attachment.
3. Frontend receives status only and never receives Markdown data.
4. Service crashes/duplicate events recover safely without unbounded Groq processing.
5. Email failure is distinguishable and does not mark job delivered.
6. Unauthorized access, invalid file types, and huge uploads are rejected.
7. Jenkins deploys three versioned images with Docker Hub, and monitoring detects failures.

**Unimplemented at publication:** application code and images, Docker Hub namespace, user-specific credentials, DNS/Tunnel setup, SMTP provider, broker topology, migrations and test coverage. This README defines the deployment contract so frontend/backend developers can implement against it.
