"""Add monitoring and email recovery fields without rewriting Sofien's auth migration.

Revision ID: 970a1d903dfe
Revises: 60b2e346bd0f
"""
from collections.abc import Sequence
import sqlalchemy as sa
from alembic import op

revision: str = "970a1d903dfe"
down_revision: str | Sequence[str] | None = "60b2e346bd0f"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

def upgrade() -> None:
    op.add_column("jobs", sa.Column("stage_started_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("jobs", sa.Column("email_attempts", sa.Integer(), nullable=False, server_default="0"))
    op.add_column("jobs", sa.Column("email_error_code", sa.String(100), nullable=True))
    op.add_column("jobs", sa.Column("email_claimed_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("jobs", sa.Column("next_email_retry_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("jobs", sa.Column("email_sent_at", sa.DateTime(timezone=True), nullable=True))
    op.create_check_constraint("email_attempts_nonnegative", "jobs", "email_attempts >= 0")
    op.create_index("ix_jobs_status_stage", "jobs", ["status", "stage"])
    op.create_index("ix_jobs_email_status", "jobs", ["email_status"])

def downgrade() -> None:
    op.drop_index("ix_jobs_email_status", table_name="jobs")
    op.drop_index("ix_jobs_status_stage", table_name="jobs")
    op.drop_constraint("ck_jobs_email_attempts_nonnegative", "jobs", type_="check")
    for column in ("email_sent_at", "next_email_retry_at", "email_claimed_at", "email_error_code", "email_attempts", "stage_started_at"):
        op.drop_column("jobs", column)
