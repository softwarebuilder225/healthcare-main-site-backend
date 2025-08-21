"""app_store

Revision ID: df7f510f5272
Revises: f2268d647be7
Create Date: 2025-08-21 20:54:55.054160

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql
from common.utils.utils_alembic import create_table_safely


# revision identifiers, used by Alembic.
revision: str = 'df7f510f5272'
down_revision: Union[str, None] = 'f2268d647be7'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    
    # Create app_list table
    create_table_safely('app_list',
    [
        sa.Column('id', sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column('app_uq_name_id', sa.String(100), nullable=False),
        sa.Column('name', sa.String(255), nullable=False),
        sa.Column('description', sa.Text(), nullable=True),
        sa.Column('category', sa.ARRAY(sa.String()), nullable=False, server_default='{}'),
        sa.Column('type', sa.ARRAY(sa.String()), nullable=False, server_default='{}'),
        sa.Column('vendor', sa.String(255), nullable=True),
        sa.Column('vendor_website', sa.String(512), nullable=True),
        sa.Column('documentation_url', sa.String(512), nullable=True),
        sa.Column('support_email', sa.String(255), nullable=True),
        sa.Column('support_phone', sa.String(50), nullable=True),
        sa.Column('version', sa.String(50), nullable=True),
        sa.Column('is_featured', sa.Boolean(), server_default='false', nullable=True),
        sa.Column('is_active', sa.Boolean(), server_default='true', nullable=True),
        sa.Column('is_verified', sa.Boolean(), server_default='false', nullable=True),
        sa.Column('pricing_model', postgresql.JSONB(), server_default='{}', nullable=True),
        sa.Column('app_info', postgresql.JSONB(), server_default='{}', nullable=True),
        sa.Column('app_config', postgresql.JSONB(), server_default='{}', nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('created_by', sa.BigInteger(), nullable=True),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_by', sa.BigInteger(), nullable=True),
    ],
    [
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('app_uq_name_id', name='uq_apps_app_uq_name_id'),
    ],
        schema='kitsa'
    )

    # Create org_app_access table
    create_table_safely('org_app_access',
    [
        sa.Column('id', sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column('app_id', sa.BigInteger(), nullable=False),
        sa.Column('org_id', sa.BigInteger(), nullable=False),
        sa.Column('is_active', sa.Boolean(), server_default='true', nullable=True),
        sa.Column('access_level', sa.String(50), server_default='basic', nullable=True),
        sa.Column('subscription_start', sa.DateTime(timezone=True), nullable=True),
        sa.Column('subscription_end', sa.DateTime(timezone=True), nullable=True),
        sa.Column('tags', sa.ARRAY(sa.String()), server_default='{}', nullable=True),
        sa.Column('notes', sa.Text(), nullable=True),
        sa.Column('additional_config', postgresql.JSONB(), server_default='{}', nullable=True),
        sa.Column('usage_metrics', postgresql.JSONB(), server_default='{}', nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('created_by', sa.BigInteger(), nullable=True),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_by', sa.BigInteger(), nullable=True),
    ],
    [
        sa.PrimaryKeyConstraint('id'),
        sa.ForeignKeyConstraint(['app_id'], ['kitsa.app_list.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['org_id'], ['users.organizations.id'], ondelete='CASCADE'),
        sa.UniqueConstraint('app_id', 'org_id', name='uq_apps_org_app_access'),
    ],
        schema='kitsa'
    )


def downgrade() -> None:
    """Downgrade schema."""
    # Drop tables in reverse order
    op.drop_table('org_app_access', schema='kitsa')
    op.drop_table('app_list', schema='kitsa')
