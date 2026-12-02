"""Job logic: one transcript.ready message in, one Markdown document and its events out."""

import logging
import time
from typing import Protocol

import groq
from aio_pika.exceptions import AMQPError
from pydantic import BaseModel

from app.agent import AgentFailedError, AgentResult
from app.policies import Policy, UnknownRenderTypeError, get_policy
from app.schemas import DocumentReadyEvent, JobStatus, JobStatusEvent, TranscriptReadyEvent
from app.storage import (
    EmptyTranscriptError,
    TranscriptNotFoundError,
    TranscriptTooLongError,
    UnsafePathError,
    Workspace,
)

logger = logging.getLogger(__name__)


class PermanentJobError(Exception):
    """Retrying cannot fix this job; it goes to the dead-letter queue straight away."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code


# Problems with the job itself. Everything else (Groq, network, broker, an agent
# that did not finish) is temporary and retried.
PERMANENT_ERRORS: dict[type[Exception], str] = {
    UnknownRenderTypeError: "UNKNOWN_RENDER_TYPE",
    TranscriptNotFoundError: "TRANSCRIPT_NOT_FOUND",
    UnsafePathError: "UNSAFE_PATH",
    EmptyTranscriptError: "EMPTY_TRANSCRIPT",
    TranscriptTooLongError: "TRANSCRIPT_TOO_LONG",
}

# Short codes for temporary errors, checked in order (most specific first).
TEMPORARY_ERRORS: list[tuple[type[BaseException], str]] = [
    (AgentFailedError, "AGENT_FAILED"),
    (groq.APITimeoutError, "LLM_TIMEOUT"),
    (TimeoutError, "LLM_TIMEOUT"),
    (groq.RateLimitError, "LLM_RATE_LIMIT"),
    (groq.AuthenticationError, "LLM_AUTH"),
    (groq.PermissionDeniedError, "LLM_AUTH"),
    (groq.APIConnectionError, "LLM_UNAVAILABLE"),
    (groq.InternalServerError, "LLM_UNAVAILABLE"),
    (groq.APIError, "LLM_ERROR"),
    (AMQPError, "BROKER_ERROR"),
    (ConnectionError, "BROKER_ERROR"),
    (OSError, "STORAGE_ERROR"),
]


def error_code(exc: BaseException) -> str:
    """Short, safe code for logs and job.status (never the error message itself)."""
    if isinstance(exc, PermanentJobError):
        return exc.code
    return next((code for kind, code in TEMPORARY_ERRORS if isinstance(exc, kind)), "INTERNAL_ERROR")


class Publisher(Protocol):
    async def publish(self, routing_key: str, event: BaseModel) -> None: ...


class Agent(Protocol):
    async def render(self, transcript: str, policy: Policy) -> AgentResult: ...


class RenderWorker:
    def __init__(
        self,
        agent: Agent,
        workspace: Workspace,
        publisher: Publisher,
        next_routing_key: str = "document.ready",
        status_routing_key: str = "job.status",
    ) -> None:
        self._agent = agent
        self._workspace = workspace
        self._publisher = publisher
        self._next_routing_key = next_routing_key
        self._status_routing_key = status_routing_key

    async def publish_status(self, event: TranscriptReadyEvent, status: JobStatus, code: str | None = None) -> None:
        status_event = JobStatusEvent.for_job(event.job_id, status, attempt=event.attempt, error_code=code)
        await self._publisher.publish(self._status_routing_key, status_event)

    async def handle(self, event: TranscriptReadyEvent) -> DocumentReadyEvent:
        """Renders one job, then publishes document.ready and job.status SUCCEEDED.

        Raises PermanentJobError when retrying is pointless; any other exception
        means "try again later". FAILED and RETRY_PENDING are published by the
        consumer, which decides about retries.
        """
        log = {"job_id": str(event.job_id), "attempt": event.attempt}
        started = time.monotonic()
        await self.publish_status(event, "STARTED")

        try:
            if self._workspace.reusable_document(event.job_id):
                # Same message delivered again (e.g. crash after writing): no second LLM call.
                logger.info("document already exists, republishing", extra={**log, "stage": "duplicate"})
            else:
                policy = get_policy(event.render_type)
                transcript = self._workspace.read_transcript(event.job_id)
                result = await self._agent.render(transcript, policy)
                self._workspace.write_document(event.job_id, result.markdown)
                logger.info(
                    "document rendered",
                    extra={**log, "stage": "rendered", "save_attempts": result.save_attempts},
                )
        except tuple(PERMANENT_ERRORS) as exc:
            code = next(c for t, c in PERMANENT_ERRORS.items() if isinstance(exc, t))
            raise PermanentJobError(code, str(exc)) from exc

        document_event = DocumentReadyEvent.from_transcript(event)
        await self._publisher.publish(self._next_routing_key, document_event)
        await self.publish_status(event, "SUCCEEDED")

        logger.info(
            "job rendered",
            extra={**log, "stage": "succeeded", "duration_s": round(time.monotonic() - started, 2)},
        )
        return document_event
