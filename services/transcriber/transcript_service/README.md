# Transcriber implementation — code directory

**Approved requirements and integration contracts live at [../SERVICE_SPEC.md](../SERVICE_SPEC.md).** Before changing this service, follow [../CORRECTIONS.md](../CORRECTIONS.md). These two documents replace obsolete 25 MB/eight-format/forced-UID instructions in previous revisions of this README.

The service is a Python RabbitMQ worker under `app/` with entrypoint `python -m app.consumer`; Dockerfile and tests remain in this directory.

- Input: `audio.ready` from `q.transcribe`; audio file `/workspace/gateway/<job_id>/source.<ext>`.
- Output: `transcript.ready` to `q.render` and `job.status` (TRANSCRIBING) to `q.status`; transcript at `/workspace/transcriber/<job_id>/transcript.txt`.
- English Groq Whisper; only .mp3/.wav/.m4a/.flac and **24,000,000 bytes** max in approved end-to-end pipeline.
- Exchange `pipeline.events` (topic), `pipeline.dlx` (direct), durable quorum queues + DLQs, 3 attempts, publisher confirms and idempotent reuse of validated files.
- No application PostgreSQL credentials; keep existing non-root runtime user unless integrated filesystem test proves necessary changes.
- Preserve Gateway `audio.ready` extra fields (file_path/language/input_type/output_type), though this worker does not use them for file selection.

For RabbitMQ details and message examples read [shared contracts](../../../devops/deployment/EVENT_CONTRACT.md), [Transcriber specification](../SERVICE_SPEC.md) and [Gateway specification](../../gateway/SERVICE_SPEC.md). Application tests are separate from manual E2E acceptance in [deployment/ACCEPTANCE.md](../../../devops/deployment/ACCEPTANCE.md). No runtime test result is implied by this README.
