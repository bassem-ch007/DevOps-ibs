# RabbitMQ event contract — deployment-wide wire interface (v1)
**Purpose:** One maintained reference for the Gateway, Transcriber, Renderer and DevOps deployment. This replaces the retired `shared/contracts/` documentation folder, **not** the actual event model or payloads. The working implementations in `services/` remain unchanged. Cross-service changes require collaborator review.
**Implementation status:** This v1 wire interface is implemented by the Gateway, Transcriber and Renderer. Backend images are built through manual GitHub Actions and deployed independently through Ansible. See [runtime integration](../../docs/architecture/INTEGRATION.md) and [Compose](README.md) for the actual deployment.

## Ownership and network
`pipeline.events` is a durable topic exchange; `pipeline.dlx` is the direct dead-letter exchange. Four durable quorum queues and four corresponding DLQs:
| Routing key | Queue | Publisher | Consumer | DLQ |
|---|---|---|---|---|
| audio.ready | q.transcribe | Gateway outbox | Transcriber | q.transcribe.dlq |
| transcript.ready | q.render | Transcriber | Renderer | q.render.dlq |
| job.status | q.status | Transcriber/Renderer | Gateway | q.status.dlq |
| document.ready | q.delivery | Renderer | Gateway | q.delivery.dlq |
Stage queues have x-delivery-limit=2 and DLX binding; retries max 3 attempts with bounded backoff; publishers use confirms and manual consumer ACK after confirmed progress. Delivery is **at least once**, and duplicate delivery must not re-run completed Groq work.
## Shared envelope
Every message carries:
- `event_id`: UUID per logical emitted event
- `event_type`: exact routing key/event name
- `job_id`: same UUID across the entire audio job
- `schema_version`: integer `1`
- `attempt`: integer >=1 (worker processing attempt; Gateway transport retries must not falsify stage attempts)
- `created_at`: ISO 8601 UTC timestamp
UTF-8 JSON, `content_type=application/json`, persistent delivery, `message_id=event_id`. Event bytes carry metadata only, never audio, transcript contents, Markdown, Gmail address, JWT or secrets.
## Exact message additions
- `audio.ready`: `render_type=course|discussion`, `audio_filename=source.<validated_ext>`, and **existing Gateway compatibility fields** `file_path`, `language`, `input_type`, `output_type`. Keep all these fields; workers ignore extras rather than treating them as trusted file paths.
- `transcript.ready`: `render_type` forwarded without change.
- `job.status`: `stage=TRANSCRIBING|RENDERING`, `status=STARTED|SUCCEEDED|RETRY_PENDING|FAILED`, `error_code` null or short safe string.
- `document.ready`: envelope only; file at fixed workspace path.
## Illustrative wire examples
```json
{
  "event_id": "8e44335b-b69b-4fe1-8189-1517badc1821",
  "event_type": "audio.ready",
  "job_id": "9b7b6c23-8147-435b-bf28-c7a37d0fe4c2",
  "schema_version": 1,
  "attempt": 1,
  "created_at": "2026-12-02T12:00:00Z",
  "render_type": "course",
  "audio_filename": "source.m4a",
  "file_path": "gateway/9b7b6c23-8147-435b-bf28-c7a37d0fe4c2/source.m4a",
  "language": "en",
  "input_type": "lecture",
  "output_type": "summary"
}
```
```json
{
  "event_id": "0229834a-2240-4adf-b22b-5858576c2647",
  "event_type": "transcript.ready",
  "job_id": "9b7b6c23-8147-435b-bf28-c7a37d0fe4c2",
  "schema_version": 1,
  "attempt": 1,
  "created_at": "2026-12-02T12:01:00Z",
  "render_type": "course"
}
```
```json
{
  "event_id": "4969e4b8-e032-484d-a975-262b4f6b5da1",
  "event_type": "job.status",
  "job_id": "9b7b6c23-8147-435b-bf28-c7a37d0fe4c2",
  "schema_version": 1,
  "attempt": 1,
  "created_at": "2026-12-02T12:01:10Z",
  "stage": "RENDERING",
  "status": "SUCCEEDED",
  "error_code": null
}
```
```json
{
  "event_id": "d0964b34-2f1b-45f0-a214-38bc401b72ec",
  "event_type": "document.ready",
  "job_id": "9b7b6c23-8147-435b-bf28-c7a37d0fe4c2",
  "schema_version": 1,
  "attempt": 1,
  "created_at": "2026-12-02T12:01:20Z"
}
```
## On-disk interface
Same named `pipeline_work` volume mounted at `/workspace` for all 3 apps. Gateway normalizes uploads with ffmpeg and writes `gateway/<job_id>/source.m4a`; Transcriber writes `transcriber/<job_id>/transcript.txt`; Renderer writes `renderer/<job_id>/result.md` atomically. Only Gateway accesses application DB, owns terminal job status and Gmail SMTP. Cleanup only after email SENT commit. Paths are derived from validated job ID, **never from the untrusted file_path extra field**.
## Validation and change protocol
Keep Pydantic event models currently in `services/transcriber/transcript_service/app/schemas.py`, `services/renderer/app/schemas.py`, and Gateway publisher/consumer compatible. Unit and real-broker/manual regression checks cover v1 round-trips, duplicate IDs, reordering, confirmed FAILED before DLQ, 3 retries and post-SENT replay. **Documentation alone does not validate runtime.**
