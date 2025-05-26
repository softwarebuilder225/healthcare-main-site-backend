"""CTGov Clone

Revision ID: 61c1461fdee7
Revises: 13616dc93e75
Create Date: 2025-03-16 19:48:28.341012

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '61c1461fdee7'
down_revision: Union[str, None] = '13616dc93e75'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade():
    # Create schema if it doesn't exist
    op.execute('CREATE SCHEMA IF NOT EXISTS ctgov')
    
    # Create the studies table first as it's referenced by other tables
    op.create_table(
        'studies',
        sa.Column('nct_id', sa.String()),
        sa.Column('nlm_download_date_description', sa.String()),
        sa.Column('study_first_submitted_date', sa.Date()),
        sa.Column('results_first_submitted_date', sa.Date()),
        sa.Column('disposition_first_submitted_date', sa.Date()),
        sa.Column('last_update_submitted_date', sa.Date()),
        sa.Column('study_first_submitted_qc_date', sa.Date()),
        sa.Column('study_first_posted_date', sa.Date()),
        sa.Column('study_first_posted_date_type', sa.String()),
        sa.Column('results_first_submitted_qc_date', sa.Date()),
        sa.Column('results_first_posted_date', sa.Date()),
        sa.Column('results_first_posted_date_type', sa.String()),
        sa.Column('disposition_first_submitted_qc_date', sa.Date()),
        sa.Column('disposition_first_posted_date', sa.Date()),
        sa.Column('disposition_first_posted_date_type', sa.String()),
        sa.Column('last_update_submitted_qc_date', sa.Date()),
        sa.Column('last_update_posted_date', sa.Date()),
        sa.Column('last_update_posted_date_type', sa.String()),
        sa.Column('start_month_year', sa.String()),
        sa.Column('start_date_type', sa.String()),
        sa.Column('start_date', sa.Date()),
        sa.Column('verification_month_year', sa.String()),
        sa.Column('verification_date', sa.Date()),
        sa.Column('completion_month_year', sa.String()),
        sa.Column('completion_date_type', sa.String()),
        sa.Column('completion_date', sa.Date()),
        sa.Column('primary_completion_month_year', sa.String()),
        sa.Column('primary_completion_date_type', sa.String()),
        sa.Column('primary_completion_date', sa.Date()),
        sa.Column('target_duration', sa.String()),
        sa.Column('study_type', sa.String()),
        sa.Column('acronym', sa.String()),
        sa.Column('baseline_population', sa.Text()),
        sa.Column('brief_title', sa.Text()),
        sa.Column('official_title', sa.Text()),
        sa.Column('overall_status', sa.String()),
        sa.Column('last_known_status', sa.String()),
        sa.Column('phase', sa.String()),
        sa.Column('enrollment', sa.Integer()),
        sa.Column('enrollment_type', sa.String()),
        sa.Column('source', sa.String()),
        sa.Column('limitations_and_caveats', sa.String()),
        sa.Column('number_of_arms', sa.Integer()),
        sa.Column('number_of_groups', sa.Integer()),
        sa.Column('why_stopped', sa.String()),
        sa.Column('has_expanded_access', sa.Boolean()),
        sa.Column('expanded_access_type_individual', sa.Boolean()),
        sa.Column('expanded_access_type_intermediate', sa.Boolean()),
        sa.Column('expanded_access_type_treatment', sa.Boolean()),
        sa.Column('has_dmc', sa.Boolean()),
        sa.Column('is_fda_regulated_drug', sa.Boolean()),
        sa.Column('is_fda_regulated_device', sa.Boolean()),
        sa.Column('is_unapproved_device', sa.Boolean()),
        sa.Column('is_ppsd', sa.Boolean()),
        sa.Column('is_us_export', sa.Boolean()),
        sa.Column('biospec_retention', sa.String()),
        sa.Column('biospec_description', sa.Text()),
        sa.Column('ipd_time_frame', sa.String()),
        sa.Column('ipd_access_criteria', sa.String()),
        sa.Column('ipd_url', sa.String()),
        sa.Column('plan_to_share_ipd', sa.String()),
        sa.Column('plan_to_share_ipd_description', sa.String()),
        sa.Column('created_at', sa.DateTime(), nullable=False),
        sa.Column('updated_at', sa.DateTime(), nullable=False),
        sa.Column('source_class', sa.String()),
        sa.Column('delayed_posting', sa.Boolean()),
        sa.Column('expanded_access_nctid', sa.String()),
        sa.Column('expanded_access_status_for_nctid', sa.String()),
        sa.Column('fdaaa801_violation', sa.Boolean()),
        sa.Column('baseline_type_units_analyzed', sa.String()),
        sa.Column('patient_registry', sa.Boolean()),
        sa.PrimaryKeyConstraint('nct_id'),
        schema='ctgov'
    )
    
    # Create facilities table early as it's referenced by other tables
    op.create_table(
        'facilities',
        sa.Column('id', sa.Integer(), autoincrement=False),
        sa.Column('nct_id', sa.String()),
        sa.Column('status', sa.String()),
        sa.Column('name', sa.String()),
        sa.Column('city', sa.String()),
        sa.Column('state', sa.String()),
        sa.Column('zip', sa.String()),
        sa.Column('country', sa.String()),
        sa.Column('latitude', sa.Numeric(10, 6)),
        sa.Column('longitude', sa.Numeric(10, 6)),
        sa.PrimaryKeyConstraint('id'),
        sa.ForeignKeyConstraint(['nct_id'], ['ctgov.studies.nct_id']),
        schema='ctgov'
    )
    
    # Create design_groups table early as it's referenced by other tables
    op.create_table(
        'design_groups',
        sa.Column('id', sa.Integer(), autoincrement=False),
        sa.Column('nct_id', sa.String()),
        sa.Column('group_type', sa.String()),
        sa.Column('title', sa.String()),
        sa.Column('description', sa.Text()),
        sa.PrimaryKeyConstraint('id'),
        sa.ForeignKeyConstraint(['nct_id'], ['ctgov.studies.nct_id']),
        schema='ctgov'
    )
    
    # Create interventions table early as it's referenced by other tables
    op.create_table(
        'interventions',
        sa.Column('id', sa.Integer(), autoincrement=False),
        sa.Column('nct_id', sa.String()),
        sa.Column('intervention_type', sa.String()),
        sa.Column('name', sa.String()),
        sa.Column('description', sa.Text()),
        sa.PrimaryKeyConstraint('id'),
        sa.ForeignKeyConstraint(['nct_id'], ['ctgov.studies.nct_id']),
        schema='ctgov'
    )
    
    # Create remaining tables
    op.create_table(
        'id_information',
        sa.Column('id', sa.Integer(), autoincrement=False),
        sa.Column('nct_id', sa.String()),
        sa.Column('id_source', sa.String()),
        sa.Column('id_value', sa.String()),
        sa.Column('id_type', sa.String()),
        sa.Column('id_type_description', sa.String()),
        sa.Column('id_link', sa.String()),
        sa.PrimaryKeyConstraint('id'),
        sa.ForeignKeyConstraint(['nct_id'], ['ctgov.studies.nct_id']),
        schema='ctgov'
    )
    
    op.create_table(
        'keywords',
        sa.Column('id', sa.Integer(), autoincrement=False),
        sa.Column('nct_id', sa.String()),
        sa.Column('name', sa.String()),
        sa.Column('downcase_name', sa.String()),
        sa.PrimaryKeyConstraint('id'),
        sa.ForeignKeyConstraint(['nct_id'], ['ctgov.studies.nct_id']),
        schema='ctgov'
    )
    
    op.create_table(
        'facility_contacts',
        sa.Column('id', sa.Integer(), autoincrement=False),
        sa.Column('nct_id', sa.String()),
        sa.Column('facility_id', sa.Integer()),
        sa.Column('contact_type', sa.String()),
        sa.Column('name', sa.String()),
        sa.Column('email', sa.String()),
        sa.Column('phone', sa.String()),
        sa.Column('phone_extension', sa.String()),
        sa.PrimaryKeyConstraint('id'),
        sa.ForeignKeyConstraint(['nct_id'], ['ctgov.studies.nct_id']),
        sa.ForeignKeyConstraint(['facility_id'], ['ctgov.facilities.id']),
        schema='ctgov'
    )
    
    op.create_table(
        'eligibilities',
        sa.Column('id', sa.Integer(), autoincrement=False),
        sa.Column('nct_id', sa.String()),
        sa.Column('sampling_method', sa.String()),
        sa.Column('gender', sa.String()),
        sa.Column('minimum_age', sa.String()),
        sa.Column('maximum_age', sa.String()),
        sa.Column('healthy_volunteers', sa.Boolean()),
        sa.Column('population', sa.Text()),
        sa.Column('criteria', sa.Text()),
        sa.Column('gender_description', sa.Text()),
        sa.Column('gender_based', sa.Boolean()),
        sa.Column('adult', sa.Boolean()),
        sa.Column('child', sa.Boolean()),
        sa.Column('older_adult', sa.Boolean()),
        sa.PrimaryKeyConstraint('id'),
        sa.ForeignKeyConstraint(['nct_id'], ['ctgov.studies.nct_id']),
        schema='ctgov'
    )
    
    op.create_table(
        'design_outcomes',
        sa.Column('id', sa.Integer(), autoincrement=False),
        sa.Column('nct_id', sa.String()),
        sa.Column('outcome_type', sa.String()),
        sa.Column('measure', sa.Text()),
        sa.Column('time_frame', sa.Text()),
        sa.Column('population', sa.String()),
        sa.Column('description', sa.Text()),
        sa.PrimaryKeyConstraint('id'),
        sa.ForeignKeyConstraint(['nct_id'], ['ctgov.studies.nct_id']),
        schema='ctgov'
    )
    
    op.create_table(
        'brief_summaries',
        sa.Column('id', sa.Integer(), autoincrement=False),
        sa.Column('nct_id', sa.String()),
        sa.Column('description', sa.Text()),
        sa.PrimaryKeyConstraint('id'),
        sa.ForeignKeyConstraint(['nct_id'], ['ctgov.studies.nct_id']),
        schema='ctgov'
    )
    
    op.create_table(
        'browse_conditions',
        sa.Column('id', sa.Integer(), autoincrement=False),
        sa.Column('nct_id', sa.String()),
        sa.Column('mesh_term', sa.String()),
        sa.Column('downcase_mesh_term', sa.String()),
        sa.Column('mesh_type', sa.String()),
        sa.PrimaryKeyConstraint('id'),
        sa.ForeignKeyConstraint(['nct_id'], ['ctgov.studies.nct_id']),
        schema='ctgov'
    )
    
    op.create_table(
        'sponsors',
        sa.Column('id', sa.Integer(), autoincrement=False),
        sa.Column('nct_id', sa.String()),
        sa.Column('agency_class', sa.String()),
        sa.Column('lead_or_collaborator', sa.String()),
        sa.Column('name', sa.String()),
        sa.PrimaryKeyConstraint('id'),
        sa.ForeignKeyConstraint(['nct_id'], ['ctgov.studies.nct_id']),
        schema='ctgov'
    )
    
    op.create_table(
        'central_contacts',
        sa.Column('id', sa.Integer(), autoincrement=False),
        sa.Column('nct_id', sa.String()),
        sa.Column('contact_type', sa.String()),
        sa.Column('name', sa.String()),
        sa.Column('phone', sa.String()),
        sa.Column('email', sa.String()),
        sa.Column('phone_extension', sa.String()),
        sa.Column('role', sa.String()),
        sa.PrimaryKeyConstraint('id'),
        sa.ForeignKeyConstraint(['nct_id'], ['ctgov.studies.nct_id']),
        schema='ctgov'
    )
    
    op.create_table(
        'browse_interventions',
        sa.Column('id', sa.Integer(), autoincrement=False),
        sa.Column('nct_id', sa.String()),
        sa.Column('mesh_term', sa.String()),
        sa.Column('downcase_mesh_term', sa.String()),
        sa.Column('mesh_type', sa.String()),
        sa.PrimaryKeyConstraint('id'),
        sa.ForeignKeyConstraint(['nct_id'], ['ctgov.studies.nct_id']),
        schema='ctgov'
    )
    
    op.create_table(
        'conditions',
        sa.Column('id', sa.Integer(), autoincrement=False),
        sa.Column('nct_id', sa.String()),
        sa.Column('name', sa.String()),
        sa.Column('downcase_name', sa.String()),
        sa.PrimaryKeyConstraint('id'),
        sa.ForeignKeyConstraint(['nct_id'], ['ctgov.studies.nct_id']),
        schema='ctgov'
    )
    
    op.create_table(
        'design_group_interventions',
        sa.Column('id', sa.Integer(), autoincrement=False),
        sa.Column('nct_id', sa.String()),
        sa.Column('design_group_id', sa.Integer()),
        sa.Column('intervention_id', sa.Integer()),
        sa.PrimaryKeyConstraint('id'),
        sa.ForeignKeyConstraint(['nct_id'], ['ctgov.studies.nct_id']),
        sa.ForeignKeyConstraint(['design_group_id'], ['ctgov.design_groups.id']),
        sa.ForeignKeyConstraint(['intervention_id'], ['ctgov.interventions.id']),
        schema='ctgov'
    )
    
    op.create_table(
        'facility_investigators',
        sa.Column('id', sa.Integer(), autoincrement=False),
        sa.Column('nct_id', sa.String()),
        sa.Column('facility_id', sa.Integer()),
        sa.Column('role', sa.String()),
        sa.Column('name', sa.String()),
        sa.PrimaryKeyConstraint('id'),
        sa.ForeignKeyConstraint(['nct_id'], ['ctgov.studies.nct_id']),
        sa.ForeignKeyConstraint(['facility_id'], ['ctgov.facilities.id']),
        schema='ctgov'
    )
    
    op.create_table(
        'designs',
        sa.Column('id', sa.Integer(), autoincrement=False),
        sa.Column('nct_id', sa.String()),
        sa.Column('allocation', sa.String()),
        sa.Column('intervention_model', sa.String()),
        sa.Column('observational_model', sa.String()),
        sa.Column('primary_purpose', sa.String()),
        sa.Column('time_perspective', sa.String()),
        sa.Column('masking', sa.String()),
        sa.Column('masking_description', sa.Text()),
        sa.Column('intervention_model_description', sa.Text()),
        sa.Column('subject_masked', sa.Boolean()),
        sa.Column('caregiver_masked', sa.Boolean()),
        sa.Column('investigator_masked', sa.Boolean()),
        sa.Column('outcomes_assessor_masked', sa.Boolean()),
        sa.PrimaryKeyConstraint('id'),
        sa.ForeignKeyConstraint(['nct_id'], ['ctgov.studies.nct_id']),
        schema='ctgov'
    )
    
    # Add unique constraints
    op.create_unique_constraint('uq_studies_nct_id', 'studies', ['nct_id'], schema='ctgov')
    op.create_unique_constraint('uq_eligibilities_nct_id', 'eligibilities', ['nct_id'], schema='ctgov')
    op.create_unique_constraint('uq_brief_summaries_nct_id', 'brief_summaries', ['nct_id'], schema='ctgov')
    op.create_unique_constraint('uq_designs_nct_id', 'designs', ['nct_id'], schema='ctgov')
    
    # Create indexes to match the original database
    # Studies table indexes
    op.create_index('index_studies_on_disposition_first_submitted_date', 'studies', ['disposition_first_submitted_date'], unique=False, schema='ctgov')
    op.create_index('index_studies_on_enrollment_type', 'studies', ['enrollment_type'], unique=False, schema='ctgov')
    op.create_index('index_studies_on_last_known_status', 'studies', ['last_known_status'], unique=False, schema='ctgov')
    op.create_index('index_studies_on_last_update_submitted_date', 'studies', ['last_update_submitted_date'], unique=False, schema='ctgov')
    op.create_index('index_studies_on_last_update_submitted_qc_date', 'studies', ['last_update_submitted_qc_date'], unique=False, schema='ctgov')
    op.create_index('index_studies_on_nct_id', 'studies', ['nct_id'], unique=True, schema='ctgov')
    op.create_index('index_studies_on_overall_status', 'studies', ['overall_status'], unique=False, schema='ctgov')
    op.create_index('index_studies_on_phase', 'studies', ['phase'], unique=False, schema='ctgov')
    op.create_index('index_studies_on_primary_completion_date_type', 'studies', ['primary_completion_date_type'], unique=False, schema='ctgov')
    op.create_index('index_studies_on_results_first_submitted_date', 'studies', ['results_first_submitted_date'], unique=False, schema='ctgov')
    op.create_index('index_studies_on_results_first_submitted_qc_date', 'studies', ['results_first_submitted_qc_date'], unique=False, schema='ctgov')
    op.create_index('index_studies_on_source', 'studies', ['source'], unique=False, schema='ctgov')
    op.create_index('index_studies_on_study_first_submitted_date', 'studies', ['study_first_submitted_date'], unique=False, schema='ctgov')
    op.create_index('index_studies_on_study_first_submitted_qc_date', 'studies', ['study_first_submitted_qc_date'], unique=False, schema='ctgov')
    op.create_index('index_studies_on_study_type', 'studies', ['study_type'], unique=False, schema='ctgov')
    
    # Id information indexes
    op.create_index('index_id_information_on_id_type', 'id_information', ['id_type'], unique=False, schema='ctgov')
    op.create_index('index_id_information_on_nct_id', 'id_information', ['nct_id'], unique=False, schema='ctgov')
    
    # Interventions indexes
    op.create_index('index_interventions_on_intervention_type', 'interventions', ['intervention_type'], unique=False, schema='ctgov')
    op.create_index('index_interventions_on_nct_id', 'interventions', ['nct_id'], unique=False, schema='ctgov')
    
    # Keywords indexes
    op.create_index('index_keywords_on_downcase_name', 'keywords', ['downcase_name'], unique=False, schema='ctgov')
    op.create_index('index_keywords_on_name', 'keywords', ['name'], unique=False, schema='ctgov')
    op.create_index('index_keywords_on_nct_id', 'keywords', ['nct_id'], unique=False, schema='ctgov')
    
    # Facility contacts indexes
    op.create_index('index_facility_contacts_on_contact_type', 'facility_contacts', ['contact_type'], unique=False, schema='ctgov')
    op.create_index('index_facility_contacts_on_nct_id', 'facility_contacts', ['nct_id'], unique=False, schema='ctgov')
    
    # Eligibilities indexes
    op.create_index('index_eligibilities_on_gender', 'eligibilities', ['gender'], unique=False, schema='ctgov')
    op.create_index('index_eligibilities_on_healthy_volunteers', 'eligibilities', ['healthy_volunteers'], unique=False, schema='ctgov')
    op.create_index('index_eligibilities_on_maximum_age', 'eligibilities', ['maximum_age'], unique=False, schema='ctgov')
    op.create_index('index_eligibilities_on_minimum_age', 'eligibilities', ['minimum_age'], unique=False, schema='ctgov')
    op.create_index('index_eligibilities_on_nct_id', 'eligibilities', ['nct_id'], unique=True, schema='ctgov')
    
    # Design outcomes indexes
    op.create_index('index_design_outcomes_on_measure', 'design_outcomes', ['measure'], unique=False, schema='ctgov')
    op.create_index('index_design_outcomes_on_nct_id', 'design_outcomes', ['nct_id'], unique=False, schema='ctgov')
    op.create_index('index_design_outcomes_on_outcome_type', 'design_outcomes', ['outcome_type'], unique=False, schema='ctgov')
    
    # Brief summaries indexes
    op.create_index('index_brief_summaries_on_nct_id', 'brief_summaries', ['nct_id'], unique=True, schema='ctgov')
    
    # Browse conditions indexes
    op.create_index('index_browse_conditions_on_downcase_mesh_term', 'browse_conditions', ['downcase_mesh_term'], unique=False, schema='ctgov')
    op.create_index('index_browse_conditions_on_mesh_term', 'browse_conditions', ['mesh_term'], unique=False, schema='ctgov')
    op.create_index('index_browse_conditions_on_nct_id', 'browse_conditions', ['nct_id'], unique=False, schema='ctgov')
    
    # Sponsors indexes
    op.create_index('index_sponsors_on_agency_class', 'sponsors', ['agency_class'], unique=False, schema='ctgov')
    op.create_index('index_sponsors_on_name', 'sponsors', ['name'], unique=False, schema='ctgov')
    op.create_index('index_sponsors_on_nct_id', 'sponsors', ['nct_id'], unique=False, schema='ctgov')
    
    # Central contacts indexes
    op.create_index('index_central_contacts_on_contact_type', 'central_contacts', ['contact_type'], unique=False, schema='ctgov')
    op.create_index('index_central_contacts_on_nct_id', 'central_contacts', ['nct_id'], unique=False, schema='ctgov')
    
    # Browse interventions indexes
    op.create_index('index_browse_interventions_on_downcase_mesh_term', 'browse_interventions', ['downcase_mesh_term'], unique=False, schema='ctgov')
    op.create_index('index_browse_interventions_on_mesh_term', 'browse_interventions', ['mesh_term'], unique=False, schema='ctgov')
    op.create_index('index_browse_interventions_on_nct_id', 'browse_interventions', ['nct_id'], unique=False, schema='ctgov')
    
    # Conditions indexes
    op.create_index('index_conditions_on_downcase_name', 'conditions', ['downcase_name'], unique=False, schema='ctgov')
    op.create_index('index_conditions_on_name', 'conditions', ['name'], unique=False, schema='ctgov')
    op.create_index('index_conditions_on_nct_id', 'conditions', ['nct_id'], unique=False, schema='ctgov')
    
    # Design group interventions indexes
    op.create_index('index_design_group_interventions_on_design_group_id', 'design_group_interventions', ['design_group_id'], unique=False, schema='ctgov')
    op.create_index('index_design_group_interventions_on_intervention_id', 'design_group_interventions', ['intervention_id'], unique=False, schema='ctgov')
    op.create_index('index_design_group_interventions_on_nct_id', 'design_group_interventions', ['nct_id'], unique=False, schema='ctgov')
    
    # Facility investigators indexes
    op.create_index('index_facility_investigators_on_nct_id', 'facility_investigators', ['nct_id'], unique=False, schema='ctgov')
    
    # Designs indexes
    op.create_index('index_designs_on_caregiver_masked', 'designs', ['caregiver_masked'], unique=False, schema='ctgov')
    op.create_index('index_designs_on_investigator_masked', 'designs', ['investigator_masked'], unique=False, schema='ctgov')
    op.create_index('index_designs_on_masking', 'designs', ['masking'], unique=False, schema='ctgov')
    op.create_index('index_designs_on_nct_id', 'designs', ['nct_id'], unique=True, schema='ctgov')
    op.create_index('index_designs_on_outcomes_assessor_masked', 'designs', ['outcomes_assessor_masked'], unique=False, schema='ctgov')
    op.create_index('index_designs_on_subject_masked', 'designs', ['subject_masked'], unique=False, schema='ctgov')
    
    # Facilities indexes
    op.create_index('index_facilities_on_city', 'facilities', ['city'], unique=False, schema='ctgov')
    op.create_index('index_facilities_on_country', 'facilities', ['country'], unique=False, schema='ctgov')
    op.create_index('index_facilities_on_name', 'facilities', ['name'], unique=False, schema='ctgov')
    op.create_index('index_facilities_on_nct_id', 'facilities', ['nct_id'], unique=False, schema='ctgov')
    op.create_index('index_facilities_on_state', 'facilities', ['state'], unique=False, schema='ctgov')
    op.create_index('index_facilities_on_status', 'facilities', ['status'], unique=False, schema='ctgov')
    
    # Design groups indexes
    op.create_index('index_design_groups_on_group_type', 'design_groups', ['group_type'], unique=False, schema='ctgov')
    op.create_index('index_design_groups_on_nct_id', 'design_groups', ['nct_id'], unique=False, schema='ctgov')


def downgrade():
    # Drop all indexes first
    # Design groups indexes
    op.drop_index('index_design_groups_on_nct_id', table_name='design_groups', schema='ctgov')
    op.drop_index('index_design_groups_on_group_type', table_name='design_groups', schema='ctgov')
    
    # Facilities indexes
    op.drop_index('index_facilities_on_status', table_name='facilities', schema='ctgov')
    op.drop_index('index_facilities_on_state', table_name='facilities', schema='ctgov')
    op.drop_index('index_facilities_on_nct_id', table_name='facilities', schema='ctgov')
    op.drop_index('index_facilities_on_name', table_name='facilities', schema='ctgov')
    op.drop_index('index_facilities_on_country', table_name='facilities', schema='ctgov')
    op.drop_index('index_facilities_on_city', table_name='facilities', schema='ctgov')
    
    # Designs indexes
    op.drop_index('index_designs_on_subject_masked', table_name='designs', schema='ctgov')
    op.drop_index('index_designs_on_outcomes_assessor_masked', table_name='designs', schema='ctgov')
    op.drop_index('index_designs_on_nct_id', table_name='designs', schema='ctgov')
    op.drop_index('index_designs_on_masking', table_name='designs', schema='ctgov')
    op.drop_index('index_designs_on_investigator_masked', table_name='designs', schema='ctgov')
    op.drop_index('index_designs_on_caregiver_masked', table_name='designs', schema='ctgov')
    
    # Facility investigators indexes
    op.drop_index('index_facility_investigators_on_nct_id', table_name='facility_investigators', schema='ctgov')
    
    # Design group interventions indexes
    op.drop_index('index_design_group_interventions_on_nct_id', table_name='design_group_interventions', schema='ctgov')
    op.drop_index('index_design_group_interventions_on_intervention_id', table_name='design_group_interventions', schema='ctgov')
    op.drop_index('index_design_group_interventions_on_design_group_id', table_name='design_group_interventions', schema='ctgov')
    
    # Conditions indexes
    op.drop_index('index_conditions_on_nct_id', table_name='conditions', schema='ctgov')
    op.drop_index('index_conditions_on_name', table_name='conditions', schema='ctgov')
    op.drop_index('index_conditions_on_downcase_name', table_name='conditions', schema='ctgov')
    
    # Browse interventions indexes
    op.drop_index('index_browse_interventions_on_nct_id', table_name='browse_interventions', schema='ctgov')
    op.drop_index('index_browse_interventions_on_mesh_term', table_name='browse_interventions', schema='ctgov')
    op.drop_index('index_browse_interventions_on_downcase_mesh_term', table_name='browse_interventions', schema='ctgov')
    
    # Central contacts indexes
    op.drop_index('index_central_contacts_on_nct_id', table_name='central_contacts', schema='ctgov')
    op.drop_index('index_central_contacts_on_contact_type', table_name='central_contacts', schema='ctgov')
    
    # Sponsors indexes
    op.drop_index('index_sponsors_on_nct_id', table_name='sponsors', schema='ctgov')
    op.drop_index('index_sponsors_on_name', table_name='sponsors', schema='ctgov')
    op.drop_index('index_sponsors_on_agency_class', table_name='sponsors', schema='ctgov')
    
    # Browse conditions indexes
    op.drop_index('index_browse_conditions_on_nct_id', table_name='browse_conditions', schema='ctgov')
    op.drop_index('index_browse_conditions_on_mesh_term', table_name='browse_conditions', schema='ctgov')
    op.drop_index('index_browse_conditions_on_downcase_mesh_term', table_name='browse_conditions', schema='ctgov')
    
    # Brief summaries indexes
    op.drop_index('index_brief_summaries_on_nct_id', table_name='brief_summaries', schema='ctgov')
    
    # Design outcomes indexes
    op.drop_index('index_design_outcomes_on_outcome_type', table_name='design_outcomes', schema='ctgov')
    op.drop_index('index_design_outcomes_on_nct_id', table_name='design_outcomes', schema='ctgov')
    op.drop_index('index_design_outcomes_on_measure', table_name='design_outcomes', schema='ctgov')
    
    # Eligibilities indexes
    op.drop_index('index_eligibilities_on_nct_id', table_name='eligibilities', schema='ctgov')
    op.drop_index('index_eligibilities_on_minimum_age', table_name='eligibilities', schema='ctgov')
    op.drop_index('index_eligibilities_on_maximum_age', table_name='eligibilities', schema='ctgov')
    op.drop_index('index_eligibilities_on_healthy_volunteers', table_name='eligibilities', schema='ctgov')
    op.drop_index('index_eligibilities_on_gender', table_name='eligibilities', schema='ctgov')
    
    # Facility contacts indexes
    op.drop_index('index_facility_contacts_on_nct_id', table_name='facility_contacts', schema='ctgov')
    op.drop_index('index_facility_contacts_on_contact_type', table_name='facility_contacts', schema='ctgov')
    
    # Keywords indexes
    op.drop_index('index_keywords_on_nct_id', table_name='keywords', schema='ctgov')
    op.drop_index('index_keywords_on_name', table_name='keywords', schema='ctgov')
    op.drop_index('index_keywords_on_downcase_name', table_name='keywords', schema='ctgov')
    
    # Interventions indexes
    op.drop_index('index_interventions_on_nct_id', table_name='interventions', schema='ctgov')
    op.drop_index('index_interventions_on_intervention_type', table_name='interventions', schema='ctgov')
    
    # Id information indexes
    op.drop_index('index_id_information_on_nct_id', table_name='id_information', schema='ctgov')
    op.drop_index('index_id_information_on_id_type', table_name='id_information', schema='ctgov')
    
    # Studies indexes
    op.drop_index('index_studies_on_study_type', table_name='studies', schema='ctgov')
    op.drop_index('index_studies_on_study_first_submitted_qc_date', table_name='studies', schema='ctgov')
    op.drop_index('index_studies_on_study_first_submitted_date', table_name='studies', schema='ctgov')
    op.drop_index('index_studies_on_source', table_name='studies', schema='ctgov')
    op.drop_index('index_studies_on_results_first_submitted_qc_date', table_name='studies', schema='ctgov')
    op.drop_index('index_studies_on_results_first_submitted_date', table_name='studies', schema='ctgov')
    op.drop_index('index_studies_on_primary_completion_date_type', table_name='studies', schema='ctgov')
    op.drop_index('index_studies_on_phase', table_name='studies', schema='ctgov')
    op.drop_index('index_studies_on_overall_status', table_name='studies', schema='ctgov')
    op.drop_index('index_studies_on_nct_id', table_name='studies', schema='ctgov')
    op.drop_index('index_studies_on_last_update_submitted_qc_date', table_name='studies', schema='ctgov')
    op.drop_index('index_studies_on_last_update_submitted_date', table_name='studies', schema='ctgov')
    op.drop_index('index_studies_on_last_known_status', table_name='studies', schema='ctgov')
    op.drop_index('index_studies_on_enrollment_type', table_name='studies', schema='ctgov')
    op.drop_index('index_studies_on_disposition_first_submitted_date', table_name='studies', schema='ctgov')
    
    # Drop unique constraints
    op.drop_constraint('uq_designs_nct_id', 'designs', schema='ctgov', type_='unique')
    op.drop_constraint('uq_brief_summaries_nct_id', 'brief_summaries', schema='ctgov', type_='unique')
    op.drop_constraint('uq_eligibilities_nct_id', 'eligibilities', schema='ctgov', type_='unique')
    op.drop_constraint('uq_studies_nct_id', 'studies', schema='ctgov', type_='unique')
    
    # Drop tables in reverse order of creation to respect foreign key constraints
    op.drop_table('designs', schema='ctgov')
    op.drop_table('facility_investigators', schema='ctgov')
    op.drop_table('design_group_interventions', schema='ctgov')
    op.drop_table('conditions', schema='ctgov')
    op.drop_table('browse_interventions', schema='ctgov')
    op.drop_table('central_contacts', schema='ctgov')
    op.drop_table('sponsors', schema='ctgov')
    op.drop_table('browse_conditions', schema='ctgov')
    op.drop_table('brief_summaries', schema='ctgov')
    op.drop_table('design_outcomes', schema='ctgov')
    op.drop_table('eligibilities', schema='ctgov')
    op.drop_table('facility_contacts', schema='ctgov')
    op.drop_table('keywords', schema='ctgov')
    op.drop_table('id_information', schema='ctgov')
    op.drop_table('design_groups', schema='ctgov')
    op.drop_table('interventions', schema='ctgov')
    op.drop_table('facilities', schema='ctgov')
    op.drop_table('studies', schema='ctgov')