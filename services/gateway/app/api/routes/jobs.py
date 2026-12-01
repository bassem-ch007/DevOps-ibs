"""Authenticated audio submission and owner-only job status; auth code is unchanged."""
import os
import shutil
from datetime import UTC, datetime
from pathlib import Path
from uuid import UUID, uuid4
from typing import Annotated

from fastapi import APIRouter, Depends, File, Form, HTTPException, Request, UploadFile
from sqlalchemy import select
from app.api.routes.auth import DbSession, get_current_user
from app.auth.models import User
from app.jobs.models import Job
from app.jobs.service import as_response
from app.messaging.models import OutboxEvent

router = APIRouter(prefix="/jobs", tags=["jobs"])
TYPES = {"course", "discussion"}
FORMATS = {".wav", ".mp3", ".flac", ".m4a", ".mpeg", ".mpga", ".ogg", ".webm"}

def valid_header(ext: str, header: bytes) -> bool:
    if ext == ".wav":
        return header.startswith(b"RIFF") and header[8:12] == b"WAVE"
    if ext == ".flac":
        return header.startswith(b"fLaC")
    if ext == ".ogg":
        return header.startswith(b"OggS")
    if ext == ".webm":
        return header.startswith(b"\x1a\x45\xdf\xa3")
    if ext == ".m4a":
        return len(header) >= 12 and header[4:8] == b"ftyp"
    if ext in (".mp3", ".mpeg", ".mpga"):
        return header.startswith(b"ID3") or (len(header) >= 2 and header[0] == 0xFF and header[1] & 0xE0 == 0xE0)
    return False

@router.post("", status_code=202)
async def post_job(
    request: Request,
    db: DbSession,
    audio: Annotated[UploadFile, File()],
    render_type: Annotated[str, Form()],
    user: Annotated[User, Depends(get_current_user)],
    language: Annotated[str, Form()] = "en",
):
    if render_type not in TYPES:
        raise HTTPException(422, "Unsupported render type")
    if language not in {"en", "fr", "ar", "es", "de"}:
        raise HTTPException(422, "Unsupported audio language")
    ext = Path(audio.filename or "").suffix.lower()
    if ext not in FORMATS:
        raise HTTPException(422, "Unsupported audio format")
    job_id, event_id = uuid4(), uuid4()
    directory = request.app.state.settings.gateway_work_dir / str(job_id)
    directory.mkdir(parents=True, exist_ok=False)
    temporary, final = directory / ".upload.part", directory / f"source{ext}"
    maximum = request.app.state.settings.max_upload_bytes
    length, head = 0, b""
    try:
        with temporary.open("xb") as output:
            while chunk := await audio.read(1024 * 1024):
                length += len(chunk)
                if length > maximum:
                    raise HTTPException(413, "Audio exceeds upload limit")
                if len(head) < 16:
                    head += chunk[:16-len(head)]
                output.write(chunk)
        if not length or not valid_header(ext, head):
            raise HTTPException(422, "Audio signature invalid or file empty")
        # Signature sniffing is an initial filter, not a full audio decoder.
        # An invalid codec/container is reported by the Transcriber via job.status.
        os.replace(temporary, final)
        job = Job(id=job_id, user_id=user.id, render_type=render_type, audio_filename=final.name)
        event = {
            "event_id": str(event_id), "event_type": "audio.ready", "job_id": str(job_id),
            "schema_version": 1, "attempt": 1, "created_at": datetime.now(UTC).isoformat(),
            "render_type": render_type, "audio_filename": final.name,
            # Compatibility with currently implemented workers. They require a
            # relative file_path and older input_type/output_type fields.
            "file_path": f"gateway/{job_id}/{final.name}",
            "language": language,
            "input_type": "lecture" if render_type == "course" else "meeting",
            "output_type": "summary" if render_type == "course" else "key_points",
        }
        db.add(job)
        db.add(OutboxEvent(event_id=event_id, job_id=job_id, payload=event))
        await db.commit()
    except Exception:
        await db.rollback()
        shutil.rmtree(directory, ignore_errors=True)
        raise
    finally:
        await audio.close()
    return {"job_id": str(job_id), "status": "QUEUED"}

@router.get("/{job_id}")
async def get_job(job_id: UUID, db: DbSession, user: Annotated[User, Depends(get_current_user)]):
    job = (await db.execute(select(Job).where(Job.id == job_id, Job.user_id == user.id))).scalar_one_or_none()
    if job is None:
        raise HTTPException(404, "Job not found")
    return as_response(job)
