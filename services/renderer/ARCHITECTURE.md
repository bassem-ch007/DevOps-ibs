# Renderer — mock service structure and runtime contract

**Owner:** backend branch. This container has **no PostgreSQL access** and no HTTP server. It is a RabbitMQ consumer and Groq text-LLM client.

```text
services/renderer/
├── Dockerfile.example
├── requirements.example.txt
├── app/
│   ├── consumer.py             # RabbitMQ subscription/reconnect/ACK/retry
│   ├── config.py               # Env and LLM model config
│   ├── llm_client.py           # Groq text model transport
│   ├── markdown.py             # Deterministic JSON -> Markdown
│   ├── policies/               # Server-owned render types
│   │   ├── course.md
│   │   └── discussion.md
│   └── schemas/                # Structured LLM output models
└── tests/
```

## Role and payloads

Consume `transcript.ready` from `q.render`:
```json
{"event_id":"e002","event_type":"transcript.ready","job_id":"job-001","render_type":"course","schema_version":1,"attempt":1,"created_at":"2026-12-01T01:02:00Z"}
```

Read `/workspace/transcriber/job-001/transcript.txt`. Select an allowlisted **server-defined** policy (`course`, `discussion`); never accept arbitrary system prompts from event/user. Call Groq text model, validate structured JSON, render deterministic Markdown, atomically write `/workspace/renderer/job-001/result.md`. Emit `job.status` at start/finish/failure; publish `document.ready` to `q.delivery` **only after** output exists and publisher confirms. Gateway performs SMTP. Do not email or serve downloads from this container.

## Compose and dependencies

- Image: `<namespace>/devops-ibs-renderer:<sha-tag>`.
- Command: `python -m app.consumer`.
- Network: `backend` only; RabbitMQ `rabbitmq:5672` plus outbound Groq HTTPS.
- Environment: `RABBITMQ_URL`, `GROQ_API_KEY`, `RENDER_MODEL`, `RENDERER_WORK_DIR`, `WORKER_CONCURRENCY=1`. **No `DATABASE_URL`**.
- Volume: `pipeline_work:/workspace`; write workspace `/workspace/renderer`.
- Suggested Python deps: `aio-pika` or equivalent, Groq SDK/httpx, Pydantic/JSON Schema validation, Markdown renderer. Actual versions pinned by backend team.

**Reliability:** manual ACK after durable output and downstream publisher confirm, handle duplicates and fixed job UUID paths, bounded retries and failure status events. Broker-only workers cannot directly update PostgreSQL; gateway receives statuses.
