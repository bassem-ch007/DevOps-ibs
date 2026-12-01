"""Job logic: one transcript.ready message in, one Markdown document and its events out."""

import logging
import time
from typing import Protocol

from pydantic import BaseModel

from app.agent import AgentResult
from app.policies import Policy, UnknownOutputTypeError, get_policy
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
    UnknownOutputTypeError: "unknown_output_type",
    TranscriptNotFoundError: "transcript_not_found",
    UnsafePathError: "unsafe_path",
    EmptyTranscriptError: "empty_transcript",
    TranscriptTooLongError: "transcript_too_long",
}


def error_code(exc: BaseException) -> str:
    """Short, bounded code for logs and job.status (never the full message)."""
    if isinstance(exc, PermanentJobError):
        return exc.code
    return type(exc).__name__[:64]


class Publisher(Protocol):
    async def publish(self, routing_key: str, event: BaseModel) -> None: ...


class Agent(Protocol):
    async def render(self, transcript: str, policy: Policy, input_type: str, language: str) -> AgentResult: ...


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
            if self._workspace.document_exists(event.job_id):
                # Same message delivered again (e.g. crash after writing): no second LLM call.
                document_path = self._workspace.document_path(event.job_id)
                logger.info("document already exists, republishing", extra={**log, "stage": "duplicate"})
            else:
                policy = get_policy(event.output_type)
                transcript = self._workspace.read_transcript(event.transcript_path)
                result = await self._agent.render(transcript, policy, event.input_type, event.language)
                document_path = self._workspace.write_document(event.job_id, result.markdown)
                logger.info(
                    "document rendered",
                    extra={**log, "stage": "rendered", "save_attempts": result.save_attempts},
                )
        except tuple(PERMANENT_ERRORS) as exc:
            code = next(c for t, c in PERMANENT_ERRORS.items() if isinstance(exc, t))
            raise PermanentJobError(code, str(exc)) from exc

        document_event = DocumentReadyEvent.from_transcript(event, document_path)
        await self._publisher.publish(self._next_routing_key, document_event)
        await self.publish_status(event, "SUCCEEDED")

        logger.info(
            "job rendered",
            extra={**log, "stage": "succeeded", "duration_s": round(time.monotonic() - started, 2)},
        )
        return document_event
