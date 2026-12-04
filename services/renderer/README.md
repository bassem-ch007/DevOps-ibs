> **Current deployment orientation (2026-12-04):** This is the renderer *implementation and message guide*. The active system has one renderer worker running in the backend-only Docker network on VM 200, deployed as a **SHA-tagged Docker Hub image** by [manual Ansible CD](../../devops/ansible/README.md). The authoritative shared event interface is [EVENT_CONTRACT.md](../../devops/deployment/EVENT_CONTRACT.md); retired shared/contracts and local Compose examples below are historical, not production deployment instructions. See [runtime integration](../../docs/architecture/INTEGRATION.md).

# render — renderer worker (LangChain agent)

Part of the DevOps-ibs pipeline. The renderer is a **RabbitMQ worker** (no HTTP server, no database): it takes a transcript, uses a **LangChain agent** on **Groq `openai/gpt-oss-120b`** to turn it into a structured English document, saves it as Markdown in the shared workspace, and tells the gateway the result and the job status.

```
                    transcript.ready                                   document.ready
transcriber ──────────────────────────▶ [ q.render ] ──▶ renderer ──────────────────────▶ [ q.delivery ] ──▶ gateway (email)
                                                            │       job.status
                                                            └──────────────────────────▶ [ q.status ]   ──▶ gateway (job state)

files:  /workspace/transcriber/<job_id>/transcript.txt  ──read──▶  renderer  ──write──▶  /workspace/renderer/<job_id>/result.md
```

**Other services only ever talk to the renderer through RabbitMQ messages and files on the shared volume.** Section [Integration guide](#integration-guide) is everything a producer or consumer needs.

Team decisions (2026-12-01): messages and paths are now recorded in the maintained [event contract](../../devops/deployment/EVENT_CONTRACT.md); no database in the workers (only the gateway has one); the pipeline is **English only**; LangChain agent with tools; `job.status` events are published.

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
| Files | shared volume `pipeline_work` mounted at `/workspace`; **fixed per-job paths**, never sent in messages |
| Delivery guarantee | at least once — every consumer must accept duplicates (key: `job_id`) |
| Schema version | `schema_version: 1` |

Who does what:

| Service | Publishes | Consumes |
|---|---|---|
| gateway | `audio.ready` | `document.ready` (`q.delivery`), `job.status` (`q.status`) |
| transcriber | `transcript.ready`, `job.status` (`TRANSCRIBING`) | `audio.ready` (`q.transcribe`) |
| **renderer** | `document.ready`, `job.status` (`RENDERING`) | `transcript.ready` (`q.render`) |

Fixed files of one job:

| Path | Written by | Read by |
|---|---|---|
| `/workspace/gateway/<job_id>/source.<ext>` | gateway | transcriber |
| `/workspace/transcriber/<job_id>/transcript.txt` | transcriber | renderer |
| `/workspace/renderer/<job_id>/result.md` | renderer | gateway |

Always publish to the **exchange** with the routing key, never directly to a queue: the bindings decide where messages go.

### Gateway checklist

The gateway never talks to the renderer directly. For one job it:

1. Stages the audio and publishes `audio.ready` — see `transcript_service/README.md`, section "Integration guide for the gateway".
2. Consumes **`q.status`** and updates the job row from `stage` + `status` + `error_code` (section [Tracking the job](#tracking-the-job-jobstatus-queue-qstatus) below; the state mapping is in the transcriber README).
3. Consumes **`q.delivery`**: on `document.ready`, validates `/workspace/renderer/<job_id>/result.md`, marks the job COMPLETED and acks; its internal email supervisor then emails the file and, once SENT, deletes the job's files (section [Receiving the document](#receiving-the-document-documentready-queue-qdelivery)).
4. Deduplicates both consumers by `job_id` (at-least-once delivery) and acks only after its own database write or email.
5. Never sends `transcript.ready` itself: the transcriber does.

What the gateway needs from its own settings: `RABBITMQ_URL` (same vhost as the workers) and the shared volume `pipeline_work` mounted at `/workspace`. It keeps its own runtime user (SERVICE_SPEC.md); files it writes must be readable by uid 1000 (mode 644). The implemented gateway is in `gateway/` (see its README).

### Common envelope (all messages)

| Field | Type | Rule |
|---|---|---|
| `event_id` | UUID string | new for every message |
| `event_type` | string | `audio.ready`, `transcript.ready`, `document.ready` or `job.status` |
| `job_id` | UUID string | the same for every message of one job |
| `schema_version` | integer | `1` |
| `attempt` | integer ≥ 1 | `1` for a new job; a worker raises it when it retries |
| `created_at` | ISO 8601 date-time with time zone | e.g. `2026-12-01T10:00:00Z` |

Unknown extra fields are ignored. A message that breaks any rule is rejected to the dead-letter queue.

### Sending a job to the renderer (`transcript.ready`)

The transcriber is the producer. Anyone who sends a job must:

**1. Write the transcript file first**, at `/workspace/transcriber/<job_id>/transcript.txt`:
- plain UTF-8 English text, not empty, at most `MAX_TRANSCRIPT_CHARS` characters (default 100 000);
- readable by uid 1000 (mode 644);
- written atomically (temporary file + rename), so the renderer never reads half a file.

**2. Publish the message**, routing key `transcript.ready`:

| Field | Required | Rule |
|---|---|---|
| envelope fields | yes | see above, `event_type` = `transcript.ready` |
| `render_type` | yes | `course` or `discussion` — anything else fails with `UNKNOWN_RENDER_TYPE` |

```json
{
  "event_id": "5b7f6c1e-2d0a-4a51-9e7e-8c2f3e1d9a10",
  "event_type": "transcript.ready",
  "job_id": "ea84b0c2-2c8c-4fc3-80ae-9defaa79f63a",
  "schema_version": 1,
  "attempt": 1,
  "created_at": "2026-12-01T19:31:05Z",
  "render_type": "course"
}
```

What each `render_type` produces:

| `render_type` | The document contains at least |
|---|---|
| `course` | a summary, 2 thematic sections with bullet points, and 5 revision questions with their answers |
| `discussion` | a summary, 3 key points (decisions included), and action items when there are any (owner/deadline only when said) |

Publishing with Python (`aio-pika`), with broker confirmation and `mandatory=True` so an unroutable message raises instead of disappearing:

```python
import json
import uuid
from datetime import UTC, datetime

import aio_pika


async def send_transcript_ready(rabbitmq_url: str, job_id: str, render_type: str) -> None:
    event = {
        "event_id": str(uuid.uuid4()),
        "event_type": "transcript.ready",
        "job_id": job_id,
        "schema_version": 1,
        "attempt": 1,
        "created_at": datetime.now(UTC).isoformat(),
        "render_type": render_type,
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

Published once the Markdown file exists. Consumer: the gateway (it emails the file). The message is **the envelope only**: `event_type` = `document.ready`, `job_id` = the job's id, new `event_id`, `attempt` = 1. The gateway already knows the job's details from its database.

```json
{
  "event_id": "1f0d8a4b-6c3e-4f7a-b2d9-0a5e7c9b3d21",
  "event_type": "document.ready",
  "job_id": "ea84b0c2-2c8c-4fc3-80ae-9defaa79f63a",
  "schema_version": 1,
  "attempt": 1,
  "created_at": "2026-12-01T19:31:08Z"
}
```

The file `/workspace/renderer/<job_id>/result.md` is UTF-8 Markdown, mode 644, complete when the event arrives (it is written atomically before publishing). Shape of the document (headings always in English):

```markdown
# <title>

> **Note:** <only when the recording does not look like the chosen render_type>

## Summary
...
## <section heading>          (course)
## Key points                 (discussion)
## Action items               (discussion, when any: "- [ ] task (Owner: …; Due: …)")
## Revision questions         (course: "1. **question**" then "   - Answer: …")
```

Consumer rules:
- **Ack only after** your work is done (email sent and recorded), so a crash means redelivery, not loss.
- **Deduplicate by `job_id`**: the same document can be announced twice (for example after a broker reconnect). Sending the email twice is the risk to avoid.
- The renderer never deletes `result.md`; cleanup after delivery belongs to the gateway.

### Tracking the job (`job.status`, queue `q.status`)

Both workers report their stage of every job. Consumer: the gateway (it stores the job state shown to the user).

| Field | Rule |
|---|---|
| envelope fields | `event_type` = `job.status`; `attempt` = the attempt being reported |
| `stage` | `TRANSCRIBING` (transcriber) or `RENDERING` (renderer) |
| `status` | `STARTED`, `SUCCEEDED`, `RETRY_PENDING` or `FAILED` |
| `error_code` | `null`, or a short upper-case code (≤ 64 characters, never a message or user data) |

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
  "error_code": "UNKNOWN_RENDER_TYPE"
}
```

Possible sequences for one stage of a job:

```
STARTED ──▶ SUCCEEDED                                                  (normal case)
STARTED ──▶ FAILED                                                     (permanent error)
STARTED ──▶ RETRY_PENDING ──▶ STARTED (attempt 2) ──▶ ... ──▶ SUCCEEDED or FAILED (after attempt 3)
```

`SUCCEEDED` and `FAILED` are **final for their stage** (a `TRANSCRIBING SUCCEEDED` is followed by `RENDERING STARTED`). Messages can arrive twice or slightly out of order, so a consumer should keep the highest `attempt` per stage and never move a stage back from a final status.

Renderer `error_code` values:

| Code | Kind | Meaning |
|---|---|---|
| `UNKNOWN_RENDER_TYPE` | permanent | `render_type` is not `course` or `discussion` |
| `TRANSCRIPT_NOT_FOUND` | permanent | no file at `transcriber/<job_id>/transcript.txt` |
| `UNSAFE_PATH` | permanent | the path resolves outside `/workspace` (e.g. a symlink) |
| `EMPTY_TRANSCRIPT` | permanent | the transcript has no text (for example silent audio) |
| `TRANSCRIPT_TOO_LONG` | permanent | longer than `MAX_TRANSCRIPT_CHARS` |
| `AGENT_FAILED` | temporary | the agent did not produce a valid document |
| `LLM_TIMEOUT`, `LLM_RATE_LIMIT`, `LLM_UNAVAILABLE`, `LLM_AUTH`, `LLM_ERROR` | temporary | Groq problem |
| `BROKER_ERROR`, `STORAGE_ERROR`, `INTERNAL_ERROR` | temporary | RabbitMQ, file system or unexpected error |

Temporary errors are retried, then reported `FAILED` with the same code after attempt 3. The transcriber's codes are listed in its README.

Consuming with Python (`aio-pika`), ack after handling:

```python
import json

import aio_pika


async def consume_status(rabbitmq_url: str, handle) -> None:
    connection = await aio_pika.connect_robust(rabbitmq_url)
    channel = await connection.channel()
    await channel.set_qos(prefetch_count=10)
    queue = await channel.declare_queue("q.status", passive=True)  # declared by the workers

    async def on_message(message: aio_pika.abc.AbstractIncomingMessage) -> None:
        async with message.process(requeue=True):  # ack on success, requeue on exception
            event = json.loads(message.body)
            await handle(event["job_id"], event["stage"], event["status"], event["attempt"], event["error_code"])

    await queue.consume(on_message)
```

The same pattern works for `q.delivery`.

### Declaring the queues yourself

The renderer declares `q.render`, `q.delivery`, `q.status` and their dead-letter queues when it starts (the transcriber also declares `q.transcribe`, `q.render` and `q.status`). Consumers can use `passive=True` as above. If a service declares one of these queues itself, it must use **exactly** these arguments, or RabbitMQ refuses with `PRECONDITION_FAILED`:

| Argument | Value |
|---|---|
| `durable` | `true` |
| `x-queue-type` | `quorum` |
| `x-delivery-limit` | `2` (fixed by the contract) |
| `x-dead-letter-exchange` | `pipeline.dlx` |
| `x-dead-letter-routing-key` | `<queue name>.dlq` |

Dead-letter queues (`*.dlq`): durable, `x-queue-type=quorum`, bound to `pipeline.dlx` with their own name as routing key.

### Failed jobs (dead letters)

A job the renderer gives up on goes to `q.render.dlq` with its last `attempt`, and a `FAILED` status is published. To retry it after fixing the cause (for example a wrong Groq key), publish its body again on `pipeline.events` with routing key `transcript.ready` and `"attempt": 1`. Count or inspect what is waiting:

```powershell
docker compose exec -u rabbitmq rabbitmq rabbitmqctl list_queues -p <vhost> name consumers messages
```

### Compatibility

- Fields and rules above are `schema_version: 1`, aligned with the repo's `shared/contracts`. Any change must be made in the producer and the consumer together.
- Messages in the older format (`transcript_path`, `language`, `input_type`, `output_type`) are invalid and go to the dead-letter queue.

---

## How a job is handled inside the renderer

1. Publish `job.status` **STARTED**.
2. If a complete `renderer/<job_id>/result.md` already exists (duplicate delivery: regular file, UTF-8, starts with `# `), skip the agent and go to step 5. A truncated or empty file is rendered again.
3. Pick the policy for `render_type`, read and check `transcriber/<job_id>/transcript.txt`.
4. Run the agent. It calls two tools:
   - `classify_content`: what kind of recording it is (`course`, `discussion` or `other`); if it differs from `render_type`, a one-sentence note is shown under the title;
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
| `TRANSCRIBER_WORK_DIR` / `TRANSCRIPTS_DIR` | `transcriber` | input folder (absolute inside the workspace / relative, wins) |
| `RENDERER_WORK_DIR` / `RENDERER_OUTPUT_DIR` | `renderer` | output folder (absolute inside the workspace / relative, wins) |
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

Send a job through the whole chain (the transcriber's helper plays the gateway; see its README for copying the audio file in), then read the result (replace `<job_id>` with the id the first command prints):

```powershell
Get-Content transcript_service\scripts\send_test_job.py | docker compose exec -T transcriber python - /workspace/uploads/my-audio.m4a --render-type course
```

```powershell
docker compose exec renderer cat /workspace/renderer/<job_id>/result.md
```

## Code map

| File | Role |
|---|---|
| `app/config.py` | environment variables and defaults |
| `app/schemas.py` | `TranscriptReadyEvent`, `DocumentReadyEvent`, `JobStatusEvent` |
| `app/storage.py` | `Workspace`: fixed paths, path safety, transcript checks, atomic document write |
| `app/document.py` | `Document` model and deterministic Markdown rendering |
| `app/policies.py` | allowed render types (`course`, `discussion`), required parts, system prompt |
| `app/agent.py` | LangChain agent with `classify_content` and `save_document` |
| `app/worker.py` | one job: duplicates, permanent vs temporary error codes, events |
| `app/rabbitmq.py` | exchanges, `q.render`, `q.delivery`, `q.status` and dead-letter queues |
| `app/consumer.py` | entry point `python -m app.consumer`: connection, ack/reject/retry, statuses, JSON logs |
| `scripts/check_render_input.py` | coupling check (not in the runtime image) |
| `Dockerfile` | `test` and `runtime` (default) stages; runs as uid 1000 |

## Known limitations

- Late redelivery after the gateway's post-SENT cleanup finds no transcript and fails `TRANSCRIPT_NOT_FOUND`; the gateway ignores it because the job is already final.
