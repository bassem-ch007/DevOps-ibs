# Runtime integration boundaries (design baseline)

```mermaid
sequenceDiagram
  participant User as Browser
  participant Gateway as Gateway + Postgres
  participant Broker as RabbitMQ
  participant Transcriber as Transcriber
  participant Renderer as Renderer
  User->>Gateway: POST /jobs audio + render_type
  Gateway->>Gateway: Stage audio, create DB job/outbox
  Gateway->>Broker: audio.ready(job_id, render_type, filename)
  Broker->>Transcriber: q.transcribe
  Transcriber->>Broker: job.status TRANSCRIBING
  Transcriber->>Broker: transcript.ready(job_id, render_type)
  Broker->>Renderer: q.render
  Renderer->>Broker: job.status RENDERING
  Renderer->>Broker: document.ready(job_id)
  Broker->>Gateway: q.delivery + q.status
  Gateway->>Gateway: Read Markdown, SMTP registered email, update DB
  User->>Gateway: GET /jobs/{id}
  Gateway-->>User: Stage + email outcome only
```

**Only Gateway connects to PostgreSQL.** All file data is on a single shared volume `pipeline_work` in separate `gateway/`, `transcriber/`, `renderer/` subdirectories. RabbitMQ only transports event metadata; Cloudflare Tunnel exposes gateway HTTP only. No browser result retrieval. See [event contract](../../devops/deployment/EVENT_CONTRACT.md) and `devops/deployment/README.md`.
