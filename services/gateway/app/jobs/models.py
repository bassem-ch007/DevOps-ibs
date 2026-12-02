from datetime import datetime
from uuid import UUID, uuid4

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Uuid,
    func,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class Job(Base):
    __tablename__ = "jobs"
    __table_args__ = (
        CheckConstraint(
            "render_type IN ('course', 'discussion')",
            name="render_type_allowed",
        ),
        CheckConstraint(
            "status IN ('QUEUED', 'PROCESSING', 'SUCCEEDED', 'FAILED')",
            name="status_allowed",
        ),
        CheckConstraint(
            "stage IN ('QUEUED', 'TRANSCRIBING', 'RENDERING', 'COMPLETED')",
            name="stage_allowed",
        ),
        CheckConstraint(
            "email_status IN ('PENDING', 'SENDING', 'SENT', 'FAILED')",
            name="email_status_allowed",
        ),
        CheckConstraint("email_attempts >= 0", name="email_attempts_nonnegative"),
        CheckConstraint(
            "stage_status IS NULL OR "
            "stage_status IN ('STARTED', 'RETRY_PENDING', 'SUCCEEDED', 'FAILED')",
            name="stage_status_allowed",
        ),
        CheckConstraint(
            "stage_attempt IS NULL OR stage_attempt >= 1", name="stage_attempt_positive"
        ),
        Index(
            "ix_jobs_cleanup_due",
            "email_sent_at",
            postgresql_where=text("email_status = 'SENT' AND files_cleaned_at IS NULL"),
        ),
        Index("ix_jobs_status_stage", "status", "stage"),
        Index("ix_jobs_email_status", "email_status"),
        Index("ix_jobs_owner_created", "user_id", "created_at"),
        Index(
            "ix_jobs_processing_started",
            "stage_started_at",
            postgresql_where=text("status = 'PROCESSING'"),
        ),
        Index(
            "ix_jobs_email_retry",
            "next_email_retry_at",
            postgresql_where=text("status = 'SUCCEEDED' AND email_status = 'PENDING'"),
        ),
    )

    id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        primary_key=True,
        default=uuid4,
    )
    user_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    render_type: Mapped[str] = mapped_column(String(32), nullable=False)
    audio_filename: Mapped[str] = mapped_column(String(255), nullable=False)

    status: Mapped[str] = mapped_column(
        String(20),
        nullable=False,
        default="QUEUED",
        server_default="QUEUED",
    )
    stage: Mapped[str] = mapped_column(
        String(20),
        nullable=False,
        default="QUEUED",
        server_default="QUEUED",
    )
    email_status: Mapped[str] = mapped_column(
        String(20),
        nullable=False,
        default="PENDING",
        server_default="PENDING",
    )
    error_code: Mapped[str | None] = mapped_column(String(100), nullable=True)

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
        onupdate=func.now(),
    )
    stage_started_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    # Last applied job.status within the current stage (ordering guard, see jobs/service.py).
    stage_attempt: Mapped[int | None] = mapped_column(Integer, nullable=True)
    stage_status: Mapped[str | None] = mapped_column(String(20), nullable=True)
    # Set once the job's files were deleted after the email was SENT.
    files_cleaned_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    email_attempts: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0, server_default="0"
    )
    email_error_code: Mapped[str | None] = mapped_column(String(100), nullable=True)
    email_claimed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    next_email_retry_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    email_sent_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    completed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )
