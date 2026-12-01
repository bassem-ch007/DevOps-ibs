import json
from uuid import UUID, uuid4

import pytest
from pydantic import ValidationError

from app.schemas import AudioReadyEvent, TranscriptReadyEvent


def make_audio_event(**changes):
    event = {
        "event_id": str(uuid4()),
        "event_type": "audio.ready",
        "job_id": str(uuid4()),
        "schema_version": 1,
        "attempt": 1,
        "created_at": "2026-12-01T10:00:00Z",
        "file_path": "audio_staging/job-1.mp3",
        "language": "fr",
        "input_type": "meeting",
        "output_type": "summary",
    }
    event.update(changes)
    return event


def test_audio_event_parses_from_raw_json():
    raw = json.dumps(make_audio_event()).encode()
    event = AudioReadyEvent.model_validate_json(raw)
    assert event.file_path == "audio_staging/job-1.mp3"
    assert (event.language, event.input_type, event.output_type) == ("fr", "meeting", "summary")
    assert event.attempt == 1


def test_attempt_and_schema_version_have_defaults():
    data = make_audio_event()
    del data["attempt"], data["schema_version"]
    event = AudioReadyEvent.model_validate(data)
    assert (event.attempt, event.schema_version) == (1, 1)


@pytest.mark.parametrize(
    "change",
    [
        {"event_type": "transcript.ready"},  # wrong event for this queue
        {"job_id": "not-a-uuid"},
        {"schema_version": 2},
        {"attempt": 0},
        {"created_at": "yesterday"},
        {"language": "french"},  # not an ISO-639-1 code
        {"language": "FR"},
        {"input_type": ""},
        {"output_type": ""},
        {"file_path": ""},
        {"file_path": "/etc/passwd"},  # absolute
        {"file_path": "../secrets/key.txt"},  # escapes the workspace
        {"file_path": "audio_staging/../../x.mp3"},
        {"file_path": "C:\\audio\\job.mp3"},  # Windows path
    ],
)
def test_invalid_audio_events_are_rejected(change):
    with pytest.raises(ValidationError):
        AudioReadyEvent.model_validate(make_audio_event(**change))


@pytest.mark.parametrize("field", ["file_path", "language", "input_type", "output_type"])
def test_required_job_fields_must_be_present(field):
    data = make_audio_event()
    del data[field]
    with pytest.raises(ValidationError):
        AudioReadyEvent.model_validate(data)


def test_transcript_event_is_built_from_the_audio_event():
    audio = AudioReadyEvent.model_validate(make_audio_event(attempt=2))

    event = TranscriptReadyEvent.from_audio(audio, "transcripts/job-1.txt")

    assert event.event_type == "transcript.ready"
    assert event.job_id == audio.job_id
    assert event.event_id != audio.event_id
    assert event.attempt == 1
    assert event.transcript_path == "transcripts/job-1.txt"
    assert (event.language, event.input_type, event.output_type) == ("fr", "meeting", "summary")
    assert event.created_at.tzinfo is not None


def test_transcript_event_serialises_to_plain_json():
    audio = AudioReadyEvent.model_validate(make_audio_event())
    data = json.loads(TranscriptReadyEvent.from_audio(audio, "transcripts/x.txt").model_dump_json())

    assert set(data) == {
        "event_id",
        "event_type",
        "job_id",
        "schema_version",
        "attempt",
        "created_at",
        "transcript_path",
        "language",
        "input_type",
        "output_type",
    }
    UUID(data["event_id"])
    assert data["event_type"] == "transcript.ready"


def test_transcript_event_rejects_unsafe_path():
    audio = AudioReadyEvent.model_validate(make_audio_event())
    with pytest.raises(ValidationError):
        TranscriptReadyEvent.from_audio(audio, "../outside.txt")
