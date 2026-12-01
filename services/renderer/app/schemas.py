from datetime import UTC, datetime
from pathlib import PurePosixPath, PureWindowsPath
from typing import Literal
from uuid import UUID, uuid4

from pydantic import BaseModel, Field, field_validator

# ISO-639-1 code, for example "fr", "en", "ar"
ISO_LANGUAGE_PATTERN = r"^[a-z]{2}$"

STAGE = "RENDERING"
JobStatus = Literal["STARTED", "SUCCEEDED", "RETRY_PENDING", "FAILED"]


def _check_relative_path(value: str) -> str:
    """Paths in messages are relative to the shared workspace and may not escape it."""
    if not value or not value.strip():
        raise ValueError("must not be empty")
    if "\\" in value or PureWindowsPath(value).drive or PurePosixPath(value).is_absolute():
        raise ValueError("must be a relative POSIX path inside the workspace")
    if ".." in PurePosixPath(value).parts:
        raise ValueError("must not contain '..'")
    return value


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


class JobDetails(BaseModel):
    """Job fields that travel with the messages, since no service reads a database."""

    language: str = Field(pattern=ISO_LANGUAGE_PATTERN)
    input_type: str = Field(min_length=1)
    output_type: str = Field(min_length=1)


class TranscriptReadyEvent(EventEnvelope, JobDetails):
    """transcript.ready, published by the transcriber: the renderer's input."""

    event_type: Literal["transcript.ready"]
    transcript_path: str

    @field_validator("transcript_path")
    @classmethod
    def _transcript_path_is_safe(cls, value: str) -> str:
        return _check_relative_path(value)


class DocumentReadyEvent(EventEnvelope, JobDetails):
    """document.ready, published by the renderer for the gateway (which sends the email)."""

    event_type: Literal["document.ready"] = "document.ready"
    document_path: str

    @field_validator("document_path")
    @classmethod
    def _document_path_is_safe(cls, value: str) -> str:
        return _check_relative_path(value)

    @classmethod
    def from_transcript(cls, transcript: TranscriptReadyEvent, document_path: str) -> "DocumentReadyEvent":
        """Next event for the same job: new event id and time, same job details."""
        return cls(
            event_id=uuid4(),
            job_id=transcript.job_id,
            created_at=_now(),
            document_path=document_path,
            language=transcript.language,
            input_type=transcript.input_type,
            output_type=transcript.output_type,
        )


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
