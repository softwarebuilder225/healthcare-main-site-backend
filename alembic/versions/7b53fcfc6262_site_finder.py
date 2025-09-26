"""site_finder

Revision ID: 7b53fcfc6262
Revises: 1f51008e356c
Create Date: 2025-09-26 11:44:17.910564

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

from sqlalchemy.dialects import postgresql
from sqlalchemy.dialects.postgresql import ENUM
from common.utils.utils_alembic import create_table_safely

# revision identifiers, used by Alembic.
revision: str = '7b53fcfc6262'
down_revision: Union[str, None] = '1f51008e356c'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:

    op.execute('CREATE SCHEMA IF NOT EXISTS site_finder')

    # Create ENUM references for use in tables (enums already exist from schema file)
    site_finder_status = ENUM('in_progress', 'completed', 'archived', name='sitefinderstatus', schema='site_finder', create_type=False)
    site_status = ENUM('active', 'inactive', 'suspended', 'pending_verification', 'closed', name='sitestatus', schema='site_finder', create_type=False)


    # Create Site Finder Tables
    create_table_safely('my_site_finder',
    [
        sa.Column('id', sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column('site_finder_uq_id', sa.String(16), nullable=False, unique=True),
        sa.Column('org_id', sa.BigInteger(), nullable=False),
        sa.Column('trial_id', sa.String(255), nullable=False),
        sa.Column('version_name', sa.String(100), nullable=False),
        sa.Column('status', site_finder_status, nullable=False, server_default='in_progress'),
        sa.Column('tags', sa.ARRAY(sa.String()), server_default='{}'),
        sa.Column('notes', sa.Text()),
        # Base class columns
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('created_by', sa.BigInteger(), nullable=True),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_by', sa.BigInteger(), nullable=True),
    ],
    [
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('site_finder_uq_id', name='uq_site_finder_my_site_finder'),
    ],
        schema='site_finder'
    )

    create_table_safely('site_finder_trial_info',
    [
        sa.Column('id', sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column('site_finder_id', sa.BigInteger(), sa.ForeignKey('site_finder.my_site_finder.id', ondelete="CASCADE"), nullable=False),

        sa.Column('trial_title', sa.String(512), nullable=True),
        sa.Column('conditions', sa.ARRAY(sa.String()), nullable=True),
        sa.Column('background_scientific', sa.Text(), nullable=True),
        sa.Column('trial_rationale', sa.Text(), nullable=True),
        sa.Column('trial_constraints', sa.Text(), nullable=True),
        sa.Column('target_demographic', postgresql.JSONB(), nullable=True),
        sa.Column('primary_indication', sa.String(255), nullable=True),
        sa.Column('study_phase', sa.String(50), nullable=True),
        sa.Column('study_type', sa.String(100), nullable=True),
        sa.Column('intervention_model', sa.String(100), nullable=True),
        sa.Column('primary_purpose', sa.String(255), nullable=True),
        sa.Column('study_design', postgresql.JSONB(), server_default='{}', nullable=True),

        # Base class columns
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('created_by', sa.BigInteger(), nullable=True),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_by', sa.BigInteger(), nullable=True),
    ],
    [
        sa.PrimaryKeyConstraint('id'),
        sa.ForeignKeyConstraint(['site_finder_id'], ['site_finder.my_site_finder.id'], ondelete='CASCADE'),
        sa.UniqueConstraint('site_finder_id', name='uq_site_finder_trial_info'),
        
    ],
        schema='site_finder'
    )

    create_table_safely('my_site_finder_sites',
    [
        sa.Column('id', sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column('site_finder_id', sa.BigInteger(), sa.ForeignKey('site_finder.my_site_finder.id', ondelete="CASCADE"), nullable=False),
        sa.Column('site_id', sa.BigInteger(), sa.ForeignKey('sites.sites.id', ondelete="CASCADE"), nullable=False),

        sa.Column('status', site_status, nullable=False, server_default='active'),
        sa.Column('tags', sa.ARRAY(sa.String()), server_default='{}'),
        sa.Column('notes', sa.Text()),

        # Base class columns
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('created_by', sa.BigInteger(), nullable=True),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_by', sa.BigInteger(), nullable=True),
    ],
    [
        sa.PrimaryKeyConstraint('id'),
        sa.ForeignKeyConstraint(['site_finder_id'], ['site_finder.my_site_finder.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['site_id'], ['sites.sites.id'], ondelete='CASCADE'),
        sa.UniqueConstraint('site_finder_id', 'site_id', name='uq_site_finder_sites'),
        
    ],
        schema='site_finder'
    )


    create_table_safely('site_agent_results',
    [
        sa.Column('id', sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column('site_finder_id', sa.BigInteger(), sa.ForeignKey('site_finder.my_site_finder.id', ondelete="CASCADE"), nullable=False),
        sa.Column('conversation_id', sa.BigInteger(), sa.ForeignKey('protocol.conversations.id', ondelete="CASCADE"), nullable=False),
        sa.Column('site_id', sa.BigInteger(), sa.ForeignKey('sites.sites.id', ondelete="CASCADE"), nullable=False),

        # Base class columns
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('created_by', sa.BigInteger(), nullable=True),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_by', sa.BigInteger(), nullable=True),
    ],
    [
        sa.PrimaryKeyConstraint('id'),
        sa.ForeignKeyConstraint(['site_finder_id'], ['site_finder.my_site_finder.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['conversation_id'], ['protocol.conversations.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['site_id'], ['sites.sites.id'], ondelete='CASCADE'),
        sa.UniqueConstraint('site_finder_id', 'conversation_id', 'site_id', name='uq_site_agent_results'),
    ],
        schema='site_finder'
    )
 

def downgrade() -> None:
    # Drop tables in reverse order
    op.drop_table('site_agent_results', schema='site_finder')
    op.drop_table('my_site_finder_sites', schema='site_finder')
    op.drop_table('site_finder_trial_info', schema='site_finder')
    op.drop_table('my_site_finder', schema='site_finder')
