import os

from dotenv import load_dotenv

load_dotenv()


def _required(name: str) -> str:
    value = os.getenv(name, "").strip()
    if not value:
        raise RuntimeError(f"Missing required environment variable: {name}")
    return value


# Secrets and connections
GROQ_API_KEY = _required("GROQ_API_KEY")
RABBITMQ_URL = _required("RABBITMQ_URL")

# Transcription
TRANSCRIPTION_MODEL = os.getenv("TRANSCRIPTION_MODEL", "whisper-large-v3")
WORKSPACE_DIR = os.getenv("WORKSPACE_DIR", "/workspace")


def transcripts_dir(workspace_dir: str, transcripts: str, work_dir: str) -> str:
    """Folder for transcripts, relative to the workspace.

    TRANSCRIPTS_DIR wins if set; otherwise TRANSCRIBER_WORK_DIR (an absolute path
    inside the workspace, as docker-compose.yaml sets it); otherwise "transcripts".
    """
    if transcripts.strip():
        return transcripts.strip().strip("/")
    if work_dir.strip():
        root = workspace_dir.rstrip("/") + "/"
        work = work_dir.strip().rstrip("/")
        if not work.startswith(root) or not work[len(root) :]:
            raise RuntimeError(f"TRANSCRIBER_WORK_DIR must be a folder inside WORKSPACE_DIR ({workspace_dir})")
        return work[len(root) :]
    return "transcripts"


TRANSCRIPTS_DIR = transcripts_dir(
    WORKSPACE_DIR, os.getenv("TRANSCRIPTS_DIR", ""), os.getenv("TRANSCRIBER_WORK_DIR", "")
)
MAX_FILE_MB = float(os.getenv("MAX_FILE_MB", "25"))

# RabbitMQ contract (Chatgpt PRD, section 4)
PIPELINE_EXCHANGE = os.getenv("PIPELINE_EXCHANGE", "pipeline.events")
DEAD_LETTER_EXCHANGE = os.getenv("DEAD_LETTER_EXCHANGE", "pipeline.dlx")
TRANSCRIBE_QUEUE = os.getenv("TRANSCRIBE_QUEUE", "q.transcribe")
TRANSCRIBE_DLQ = os.getenv("TRANSCRIBE_DLQ", "q.transcribe.dlq")
RENDER_QUEUE = os.getenv("RENDER_QUEUE", "q.render")  # the renderer's input; declared here so no event is lost
RENDER_DLQ = os.getenv("RENDER_DLQ", "q.render.dlq")
CONSUME_ROUTING_KEY = "audio.ready"  # fixed by the contract
NEXT_ROUTING_KEY = "transcript.ready"  # fixed by the contract

# Retries and concurrency
MAX_ATTEMPTS = int(os.getenv("MAX_ATTEMPTS", "3"))
RETRY_DELAY_SECONDS = float(os.getenv("RETRY_DELAY_SECONDS", "5"))
WORKER_CONCURRENCY = int(os.getenv("WORKER_CONCURRENCY", "1"))

# Start-up: wait for RabbitMQ with a growing delay capped at this many seconds
RABBITMQ_CONNECT_MAX_DELAY_SECONDS = float(os.getenv("RABBITMQ_CONNECT_MAX_DELAY_SECONDS", "30"))
