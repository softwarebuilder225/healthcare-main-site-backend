"""CTGov Clone

Revision ID: 61c1461fdee7
Revises: 13616dc93e75
Create Date: 2025-03-16 19:48:28.341012

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql
from common.utils.utils_alembic import create_table_safely, create_index_if_not_exists


# revision identifiers, used by Alembic.
revision: str = '61c1461fdee7'
down_revision: Union[str, None] = '13616dc93e75'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
        
    # Create the studies table first as it's referenced by other tables
    create_table_safely('studies',
    [
        sa.Column('nct_id', sa.String(255), nullable=False),
        sa.Column('nlm_download_date_description', sa.String(255), nullable=True),
        sa.Column('study_first_submitted_date', sa.Date(), nullable=True),
        sa.Column('results_first_submitted_date', sa.Date(), nullable=True),
        sa.Column('disposition_first_submitted_date', sa.Date(), nullable=True),
        sa.Column('last_update_submitted_date', sa.Date(), nullable=True),
        sa.Column('study_first_submitted_qc_date', sa.Date(), nullable=True),
        sa.Column('study_first_posted_date', sa.Date(), nullable=True),
        sa.Column('study_first_posted_date_type', sa.String(100), nullable=True),
        sa.Column('results_first_submitted_qc_date', sa.Date(), nullable=True),
        sa.Column('results_first_posted_date', sa.Date(), nullable=True),
        sa.Column('results_first_posted_date_type', sa.String(100), nullable=True),
        sa.Column('disposition_first_submitted_qc_date', sa.Date(), nullable=True),
        sa.Column('disposition_first_posted_date', sa.Date(), nullable=True),
        sa.Column('disposition_first_posted_date_type', sa.String(100), nullable=True),
        sa.Column('last_update_submitted_qc_date', sa.Date(), nullable=True),
        sa.Column('last_update_posted_date', sa.Date(), nullable=True),
        sa.Column('last_update_posted_date_type', sa.String(100), nullable=True),
        sa.Column('start_month_year', sa.String(50), nullable=True),
        sa.Column('start_date_type', sa.String(100), nullable=True),
        sa.Column('start_date', sa.Date(), nullable=True),
        sa.Column('verification_month_year', sa.String(50), nullable=True),
        sa.Column('verification_date', sa.Date(), nullable=True),
        sa.Column('completion_month_year', sa.String(50), nullable=True),
        sa.Column('completion_date_type', sa.String(100), nullable=True),
        sa.Column('completion_date', sa.Date(), nullable=True),
        sa.Column('primary_completion_month_year', sa.String(50), nullable=True),
        sa.Column('primary_completion_date_type', sa.String(100), nullable=True),
        sa.Column('primary_completion_date', sa.Date(), nullable=True),
        sa.Column('target_duration', sa.String(255), nullable=True),
        sa.Column('study_type', sa.String(100), nullable=True),
        sa.Column('acronym', sa.String(255), nullable=True),
        sa.Column('baseline_population', sa.Text(), nullable=True),
        sa.Column('brief_title', sa.Text(), nullable=True),
        sa.Column('official_title', sa.Text(), nullable=True),
        sa.Column('overall_status', sa.String(100), nullable=True),
        sa.Column('last_known_status', sa.String(100), nullable=True),
        sa.Column('phase', sa.String(100), nullable=True),
        sa.Column('enrollment', sa.Integer(), nullable=True),
        sa.Column('enrollment_type', sa.String(100), nullable=True),
        sa.Column('source', sa.String(255), nullable=True),
        sa.Column('limitations_and_caveats', sa.String(255), nullable=True),
        sa.Column('number_of_arms', sa.Integer(), nullable=True),
        sa.Column('number_of_groups', sa.Integer(), nullable=True),
        sa.Column('why_stopped', sa.String(255), nullable=True),
        sa.Column('has_expanded_access', sa.Boolean(), nullable=True),
        sa.Column('expanded_access_type_individual', sa.Boolean(), nullable=True),
        sa.Column('expanded_access_type_intermediate', sa.Boolean(), nullable=True),
        sa.Column('expanded_access_type_treatment', sa.Boolean(), nullable=True),
        sa.Column('has_dmc', sa.Boolean(), nullable=True),
        sa.Column('is_fda_regulated_drug', sa.Boolean(), nullable=True),
        sa.Column('is_fda_regulated_device', sa.Boolean(), nullable=True),
        sa.Column('is_unapproved_device', sa.Boolean(), nullable=True),
        sa.Column('is_ppsd', sa.Boolean(), nullable=True),
        sa.Column('is_us_export', sa.Boolean(), nullable=True),
        sa.Column('biospec_retention', sa.String(255), nullable=True),
        sa.Column('biospec_description', sa.Text(), nullable=True),
        sa.Column('ipd_time_frame', sa.String(255), nullable=True),
        sa.Column('ipd_access_criteria', sa.String(255), nullable=True),
        sa.Column('ipd_url', sa.String(255), nullable=True),
        sa.Column('plan_to_share_ipd', sa.String(255), nullable=True),
        sa.Column('plan_to_share_ipd_description', sa.String(255), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('source_class', sa.String(100), nullable=True),
        sa.Column('delayed_posting', sa.Boolean(), nullable=True),
        sa.Column('expanded_access_nctid', sa.String(100), nullable=True),
        sa.Column('expanded_access_status_for_nctid', sa.String(100), nullable=True),
        sa.Column('fdaaa801_violation', sa.Boolean(), nullable=True),
        sa.Column('baseline_type_units_analyzed', sa.String(255), nullable=True),
        sa.Column('patient_registry', sa.Boolean(), nullable=True),
    ],
    [
        sa.PrimaryKeyConstraint('nct_id'),
        sa.UniqueConstraint('nct_id', name='uq_studies_nct_id'),
    ],
        schema='ctgov'
    )
    
    # Create facilities table early as it's referenced by other tables
    create_table_safely('facilities',
    [
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('nct_id', sa.String(255), nullable=False),
        sa.Column('status', sa.String(100), nullable=True),
        sa.Column('name', sa.String(255), nullable=True),
        sa.Column('city', sa.String(100), nullable=True),
        sa.Column('state', sa.String(100), nullable=True),
        sa.Column('zip', sa.String(20), nullable=True),
        sa.Column('country', sa.String(100), nullable=True),
        sa.Column('latitude', sa.Numeric(10, 6), nullable=True),
        sa.Column('longitude', sa.Numeric(10, 6), nullable=True),
    ],
    [
        sa.PrimaryKeyConstraint('id'),
        sa.ForeignKeyConstraint(['nct_id'], ['ctgov.studies.nct_id'], ondelete='CASCADE'),
    ],
        schema='ctgov'
    )
    
    # Create design_groups table early as it's referenced by other tables
    create_table_safely('design_groups',
    [
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('nct_id', sa.String(255), nullable=False),
        sa.Column('group_type', sa.String(100), nullable=True),
        sa.Column('title', sa.String(255), nullable=True),
        sa.Column('description', sa.Text(), nullable=True),
    ],
    [
        sa.PrimaryKeyConstraint('id'),
        sa.ForeignKeyConstraint(['nct_id'], ['ctgov.studies.nct_id'], ondelete='CASCADE'),
    ],
        schema='ctgov'
    )
    
    # Create interventions table early as it's referenced by other tables
    create_table_safely('interventions',
    [
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('nct_id', sa.String(255), nullable=False),
        sa.Column('intervention_type', sa.String(100), nullable=True),
        sa.Column('name', sa.String(255), nullable=True),
        sa.Column('description', sa.Text(), nullable=True),
    ],
    [
        sa.PrimaryKeyConstraint('id'),
        sa.ForeignKeyConstraint(['nct_id'], ['ctgov.studies.nct_id'], ondelete='CASCADE'),
    ],
        schema='ctgov'
    )
    
    # Create remaining tables
    create_table_safely('id_information',
    [
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('nct_id', sa.String(255), nullable=False),
        sa.Column('id_source', sa.String(255), nullable=True),
        sa.Column('id_value', sa.String(255), nullable=True),
        sa.Column('id_type', sa.String(100), nullable=True),
        sa.Column('id_type_description', sa.String(255), nullable=True),
        sa.Column('id_link', sa.String(500), nullable=True),
    ],
    [
        sa.PrimaryKeyConstraint('id'),
        sa.ForeignKeyConstraint(['nct_id'], ['ctgov.studies.nct_id'], ondelete='CASCADE'),
    ],
        schema='ctgov'
    )
    
    create_table_safely('keywords',
    [
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('nct_id', sa.String(255), nullable=False),
        sa.Column('name', sa.String(255), nullable=True),
        sa.Column('downcase_name', sa.String(255), nullable=True),
    ],
    [
        sa.PrimaryKeyConstraint('id'),
        sa.ForeignKeyConstraint(['nct_id'], ['ctgov.studies.nct_id'], ondelete='CASCADE'),
    ],
        schema='ctgov'
    )
    
    create_table_safely('facility_contacts',
    [
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('nct_id', sa.String(255), nullable=False),
        sa.Column('facility_id', sa.Integer(), nullable=True),
        sa.Column('contact_type', sa.String(100), nullable=True),
        sa.Column('name', sa.String(255), nullable=True),
        sa.Column('email', sa.String(255), nullable=True),
        sa.Column('phone', sa.String(50), nullable=True),
        sa.Column('phone_extension', sa.String(20), nullable=True),
    ],
    [
        sa.PrimaryKeyConstraint('id'),
        sa.ForeignKeyConstraint(['nct_id'], ['ctgov.studies.nct_id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['facility_id'], ['ctgov.facilities.id'], ondelete='CASCADE'),
    ],
        schema='ctgov'
    )
    
    create_table_safely('eligibilities',
    [
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('nct_id', sa.String(255), nullable=False),
        sa.Column('sampling_method', sa.String(100), nullable=True),
        sa.Column('gender', sa.String(50), nullable=True),
        sa.Column('minimum_age', sa.String(50), nullable=True),
        sa.Column('maximum_age', sa.String(50), nullable=True),
        sa.Column('healthy_volunteers', sa.Boolean(), nullable=True),
        sa.Column('population', sa.Text(), nullable=True),
        sa.Column('criteria', sa.Text(), nullable=True),
        sa.Column('gender_description', sa.Text(), nullable=True),
        sa.Column('gender_based', sa.Boolean(), nullable=True),
        sa.Column('adult', sa.Boolean(), nullable=True),
        sa.Column('child', sa.Boolean(), nullable=True),
        sa.Column('older_adult', sa.Boolean(), nullable=True),
    ],
    [
        sa.PrimaryKeyConstraint('id'),
        sa.ForeignKeyConstraint(['nct_id'], ['ctgov.studies.nct_id'], ondelete='CASCADE'),
        sa.UniqueConstraint('nct_id', name='uq_eligibilities_nct_id'),
    ],
        schema='ctgov'
    )
    
    create_table_safely('design_outcomes',
    [
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('nct_id', sa.String(255), nullable=False),
        sa.Column('outcome_type', sa.String(100), nullable=True),
        sa.Column('measure', sa.Text(), nullable=True),
        sa.Column('time_frame', sa.Text(), nullable=True),
        sa.Column('population', sa.String(255), nullable=True),
        sa.Column('description', sa.Text(), nullable=True),
    ],
    [
        sa.PrimaryKeyConstraint('id'),
        sa.ForeignKeyConstraint(['nct_id'], ['ctgov.studies.nct_id'], ondelete='CASCADE'),
    ],
        schema='ctgov'
    )
    
    create_table_safely('brief_summaries',
    [
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('nct_id', sa.String(255), nullable=False),
        sa.Column('description', sa.Text(), nullable=True),
    ],
    [
        sa.PrimaryKeyConstraint('id'),
        sa.ForeignKeyConstraint(['nct_id'], ['ctgov.studies.nct_id'], ondelete='CASCADE'),
        sa.UniqueConstraint('nct_id', name='uq_brief_summaries_nct_id'),
    ],
        schema='ctgov'
    )
    
    create_table_safely('detailed_descriptions',
    [
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('nct_id', sa.String(255), nullable=False),
        sa.Column('description', sa.Text(), nullable=True),
    ],
    [
        sa.PrimaryKeyConstraint('id'),
        sa.ForeignKeyConstraint(['nct_id'], ['ctgov.studies.nct_id'], ondelete='CASCADE'),
        sa.UniqueConstraint('nct_id', name='uq_detailed_descriptions_nct_id'),
    ],
        schema='ctgov'
    )
    
    create_table_safely('browse_conditions',
    [
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('nct_id', sa.String(255), nullable=False),
        sa.Column('mesh_term', sa.String(255), nullable=True),
        sa.Column('downcase_mesh_term', sa.String(255), nullable=True),
        sa.Column('mesh_type', sa.String(100), nullable=True),
    ],
    [
        sa.PrimaryKeyConstraint('id'),
        sa.ForeignKeyConstraint(['nct_id'], ['ctgov.studies.nct_id'], ondelete='CASCADE'),
    ],
        schema='ctgov'
    )
    
    create_table_safely('sponsors',
    [
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('nct_id', sa.String(255), nullable=False),
        sa.Column('agency_class', sa.String(100), nullable=True),
        sa.Column('lead_or_collaborator', sa.String(50), nullable=True),
        sa.Column('name', sa.String(255), nullable=True),
    ],
    [
        sa.PrimaryKeyConstraint('id'),
        sa.ForeignKeyConstraint(['nct_id'], ['ctgov.studies.nct_id'], ondelete='CASCADE'),
    ],
        schema='ctgov'
    )
    
    create_table_safely('central_contacts',
    [
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('nct_id', sa.String(255), nullable=False),
        sa.Column('contact_type', sa.String(100), nullable=True),
        sa.Column('name', sa.String(255), nullable=True),
        sa.Column('phone', sa.String(50), nullable=True),
        sa.Column('email', sa.String(255), nullable=True),
        sa.Column('phone_extension', sa.String(20), nullable=True),
        sa.Column('role', sa.String(100), nullable=True),
    ],
    [
        sa.PrimaryKeyConstraint('id'),
        sa.ForeignKeyConstraint(['nct_id'], ['ctgov.studies.nct_id'], ondelete='CASCADE'),
    ],
        schema='ctgov'
    )
    
    create_table_safely('browse_interventions',
    [
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('nct_id', sa.String(255), nullable=False),
        sa.Column('mesh_term', sa.String(255), nullable=True),
        sa.Column('downcase_mesh_term', sa.String(255), nullable=True),
        sa.Column('mesh_type', sa.String(100), nullable=True),
    ],
    [
        sa.PrimaryKeyConstraint('id'),
        sa.ForeignKeyConstraint(['nct_id'], ['ctgov.studies.nct_id'], ondelete='CASCADE'),
    ],
        schema='ctgov'
    )
    
    create_table_safely('conditions',
    [
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('nct_id', sa.String(255), nullable=False),
        sa.Column('name', sa.String(255), nullable=True),
        sa.Column('downcase_name', sa.String(255), nullable=True),
    ],
    [
        sa.PrimaryKeyConstraint('id'),
        sa.ForeignKeyConstraint(['nct_id'], ['ctgov.studies.nct_id'], ondelete='CASCADE'),
    ],
        schema='ctgov'
    )
    
    create_table_safely('design_group_interventions',
    [
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('nct_id', sa.String(255), nullable=False),
        sa.Column('design_group_id', sa.Integer(), nullable=True),
        sa.Column('intervention_id', sa.Integer(), nullable=True),
    ],
    [
        sa.PrimaryKeyConstraint('id'),
        sa.ForeignKeyConstraint(['nct_id'], ['ctgov.studies.nct_id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['design_group_id'], ['ctgov.design_groups.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['intervention_id'], ['ctgov.interventions.id'], ondelete='CASCADE'),
    ],
        schema='ctgov'
    )
    
    create_table_safely('facility_investigators',
    [
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('nct_id', sa.String(255), nullable=False),
        sa.Column('facility_id', sa.Integer(), nullable=True),
        sa.Column('role', sa.String(100), nullable=True),
        sa.Column('name', sa.String(255), nullable=True),
    ],
    [
        sa.PrimaryKeyConstraint('id'),
        sa.ForeignKeyConstraint(['nct_id'], ['ctgov.studies.nct_id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['facility_id'], ['ctgov.facilities.id'], ondelete='CASCADE'),
    ],
        schema='ctgov'
    )
    
    create_table_safely('designs',
    [
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('nct_id', sa.String(255), nullable=False),
        sa.Column('allocation', sa.String(100), nullable=True),
        sa.Column('intervention_model', sa.String(100), nullable=True),
        sa.Column('observational_model', sa.String(100), nullable=True),
        sa.Column('primary_purpose', sa.String(100), nullable=True),
        sa.Column('time_perspective', sa.String(100), nullable=True),
        sa.Column('masking', sa.String(100), nullable=True),
        sa.Column('masking_description', sa.Text(), nullable=True),
        sa.Column('intervention_model_description', sa.Text(), nullable=True),
        sa.Column('subject_masked', sa.Boolean(), nullable=True),
        sa.Column('caregiver_masked', sa.Boolean(), nullable=True),
        sa.Column('investigator_masked', sa.Boolean(), nullable=True),
        sa.Column('outcomes_assessor_masked', sa.Boolean(), nullable=True),
    ],
    [
        sa.PrimaryKeyConstraint('id'),
        sa.ForeignKeyConstraint(['nct_id'], ['ctgov.studies.nct_id'], ondelete='CASCADE'),
        sa.UniqueConstraint('nct_id', name='uq_designs_nct_id'),
    ],
        schema='ctgov'
    )

    # Create outcomes table early as it's referenced by result_groups
    create_table_safely('outcomes',
    [
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('nct_id', sa.String(255), nullable=False),
        sa.Column('outcome_type', sa.String(100), nullable=True),
        sa.Column('title', sa.Text(), nullable=True),
        sa.Column('description', sa.Text(), nullable=True),
        sa.Column('time_frame', sa.Text(), nullable=True),
        sa.Column('population', sa.Text(), nullable=True),
        sa.Column('anticipated_posting_date', sa.Date(), nullable=True),
        sa.Column('anticipated_posting_month_year', sa.String(50), nullable=True),
        sa.Column('units', sa.String(255), nullable=True),
        sa.Column('units_analyzed', sa.String(255), nullable=True),
        sa.Column('dispersion_type', sa.String(100), nullable=True),
        sa.Column('param_type', sa.String(100), nullable=True),
    ],
    [
        sa.PrimaryKeyConstraint('id'),
        sa.ForeignKeyConstraint(['nct_id'], ['ctgov.studies.nct_id'], ondelete='CASCADE'),
    ],
        schema='ctgov'
    )

    create_table_safely('participant_flows',
    [
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('nct_id', sa.String(255), nullable=False),
        sa.Column('recruitment_details', sa.Text(), nullable=True),
        sa.Column('pre_assignment_details', sa.Text(), nullable=True),
        sa.Column('units_analyzed', sa.String(255), nullable=True),
    ],
    [
        sa.PrimaryKeyConstraint('id'),
        sa.ForeignKeyConstraint(['nct_id'], ['ctgov.studies.nct_id'], ondelete='CASCADE'),
    ],
        schema='ctgov'
    )

    # Create result_groups table early as it's referenced by outcome_measurements, reported_events, outcome_analysis_groups
    create_table_safely('result_groups',
    [
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('nct_id', sa.String(255), nullable=False),
        sa.Column('ctgov_group_code', sa.String(100), nullable=True),
        sa.Column('result_type', sa.String(100), nullable=True),
        sa.Column('title', sa.String(255), nullable=True),
        sa.Column('description', sa.Text(), nullable=True),
        sa.Column('outcome_id', sa.Integer(), nullable=True),
    ],
    [
        sa.PrimaryKeyConstraint('id'),
        sa.ForeignKeyConstraint(['nct_id'], ['ctgov.studies.nct_id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['outcome_id'], ['ctgov.outcomes.id'], ondelete='CASCADE'),
    ],
        schema='ctgov'
    )

    create_table_safely('outcome_measurements',
    [
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('nct_id', sa.String(255), nullable=False),
        sa.Column('outcome_id', sa.Integer(), nullable=True),
        sa.Column('result_group_id', sa.Integer(), nullable=True),
        sa.Column('ctgov_group_code', sa.String(100), nullable=True),
        sa.Column('classification', sa.String(255), nullable=True),
        sa.Column('category', sa.String(255), nullable=True),
        sa.Column('title', sa.String(255), nullable=True),
        sa.Column('description', sa.Text(), nullable=True),
        sa.Column('units', sa.String(255), nullable=True),
        sa.Column('param_type', sa.String(100), nullable=True),
        sa.Column('param_value', sa.String(255), nullable=True),
        sa.Column('param_value_num', sa.Numeric(), nullable=True),
        sa.Column('dispersion_type', sa.String(100), nullable=True),
        sa.Column('dispersion_value', sa.String(255), nullable=True),
        sa.Column('dispersion_value_num', sa.Numeric(), nullable=True),
        sa.Column('dispersion_lower_limit', sa.Numeric(), nullable=True),
        sa.Column('dispersion_upper_limit', sa.Numeric(), nullable=True),
        sa.Column('explanation_of_na', sa.Text(), nullable=True),
        sa.Column('dispersion_upper_limit_raw', sa.String(255), nullable=True),
        sa.Column('dispersion_lower_limit_raw', sa.String(255), nullable=True),
    ],
    [
        sa.PrimaryKeyConstraint('id'),
        sa.ForeignKeyConstraint(['nct_id'], ['ctgov.studies.nct_id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['outcome_id'], ['ctgov.outcomes.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['result_group_id'], ['ctgov.result_groups.id'], ondelete='CASCADE'),
    ],
        schema='ctgov'
    )

    create_table_safely('reported_events',
    [
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('nct_id', sa.String(255), nullable=False),
        sa.Column('result_group_id', sa.Integer(), nullable=True),
        sa.Column('ctgov_group_code', sa.String(100), nullable=True),
        sa.Column('time_frame', sa.Text(), nullable=True),
        sa.Column('event_type', sa.String(100), nullable=True),
        sa.Column('default_vocab', sa.String(255), nullable=True),
        sa.Column('default_assessment', sa.String(255), nullable=True),
        sa.Column('subjects_affected', sa.Integer(), nullable=True),
        sa.Column('subjects_at_risk', sa.Integer(), nullable=True),
        sa.Column('description', sa.Text(), nullable=True),
        sa.Column('event_count', sa.Integer(), nullable=True),
        sa.Column('organ_system', sa.String(255), nullable=True),
        sa.Column('adverse_event_term', sa.String(255), nullable=True),
        sa.Column('frequency_threshold', sa.Integer(), nullable=True),
        sa.Column('vocab', sa.String(255), nullable=True),
        sa.Column('assessment', sa.String(255), nullable=True),
    ],
    [
        sa.PrimaryKeyConstraint('id'),
        sa.ForeignKeyConstraint(['nct_id'], ['ctgov.studies.nct_id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['result_group_id'], ['ctgov.result_groups.id'], ondelete='CASCADE'),
    ],
        schema='ctgov'
    )

    # Create outcome_analyses early as it's referenced by outcome_analysis_groups
    create_table_safely('outcome_analyses',
    [
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('nct_id', sa.String(255), nullable=False),
        sa.Column('outcome_id', sa.Integer(), nullable=True),
        sa.Column('non_inferiority_type', sa.String(100), nullable=True),
        sa.Column('non_inferiority_description', sa.Text(), nullable=True),
        sa.Column('param_type', sa.String(100), nullable=True),
        sa.Column('param_value', sa.Numeric(), nullable=True),
        sa.Column('dispersion_type', sa.String(100), nullable=True),
        sa.Column('dispersion_value', sa.Numeric(), nullable=True),
        sa.Column('p_value_modifier', sa.String(50), nullable=True),
        sa.Column('p_value', sa.Float(), nullable=True),
        sa.Column('ci_n_sides', sa.String(50), nullable=True),
        sa.Column('ci_percent', sa.Numeric(), nullable=True),
        sa.Column('ci_lower_limit', sa.Numeric(), nullable=True),
        sa.Column('ci_upper_limit', sa.Numeric(), nullable=True),
        sa.Column('ci_upper_limit_na_comment', sa.String(255), nullable=True),
        sa.Column('p_value_description', sa.String(255), nullable=True),
        sa.Column('method', sa.String(255), nullable=True),
        sa.Column('method_description', sa.Text(), nullable=True),
        sa.Column('estimate_description', sa.Text(), nullable=True),
        sa.Column('groups_description', sa.Text(), nullable=True),
        sa.Column('other_analysis_description', sa.Text(), nullable=True),
        sa.Column('ci_upper_limit_raw', sa.String(255), nullable=True),
        sa.Column('ci_lower_limit_raw', sa.String(255), nullable=True),
        sa.Column('p_value_raw', sa.String(255), nullable=True),
    ],
    [
        sa.PrimaryKeyConstraint('id'),
        sa.ForeignKeyConstraint(['nct_id'], ['ctgov.studies.nct_id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['outcome_id'], ['ctgov.outcomes.id'], ondelete='CASCADE'),
    ],
        schema='ctgov'
    )

    create_table_safely('outcome_analysis_groups',
    [
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('nct_id', sa.String(255), nullable=False),
        sa.Column('outcome_analysis_id', sa.Integer(), nullable=True),
        sa.Column('result_group_id', sa.Integer(), nullable=True),
        sa.Column('ctgov_group_code', sa.String(100), nullable=True),
    ],
    [
        sa.PrimaryKeyConstraint('id'),
        sa.ForeignKeyConstraint(['nct_id'], ['ctgov.studies.nct_id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['outcome_analysis_id'], ['ctgov.outcome_analyses.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['result_group_id'], ['ctgov.result_groups.id'], ondelete='CASCADE'),
    ],
        schema='ctgov'
    )

    # Create indexes using create_index_if_not_exists for safe operation
    
    # Studies table indexes
    create_index_if_not_exists('index_studies_on_disposition_first_submitted_date', 'studies', ['disposition_first_submitted_date'], 'ctgov')
    create_index_if_not_exists('index_studies_on_enrollment_type', 'studies', ['enrollment_type'], 'ctgov')
    create_index_if_not_exists('index_studies_on_last_known_status', 'studies', ['last_known_status'], 'ctgov')
    create_index_if_not_exists('index_studies_on_last_update_submitted_date', 'studies', ['last_update_submitted_date'], 'ctgov')
    create_index_if_not_exists('index_studies_on_last_update_submitted_qc_date', 'studies', ['last_update_submitted_qc_date'], 'ctgov')
    create_index_if_not_exists('index_studies_on_nct_id', 'studies', ['nct_id'], 'ctgov')
    create_index_if_not_exists('index_studies_on_overall_status', 'studies', ['overall_status'], 'ctgov')
    create_index_if_not_exists('index_studies_on_phase', 'studies', ['phase'], 'ctgov')
    create_index_if_not_exists('index_studies_on_primary_completion_date_type', 'studies', ['primary_completion_date_type'], 'ctgov')
    create_index_if_not_exists('index_studies_on_results_first_submitted_date', 'studies', ['results_first_submitted_date'], 'ctgov')
    create_index_if_not_exists('index_studies_on_results_first_submitted_qc_date', 'studies', ['results_first_submitted_qc_date'], 'ctgov')
    create_index_if_not_exists('index_studies_on_source', 'studies', ['source'], 'ctgov')
    create_index_if_not_exists('index_studies_on_study_first_submitted_date', 'studies', ['study_first_submitted_date'], 'ctgov')
    create_index_if_not_exists('index_studies_on_study_first_submitted_qc_date', 'studies', ['study_first_submitted_qc_date'], 'ctgov')
    create_index_if_not_exists('index_studies_on_study_type', 'studies', ['study_type'], 'ctgov')
    create_index_if_not_exists('index_studies_on_start_date', 'studies', ['start_date'], 'ctgov')
    create_index_if_not_exists('index_studies_on_completion_date', 'studies', ['completion_date'], 'ctgov')
    
    # Id information indexes
    create_index_if_not_exists('index_id_information_on_id_type', 'id_information', ['id_type'], 'ctgov')
    create_index_if_not_exists('index_id_information_on_nct_id', 'id_information', ['nct_id'], 'ctgov')
    
    # Interventions indexes
    create_index_if_not_exists('index_interventions_on_intervention_type', 'interventions', ['intervention_type'], 'ctgov')
    create_index_if_not_exists('index_interventions_on_nct_id', 'interventions', ['nct_id'], 'ctgov')
    
    # Keywords indexes
    create_index_if_not_exists('index_keywords_on_downcase_name', 'keywords', ['downcase_name'], 'ctgov')
    create_index_if_not_exists('index_keywords_on_name', 'keywords', ['name'], 'ctgov')
    create_index_if_not_exists('index_keywords_on_nct_id', 'keywords', ['nct_id'], 'ctgov')
    
    # Facility contacts indexes
    create_index_if_not_exists('index_facility_contacts_on_contact_type', 'facility_contacts', ['contact_type'], 'ctgov')
    create_index_if_not_exists('index_facility_contacts_on_nct_id', 'facility_contacts', ['nct_id'], 'ctgov')
    
    # Eligibilities indexes
    create_index_if_not_exists('index_eligibilities_on_gender', 'eligibilities', ['gender'], 'ctgov')
    create_index_if_not_exists('index_eligibilities_on_healthy_volunteers', 'eligibilities', ['healthy_volunteers'], 'ctgov')
    create_index_if_not_exists('index_eligibilities_on_maximum_age', 'eligibilities', ['maximum_age'], 'ctgov')
    create_index_if_not_exists('index_eligibilities_on_minimum_age', 'eligibilities', ['minimum_age'], 'ctgov')
    create_index_if_not_exists('index_eligibilities_on_nct_id', 'eligibilities', ['nct_id'], 'ctgov')
    
    # Design outcomes indexes
    create_index_if_not_exists('index_design_outcomes_on_measure', 'design_outcomes', ['measure'], 'ctgov')
    create_index_if_not_exists('index_design_outcomes_on_nct_id', 'design_outcomes', ['nct_id'], 'ctgov')
    create_index_if_not_exists('index_design_outcomes_on_outcome_type', 'design_outcomes', ['outcome_type'], 'ctgov')
    
    # Brief summaries indexes
    create_index_if_not_exists('index_brief_summaries_on_nct_id', 'brief_summaries', ['nct_id'], 'ctgov')
    
    # Detailed descriptions indexes
    create_index_if_not_exists('index_detailed_descriptions_on_nct_id', 'detailed_descriptions', ['nct_id'], 'ctgov')
    
    # Browse conditions indexes
    create_index_if_not_exists('index_browse_conditions_on_downcase_mesh_term', 'browse_conditions', ['downcase_mesh_term'], 'ctgov')
    create_index_if_not_exists('index_browse_conditions_on_mesh_term', 'browse_conditions', ['mesh_term'], 'ctgov')
    create_index_if_not_exists('index_browse_conditions_on_nct_id', 'browse_conditions', ['nct_id'], 'ctgov')
    
    # Sponsors indexes
    create_index_if_not_exists('index_sponsors_on_agency_class', 'sponsors', ['agency_class'], 'ctgov')
    create_index_if_not_exists('index_sponsors_on_name', 'sponsors', ['name'], 'ctgov')
    create_index_if_not_exists('index_sponsors_on_nct_id', 'sponsors', ['nct_id'], 'ctgov')
    
    # Central contacts indexes
    create_index_if_not_exists('index_central_contacts_on_contact_type', 'central_contacts', ['contact_type'], 'ctgov')
    create_index_if_not_exists('index_central_contacts_on_nct_id', 'central_contacts', ['nct_id'], 'ctgov')
    
    # Browse interventions indexes
    create_index_if_not_exists('index_browse_interventions_on_downcase_mesh_term', 'browse_interventions', ['downcase_mesh_term'], 'ctgov')
    create_index_if_not_exists('index_browse_interventions_on_mesh_term', 'browse_interventions', ['mesh_term'], 'ctgov')
    create_index_if_not_exists('index_browse_interventions_on_nct_id', 'browse_interventions', ['nct_id'], 'ctgov')
    
    # Conditions indexes
    create_index_if_not_exists('index_conditions_on_downcase_name', 'conditions', ['downcase_name'], 'ctgov')
    create_index_if_not_exists('index_conditions_on_name', 'conditions', ['name'], 'ctgov')
    create_index_if_not_exists('index_conditions_on_nct_id', 'conditions', ['nct_id'], 'ctgov')
    
    # Design group interventions indexes
    create_index_if_not_exists('index_design_group_interventions_on_design_group_id', 'design_group_interventions', ['design_group_id'], 'ctgov')
    create_index_if_not_exists('index_design_group_interventions_on_intervention_id', 'design_group_interventions', ['intervention_id'], 'ctgov')
    create_index_if_not_exists('index_design_group_interventions_on_nct_id', 'design_group_interventions', ['nct_id'], 'ctgov')
    
    # Facility investigators indexes
    create_index_if_not_exists('index_facility_investigators_on_nct_id', 'facility_investigators', ['nct_id'], 'ctgov')
    
    # Designs indexes
    create_index_if_not_exists('index_designs_on_caregiver_masked', 'designs', ['caregiver_masked'], 'ctgov')
    create_index_if_not_exists('index_designs_on_investigator_masked', 'designs', ['investigator_masked'], 'ctgov')
    create_index_if_not_exists('index_designs_on_masking', 'designs', ['masking'], 'ctgov')
    create_index_if_not_exists('index_designs_on_nct_id', 'designs', ['nct_id'], 'ctgov')
    create_index_if_not_exists('index_designs_on_outcomes_assessor_masked', 'designs', ['outcomes_assessor_masked'], 'ctgov')
    create_index_if_not_exists('index_designs_on_subject_masked', 'designs', ['subject_masked'], 'ctgov')
    
    # Facilities indexes
    create_index_if_not_exists('index_facilities_on_city', 'facilities', ['city'], 'ctgov')
    create_index_if_not_exists('index_facilities_on_country', 'facilities', ['country'], 'ctgov')
    create_index_if_not_exists('index_facilities_on_name', 'facilities', ['name'], 'ctgov')
    create_index_if_not_exists('index_facilities_on_nct_id', 'facilities', ['nct_id'], 'ctgov')
    create_index_if_not_exists('index_facilities_on_state', 'facilities', ['state'], 'ctgov')
    create_index_if_not_exists('index_facilities_on_status', 'facilities', ['status'], 'ctgov')
    
    # Design groups indexes
    create_index_if_not_exists('index_design_groups_on_group_type', 'design_groups', ['group_type'], 'ctgov')
    create_index_if_not_exists('index_design_groups_on_nct_id', 'design_groups', ['nct_id'], 'ctgov')

    # Outcomes indexes
    create_index_if_not_exists('index_outcomes_on_nct_id', 'outcomes', ['nct_id'], 'ctgov')
    create_index_if_not_exists('index_outcomes_on_outcome_type', 'outcomes', ['outcome_type'], 'ctgov')

    # Participant flows indexes
    create_index_if_not_exists('index_participant_flows_on_nct_id', 'participant_flows', ['nct_id'], 'ctgov')

    # Result groups indexes
    create_index_if_not_exists('index_result_groups_on_nct_id', 'result_groups', ['nct_id'], 'ctgov')
    create_index_if_not_exists('index_result_groups_on_result_type', 'result_groups', ['result_type'], 'ctgov')
    create_index_if_not_exists('index_result_groups_on_outcome_id', 'result_groups', ['outcome_id'], 'ctgov')

    # Outcome measurements indexes
    create_index_if_not_exists('index_outcome_measurements_on_nct_id', 'outcome_measurements', ['nct_id'], 'ctgov')
    create_index_if_not_exists('index_outcome_measurements_on_outcome_id', 'outcome_measurements', ['outcome_id'], 'ctgov')
    create_index_if_not_exists('index_outcome_measurements_on_result_group_id', 'outcome_measurements', ['result_group_id'], 'ctgov')

    # Reported events indexes
    create_index_if_not_exists('index_reported_events_on_nct_id', 'reported_events', ['nct_id'], 'ctgov')
    create_index_if_not_exists('index_reported_events_on_result_group_id', 'reported_events', ['result_group_id'], 'ctgov')
    create_index_if_not_exists('index_reported_events_on_event_type', 'reported_events', ['event_type'], 'ctgov')

    # Outcome analyses indexes
    create_index_if_not_exists('index_outcome_analyses_on_nct_id', 'outcome_analyses', ['nct_id'], 'ctgov')
    create_index_if_not_exists('index_outcome_analyses_on_outcome_id', 'outcome_analyses', ['outcome_id'], 'ctgov')

    # Outcome analysis groups indexes
    create_index_if_not_exists('index_outcome_analysis_groups_on_nct_id', 'outcome_analysis_groups', ['nct_id'], 'ctgov')
    create_index_if_not_exists('index_outcome_analysis_groups_on_outcome_analysis_id', 'outcome_analysis_groups', ['outcome_analysis_id'], 'ctgov')
    create_index_if_not_exists('index_outcome_analysis_groups_on_result_group_id', 'outcome_analysis_groups', ['result_group_id'], 'ctgov')


def downgrade() -> None:
    """Downgrade schema."""
    
    # Drop tables in reverse order of dependencies
    op.drop_table('outcome_analysis_groups', schema='ctgov')
    op.drop_table('outcome_analyses', schema='ctgov')
    op.drop_table('reported_events', schema='ctgov')
    op.drop_table('outcome_measurements', schema='ctgov')
    op.drop_table('result_groups', schema='ctgov')
    op.drop_table('participant_flows', schema='ctgov')
    op.drop_table('outcomes', schema='ctgov')
    op.drop_table('designs', schema='ctgov')
    op.drop_table('facility_investigators', schema='ctgov')
    op.drop_table('design_group_interventions', schema='ctgov')
    op.drop_table('conditions', schema='ctgov')
    op.drop_table('browse_interventions', schema='ctgov')
    op.drop_table('central_contacts', schema='ctgov')
    op.drop_table('sponsors', schema='ctgov')
    op.drop_table('browse_conditions', schema='ctgov')
    op.drop_table('detailed_descriptions', schema='ctgov')
    op.drop_table('brief_summaries', schema='ctgov')
    op.drop_table('design_outcomes', schema='ctgov')
    op.drop_table('eligibilities', schema='ctgov')
    op.drop_table('facility_contacts', schema='ctgov')
    op.drop_table('keywords', schema='ctgov')
    op.drop_table('id_information', schema='ctgov')
    op.drop_table('interventions', schema='ctgov')
    op.drop_table('design_groups', schema='ctgov')
    op.drop_table('facilities', schema='ctgov')
    op.drop_table('studies', schema='ctgov')
    