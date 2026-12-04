# Gateway pipeline handoff — current integration reference

The implemented pipeline has **three Python application services**: Gateway, Transcriber and Renderer. PostgreSQL and RabbitMQ are separate infrastructure containers. The frontend is hosted independently on Cloudflare Workers.

## Who does what

| Component | Reads | Writes / emits |
|---|---|---|
| Gateway | HTTP upload, SQL sessions/jobs, q.status, q.delivery, result.md | source.m4a, transactional outbox, audio.ready, SQL states, Gmail attachment, cleanup |
| Transcriber | q.transcribe, source.m4a | transcript.txt, transcript.ready, job.status |
| Renderer | q.render, transcript.txt | result.md, document.ready, job.status |

~~~mermaid
flowchart LR
  B[Browser] -->|POST /jobs| G[Gateway + DB outbox]
  G -->|audio.ready| Q[(RabbitMQ)]
  Q --> T[Transcriber]
  T -->|transcript.ready| Q
  Q --> R[Renderer]
  R -->|document.ready| Q
  Q -->|q.delivery / q.status| G
  G -->|SMTP result.md| MAIL[Gmail]
  G --- V[(shared pipeline_work)]
  T --- V
  R --- V
~~~

## Contracts and storage

Every event uses the version-1 envelope with unique <code>event_id</code> and stable <code>job_id</code>. Gateway persists status and deduplicates events; workers do **not** have database credentials. RabbitMQ carries metadata, while the shared <code>/workspace</code> volume carries file bytes. The Gateway completes the job only after validating <code>renderer/&lt;job_id&gt;/result.md</code>; it sends email and deletes files only after <code>SENT</code> commits.

Refer to [runtime integration](../../../docs/architecture/INTEGRATION.md) for the full sequence, [RabbitMQ wire contract](../../../devops/deployment/EVENT_CONTRACT.md) for exact fields and queues, and [Gateway pipeline code](../app/pipeline.py) for retry/consumer behavior. The [current deployment runbook](../../../docs/operations/RELEASES.md) covers CI and Ansible CD; this handoff does not replace it.
