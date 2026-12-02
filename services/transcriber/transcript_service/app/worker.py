"""Job logic: one audio.ready message in, one transcript and its events out."""

import logging
import time
from typing import Protocol

import groq
from aio_pika.exceptions import AMQPError
from pydantic import BaseModel

from app.schemas import AudioReadyEvent, JobStatus, JobStatusEvent, TranscriptReadyEvent
from app.storage import AudioNotFoundError, UnsafePathError, UnsupportedAudioError, Workspace
from app.transcriber import FileTooLargeError, Transcriber

logger = logging.getLogger(__name__)


class PermanentJobError(Exception):
    """Retrying cannot fix this job; it goes to the dead-letter queue straight away."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code


# Problems with the job itself, not with the service or Groq's availability.
PERMANENT_ERRORS: dict[type[Exception], str] = {
    AudioNotFoundError: "AUDIO_NOT_FOUND",
    UnsafePathError: "UNSAFE_PATH",
    UnsupportedAudioError: "UNSUPPORTED_AUDIO",
    FileTooLargeError: "FILE_TOO_LARGE",
    groq.BadRequestError: "AUDIO_REJECTED",
    groq.UnprocessableEntityError: "AUDIO_REJECTED",
}

# Short codes for temporary errors, checked in order (most specific first).
TEMPORARY_ERRORS: list[tuple[type[BaseException], str]] = [
    (groq.APITimeoutError, "GROQ_TIMEOUT"),
    (TimeoutError, "GROQ_TIMEOUT"),
    (groq.RateLimitError, "GROQ_RATE_LIMIT"),
    (groq.AuthenticationError, "GROQ_AUTH"),
    (groq.PermissionDeniedError, "GROQ_AUTH"),
    (groq.APIConnectionError, "GROQ_UNAVAILABLE"),
    (groq.InternalServerError, "GROQ_UNAVAILABLE"),
    (groq.APIError, "GROQ_ERROR"),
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


class TranscriptionWorker:
    def __init__(
        self,
        transcriber: Transcriber,
        workspace: Workspace,
        publisher: Publisher,
        language: str = "en",
        next_routing_key: str = "transcript.ready",
        status_routing_key: str = "job.status",
    ) -> None:
        self._transcriber = transcriber
        self._workspace = workspace
        self._publisher = publisher
        self._language = language
        self._next_routing_key = next_routing_key
        self._status_routing_key = status_routing_key

    async def publish_status(self, event: AudioReadyEvent, status: JobStatus, code: str | None = None) -> None:
        status_event = JobStatusEvent.for_job(event.job_id, status, attempt=event.attempt, error_code=code)
        await self._publisher.publish(self._status_routing_key, status_event)

    async def handle(self, event: AudioReadyEvent) -> TranscriptReadyEvent:
        """Transcribes one job, then publishes transcript.ready and job.status SUCCEEDED.

        Raises PermanentJobError when retrying is pointless; any other exception
        means "try again later". FAILED and RETRY_PENDING are published by the
        consumer, which decides about retries.
        """
        log = {"job_id": str(event.job_id), "attempt": event.attempt}
        started = time.monotonic()
        await self.publish_status(event, "STARTED")

        try:
            if self._workspace.reusable_transcript(event.job_id):
                # Same message delivered again (e.g. crash after writing): no second Groq call.
                logger.info("transcript already exists, republishing", extra={**log, "stage": "duplicate"})
            else:
                audio = self._workspace.audio_file(event.job_id, event.audio_filename)
                text = await self._transcriber.transcribe(audio, language=self._language)
                self._workspace.write_transcript(event.job_id, text)
        except tuple(PERMANENT_ERRORS) as exc:
            code = next(c for t, c in PERMANENT_ERRORS.items() if isinstance(exc, t))
            raise PermanentJobError(code, str(exc)) from exc

        next_event = TranscriptReadyEvent.from_audio(event)
        await self._publisher.publish(self._next_routing_key, next_event)
        await self.publish_status(event, "SUCCEEDED")

        logger.info(
            "job transcribed",
            extra={**log, "stage": "transcribed", "duration_s": round(time.monotonic() - started, 2)},
        )
        return next_event
