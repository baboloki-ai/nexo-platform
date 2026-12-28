"""add provider verification timestamp

Revision ID: cc7af601ab43
Revises: c6d8e2f4a901
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "cc7af601ab43"
down_revision: Union[str, Sequence[str], None] = "c6d8e2f4a901"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "payments",
        sa.Column(
            "provider_verified_at",
            sa.DateTime(),
            nullable=True,
        ),
    )


def downgrade() -> None:
    op.drop_column("payments", "provider_verified_at")