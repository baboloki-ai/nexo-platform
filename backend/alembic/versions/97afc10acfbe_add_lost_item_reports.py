"""add lost item reports

Revision ID: 97afc10acfbe
Revises: 9feaa18baff2
Create Date: 2026-10-08 19:54:11.823412

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '97afc10acfbe'
down_revision: Union[str, Sequence[str], None] = '9feaa18baff2'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table(
        "lost_item_reports",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column(
            "ride_id",
            sa.Integer(),
            nullable=False,
        ),
        sa.Column(
            "passenger_id",
            sa.Integer(),
            nullable=False,
        ),
        sa.Column(
            "driver_id",
            sa.Integer(),
            nullable=False,
        ),
        sa.Column("item_type", sa.String(), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column(
            "status",
            sa.String(),
            nullable=False,
            server_default="reported",
        ),
        sa.Column(
            "created_at",
            sa.DateTime(),
            nullable=False,
        ),
        sa.Column(
            "driver_responded_at",
            sa.DateTime(),
            nullable=True,
        ),
        sa.Column(
            "resolved_at",
            sa.DateTime(),
            nullable=True,
        ),
        sa.ForeignKeyConstraint(
            ["ride_id"],
            ["ride_requests.id"],
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["passenger_id"],
            ["passengers.id"],
        ),
        sa.ForeignKeyConstraint(
            ["driver_id"],
            ["users.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
    )

    op.create_index(
        "ix_lost_item_reports_id",
        "lost_item_reports",
        ["id"],
        unique=False,
    )
    op.create_index(
        "ix_lost_item_reports_ride_id",
        "lost_item_reports",
        ["ride_id"],
        unique=False,
    )
    op.create_index(
        "ix_lost_item_reports_passenger_id",
        "lost_item_reports",
        ["passenger_id"],
        unique=False,
    )
    op.create_index(
        "ix_lost_item_reports_driver_id",
        "lost_item_reports",
        ["driver_id"],
        unique=False,
    )
    op.create_index(
        "ix_lost_item_reports_status",
        "lost_item_reports",
        ["status"],
        unique=False,
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_index("ix_lost_item_reports_status", table_name="lost_item_reports")
    op.drop_index("ix_lost_item_reports_driver_id", table_name="lost_item_reports")
    op.drop_index("ix_lost_item_reports_passenger_id", table_name="lost_item_reports")
    op.drop_index("ix_lost_item_reports_ride_id", table_name="lost_item_reports")
    op.drop_index("ix_lost_item_reports_id", table_name="lost_item_reports")
    op.drop_table("lost_item_reports")
