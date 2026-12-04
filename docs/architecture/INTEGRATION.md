# Runtime integration — one audio job end to end

This sequence is based on the checked-in Gateway, worker and Compose implementation. It distinguishes **durable database state**, **RabbitMQ metadata**, and **temporary shared files**.

## From upload to emailed Markdown

~~~mermaid
sequenceDiagram
  autonumber
  participant B as Browser
  participant F as Cloudflare Frontend
  participant G as Gateway
  participant DB as PostgreSQL
  participant MQ as RabbitMQ
  participant T as Transcriber
  participant R as Renderer
  participant V as Shared /workspace
  participant SMTP as Gmail SMTP
  B->>F: Load SPA assets
  B->>G: HTTPS via Cloudflare Tunnel: login (cookie)
  G->>DB: Validate persisted session
  B->>G: POST /jobs multipart audio + render_type
  G->>V: Validate and normalize to gateway/<id>/source.m4a
  G->>DB: Commit jobs + outbox_events in one transaction
  G-->>B: 202 QUEUED + job_id
  G->>MQ: Outbox publisher confirms audio.ready
  MQ->>T: q.transcribe
  T->>MQ: job.status TRANSCRIBING
  T->>V: Read source.m4a, write transcript.txt
  T->>MQ: transcript.ready → q.render
  MQ->>R: q.render
  R->>MQ: job.status RENDERING
  R->>V: Read transcript.txt, write result.md
  R->>MQ: document.ready → q.delivery
  MQ->>G: q.status + q.delivery
  G->>DB: Deduplicate event IDs; update job/status
  G->>V: Validate renderer/<id>/result.md
  G->>SMTP: Send result.md attachment to registered email
  SMTP-->>G: SMTP acceptance or failure
  G->>DB: Persist email_status
  opt SENT committed
    G->>V: Delete per-job folders (retry cleanup if needed)
  end
  loop Until final status
    B->>G: GET /jobs/{id}
    G->>DB: Read user's job only
    G-->>B: Stage/status and email outcome; no file
  end
~~~

The browser talks to the **Gateway API** directly from the loaded frontend script, not through the frontend Worker as a server-side proxy. The Gateway is the only backend service with PostgreSQL credentials.

## Ownership of each artifact

| Artifact | Writer / source of truth | Consumer |
|---|---|---|
| Login session and job state | Gateway, stored in PostgreSQL | Auth/HTTP API and Gateway supervisors |
| Initial <code>audio.ready</code> | Gateway transactional outbox | Transcriber |
| <code>/workspace/gateway/<id>/source.m4a</code> | Gateway ffmpeg normalization | Transcriber |
| <code>transcript.ready</code>, <code>job.status</code> | Transcriber | Renderer / Gateway |
| <code>/workspace/transcriber/<id>/transcript.txt</code> | Transcriber | Renderer |
| <code>document.ready</code>, <code>job.status</code> | Renderer | Gateway |
| <code>/workspace/renderer/<id>/result.md</code> | Renderer | Gateway email supervisor |
| Gmail attempt, acceptance, cleanup | Gateway | Registered user's mailbox; database status |

### RabbitMQ is the coordination channel

<code>pipeline.events</code> is a durable topic exchange. The four main queues are <code>q.transcribe</code>, <code>q.render</code>, <code>q.status</code> and <code>q.delivery</code>, each with a corresponding dead-letter queue via <code>pipeline.dlx</code>. Events carry IDs, state and processing attempt metadata; **never raw recordings, full transcripts or Markdown**. For precise v1 payload fields and retry semantics see [EVENT_CONTRACT.md](../../devops/deployment/EVENT_CONTRACT.md).

### State and recovery guarantees

- Gateway commits the job and initial outbox row together, allowing eventual broker publication if RabbitMQ was temporarily down.
- Processing is at least once: worker redelivery is possible, so validated output reuse and event-ID deduplication matter.
- Status events may arrive out of order; Gateway protects stage and attempt monotonicity. A completed job does not become failed due to stale worker status.
- A renderer's <code>document.ready</code> means the output file is ready; Gateway validates that file before recording completion.
- Gateway's SMTP supervisor sends the attachment after completion. <code>SENT</code> means SMTP **provider accepted** the message, not guaranteed recipient inbox delivery. A crash during an ambiguous send may cause an additional email.
- Gateway removes job folders only after persisting <code>SENT</code>; SQL records remain. There is no frontend preview/download endpoint.
- No fully automatic stuck-job recovery, live integration-test gate or migration service exists in the current production release pipeline.

## Follow the implementation

- API and job creation: [Gateway routes](../../services/gateway/app/api/routes/jobs.py)
- Outbox/broker, SMTP and cleanup: [Gateway pipeline](../../services/gateway/app/pipeline.py)
- Transcription: [Transcriber worker](../../services/transcriber/transcript_service/app/worker.py)
- Markdown generation: [Renderer worker](../../services/renderer/app/worker.py)
- Event contract: [Shared wire interface](../../devops/deployment/EVENT_CONTRACT.md)
- Deployment and persistent volumes: [Compose guide](../../devops/deployment/README.md)
