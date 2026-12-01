"""add optional user full name

Revision ID: 60b2e346bd0f
Revises: d24cdd3e9504
Create Date: 2026-12-01 17:49:51.896979

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "60b2e346bd0f"
down_revision: str | Sequence[str] | None = "d24cdd3e9504"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Add the optional full name to users."""
    op.add_column(
        "users",
        sa.Column("full_name", sa.String(length=120), nullable=True),
    )


def downgrade() -> None:
    """Remove the optional full name from users."""
    op.drop_column("users", "full_name")
