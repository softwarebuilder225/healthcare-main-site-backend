"""site_selection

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

    # Create ENUM references for use in tables (enums already exist from schema file)
    site_selection_status = ENUM('in_progress', 'completed', 'archived', name='siteselectionstatus', schema='site_selection', create_type=False)
    site_status = ENUM('shortlisted', 'qualified', 'disqualified', 'in_progress', 'archived', name='sitestatus', schema='site_selection', create_type=False)
    activity_type = ENUM('note', 'document_upload', 'status_update', 'meeting_scheduled', 'task_assigned', 'follow_up_request', name='activitytype', schema='site_selection', create_type=False)
    priority_type = ENUM('low', 'medium', 'high', 'urgent', name='prioritytype', schema='site_selection', create_type=False)

    # Create Site Selection Tables
    create_table_safely('my_site_selection',
    [
        sa.Column('id', sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column('site_selection_uq_id', sa.String(16), nullable=False, unique=True),
        sa.Column('org_id', sa.BigInteger(), nullable=False),
        sa.Column('trial_id', sa.String(255), nullable=False),
        sa.Column('version_name', sa.String(100), nullable=False),
        sa.Column('status', site_selection_status, nullable=False, server_default='in_progress'),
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
        sa.UniqueConstraint('site_selection_uq_id', name='uq_site_selection_my_site_selection'),
    ],
        schema='site_selection'
    )

    create_table_safely('site_selection_trial_info',
    [
        sa.Column('id', sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column('site_selection_id', sa.BigInteger(), sa.ForeignKey('site_selection.my_site_selection.id', ondelete="CASCADE"), nullable=False),

        sa.Column('trial_title', sa.String(512), nullable=True),
        sa.Column('conditions', sa.ARRAY(sa.String()), nullable=True),
        sa.Column('trial_info', sa.Text(), nullable=True),

        # Base class columns
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('created_by', sa.BigInteger(), nullable=True),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_by', sa.BigInteger(), nullable=True),
    ],
    [
        sa.PrimaryKeyConstraint('id'),
        sa.ForeignKeyConstraint(['site_selection_id'], ['site_selection.my_site_selection.id'], ondelete='CASCADE'),
        sa.UniqueConstraint('site_selection_id', name='uq_site_selection_trial_info'),
        
    ],
        schema='site_selection'
    )

    create_table_safely('site_selection_team_members',
    [
        sa.Column('id', sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column('site_selection_id', sa.BigInteger(), sa.ForeignKey('site_selection.my_site_selection.id', ondelete="CASCADE"), nullable=False),
        sa.Column('user_id', sa.BigInteger(), sa.ForeignKey('users.users.id', ondelete="CASCADE"), nullable=False),
        sa.Column('role', sa.String(100), nullable=False),

        sa.Column('can_edit', sa.Boolean(), nullable=False, server_default=sa.text('false')),
        sa.Column('can_manage_team', sa.Boolean(), nullable=False, server_default=sa.text('false')),

        # Base class columns
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('created_by', sa.BigInteger(), nullable=True),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_by', sa.BigInteger(), nullable=True),
    ],
    [
        sa.PrimaryKeyConstraint('id'),
        sa.ForeignKeyConstraint(['site_selection_id'], ['site_selection.my_site_selection.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['user_id'], ['users.users.id'], ondelete='CASCADE'),
        sa.UniqueConstraint('site_selection_id', 'user_id', name='uq_site_selection_team_member'),
    ],
        schema='site_selection'
    )

    create_table_safely('my_site_selection_sites',
    [
        sa.Column('id', sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column('site_selection_id', sa.BigInteger(), sa.ForeignKey('site_selection.my_site_selection.id', ondelete="CASCADE"), nullable=False),
        sa.Column('site_id', sa.BigInteger(), sa.ForeignKey('sites.sites.id', ondelete="CASCADE"), nullable=False),

        sa.Column('status', site_status, nullable=False, server_default='in_progress'),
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
        sa.ForeignKeyConstraint(['site_selection_id'], ['site_selection.my_site_selection.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['site_id'], ['sites.sites.id'], ondelete='CASCADE'),
        sa.UniqueConstraint('site_selection_id', 'site_id', name='uq_site_selection_sites'),
        
    ],
        schema='site_selection'
    )

    # Create my_site_team_members table
    create_table_safely('my_site_team_members',
    [
        sa.Column('id', sa.BigInteger(), primary_key=True, autoincrement=True),
        sa.Column('org_id', sa.BigInteger(), nullable=False),
        sa.Column('site_id', sa.BigInteger(), sa.ForeignKey('sites.sites.id', ondelete='CASCADE'), nullable=False),
        
        # Personal Information
        sa.Column('first_name', sa.String(100), nullable=False),
        sa.Column('last_name', sa.String(100), nullable=False),
        sa.Column('middle_name', sa.String(100), nullable=True),
        sa.Column('title', sa.String(255), nullable=True),
        sa.Column('email', sa.String(255), nullable=True),
        sa.Column('phone', sa.String(50), nullable=True),
        sa.Column('mobile_phone', sa.String(50), nullable=True),
        
        # Role and Status
        sa.Column('department', sa.String(255), nullable=True),
        sa.Column('role', sa.String(100), nullable=False),
        sa.Column('job_title', sa.String(255), nullable=True),
        sa.Column('is_active', sa.Boolean(), server_default=sa.text('true'), nullable=True),
        
        sa.Column('credentials', postgresql.ARRAY(sa.String()), server_default='{}', nullable=True),
        sa.Column('qualifications', postgresql.JSONB(), server_default='{}', nullable=True),
        sa.Column('social_profiles', postgresql.JSONB(), server_default='{}', nullable=True),

        # CV and Documents
        sa.Column('cv_url', sa.String(512), nullable=True),
        sa.Column('cv_filename', sa.String(255), nullable=True),
        sa.Column('cv_info', postgresql.ARRAY(sa.String()), server_default='{}', nullable=True),
        
        # Additional metadata
        sa.Column('tags', postgresql.ARRAY(sa.String()), server_default='{}', nullable=True),
        sa.Column('notes', sa.Text(), nullable=True),
        sa.Column('external_references', postgresql.JSONB(), server_default='{}', nullable=True),
        
        # Base columns
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('created_by', sa.BigInteger(), nullable=True),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_by', sa.BigInteger(), nullable=True),
    ],
    [
        sa.PrimaryKeyConstraint('id'),
        sa.ForeignKeyConstraint(['site_id'], ['sites.sites.id'], ondelete='CASCADE'),
    ],
        schema='site_selection'
    )


    # create_table_safely('site_agent_results',
    # [
    #     sa.Column('id', sa.BigInteger(), autoincrement=True, nullable=False),
    #     sa.Column('site_selection_id', sa.BigInteger(), sa.ForeignKey('site_selection.my_site_selection.id', ondelete="CASCADE"), nullable=False),
    #     sa.Column('conversation_id', sa.BigInteger(), sa.ForeignKey('protocol.conversations.id', ondelete="CASCADE"), nullable=False),
    #     sa.Column('site_id', sa.BigInteger(), sa.ForeignKey('sites.sites.id', ondelete="CASCADE"), nullable=False),

    #     # Base class columns
    #     sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    #     sa.Column('created_by', sa.BigInteger(), nullable=True),
    #     sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    #     sa.Column('updated_by', sa.BigInteger(), nullable=True),
    # ],
    # [
    #     sa.PrimaryKeyConstraint('id'),
    #     sa.ForeignKeyConstraint(['site_selection_id'], ['site_selection.my_site_selection.id'], ondelete='CASCADE'),
    #     sa.ForeignKeyConstraint(['conversation_id'], ['protocol.conversations.id'], ondelete='CASCADE'),
    #     sa.ForeignKeyConstraint(['site_id'], ['sites.sites.id'], ondelete='CASCADE'),
    #     sa.UniqueConstraint('site_selection_id', 'conversation_id', 'site_id', name='uq_site_agent_results'),
    # ],
    #     schema='site_selection'
    # )

    # Create Site Feasibility Tables
    create_table_safely('site_selection_activities',
    [
        sa.Column('id', sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column('site_selection_site_id', sa.BigInteger(), sa.ForeignKey('site_selection.my_site_selection_sites.id', ondelete="CASCADE"), nullable=False),

        sa.Column('activity_type', sa.String(100), nullable=False),
        sa.Column('activity_detail', sa.String(512), nullable=True),
        sa.Column('activity_info', postgresql.JSONB(), server_default='{}'),

        sa.Column('priority', priority_type, server_default='medium'),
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
        sa.ForeignKeyConstraint(['site_selection_site_id'], ['site_selection.my_site_selection_sites.id'], ondelete='CASCADE'),
    ],
        schema='site_selection'
    )

    create_table_safely('site_selection_activity_documents',
    [
        sa.Column('id', sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column('activity_id', sa.BigInteger(), sa.ForeignKey('site_selection.site_selection_activities.id', ondelete="CASCADE"), nullable=False),

        sa.Column('document_type', sa.String(255), nullable=True),
        sa.Column('file_name', sa.String(255), nullable=False),
        sa.Column('file_path', sa.String(512), nullable=False),
        sa.Column('file_size', sa.BigInteger()),
        sa.Column('mime_type', sa.String(100)),
        sa.Column('description', sa.Text()),

        # Base class columns
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('created_by', sa.BigInteger(), nullable=True),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_by', sa.BigInteger(), nullable=True),
    ],
    [
        sa.PrimaryKeyConstraint('id'),
        sa.ForeignKeyConstraint(['activity_id'], ['site_selection.site_selection_activities.id'], ondelete='CASCADE'),
    ],
        schema='site_selection'
    )

    create_table_safely('site_selection_documents',
    [
        sa.Column('id', sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column('site_selection_id', sa.BigInteger(), sa.ForeignKey('site_selection.my_site_selection.id', ondelete="CASCADE"), nullable=False),

        sa.Column('title', sa.String(255), nullable=False),
        sa.Column('version_number', sa.Float(), nullable=False),
        sa.Column('document_type', sa.String(255), nullable=False),
        sa.Column('file_name', sa.String(255), nullable=False),
        sa.Column('file_path', sa.String(512), nullable=False),
        sa.Column('file_size', sa.BigInteger()),
        sa.Column('mime_type', sa.String(100)),
        sa.Column('description', sa.Text()),

        # Base class columns
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('created_by', sa.BigInteger(), nullable=True),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_by', sa.BigInteger(), nullable=True),
    ],
    [
        sa.PrimaryKeyConstraint('id'),
        sa.ForeignKeyConstraint(['site_selection_id'], ['site_selection.my_site_selection.id'], ondelete='CASCADE'),
    ],
        schema='site_selection'
    )
 

def downgrade() -> None:
    # Drop tables in reverse order
    op.drop_table('site_selection_documents', schema='site_selection')
    op.drop_table('site_selection_activity_documents', schema='site_selection')
    op.drop_table('site_selection_activities', schema='site_selection')
    
    # op.drop_table('site_agent_results', schema='site_selection')
    op.drop_table('my_site_team_members', schema='site_selection')
    op.drop_table('my_site_selection_sites', schema='site_selection')
    op.drop_table('site_selection_team_members', schema='site_selection')
    op.drop_table('site_selection_trial_info', schema='site_selection')
    op.drop_table('my_site_selection', schema='site_selection')
