"""add notification claim token

Revision ID: e96ea59c8781
Revises: 7012f99280cf
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = 'e96ea59c8781'
down_revision: Union[str, Sequence[str], None] = '7012f99280cf'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        'notifications',
        sa.Column('claim_token', sa.String(length=36), nullable=True)
    )


def downgrade() -> None:
    op.drop_column('notifications', 'claim_token')