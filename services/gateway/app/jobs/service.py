"""Monotonic Gateway-only processing state. One row per audio submission."""
from datetime import UTC, datetime
from uuid import UUID
from sqlalchemy import select
from app.jobs.models import Job
from app.messaging.models import ProcessedEvent

RANK = {"QUEUED": 0, "TRANSCRIBING": 1, "RENDERING": 2, "COMPLETED": 3}

def as_response(job):
    return {
        "job_id": str(job.id), "status": job.status, "stage": job.stage,
        "email_status": job.email_status, "error_code": job.error_code,
        "email_error_code": job.email_error_code,
        "created_at": job.created_at, "updated_at": job.updated_at,
    }

async def consume_status(db, event):
    event_id, job_id = UUID(str(event["event_id"])), UUID(str(event["job_id"]))
    stage, status = event["stage"], event["status"]
    if stage not in ("TRANSCRIBING", "RENDERING") or status not in ("STARTED", "SUCCEEDED", "RETRY_PENDING", "FAILED"):
        raise ValueError("INVALID_STATUS_EVENT")
    error = event.get("error_code")
    if error is not None and (not isinstance(error, str) or len(error) > 100):
        raise ValueError("INVALID_ERROR_CODE")
    async with db.begin():
        if await db.get(ProcessedEvent, event_id):
            return "duplicate"
        job = (await db.execute(select(Job).where(Job.id == job_id).with_for_update())).scalar_one_or_none()
        if job is None:
            raise ValueError("UNKNOWN_JOB")
        rank, current = RANK[stage], RANK[job.stage]
        result = "stale"
        if job.status not in ("SUCCEEDED", "FAILED") and rank >= current:
            # A rendering event may arrive before the transcription progress event.
            now = datetime.now(UTC)
            if rank > current:
                job.stage_started_at = now
            job.stage = stage
            job.updated_at = now
            job.status = "FAILED" if status == "FAILED" else "PROCESSING"
            job.error_code = (error or "WORKER_FAILED") if status == "FAILED" else (error if status == "RETRY_PENDING" else None)
            result = "applied"
        db.add(ProcessedEvent(event_id=event_id, job_id=job_id, event_type="job.status"))
    return result

async def consume_document(db, event):
    event_id, job_id = UUID(str(event["event_id"])), UUID(str(event["job_id"]))
    async with db.begin():
        if await db.get(ProcessedEvent, event_id):
            return "duplicate"
        job = (await db.execute(select(Job).where(Job.id == job_id).with_for_update())).scalar_one_or_none()
        if job is None:
            raise ValueError("UNKNOWN_JOB")
        disposition = "stale"
        if job.status != "FAILED":
            job.stage = "COMPLETED"
            job.status = "SUCCEEDED"
            job.error_code = None
            job.completed_at = datetime.now(UTC)
            job.updated_at = datetime.now(UTC)
            disposition = "applied"
        db.add(ProcessedEvent(event_id=event_id, job_id=job_id, event_type="document.ready"))
    return disposition
