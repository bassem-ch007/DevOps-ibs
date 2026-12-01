# RabbitMQ, Transcriber, Renderer — event specification
## Topology (preserve)
Topic exchange pipeline.events; direct DLX pipeline.dlx; durable quorum queues:
| Event | Queue | Source → sink | DLQ |
|---|---|---|---|
| audio.ready | q.transcribe | Gateway → Transcriber | q.transcribe.dlq |
| transcript.ready | q.render | Transcriber → Renderer | q.render.dlq |
| job.status | q.status | Both workers → Gateway | q.status.dlq |
| document.ready | q.delivery | Renderer → Gateway | q.delivery.dlq |
Main queues use x-delivery-limit=2 and explicit dead-letter routing, same across service declarations. Persistent JSON, publisher confirms and ACK after completed work/confirmed retries.
## Contract v1 — keep actual payload
All events contain event_id (UUID), event_type, job_id (UUID), schema_version=1, attempt>=1, created_at UTC.
- audio.ready includes render_type, audio_filename, plus currently published Gateway compatibility keys file_path, language, input_type, output_type **without deleting them** (Q13).
- transcript.ready includes render_type.
- job.status includes stage TRANSCRIBING or RENDERING; status STARTED/SUCCEEDED/RETRY_PENDING/FAILED; nullable safe error_code.
- document.ready has only common envelope.
Each event references shared files by job id, not raw audio/transcript/Markdown.
## Worker IO
Transcriber uses Groq Whisper, reads /workspace/gateway/<job_id>/source.<ext>, writes valid atomic /workspace/transcriber/<job_id>/transcript.txt, publishes transcript.ready and status. Renderer uses existing course/discussion policies, reads transcript, writes atomic /workspace/renderer/<job_id>/result.md, publishes document.ready and status. English only; existing workers already configured English.
## Failure and replay
Three total attempts, bounded backoff; temporary issues publish RETRY_PENDING and republish retry with confirmed publish before ACK; exhausted or permanent publish confirmed FAILED before reject to DLQ. Invalid messages with no usable job ID DLQ directly. On redelivery, reuse **validated** completed outputs and republish downstream (at-least-once, not exactly-once). Avoid duplicate Groq calls when safe; ensure atomic output and terminal cleanup interactions do not regenerate after email SENT. Preserve existing event-id field semantics while carefully distinguishing retry attempt from transport resend.
## Unapproved scope
No gRPC service or .proto definitions were approved in the 32 decisions; the uploaded questionnaire explicitly asks whether gRPC is required. Treat as out-of-scope/unresolved academic need, not quietly implement. No additional worker DB access. No new queues beyond four and four DLQs.
## Verification
Unit event schema tests; manually declare all queues on real RabbitMQ (no PRECONDITION_FAILED), run duplicate/reorder/producer confirm/restart/drop/retry/DLQ cases in acceptance plan. Existing code inspection is not runtime validation.
