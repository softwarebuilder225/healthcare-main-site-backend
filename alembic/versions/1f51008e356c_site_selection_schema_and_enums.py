"""site selection schema and enums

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

    op.execute('CREATE SCHEMA IF NOT EXISTS site_selection')

    # ---------------------
    # Site Selection ENUMS
    # ---------------------
    create_enum_if_not_exists('siteselectionstatus', ['in_progress', 'completed', 'archived'], schema='site_selection')
    create_enum_if_not_exists('sitestatus',['shortlisted', 'qualified', 'disqualified', 'in_progress', 'archived'], schema='site_selection')

    # ----------------------
    # Site Feasibility ENUMS
    # ----------------------
    create_enum_if_not_exists('activitytype', ['note', 'document_upload', 'status_update', 'meeting_scheduled', 'task_assigned', 'follow_up_request',], schema='site_selection')
    create_enum_if_not_exists('prioritytype', ['low', 'medium', 'high', 'urgent'], schema='site_selection')

def downgrade() -> None:
    # Drop enums in reverse order
    op.execute('DROP TYPE IF EXISTS site_selection.prioritytype')
    op.execute('DROP TYPE IF EXISTS site_selection.activitytype')
    op.execute('DROP TYPE IF EXISTS site_selection.sitestatus')
    op.execute('DROP TYPE IF EXISTS site_selection.siteselectionstatus')
