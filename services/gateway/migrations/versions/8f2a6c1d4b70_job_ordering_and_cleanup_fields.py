"""job ordering guard and post-SENT cleanup fields

Revision ID: 8f2a6c1d4b70
Revises: 3c6f7b4d2a11
Create Date: 2026-12-02 12:00:00

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "8f2a6c1d4b70"
down_revision: str | Sequence[str] | None = "3c6f7b4d2a11"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("jobs", sa.Column("stage_attempt", sa.Integer(), nullable=True))
    op.add_column("jobs", sa.Column("stage_status", sa.String(20), nullable=True))
    op.add_column("jobs", sa.Column("files_cleaned_at", sa.DateTime(timezone=True), nullable=True))
    op.create_check_constraint(
        "stage_status_allowed",
        "jobs",
        "stage_status IS NULL OR "
        "stage_status IN ('STARTED', 'RETRY_PENDING', 'SUCCEEDED', 'FAILED')",
    )
    op.create_check_constraint(
        "stage_attempt_positive", "jobs", "stage_attempt IS NULL OR stage_attempt >= 1"
    )
    op.create_index(
        "ix_jobs_cleanup_due",
        "jobs",
        ["email_sent_at"],
        postgresql_where=sa.text("email_status = 'SENT' AND files_cleaned_at IS NULL"),
    )


def downgrade() -> None:
    op.drop_index("ix_jobs_cleanup_due", table_name="jobs")
    op.drop_constraint("ck_jobs_stage_attempt_positive", "jobs", type_="check")
    op.drop_constraint("ck_jobs_stage_status_allowed", "jobs", type_="check")
    op.drop_column("jobs", "files_cleaned_at")
    op.drop_column("jobs", "stage_status")
    op.drop_column("jobs", "stage_attempt")
