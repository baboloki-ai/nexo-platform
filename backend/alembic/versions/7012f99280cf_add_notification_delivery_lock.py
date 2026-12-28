"""add notification delivery lock

Revision ID: 7012f99280cf
Revises: 397847460a0d
Create Date: 2026-11-20 21:17:17.840534

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '7012f99280cf'
down_revision: Union[str, Sequence[str], None] = '397847460a0d'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.add_column(
        'notifications',
        sa.Column('locked_until', sa.DateTime(), nullable=True)
    )

def downgrade() -> None:
    """Downgrade schema."""
    op.drop_column('notifications', 'locked_until')