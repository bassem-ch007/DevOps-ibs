from datetime import UTC, datetime
from pathlib import PurePosixPath, PureWindowsPath
from typing import Literal
from uuid import UUID, uuid4

from pydantic import BaseModel, Field, field_validator

# ISO-639-1 code, for example "fr", "en", "ar"
ISO_LANGUAGE_PATTERN = r"^[a-z]{2}$"


def _check_relative_path(value: str) -> str:
    """Paths in messages are relative to the shared workspace and may not escape it."""
    if not value or not value.strip():
        raise ValueError("must not be empty")
    if "\\" in value or PureWindowsPath(value).drive or PurePosixPath(value).is_absolute():
        raise ValueError("must be a relative POSIX path inside the workspace")
    if ".." in PurePosixPath(value).parts:
        raise ValueError("must not contain '..'")
    return value


class EventEnvelope(BaseModel):
    """Fields every message on pipeline.events carries (Chatgpt PRD, section 4)."""

    event_id: UUID
    event_type: str
    job_id: UUID
    schema_version: Literal[1] = 1
    attempt: int = Field(default=1, ge=1)
    created_at: datetime


class AudioReadyEvent(EventEnvelope):
    """audio.ready, published by Service 1: where the audio is and how to handle it."""

    event_type: Literal["audio.ready"]
    file_path: str
    language: str = Field(pattern=ISO_LANGUAGE_PATTERN)
    input_type: str = Field(min_length=1)
    output_type: str = Field(min_length=1)

    @field_validator("file_path")
    @classmethod
    def _file_path_is_safe(cls, value: str) -> str:
        return _check_relative_path(value)


class TranscriptReadyEvent(EventEnvelope):
    """transcript.ready, published by the transcriber for the renderer."""

    event_type: Literal["transcript.ready"] = "transcript.ready"
    transcript_path: str
    language: str = Field(pattern=ISO_LANGUAGE_PATTERN)
    input_type: str = Field(min_length=1)
    output_type: str = Field(min_length=1)

    @field_validator("transcript_path")
    @classmethod
    def _transcript_path_is_safe(cls, value: str) -> str:
        return _check_relative_path(value)

    @classmethod
    def from_audio(cls, audio: AudioReadyEvent, transcript_path: str) -> "TranscriptReadyEvent":
        """Next event for the same job: new event id and time, same job details."""
        return cls(
            event_id=uuid4(),
            job_id=audio.job_id,
            created_at=datetime.now(UTC),
            transcript_path=transcript_path,
            language=audio.language,
            input_type=audio.input_type,
            output_type=audio.output_type,
        )
