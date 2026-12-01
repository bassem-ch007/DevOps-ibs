# render — renderer worker (LangChain agent)

Part of the DevOps-ibs pipeline. The renderer is a **RabbitMQ worker** (no HTTP server, no database): it takes a transcript, uses a **LangChain agent** on **Groq `openai/gpt-oss-120b`** to turn it into a structured study document, saves it as Markdown in the shared workspace, and tells the gateway the result and the job status.

```
                    transcript.ready                                   document.ready
transcriber ──────────────────────────▶ [ q.render ] ──▶ renderer ──────────────────────▶ [ q.delivery ] ──▶ gateway (email)
                                                            │       job.status
                                                            └──────────────────────────▶ [ q.status ]   ──▶ gateway (job state)

files:  /workspace/transcriber/<job_id>.txt  ──read──▶  renderer  ──write──▶  /workspace/renderer/<job_id>/result.md
```

**Other services only ever talk to the renderer through RabbitMQ messages and files on the shared volume.** Section [Integration guide](#integration-guide) is everything a producer or consumer needs.

Team decisions (2026-12-01): no database in the workers; input is the transcriber's `transcript.ready`; LangChain agent with tools; the document is written in the audio's language; `job.status` events are published.

---

## Integration guide

### At a glance

| | Value |
|---|---|
| Broker | RabbitMQ, in compose `rabbitmq:5672`, vhost = `RABBITMQ_VHOST` |
| Exchange | `pipeline.events` — topic, durable |
| Renderer **input** | routing key `transcript.ready` → queue `q.render` |
| Renderer **outputs** | `document.ready` → `q.delivery`; `job.status` → `q.status` |
| Dead letters | exchange `pipeline.dlx` (direct) → `q.render.dlq`, `q.delivery.dlq`, `q.status.dlq` |
| Message format | UTF-8 JSON, `content_type=application/json`, persistent, `message_id` = `event_id` |
| Files | shared volume `pipeline_work` mounted at `/workspace`; paths in messages are **relative** to it |
| Delivery guarantee | at least once — every consumer must accept duplicates (key: `job_id`) |
| Schema version | `schema_version: 1` |

Who does what:

| Service | Publishes | Consumes |
|---|---|---|
| transcriber | `transcript.ready` | `audio.ready` (`q.transcribe`) |
| **renderer** | `document.ready`, `job.status` | `transcript.ready` (`q.render`) |
| gateway (to build) | `audio.ready` | `document.ready` (`q.delivery`), `job.status` (`q.status`) |

Always publish to the **exchange** with the routing key, never directly to a queue: the bindings decide where messages go.

### Common envelope (all messages)

| Field | Type | Rule |
|---|---|---|
| `event_id` | UUID string | new for every message |
| `event_type` | string | `transcript.ready`, `document.ready` or `job.status` |
| `job_id` | UUID string | the same for every message of one job |
| `schema_version` | integer | `1` |
| `attempt` | integer ≥ 1 | `1` for a new job; the renderer raises it when it retries |
| `created_at` | ISO 8601 date-time with time zone | e.g. `2026-12-01T10:00:00Z` |

Unknown extra fields are ignored. A message that breaks any rule is rejected to the dead-letter queue.

### Sending a job to the renderer (`transcript.ready`)

Today the transcriber is the only producer. Anyone who sends a job must:

**1. Write the transcript file first**, then publish:
- plain UTF-8 text, not empty, at most `MAX_TRANSCRIPT_CHARS` characters (default 100 000);
- inside `/workspace`, readable by uid 1000 (mode 644);
- written atomically (temporary file + rename), so the renderer never reads half a file.

**2. Publish the message**, routing key `transcript.ready`:

| Field | Required | Rule |
|---|---|---|
| envelope fields | yes | see above, `event_type` = `transcript.ready` |
| `transcript_path` | yes | relative to `/workspace`; no absolute path, no Windows path, no `..` |
| `language` | yes | ISO-639-1, lower case, 2 letters (`en`, `fr`, `ar`…); the document is written in this language |
| `input_type` | yes | `meeting`, `lecture`, `podcast` or `other` (other values are treated as `other`) |
| `output_type` | yes | `summary`, `key_points` or `revision_questions` — anything else fails with `unknown_output_type` |

```json
{
  "event_id": "5b7f6c1e-2d0a-4a51-9e7e-8c2f3e1d9a10",
  "event_type": "transcript.ready",
  "job_id": "ea84b0c2-2c8c-4fc3-80ae-9defaa79f63a",
  "schema_version": 1,
  "attempt": 1,
  "created_at": "2026-12-01T19:31:05Z",
  "transcript_path": "transcriber/ea84b0c2-2c8c-4fc3-80ae-9defaa79f63a.txt",
  "language": "en",
  "input_type": "lecture",
  "output_type": "revision_questions"
}
```

What each `output_type` produces:

| `output_type` | The document contains at least |
|---|---|
| `summary` | a summary and 2 thematic sections with bullet points |
| `key_points` | a summary, 3 key points, and action items (owner/deadline only when said) |
| `revision_questions` | a summary and 5 questions, each with its answer |

Publishing with Python (`aio-pika`), with broker confirmation and `mandatory=True` so an unroutable message raises instead of disappearing:

```python
import json
import uuid
from datetime import UTC, datetime

import aio_pika


async def send_transcript_ready(rabbitmq_url: str, job_id: str, transcript_path: str,
                                language: str, input_type: str, output_type: str) -> None:
    event = {
        "event_id": str(uuid.uuid4()),
        "event_type": "transcript.ready",
        "job_id": job_id,
        "schema_version": 1,
        "attempt": 1,
        "created_at": datetime.now(UTC).isoformat(),
        "transcript_path": transcript_path,
        "language": language,
        "input_type": input_type,
        "output_type": output_type,
    }
    connection = await aio_pika.connect_robust(rabbitmq_url)
    async with connection:
        channel = await connection.channel(publisher_confirms=True, on_return_raises=True)
        exchange = await channel.get_exchange("pipeline.events")
        await exchange.publish(
            aio_pika.Message(
                json.dumps(event).encode(),
                content_type="application/json",
                delivery_mode=aio_pika.DeliveryMode.PERSISTENT,
                message_id=event["event_id"],
                type=event["event_type"],
            ),
            routing_key="transcript.ready",
            mandatory=True,
        )
```

### Receiving the document (`document.ready`, queue `q.delivery`)

Published once the Markdown file exists. Consumer: the gateway (it emails the file).

| Field | Rule |
|---|---|
| envelope fields | `event_type` = `document.ready`; `job_id` = the job's id; new `event_id`; `attempt` = 1 |
| `document_path` | relative to `/workspace`, always `renderer/<job_id>/result.md` |
| `language`, `input_type`, `output_type` | copied from the job (useful for the email subject) |

```json
{
  "event_id": "1f0d8a4b-6c3e-4f7a-b2d9-0a5e7c9b3d21",
  "event_type": "document.ready",
  "job_id": "ea84b0c2-2c8c-4fc3-80ae-9defaa79f63a",
  "schema_version": 1,
  "attempt": 1,
  "created_at": "2026-12-01T19:31:08Z",
  "document_path": "renderer/ea84b0c2-2c8c-4fc3-80ae-9defaa79f63a/result.md",
  "language": "en",
  "input_type": "lecture",
  "output_type": "revision_questions"
}
```

The file `/workspace/<document_path>` is UTF-8 Markdown, mode 644, complete when the event arrives (it is written atomically before publishing). Shape of the document:

```markdown
# <title>

> **Note:** <only when the recording does not look like the chosen input_type>

## Summary
...
## <section heading>          (summary)
## Key points                 (key_points)
## Action items               (key_points: "- [ ] task (Owner: …; Due: …)")
## Revision questions         (revision_questions: "1. **question**" then "   - Answer: …")
```

Headings are in English, French or Arabic depending on `language` (English for other languages).

Consumer rules:
- **Ack only after** your work is done (email sent and recorded), so a crash means redelivery, not loss.
- **Deduplicate by `job_id`**: the same document can be announced twice (for example after a broker reconnect). Sending the email twice is the risk to avoid.
- The renderer never deletes `result.md`; cleanup after delivery belongs to the gateway (retention policy is still an open team decision).

### Tracking the job (`job.status`, queue `q.status`)

The renderer reports its stage of every job. Consumer: the gateway (it stores the job state shown to the user).

| Field | Rule |
|---|---|
| envelope fields | `event_type` = `job.status`; `attempt` = the attempt being reported |
| `stage` | always `RENDERING` for the renderer |
| `status` | `STARTED`, `SUCCEEDED`, `RETRY_PENDING` or `FAILED` |
| `error_code` | `null`, or a short code (≤ 64 characters, never a message or user data) |

```json
{
  "event_id": "9c2e4a71-3b5d-4e8f-a1c6-7d0b2f4e8a93",
  "event_type": "job.status",
  "job_id": "94a9f953-b40d-4706-aaed-9c0d16ad4e5c",
  "schema_version": 1,
  "attempt": 1,
  "created_at": "2026-12-01T19:32:57Z",
  "stage": "RENDERING",
  "status": "FAILED",
  "error_code": "unknown_output_type"
}
```

Possible sequences for one job:

```
STARTED ──▶ SUCCEEDED                                                  (normal case)
STARTED ──▶ FAILED                                                     (permanent error)
STARTED ──▶ RETRY_PENDING ──▶ STARTED (attempt 2) ──▶ ... ──▶ SUCCEEDED or FAILED (after attempt 3)
```

`SUCCEEDED` and `FAILED` are **final**. Messages can arrive twice or slightly out of order, so a consumer should keep the highest `attempt` and never move a job back from a final status.

`error_code` values:

| Code | Kind | Meaning |
|---|---|---|
| `unknown_output_type` | permanent | `output_type` is not `summary`, `key_points` or `revision_questions` |
| `transcript_not_found` | permanent | no file at `transcript_path` |
| `unsafe_path` | permanent | the path points outside `/workspace` |
| `empty_transcript` | permanent | the transcript has no text (for example silent audio) |
| `transcript_too_long` | permanent | longer than `MAX_TRANSCRIPT_CHARS` |
| a class name, e.g. `TimeoutError`, `RateLimitError`, `APIConnectionError`, `AgentFailedError` | temporary | Groq or network problem, or the agent did not produce a valid document; retried, then `FAILED` with the same code after attempt 3 |

Consuming with Python (`aio-pika`), ack after handling:

```python
import json

import aio_pika


async def consume_status(rabbitmq_url: str, handle) -> None:
    connection = await aio_pika.connect_robust(rabbitmq_url)
    channel = await connection.channel()
    await channel.set_qos(prefetch_count=10)
    queue = await channel.declare_queue("q.status", passive=True)  # declared by the renderer

    async def on_message(message: aio_pika.abc.AbstractIncomingMessage) -> None:
        async with message.process(requeue=True):  # ack on success, requeue on exception
            event = json.loads(message.body)
            await handle(event["job_id"], event["stage"], event["status"], event["attempt"], event["error_code"])

    await queue.consume(on_message)
```

The same pattern works for `q.delivery`.

### Declaring the queues yourself

The renderer declares `q.render`, `q.delivery`, `q.status` and their dead-letter queues when it starts (the transcriber also declares `q.render`). Consumers can use `passive=True` as above. If a service declares one of these queues itself, it must use **exactly** these arguments, or RabbitMQ refuses with `PRECONDITION_FAILED`:

| Argument | Value |
|---|---|
| `durable` | `true` |
| `x-queue-type` | `quorum` |
| `x-delivery-limit` | `2` (= `MAX_ATTEMPTS - 1`) |
| `x-dead-letter-exchange` | `pipeline.dlx` |
| `x-dead-letter-routing-key` | `<queue name>.dlq` |

Dead-letter queues (`*.dlq`): durable, `x-queue-type=quorum`, bound to `pipeline.dlx` with their own name as routing key.

### Failed jobs (dead letters)

A job the renderer gives up on goes to `q.render.dlq` with its last `attempt`, and a `FAILED` status is published. To retry it after fixing the cause (for example a wrong Groq key), publish its body again on `pipeline.events` with routing key `transcript.ready` and `"attempt": 1`. Count or inspect what is waiting:

```powershell
docker compose exec -u rabbitmq rabbitmq rabbitmqctl list_queues -p <vhost> name consumers messages
```

### Compatibility

- Fields and rules above are `schema_version: 1`. Any change must be made in the producer and the consumer together.
- These formats differ from the repository's `shared/contracts` (agreed baseline: `render_type` only, fixed paths). Which one governs is an open team decision; until then this README describes what the running services actually exchange.

---

## How a job is handled inside the renderer

1. Publish `job.status` **STARTED**.
2. If `renderer/<job_id>/result.md` already exists (duplicate delivery), skip the agent and go to step 5.
3. Pick the policy for `output_type`, read and check the transcript.
4. Run the agent. It calls two tools:
   - `classify_content`: what kind of recording it is; if it differs from `input_type`, a one-sentence note is shown under the title;
   - `save_document`: the structured document; invalid fields or missing parts are sent back to the model, which fixes them and calls again (step limit 12, then the job is retried).

   Our code renders the Markdown (deterministic) and writes it atomically, mode 644. The LLM never writes Markdown or files itself, and the prompt is always built on the server, never from message text; the transcript is passed as data, not instructions.
5. Publish **`document.ready`**, then `job.status` **SUCCEEDED**, then acknowledge the input message.

| Outcome | Action |
|---|---|
| Success | ack |
| Invalid message | reject → `q.render.dlq` (no status: no valid job id) |
| Permanent failure | `job.status` FAILED + reject → `q.render.dlq` |
| Temporary failure | `job.status` RETRY_PENDING, wait `RETRY_DELAY_SECONDS × attempt`, re-publish a copy with `attempt + 1`, ack; at `MAX_ATTEMPTS`: FAILED + `q.render.dlq` |
| A status event cannot be published | nack + requeue (the gateway must always get the final status) |

Logs are one JSON line per event (`job_id`, `attempt`, `delivery`, `stage`, `duration_s`, `error_code`, `retry_in_s`, `save_attempts`) — never transcript or document text, never secrets. At start-up the worker waits for RabbitMQ (1 s, 2 s, 4 s … up to 30 s) and reconnects by itself afterwards.

## Configuration

| Variable | Default | Meaning |
|---|---|---|
| `GROQ_API_KEY` | **required** | Groq API key |
| `RABBITMQ_URL` | **required** | in compose: `amqp://<user>:<password>@rabbitmq:5672/<vhost>` |
| `RENDER_MODEL` | `openai/gpt-oss-120b` | Groq model id |
| `LLM_TIMEOUT_SECONDS` | `120` | per Groq request |
| `MAX_TRANSCRIPT_CHARS` | `100000` | longer transcripts are refused |
| `WORKSPACE_DIR` | `/workspace` | root of the shared volume |
| `RENDERER_WORK_DIR` / `RENDERER_OUTPUT_DIR` | `renderer` | output folder (absolute inside the workspace / relative) |
| `MAX_ATTEMPTS` | `3` | must equal the transcriber's (it sets `q.render`'s delivery limit) |
| `RETRY_DELAY_SECONDS` | `5` | base delay before a retry |
| `WORKER_CONCURRENCY` | `1` | jobs processed at once |
| `RABBITMQ_CONNECT_MAX_DELAY_SECONDS` | `30` | longest wait between start-up connection attempts |
| `PIPELINE_EXCHANGE`, `DEAD_LETTER_EXCHANGE`, `RENDER_QUEUE`, `RENDER_DLQ`, `DELIVERY_QUEUE`, `DELIVERY_DLQ`, `STATUS_QUEUE`, `STATUS_DLQ` | see above | change only if the whole team does |

## Development

Windows' Application Control blocks a compiled LangChain dependency (`uuid_utils`) on one machine, so tests run in Linux through Docker. From the repository root:

```powershell
docker compose build renderer-tests
```

```powershell
docker compose run --rm renderer-tests
```

```powershell
docker compose run --rm renderer-tests python -m ruff check .
```

```powershell
docker compose run --rm renderer-tests python -m ruff format --check .
```

The source is mounted live (no rebuild after editing code; rebuild after changing `requirements*.txt`). Tests use a scripted fake LLM: no Groq call, no network.

Coupling check — validates the messages waiting in `q.render` against the renderer's schema without consuming them:

```powershell
docker compose run --rm renderer-tests python scripts/check_render_input.py
```

## Run

```powershell
docker compose up -d --build
```

Send a job through the whole chain, then read the result (replace `<job_id>` with the id the first command prints):

```powershell
Get-Content transcript_service\scripts\send_test_job.py | docker compose exec -T transcriber python - audio_staging/my-audio.m4a --language en --output-type revision_questions
```

```powershell
docker compose exec renderer cat /workspace/renderer/<job_id>/result.md
```

## Code map

| File | Role |
|---|---|
| `app/config.py` | environment variables and defaults |
| `app/schemas.py` | `TranscriptReadyEvent`, `DocumentReadyEvent`, `JobStatusEvent` |
| `app/storage.py` | `Workspace`: safe paths, transcript checks, atomic document write |
| `app/document.py` | `Document` model and deterministic Markdown rendering |
| `app/policies.py` | allowed output types, required parts, system prompt |
| `app/agent.py` | LangChain agent with `classify_content` and `save_document` |
| `app/worker.py` | one job: duplicates, permanent vs temporary errors, events |
| `app/rabbitmq.py` | exchanges, `q.render`, `q.delivery`, `q.status` and dead-letter queues |
| `app/consumer.py` | entry point `python -m app.consumer`: connection, ack/reject/retry, statuses, JSON logs |
| `scripts/check_render_input.py` | coupling check (not in the runtime image) |
| `Dockerfile` | `test` and `runtime` (default) stages; runs as uid 1000 |

## Known limitations

- The gateway (consumer of `q.delivery` and `q.status`) does not exist yet; events wait in those queues until it does.
- The message formats differ from the repository's `shared/contracts`; a team decision is still open.
