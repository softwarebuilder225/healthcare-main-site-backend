"""site finder schema and enums

Revision ID: 1f51008e356c
Revises: ba237afd8349
Create Date: 2025-09-26 11:42:19.211843

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

from sqlalchemy.dialects import postgresql
from sqlalchemy.dialects.postgresql import ENUM
from common.utils.utils_alembic import create_enum_if_not_exists

# revision identifiers, used by Alembic.
revision: str = '1f51008e356c'
down_revision: Union[str, None] = 'ba237afd8349'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:

    op.execute('CREATE SCHEMA IF NOT EXISTS site_finder')

    # -----------------
    # Site Finder ENUMS
    # -----------------
    create_enum_if_not_exists('sitefinderstatus', ['in_progress', 'completed', 'archived'], schema='site_finder')
    create_enum_if_not_exists('sitestatus',['active', 'inactive', 'suspended', 'pending_verification', 'closed'], schema='site_finder')


def downgrade() -> None:
    # Drop enums in reverse order
    op.execute('DROP TYPE IF EXISTS site_finder.sitestatus')
    op.execute('DROP TYPE IF EXISTS site_finder.sitefinderstatus')
