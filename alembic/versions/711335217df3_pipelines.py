"""pipelines

Revision ID: 711335217df3
Revises: 6498f2a6dbff
Create Date: 2025-06-25 16:05:18.230583

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '711335217df3'
down_revision: Union[str, None] = '6498f2a6dbff'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    pass


def downgrade() -> None:
    """Downgrade schema."""
    pass
