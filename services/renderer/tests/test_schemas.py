import json
from uuid import uuid4

import pytest
from pydantic import ValidationError

from app.schemas import DocumentReadyEvent, JobStatusEvent, TranscriptReadyEvent


def transcript_event(**changes):
    data = {
        "event_id": str(uuid4()),
        "event_type": "transcript.ready",
        "job_id": str(uuid4()),
        "schema_version": 1,
        "attempt": 1,
        "created_at": "2026-12-01T10:00:00Z",
        "render_type": "course",
    }
    data.update(changes)
    return data


def test_message_from_the_transcriber_parses_from_raw_json():
    """Exact shape the transcriber publishes (repo shared/contracts)."""
    event = TranscriptReadyEvent.model_validate_json(json.dumps(transcript_event()).encode())
    assert (event.render_type, event.attempt, event.schema_version) == ("course", 1, 1)


def test_unknown_render_type_still_parses_so_the_worker_can_report_it():
    event = TranscriptReadyEvent.model_validate(transcript_event(render_type="poem"))
    assert event.render_type == "poem"


@pytest.mark.parametrize(
    "change",
    [
        {"event_type": "audio.ready"},
        {"job_id": "not-a-uuid"},
        {"schema_version": 2},
        {"attempt": 0},
        {"created_at": "yesterday"},
        {"render_type": ""},
        {"render_type": "x" * 65},
    ],
)
def test_invalid_transcript_events_are_rejected(change):
    with pytest.raises(ValidationError):
        TranscriptReadyEvent.model_validate(transcript_event(**change))


@pytest.mark.parametrize("field", ["render_type", "job_id", "event_id", "created_at"])
def test_required_fields_must_be_present(field):
    data = transcript_event()
    del data[field]
    with pytest.raises(ValidationError):
        TranscriptReadyEvent.model_validate(data)


def test_document_event_is_the_envelope_only():
    transcript = TranscriptReadyEvent.model_validate(transcript_event(attempt=2))

    event = DocumentReadyEvent.from_transcript(transcript)
    data = json.loads(event.model_dump_json())

    assert set(data) == {"event_id", "event_type", "job_id", "schema_version", "attempt", "created_at"}
    assert event.event_type == "document.ready"
    assert event.job_id == transcript.job_id
    assert event.event_id != transcript.event_id
    assert event.attempt == 1
    assert event.created_at.tzinfo is not None


def test_job_status_event_serialises_with_the_contract_fields():
    job_id = uuid4()
    data = json.loads(JobStatusEvent.for_job(job_id, "FAILED", attempt=3, error_code="LLM_TIMEOUT").model_dump_json())

    assert data["event_type"] == "job.status"
    assert data["job_id"] == str(job_id)
    assert (data["stage"], data["status"], data["error_code"], data["attempt"]) == (
        "RENDERING",
        "FAILED",
        "LLM_TIMEOUT",
        3,
    )


@pytest.mark.parametrize("change", [{"status": "DONE"}, {"error_code": "x" * 65}])
def test_invalid_job_status_is_rejected(change):
    with pytest.raises(ValidationError):
        JobStatusEvent.for_job(uuid4(), **{"status": "STARTED", **change})
