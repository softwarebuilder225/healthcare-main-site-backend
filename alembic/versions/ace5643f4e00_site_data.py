"""Site Data

Revision ID: ace5643f4e00
Revises: d8685ff50b29
Create Date: 2025-08-02 10:05:17.483584

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'ace5643f4e00'
down_revision: Union[str, None] = 'd8685ff50b29'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    pass


def downgrade() -> None:
    """Downgrade schema."""
    pass
