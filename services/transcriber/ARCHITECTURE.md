# Transcriber — mock service structure and runtime contract

**Owner:** backend branch. This container has **no PostgreSQL access** and no HTTP server. It is a RabbitMQ consumer and Groq Whisper client.

```text
services/transcriber/
├── Dockerfile.example
├── requirements.example.txt
├── app/
│   ├── consumer.py            # RabbitMQ subscription/reconnect/ACK/retry
│   ├── config.py              # Env and model configuration
│   ├── groq_client.py         # Speech-to-text API transport
│   ├── transcription.py       # Audio file handling + transcript write
│   └── events/                # Envelope validation / publisher
└── tests/
```

## Role and payloads

Consume `audio.ready` from durable `q.transcribe`. Example envelope:
```json
{"event_id":"e001","event_type":"audio.ready","job_id":"job-001","render_type":"course","audio_filename":"source.mp3","schema_version":1,"attempt":1,"created_at":"2026-12-01T01:00:00Z"}
```

Read `/workspace/gateway/job-001/source.mp3`; validate job ID and normalized filename, call Groq Whisper, write `/workspace/transcriber/job-001/transcript.txt` atomically. Emit `job.status` at start/finish/failure to the gateway and then publish `transcript.ready` with `job_id` and unchanged allowlisted `render_type`. Use publisher confirms before ACK of `audio.ready` and bounded retry/DLQ for failures. Do not log transcript text.

## Compose and dependencies

- Image: `<namespace>/devops-ibs-transcriber:<sha-tag>`.
- Command: `python -m app.consumer` (`app/consumer.py` must be implemented).
- Network: `backend` only; RabbitMQ connection `rabbitmq:5672` plus outbound HTTPS Groq calls.
- Environment: `RABBITMQ_URL`, `GROQ_API_KEY`, `TRANSCRIPTION_MODEL`, `TRANSCRIBER_WORK_DIR`, `WORKER_CONCURRENCY=1`. **No `DATABASE_URL`**.
- Volume: `pipeline_work:/workspace` shared with gateway/renderer, separate write workspace `/workspace/transcriber`.
- Suggested Python dependencies: RabbitMQ client (`aio-pika` or equivalent), Groq SDK/httpx, Pydantic, audio format handling if required by accepted input types. Versions pinned by backend team.

**Worker guarantees:** RabbitMQ can redeliver on crash, so check existing transcript and event status before calling Groq again. Since there is no DB client, protect against duplicate processing with deterministic output names and event idempotency/reconciliation. Consumer starts/reconnects without an HTTP port.
