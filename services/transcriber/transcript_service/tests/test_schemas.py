import json
from uuid import UUID, uuid4

import pytest
from pydantic import ValidationError

from app.schemas import AudioReadyEvent, JobStatusEvent, TranscriptReadyEvent


def make_audio_event(**changes):
    event = {
        "event_id": str(uuid4()),
        "event_type": "audio.ready",
        "job_id": str(uuid4()),
        "schema_version": 1,
        "attempt": 1,
        "created_at": "2026-12-01T10:00:00Z",
        "render_type": "course",
        "audio_filename": "source.m4a",
    }
    event.update(changes)
    return event


def test_audio_event_parses_from_raw_json():
    event = AudioReadyEvent.model_validate_json(json.dumps(make_audio_event()).encode())
    assert (event.render_type, event.audio_filename, event.attempt) == ("course", "source.m4a", 1)


def test_attempt_and_schema_version_have_defaults():
    data = make_audio_event()
    del data["attempt"], data["schema_version"]
    event = AudioReadyEvent.model_validate(data)
    assert (event.attempt, event.schema_version) == (1, 1)


@pytest.mark.parametrize(
    "change",
    [
        {"event_type": "transcript.ready"},
        {"job_id": "not-a-uuid"},
        {"schema_version": 2},
        {"attempt": 0},
        {"created_at": "yesterday"},
        {"render_type": "summary"},
        {"render_type": ""},
        {"audio_filename": ""},
        {"audio_filename": "../source.m4a"},
        {"audio_filename": "a/source.m4a"},
        {"audio_filename": ".hidden"},
        {"audio_filename": "C:\\audio.m4a"},
    ],
)
def test_invalid_audio_events_are_rejected(change):
    with pytest.raises(ValidationError):
        AudioReadyEvent.model_validate(make_audio_event(**change))


@pytest.mark.parametrize("field", ["render_type", "audio_filename"])
def test_required_job_fields_must_be_present(field):
    data = make_audio_event()
    del data[field]
    with pytest.raises(ValidationError):
        AudioReadyEvent.model_validate(data)


def test_transcript_event_is_built_from_the_audio_event():
    audio = AudioReadyEvent.model_validate(make_audio_event(attempt=2, render_type="discussion"))

    event = TranscriptReadyEvent.from_audio(audio)

    assert event.event_type == "transcript.ready"
    assert event.job_id == audio.job_id
    assert event.event_id != audio.event_id
    assert event.attempt == 1
    assert event.render_type == "discussion"
    assert event.created_at.tzinfo is not None


def test_transcript_event_serialises_to_the_contract_fields():
    audio = AudioReadyEvent.model_validate(make_audio_event())
    data = json.loads(TranscriptReadyEvent.from_audio(audio).model_dump_json())

    assert set(data) == {"event_id", "event_type", "job_id", "schema_version", "attempt", "created_at", "render_type"}
    UUID(data["event_id"])


def test_job_status_event():
    job_id = uuid4()
    event = JobStatusEvent.for_job(job_id, "RETRY_PENDING", attempt=2, error_code="GROQ_TIMEOUT")
    data = json.loads(event.model_dump_json())

    assert data["event_type"] == "job.status"
    assert data["job_id"] == str(job_id)
    assert (data["stage"], data["status"], data["error_code"], data["attempt"]) == (
        "TRANSCRIBING",
        "RETRY_PENDING",
        "GROQ_TIMEOUT",
        2,
    )


def test_job_status_rejects_unknown_status():
    with pytest.raises(ValidationError):
        JobStatusEvent.for_job(uuid4(), "DONE")


def test_gateway_compatibility_keys_are_accepted_and_ignored():
    """docs/EVENT_CONTRACT.md: audio.ready also carries file_path, language, input_type, output_type."""
    event = AudioReadyEvent.model_validate(
        make_audio_event(
            file_path="gateway/x/../../etc/passwd",
            language="en",
            input_type="lecture",
            output_type="summary",
        )
    )
    assert event.audio_filename == "source.m4a"
    assert not hasattr(event, "file_path")
