"""Indexes

Revision ID: d8685ff50b29
Revises: 57e1c8002ca5
Create Date: 2025-04-08 12:55:43.975091

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy import text
from common.utils.utils_alembic import (create_index_if_not_exists, get_unique_constraints_and_indexes, create_indexes_for_unique_constraints, 
                                        create_postgis_location_index, create_lower_index_if_not_exists, create_postgis_index_if_not_exists)


# revision identifiers, used by Alembic.
revision: str = 'd8685ff50b29'
down_revision: Union[str, None] = '57e1c8002ca5'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:

    print("IMPORTANT: RUN THIS MANUALLY -- alembic/create_concurrent_indexes.py")
    
    list_uq_idx = get_unique_constraints_and_indexes()

    # --------------------------------------------
    # Indexes for Users Schema
    # --------------------------------------------

    create_indexes_for_unique_constraints(list_uq_idx, 'users'                          , 'users')
    create_index_if_not_exists('idx_users_users_is_email_verified', 'users', ['is_email_verified'], 'users')

    create_indexes_for_unique_constraints(list_uq_idx, 'accounts'                       , 'users')
    create_index_if_not_exists('idx_users_accounts_user_id', 'accounts', ['user_id'], 'users')

    create_indexes_for_unique_constraints(list_uq_idx, 'verification_tokens'            , 'users')
    create_index_if_not_exists('idx_users_verification_tokens_expires', 'verification_tokens', ['expires'], 'users')
    create_index_if_not_exists('idx_users_verification_tokens_user_id', 'verification_tokens', ['user_id'], 'users')
 
    create_indexes_for_unique_constraints(list_uq_idx, 'oauth_state'                    , 'users')
    create_index_if_not_exists('idx_users_oauth_state_expires', 'oauth_state', ['expires'], 'users')

    create_indexes_for_unique_constraints(list_uq_idx, 'password_reset_tokens'          , 'users')

    # Auth token management table indexes
    create_indexes_for_unique_constraints(list_uq_idx, 'blacklisted_tokens'             , 'users')
    create_index_if_not_exists('idx_users_blacklisted_tokens_user_id', 'blacklisted_tokens', ['user_id'], 'users')
    create_index_if_not_exists('idx_users_blacklisted_tokens_expires_at', 'blacklisted_tokens', ['expires_at'], 'users')
    create_index_if_not_exists('idx_users_blacklisted_tokens_user_expires', 'blacklisted_tokens', ['user_id', 'expires_at'], 'users')
    
    create_indexes_for_unique_constraints(list_uq_idx, 'token_sessions'                 , 'users')
    create_index_if_not_exists('idx_users_token_sessions_user_id', 'token_sessions', ['user_id'], 'users')
    create_index_if_not_exists('idx_users_token_sessions_expires_at', 'token_sessions', ['expires_at'], 'users')
    
    create_indexes_for_unique_constraints(list_uq_idx, 'security_events'                , 'users')
    create_index_if_not_exists('idx_users_security_events_user_id', 'security_events', ['user_id'], 'users')
    create_index_if_not_exists('idx_users_security_events_event_type', 'security_events', ['event_type'], 'users')
    create_index_if_not_exists('idx_users_security_events_timestamp', 'security_events', ['event_timestamp'], 'users')

    create_indexes_for_unique_constraints(list_uq_idx, 'user_profile'                   , 'users')
    create_indexes_for_unique_constraints(list_uq_idx, 'user_contact'                   , 'users')

    create_indexes_for_unique_constraints(list_uq_idx, 'organizations'                  , 'users')
    create_indexes_for_unique_constraints(list_uq_idx, 'organization_members'           , 'users')

    # admin_active_org table indexes
    create_indexes_for_unique_constraints(list_uq_idx, 'admin_active_org', 'users')
    create_index_if_not_exists('idx_admin_active_org_user_id', 'admin_active_org', ['user_id'], 'users')
    create_index_if_not_exists('idx_admin_active_org_org_id', 'admin_active_org', ['org_id'], 'users')
    
    # Additional org member indexes for performance
    create_index_if_not_exists('idx_org_members_active', 'organization_members', ['is_active'], 'users')
    create_index_if_not_exists('idx_org_members_role', 'organization_members', ['role'], 'users')
    create_index_if_not_exists('idx_org_members_user_active', 'organization_members', ['user_id', 'is_active'], 'users')
    
    # Organization Contact table indexes (new table)
    create_indexes_for_unique_constraints(list_uq_idx, 'organization_contact', 'users')
    create_index_if_not_exists('idx_organization_contact_org_id', 'organization_contact', ['org_id'], 'users')
    create_index_if_not_exists('idx_organization_contact_website_url', 'organization_contact', ['website_url'], 'users')
    create_index_if_not_exists('idx_organization_contact_email', 'organization_contact', ['email'], 'users')
    
    
    # Organization Media table indexes (new table)
    create_indexes_for_unique_constraints(list_uq_idx, 'organization_media', 'users')
    create_index_if_not_exists('idx_organization_media_org_id', 'organization_media', ['org_id'], 'users')
    create_index_if_not_exists('idx_organization_media_is_primary', 'organization_media', ['is_primary'], 'users')
    
    # Composite indexes for common query patterns
    create_index_if_not_exists('idx_organization_media_org_type', 'organization_media', ['org_id', 'media_type'], 'users')
    create_index_if_not_exists('idx_organization_media_org_primary', 'organization_media', ['org_id', 'is_primary'], 'users')
    
    # CRITICAL: Partial index for primary photo lookups (organization profile performance)
    op.execute("""
        CREATE INDEX IF NOT EXISTS idx_organization_media_primary_photo_partial 
        ON users.organization_media (org_id, url) 
        WHERE is_primary = true AND media_type = 'photo'
    """)
    
    # Organization Team Members table indexes (new table)
    create_indexes_for_unique_constraints(list_uq_idx, 'organization_team_members', 'users')
    create_index_if_not_exists('idx_organization_team_members_org_id', 'organization_team_members', ['org_id'], 'users')
    create_index_if_not_exists('idx_organization_team_members_email', 'organization_team_members', ['email'], 'users')
    create_index_if_not_exists('idx_organization_team_members_role', 'organization_team_members', ['role'], 'users')
    create_index_if_not_exists('idx_organization_team_members_is_active', 'organization_team_members', ['is_active'], 'users')
    
    # Composite indexes for common query patterns
    create_index_if_not_exists('idx_organization_team_members_org_role', 'organization_team_members', ['org_id', 'role'], 'users')
    create_index_if_not_exists('idx_organization_team_members_org_active', 'organization_team_members', ['org_id', 'is_active'], 'users')
    create_index_if_not_exists('idx_organization_team_members_org_email', 'organization_team_members', ['org_id', 'email'], 'users')
    
    # Text search indexes for names
    create_lower_index_if_not_exists('idx_organization_team_members_first_name_lower', 'organization_team_members', 'first_name', 'users')
    create_lower_index_if_not_exists('idx_organization_team_members_last_name_lower', 'organization_team_members', 'last_name', 'users')
    create_lower_index_if_not_exists('idx_organization_team_members_job_title_lower', 'organization_team_members', 'job_title', 'users')
    create_lower_index_if_not_exists('idx_organization_team_members_department_lower', 'organization_team_members', 'department', 'users')
    

    # Organization Data Tables Indexes
    create_indexes_for_unique_constraints(list_uq_idx, 'org_data_question_groups', 'users')
    create_index_if_not_exists('idx_org_data_question_groups_is_active', 'org_data_question_groups', ['is_active'], 'users')
    create_index_if_not_exists('idx_org_data_question_groups_is_public', 'org_data_question_groups', ['is_public'], 'users')
    
    create_indexes_for_unique_constraints(list_uq_idx, 'org_data_question_registry', 'users')
    create_index_if_not_exists('idx_org_data_question_registry_group_id', 'org_data_question_registry', ['question_group_id'], 'users')
    create_index_if_not_exists('idx_org_data_question_registry_category', 'org_data_question_registry', ['category'], 'users')
    create_index_if_not_exists('idx_org_data_question_registry_is_active', 'org_data_question_registry', ['is_active'], 'users')
    
    create_indexes_for_unique_constraints(list_uq_idx, 'org_data_answer_registry', 'users')
    create_index_if_not_exists('idx_org_data_answer_registry_org_id', 'org_data_answer_registry', ['org_id'], 'users')
    create_index_if_not_exists('idx_org_data_answer_registry_question_id', 'org_data_answer_registry', ['question_id'], 'users')
    create_index_if_not_exists('idx_org_data_answer_registry_value_public', 'org_data_answer_registry', ['value_public'], 'users')
    create_index_if_not_exists('idx_org_data_answer_registry_is_active', 'org_data_answer_registry', ['is_active'], 'users')
    
    # JSONB indexes for value_override field performance
    op.execute("""
        CREATE INDEX IF NOT EXISTS idx_org_data_answer_registry_value_override_gin 
        ON users.org_data_answer_registry USING GIN (value_override)
    """)
    op.execute("""
        CREATE INDEX IF NOT EXISTS idx_org_data_answer_registry_value_override_btree 
        ON users.org_data_answer_registry USING BTREE (value_override)
    """)
    
    # Functional index for extracting 'value' key from JSONB
    op.execute("""
        CREATE INDEX IF NOT EXISTS idx_org_data_answer_registry_value_override_value 
        ON users.org_data_answer_registry ((value_override->>'value'))
    """)
    
    # Composite functional index for org + question + extracted value
    op.execute("""
        CREATE INDEX IF NOT EXISTS idx_org_data_answer_registry_org_question_value 
        ON users.org_data_answer_registry (org_id, question_id, (value_override->>'value'))
    """)
    
    # Common query pattern: org + question + value_override existence
    create_index_if_not_exists('idx_org_data_answer_registry_org_question', 'org_data_answer_registry', ['org_id', 'question_id'], 'users')
    
    # Organization Data Public Source indexes
    create_indexes_for_unique_constraints(list_uq_idx, 'org_data_public_source', 'users')
    create_index_if_not_exists('idx_org_data_public_source_org_id', 'org_data_public_source', ['org_id'], 'users')
    create_index_if_not_exists('idx_org_data_public_source_field_name', 'org_data_public_source', ['field_name'], 'users')
    create_index_if_not_exists('idx_org_data_public_source_category', 'org_data_public_source', ['category'], 'users')
    
    create_indexes_for_unique_constraints(list_uq_idx, 'user_saved_sites'               , 'users')
    create_index_if_not_exists('idx_user_saved_sites_user_id_site_id'   , 'user_saved_sites', ['user_id', 'site_id'], 'users')


    # Kitsa schema indexes
    create_indexes_for_unique_constraints(list_uq_idx, 'queries'              , 'kitsa')
    create_indexes_for_unique_constraints(list_uq_idx, 'query_feedback'       , 'kitsa')
    
    # Additional query performance indexes
    create_index_if_not_exists('idx_queries_expires_at', 'queries', ['expires_at'], 'kitsa')
    create_index_if_not_exists('idx_queries_search_context', 'queries', ['search_context'], 'kitsa')
    
    # --------------------------------------------
    # Indexes for App Store Schema
    # --------------------------------------------
    
    # App List indexes
    create_indexes_for_unique_constraints(list_uq_idx, 'app_list', 'kitsa')
    
    # GIN indexes for array fields in app_list
    op.execute("""
        CREATE INDEX IF NOT EXISTS idx_app_list_category_gin 
        ON kitsa.app_list USING GIN (category)
    """)
    op.execute("""
        CREATE INDEX IF NOT EXISTS idx_app_list_type_gin 
        ON kitsa.app_list USING GIN (type)
    """)
    
   
    # Organization App Access indexes
    create_indexes_for_unique_constraints(list_uq_idx, 'org_app_access', 'kitsa')
    create_index_if_not_exists('idx_org_app_access_app_id', 'org_app_access', ['app_id'], 'kitsa')
    create_index_if_not_exists('idx_org_app_access_org_id', 'org_app_access', ['org_id'], 'kitsa')
    create_index_if_not_exists('idx_org_app_access_is_active', 'org_app_access', ['is_active'], 'kitsa')
    
    # Composite indexes for organization app queries
    create_index_if_not_exists('idx_org_app_access_org_active', 'org_app_access', ['org_id', 'is_active'], 'kitsa')
    create_index_if_not_exists('idx_org_app_access_app_active', 'org_app_access', ['app_id', 'is_active'], 'kitsa')
    
    # GIN index for tags array in org_app_access
    op.execute("""
        CREATE INDEX IF NOT EXISTS idx_org_app_access_tags_gin 
        ON kitsa.org_app_access USING GIN (tags)
    """)
    
    # --------------------------------------------
    # Indexes for Sites Schema
    # --------------------------------------------

    # Sites table indexes (updated for new structure)
    create_indexes_for_unique_constraints(list_uq_idx, 'sites', 'sites')
    
    # CRITICAL: kitsa_id is used for joining with site_curation_master (handler_list_all_sites.py)
    create_index_if_not_exists('idx_sites_kitsa_id', 'sites', ['kitsa_id'], 'sites')
    
    # CRITICAL: profile_id is the primary lookup field for all site operations
    create_index_if_not_exists('idx_sites_profile_id', 'sites', ['profile_id'], 'sites')
    
    create_index_if_not_exists('idx_sites_is_verified', 'sites', ['is_verified'], 'sites')
    create_index_if_not_exists('idx_sites_is_active', 'sites', ['is_active'], 'sites')
    create_index_if_not_exists('idx_sites_is_ehr_connected', 'sites', ['is_ehr_connected'], 'sites')
    create_index_if_not_exists('idx_sites_is_parent', 'sites', ['is_parent'], 'sites')
    create_index_if_not_exists('idx_sites_organization_type', 'sites', ['organization_type'], 'sites')
    create_index_if_not_exists('idx_sites_profile_completion', 'sites', ['profile_completion'], 'sites')

    # GIN index for tags array in sites
    op.execute(""" CREATE INDEX IF NOT EXISTS idx_sites_site_tags_gin ON sites.sites USING GIN (site_tags) """)

    # GIN index for affiliated_groups array in sites
    op.execute(""" CREATE INDEX IF NOT EXISTS idx_sites_affiliated_groups_gin ON sites.sites USING GIN (affiliated_groups) """)
       
    # Site Contact table indexes (new table)
    create_indexes_for_unique_constraints(list_uq_idx, 'site_contact', 'sites')
    create_index_if_not_exists('idx_site_contact_site_id', 'site_contact', ['site_id'], 'sites')
    create_index_if_not_exists('idx_site_contact_website_url', 'site_contact', ['website_url'], 'sites')
    
    # Site Locations indexes (existing, kept for completeness)
    create_indexes_for_unique_constraints(list_uq_idx, 'site_locations', 'sites')
    # CRITICAL: Index for join from sites.sites to site_locations (handler_list_all_sites.py)
    create_index_if_not_exists('idx_site_locations_site_id', 'site_locations', ['site_id'], 'sites')

    create_index_if_not_exists('idx_site_locations_lat_lon'         , 'site_locations'  , ['latitude', 'longitude'] , 'sites')
    create_lower_index_if_not_exists('idx_site_locations_city'      , 'site_locations'  , 'city'                    , 'sites')
    create_lower_index_if_not_exists('idx_site_locations_state'     , 'site_locations'  , 'state'                   , 'sites')
    create_lower_index_if_not_exists('idx_site_locations_zip'       , 'site_locations'  , 'zip'                     , 'sites')
    create_lower_index_if_not_exists('idx_site_locations_country'   , 'site_locations'  , 'country'                 , 'sites')
    create_lower_index_if_not_exists('idx_site_locations_name'      , 'site_locations'  , 'name'                    , 'sites')

    # CRITICAL: Trigram GIN index for facility_name ILIKE '%term%' searches
    # SiteFilterProcessor uses: KitsaSiteNameLocation.name.ilike("%facility_name%")
    # Leading wildcard means B-tree lower() index above CANNOT be used — trigram index required.
    op.execute("""
        CREATE INDEX IF NOT EXISTS idx_site_locations_name_trgm
        ON sites.site_locations USING gin (name gin_trgm_ops)
    """)

    # CRITICAL: Composite index for handler_site_simplified_detail.py join + sort pattern
    # Supports: WHERE site_id = X ORDER BY is_primary DESC NULLSLAST

    create_indexes_for_unique_constraints(list_uq_idx, 'ctgov_site_mappings'            ,'sites')
    create_index_if_not_exists('idx_sites_ctgov_mapping_site_id', 'ctgov_site_mappings', ['site_id'], 'sites')

    create_indexes_for_unique_constraints(list_uq_idx, 'site_media'                     ,'sites')
    
    # CRITICAL: Partial index for primary photo lookups (map tile performance)
    op.execute("""
        CREATE INDEX IF NOT EXISTS idx_site_media_primary_photo_partial 
        ON sites.site_media (site_id, url) 
        WHERE is_primary = true AND media_type = 'photo'
    """)

    # Organization Site Association indexes - CRITICAL for org_id filtering
    create_indexes_for_unique_constraints(list_uq_idx, 'organization_site_association', 'sites')
    create_index_if_not_exists('idx_org_site_assoc_site_id', 'organization_site_association', ['site_id'], 'sites')
    create_index_if_not_exists('idx_org_site_assoc_org_id', 'organization_site_association', ['org_id'], 'sites')
    # MOST IMPORTANT: Composite index for EXISTS subquery performance
    create_index_if_not_exists('idx_org_site_assoc_site_org', 'organization_site_association', ['site_id', 'org_id'], 'sites')
    # Additional indexes for searching/filtering
    create_lower_index_if_not_exists('idx_org_site_assoc_notes_lower', 'organization_site_association', 'notes', 'sites')
    
    # GIN index for tags array in organization_site_association
    op.execute("""
        CREATE INDEX IF NOT EXISTS idx_org_site_assoc_tags_gin 
        ON sites.organization_site_association USING GIN (tags)
    """)

    # Site Team Members indexes
    create_indexes_for_unique_constraints(list_uq_idx, 'site_team_members', 'sites')
    create_index_if_not_exists('idx_site_team_members_site_id', 'site_team_members', ['site_id'], 'sites')
    create_index_if_not_exists('idx_site_team_members_email', 'site_team_members', ['email'], 'sites')
    create_index_if_not_exists('idx_site_team_members_role', 'site_team_members', ['role'], 'sites')
    create_index_if_not_exists('idx_site_team_members_is_active', 'site_team_members', ['is_active'], 'sites')
    
    # Composite indexes for common query patterns
    create_index_if_not_exists('idx_site_team_members_site_role', 'site_team_members', ['site_id', 'role'], 'sites')
    create_index_if_not_exists('idx_site_team_members_site_active', 'site_team_members', ['site_id', 'is_active'], 'sites')
    create_index_if_not_exists('idx_site_team_members_site_email', 'site_team_members', ['site_id', 'email'], 'sites')
    
    # Text search indexes for names
    create_lower_index_if_not_exists('idx_site_team_members_first_name_lower', 'site_team_members', 'first_name', 'sites')
    create_lower_index_if_not_exists('idx_site_team_members_last_name_lower', 'site_team_members', 'last_name', 'sites')
    create_lower_index_if_not_exists('idx_site_team_members_job_title_lower', 'site_team_members', 'job_title', 'sites')
    create_lower_index_if_not_exists('idx_site_team_members_department_lower', 'site_team_members', 'department', 'sites')
    
    # GIN indexes for array and JSONB fields
    op.execute("""
        CREATE INDEX IF NOT EXISTS idx_site_team_members_credentials_gin 
        ON sites.site_team_members USING GIN (credentials)
    """)
    op.execute("""
        CREATE INDEX IF NOT EXISTS idx_site_team_members_tags_gin 
        ON sites.site_team_members USING GIN (tags)
    """)

    create_postgis_location_index(schema='sites', table_name='site_locations', lon_column='longitude', lat_column='latitude')
    
    create_indexes_for_unique_constraints(list_uq_idx, 'site_statistics'                        ,'sites')
    # CRITICAL: Index for handler_site_detail_site_info.py statistics query
    create_index_if_not_exists('idx_site_statistics_site_id', 'site_statistics', ['site_id'], 'sites')

    # CRITICAL: Partial index for is_recruiting_any_trial fast filter
    # SiteFilterProcessor uses: SiteStatistics.recruiting_trials_count > 0
    # Partial index covers only recruiting sites — very small subset — enabling index-only scans
    # instead of a full seq-scan on site_statistics joined to 500K rows.
    op.execute("""
        CREATE INDEX IF NOT EXISTS idx_site_statistics_recruiting_partial
        ON sites.site_statistics (site_id)
        WHERE recruiting_trials_count > 0
    """)

    # --------------------------------------------
    # Site Data Tables Indexes
    # --------------------------------------------
    
    # Site Data Question Groups and Registry indexes
    create_indexes_for_unique_constraints(list_uq_idx, 'site_data_question_groups', 'sites')
    create_index_if_not_exists('idx_site_data_question_groups_is_active', 'site_data_question_groups', ['is_active'], 'sites')
    create_index_if_not_exists('idx_site_data_question_groups_is_public', 'site_data_question_groups', ['is_public'], 'sites')
    
    create_indexes_for_unique_constraints(list_uq_idx, 'site_data_question_registry', 'sites')
    create_index_if_not_exists('idx_site_data_question_registry_group_id', 'site_data_question_registry', ['question_group_id'], 'sites')
    create_index_if_not_exists('idx_site_data_question_registry_category', 'site_data_question_registry', ['category'], 'sites')
    create_index_if_not_exists('idx_site_data_question_registry_is_active', 'site_data_question_registry', ['is_active'], 'sites')
    
    # CRITICAL: Composite index for handler_site_detail_site_qa.py join pattern
    # Supports: JOIN on group_id WHERE is_active = true ORDER BY order
    create_index_if_not_exists('idx_site_data_question_registry_group_active_order', 'site_data_question_registry',
                              ['question_group_id', 'is_active', 'order'], 'sites')
    
    create_indexes_for_unique_constraints(list_uq_idx, 'site_data_answer_registry', 'sites')
    create_index_if_not_exists('idx_site_data_answer_registry_site_id', 'site_data_answer_registry', ['site_id'], 'sites')
    create_index_if_not_exists('idx_site_data_answer_registry_question_id', 'site_data_answer_registry', ['question_id'], 'sites')
    create_index_if_not_exists('idx_site_data_answer_registry_value_ctgov', 'site_data_answer_registry', ['value_ctgov'], 'sites')
    create_index_if_not_exists('idx_site_data_answer_registry_value_google', 'site_data_answer_registry', ['value_google'], 'sites')
    create_index_if_not_exists('idx_site_data_answer_registry_value_public', 'site_data_answer_registry', ['value_public'], 'sites')
    create_index_if_not_exists('idx_site_data_answer_registry_is_active', 'site_data_answer_registry', ['is_active'], 'sites')
    
    # CRITICAL: Composite index for handler_site_detail_site_qa.py answer join pattern
    # Supports: WHERE question_id = X AND site_id = Y AND is_active = true
    create_index_if_not_exists('idx_site_data_answer_registry_question_site_active', 'site_data_answer_registry',
                              ['question_id', 'site_id', 'is_active'], 'sites')
    
    # JSONB indexes for value_override field performance
    op.execute("""
        CREATE INDEX IF NOT EXISTS idx_site_data_answer_registry_value_override_gin 
        ON sites.site_data_answer_registry USING GIN (value_override)
    """)
    op.execute("""
        CREATE INDEX IF NOT EXISTS idx_site_data_answer_registry_value_override_btree 
        ON sites.site_data_answer_registry USING BTREE (value_override)
    """)
    
    # Functional index for extracting 'value' key from JSONB (most important for Q&A queries)
    op.execute("""
        CREATE INDEX IF NOT EXISTS idx_site_data_answer_registry_value_override_value 
        ON sites.site_data_answer_registry ((value_override->>'value'))
    """)
    
    # Composite functional index for site + question + extracted value
    op.execute("""
        CREATE INDEX IF NOT EXISTS idx_site_data_answer_registry_site_question_value 
        ON sites.site_data_answer_registry (site_id, question_id, (value_override->>'value'))
    """)
    
    # Common query pattern: site + question + value_override existence
    create_index_if_not_exists('idx_site_data_answer_registry_site_question', 'site_data_answer_registry', ['site_id', 'question_id'], 'sites')
    
    # Site Data CTGov Trials indexes - MOST ESSENTIAL for performance
    create_indexes_for_unique_constraints(list_uq_idx, 'site_data_ctgov_trials', 'sites')
    create_index_if_not_exists('idx_site_data_ctgov_trials_site_id', 'site_data_ctgov_trials', ['site_id'], 'sites')
    create_index_if_not_exists('idx_site_data_ctgov_trials_trial_id', 'site_data_ctgov_trials', ['trial_id'], 'sites')
    create_index_if_not_exists('idx_site_data_ctgov_trials_recruitment_status', 'site_data_ctgov_trials', ['recruitment_status'], 'sites')
    create_index_if_not_exists('idx_site_data_ctgov_trials_is_visible', 'site_data_ctgov_trials', ['is_visible'], 'sites')
    create_index_if_not_exists('idx_site_data_ctgov_trials_from_user', 'site_data_ctgov_trials', ['from_user'], 'sites')
    # Composite index for common query patterns: find trials by site and status
    create_index_if_not_exists('idx_site_data_ctgov_trials_site_status', 'site_data_ctgov_trials', ['site_id', 'recruitment_status'], 'sites')
    # Composite index for trial-centric queries: find sites by trial and status
    create_index_if_not_exists('idx_site_data_ctgov_trials_trial_status', 'site_data_ctgov_trials', ['trial_id', 'recruitment_status'], 'sites')    
    op.execute("""
        CREATE INDEX IF NOT EXISTS idx_site_data_ctgov_trials_user_visible_count 
        ON sites.site_data_ctgov_trials(site_id, from_user, is_visible)
        WHERE from_user = true AND is_visible = true
    """)
    
    # Site Data Google Maps indexes
    create_indexes_for_unique_constraints(list_uq_idx, 'site_data_google_maps', 'sites')
    create_index_if_not_exists('idx_site_data_google_maps_place_id', 'site_data_google_maps', ['place_id'], 'sites')
    create_index_if_not_exists('idx_site_data_google_maps_field_name', 'site_data_google_maps', ['field_name'], 'sites')
    create_index_if_not_exists('idx_site_data_google_maps_category', 'site_data_google_maps', ['category'], 'sites')
    
    # Site Data Public Source indexes
    create_indexes_for_unique_constraints(list_uq_idx, 'site_data_public_source', 'sites')
    create_index_if_not_exists('idx_site_data_public_source_site_id', 'site_data_public_source', ['site_id'], 'sites')
    create_index_if_not_exists('idx_site_data_public_source_field_name', 'site_data_public_source', ['field_name'], 'sites')
    create_index_if_not_exists('idx_site_data_public_source_category', 'site_data_public_source', ['category'], 'sites')

    create_indexes_for_unique_constraints(list_uq_idx               , 'site_conditions'                     ,'sites')
    create_index_if_not_exists('idx_site_conditions_normalized_name', 'site_conditions', ['normalized_name'],'sites')
    # CRITICAL: Index for handler_site_detail_site_info.py conditions query
    create_index_if_not_exists('idx_site_conditions_site_id', 'site_conditions', ['site_id'], 'sites')
    
    # PERFORMANCE OPTIMIZATION: Trigram GIN index for FAST case-insensitive pattern matching (724K sites)
    # CRITICAL: This makes ILIKE '%term%' queries 10-50x faster than B-tree
    # Supports: WHERE normalized_name ILIKE '%breast cancer%' in site filter queries
    # Production data: median 1 condition/site, 710K total rows, 40K matches for "breast cancer"
    op.execute("""
        CREATE INDEX IF NOT EXISTS idx_site_conditions_normalized_name_trgm 
        ON sites.site_conditions USING gin (normalized_name gin_trgm_ops)
    """)

    create_indexes_for_unique_constraints(list_uq_idx               , 'site_sponsors'                       ,'sites')
    create_index_if_not_exists('idx_site_sponsors_normalized_name'  , 'site_sponsors', ['normalized_name']  ,'sites')
    # CRITICAL: Index for handler_site_detail_site_info.py sponsors query
    create_index_if_not_exists('idx_site_sponsors_site_id', 'site_sponsors', ['site_id'], 'sites')
    
    # PERFORMANCE OPTIMIZATION: Trigram GIN index for FAST case-insensitive pattern matching (724K sites)
    # CRITICAL: This makes ILIKE '%term%' queries 10-50x faster than B-tree
    # Supports: WHERE normalized_name ILIKE '%pfizer%' in site filter queries
    # Production data: median 1 sponsor/site, 710K total rows
    op.execute("""
        CREATE INDEX IF NOT EXISTS idx_site_sponsors_normalized_name_trgm 
        ON sites.site_sponsors USING gin (normalized_name gin_trgm_ops)
    """)
    
    # CRITICAL: Composite indexes for optimized INNER JOIN queries in SiteFilterProcessor
    # Enables covering index scans: WHERE site_id = X AND normalized_name ILIKE '%term%'
    # Used by INNER JOIN filtering strategy which is optimal for 1:1 helper table ratio
    create_index_if_not_exists('idx_site_conditions_site_normalized', 'site_conditions', 
                              ['site_id', 'normalized_name'], 'sites')
    create_index_if_not_exists('idx_site_sponsors_site_normalized', 'site_sponsors', 
                              ['site_id', 'normalized_name'], 'sites')

    create_indexes_for_unique_constraints(list_uq_idx               , 'featured_sites'                      ,'sites')
    create_index_if_not_exists('idx_featured_sites_is_active'       , 'featured_sites', ['is_active']       , 'sites')
    create_index_if_not_exists('idx_featured_sites_feature_type'    , 'featured_sites', ['feature_type']    , 'sites')
    create_index_if_not_exists('idx_featured_sites_display_order'   , 'featured_sites', ['display_order']   , 'sites')

    # --------------------------------------------
    # Indexes for Ctgov Schema
    # --------------------------------------------

    create_index_if_not_exists('idx_ctgov_facilities_nct_id_status'     , 'facilities'          , ['nct_id', 'status']              , 'ctgov')
    create_index_if_not_exists('idx_ctgov_conditions_nct_id_name'       , 'conditions'          , ['nct_id', 'downcase_name']       , 'ctgov')
    create_index_if_not_exists('idx_ctgov_sponsors_nct_id_name'         , 'sponsors'            , ['nct_id', 'name']                , 'ctgov')
    create_index_if_not_exists('idx_ctgov_browse_conditions_nct_id_mesh', 'browse_conditions'   , ['nct_id', 'downcase_mesh_term']  , 'ctgov')

    # Enhanced ctgov indexes for trial finder performance
    create_index_if_not_exists('idx_ctgov_sponsors_lead_collab', 'sponsors', ['lead_or_collaborator'], 'ctgov')
    create_index_if_not_exists('idx_ctgov_sponsors_nct_lead', 'sponsors', ['nct_id', 'lead_or_collaborator'], 'ctgov')
    create_lower_index_if_not_exists('idx_ctgov_sponsors_name_lower', 'sponsors', 'name', 'ctgov')
    
    create_lower_index_if_not_exists('idx_ctgov_conditions_name_lower', 'conditions', 'name', 'ctgov')
    create_index_if_not_exists('idx_ctgov_conditions_downcase_name', 'conditions', ['downcase_name'], 'ctgov')
    
    create_index_if_not_exists('idx_ctgov_facilities_status', 'facilities', ['status'], 'ctgov')
    create_lower_index_if_not_exists('idx_ctgov_facilities_city_lower', 'facilities', 'city', 'ctgov')
    create_lower_index_if_not_exists('idx_ctgov_facilities_state_lower', 'facilities', 'state', 'ctgov')
    create_lower_index_if_not_exists('idx_ctgov_facilities_country_lower', 'facilities', 'country', 'ctgov')
    
    create_index_if_not_exists('idx_ctgov_eligibilities_gender', 'eligibilities', ['gender'], 'ctgov')
    create_index_if_not_exists('idx_ctgov_eligibilities_adult', 'eligibilities', ['adult'], 'ctgov')
    create_index_if_not_exists('idx_ctgov_eligibilities_child', 'eligibilities', ['child'], 'ctgov')
    create_index_if_not_exists('idx_ctgov_eligibilities_older_adult', 'eligibilities', ['older_adult'], 'ctgov')
    
    create_lower_index_if_not_exists('idx_ctgov_interventions_name_lower', 'interventions', 'name', 'ctgov')
    create_lower_index_if_not_exists('idx_ctgov_keywords_name_lower', 'keywords', 'name', 'ctgov')

    # --------------------------------------------
    # Indexes for CTGov Content & Embeddings Tables
    # --------------------------------------------
    
    # ctgov_content table indexes
    create_indexes_for_unique_constraints(list_uq_idx, 'ctgov_content', 'ctgov')
    create_index_if_not_exists('idx_ctgov_content_nct_id', 'ctgov_content', ['nct_id'], 'ctgov')
    create_index_if_not_exists('idx_ctgov_content_source_hash', 'ctgov_content', ['source_content_hash'], 'ctgov')
    create_lower_index_if_not_exists('idx_ctgov_content_title_lower', 'ctgov_content', 'title', 'ctgov')
    create_lower_index_if_not_exists('idx_ctgov_content_trial_title_lower', 'ctgov_content', 'trial_title', 'ctgov')
    
    # GIN index for additional_metadata JSONB in ctgov_content
    op.execute("""
        CREATE INDEX IF NOT EXISTS idx_ctgov_content_additional_metadata_gin 
        ON ctgov.ctgov_content USING GIN (additional_metadata)
    """)
    
    # ctgov_content_embeddings table indexes
    create_indexes_for_unique_constraints(list_uq_idx, 'ctgov_content_embeddings', 'ctgov')
    create_index_if_not_exists('idx_ctgov_content_embeddings_ctgov_id', 'ctgov_content_embeddings', ['ctgov_content_id'], 'ctgov')
    create_index_if_not_exists('idx_ctgov_content_embeddings_type', 'ctgov_content_embeddings', ['embedding_type'], 'ctgov')
    create_index_if_not_exists('idx_ctgov_content_embeddings_chunk_index', 'ctgov_content_embeddings', ['chunk_index'], 'ctgov')
    create_index_if_not_exists('idx_ctgov_content_embeddings_token_length', 'ctgov_content_embeddings', ['content_token_length'], 'ctgov')
    
    # HNSW vector index for fast similarity search (1536 dimensions from text-embedding-3-large)
    op.execute("""
        CREATE INDEX IF NOT EXISTS idx_ctgov_content_embeddings_hnsw
        ON ctgov.ctgov_content_embeddings
        USING hnsw (embedding vector_cosine_ops)
    """)

    # --------------------------------------------
    # NEW: Indexes for Site Filter Optimization
    # --------------------------------------------
    
    # Composite indexes to support the optimized LEFT JOIN queries
    # These support the new query pattern: JOIN + LEFT JOIN + IS NOT NULL
    create_index_if_not_exists('idx_ctgov_conditions_nct_downcase_trgm', 'conditions', 
                              ['nct_id', 'downcase_name'], 'ctgov')
    create_index_if_not_exists('idx_ctgov_browse_conditions_nct_mesh_trgm', 'browse_conditions', 
                              ['nct_id', 'downcase_mesh_term'], 'ctgov')
    create_index_if_not_exists('idx_ctgov_sponsors_nct_name_trgm', 'sponsors', 
                              ['nct_id', 'name'], 'ctgov')
    


    # --------------------------------------------
    # ENHANCED: Site Mapping Performance Indexes
    # --------------------------------------------
    
    # These support the base joins in the trial-centric subquery
    create_index_if_not_exists('idx_ctgov_site_mappings_ctgov_facility_id', 'ctgov_site_mappings', 
                              ['ctgov_facility_id'], 'sites')
    create_index_if_not_exists('idx_ctgov_facilities_id_nct_id', 'facilities', 
                              ['id', 'nct_id'], 'ctgov')
    create_index_if_not_exists('idx_ctgov_studies_nct_id', 'studies', 
                              ['nct_id'], 'ctgov')
    
    # CRITICAL: Composite index for site → facility join (MOST IMPORTANT FOR PERFORMANCE)
    # This allows efficient filtering by site_id + join on ctgov_facility_id in a single index scan
    create_index_if_not_exists('idx_ctgov_site_mapping_site_facility', 'ctgov_site_mappings',
                              ['site_id', 'ctgov_facility_id'], 'sites')
    
    # CRITICAL: Covering index for facility lookups with all needed columns
    # This enables index-only scans for facility → trial joins
    create_index_if_not_exists('idx_facilities_id_nct_status_covering', 'facilities',
                              ['id', 'nct_id', 'status'], 'ctgov')
    
    # CRITICAL: Reverse lookup from site_id (for query direction reversal)
    create_index_if_not_exists('idx_ctgov_site_mapping_site_only', 'ctgov_site_mappings',
                              ['site_id'], 'sites')
    
    # --------------------------------------------
    # CRITICAL: CTGov Performance Indexes for Site Detail Trials
    # --------------------------------------------
    
    # Composite indexes for facility investigators lookups (nct_id + facility_id filtering)
    create_index_if_not_exists('idx_facility_investigators_nct_facility', 'facility_investigators', 
                              ['nct_id', 'facility_id'], 'ctgov')
    
    # Composite indexes for facility contacts lookups (nct_id + facility_id filtering)
    create_index_if_not_exists('idx_facility_contacts_nct_facility', 'facility_contacts', 
                              ['nct_id', 'facility_id'], 'ctgov')
    
    # Composite index for site_data_ctgov_trials override lookups
    create_index_if_not_exists('idx_site_data_ctgov_trials_site_trial', 'site_data_ctgov_trials', 
                              ['site_id', 'trial_id'], 'sites')
    
    # CRITICAL: Composite index for override JOIN pattern (site_id + trial_id + visibility check)
    create_index_if_not_exists('idx_site_data_ctgov_trials_site_trial_visible', 'site_data_ctgov_trials',
                              ['site_id', 'trial_id', 'is_visible'], 'sites')
    
    # CRITICAL: Index for facilities join to site mapping (reverse direction)
    create_index_if_not_exists('idx_facilities_nct_id_covering', 'facilities',
                              ['nct_id', 'id', 'status'], 'ctgov')

    # CRITICAL: Functional index for recruitment status filter (UPPER(status) = 'RECRUITING')
    # The SiteFilterProcessor uses func.upper(Facilities.status) == recruit_status.upper()
    # Without this, every recruitment-status filter falls back to a sequential scan on facilities.
    op.execute("""
        CREATE INDEX IF NOT EXISTS idx_ctgov_facilities_status_upper
        ON ctgov.facilities (UPPER(status))
    """)

    # --------------------------------------------
    # Indexes for Trial Finder Dashboard (Materialized View)
    # --------------------------------------------
    
    # Primary column indexes for filtering and sorting
    create_index_if_not_exists('idx_trial_finder_nct_id', 'kitsa_trial_finder_dashboard', ['nct_id'], 'kitsa')
    create_index_if_not_exists('idx_trial_finder_study_type', 'kitsa_trial_finder_dashboard', ['study_type'], 'kitsa')
    create_index_if_not_exists('idx_trial_finder_phase', 'kitsa_trial_finder_dashboard', ['phase'], 'kitsa')
    create_index_if_not_exists('idx_trial_finder_overall_status', 'kitsa_trial_finder_dashboard', ['overall_status'], 'kitsa')
    create_index_if_not_exists('idx_trial_finder_start_date', 'kitsa_trial_finder_dashboard', ['start_date'], 'kitsa')
    create_index_if_not_exists('idx_trial_finder_gender', 'kitsa_trial_finder_dashboard', ['gender'], 'kitsa')
    create_index_if_not_exists('idx_trial_finder_adult', 'kitsa_trial_finder_dashboard', ['adult'], 'kitsa')
    create_index_if_not_exists('idx_trial_finder_child', 'kitsa_trial_finder_dashboard', ['child'], 'kitsa')
    create_index_if_not_exists('idx_trial_finder_older_adult', 'kitsa_trial_finder_dashboard', ['older_adult'], 'kitsa')
    
    # NOTE: Removed basic GIN array indexes - replaced with trigram indexes below for better ILIKE performance
    # Basic GIN indexes only help with exact containment (@>, &&) which we don't use
    # Our queries use array_to_string().ilike() which benefits from trigram indexes instead
    
    # Keep facility_dashboard GIN as it may be used elsewhere for exact matching
    op.execute("""
        CREATE INDEX IF NOT EXISTS idx_trial_finder_facility_dashboard_gin 
        ON kitsa.kitsa_trial_finder_dashboard USING GIN (facility_dashboard)
    """)
    
    # CRITICAL: Composite indexes for common multi-filter patterns (MAJOR PERFORMANCE BOOST)
    create_index_if_not_exists('idx_trial_finder_status_type_phase', 'kitsa_trial_finder_dashboard',
                              ['overall_status', 'study_type', 'phase'], 'kitsa')
    create_index_if_not_exists('idx_trial_finder_status_gender_adult', 'kitsa_trial_finder_dashboard',
                              ['overall_status', 'gender', 'adult'], 'kitsa')
    create_index_if_not_exists('idx_trial_finder_date_status_phase', 'kitsa_trial_finder_dashboard',
                              ['start_date', 'overall_status', 'phase'], 'kitsa')
    create_index_if_not_exists('idx_trial_finder_status_phase', 'kitsa_trial_finder_dashboard', 
                              ['overall_status', 'phase'], 'kitsa')
    create_index_if_not_exists('idx_trial_finder_start_date_status', 'kitsa_trial_finder_dashboard', 
                              ['start_date', 'overall_status'], 'kitsa')
    create_index_if_not_exists('idx_trial_finder_eligibility_combo', 'kitsa_trial_finder_dashboard', 
                              ['gender', 'adult', 'child', 'older_adult'], 'kitsa')
    
    # Text search optimization for brief_title and lead_sponsor
    create_lower_index_if_not_exists('idx_trial_finder_brief_title_lower', 'kitsa_trial_finder_dashboard', 
                                    'brief_title', 'kitsa')
    create_lower_index_if_not_exists('idx_trial_finder_lead_sponsor_lower', 'kitsa_trial_finder_dashboard', 
                                    'lead_sponsor', 'kitsa')
    
    # CRITICAL: Trigram GIN indexes for FAST case-insensitive pattern matching on array fields
    # These enable 10-50x faster ILIKE '%term%' queries on array_to_string conversions
    # Essential for trial finder smart search performance with partial matching
    
    # Create IMMUTABLE wrapper functions for array_to_string (required for GIN indexes)
    # Use anyarray to accept any array type (text[], varchar[], etc.)
    op.execute("""
        CREATE OR REPLACE FUNCTION kitsa.array_to_string_immutable(anyarray, text)
        RETURNS text
        LANGUAGE sql
        IMMUTABLE
        PARALLEL SAFE
        AS $function$
            SELECT array_to_string($1, $2)
        $function$
    """)
    
    op.execute("""
        CREATE INDEX IF NOT EXISTS idx_trial_finder_conditions_trgm 
        ON kitsa.kitsa_trial_finder_dashboard 
        USING gin (kitsa.array_to_string_immutable(conditions, ' ') gin_trgm_ops)
    """)
    op.execute("""
        CREATE INDEX IF NOT EXISTS idx_trial_finder_sponsors_trgm 
        ON kitsa.kitsa_trial_finder_dashboard 
        USING gin (kitsa.array_to_string_immutable(sponsors, ' ') gin_trgm_ops)
    """)
    op.execute("""
        CREATE INDEX IF NOT EXISTS idx_trial_finder_interventions_trgm 
        ON kitsa.kitsa_trial_finder_dashboard 
        USING gin (kitsa.array_to_string_immutable(interventions, ' ') gin_trgm_ops)
    """)
    op.execute("""
        CREATE INDEX IF NOT EXISTS idx_trial_finder_keywords_trgm 
        ON kitsa.kitsa_trial_finder_dashboard 
        USING gin (kitsa.array_to_string_immutable(keywords, ' ') gin_trgm_ops)
    """)
    op.execute("""
        CREATE INDEX IF NOT EXISTS idx_trial_finder_trial_identifier_trgm 
        ON kitsa.kitsa_trial_finder_dashboard 
        USING gin (kitsa.array_to_string_immutable(trial_identifier, ' ') gin_trgm_ops)
    """)
    op.execute("""
        CREATE INDEX IF NOT EXISTS idx_trial_finder_facility_countries_trgm 
        ON kitsa.kitsa_trial_finder_dashboard 
        USING gin (kitsa.array_to_string_immutable(facility_countries, ' ') gin_trgm_ops)
    """)
    op.execute("""
        CREATE INDEX IF NOT EXISTS idx_trial_finder_facilities_trgm 
        ON kitsa.kitsa_trial_finder_dashboard 
        USING gin (kitsa.array_to_string_immutable(facilities, ' ') gin_trgm_ops)
    """)

    # --------------------------------------------
    # Indexes for Pipeline Operations
    # --------------------------------------------
    
    # Pipeline definition indexes
    create_indexes_for_unique_constraints(list_uq_idx, 'pipeline_definition', 'pipelines')
    create_lower_index_if_not_exists('idx_pipeline_def_name_lower', 'pipeline_definition', 
                                    'pipeline_name', 'pipelines')
    
    # Pipeline stage definition indexes
    create_indexes_for_unique_constraints(list_uq_idx, 'pipeline_stage_definition', 'pipelines')
    create_index_if_not_exists('idx_pipeline_stage_def_pipeline_id', 'pipeline_stage_definition', 
                              ['pipeline_id'], 'pipelines')
    create_index_if_not_exists('idx_pipeline_stage_def_stage_id', 'pipeline_stage_definition', 
                              ['stage_id'], 'pipelines')
    create_index_if_not_exists('idx_pipeline_stage_def_display_order', 'pipeline_stage_definition', 
                              ['display_order'], 'pipelines')
    create_index_if_not_exists('idx_pipeline_stage_def_pipeline_order', 'pipeline_stage_definition', 
                              ['pipeline_id', 'display_order'], 'pipelines')
    
    # Pipeline recurring run indexes
    create_indexes_for_unique_constraints(list_uq_idx, 'pipeline_recurring_run', 'pipelines')
    create_index_if_not_exists('idx_pipeline_recurring_pipeline_id', 'pipeline_recurring_run', 
                              ['pipeline_id'], 'pipelines')
    create_index_if_not_exists('idx_pipeline_recurring_status', 'pipeline_recurring_run', 
                              ['status'], 'pipelines')
    create_index_if_not_exists('idx_pipeline_recurring_schedule_type', 'pipeline_recurring_run', 
                              ['schedule_type'], 'pipelines')
    create_index_if_not_exists('idx_pipeline_recurring_last_run', 'pipeline_recurring_run', 
                              ['last_run_time'], 'pipelines')
    create_index_if_not_exists('idx_pipeline_recurring_start_date', 'pipeline_recurring_run', 
                              ['start_date'], 'pipelines')
    create_index_if_not_exists('idx_pipeline_recurring_end_date', 'pipeline_recurring_run', 
                              ['end_date'], 'pipelines')
    create_index_if_not_exists('idx_pipeline_recurring_run_owner', 'pipeline_recurring_run', 
                              ['run_owner'], 'pipelines')
    
    # Pipeline run indexes
    create_indexes_for_unique_constraints(list_uq_idx, 'pipeline_run', 'pipelines')
    create_index_if_not_exists('idx_pipeline_run_pipeline_id', 'pipeline_run', 
                              ['pipeline_id'], 'pipelines')
    create_index_if_not_exists('idx_pipeline_run_recurring_run_id', 'pipeline_run', 
                              ['recurring_run_id'], 'pipelines')
    create_index_if_not_exists('idx_pipeline_run_status', 'pipeline_run', 
                              ['status'], 'pipelines')
    create_index_if_not_exists('idx_pipeline_run_started_at', 'pipeline_run', 
                              ['started_at'], 'pipelines')
    create_index_if_not_exists('idx_pipeline_run_completed_at', 'pipeline_run', 
                              ['completed_at'], 'pipelines')
    create_index_if_not_exists('idx_pipeline_run_owner', 'pipeline_run', 
                              ['run_owner'], 'pipelines')
    create_index_if_not_exists('idx_pipeline_run_status_started', 'pipeline_run', 
                              ['status', 'started_at'], 'pipelines')
    
    # Pipeline run detail indexes
    create_indexes_for_unique_constraints(list_uq_idx, 'pipeline_run_detail', 'pipelines')
    create_index_if_not_exists('idx_pipeline_run_detail_run_id', 'pipeline_run_detail', 
                              ['run_id'], 'pipelines')
    create_index_if_not_exists('idx_pipeline_run_detail_stage_id', 'pipeline_run_detail', 
                              ['pipeline_stage_id'], 'pipelines')
    create_index_if_not_exists('idx_pipeline_run_detail_stage_status', 'pipeline_run_detail', 
                              ['stage_status'], 'pipelines')
    create_index_if_not_exists('idx_pipeline_run_detail_stage_order', 'pipeline_run_detail', 
                              ['stage_order'], 'pipelines')
    create_index_if_not_exists('idx_pipeline_run_detail_started_at', 'pipeline_run_detail', 
                              ['started_at'], 'pipelines')
    create_index_if_not_exists('idx_pipeline_run_detail_completed_at', 'pipeline_run_detail', 
                              ['completed_at'], 'pipelines')
    create_index_if_not_exists('idx_pipeline_run_detail_run_order', 'pipeline_run_detail', 
                              ['run_id', 'stage_order'], 'pipelines')

    # --------------------------------------------
    # CRITICAL: Map Layers Schema Indexes
    # --------------------------------------------
    
    # Layer Group List indexes (new table)
    create_indexes_for_unique_constraints(list_uq_idx, '_layer_group_list', 'map_layers')
    create_lower_index_if_not_exists('idx_layer_group_list_name_lower', '_layer_group_list', 'layer_group_name', 'map_layers')
    
    # Layer list validation indexes (updated for correct structure)
    create_indexes_for_unique_constraints(list_uq_idx, '_layer_list', 'map_layers')
    create_index_if_not_exists('idx_layer_list_layer_group_id', '_layer_list', ['layer_group_id'], 'map_layers')
    create_index_if_not_exists('idx_layer_list_is_active', '_layer_list', ['is_active'], 'map_layers')
    create_index_if_not_exists('idx_layer_list_is_public', '_layer_list', ['is_public'], 'map_layers')
    create_index_if_not_exists('idx_layer_list_layer_table_name', '_layer_list', ['layer_table_name'], 'map_layers')
    create_lower_index_if_not_exists('idx_layer_list_name_lower', '_layer_list', 'name', 'map_layers')
    
    # Composite indexes for layer filtering
    create_index_if_not_exists('idx_layer_list_active_public', '_layer_list', 
                              ['is_active', 'is_public'], 'map_layers')
    create_index_if_not_exists('idx_layer_list_group_active', '_layer_list', 
                              ['layer_group_id', 'is_active'], 'map_layers')
    create_index_if_not_exists('idx_layer_list_filters', '_layer_list', 
                              ['is_active', 'l1_v_value', 'l2_v_value', 'l3_v_value'], 'map_layers')
    
    # Group organization access indexes (updated table name from _layer_org_access to _group_org_access)
    create_indexes_for_unique_constraints(list_uq_idx, '_group_org_access', 'map_layers')
    create_index_if_not_exists('idx_group_org_access_org_id', '_group_org_access', ['org_id'], 'map_layers')
    create_index_if_not_exists('idx_group_org_access_layer_group_id', '_group_org_access', ['layer_group_id'], 'map_layers')
    
    # Reference metadata indexes
    create_indexes_for_unique_constraints(list_uq_idx, '_ref_metadata_column', 'map_layers')
    create_index_if_not_exists('idx_ref_metadata_column_table_name', '_ref_metadata_column', ['table_name'], 'map_layers')
    create_lower_index_if_not_exists('idx_ref_metadata_column_col_name_lower', '_ref_metadata_column', 'col_name', 'map_layers')
    
    create_indexes_for_unique_constraints(list_uq_idx, '_ref_metadata_value', 'map_layers')
    create_index_if_not_exists('idx_ref_metadata_value_table_col', '_ref_metadata_value', ['table_name', 'col_name'], 'map_layers')
    create_index_if_not_exists('idx_ref_metadata_value_col_code', '_ref_metadata_value', ['col_code'], 'map_layers')
    
    # Reference US Counties indexes
    create_indexes_for_unique_constraints(list_uq_idx, '_ref_us_counties', 'map_layers')
    create_index_if_not_exists('idx_ref_us_counties_year', '_ref_us_counties', ['year'], 'map_layers')
    create_index_if_not_exists('idx_ref_us_counties_fips_id', '_ref_us_counties', ['fips_id'], 'map_layers')
    create_index_if_not_exists('idx_ref_us_counties_state_fips', '_ref_us_counties', ['state_fips'], 'map_layers')
    create_lower_index_if_not_exists('idx_ref_us_counties_state_name_lower', '_ref_us_counties', 'state_name', 'map_layers')
    create_lower_index_if_not_exists('idx_ref_us_counties_county_name_lower', '_ref_us_counties', 'county_name_short', 'map_layers')
    
    # Critical spatial index for counties geometry
    create_postgis_index_if_not_exists('idx_ref_us_counties_geometry_gist', '_ref_us_counties', 'geometry', 'map_layers')
    
    # --------------------------------------------
    # CRITICAL: Disease Claims Data Performance
    # --------------------------------------------
    
    # Disease Claims ICD10 table indexes (source data)
    create_indexes_for_unique_constraints(list_uq_idx, 'us_county_disease_claims_icd10', 'map_layers')
    create_index_if_not_exists('idx_disease_claims_claim_year', 'us_county_disease_claims_icd10', ['claim_year'], 'map_layers')
    create_index_if_not_exists('idx_disease_claims_icd10_code', 'us_county_disease_claims_icd10', ['icd10_code'], 'map_layers')
    create_index_if_not_exists('idx_disease_claims_cancer_type', 'us_county_disease_claims_icd10', ['cancer_type'], 'map_layers')
    create_lower_index_if_not_exists('idx_disease_claims_hq_county_lower', 'us_county_disease_claims_icd10', 'hq_county', 'map_layers')
    create_lower_index_if_not_exists('idx_disease_claims_state_abbr_lower', 'us_county_disease_claims_icd10', 'state_abbr', 'map_layers')
    
    # Composite indexes for common query patterns
    create_index_if_not_exists('idx_disease_claims_year_icd10', 'us_county_disease_claims_icd10', 
                              ['claim_year', 'icd10_code'], 'map_layers')
    create_index_if_not_exists('idx_disease_claims_year_county', 'us_county_disease_claims_icd10', 
                              ['claim_year', 'hq_county'], 'map_layers')
    
    # Disease Claims ICD10 Layer table indexes (spatial data for visualization)
    create_indexes_for_unique_constraints(list_uq_idx, 'us_county_disease_claims_icd10_layer', 'map_layers')
    
    # THE MOST IMPORTANT: Composite index for your exact query pattern
    # This matches: WHERE claim_year = ? AND icd10_code = ?
    create_index_if_not_exists('idx_disease_claims_layer_year_icd10', 'us_county_disease_claims_icd10_layer', 
                              ['claim_year', 'icd10_code'], 'map_layers')
    
    # CRITICAL: Spatial index for geometry processing (MOST IMPORTANT for MVT generation)
    create_postgis_index_if_not_exists('idx_disease_claims_layer_geometry_gist', 'us_county_disease_claims_icd10_layer', 
                                      'geometry', 'map_layers')
    
    # Individual column indexes for single-filter queries
    create_index_if_not_exists('idx_disease_claims_layer_claim_year', 'us_county_disease_claims_icd10_layer', 
                              ['claim_year'], 'map_layers')
    create_index_if_not_exists('idx_disease_claims_layer_icd10_code', 'us_county_disease_claims_icd10_layer', 
                              ['icd10_code'], 'map_layers')
    create_index_if_not_exists('idx_disease_claims_layer_fips_id', 'us_county_disease_claims_icd10_layer', 
                              ['fips_id'], 'map_layers')
    create_index_if_not_exists('idx_disease_claims_layer_cancer_type', 'us_county_disease_claims_icd10_layer', 
                              ['cancer_type'], 'map_layers')
    
    # Composite index for fips + year + icd10 (covers the unique constraint)
    create_index_if_not_exists('idx_disease_claims_layer_fips_year_icd10', 'us_county_disease_claims_icd10_layer', 
                              ['fips_id', 'claim_year', 'icd10_code'], 'map_layers')
    
    # --------------------------------------------
    # CRITICAL: Demographics Layer Performance 
    # --------------------------------------------
    
    create_indexes_for_unique_constraints(list_uq_idx, 'us_county_demographics_layer', 'map_layers')
    
    # Composite index for common demographics query pattern
    create_index_if_not_exists('idx_demographics_layer_year_agegrp', 'us_county_demographics_layer', 
                              ['year', 'agegrp'], 'map_layers')
    
    # CRITICAL: Spatial index for geometry processing
    create_postgis_index_if_not_exists('idx_demographics_layer_geometry_gist', 'us_county_demographics_layer', 
                                      'geometry', 'map_layers')
    
    # Individual column indexes for single-filter queries
    create_index_if_not_exists('idx_demographics_layer_year', 'us_county_demographics_layer', 
                              ['year'], 'map_layers')
    create_index_if_not_exists('idx_demographics_layer_agegrp', 'us_county_demographics_layer', 
                              ['agegrp'], 'map_layers')

    # --------------------------------------------
    # Indexes for Kitsa Schema (Curation Tables)
    # --------------------------------------------

    create_indexes_for_unique_constraints(list_uq_idx, 'site_curation_master'           , 'kitsa')
    
    # CRITICAL: kitsa_id is used for joining with sites.sites and site_curation_team_member
    create_index_if_not_exists('idx_site_curation_master_kitsa_id', 'site_curation_master', ['kitsa_id'], 'kitsa')
    
    # CRITICAL: updated_at is used for sorting (ORDER BY) and date range filtering
    create_index_if_not_exists('idx_site_curation_master_updated_at', 'site_curation_master', ['updated_at'], 'kitsa')
    
    create_index_if_not_exists('idx_site_curation_master_action_type', 'site_curation_master', ['action_type'], 'kitsa')
    create_lower_index_if_not_exists('idx_site_curation_master_ctgov_name', 'site_curation_master', 'ctgov_name', 'kitsa')
    create_lower_index_if_not_exists('idx_site_curation_master_ctgov_city', 'site_curation_master', 'ctgov_city', 'kitsa')
    create_lower_index_if_not_exists('idx_site_curation_master_ctgov_state', 'site_curation_master', 'ctgov_state', 'kitsa')
    create_lower_index_if_not_exists('idx_site_curation_master_notes', 'site_curation_master', 'notes', 'kitsa')
    
    # GIN index for tags array in site_curation_master
    op.execute("""
        CREATE INDEX IF NOT EXISTS idx_site_curation_master_tags_gin 
        ON kitsa.site_curation_master USING GIN (tags)
    """)
    
    # CRITICAL COMPOSITE INDEXES for handler_list_all_sites.py performance
    # These support common filter + sort combinations
    
    # Most common: filter by action_type and sort by updated_at
    create_index_if_not_exists('idx_site_curation_master_action_updated', 
                              'site_curation_master', ['action_type', 'updated_at'], 'kitsa')
    
    # Common: filter by kitsa_id (join) with sort by updated_at
    create_index_if_not_exists('idx_site_curation_master_kitsa_updated', 
                              'site_curation_master', ['kitsa_id', 'updated_at'], 'kitsa')
    
    # Partial index for most recent active records (excludes DELETED)
    op.execute("""
        CREATE INDEX IF NOT EXISTS idx_site_curation_master_active_updated_partial 
        ON kitsa.site_curation_master (updated_at DESC) 
        WHERE action_type != 'DELETED'
    """)
    
    # AGGRESSIVE OPTIMIZATION: Functional indexes for case-insensitive lookups
    # This eliminates the need for func.lower() in queries
    op.execute("""
        CREATE INDEX IF NOT EXISTS idx_site_locations_city_lower 
        ON sites.site_locations (LOWER(city))
    """)
    op.execute("""
        CREATE INDEX IF NOT EXISTS idx_site_locations_state_lower_btree 
        ON sites.site_locations (LOWER(state))
    """)
    op.execute("""
        CREATE INDEX IF NOT EXISTS idx_site_locations_zip_lower 
        ON sites.site_locations (LOWER(zip))
    """)
    op.execute("""
        CREATE INDEX IF NOT EXISTS idx_site_locations_country_lower_btree 
        ON sites.site_locations (LOWER(country))
    """)
    
    # Partial index for commonly filtered combinations
    op.execute("""
        CREATE INDEX IF NOT EXISTS idx_site_curation_master_created_partial 
        ON kitsa.site_curation_master (kitsa_id, updated_at DESC) 
        WHERE action_type = 'CREATED'
    """)
    

    create_indexes_for_unique_constraints(list_uq_idx, 'site_curation_name'            , 'kitsa')
    create_index_if_not_exists('idx_site_curation_name_kitsa_id', 'site_curation_name', ['kitsa_id'], 'kitsa')
    create_index_if_not_exists('idx_site_curation_name_is_current', 'site_curation_name', ['is_current'], 'kitsa')
    create_index_if_not_exists('idx_site_curation_name_status', 'site_curation_name', ['status'], 'kitsa')
    # Partial unique index for is_current
    op.execute("""
        CREATE UNIQUE INDEX IF NOT EXISTS uq_site_curation_name 
        ON kitsa.site_curation_name (kitsa_id, is_current) 
        WHERE is_current = true
    """)

    create_indexes_for_unique_constraints(list_uq_idx, 'site_curation_merge'           , 'kitsa')
    create_index_if_not_exists('idx_site_curation_merge_kitsa_id', 'site_curation_merge', ['kitsa_id'], 'kitsa')
    create_index_if_not_exists('idx_site_curation_merge_target_kitsa_id', 'site_curation_merge', ['target_kitsa_id'], 'kitsa')
    create_index_if_not_exists('idx_site_curation_merge_is_current', 'site_curation_merge', ['is_current'], 'kitsa')
    create_index_if_not_exists('idx_site_curation_merge_status', 'site_curation_merge', ['status'], 'kitsa')
    # Partial unique index for is_current
    op.execute("""
        CREATE UNIQUE INDEX IF NOT EXISTS uq_site_curation_merge 
        ON kitsa.site_curation_merge (kitsa_id, is_current) 
        WHERE is_current = true
    """)

    create_indexes_for_unique_constraints(list_uq_idx, 'site_curation_location'        , 'kitsa')
    create_index_if_not_exists('idx_site_curation_location_kitsa_id', 'site_curation_location', ['kitsa_id'], 'kitsa')
    create_index_if_not_exists('idx_site_curation_location_is_current', 'site_curation_location', ['is_current'], 'kitsa')
    create_index_if_not_exists('idx_site_curation_location_status', 'site_curation_location', ['status'], 'kitsa')
    create_lower_index_if_not_exists('idx_site_curation_location_city', 'site_curation_location', 'city', 'kitsa')
    create_lower_index_if_not_exists('idx_site_curation_location_state', 'site_curation_location', 'state', 'kitsa')
    # Partial unique index for is_current
    op.execute("""
        CREATE UNIQUE INDEX IF NOT EXISTS uq_site_curation_location 
        ON kitsa.site_curation_location (kitsa_id, is_current) 
        WHERE is_current = true
    """)

    create_indexes_for_unique_constraints(list_uq_idx, 'site_curation_coordinates'     , 'kitsa')
    create_index_if_not_exists('idx_site_curation_coordinates_kitsa_id', 'site_curation_coordinates', ['kitsa_id'], 'kitsa')
    create_index_if_not_exists('idx_site_curation_coordinates_is_current', 'site_curation_coordinates', ['is_current'], 'kitsa')
    create_index_if_not_exists('idx_site_curation_coordinates_status', 'site_curation_coordinates', ['status'], 'kitsa')
    create_index_if_not_exists('idx_site_curation_coordinates_lat_lon', 'site_curation_coordinates', ['latitude', 'longitude'], 'kitsa')
    # Partial unique index for is_current
    op.execute("""
        CREATE UNIQUE INDEX IF NOT EXISTS uq_site_curation_coordinates 
        ON kitsa.site_curation_coordinates (kitsa_id, is_current) 
        WHERE is_current = true
    """)

    create_indexes_for_unique_constraints(list_uq_idx, 'site_curation_visibility'      , 'kitsa')
    create_index_if_not_exists('idx_site_curation_visibility_kitsa_id', 'site_curation_visibility', ['kitsa_id'], 'kitsa')
    create_index_if_not_exists('idx_site_curation_visibility_is_current', 'site_curation_visibility', ['is_current'], 'kitsa')
    create_index_if_not_exists('idx_site_curation_visibility_status', 'site_curation_visibility', ['status'], 'kitsa')
    create_index_if_not_exists('idx_site_curation_visibility_is_visible', 'site_curation_visibility', ['is_visible'], 'kitsa')
    # Partial unique index for is_current
    op.execute("""
        CREATE UNIQUE INDEX IF NOT EXISTS uq_site_curation_visibility 
        ON kitsa.site_curation_visibility (kitsa_id, is_current) 
        WHERE is_current = true
    """)

    create_indexes_for_unique_constraints(list_uq_idx, 'site_curation_team_member'     , 'kitsa')
    create_index_if_not_exists('idx_site_curation_team_member_kitsa_id', 'site_curation_team_member', ['kitsa_id'], 'kitsa')
    create_index_if_not_exists('idx_site_curation_team_member_user_id', 'site_curation_team_member', ['user_id'], 'kitsa')
    create_index_if_not_exists('idx_site_curation_team_member_role', 'site_curation_team_member', ['role'], 'kitsa')
    # Composite index for common queries: find all team members for a site with a specific role
    create_index_if_not_exists('idx_site_curation_team_member_kitsa_role', 'site_curation_team_member', ['kitsa_id', 'role'], 'kitsa')
    # Composite index for user-centric queries: find all sites a user is assigned to
    create_index_if_not_exists('idx_site_curation_team_member_user_kitsa', 'site_curation_team_member', ['user_id', 'kitsa_id'], 'kitsa')
    # Unique constraint to prevent duplicate role assignments
    op.execute("""
        CREATE UNIQUE INDEX IF NOT EXISTS uq_site_curation_team_member 
        ON kitsa.site_curation_team_member (kitsa_id, user_id, role)
    """)

    # --------------------------------------------
    # Indexes for Social Media Schema
    # --------------------------------------------
    #
    # INDEX STRATEGY OVERVIEW:
    # 
    # 1. FEED GENERATION (Most Critical):
    #    - User queries own follows: idx_social_follows_follower_user
    #    - Fetch posts from followed entities: idx_social_posts_user_deleted_visibility_created, idx_social_posts_org_deleted_visibility_created
    #    - Sort by recency: All indexes include created_at DESC
    #
    # 2. REAL-TIME PUSH NOTIFICATIONS:
    #    - Find followers when post created: idx_social_follows_following_user, idx_social_follows_following_org
    #    - WebSocket delivery to online users (no DB query)
    #    - Cache invalidation for offline users (Redis operation)
    #
    # 3. ENGAGEMENT OPERATIONS:
    #    - Check if user liked post: Covered by unique constraint (user_id, post_id)
    #    - Get post's likes: idx_social_likes_post_id
    #    - Get post's comments: idx_social_comments_post_deleted_created, partial index for active comments
    #    - Get post's media: idx_social_post_media_post_order
    #
    # 4. PROFILE PAGES:
    #    - User's post history: idx_social_posts_user_created
    #    - Org's post history: idx_social_posts_org_created
    #    - Followers/following lists: idx_social_follows_following_user, idx_social_follows_following_org
    #    - Check follow status: idx_social_follows_follower_user_following_user, idx_social_follows_follower_user_following_org
    #
    # 5. PERFORMANCE OPTIMIZATIONS:
    #    - Partial indexes for is_deleted = false (most common filter)
    #    - Composite indexes with all WHERE clause columns + ORDER BY column
    #    - GIN indexes for arrays (tags) and JSONB (metadata)
    #

    # Posts table indexes
    create_indexes_for_unique_constraints(list_uq_idx, 'posts', 'social')
    
    # CRITICAL: Unique index for post_uq_id (public sharing URLs)
    create_index_if_not_exists('idx_social_posts_post_uq_id', 'posts', ['post_uq_id'], 'social')
    
    # CRITICAL: Main foreign key indexes for joins
    create_index_if_not_exists('idx_social_posts_user_id', 'posts', ['user_id'], 'social')
    create_index_if_not_exists('idx_social_posts_organization_id', 'posts', ['organization_id'], 'social')
    create_index_if_not_exists('idx_social_posts_parent_post_id', 'posts', ['parent_post_id'], 'social')
    
    # CRITICAL: Feed generation indexes - most common query patterns
    # User's own posts (profile page)
    create_index_if_not_exists('idx_social_posts_user_created', 'posts', ['user_id', 'created_at'], 'social')
    # Organization posts (org profile page)
    create_index_if_not_exists('idx_social_posts_org_created', 'posts', ['organization_id', 'created_at'], 'social')
    
    # CRITICAL: Home feed query optimization - exclude deleted posts, sort by recent
    create_index_if_not_exists('idx_social_posts_deleted_created', 'posts', ['is_deleted', 'created_at'], 'social')
    # Partial index for active posts only (most queries filter deleted)
    op.execute("""
        CREATE INDEX IF NOT EXISTS idx_social_posts_active_created_partial 
        ON social.posts (created_at DESC) 
        WHERE is_deleted = false
    """)
    
    # OPTIMIZATION: Covering index for common feed query pattern
    # Supports: SELECT * WHERE is_deleted = false AND visibility = 'public' ORDER BY created_at DESC
    # This enables index-only scans without table lookups for metadata queries
    create_index_if_not_exists('idx_social_posts_feed_covering', 'posts', 
                              ['is_deleted', 'visibility', 'created_at'], 'social')
    
    # OPTIMIZATION: Composite index for user feed with all filters
    # Supports: SELECT * WHERE user_id = ? AND is_deleted = false AND visibility = 'public' ORDER BY created_at DESC
    create_index_if_not_exists('idx_social_posts_user_deleted_visibility_created', 'posts',
                              ['user_id', 'is_deleted', 'visibility', 'created_at'], 'social')
    
    # OPTIMIZATION: Composite index for org feed with all filters  
    # Supports: SELECT * WHERE organization_id = ? AND is_deleted = false AND visibility = 'public' ORDER BY created_at DESC
    create_index_if_not_exists('idx_social_posts_org_deleted_visibility_created', 'posts',
                              ['organization_id', 'is_deleted', 'visibility', 'created_at'], 'social')
    
    # Filter indexes for post discovery and search
    create_index_if_not_exists('idx_social_posts_post_type', 'posts', ['post_type'], 'social')
    create_index_if_not_exists('idx_social_posts_visibility', 'posts', ['visibility'], 'social')
    
    # Composite indexes for filtered feeds
    create_index_if_not_exists('idx_social_posts_type_created', 'posts', ['post_type', 'created_at'], 'social')
    create_index_if_not_exists('idx_social_posts_visibility_created', 'posts', ['visibility', 'created_at'], 'social')
    
    # CRITICAL: Revenue-driver posts (trial announcements, advertisements)
    op.execute("""
        CREATE INDEX IF NOT EXISTS idx_social_posts_revenue_types_partial 
        ON social.posts (post_type, created_at DESC) 
        WHERE post_type IN ('trial_announcement', 'advertisement') AND is_deleted = false
    """)
    
    # Repost chain traversal
    create_index_if_not_exists('idx_social_posts_parent_created', 'posts', ['parent_post_id', 'created_at'], 'social')
    
    # GIN index for tags array - hashtag search
    op.execute("""
        CREATE INDEX IF NOT EXISTS idx_social_posts_tags_gin 
        ON social.posts USING GIN (tags)
    """)
    
    # GIN index for post_metadata JSONB - flexible filtering
    op.execute("""
        CREATE INDEX IF NOT EXISTS idx_social_posts_metadata_gin 
        ON social.posts USING GIN (post_metadata)
    """)
    
    # Engagement metrics indexes for trending/popular posts
    create_index_if_not_exists('idx_social_posts_like_count', 'posts', ['like_count'], 'social')
    create_index_if_not_exists('idx_social_posts_view_count', 'posts', ['view_count'], 'social')
    
    # Composite for trending algorithm: engagement + recency
    create_index_if_not_exists('idx_social_posts_trending', 'posts', ['created_at', 'like_count', 'comment_count', 'view_count'], 'social')

    # PostMedia table indexes
    create_indexes_for_unique_constraints(list_uq_idx, 'post_media', 'social')
    create_index_if_not_exists('idx_social_post_media_post_id', 'post_media', ['post_id'], 'social')
    create_index_if_not_exists('idx_social_post_media_type', 'post_media', ['media_type'], 'social')
    
    # Composite index for ordered media retrieval
    create_index_if_not_exists('idx_social_post_media_post_order', 'post_media', ['post_id', 'media_order'], 'social')

    # Follow table indexes
    create_indexes_for_unique_constraints(list_uq_idx, 'follows', 'social')
    
    # CRITICAL: Feed generation - find all posts from followed entities
    # Get all follows by a user (for building their feed: SELECT * WHERE follower_user_id = ?)
    create_index_if_not_exists('idx_social_follows_follower_user', 'follows', ['follower_user_id'], 'social')
    
    # CRITICAL: Push notifications - find all followers of an entity
    # When user posts: find followers (SELECT follower_user_id WHERE following_user_id = ?)
    create_index_if_not_exists('idx_social_follows_following_user', 'follows', ['following_user_id'], 'social')
    # When org posts: find followers (SELECT follower_user_id WHERE following_org_id = ?)
    create_index_if_not_exists('idx_social_follows_following_org', 'follows', ['following_org_id'], 'social')
    
    # CRITICAL: Check if user already follows an entity (for "Follow" button state)
    # User → User: SELECT * WHERE follower_user_id = ? AND following_user_id = ?
    create_index_if_not_exists('idx_social_follows_follower_user_following_user', 'follows', ['follower_user_id', 'following_user_id'], 'social')
    # User → Org: SELECT * WHERE follower_user_id = ? AND following_org_id = ?
    create_index_if_not_exists('idx_social_follows_follower_user_following_org', 'follows', ['follower_user_id', 'following_org_id'], 'social')
    
    # Follower/following count aggregations and recent follows
    create_index_if_not_exists('idx_social_follows_created_at', 'follows', ['created_at'], 'social')
    
    # OPTIMIZATION: Composite index for getting user's following list with type
    # Supports: SELECT * FROM follows WHERE follower_user_id = ? ORDER BY created_at DESC
    create_index_if_not_exists('idx_social_follows_follower_user_created', 'follows', ['follower_user_id', 'created_at'], 'social')

    # Like table indexes
    create_indexes_for_unique_constraints(list_uq_idx, 'likes', 'social')
    
    # CRITICAL: Check if user liked a post (for UI state)
    create_index_if_not_exists('idx_social_likes_user_id', 'likes', ['user_id'], 'social')
    create_index_if_not_exists('idx_social_likes_post_id', 'likes', ['post_id'], 'social')
    
    # User's liked posts feed
    create_index_if_not_exists('idx_social_likes_user_created', 'likes', ['user_id', 'created_at'], 'social')
    
    # Post's like count aggregation (denormalized, but may need recalculation)
    create_index_if_not_exists('idx_social_likes_post_created', 'likes', ['post_id', 'created_at'], 'social')

    # Comment table indexes
    create_indexes_for_unique_constraints(list_uq_idx, 'comments', 'social')
    
    # CRITICAL: Display comments for a post
    create_index_if_not_exists('idx_social_comments_post_id', 'comments', ['post_id'], 'social')
    create_index_if_not_exists('idx_social_comments_user_id', 'comments', ['user_id'], 'social')
    create_index_if_not_exists('idx_social_comments_parent_comment_id', 'comments', ['parent_comment_id'], 'social')
    
    # CRITICAL: Top-level comments ordered by recency (exclude deleted)
    create_index_if_not_exists('idx_social_comments_post_deleted_created', 'comments', ['post_id', 'is_deleted', 'created_at'], 'social')
    
    # Partial index for active comments only
    op.execute("""
        CREATE INDEX IF NOT EXISTS idx_social_comments_post_active_created_partial 
        ON social.comments (post_id, created_at DESC) 
        WHERE is_deleted = false AND status = 'active'
    """)
    
    # Thread traversal - replies to a comment
    create_index_if_not_exists('idx_social_comments_parent_created', 'comments', ['parent_comment_id', 'created_at'], 'social')
    
    # User's comment history
    create_index_if_not_exists('idx_social_comments_user_created', 'comments', ['user_id', 'created_at'], 'social')
    
    # Comment status filtering (moderation)
    create_index_if_not_exists('idx_social_comments_status', 'comments', ['status'], 'social')
    create_index_if_not_exists('idx_social_comments_post_status', 'comments', ['post_id', 'status'], 'social')
    
    # GIN index for comment_metadata JSONB
    op.execute("""
        CREATE INDEX IF NOT EXISTS idx_social_comments_metadata_gin 
        ON social.comments USING GIN (comment_metadata)
    """)
    
    # Popular comments (for "Top Comments" sorting)
    create_index_if_not_exists('idx_social_comments_like_count', 'comments', ['like_count'], 'social')
    create_index_if_not_exists('idx_social_comments_post_likes', 'comments', ['post_id', 'like_count'], 'social')

    print("********************************************************************")
    print("********************************************************************")
    print("IMPORTANT: RUN THIS MANUALLY -- alembic/create_concurrent_indexes.py")
    print("These concurrent indexes cannot be made within the alembic migration")
    print("********************************************************************")
    print("********************************************************************")


def downgrade() -> None:
    """Downgrade schema."""
    # Drop the IMMUTABLE wrapper function
    op.execute("DROP FUNCTION IF EXISTS kitsa.array_to_string_immutable(anyarray, text)")
