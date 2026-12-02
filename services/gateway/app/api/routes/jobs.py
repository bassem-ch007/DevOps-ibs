"""Authenticated audio submission and owner-only job status; auth code is unchanged."""

import shutil
from datetime import UTC, datetime
from pathlib import Path
from typing import Annotated
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, File, Form, HTTPException, Request, UploadFile
from sqlalchemy import select

from app.api.routes.auth import DbSession, get_current_user
from app.auth.models import User
from app.jobs.audio import (
    ALLOWED_EXTENSIONS,
    HEADER_BYTES,
    OUTPUT_NAME,
    AudioConversionError,
    convert_to_m4a,
    valid_header,
)
from app.jobs.models import Job
from app.jobs.schemas import JobAccepted, JobResponse, error
from app.jobs.service import as_response
from app.messaging.models import OutboxEvent

router = APIRouter(prefix="/jobs", tags=["jobs"])
TYPES = {"course", "discussion"}
CHUNK = 1024 * 1024

# Kept for existing imports and tests.
FORMATS = set(ALLOWED_EXTENSIONS)


def build_audio_ready(job_id: UUID, event_id: UUID, render_type: str) -> dict:
    """audio.ready v1 (docs/EVENT_CONTRACT.md), including the retained compatibility keys."""
    return {
        "event_id": str(event_id),
        "event_type": "audio.ready",
        "job_id": str(job_id),
        "schema_version": 1,
        "attempt": 1,
        "created_at": datetime.now(UTC).isoformat(),
        "render_type": render_type,
        "audio_filename": OUTPUT_NAME,
        # Compatibility keys kept by decision (GW-13); workers ignore them.
        "file_path": f"gateway/{job_id}/{OUTPUT_NAME}",
        "language": "en",
        "input_type": "lecture" if render_type == "course" else "meeting",
        "output_type": "summary" if render_type == "course" else "key_points",
    }


@router.post(
    "",
    status_code=202,
    response_model=JobAccepted,
    summary="Submit an English audio file",
    description=(
        "Multipart form: `audio` (.mp3, .wav, .m4a or .flac, at most 24,000,000 bytes, English "
        "speech) and `render_type` (`course` or `discussion`). The file is checked and "
        "converted to m4a, then the job is queued. The finished Markdown is emailed to the "
        "account's address. "
        "Requires the session cookie, a trusted `Origin` and an `X-CSRF-Token` header."
    ),
    responses={
        401: error("Not logged in or session expired"),
        403: error("Untrusted or missing Origin, or missing X-CSRF-Token header"),
        413: error("File larger than 24,000,000 bytes, or too long after conversion"),
        422: {
            "description": "Unsupported format, content not matching the extension, not decodable, "
            "empty file, language other than en, unknown render_type, or a missing field"
        },
    },
)
async def post_job(
    request: Request,
    db: DbSession,
    audio: Annotated[UploadFile, File()],
    render_type: Annotated[str, Form()],
    user: Annotated[User, Depends(get_current_user)],
    language: Annotated[str, Form()] = "en",
):
    settings = request.app.state.settings
    try:
        if render_type not in TYPES:
            raise HTTPException(422, "Unsupported render type: use course or discussion")
        if language.strip().lower() != "en":
            raise HTTPException(422, "Only English audio is supported")
        ext = Path(audio.filename or "").suffix.lower()
        if ext not in ALLOWED_EXTENSIONS:
            raise HTTPException(422, "Unsupported audio format: use .mp3, .wav, .m4a or .flac")

        job_id, event_id = uuid4(), uuid4()
        directory = settings.gateway_work_dir / str(job_id)
        directory.mkdir(parents=True, exist_ok=False)
    except BaseException:
        await audio.close()
        raise

    upload = directory / ".upload.part"
    maximum = settings.max_upload_bytes
    length, head = 0, b""
    try:
        with upload.open("xb") as output:
            while chunk := await audio.read(CHUNK):
                length += len(chunk)
                if length > maximum:
                    raise HTTPException(413, f"Audio exceeds the {maximum:,} byte upload limit")
                if len(head) < HEADER_BYTES:
                    head += chunk[: HEADER_BYTES - len(head)]
                output.write(chunk)
        if not length:
            raise HTTPException(422, "Audio file is empty")
        if not valid_header(ext, head):
            raise HTTPException(422, "Audio content does not match its file extension")

        try:
            final = await convert_to_m4a(
                upload,
                directory,
                binary=settings.ffmpeg_binary,
                bitrate=settings.audio_bitrate,
                timeout=settings.conversion_timeout_seconds,
            )
        except AudioConversionError:
            raise HTTPException(422, "Audio could not be decoded") from None
        upload.unlink(missing_ok=True)
        if final.stat().st_size > maximum:
            raise HTTPException(413, "Audio is too long to transcribe in one request")

        db.add(Job(id=job_id, user_id=user.id, render_type=render_type, audio_filename=OUTPUT_NAME))
        db.add(
            OutboxEvent(
                event_id=event_id,
                job_id=job_id,
                payload=build_audio_ready(job_id, event_id, render_type),
            )
        )
        await db.commit()
    except BaseException:
        await db.rollback()
        shutil.rmtree(directory, ignore_errors=True)
        raise
    finally:
        await audio.close()
    return {"job_id": str(job_id), "status": "QUEUED"}


@router.get(
    "/{job_id}",
    response_model=JobResponse,
    summary="Get the state of one of your jobs",
    description="Poll every 3-5 s until `status` is FAILED or `email_status` is SENT or FAILED.",
    responses={
        401: error("Not logged in or session expired"),
        404: error("Unknown job, or a job owned by another user"),
        422: {"description": "job_id is not a UUID"},
    },
)
async def get_job(job_id: UUID, db: DbSession, user: Annotated[User, Depends(get_current_user)]):
    job = (
        await db.execute(select(Job).where(Job.id == job_id, Job.user_id == user.id))
    ).scalar_one_or_none()
    if job is None:
        raise HTTPException(404, "Job not found")
    return as_response(job)
