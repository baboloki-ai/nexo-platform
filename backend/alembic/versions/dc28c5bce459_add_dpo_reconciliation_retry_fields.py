"""add DPO reconciliation retry fields

Revision ID: dc28c5bce459
Revises: cc7af601ab43
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "dc28c5bce459"
down_revision: Union[str, Sequence[str], None] = "cc7af601ab43"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "payments",
        sa.Column(
            "reconciliation_attempts",
            sa.Integer(),
            nullable=False,
            server_default=sa.text("0"),
        ),
    )

    op.add_column(
        "payments",
        sa.Column(
            "reconciliation_next_attempt_at",
            sa.DateTime(),
            nullable=True,
        ),
    )

    op.add_column(
        "payments",
        sa.Column(
            "reconciliation_last_error",
            sa.String(),
            nullable=True,
        ),
    )


def downgrade() -> None:
    op.drop_column(
        "payments",
        "reconciliation_last_error",
    )

    op.drop_column(
        "payments",
        "reconciliation_next_attempt_at",
    )

    op.drop_column(
        "payments",
        "reconciliation_attempts",
    )