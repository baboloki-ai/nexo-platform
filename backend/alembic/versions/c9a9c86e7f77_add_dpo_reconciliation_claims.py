"""add DPO reconciliation claims

Revision ID: c9a9c86e7f77
Revises: e96ea59c8781
Create Date: 2026-11-22 13:33:51.405624

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'c9a9c86e7f77'
down_revision: Union[str, Sequence[str], None] = 'e96ea59c8781'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        'payments',
        sa.Column(
            'reconciliation_claim_token',
            sa.String(length=36),
            nullable=True,
        ),
    )
    op.add_column(
        'payments',
        sa.Column(
            'reconciliation_claimed_until',
            sa.DateTime(),
            nullable=True,
        ),
    )


def downgrade() -> None:
    op.drop_column('payments', 'reconciliation_claimed_until')
    op.drop_column('payments', 'reconciliation_claim_token')
