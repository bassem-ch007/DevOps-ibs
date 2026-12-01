# DevOps-ibs — Docker Compose contract (three application services)

This README describes the **current simplified Compose baseline**, not a claim that the Python code or Docker Hub images already exist. Runtime target: the Ubuntu VM on Lenovo Proxmox. Docker must not be installed on the Proxmox hypervisor.

## What runs?

There are **exactly three application containers**: `gateway`, `transcriber`, and `renderer`. The gateway handles HTTP authentication/upload/status **and** consumes the completed-document event to send SMTP email. There is **no gateway-delivery container and no gateway-outbox container**.

There are also three infrastructure containers: `postgres`, `rabbitmq`, and optionally `cloudflared` under the `public` profile. Jenkins and Nagios will be managed separately by Ansible on the VM.

```mermaid
flowchart TB
  Browser[Browser on Cloudflare Workers frontend] -->|HTTPS| Tunnel[Cloudflare Tunnel]
  Tunnel --> G[Gateway FastAPI + internal delivery consumer]
  G --> DB[(PostgreSQL)]
  G --> MQ[(RabbitMQ)]
  G <--> V[(ONE shared pipeline_work volume)]
  MQ -->|audio.ready| T[Transcriber]
  T -->|Whisper API| Groq[Groq]
  T <--> V
  T -->|transcript.ready| MQ
  MQ -->|transcript.ready| R[Renderer]
  R -->|Groq LLM| Groq
  R <--> V
  R -->|document.ready| MQ
  MQ -->|document.ready| G
  G -->|SMTP TLS attachment| Email[Registered user's email]
```

The frontend receives job progress and email status, **never the generated Markdown**. No download endpoint or Markdown preview. `COMPLETED` means the SMTP provider accepted the message, not guaranteed arrival in the inbox.

## Three codebases, three app containers

| Compose name | Docker Hub image | Command and responsibilities |
| --- | --- | --- |
| `gateway` | `<namespace>/devops-ibs-gateway:<tag>` | `uvicorn app.main:app --host 0.0.0.0 --port 8000 --workers 1`; FastAPI API plus internally managed background RabbitMQ consumer for `document.ready`, SMTP delivery and job reconciliation |
| `transcriber` | `<namespace>/devops-ibs-transcriber:<tag>` | `python -m app.consumer`; consumes `audio.ready`, calls Groq Whisper, saves transcript, publishes `transcript.ready` |
| `renderer` | `<namespace>/devops-ibs-renderer:<tag>` | `python -m app.consumer`; consumes `transcript.ready`, validates LLM output, writes Markdown, publishes `document.ready` |

**Gateway engineering requirement:** implement an asynchronous consumer with supervised startup/shutdown in the FastAPI application's lifespan, with reconnect handling, bounded concurrency, and no blocking synchronous SMTP call on the HTTP event loop. Use `--workers 1` so exactly one consumer is launched. Before scaling web workers, decouple consumer ownership or add a safe leader-election/consumer-claim strategy.

**Important reliability tradeoff:** Removing the independent outbox publisher container does **not** mean the transactional outbox was for logging. The outbox prevents jobs being lost if a process commits PostgreSQL state but crashes before publishing to RabbitMQ. For this simplified three-container design, the **gateway and each worker must own publishing/reconciliation internally**, including replay of unpublished outbox records after reconnect/restart. Alternatively, accept a documented loss window for an academic proof of concept. RabbitMQ's own data volume preserves broker state but **cannot recover a job event never published to RabbitMQ**. Logs are not a replacement for reliable message publishing.

RabbitMQ queues/bindings and dead-letter behavior must be declared idempotently by application code. Compose only starts the broker.

## One shared Docker volume, three distinct workspaces

**Exactly one shared application named volume:** `pipeline_work`. Each application container mounts the same physical volume at `/workspace`, while writing to its **own subdirectory**:

```text
/workspace/
├── gateway/
│   └── <job_uuid>/
│       └── source.mp3        # gateway writes validated audio
├── transcriber/
│   └── <job_uuid>/
│       └── transcript.txt    # transcriber writes raw text
└── renderer/
    └── <job_uuid>/
        └── result.md         # renderer writes final file
```

| Container | Work directory environment variable | Writes | Reads |
| --- | --- | --- | --- |
| gateway | `GATEWAY_WORK_DIR=/workspace/gateway` | Gateway upload area | `/workspace/renderer/<job_id>/result.md` for SMTP |
| transcriber | `TRANSCRIBER_WORK_DIR=/workspace/transcriber` | Raw transcript area | `/workspace/gateway/<job_id>/source.mp3` |
| renderer | `RENDERER_WORK_DIR=/workspace/renderer` | Final Markdown area | `/workspace/transcriber/<job_id>/transcript.txt` |

These variables are **contracts the application developers must implement**; Compose cannot enforce that an application writes only within its assigned subfolder. All three containers technically have access to the whole volume. Use job UUIDs, shared file permissions, non-root users, safe path validation and atomic writes. The gateway deletes the three job-specific folders after safe SMTP acceptance and database status recording, with a periodic cleanup task for abandoned jobs.

The `postgres_data` and `rabbitmq_data` volumes are separate **internal infrastructure state volumes**, not a second/third shared application workspace. RabbitMQ's volume is for durable broker state; it is not a general logging store.

## Events and API

Exchange: `pipeline.events` (durable topic).

| Event | Queue | Consumer |
| --- | --- | --- |
| `audio.ready` | `q.transcribe` | transcriber |
| `transcript.ready` | `q.render` | renderer |
| `document.ready` | `q.delivery` | gateway (internal consumer) |

Small event envelope: `event_id`, `job_id`, `event_type`, `schema_version`, `attempt`, UTC timestamp. Do not send audio or Markdown in broker messages. PostgreSQL stores authoritative stages: `QUEUED -> TRANSCRIBING -> TRANSCRIBED -> RENDERING -> DOCUMENT_READY -> EMAIL_SENDING -> COMPLETED`. Duplicate messages must not cause repeated costly model work. SMTP acceptance and failed delivery have separate status/error information.

Suggested HTTP routes:
- `POST /auth/register` (if enabled), `POST /auth/login`, `POST /auth/logout`, `GET /auth/me`.
- `POST /jobs`: authenticated multipart audio + allowlisted render type; returns HTTP 202 `job_id`.
- `GET /jobs/{id}`: owner-only stage/status/email outcome, **no file contents or download URL**.
- `GET /health/live`, `GET /health/ready`: minimal probes.

Auth: Secure HttpOnly host-only JWT cookie and `credentials: "include"` for frontend calls from `https://app.lithoapp.online` to `https://api.lithoapp.online`. Restricted credentialed CORS, CSRF defense, server-side ownership checks and server-owned registered recipient address.

## Compose options explained

There are no `x-app-base`, `x-app-env`, YAML anchors or merge aliases in this simplified file. Each application container declares its settings explicitly.

- `restart: unless-stopped`: Docker restarts crashed services, except after an explicit administrative stop.
- `init: true`: handles child-process reaping and signal forwarding within the container.
- `networks: [backend]` means the service joins the private backend bridge. The gateway joins both `backend` and `edge`; the tunnel joins only `edge`. No database/queue ports are published to the host.
- `security_opt: [no-new-privileges:true]`: prevents gaining new privileges via setuid/setgid/file-capability mechanisms on exec; it is defense in depth, not a replacement for running as a non-root user.
- Docker `json-file` logging with `max-size: 5m`, `max-file: 2` keeps **bounded diagnostic stdout/stderr logs** (not raw transcript contents). RabbitMQ's own volume persists broker state independently.
- `${NAME:?Set NAME}` requires a nonempty environment variable; `${NAME:-default}` supplies a default. Ansible Vault/Jenkins provide actual secrets.
- `depends_on: condition: service_healthy` waits for startup checks, not lifetime availability. Consumers must reconnect when broker/DB restarts.

## Configuration and commands

Use `deployment/.env.example` as a template and create a local, untracked `deployment/.env`. Fill real unique DB/broker credentials, JWT signing key, Groq and SMTP API credentials, Docker Hub namespace and image tag. Do not commit secrets or place them in Docker image layers. The app image commands and health endpoints will only work once developers have implemented them.

Run on the **Ubuntu VM**, from repository root:

```bash
docker compose --env-file deployment/.env -f deployment/compose.yaml config --quiet
docker compose --env-file deployment/.env -f deployment/compose.yaml pull
docker compose --env-file deployment/.env -f deployment/compose.yaml up -d
docker compose --env-file deployment/.env -f deployment/compose.yaml ps
```

For public operation, configure Cloudflare Tunnel public hostname `api.lithoapp.online` to route to `http://gateway:8000` from the connector, set `CLOUDFLARE_TUNNEL_TOKEN`, then:

```bash
docker compose --env-file deployment/.env -f deployment/compose.yaml --profile public up -d
```

Public access routes only to gateway through Cloudflare Tunnel. Do not publish Proxmox, Jenkins, Nagios, RabbitMQ management, PostgreSQL or worker ports to the internet. Tailscale remains the private management plane.

## CI/CD and infrastructure

Terraform provisions one Ubuntu VM on Lenovo Proxmox, and Ansible configures guest services and Vault-protected runtime credentials. Jenkins with one local executor runs tests, builds three Python images, pushes versioned tags to Docker Hub and deploys Compose. Wrangler deploys the Cloudflare frontend separately. Nagios monitors VM/services and queues. Terraform replacing the academic brief's Vagrant requirement requires instructor acceptance.

The host has 7.5 GiB RAM; begin with one worker per processing stage and avoid Jenkins builds concurrently with demanding tests.

## Acceptance tests

1. Exactly three application containers are launched: `gateway`, `transcriber`, `renderer`.
2. All three see the same named `pipeline_work` volume, while writing into separate subdirectories.
3. Gateway handles upload, job metadata, completed-document consumption and SMTP without blocking HTTP requests.
4. Three events advance a single job, and the browser sees status only.
5. RabbitMQ restart/reconnect, duplicate message and SMTP failure do not silently lose jobs or redo unrelated model work.
6. Successful SMTP sends `.md` attachment; no frontend download endpoint is implemented.
7. Backend deployment uses Docker Hub images and Jenkins; Terraform/Ansible remain outside app Compose.

**Implementation note:** This is a deployment contract. Application modules/images, exchange/queue setup, database migrations, secure secrets and Cloudflare route still must be provided by the team before end-to-end execution.
