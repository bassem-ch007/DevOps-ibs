"""Align job/outbox indexes and uniqueness with the agreed Gateway schema.

Revision ID: 3c6f7b4d2a11
Revises: 970a1d903dfe

Preserves the existing auth tables, jobs, outbox_events and processed_events.
Apply only after verifying there are no duplicate (job_id,event_type)
outbox rows; the unique constraint intentionally rejects them.
"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "3c6f7b4d2a11"
down_revision: str | Sequence[str] | None = "970a1d903dfe"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_index("ix_jobs_owner_created", "jobs", ["user_id", "created_at"])
    op.create_index(
        "ix_jobs_processing_started", "jobs", ["stage_started_at"],
        postgresql_where=sa.text("status = 'PROCESSING'"),
    )
    op.create_index(
        "ix_jobs_email_retry", "jobs", ["next_email_retry_at"],
        postgresql_where=sa.text("status = 'SUCCEEDED' AND email_status = 'PENDING'"),
    )
    op.create_unique_constraint("uq_outbox_job_event", "outbox_events", ["job_id", "event_type"])
    op.create_index(
        "ix_outbox_due", "outbox_events", ["next_attempt_at", "created_at"],
        postgresql_where=sa.text("published_at IS NULL"),
    )


def downgrade() -> None:
    op.drop_index("ix_outbox_due", table_name="outbox_events")
    op.drop_constraint("uq_outbox_job_event", "outbox_events", type_="unique")
    op.drop_index("ix_jobs_email_retry", table_name="jobs")
    op.drop_index("ix_jobs_processing_started", table_name="jobs")
    op.drop_index("ix_jobs_owner_created", table_name="jobs")
