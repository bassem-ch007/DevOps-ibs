# Deployment integration contract — DevOps-ibs

This folder is owned primarily by the `devops` branch. The Compose file describes **exactly three application containers** (`gateway`, `transcriber`, `renderer`) plus infrastructure (`postgres`, `rabbitmq`, optional `cloudflared`). Jenkins and Nagios are configured by Ansible, not started by this application Compose file.

> **Deployment status:** Gateway, Transcriber, Renderer Python source and Dockerfiles are merged, but no full-stack execution or production deployment is confirmed. Tagged Docker Hub images, automatic Alembic migration, Jenkins, Nagios, Terraform and Ansible still require implementation and verification. See [root audit](../INTEGRATION_AUDIT.md).

## Overall flow

```mermaid
flowchart LR
  UI[Cloudflare frontend] -->|Auth/upload/status HTTPS| GW[Gateway]
  GW -->|audio.ready| MQ[(RabbitMQ)]
  MQ -->|q.transcribe| TR[Transcriber]
  TR -->|transcript.ready| MQ
  MQ -->|q.render| RN[Renderer]
  RN -->|document.ready| MQ
  MQ -->|q.delivery| GW
  TR -->|job.status| MQ
  RN -->|job.status| MQ
  MQ -->|q.status| GW
  GW -->|Only DB client| DB[(PostgreSQL)]
  GW -->|SMTP with .md| Mail[Registered user email]
  GW --- FS[(pipeline_work)]
  TR --- FS
  RN --- FS
```

- Gateway owns **all PostgreSQL connections and migrations**, user accounts, jobs/status updates, email address, upload validation, and SMTP.
- Workers use RabbitMQ + shared files + Groq. **They have no database credentials or network dependency on PostgreSQL in Compose.**
- RabbitMQ transports small events and keeps in-flight messages; PostgreSQL is the authoritative record of job state.
- `jobs.stage=COMPLETED` and `jobs.status=SUCCEEDED` mean processing completed. Separately, `jobs.email_status=SENT` means SMTP accepted the `.md` attachment, not that it arrived in the inbox.
- Frontend shows **status only**; there is no Markdown preview, file download or document endpoint.

## Compose service contracts

| Service | Docker image | Listens on | Networks | Env inputs | Mounted volume |
| --- | --- | --- | --- | --- | --- |
| `gateway` | `$DOCKERHUB_NAMESPACE/devops-ibs-gateway:$IMAGE_TAG` | TCP 8000 (internal only) | `edge`, `backend` | DB URL, RabbitMQ URL, JWT, SMTP, allowed origin, workspace | `pipeline_work:/workspace` |
| `transcriber` | `.../devops-ibs-transcriber:$IMAGE_TAG` | No HTTP inbound port | `backend` | RabbitMQ URL, Groq key, model, workspace | `pipeline_work:/workspace` |
| `renderer` | `.../devops-ibs-renderer:$IMAGE_TAG` | No HTTP inbound port | `backend` | RabbitMQ URL, Groq key, model, workspace | `pipeline_work:/workspace` |
| `postgres` | `postgres:17-alpine` | 5432 within backend | `backend` | DB name/user/password | `postgres_data` |
| `rabbitmq` | `rabbitmq:4-alpine` | 5672 within backend | `backend` | Broker user/password/vhost | `rabbitmq_data` |
| `cloudflared` | Cloudflare connector (profile `public`) | Outgoing connector | `edge` | Tunnel token | None |

**No `ports:` are published.** Docker service-name DNS works between containers on a common network, even if a service has no `expose:` declaration. `cloudflared` reaches `http://gateway:8000`; gateway uses `postgres:5432` and `rabbitmq:5672`; both workers use `rabbitmq:5672`. External Groq and SMTP calls are outbound HTTPS/SMTP connections.

### Python entrypoint contract

Compose uses these **implemented** entrypoints; integration and startup tests are still required:

- Gateway: `uvicorn app.main:app --host 0.0.0.0 --port 8000 --workers 1`. FastAPI lifespan must launch/supervise nonblocking RabbitMQ consumers for `q.delivery` and `q.status`, plus reliable event publication/reconciliation. If a broker consumer dies, it must be restarted or readiness should fail. Do not run blocking synchronous SMTP on the FastAPI event loop.
- Transcriber: `python -m app.consumer`; waits on `q.transcribe`, reads audio, calls Groq Whisper, writes transcript, emits `transcript.ready` and `job.status`.
- Renderer: `python -m app.consumer`; waits on `q.render`, reads transcript, calls Groq text model, writes Markdown, emits `document.ready` and `job.status`.

These modules exist in the merged repository. Coordinate any renaming through the DevOps branch and confirm runtime startup in integration tests.

## One named application volume, separate stage workspaces

Each application mounts the **same** `pipeline_work` named volume at `/workspace`, and its files live in a separate directory:

```text
/workspace/
├── gateway/<job_uuid>/source.<validated-extension>
├── transcriber/<job_uuid>/transcript.txt
└── renderer/<job_uuid>/result.md
```

The Gateway already generates `source.<validated-extension>` and includes `audio_filename` and `render_type` in `audio.ready`; the Transcriber uses the fixed job-scoped path. Services use only job-scoped, validated paths. Do not trust a user-controlled filepath in an event. Workspaces are **logical conventions**, not separate mount-level access restrictions; use consistent container UID/GID and guarded file paths. Atomic rename when input/output is ready. Gateway must delete job files after SMTP acceptance and appropriate retention, with bounded orphan cleanup; a complete cleanup scheduler is not yet implemented.

PostgreSQL and RabbitMQ have **separate internal state volumes** that are never mounted by application workers. RabbitMQ's volume does not store complete application logs and cannot recover events that were never published.

## RabbitMQ exchange, queues, payloads, failures

Detailed schemas and examples: [shared contracts](../shared/contracts/README.md), [JSON event examples](../shared/contracts/examples/README.md).

Declare a durable topic exchange `pipeline.events` and queues/bindings:

| Routing key | Queue | Publisher | Consumer |
| --- | --- | --- | --- |
| `audio.ready` | `q.transcribe` | Gateway | Transcriber |
| `transcript.ready` | `q.render` | Transcriber | Renderer |
| `document.ready` | `q.delivery` | Renderer | Gateway |
| `job.status` | `q.status` | Transcriber or renderer | Gateway |

Every event includes `event_id`, `job_id`, `event_type`, `schema_version`, `attempt`, `created_at`; status messages also include `stage`, `status` and bounded `error_code`. `audio.ready` and `transcript.ready` pass an allowlisted `render_type` because workers cannot query the DB. **Do not include user email, JWT, raw audio, transcript or Markdown in RabbitMQ.**

**Merged worker implementation:** consumer prefetch 1 and bounded retry/backoff with three total attempts; durable quorum queues, direct dead-letter exchange `pipeline.dlx`, and per-queue DLQ. Runtime recovery must still be integration-tested. Permanent invalid-input errors go straight to failure. Configure retry and dead-letter handling in the backend RabbitMQ clients/topology; Compose itself only starts the broker. Manual ACK only after file is safely committed and subsequent events have publisher confirms. Worker messages are **at-least-once**, not exactly once; deduplicate by `event_id`/`job_id` and existing stage output.

**Important:** We removed a separate outbox container for simplicity. It was not a logging container: it was for reliable post-DB publish. The gateway must do durable dispatch/reconciliation **inside the gateway process**, e.g. maintain a DB outbox table and retry unpublished records at startup/periodically without blocking requests. Workers without DB should confirm publication of their next event **before ACK** of the current event. This avoids common loss windows but still needs idempotency and failure tests. Gateway consumes `job.status` and updates PostgreSQL with monotonic transitions; delayed events cannot regress a completed job.

**Minimal operational logging:** structured stdout with job ID/stage/attempt/error code (no content) + PostgreSQL job metadata; Docker has rotating 5 MB x 2 logs per service. RabbitMQ queues are **not** an audit log; ACKed messages are removed.

## Development and deployment

Copy `deployment/.env.example` to `deployment/.env` locally; inject actual secrets via Ansible Vault/Jenkins credentials. The `.env` file provides Compose interpolation values, and only the service's `environment:` entries are injected into that container. **Only the gateway has `DATABASE_URL` in its Compose environment.** Do not place Groq keys in gateway, or JWT/SMTP credentials in workers.

```bash
docker compose --env-file deployment/.env -f deployment/compose.yaml config --quiet
docker compose --env-file deployment/.env -f deployment/compose.yaml pull
docker compose --env-file deployment/.env -f deployment/compose.yaml up -d
docker compose --env-file deployment/.env -f deployment/compose.yaml ps
```

Cloudflare Tunnel is optional until public deployment. Configure `api.lithoapp.online` tunnel ingress to `http://gateway:8000`, then start the `public` profile. Frontend is independently hosted on Cloudflare Workers at `app.lithoapp.online`. Tailscale protects admin SSH/Proxmox/Jenkins/Nagios. No router port forwarding.

**DevOps ownership:** Terraform (Ubuntu guest on Proxmox), Ansible/Vault (Docker/Jenkins/Nagios/guest setup), Jenkins (test → build three images → push Docker Hub SHA tags → Compose deploy), Cloudflare Tunnel and Nagios. CI should fail on incompatible shared-contract or Compose changes. VM physical constraints: 7.5 GiB host RAM; start with one consumer per worker and Jenkins executor 1; avoid simultaneous resource-heavy builds/tests.

**End-to-end readiness is not yet achieved.** Python source and Dockerfiles exist, but registry images, migrations and a fully integrated deployment have not been verified. Before the demo, test authentication/job ownership, valid audio, RabbitMQ queue routing, one file produced per stage, background SMTP sent, status-only frontend, broker crash/reconnection, duplicates, failure retries and resource usage.
