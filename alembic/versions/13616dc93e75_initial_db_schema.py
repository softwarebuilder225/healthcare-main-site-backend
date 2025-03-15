"""Initial DB & Schema

Revision ID: 13616dc93e75
Revises: 
Create Date: 2025-03-15 16:40:46.490870

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '13616dc93e75'
down_revision: Union[str, None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.execute('DROP SCHEMA IF EXISTS kitsa CASCADE')
    op.execute('CREATE SCHEMA IF NOT EXISTS kitsa')
    op.execute('CREATE EXTENSION IF NOT EXISTS postgis')
    op.execute('CREATE EXTENSION IF NOT EXISTS vector')


def downgrade() -> None:
    op.execute('DROP EXTENSION IF EXISTS vector')
    op.execute('DROP EXTENSION IF EXISTS postgis')
    op.execute('DROP SCHEMA IF EXISTS kitsa CASCADE')

