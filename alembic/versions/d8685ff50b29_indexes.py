"""Indexes

Revision ID: d8685ff50b29
Revises: 6498f2a6dbff
Create Date: 2025-04-08 12:55:43.975091

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy import text
from common.utils.utils_alembic import (create_index_if_not_exists, get_unique_constraints_and_indexes, create_indexes_for_unique_constraints, 
                                        create_postgis_location_index, create_lower_index_if_not_exists)


# revision identifiers, used by Alembic.
revision: str = 'd8685ff50b29'
down_revision: Union[str, None] = '6498f2a6dbff'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:

    list_uq_idx = get_unique_constraints_and_indexes()

    # --------------------------------------------
    # Indexes for Users Schema
    # --------------------------------------------

    create_indexes_for_unique_constraints(list_uq_idx, 'users'                          , 'users')
    create_index_if_not_exists('idx_users_users_is_email_verified', 'users', ['is_email_verified'], 'users')

    create_indexes_for_unique_constraints(list_uq_idx, 'accounts'                       , 'users')
    create_index_if_not_exists('idx_users_accounts_user_id', 'accounts', ['user_id'], 'users')

    create_indexes_for_unique_constraints(list_uq_idx, 'sessions'                       , 'users')
    create_index_if_not_exists('idx_users_sessions_user_id', 'sessions', ['user_id'], 'users')
    create_index_if_not_exists('idx_users_sessions_expires', 'sessions', ['expires'], 'users')

    create_indexes_for_unique_constraints(list_uq_idx, 'verification_tokens'            , 'users')
    create_index_if_not_exists('idx_users_verification_tokens_expires', 'verification_tokens', ['expires'], 'users')
    create_index_if_not_exists('idx_users_verification_tokens_user_id', 'verification_tokens', ['user_id'], 'users')
 
    create_indexes_for_unique_constraints(list_uq_idx, 'oauth_state'                    , 'users')
    create_index_if_not_exists('idx_users_oauth_state_expires', 'oauth_state', ['expires'], 'users')

    create_indexes_for_unique_constraints(list_uq_idx, 'password_reset_tokens'          , 'users')

    create_indexes_for_unique_constraints(list_uq_idx, 'user_profile'                   , 'users')
    create_indexes_for_unique_constraints(list_uq_idx, 'user_contact'                   , 'users')

    create_indexes_for_unique_constraints(list_uq_idx, 'organizations'                  , 'users')
    create_indexes_for_unique_constraints(list_uq_idx, 'organization_relationships'     , 'users')
    create_indexes_for_unique_constraints(list_uq_idx, 'organization_members'           , 'users')
    create_indexes_for_unique_constraints(list_uq_idx, 'org_saved_site_groups'          , 'users')
    create_indexes_for_unique_constraints(list_uq_idx, 'org_saved_site_tags'            , 'users')
    create_indexes_for_unique_constraints(list_uq_idx, 'org_saved_sites'                , 'users')
    create_index_if_not_exists('idx_users_org_saved_sites_group_id', 'org_saved_sites', ['group_id'], 'users')

    create_indexes_for_unique_constraints(list_uq_idx, 'org_saved_site_tag_association' , 'users')

    create_indexes_for_unique_constraints(list_uq_idx, 'saved_site_groups'              , 'users')
    create_indexes_for_unique_constraints(list_uq_idx, 'saved_site_tags'                , 'users')
    create_indexes_for_unique_constraints(list_uq_idx, 'user_saved_sites'               , 'users')
    create_index_if_not_exists('idx_users_user_saved_sites_group_id'    , 'user_saved_sites', ['group_id'], 'users')
    create_index_if_not_exists('idx_user_saved_sites_user_id_site_id'   , 'user_saved_sites', ['user_id', 'site_id'], 'users')


    create_indexes_for_unique_constraints(list_uq_idx, 'saved_site_tag_association'     , 'users')

    create_indexes_for_unique_constraints(list_uq_idx, 'queries'              , 'kitsa')
    create_indexes_for_unique_constraints(list_uq_idx, 'query_feedback'       , 'kitsa')


    # --------------------------------------------
    # Indexes for Sites Schema
    # --------------------------------------------

    create_indexes_for_unique_constraints(list_uq_idx, 'therapeutic_areas'              ,'sites')
    create_index_if_not_exists('idx_therapeutic_areas_parent_id', 'therapeutic_areas', ['parent_id'], 'sites')
    create_indexes_for_unique_constraints(list_uq_idx, 'site_organizations'             ,'sites')
    create_index_if_not_exists('idx_site_organizations_organization_type', 'site_organizations', ['organization_type'], 'sites')

    create_indexes_for_unique_constraints(list_uq_idx, 'sites'                          ,'sites')
    create_index_if_not_exists('idx_sites_organization_id', 'sites', ['organization_id'], 'sites')
    create_indexes_for_unique_constraints(list_uq_idx, 'site_locations'                 ,'sites')
    create_index_if_not_exists('idx_sites_site_locations_site_id', 'site_locations', ['site_id'], 'sites')

    create_index_if_not_exists('idx_site_locations_lat_lon'         , 'site_locations'  , ['latitude', 'longitude'] , 'sites')
    create_lower_index_if_not_exists('idx_site_locations_city'      , 'site_locations'  , 'city'                    , 'sites')
    create_lower_index_if_not_exists('idx_site_locations_state'     , 'site_locations'  , 'state'                   , 'sites')
    create_lower_index_if_not_exists('idx_site_locations_zip'       , 'site_locations'  , 'zip'                     , 'sites')
    create_lower_index_if_not_exists('idx_site_locations_country'   , 'site_locations'  , 'country'                 , 'sites')


    create_indexes_for_unique_constraints(list_uq_idx, 'ctgov_site_mappings'            ,'sites')
    create_index_if_not_exists('idx_sites_ctgov_mapping_site_id', 'ctgov_site_mappings', ['site_id'], 'sites')

    create_indexes_for_unique_constraints(list_uq_idx, 'site_capabilities'              ,'sites')
    create_indexes_for_unique_constraints(list_uq_idx, 'site_staff_members'             ,'sites')
    create_indexes_for_unique_constraints(list_uq_idx, 'scrape_job'                     ,'sites')
    create_indexes_for_unique_constraints(list_uq_idx, 'site_scraped_data'              ,'sites')
    create_indexes_for_unique_constraints(list_uq_idx, 'site_media'                     ,'sites')
    create_indexes_for_unique_constraints(list_uq_idx, 'site_therapeutic_areas'         ,'sites')
    create_indexes_for_unique_constraints(list_uq_idx, 'site_operational_info'          ,'sites')
    create_indexes_for_unique_constraints(list_uq_idx, 'site_relationships'             ,'sites')
    create_indexes_for_unique_constraints(list_uq_idx, 'site_organization_management'   ,'sites')


    create_postgis_location_index(schema='sites', table_name='site_locations', lon_column='longitude', lat_column='latitude')
    

    create_indexes_for_unique_constraints(list_uq_idx, 'form_templates'                         ,'sites')
    create_index_if_not_exists('idx_form_templates_is_active', 'form_templates', ['is_active']  ,'sites')
    create_index_if_not_exists('idx_form_templates_category', 'form_templates', ['category']    ,'sites')
    create_indexes_for_unique_constraints(list_uq_idx, 'form_sections'                          ,'sites')
    create_index_if_not_exists('idx_form_sections_name', 'form_sections', ['name']              ,'sites')
    create_index_if_not_exists('idx_form_sections_template_id', 'form_sections', ['template_id'],'sites')
    create_indexes_for_unique_constraints(list_uq_idx, 'form_fields'                            ,'sites')
    create_index_if_not_exists('idx_form_fields_field_type', 'form_fields', ['field_type']      ,'sites')
    create_indexes_for_unique_constraints(list_uq_idx, 'form_submissions'                       ,'sites')
    create_index_if_not_exists('idx_form_submissions_site_id', 'form_submissions', ['site_id']  ,'sites')
    create_index_if_not_exists('idx_form_submissions_user_id', 'form_submissions', ['user_id']  ,'sites')
    create_index_if_not_exists('idx_form_submissions_status', 'form_submissions', ['status']    ,'sites')
    create_indexes_for_unique_constraints(list_uq_idx, 'form_submission_values'                 ,'sites')
    create_index_if_not_exists('idx_form_submission_values_field_key', 'form_submission_values', ['field_key']    ,'sites')
    create_indexes_for_unique_constraints(list_uq_idx, 'form_attachments'                       ,'sites')

    create_indexes_for_unique_constraints(list_uq_idx, 'site_submitted_forms'                   ,'sites')
    create_index_if_not_exists('idx_site_submitted_forms_form_type', 'site_submitted_forms', ['form_type'], 'sites')

    create_indexes_for_unique_constraints(list_uq_idx, 'site_statistics'                        ,'sites')
    create_indexes_for_unique_constraints(list_uq_idx, 'site_metric_definitions'                ,'sites')
    create_indexes_for_unique_constraints(list_uq_idx, 'site_metric_values'                     ,'sites')
    create_indexes_for_unique_constraints(list_uq_idx, 'site_statistics_snapshots'              ,'sites')
    create_indexes_for_unique_constraints(list_uq_idx, 'site_compliance_records'                ,'sites')


    create_indexes_for_unique_constraints(list_uq_idx               , 'site_conditions'                     ,'sites')
    create_index_if_not_exists('idx_site_conditions_normalized_name', 'site_conditions', ['normalized_name'],'sites')

    create_indexes_for_unique_constraints(list_uq_idx               , 'site_sponsors'                       ,'sites')
    create_index_if_not_exists('idx_site_sponsors_normalized_name'  , 'site_sponsors', ['normalized_name']  ,'sites')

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


    # --------------------------------------------
    # Indexes for Kitsa Schema (Curation Tables)
    # --------------------------------------------

    create_indexes_for_unique_constraints(list_uq_idx, 'site_curation_master'           , 'kitsa')
    create_index_if_not_exists('idx_site_curation_master_action_type', 'site_curation_master', ['action_type'], 'kitsa')
    create_index_if_not_exists('idx_site_curation_master_current_site_id', 'site_curation_master', ['current_site_id'], 'kitsa')
    create_lower_index_if_not_exists('idx_site_curation_master_ctgov_name', 'site_curation_master', 'ctgov_name', 'kitsa')
    create_lower_index_if_not_exists('idx_site_curation_master_ctgov_city', 'site_curation_master', 'ctgov_city', 'kitsa')
    create_lower_index_if_not_exists('idx_site_curation_master_ctgov_state', 'site_curation_master', 'ctgov_state', 'kitsa')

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


def downgrade() -> None:
    """Downgrade schema."""
    pass
