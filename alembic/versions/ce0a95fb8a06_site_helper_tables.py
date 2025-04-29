"""Site Helper Tables

Revision ID: ce0a95fb8a06
Revises: 887bacbb266e
Create Date: 2025-04-29 02:37:17.047098

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql
from common.utils.utils_alembic import create_table_safely




# revision identifiers, used by Alembic.
revision: str = 'ce0a95fb8a06'
down_revision: Union[str, None] = '887bacbb266e'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    
    # Create site_conditions table
    create_table_safely('site_conditions',
    [
        sa.Column('id', sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column('site_id', sa.BigInteger(), nullable=False),
        sa.Column('condition_name', sa.String(255), nullable=False, index=True),
        sa.Column('normalized_name', sa.String(255), nullable=False, index=True),
        sa.Column('trial_count', sa.Integer(), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('created_by', sa.BigInteger(), nullable=True),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_by', sa.BigInteger(), nullable=True),
    ],
    [
        sa.PrimaryKeyConstraint('id'),
        sa.ForeignKeyConstraint(['site_id'], ['sites.sites.id'], ondelete='CASCADE'),
        sa.UniqueConstraint('site_id', 'condition_name', name='uq_site_conditions'),
    ],
        schema='sites'
    )
    
    # Create site_sponsors table
    create_table_safely('site_sponsors',
    [
        sa.Column('id', sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column('site_id', sa.BigInteger(), nullable=False),
        sa.Column('sponsor_name', sa.String(255), nullable=False, index=True),
        sa.Column('normalized_name', sa.String(255), nullable=False, index=True),
        sa.Column('agency_class', sa.String(50), nullable=True),
        sa.Column('trial_count', sa.Integer(), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('created_by', sa.BigInteger(), nullable=True),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_by', sa.BigInteger(), nullable=True),
    ],
    [
        sa.PrimaryKeyConstraint('id'),
        sa.ForeignKeyConstraint(['site_id'], ['sites.sites.id'], ondelete='CASCADE'),
        sa.UniqueConstraint('site_id', 'sponsor_name', name='uq_site_sponsors'),
    ],
        schema='sites'
    )

    create_table_safely('featured_sites',
    [
        sa.Column('id', sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column('site_id', sa.BigInteger(), nullable=False),
        sa.Column('title', sa.String(255), nullable=True),
        sa.Column('description', sa.Text(), nullable=True),
        sa.Column('feature_type', sa.String(50), nullable=False, server_default='standard'),
        sa.Column('display_order', sa.Integer(), nullable=False, server_default='1'),
        sa.Column('highlight_color', sa.String(30), nullable=True),
        sa.Column('custom_image_url', sa.String(255), nullable=True),
        sa.Column('is_active', sa.Boolean(), nullable=False, server_default='true'),
        sa.Column('start_date', sa.DateTime(timezone=True), nullable=True),
        sa.Column('end_date', sa.DateTime(timezone=True), nullable=True),
        sa.Column('additional_info', postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('created_by', sa.BigInteger(), nullable=True),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_by', sa.BigInteger(), nullable=True),
    ],
    [
        sa.PrimaryKeyConstraint('id'),
        sa.ForeignKeyConstraint(['site_id'], ['sites.sites.id'], ondelete='CASCADE'),
        sa.UniqueConstraint('site_id', name='uq_sites_featured_sites'),
    ],
        schema='sites'
    )

    
def downgrade() -> None:
    """Downgrade schema."""

    op.drop_table('featured_sites', schema='sites')
    op.drop_table('site_sponsors', schema='sites')
    op.drop_table('site_conditions', schema='sites')
