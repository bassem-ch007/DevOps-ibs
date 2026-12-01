"""Messages on pipeline.events, as defined by the repo's shared/contracts."""

from datetime import UTC, datetime
from typing import Literal
from uuid import UUID, uuid4

from pydantic import BaseModel, Field

RenderType = Literal["course", "discussion"]
JobStatus = Literal["STARTED", "SUCCEEDED", "RETRY_PENDING", "FAILED"]

# A plain file name chosen by the gateway (e.g. "source.m4a"): no folder, no "..".
AUDIO_FILENAME_PATTERN = r"^[A-Za-z0-9_-][A-Za-z0-9._-]{0,254}$"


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


class AudioReadyEvent(EventEnvelope):
    """audio.ready, published by the gateway. The audio is /workspace/gateway/<job_id>/<audio_filename>."""

    event_type: Literal["audio.ready"]
    render_type: RenderType
    audio_filename: str = Field(pattern=AUDIO_FILENAME_PATTERN)


class TranscriptReadyEvent(EventEnvelope):
    """transcript.ready, for the renderer. The transcript is /workspace/transcriber/<job_id>/transcript.txt."""

    event_type: Literal["transcript.ready"] = "transcript.ready"
    render_type: RenderType

    @classmethod
    def from_audio(cls, audio: AudioReadyEvent) -> "TranscriptReadyEvent":
        """Next event for the same job: new event id and time, same render type."""
        return cls(event_id=uuid4(), job_id=audio.job_id, created_at=_now(), render_type=audio.render_type)


class JobStatusEvent(EventEnvelope):
    """job.status, for the gateway (which keeps the job's state)."""

    event_type: Literal["job.status"] = "job.status"
    stage: Literal["TRANSCRIBING"] = "TRANSCRIBING"
    status: JobStatus
    error_code: str | None = Field(default=None, max_length=64)

    @classmethod
    def for_job(
        cls, job_id: UUID, status: JobStatus, attempt: int = 1, error_code: str | None = None
    ) -> "JobStatusEvent":
        return cls(
            event_id=uuid4(), job_id=job_id, created_at=_now(), attempt=attempt, status=status, error_code=error_code
        )
