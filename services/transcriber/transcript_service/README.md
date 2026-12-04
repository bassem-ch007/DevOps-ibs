> **Current deployment orientation (2026-12-04):** This is the detailed *worker implementation guide*. The canonical cross-service contract is [devops/deployment/EVENT_CONTRACT.md](../../../devops/deployment/EVENT_CONTRACT.md), not the retired shared/contracts directory. Production uses **SHA-tagged Docker Hub images** and [Ansible service-specific deployment](../../../devops/ansible/README.md) on VM 200. Local examples below may describe an older Compose layout; do not run them against production. See [runtime sequence](../../../docs/architecture/INTEGRATION.md).

# transcript_service — transcriber worker

Part of the DevOps-ibs pipeline. This service is a **RabbitMQ worker** (no HTTP server): it takes the audio file the gateway staged, transcribes it with **Groq Whisper** (English), saves the transcript in the shared workspace, tells the renderer it is ready and reports the job's progress to the gateway.

```
gateway ──audio.ready──▶ [ q.transcribe ] ──▶ transcriber ──transcript.ready──▶ [ q.render ] ──▶ renderer
                                                  │  └──────job.status─────────▶ [ q.status ] ──▶ gateway
     /workspace/gateway/<job_id>/source.<ext> ──read──┘──write──▶ /workspace/transcriber/<job_id>/transcript.txt
```

Canonical deployment-wide wire contract: [EVENT_CONTRACT.md](../../../devops/deployment/EVENT_CONTRACT.md). Team decisions (2026-12-01) are preserved below as historical context. Team decisions (2026-12-01): the transcriber uses **no database** (only the gateway has one), and the pipeline is **English only**.

## Messages

All messages are JSON on the topic exchange `pipeline.events` and share this envelope:

| Field | Type | Notes |
|---|---|---|
| `event_id` | UUID | unique per message |
| `event_type` | string | `audio.ready`, `transcript.ready` or `job.status` |
| `job_id` | UUID | same for every message of a job |
| `schema_version` | int | always `1` |
| `attempt` | int | ≥ 1, default 1 |
| `created_at` | ISO 8601 date-time | |

**Input: `audio.ready`** (routing key `audio.ready`, queue `q.transcribe`), sent by the gateway:

```json
{
  "event_id": "5f0c...", "event_type": "audio.ready", "job_id": "8b2e...",
  "schema_version": 1, "attempt": 1, "created_at": "2026-12-01T10:00:00Z",
  "render_type": "course",
  "audio_filename": "source.m4a"
}
```

- `render_type`: `course` or `discussion`; not used here, passed on to the renderer.
- `audio_filename`: a plain file name (letters, digits, `.`, `_`, `-`; no folder, not starting with `.`). The audio is read from the fixed path `/workspace/gateway/<job_id>/<audio_filename>`.

**Output: `transcript.ready`** (routing key `transcript.ready`, queue `q.render`), for the renderer: the envelope (same `job_id`, new `event_id` and `created_at`, `attempt` 1) plus the unchanged `render_type`. The transcript is at the fixed path `/workspace/transcriber/<job_id>/transcript.txt`; no path is sent.

**Output: `job.status`** (routing key `job.status`, queue `q.status`), for the gateway: the envelope (with the input message's `attempt`) plus `stage` = `TRANSCRIBING`, `status` and `error_code` (null unless a failure).

| `status` | When |
|---|---|
| `STARTED` | the worker starts a job (each attempt) |
| `SUCCEEDED` | the transcript is saved and `transcript.ready` was published |
| `RETRY_PENDING` | temporary failure, the job will be tried again |
| `FAILED` | permanent failure or attempts exhausted; the message goes to `q.transcribe.dlq` |

## Integration guide for the gateway

The gateway starts every job by handing it to the transcriber. Everything after that (`transcript.ready`, renderer, `document.ready`) happens without the gateway; it only listens to `q.status` and `q.delivery` (see the renderer README, section "Integration guide").

### 1. Stage the audio file

- Accept only .mp3, .wav, .m4a, .flac, at most **24,000,000 bytes** (bigger files fail with `FILE_TOO_LARGE`). English audio only. The implemented gateway converts every upload to `source.m4a` (team decision 2026-12-02); the worker accepts the four agreed extensions and refuses others with `UNSUPPORTED_AUDIO`.
- Write it to **`/workspace/gateway/<job_id>/source.<ext>`** on the shared volume `pipeline_work`, with a lower-case extension. Write a temporary file in the same folder, then rename it, so the transcriber never reads half a file.
- The file must be readable by the worker's uid 1000 (mode 644; directories 755). The gateway keeps its own runtime user (SERVICE_SPEC.md); no uid change is needed.
- Create the job row in PostgreSQL (QUEUED) **before** publishing, so status events always find their job.

### 2. Publish `audio.ready`

Routing key `audio.ready` on the topic exchange `pipeline.events`, persistent JSON, with publisher confirms and `mandatory=True` (an unroutable message then raises instead of disappearing):

```python
import json
import uuid
from datetime import UTC, datetime

import aio_pika


async def send_audio_ready(channel: aio_pika.abc.AbstractChannel, job_id: str, render_type: str, ext: str) -> None:
    """channel = await connection.channel(publisher_confirms=True, on_return_raises=True)"""
    event = {
        "event_id": str(uuid.uuid4()),
        "event_type": "audio.ready",
        "job_id": job_id,
        "schema_version": 1,
        "attempt": 1,
        "created_at": datetime.now(UTC).isoformat(),
        "render_type": render_type,  # "course" or "discussion"
        "audio_filename": f"source.{ext}",  # the file in /workspace/gateway/<job_id>/
    }
    exchange = await channel.get_exchange("pipeline.events")
    await exchange.publish(
        aio_pika.Message(
            json.dumps(event).encode(),
            content_type="application/json",
            delivery_mode=aio_pika.DeliveryMode.PERSISTENT,
            message_id=event["event_id"],
            type=event["event_type"],
        ),
        routing_key="audio.ready",
        mandatory=True,
    )
```

Rules: `job_id` is a UUID and the same in every later message of the job; `attempt` is always 1 from the gateway; `audio_filename` is a plain name (letters, digits, `.`, `_`, `-`, no folder, not starting with `.`). An invalid message goes straight to `q.transcribe.dlq` **without** any status, so the job would stay QUEUED: validate before publishing.

### 3. Follow the job

Consume `q.status` (and `q.delivery` for the document). The transcriber reports `stage = TRANSCRIBING`, the renderer `stage = RENDERING`. A suggested mapping to the job's state in PostgreSQL:

| `job.status` received | Job state |
|---|---|
| `TRANSCRIBING` `STARTED` / `RETRY_PENDING` | TRANSCRIBING |
| `TRANSCRIBING` `SUCCEEDED` | TRANSCRIBED (the renderer starts next) |
| `RENDERING` `STARTED` / `RETRY_PENDING` | RENDERING |
| `RENDERING` `SUCCEEDED` | still RENDERING; `document.ready` (which may arrive first) makes it COMPLETED, then the email supervisor sends it |
| any `FAILED` | FAILED, keep `error_code` |

Statuses can arrive twice or slightly out of order: ignore an event for a stage that is already final, and never go back from a later stage. Store `error_code` (codes in the table above and in the renderer README), never show raw details to the user.

### 4. Things the gateway must never do

- Publish to a queue directly (always the exchange + routing key).
- Declare `q.transcribe`, `q.render`, `q.status` or `q.delivery` with other arguments (see "RabbitMQ topology"); use `passive=True` or the exact arguments.
- Put paths, language or prompt text in messages: paths are fixed by `job_id`, the language is English, and the prompt belongs to the renderer.

Quick end-to-end check without a gateway: `scripts/send_test_job.py` does steps 1 and 2 exactly like this (see "Test with your own audio file").

## How a message is handled

1. The message is validated. Invalid messages (also the old pre-contract format) go to the dead-letter queue with log code `INVALID_MESSAGE`; no status is sent, since the job id cannot be trusted.
2. `job.status STARTED` is published.
3. If a complete `transcriber/<job_id>/transcript.txt` already exists (duplicate delivery: regular file, non-empty, UTF-8), Groq is **not** called again; `transcript.ready` is just republished. An empty or corrupt file is transcribed again.
4. Otherwise the audio file is checked (agreed extension, exists, inside the workspace, at most `MAX_FILE_BYTES`), sent to Groq in **one request** with `language=en`, and the transcript is written **atomically** (temporary file, then rename; mode 644 so the renderer can read it).
5. `transcript.ready` then `job.status SUCCEEDED` are published and confirmed by the broker, then the input message is acknowledged. Messages are published with `mandatory=True`: if no queue were bound to the routing key, the publish fails and the job is retried instead of the event being silently dropped.

| Outcome | Action |
|---|---|
| Success | ack |
| Permanent failure | `FAILED` + reject → `q.transcribe.dlq` straight away |
| Temporary failure | `RETRY_PENDING`, wait `RETRY_DELAY_SECONDS × attempt`, re-publish a copy with `attempt + 1` to `q.transcribe`, then ack the original; when `attempt` reaches `MAX_ATTEMPTS`: `FAILED` + reject → `q.transcribe.dlq` |
| A status or retry can't be published | nack with requeue, so the gateway always gets the final status |

Error codes (in `job.status` and the logs, never the error message itself):

| Kind | Codes |
|---|---|
| Permanent | `AUDIO_NOT_FOUND`, `UNSAFE_PATH`, `UNSUPPORTED_AUDIO`, `FILE_TOO_LARGE`, `AUDIO_REJECTED` (Groq 400/422) |
| Temporary | `GROQ_TIMEOUT`, `GROQ_RATE_LIMIT`, `GROQ_AUTH`, `GROQ_UNAVAILABLE`, `GROQ_ERROR`, `BROKER_ERROR`, `STORAGE_ERROR`, `INTERNAL_ERROR` |

The retry counter is the message's `attempt` field: RabbitMQ 4 does not count `nack`/requeue towards a quorum queue's delivery limit (verified live), so relying on the broker would retry forever.

One job is processed at a time (`WORKER_CONCURRENCY=1`). Logs are one JSON line per event with only `job_id`, `attempt`, `delivery`, `stage`, `duration_s`, `error_code` and `retry_in_s` — never the transcript or a secret.

At start-up the worker waits for RabbitMQ (retry after 1 s, 2 s, 4 s … up to `RABBITMQ_CONNECT_MAX_DELAY_SECONDS`), logging one line per attempt; once connected it reconnects by itself if the connection drops.

## RabbitMQ topology (declared at start-up, idempotent)

| Object | Type | Details |
|---|---|---|
| `pipeline.events` | topic exchange, durable | shared by all services |
| `pipeline.dlx` | direct exchange, durable | dead-letter exchange |
| `q.transcribe` | quorum queue, durable | **input**, bound to `audio.ready` |
| `q.render` | quorum queue, durable | the renderer's input, bound to `transcript.ready` |
| `q.status` | quorum queue, durable | the gateway's input, bound to `job.status` |
| `q.transcribe.dlq`, `q.render.dlq`, `q.status.dlq` | quorum queues, durable | failed messages, bound to `pipeline.dlx` with their own name |

The output queues are declared here too so events wait for their consumers even if those are not running yet. Every service that declares one of these queues must use **exactly** these arguments — `x-queue-type=quorum`, `x-delivery-limit=2` (fixed by the contract, a safety net for deliveries lost when a worker crashes), `x-dead-letter-exchange=pipeline.dlx`, `x-dead-letter-routing-key=<queue>.dlq` — otherwise RabbitMQ answers `PRECONDITION_FAILED`.

## Configuration

Read from environment variables; locally also from a git-ignored `.env` file (copy `.env.example`).

| Variable | Default | Meaning |
|---|---|---|
| `GROQ_API_KEY` | **required** | Groq API key |
| `RABBITMQ_URL` | **required** | e.g. `amqp://user:pass@rabbitmq:5672/devops_ibs` |
| `TRANSCRIPTION_MODEL` | `whisper-large-v3` | Groq Whisper model id |
| `TRANSCRIPTION_LANGUAGE` | `en` | language sent to Whisper (the pipeline is English only) |
| `WORKSPACE_DIR` | `/workspace` | root of the shared volume |
| `GATEWAY_WORK_DIR` / `AUDIO_DIR` | `gateway` | where the gateway stages audio: absolute inside `WORKSPACE_DIR`, or relative (wins) |
| `TRANSCRIBER_WORK_DIR` / `TRANSCRIPTS_DIR` | `transcriber` | where transcripts go: absolute inside `WORKSPACE_DIR` (compose: `/workspace/transcriber`), or relative (wins) |
| `MAX_FILE_BYTES` | `24000000` | same limit as the gateway (decimal bytes) |
| `MAX_ATTEMPTS` | `3` | attempts before dead-lettering |
| `RETRY_DELAY_SECONDS` | `5` | base delay before a retry |
| `WORKER_CONCURRENCY` | `1` | messages processed at once |
| `RABBITMQ_CONNECT_MAX_DELAY_SECONDS` | `30` | longest wait between start-up connection attempts |
| `PIPELINE_EXCHANGE`, `DEAD_LETTER_EXCHANGE`, `TRANSCRIBE_QUEUE`, `TRANSCRIBE_DLQ`, `RENDER_QUEUE`, `RENDER_DLQ`, `STATUS_QUEUE`, `STATUS_DLQ` | see topology | names; change only if the whole team does |

The service refuses to start if a required variable is missing or a work dir is outside the workspace.

## Development

Python 3.12. From this folder (PowerShell):

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
Copy-Item .env.example .env   # then put your GROQ_API_KEY in .env
.\.venv\Scripts\python.exe -m pytest
```

Lint and format checks (settings in `pyproject.toml`; Jenkins can run the same commands):

```powershell
.\.venv\Scripts\python.exe -m ruff check .
.\.venv\Scripts\python.exe -m ruff format --check .
```

The tests need neither Groq nor RabbitMQ (both are mocked). Symlink tests are skipped on Windows without symlink rights; they run on Linux.

To run the worker locally against a RabbitMQ on your machine, point the workspace at a local folder in `.env`, for example `WORKSPACE_DIR=C:/projet/devops_project/workspace` (and remove `TRANSCRIBER_WORK_DIR`), then:

```powershell
.\.venv\Scripts\python.exe -m app.consumer
```

Stop it with Ctrl+C.

## Docker

The image runs `python -m app.consumer` as user `appuser` (uid **1000**, the same in every service so they can share files on the volume). No port is exposed.

```powershell
docker build -t devops-ibs-transcriber:dev .
```

With the root `docker-compose.yaml` (needs `RABBITMQ_URL`, `RABBITMQ_USER`, `RABBITMQ_PASSWORD` and `GROQ_API_KEY` in the root `.env`). Inside compose the broker's host is **`rabbitmq`**, not `localhost`, and the vhost must match `RABBITMQ_VHOST` (default `devops_ibs`): `RABBITMQ_URL=amqp://<user>:<password>@rabbitmq:5672/<vhost>`.

```powershell
docker compose up --build rabbitmq transcriber
```

## Test with your own audio file

With the stack running (`docker compose up -d --build rabbitmq transcriber`, see above), from the repository root in PowerShell:

1. Copy the file into the container (.mp3/.wav/.m4a/.flac, at most 24,000,000 bytes):

```powershell
docker compose exec transcriber mkdir -p /workspace/uploads
```

```powershell
docker compose cp "C:\path\to\my-audio.m4a" transcriber:/workspace/uploads/my-audio.m4a
```

2. Play the gateway: the script copies the file to `gateway/<job_id>/source.m4a`, sends `audio.ready` and prints the transcript when it appears (up to 120 s, `--timeout` to change):

```powershell
Get-Content transcript_service\scripts\send_test_job.py | docker compose exec -T transcriber python - /workspace/uploads/my-audio.m4a --render-type course
```

The script ([scripts/send_test_job.py](scripts/send_test_job.py)) runs inside the transcriber container with the service's own settings. If nothing comes back, look at `docker compose logs transcriber` and the `q.status` queue.

## Code map

| File | Role |
|---|---|
| `app/config.py` | environment variables and their defaults |
| `app/schemas.py` | `AudioReadyEvent`, `TranscriptReadyEvent`, `JobStatusEvent` (contract validation) |
| `app/storage.py` | `Workspace`: fixed per-job paths, path safety, atomic transcript write |
| `app/transcriber.py` | `GroqTranscriber`: size check and Groq call |
| `app/worker.py` | `TranscriptionWorker`: one job, statuses, permanent vs temporary error codes |
| `app/rabbitmq.py` | exchanges, `q.transcribe`, `q.render`, `q.status` and their dead-letter queues |
| `app/consumer.py` | entry point: connection, ack / reject / retry, FAILED / RETRY_PENDING, JSON logs |
| `tests/` | unit tests for each module |
| `pyproject.toml` | pytest and ruff settings |
| `requirements.txt`, `requirements-dev.txt` | runtime and development dependencies |
| `scripts/send_test_job.py` | development helper: stage one audio file, send the job, print its transcript (not in the image) |

## Troubleshooting

- **RabbitMQ crashes with `Error when reading /var/lib/rabbitmq/.erlang.cookie: eacces`.** Something ran `rabbitmq-diagnostics` (or `rabbitmqctl`) as root before the server had created its cookie, so the cookie was created as root and the server (user `rabbitmq`) cannot read it. The compose file runs the RabbitMQ service with `user: rabbitmq` to prevent it; when using `docker exec` by hand, add `-u rabbitmq`. If a volume already has a root-owned cookie, remove that volume (**never use `docker compose down -v` on production**: it deletes **all** Compose named volumes) or fix its owner.
- **Messages land in `q.transcribe.dlq` straight away.** Probably the old message format (`file_path`, `language`, ...). The contract now uses `render_type` and `audio_filename`.

## Known limitations

- An audio file with no speech produces an empty transcript, which is passed to the renderer as is (the renderer fails it with `EMPTY_TRANSCRIPT`).
