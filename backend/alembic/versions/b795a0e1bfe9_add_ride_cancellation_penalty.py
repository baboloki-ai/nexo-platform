"""add ride cancellation penalty

Revision ID: b795a0e1bfe9
Revises: 97afc10acfbe
Create Date: 2026-10-09 18:09:01.878008

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'b795a0e1bfe9'
down_revision: Union[str, Sequence[str], None] = '97afc10acfbe'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.add_column(
        "ride_requests",
        sa.Column(
            "cancellation_penalty",
            sa.Numeric(10, 2),
            nullable=False,
            server_default="0",
        ),
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_column("ride_requests", "cancellation_penalty")


