# Gateway architecture — implemented service boundary

**Current implementation, 2026-12-04.** The Gateway is a single FastAPI process on the application VM and has four internal responsibilities: HTTP/auth, upload + SQL outbox, RabbitMQ status/delivery, and SMTP/cleanup. It is not a mock service or a separate microservice for every task.

~~~mermaid
flowchart TD
  H[HTTPS via Cloudflare Tunnel] --> GW[Gateway / FastAPI]
  GW --> AUTH[auth + sessions]
  GW --> UP[upload + ffmpeg]
  UP --> DB[(PostgreSQL)]
  GW --> PUB[outbox publisher]
  PUB --> MQ[(RabbitMQ)]
  MQ --> STATUS[q.status + q.delivery consumers]
  STATUS --> DB
  STATUS --> EMAIL[SMTP supervisor / cleanup]
  GW --- V[(pipeline_work shared volume)]
  EMAIL --- V
  MQ --> W[Transcriber and Renderer]
  W --- V
~~~

## Network and trust responsibilities

| Boundary | Implemented behavior |
|---|---|
| Browser → Gateway | HTTPS through Cloudflare Tunnel, credentialed CORS with three LithoApp origins, Secure HttpOnly session cookie |
| Gateway → PostgreSQL | Exclusive application DB access; five business/technical application tables and Alembic metadata |
| Gateway → RabbitMQ | Topic event publisher (transactional outbox), consumers for q.status and q.delivery |
| Gateway → SMTP | Gmail provider via TLS, result.md attachment, status persisted and temporary files deleted only after SENT |
| Workers → Gateway | **Asynchronous events**, never HTTP calls or shared database connections |
| Gateway → /workspace | Creates normalized source.m4a, checks renderer output file, cleans per-job folders |

The canonical runtime sets one Uvicorn worker (<code>--workers 1</code>) so the internal background supervisors are not unintentionally duplicated. Compose places Gateway on both <code>devops-ibs_edge</code> and <code>devops-ibs_backend</code>; database, broker and worker containers live on backend only.

## Lifecycle and reliability

1. An authenticated upload is validated (English, supported file, max 24,000,000 bytes) and converted to <code>source.m4a</code>.
2. Gateway commits <code>jobs</code> and <code>outbox_events</code> in one database transaction; then its background publisher sends <code>audio.ready</code> with confirmation.
3. Workers perform transcription and Markdown generation and emit <code>job.status</code> plus <code>document.ready</code>.
4. Gateway applies statuses idempotently/monotonically, validates <code>result.md</code>, sends Gmail and persists independent email status.
5. After SMTP <code>SENT</code> is committed, Gateway removes the three temporary job folders. The database record remains.

RabbitMQ provides **at-least-once delivery**, not exactly-once processing. Out-of-order status, retries, DLQs and file reuse are documented in [the runtime integration guide](../../docs/architecture/INTEGRATION.md) and [the v1 event contract](../../devops/deployment/EVENT_CONTRACT.md).

## Source code and operator guides

- [Gateway README](README.md) — HTTP endpoints, schemas, responsibilities and source map.
- [Pipeline implementation](app/pipeline.py) — actual outbox, consumers, SMTP and cleanup.
- [Auth code](app/auth/) and [HTTP routes](app/api/routes/) — cookie session and user-owned jobs.
- [Compose](../../devops/deployment/README.md) — networks and persistent volumes.
- [Ansible](../../devops/ansible/README.md) — image release and server management.
- [Historical design handoff](GATEWAY_IMPLEMENTATION.md) — design notes which may no longer match the current code.
