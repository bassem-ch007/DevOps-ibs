import os

from dotenv import load_dotenv

load_dotenv()


def _required(name: str) -> str:
    value = os.getenv(name, "").strip()
    if not value:
        raise RuntimeError(f"Missing required environment variable: {name}")
    return value


def work_dir(workspace_dir: str, relative: str, absolute: str, default: str, name: str) -> str:
    """A folder inside the shared workspace, returned relative to it.

    The relative setting wins if set; otherwise the absolute one (docker-compose.yaml
    sets e.g. TRANSCRIBER_WORK_DIR=/workspace/transcriber), which must be inside the
    workspace; otherwise the default.
    """
    if relative.strip():
        return relative.strip().strip("/")
    if absolute.strip():
        root = workspace_dir.rstrip("/") + "/"
        path = absolute.strip().rstrip("/")
        if not path.startswith(root) or not path[len(root) :]:
            raise RuntimeError(f"{name} must be a folder inside WORKSPACE_DIR ({workspace_dir})")
        return path[len(root) :]
    return default


# Secrets and connections
GROQ_API_KEY = _required("GROQ_API_KEY")
RABBITMQ_URL = _required("RABBITMQ_URL")

# Transcription (English only, team decision 2026-12-01)
TRANSCRIPTION_MODEL = os.getenv("TRANSCRIPTION_MODEL", "whisper-large-v3")
TRANSCRIPTION_LANGUAGE = os.getenv("TRANSCRIPTION_LANGUAGE", "en")
# Same limit as the gateway (24,000,000 decimal bytes); defense in depth.
MAX_FILE_BYTES = int(os.getenv("MAX_FILE_BYTES", "24000000"))

# Files (repo shared/contracts):
# /workspace/gateway/<job_id>/<audio_filename> -> /workspace/transcriber/<job_id>/transcript.txt
WORKSPACE_DIR = os.getenv("WORKSPACE_DIR", "/workspace")
AUDIO_DIR = work_dir(
    WORKSPACE_DIR, os.getenv("AUDIO_DIR", ""), os.getenv("GATEWAY_WORK_DIR", ""), "gateway", "GATEWAY_WORK_DIR"
)
TRANSCRIPTS_DIR = work_dir(
    WORKSPACE_DIR,
    os.getenv("TRANSCRIPTS_DIR", ""),
    os.getenv("TRANSCRIBER_WORK_DIR", ""),
    "transcriber",
    "TRANSCRIBER_WORK_DIR",
)

# RabbitMQ contract (repo shared/contracts)
PIPELINE_EXCHANGE = os.getenv("PIPELINE_EXCHANGE", "pipeline.events")
DEAD_LETTER_EXCHANGE = os.getenv("DEAD_LETTER_EXCHANGE", "pipeline.dlx")
TRANSCRIBE_QUEUE = os.getenv("TRANSCRIBE_QUEUE", "q.transcribe")
TRANSCRIBE_DLQ = os.getenv("TRANSCRIBE_DLQ", "q.transcribe.dlq")
RENDER_QUEUE = os.getenv("RENDER_QUEUE", "q.render")  # the renderer's input; declared here so no event is lost
RENDER_DLQ = os.getenv("RENDER_DLQ", "q.render.dlq")
STATUS_QUEUE = os.getenv("STATUS_QUEUE", "q.status")  # the gateway's job-status input; declared here too
STATUS_DLQ = os.getenv("STATUS_DLQ", "q.status.dlq")
CONSUME_ROUTING_KEY = "audio.ready"  # fixed by the contract
NEXT_ROUTING_KEY = "transcript.ready"  # fixed by the contract
STATUS_ROUTING_KEY = "job.status"  # fixed by the contract

# Retries and concurrency
MAX_ATTEMPTS = int(os.getenv("MAX_ATTEMPTS", "3"))
RETRY_DELAY_SECONDS = float(os.getenv("RETRY_DELAY_SECONDS", "5"))
WORKER_CONCURRENCY = int(os.getenv("WORKER_CONCURRENCY", "1"))

# Start-up: wait for RabbitMQ with a growing delay capped at this many seconds
RABBITMQ_CONNECT_MAX_DELAY_SECONDS = float(os.getenv("RABBITMQ_CONNECT_MAX_DELAY_SECONDS", "30"))
