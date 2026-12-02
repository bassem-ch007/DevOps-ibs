"""Public response models of the job routes (they drive the OpenAPI / Swagger schemas)."""

from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field

JobStatusValue = Literal["QUEUED", "PROCESSING", "SUCCEEDED", "FAILED"]
JobStageValue = Literal["QUEUED", "TRANSCRIBING", "RENDERING", "COMPLETED"]
EmailStatusValue = Literal["PENDING", "SENDING", "SENT", "FAILED"]
RenderTypeValue = Literal["course", "discussion"]


class JobAccepted(BaseModel):
    """Returned by POST /jobs once the audio is stored and the job is queued."""

    job_id: UUID = Field(description="Opaque job id; poll GET /jobs/{job_id} with it.")
    status: Literal["QUEUED"] = "QUEUED"


class JobResponse(BaseModel):
    """Processing and email state of one job. Never contains file paths or document content."""

    job_id: UUID
    render_type: RenderTypeValue
    status: JobStatusValue = Field(description="Overall state. SUCCEEDED and FAILED are final.")
    stage: JobStageValue = Field(
        description="Pipeline step. On FAILED: the step that failed (TRANSCRIBING or RENDERING)."
    )
    error_code: str | None = Field(
        default=None,
        description="Short code. While PROCESSING: reason of a pending automatic retry. "
        "On FAILED: why processing failed.",
    )
    email_status: EmailStatusValue = Field(
        description="Email delivery, independent of processing. SENT = accepted by the mail server."
    )
    email_error_code: str | None = Field(
        default=None, description="Short SMTP error code, or null."
    )
    created_at: datetime
    updated_at: datetime
    completed_at: datetime | None = Field(
        default=None, description="When processing ended (succeeded or failed)."
    )
    email_sent_at: datetime | None = None


class ErrorResponse(BaseModel):
    """Error body of the gateway's own errors (validation errors use FastAPI's list format)."""

    detail: str


def error(description: str) -> dict:
    return {"model": ErrorResponse, "description": description}
