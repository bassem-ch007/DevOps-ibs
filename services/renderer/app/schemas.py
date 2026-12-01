"""Messages on pipeline.events, as defined by the repo's shared/contracts."""

from datetime import UTC, datetime
from typing import Literal
from uuid import UUID, uuid4

from pydantic import BaseModel, Field

RenderType = Literal["course", "discussion"]
JobStatus = Literal["STARTED", "SUCCEEDED", "RETRY_PENDING", "FAILED"]
STAGE = "RENDERING"


def _now() -> datetime:
    return datetime.now(UTC)


class EventEnvelope(BaseModel):
    """Fields every message on pipeline.events carries."""

    event_id: UUID
    event_type: str
    job_id: UUID
    schema_version: Literal[1] = 1
    attempt: int = Field(default=1, ge=1)
    created_at: datetime


class TranscriptReadyEvent(EventEnvelope):
    """transcript.ready, published by the transcriber: the renderer's input.

    The transcript is at the fixed path /workspace/transcriber/<job_id>/transcript.txt.
    render_type is a plain string here so that an unknown value is reported as
    UNKNOWN_RENDER_TYPE (job.status FAILED) instead of an invalid message.
    """

    event_type: Literal["transcript.ready"]
    render_type: str = Field(min_length=1, max_length=64)


class DocumentReadyEvent(EventEnvelope):
    """document.ready, for the gateway (which emails the document).

    Envelope only: the document is at the fixed path /workspace/renderer/<job_id>/result.md.
    """

    event_type: Literal["document.ready"] = "document.ready"

    @classmethod
    def from_transcript(cls, transcript: TranscriptReadyEvent) -> "DocumentReadyEvent":
        """Next event for the same job: new event id and time."""
        return cls(event_id=uuid4(), job_id=transcript.job_id, created_at=_now())


class JobStatusEvent(EventEnvelope):
    """job.status, published by the renderer for the gateway (which stores the job state)."""

    event_type: Literal["job.status"] = "job.status"
    stage: Literal["RENDERING"] = STAGE
    status: JobStatus
    error_code: str | None = Field(default=None, max_length=64)

    @classmethod
    def for_job(
        cls, job_id: UUID, status: JobStatus, attempt: int = 1, error_code: str | None = None
    ) -> "JobStatusEvent":
        return cls(
            event_id=uuid4(),
            job_id=job_id,
            created_at=_now(),
            attempt=attempt,
            status=status,
            error_code=error_code,
        )
