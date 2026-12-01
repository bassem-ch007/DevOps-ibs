# transcript_service — transcriber worker

Part of the DevOps-ibs pipeline. This service is a **RabbitMQ worker** (no HTTP server): it takes an uploaded audio file, transcribes it with **Groq Whisper**, saves the transcript in the shared workspace and tells the renderer it is ready.

```
gateway ──audio.ready──▶ [ q.transcribe ] ──▶ transcriber ──transcript.ready──▶ renderer
                                                   │
                         /workspace/<audio>  ──read──┘──write──▶ /workspace/transcriber/<job_id>.txt
```

Requirements: see the Notion pages **PRD > Chatgpt PRD** (reference) and **claude PRD**, and the **Description** page. Team decision (2026-12-01): the transcriber uses **no database**; everything it needs is in the message.

## Messages

All messages are JSON on the topic exchange `pipeline.events` and share these fields:

| Field | Type | Notes |
|---|---|---|
| `event_id` | UUID | unique per message |
| `event_type` | string | `audio.ready` or `transcript.ready` |
| `job_id` | UUID | same for every message of a job |
| `schema_version` | int | always `1` |
| `attempt` | int | ≥ 1, default 1 |
| `created_at` | ISO 8601 date-time | |

**Input: `audio.ready`** (routing key `audio.ready`, queue `q.transcribe`), sent by the gateway:

```json
{
  "event_id": "5f0c...", "event_type": "audio.ready", "job_id": "8b2e...",
  "schema_version": 1, "attempt": 1, "created_at": "2026-12-01T10:00:00Z",
  "file_path": "audio_staging/8b2e....mp3",
  "language": "fr",
  "input_type": "meeting",
  "output_type": "summary"
}
```

- `file_path`: relative to the workspace (`/workspace`), no `..`, no absolute or Windows path.
- `language`: ISO-639-1 code of the audio (`fr`, `en`, `ar`, ...), passed to Whisper.
- `input_type`, `output_type`: not used here, passed through to the renderer.

**Output: `transcript.ready`** (routing key `transcript.ready`), for the renderer: same `job_id`, a new `event_id` and `created_at`, plus `transcript_path` (relative to the workspace) and the unchanged `language`, `input_type`, `output_type`.

## How a message is handled

1. The message is validated. Invalid messages go to the dead-letter queue.
2. If `transcriber/<job_id>.txt` already exists (duplicate delivery), Groq is **not** called again; `transcript.ready` is just republished.
3. Otherwise the audio file is checked (exists, inside the workspace, at most `MAX_FILE_MB`), sent to Groq in **one request**, and the transcript is written **atomically** (temporary file, then rename).
4. `transcript.ready` is published to `q.render` (the renderer's input) and confirmed by the broker, then the input message is acknowledged. It is published with `mandatory=True`: if no queue were bound to `transcript.ready`, the publish fails and the job is retried instead of the event being silently dropped.

| Outcome | Action |
|---|---|
| Success | ack |
| Permanent failure: invalid message, missing audio, unsafe path, file too large, Groq 400/422 | reject → `q.transcribe.dlq` straight away |
| Temporary failure: Groq rate limit / outage, network, broker, unexpected error | wait `RETRY_DELAY_SECONDS × attempt`, re-publish a copy with `attempt + 1` to `q.transcribe`, then ack the original; when `attempt` reaches `MAX_ATTEMPTS`, reject → `q.transcribe.dlq` |

The retry counter is the message's `attempt` field: RabbitMQ 4 does not count `nack`/requeue towards a quorum queue's delivery limit (verified live), so relying on the broker would retry forever.

One job is processed at a time (`WORKER_CONCURRENCY=1`). Logs are one JSON line per event with only `job_id`, `attempt`, `delivery`, `stage`, `duration_s`, `error_code` and `retry_in_s` — never the transcript or a secret.

At start-up the worker waits for RabbitMQ (retry after 1 s, 2 s, 4 s … up to `RABBITMQ_CONNECT_MAX_DELAY_SECONDS`), logging one line per attempt; once connected it reconnects by itself if the connection drops.

## RabbitMQ topology (declared at start-up, idempotent)

| Object | Type | Details |
|---|---|---|
| `pipeline.events` | topic exchange, durable | shared by all services |
| `q.transcribe` | quorum queue, durable | bound to `audio.ready`; dead-letters to `pipeline.dlx`; `x-delivery-limit = MAX_ATTEMPTS - 1` as a safety net for deliveries lost when the worker crashes |
| `pipeline.dlx` | direct exchange, durable | dead-letter exchange |
| `q.transcribe.dlq` | quorum queue, durable | failed messages, for inspection or replay |
| `q.render` | quorum queue, durable | **the renderer's input**, bound to `transcript.ready`; same arguments as `q.transcribe` except its dead-letter queue `q.render.dlq`. Declared here so `transcript.ready` events wait for the renderer even if it is not running yet |
| `q.render.dlq` | quorum queue, durable | the renderer's failed messages |

Any other service that declares `q.transcribe` or `q.render` (the renderer does) must use **exactly** these arguments — `x-queue-type=quorum`, `x-delivery-limit=2`, `x-dead-letter-exchange=pipeline.dlx`, `x-dead-letter-routing-key=<queue>.dlq` — otherwise RabbitMQ answers `PRECONDITION_FAILED`.

## Configuration

Read from environment variables; locally also from a git-ignored `.env` file (copy `.env.example`).

| Variable | Default | Meaning |
|---|---|---|
| `GROQ_API_KEY` | **required** | Groq API key |
| `RABBITMQ_URL` | **required** | e.g. `amqp://user:pass@rabbitmq:5672/devops_ibs` |
| `TRANSCRIPTION_MODEL` | `whisper-large-v3` | Groq Whisper model id |
| `WORKSPACE_DIR` | `/workspace` | root of the shared volume |
| `TRANSCRIBER_WORK_DIR` | — | absolute folder for transcripts, inside `WORKSPACE_DIR` (compose: `/workspace/transcriber`) |
| `TRANSCRIPTS_DIR` | `transcripts` | same, as a path relative to `WORKSPACE_DIR`; wins over `TRANSCRIBER_WORK_DIR` |
| `MAX_FILE_MB` | `25` | Groq free-tier upload limit |
| `MAX_ATTEMPTS` | `3` | deliveries before dead-lettering |
| `RETRY_DELAY_SECONDS` | `5` | base delay before a requeue |
| `WORKER_CONCURRENCY` | `1` | messages processed at once |
| `RABBITMQ_CONNECT_MAX_DELAY_SECONDS` | `30` | longest wait between start-up connection attempts |
| `PIPELINE_EXCHANGE`, `DEAD_LETTER_EXCHANGE`, `TRANSCRIBE_QUEUE`, `TRANSCRIBE_DLQ`, `RENDER_QUEUE`, `RENDER_DLQ` | see topology | names; change only if the whole team does |

The service refuses to start if a required variable is missing or `TRANSCRIBER_WORK_DIR` is outside the workspace.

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

The tests need neither Groq nor RabbitMQ (both are mocked). Two symlink tests are skipped on Windows without symlink rights; they run on Linux.

To run the worker locally against a RabbitMQ on your machine, point the workspace at a local folder in `.env`, for example `WORKSPACE_DIR=C:/projet/devops_project/workspace` and `TRANSCRIPTS_DIR=transcriber` (and remove `TRANSCRIBER_WORK_DIR`), then:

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

1. Copy the file into the shared volume (any supported format, at most 25 MB):

```powershell
docker compose exec transcriber mkdir -p /workspace/audio_staging
```

```powershell
docker compose cp "C:\path\to\my-audio.m4a" transcriber:/workspace/audio_staging/my-audio.m4a
```

2. Send an `audio.ready` job and wait for the transcript (change `--language` to the audio's ISO code):

```powershell
Get-Content transcript_service\scripts\send_test_job.py | docker compose exec -T transcriber python - audio_staging/my-audio.m4a --language fr
```

The script ([scripts/send_test_job.py](scripts/send_test_job.py)) runs inside the transcriber container with the service's own settings, publishes the job, then prints `transcriber/<job_id>.txt` when it appears (up to 120 s, `--timeout` to change). Options: `--input-type`, `--output-type`. If nothing comes back, look at `docker compose logs transcriber`.

## Code map

| File | Role |
|---|---|
| `app/config.py` | environment variables and their defaults |
| `app/schemas.py` | `AudioReadyEvent`, `TranscriptReadyEvent` (validation, path safety) |
| `app/storage.py` | `Workspace`: safe path resolution, atomic transcript write |
| `app/transcriber.py` | `GroqTranscriber`: size check and Groq call |
| `app/worker.py` | `TranscriptionWorker`: one job, permanent vs temporary errors |
| `app/rabbitmq.py` | exchanges, `q.transcribe`, `q.render` and their dead-letter queues |
| `app/consumer.py` | entry point: connection, ack / reject / requeue, publishing, JSON logs |
| `tests/` | unit tests for each module |
| `pyproject.toml` | pytest and ruff settings |
| `requirements.txt`, `requirements-dev.txt` | runtime and development dependencies |
| `scripts/send_test_job.py` | development helper: send one job and print its transcript (not in the image) |

## Live test (2026-12-01)

Run with `docker compose up rabbitmq transcriber` (RabbitMQ 4.4.1): invalid message and missing audio file go straight to `q.transcribe.dlq`; a wrong Groq key is retried at attempts 1, 2, 3 and then dead-lettered; a real audio file is transcribed by Groq, saved as `transcriber/<job_id>.txt` (mode 644) and `transcript.ready` is published with the expected fields.

## Troubleshooting

- **RabbitMQ crashes with `Error when reading /var/lib/rabbitmq/.erlang.cookie: eacces`.** Something ran `rabbitmq-diagnostics` (or `rabbitmqctl`) as root before the server had created its cookie, so the cookie was created as root and the server (user `rabbitmq`) cannot read it. The compose file runs the RabbitMQ service with `user: rabbitmq` to prevent it; when using `docker exec` by hand, add `-u rabbitmq`. If a volume already has a root-owned cookie, remove that volume (`docker compose down -v` deletes **all** compose volumes) or fix its owner.

## Known limitations

- An audio file with no speech produces an empty transcript, which is passed to the renderer as is.
