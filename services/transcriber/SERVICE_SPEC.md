> **Scope note (2026-12-04):** Approved requirements and acceptance criteria, **not an operator runbook**. For checked-in runtime behavior see [worker README](transcript_service/README.md), [RabbitMQ event contract](../../devops/deployment/EVENT_CONTRACT.md), and [manual CD](../../docs/operations/RELEASES.md). These sources distinguish what is implemented from historical acceptance goals.

# Transcriber — authoritative service specification
**Approved target, not proof of integration.** Implementation lives at `transcript_service/app/`; Dockerfile at `transcript_service/Dockerfile`. See [CORRECTIONS.md](CORRECTIONS.md), [Renderer](../renderer/SERVICE_SPEC.md), [Gateway](../gateway/README.md), [shared contracts](../../devops/deployment/EVENT_CONTRACT.md).
## Responsibility
Consume `audio.ready` from RabbitMQ, transcribe existing English audio with Groq Whisper (`whisper-large-v3` currently configured), atomically save UTF-8 transcript and publish `transcript.ready` for Renderer and `job.status` for Gateway. **No PostgreSQL credentials, HTTP server, user JWT, SMTP, UI, or direct Renderer API.**
## Inbound contract
- Exchange `pipeline.events` topic; queue `q.transcribe` durable quorum, DLQ `q.transcribe.dlq` bound to `pipeline.dlx` direct. One worker job in flight (prefetch=1); persistent event with publisher confirmation and explicit ACK.
- Input `audio.ready` JSON v1 requires UUID `event_id`, `job_id`, `event_type=audio.ready`, `schema_version=1`, `attempt>=1`, UTC `created_at`, `render_type=course|discussion`, safe `audio_filename=source.<ext>`.
- Gateway **also sends** `file_path`, `language`, `input_type`, `output_type`. These extra keys are intentionally retained per approved contract; ignore them for path resolution. **Never use untrusted file_path**.
- Only English audio, source extensions .mp3/.wav/.m4a/.flac, max 24,000,000 bytes (Gateway enforcement; worker defense-in-depth must agree). Read `/workspace/gateway/<job_id>/<audio_filename>` from shared `pipeline_work`.
## Processing
1. Validate event schema and safe job path. Malformed unidentifiable event → reject directly to DLQ.
2. Publish `job.status` stage=TRANSCRIBING, status=STARTED with same job_id and attempt and fresh event_id.
3. If validated `/workspace/transcriber/<job_id>/transcript.txt` already exists from earlier confirmed work, reuse it; otherwise call Groq Whisper with `language=en`, validate non-empty transcript, write temporary file then atomic replace in per-job directory.
4. Publish `transcript.ready` with common envelope + unchanged `render_type`; use new event_id, confirm publish before ACK.
5. Publish `job.status SUCCEEDED` (fresh event_id); ACK input after downstream publications confirmed.
6. Temporary errors: publish `job.status RETRY_PENDING` with safe error_code, bounded backoff, retry via direct default-exchange routing to q.transcribe using attempt+1; ACK original **after** confirmed retry publish; up to three total processing attempts. Final/permanent error: confirmed `job.status FAILED` then reject without requeue to DLQ. If status publication fails, NACK/requeue original.
## Output contract
`transcript.ready` → routing key `transcript.ready` to `q.render`: `event_id,event_type,job_id,schema_version,attempt,created_at,render_type`; actual output is fixed `/workspace/transcriber/<job_id>/transcript.txt`. `job.status` → `q.status` includes `stage=TRANSCRIBING,status,error_code`. Neither carries file bytes, credentials, user email or freeform path.
## Recovery, privacy and boundaries
At-least-once: crashes after file write or publish can lead to redelivery. Reuse only **validated atomic file**, do not repeat Groq needlessly. Interact safely with post-SENT cleanup: no late duplicate recreates cleared files or re-triggers billing. Gateway owns definitive job state; a worker has no DB status access, so coordination may require Gateway-side terminal replay gating and broker consumption ordering. Log event/job ID and bounded code, not transcript text. Exactly one runtime container, existing UID 1000 preserved.
## Handoff and acceptance
Gateway must have written audio and committed job+outbox before publication. Renderer waits on q.render and reads transcript from shared workspace; no synchronous coupling. DevOps binds same volume at /workspace, supplies correct RabbitMQ vhost, Groq key and worker model. Unit and manual tests: valid/invalid audio, file limit, no-DB requirement, quorum declaration consistency, delay/backoff, retry 3, confirmed FAILED before DLQ, redelivery avoiding duplicate Groq, malformed event, restart, file readability. Full pipeline/Gmail verified manually.
## Not decided
Audio chunking/duration, other languages/models, multi-file requests, gRPC, second transcriber replica or broad render taxonomy are not approved.
