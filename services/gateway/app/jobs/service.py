"""Monotonic Gateway-only processing state. One row per audio submission.

Events from the two workers arrive at least once and not in a guaranteed order
(q.status and q.delivery are separate queues; a retry copy can overtake an older
message). The rules in `apply_status` and `apply_document` only ever move a job
forward:

* SUCCEEDED and FAILED jobs are final; later events are acknowledged and ignored.
* A stage never goes back (QUEUED < TRANSCRIBING < RENDERING < COMPLETED).
* Within a stage, an older worker attempt never overwrites a newer one, and within
  one attempt STARTED never overwrites the attempt's outcome (RETRY_PENDING,
  SUCCEEDED or FAILED).
* A stage that already SUCCEEDED ignores any later report for that stage.
* document.ready completes the job only when result.md is valid (checked by the
  caller) and the job is not final; it may arrive before RENDERING SUCCEEDED.
"""

from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from uuid import UUID

from sqlalchemy import select

from app.jobs.models import Job
from app.messaging.models import ProcessedEvent

RANK = {"QUEUED": 0, "TRANSCRIBING": 1, "RENDERING": 2, "COMPLETED": 3}
WORKER_STAGES = ("TRANSCRIBING", "RENDERING")
STATUSES = ("STARTED", "SUCCEEDED", "RETRY_PENDING", "FAILED")
# Order of statuses inside one attempt: STARTED comes first, every other status ends it.
STATUS_ORDER = {"STARTED": 0, "RETRY_PENDING": 1, "SUCCEEDED": 1, "FAILED": 1}
FINAL_JOB_STATUSES = ("SUCCEEDED", "FAILED")
MAX_ERROR_CODE = 100
MAX_RESULT_BYTES = 5_000_000


class ResultNotReadyError(Exception):
    """document.ready arrived but result.md is missing or invalid (temporary: retried)."""


@dataclass(frozen=True)
class StatusEvent:
    event_id: UUID
    job_id: UUID
    stage: str
    status: str
    attempt: int
    error_code: str | None

    @classmethod
    def parse(cls, event: dict) -> "StatusEvent":
        """Raises ValueError for anything outside the v1 job.status contract."""
        stage, status = event.get("stage"), event.get("status")
        if stage not in WORKER_STAGES or status not in STATUSES:
            raise ValueError("INVALID_STATUS_EVENT")
        error = event.get("error_code")
        if error is not None and (not isinstance(error, str) or len(error) > MAX_ERROR_CODE):
            raise ValueError("INVALID_ERROR_CODE")
        attempt = event.get("attempt")
        if not isinstance(attempt, int) or isinstance(attempt, bool) or attempt < 1:
            raise ValueError("INVALID_EVENT_ATTEMPT")
        return cls(
            event_id=UUID(str(event["event_id"])),
            job_id=UUID(str(event["job_id"])),
            stage=stage,
            status=status,
            attempt=attempt,
            error_code=error,
        )


def as_response(job):
    return {
        "job_id": str(job.id),
        "render_type": job.render_type,
        "status": job.status,
        "stage": job.stage,
        "error_code": job.error_code,
        "email_status": job.email_status,
        "email_error_code": job.email_error_code,
        "created_at": job.created_at,
        "updated_at": job.updated_at,
        "completed_at": job.completed_at,
        "email_sent_at": job.email_sent_at,
    }


def apply_status(job, event: StatusEvent, now: datetime) -> str:
    """Applies one job.status event to a job row (or any object with the same fields).

    Returns "applied", or why it was ignored: "final", "stale_stage", "stale_attempt",
    "stage_succeeded" or "stale_status".
    """
    if job.status in FINAL_JOB_STATUSES:
        return "final"
    event_rank, current_rank = RANK[event.stage], RANK[job.stage]
    if event_rank < current_rank:
        return "stale_stage"
    if event_rank == current_rank:
        current_attempt = job.stage_attempt or 0
        if job.stage_status == "SUCCEEDED":
            return "stage_succeeded"
        if event.attempt < current_attempt:
            return "stale_attempt"
        if event.attempt == current_attempt and job.stage_status is not None:
            if STATUS_ORDER[event.status] <= STATUS_ORDER[job.stage_status]:
                return "stale_status"
    else:
        # A later stage: e.g. RENDERING STARTED overtook TRANSCRIBING SUCCEEDED.
        job.stage = event.stage
        job.stage_started_at = now

    job.stage_attempt = event.attempt
    job.stage_status = event.status
    job.updated_at = now
    if event.status == "FAILED":
        job.status = "FAILED"
        job.error_code = event.error_code or "WORKER_FAILED"
        job.completed_at = now
    else:
        job.status = "PROCESSING"
        # RETRY_PENDING shows the safe reason; recovery (STARTED/SUCCEEDED) clears it.
        job.error_code = event.error_code if event.status == "RETRY_PENDING" else None
    return "applied"


def apply_document(job, now: datetime) -> str:
    """Marks the job COMPLETED/SUCCEEDED for a valid document.ready, unless it is final."""
    if job.status in FINAL_JOB_STATUSES:
        return "final"
    if job.stage != "RENDERING":
        job.stage_started_at = now
    job.stage = "COMPLETED"
    job.stage_status = "SUCCEEDED"
    job.status = "SUCCEEDED"
    job.error_code = None
    job.completed_at = now
    job.updated_at = now
    return "applied"


def check_result(path: Path) -> None:
    """result.md must be a regular, non-empty, readable UTF-8 Markdown file."""
    try:
        if path.is_symlink() or not path.is_file():
            raise ResultNotReadyError("RESULT_NOT_READY")
        size = path.stat().st_size
        if size == 0 or size > MAX_RESULT_BYTES:
            raise ResultNotReadyError("RESULT_INVALID")
        path.read_bytes().decode("utf-8")
    except UnicodeDecodeError:
        raise ResultNotReadyError("RESULT_INVALID") from None
    except OSError:
        raise ResultNotReadyError("RESULT_NOT_READY") from None


async def _lock_job(db, job_id: UUID):
    job = (
        await db.execute(select(Job).where(Job.id == job_id).with_for_update())
    ).scalar_one_or_none()
    if job is None:
        raise ValueError("UNKNOWN_JOB")
    return job


async def consume_status(db, event: dict) -> str:
    parsed = StatusEvent.parse(event)
    async with db.begin():
        if await db.get(ProcessedEvent, parsed.event_id):
            return "duplicate"
        job = await _lock_job(db, parsed.job_id)
        result = apply_status(job, parsed, datetime.now(UTC))
        db.add(
            ProcessedEvent(event_id=parsed.event_id, job_id=parsed.job_id, event_type="job.status")
        )
    return result


async def consume_document(db, event: dict, result_path: Path) -> str:
    event_id, job_id = UUID(str(event["event_id"])), UUID(str(event["job_id"]))
    async with db.begin():
        if await db.get(ProcessedEvent, event_id):
            return "duplicate"
        job = await _lock_job(db, job_id)
        if job.status in FINAL_JOB_STATUSES:
            # Replay after completion (possibly after cleanup removed result.md): nothing to do.
            result = "final"
        else:
            check_result(result_path)  # raises ResultNotReadyError -> rollback, retried
            result = apply_document(job, datetime.now(UTC))
        db.add(ProcessedEvent(event_id=event_id, job_id=job_id, event_type="document.ready"))
    return result
