"""Site Selection Indexes

Revision ID: cff7dc7c265f
Revises: 7b53fcfc6262
Create Date: 2025-10-10 13:11:07.060777

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

from common.utils.utils_alembic import (create_index_if_not_exists, get_unique_constraints_and_indexes, 
                                        create_indexes_for_unique_constraints, create_lower_index_if_not_exists)


# revision identifiers, used by Alembic.
revision: str = 'cff7dc7c265f'
down_revision: Union[str, None] = '7b53fcfc6262'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    
    list_uq_idx = get_unique_constraints_and_indexes()

    # --------------------------------------------
    # Indexes for Site Selection Schema - Core Tables
    # --------------------------------------------

    # my_site_selection table indexes
    create_indexes_for_unique_constraints(list_uq_idx, 'my_site_selection', 'site_selection')
    create_index_if_not_exists('idx_site_selection_my_site_selection_org_id', 'my_site_selection', ['org_id'], 'site_selection')
    create_index_if_not_exists('idx_site_selection_my_site_selection_trial_id', 'my_site_selection', ['trial_id'], 'site_selection')
    create_index_if_not_exists('idx_site_selection_my_site_selection_status', 'my_site_selection', ['status'], 'site_selection')
    
    # GIN index for tags array in my_site_selection
    op.execute("""
        CREATE INDEX IF NOT EXISTS idx_site_selection_my_site_selection_tags_gin 
        ON site_selection.my_site_selection USING GIN (tags)
    """)

    # site_selection_trial_info table indexes
    create_indexes_for_unique_constraints(list_uq_idx, 'site_selection_trial_info', 'site_selection')
    create_index_if_not_exists('idx_site_selection_trial_info_site_selection_id', 'site_selection_trial_info', ['site_selection_id'], 'site_selection')


    # site_selection_team_members table indexes
    create_indexes_for_unique_constraints(list_uq_idx, 'site_selection_team_members', 'site_selection')
    create_index_if_not_exists('idx_site_selection_team_members_site_selection_id', 'site_selection_team_members', ['site_selection_id'], 'site_selection')
    create_index_if_not_exists('idx_site_selection_team_members_user_id', 'site_selection_team_members', ['user_id'], 'site_selection')
    create_index_if_not_exists('idx_site_selection_team_members_role', 'site_selection_team_members', ['role'], 'site_selection')
    create_index_if_not_exists('idx_site_selection_team_members_can_edit', 'site_selection_team_members', ['can_edit'], 'site_selection')
    create_index_if_not_exists('idx_site_selection_team_members_can_manage_team', 'site_selection_team_members', ['can_manage_team'], 'site_selection')

    # my_site_team_members table indexes
    create_index_if_not_exists('idx_site_selection_my_site_team_members_org_id', 'my_site_team_members', ['org_id'], 'site_selection')
    create_index_if_not_exists('idx_site_selection_my_site_team_members_site_id', 'my_site_team_members', ['site_id'], 'site_selection')
    create_index_if_not_exists('idx_site_selection_my_site_team_members_role', 'my_site_team_members', ['role'], 'site_selection')
    create_index_if_not_exists('idx_site_selection_my_site_team_members_is_active', 'my_site_team_members', ['is_active'], 'site_selection')
    create_lower_index_if_not_exists('idx_site_selection_my_site_team_members_email_lower', 'my_site_team_members', 'email', 'site_selection')
    
    # GIN indexes for array fields in my_site_team_members
    op.execute("""
        CREATE INDEX IF NOT EXISTS idx_site_selection_my_site_team_members_credentials_gin 
        ON site_selection.my_site_team_members USING GIN (credentials)
    """)
    op.execute("""
        CREATE INDEX IF NOT EXISTS idx_site_selection_my_site_team_members_tags_gin 
        ON site_selection.my_site_team_members USING GIN (tags)
    """)

    # my_site_selection_sites table indexes
    create_indexes_for_unique_constraints(list_uq_idx, 'my_site_selection_sites', 'site_selection')
    create_index_if_not_exists('idx_site_selection_sites_site_selection_id', 'my_site_selection_sites', ['site_selection_id'], 'site_selection')
    create_index_if_not_exists('idx_site_selection_sites_site_id', 'my_site_selection_sites', ['site_id'], 'site_selection')
    create_index_if_not_exists('idx_site_selection_sites_status', 'my_site_selection_sites', ['status'], 'site_selection')
    
    # GIN index for tags array in my_site_selection_sites
    op.execute("""
        CREATE INDEX IF NOT EXISTS idx_site_selection_sites_tags_gin 
        ON site_selection.my_site_selection_sites USING GIN (tags)
    """)

    # --------------------------------------------
    # Indexes for Site Selection Activities
    # --------------------------------------------

    # site_selection_activities table indexes
    create_indexes_for_unique_constraints(list_uq_idx, 'site_selection_activities', 'site_selection')
    create_index_if_not_exists('idx_site_selection_activities_site_selection_site_id', 'site_selection_activities', ['site_selection_site_id'], 'site_selection')
    create_index_if_not_exists('idx_site_selection_activities_activity_type', 'site_selection_activities', ['activity_type'], 'site_selection')
    create_index_if_not_exists('idx_site_selection_activities_priority', 'site_selection_activities', ['priority'], 'site_selection')
    
    # GIN indexes for JSONB and array fields
    op.execute("""
        CREATE INDEX IF NOT EXISTS idx_site_selection_activities_activity_info_gin 
        ON site_selection.site_selection_activities USING GIN (activity_info)
    """)
    op.execute("""
        CREATE INDEX IF NOT EXISTS idx_site_selection_activities_tags_gin 
        ON site_selection.site_selection_activities USING GIN (tags)
    """)

    # site_selection_activity_documents table indexes
    create_indexes_for_unique_constraints(list_uq_idx, 'site_selection_activity_documents', 'site_selection')
    create_index_if_not_exists('idx_site_selection_activity_documents_activity_id', 'site_selection_activity_documents', ['activity_id'], 'site_selection')
    create_index_if_not_exists('idx_site_selection_activity_documents_document_type', 'site_selection_activity_documents', ['document_type'], 'site_selection')
    create_index_if_not_exists('idx_site_selection_activity_documents_mime_type', 'site_selection_activity_documents', ['mime_type'], 'site_selection')
    create_index_if_not_exists('idx_site_selection_activity_documents_file_name', 'site_selection_activity_documents', ['file_name'], 'site_selection')


def downgrade() -> None:
    """Downgrade schema."""
    pass
