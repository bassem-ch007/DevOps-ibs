"""Ordering rules for job.status / document.ready (GW-04, GW-06, GW-07)."""

from datetime import UTC, datetime
from types import SimpleNamespace
from uuid import uuid4

import pytest

from app.jobs.service import (
    RANK,
    ResultNotReadyError,
    StatusEvent,
    apply_document,
    apply_status,
    check_result,
)

NOW = datetime(2026, 12, 2, 12, 0, tzinfo=UTC)


def new_job(**fields):
    job = SimpleNamespace(
        status="QUEUED",
        stage="QUEUED",
        stage_attempt=None,
        stage_status=None,
        error_code=None,
        stage_started_at=None,
        completed_at=None,
        updated_at=None,
    )
    for key, value in fields.items():
        setattr(job, key, value)
    return job


def ev(stage, status, attempt=1, error_code=None):
    return StatusEvent(uuid4(), uuid4(), stage, status, attempt, error_code)


def run(job, *events):
    return [apply_status(job, e, NOW) for e in events]


def test_pipeline_stage_order():
    assert list(RANK) == ["QUEUED", "TRANSCRIBING", "RENDERING", "COMPLETED"]


def test_normal_sequence_then_document_completes_the_job():
    job = new_job()
    assert (
        run(
            job,
            ev("TRANSCRIBING", "STARTED"),
            ev("TRANSCRIBING", "SUCCEEDED"),
            ev("RENDERING", "STARTED"),
            ev("RENDERING", "SUCCEEDED"),
        )
        == ["applied"] * 4
    )
    assert (job.status, job.stage, job.stage_status) == ("PROCESSING", "RENDERING", "SUCCEEDED")
    assert apply_document(job, NOW) == "applied"
    assert (job.status, job.stage, job.completed_at) == ("SUCCEEDED", "COMPLETED", NOW)


def test_first_status_sets_the_stage_start_time():
    job = new_job()
    apply_status(job, ev("TRANSCRIBING", "STARTED"), NOW)
    assert job.stage_started_at == NOW


def test_late_earlier_stage_event_is_ignored():
    job = new_job()
    run(job, ev("RENDERING", "STARTED"))
    assert (
        run(job, ev("TRANSCRIBING", "SUCCEEDED"), ev("TRANSCRIBING", "FAILED"))
        == ["stale_stage"] * 2
    )
    assert (job.stage, job.status) == ("RENDERING", "PROCESSING")


def test_late_failure_cannot_overwrite_same_stage_success():
    job = new_job()
    run(job, ev("TRANSCRIBING", "STARTED"), ev("TRANSCRIBING", "SUCCEEDED"))
    assert (
        apply_status(job, ev("TRANSCRIBING", "FAILED", error_code="GROQ_TIMEOUT"), NOW)
        == "stage_succeeded"
    )
    assert job.status == "PROCESSING"
    assert job.error_code is None


def test_started_arriving_after_its_attempt_outcome_is_ignored():
    job = new_job()
    run(job, ev("TRANSCRIBING", "RETRY_PENDING", 1, "GROQ_RATE_LIMIT"))
    assert apply_status(job, ev("TRANSCRIBING", "STARTED", 1), NOW) == "stale_status"
    assert job.error_code == "GROQ_RATE_LIMIT"


def test_older_attempt_cannot_overwrite_a_newer_one():
    job = new_job()
    run(job, ev("RENDERING", "STARTED", 2))
    assert (
        apply_status(job, ev("RENDERING", "RETRY_PENDING", 1, "LLM_TIMEOUT"), NOW)
        == "stale_attempt"
    )
    assert job.error_code is None
    assert job.stage_attempt == 2


def test_retry_shows_the_reason_and_recovery_clears_it():
    job = new_job()
    run(
        job,
        ev("TRANSCRIBING", "STARTED", 1),
        ev("TRANSCRIBING", "RETRY_PENDING", 1, "GROQ_TIMEOUT"),
    )
    assert (job.status, job.error_code) == ("PROCESSING", "GROQ_TIMEOUT")
    run(job, ev("TRANSCRIBING", "STARTED", 2))
    assert (job.status, job.error_code, job.stage_attempt) == ("PROCESSING", None, 2)


def test_failure_is_final_and_keeps_the_failed_stage():
    job = new_job()
    run(job, ev("TRANSCRIBING", "STARTED"), ev("TRANSCRIBING", "FAILED", 1, "AUDIO_NOT_FOUND"))
    assert (job.status, job.stage, job.error_code) == ("FAILED", "TRANSCRIBING", "AUDIO_NOT_FOUND")
    assert run(job, ev("RENDERING", "STARTED"), ev("TRANSCRIBING", "STARTED", 2)) == [
        "final",
        "final",
    ]
    assert apply_document(job, NOW) == "final"
    assert job.status == "FAILED"


def test_failure_without_code_gets_a_generic_one():
    job = new_job()
    apply_status(job, ev("RENDERING", "FAILED"), NOW)
    assert job.error_code == "WORKER_FAILED"


def test_document_before_rendering_success_completes_and_late_status_is_ignored():
    job = new_job()
    run(job, ev("RENDERING", "STARTED"))
    assert apply_document(job, NOW) == "applied"
    assert run(job, ev("RENDERING", "SUCCEEDED"), ev("RENDERING", "FAILED")) == ["final", "final"]
    assert (job.status, job.stage) == ("SUCCEEDED", "COMPLETED")


def test_document_overtaking_all_status_events_still_completes():
    job = new_job()
    assert apply_document(job, NOW) == "applied"
    assert job.stage_started_at == NOW
    assert apply_status(job, ev("TRANSCRIBING", "STARTED"), NOW) == "final"


def test_completed_job_ignores_a_second_document():
    job = new_job()
    apply_document(job, NOW)
    assert apply_document(job, NOW) == "final"


@pytest.mark.parametrize(
    "change",
    [
        {"stage": "QUEUED"},
        {"stage": "COMPLETED"},
        {"status": "DONE"},
        {"attempt": 0},
        {"attempt": "1"},
        {"attempt": True},
        {"error_code": "x" * 101},
        {"error_code": 5},
    ],
)
def test_invalid_status_events_are_rejected(change):
    event = {
        "event_id": str(uuid4()),
        "job_id": str(uuid4()),
        "stage": "TRANSCRIBING",
        "status": "STARTED",
        "attempt": 1,
        "error_code": None,
        **change,
    }
    with pytest.raises(ValueError):
        StatusEvent.parse(event)


def test_valid_result_file_passes(tmp_path):
    path = tmp_path / "result.md"
    path.write_text("# Title\n\nBody\n", encoding="utf-8")
    check_result(path)


@pytest.mark.parametrize("content", [None, b"", b"\xff\xfe\xfa"])
def test_missing_empty_or_binary_result_is_not_ready(tmp_path, content):
    path = tmp_path / "result.md"
    if content is not None:
        path.write_bytes(content)
    with pytest.raises(ResultNotReadyError):
        check_result(path)


def test_symlinked_result_is_refused(tmp_path):
    target = tmp_path / "elsewhere.md"
    target.write_text("# x", encoding="utf-8")
    link = tmp_path / "result.md"
    link.symlink_to(target)
    with pytest.raises(ResultNotReadyError):
        check_result(link)
