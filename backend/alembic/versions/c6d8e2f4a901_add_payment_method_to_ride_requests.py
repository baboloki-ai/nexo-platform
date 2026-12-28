"""add payment method to ride requests

Revision ID: c6d8e2f4a901
Revises: b795a0e1bfe9
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "c6d8e2f4a901"
down_revision: Union[str, Sequence[str], None] = "b795a0e1bfe9"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "ride_requests",
        sa.Column(
            "payment_method",
            sa.String(),
            nullable=False,
            server_default="cash",
        ),
    )


def downgrade() -> None:
    op.drop_column("ride_requests", "payment_method")
