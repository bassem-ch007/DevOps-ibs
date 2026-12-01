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
    sets e.g. RENDERER_WORK_DIR=/workspace/renderer), which must be inside the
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

# LLM
RENDER_MODEL = os.getenv("RENDER_MODEL", "openai/gpt-oss-120b")
LLM_TIMEOUT_SECONDS = float(os.getenv("LLM_TIMEOUT_SECONDS", "120"))
# Longer transcripts are refused (permanent error) instead of overflowing the model's context.
MAX_TRANSCRIPT_CHARS = int(os.getenv("MAX_TRANSCRIPT_CHARS", "100000"))

# Files (repo shared/contracts):
# /workspace/transcriber/<job_id>/transcript.txt -> /workspace/renderer/<job_id>/result.md
WORKSPACE_DIR = os.getenv("WORKSPACE_DIR", "/workspace")
TRANSCRIPTS_DIR = work_dir(
    WORKSPACE_DIR,
    os.getenv("TRANSCRIPTS_DIR", ""),
    os.getenv("TRANSCRIBER_WORK_DIR", ""),
    "transcriber",
    "TRANSCRIBER_WORK_DIR",
)
OUTPUT_DIR = work_dir(
    WORKSPACE_DIR,
    os.getenv("RENDERER_OUTPUT_DIR", ""),
    os.getenv("RENDERER_WORK_DIR", ""),
    "renderer",
    "RENDERER_WORK_DIR",
)

# RabbitMQ contract (same names as the transcriber)
PIPELINE_EXCHANGE = os.getenv("PIPELINE_EXCHANGE", "pipeline.events")
DEAD_LETTER_EXCHANGE = os.getenv("DEAD_LETTER_EXCHANGE", "pipeline.dlx")
RENDER_QUEUE = os.getenv("RENDER_QUEUE", "q.render")  # input; declared identically by the transcriber
RENDER_DLQ = os.getenv("RENDER_DLQ", "q.render.dlq")
DELIVERY_QUEUE = os.getenv("DELIVERY_QUEUE", "q.delivery")  # gateway's input for the email
DELIVERY_DLQ = os.getenv("DELIVERY_DLQ", "q.delivery.dlq")
STATUS_QUEUE = os.getenv("STATUS_QUEUE", "q.status")  # gateway's input for job status
STATUS_DLQ = os.getenv("STATUS_DLQ", "q.status.dlq")
CONSUME_ROUTING_KEY = "transcript.ready"  # fixed by the contract
NEXT_ROUTING_KEY = "document.ready"  # fixed by the contract
STATUS_ROUTING_KEY = "job.status"  # fixed by the contract

# Retries and concurrency (MAX_ATTEMPTS must equal the transcriber's: it sets q.render's delivery limit)
MAX_ATTEMPTS = int(os.getenv("MAX_ATTEMPTS", "3"))
RETRY_DELAY_SECONDS = float(os.getenv("RETRY_DELAY_SECONDS", "5"))
WORKER_CONCURRENCY = int(os.getenv("WORKER_CONCURRENCY", "1"))
RABBITMQ_CONNECT_MAX_DELAY_SECONDS = float(os.getenv("RABBITMQ_CONNECT_MAX_DELAY_SECONDS", "30"))
