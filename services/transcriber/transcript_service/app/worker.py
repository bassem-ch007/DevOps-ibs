import logging
import time
from typing import Protocol

import groq
from pydantic import BaseModel

from app.schemas import AudioReadyEvent, TranscriptReadyEvent
from app.storage import AudioNotFoundError, UnsafePathError, Workspace
from app.transcriber import FileTooLargeError, Transcriber

logger = logging.getLogger(__name__)


class PermanentJobError(Exception):
    """Retrying cannot fix this job; send it to the dead-letter queue straight away."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code


# Problems with the job itself, not with the service or Groq's availability.
PERMANENT_ERRORS: dict[type[Exception], str] = {
    AudioNotFoundError: "audio_not_found",
    UnsafePathError: "unsafe_path",
    FileTooLargeError: "file_too_large",
    groq.BadRequestError: "groq_bad_request",
    groq.UnprocessableEntityError: "groq_unprocessable",
}


class Publisher(Protocol):
    async def publish(self, routing_key: str, event: BaseModel) -> None: ...


class TranscriptionWorker:
    def __init__(
        self,
        transcriber: Transcriber,
        workspace: Workspace,
        publisher: Publisher,
        next_routing_key: str = "transcript.ready",
    ) -> None:
        self._transcriber = transcriber
        self._workspace = workspace
        self._publisher = publisher
        self._next_routing_key = next_routing_key

    async def handle(self, event: AudioReadyEvent) -> TranscriptReadyEvent:
        """Transcribes one job and publishes transcript.ready.

        Raises PermanentJobError when retrying is pointless; any other exception
        means "try again later".
        """
        job = {"job_id": str(event.job_id), "attempt": event.attempt}
        started = time.monotonic()

        try:
            if self._workspace.transcript_exists(event.job_id):
                # Same message delivered again (e.g. crash after writing): no second Groq call.
                transcript_path = self._workspace.transcript_path(event.job_id)
                logger.info("transcript already exists, republishing", extra={**job, "stage": "duplicate"})
            else:
                audio = self._workspace.audio_file(event.file_path)
                text = await self._transcriber.transcribe(audio, language=event.language)
                transcript_path = self._workspace.write_transcript(event.job_id, text)
        except tuple(PERMANENT_ERRORS) as exc:
            code = next(c for t, c in PERMANENT_ERRORS.items() if isinstance(exc, t))
            logger.warning("job failed permanently", extra={**job, "stage": "failed", "error_code": code})
            raise PermanentJobError(code, str(exc)) from exc

        next_event = TranscriptReadyEvent.from_audio(event, transcript_path)
        await self._publisher.publish(self._next_routing_key, next_event)

        logger.info(
            "job transcribed",
            extra={**job, "stage": "transcribed", "duration_s": round(time.monotonic() - started, 2)},
        )
        return next_event
