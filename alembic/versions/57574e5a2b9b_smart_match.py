"""smart_match

Revision ID: 57574e5a2b9b
Revises: cff7dc7c265f
Create Date: 2025-10-27 17:30:59.188508

"""
from typing import Sequence, Union
from common.utils.utils_alembic import create_table_safely
from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '57574e5a2b9b'
down_revision: Union[str, None] = 'cff7dc7c265f'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # schema name used by the SQLAlchemy models
    schema = 'smart_match'


    create_table_safely(
        'kitsa_smart_match',
        [
            sa.Column('id', sa.BigInteger(), autoincrement=True, nullable=False),
            sa.Column('org_id', sa.Integer(), nullable=False),
            sa.Column('volunteer_id', sa.Integer(), nullable=False),
            sa.Column('nct_id', sa.String(), nullable=False),
            sa.Column('version_id', sa.Integer(), nullable=False),
            sa.Column('job_id', sa.Integer(), nullable=False),
            sa.Column('closest_facility', sa.String(), nullable=True),
            sa.Column('smart_match_score', sa.Integer(), nullable=True),
            sa.Column('run_basic_smart_match', sa.Boolean(), nullable=True),
            sa.Column('run_interim_smart_match', sa.Boolean(), nullable=True),
            sa.Column('run_relevant_info', sa.Boolean(), nullable=True),
            sa.Column('run_smart_match_llm_ex', sa.Boolean(), nullable=True),
            sa.Column('run_smart_match_llm_in', sa.Boolean(), nullable=True),
            sa.Column('run_smart_match_llm_post', sa.Boolean(), nullable=True),
            sa.Column('status_smart_match_basic', sa.dialects.postgresql.JSONB, server_default=sa.text("'{}'::jsonb"), nullable=True),
            sa.Column('status_smart_match_interim', sa.dialects.postgresql.JSONB, server_default=sa.text("'{}'::jsonb"), nullable=True),
            sa.Column('status_relevant_info', sa.dialects.postgresql.JSONB, server_default=sa.text("'{}'::jsonb"), nullable=True),
            sa.Column('status_smart_match_final', sa.dialects.postgresql.JSONB, server_default=sa.text("'{}'::jsonb"), nullable=True),
            sa.Column('smart_match_basic_exclusion_met', sa.Boolean(), nullable=True),
            sa.Column('smart_match_interim_exclusion_met', sa.Boolean(), nullable=True),
            sa.Column('smart_match_final_exclusion_met', sa.Boolean(), nullable=True),
            sa.Column('current_stage_id', sa.String(), nullable=True),
            sa.Column('current_stage_status_id', sa.String(), nullable=True),
            sa.Column('workflow_initiated', sa.Boolean(), nullable=True),
            sa.Column('last_updated_user_id', sa.String(), nullable=True),
            sa.Column('created_at'  , sa.DateTime(timezone=True)    , server_default=sa.text('now()'), nullable=False),
            sa.Column('created_by'  , sa.BigInteger()               , nullable=True),
            sa.Column('updated_at'  , sa.DateTime(timezone=True)    , server_default=sa.text('now()'), nullable=False),
            sa.Column('updated_by'  , sa.BigInteger()               , nullable=True)
        ],
        [
            sa.PrimaryKeyConstraint('id'),
            sa.ForeignKeyConstraint(['org_id'], ['users.organizations.id'], ondelete='CASCADE'),
            sa.ForeignKeyConstraint(['volunteer_id'], ['patschema.my_volunteers.id'], ondelete='CASCADE'),
            sa.UniqueConstraint('org_id', 'volunteer_id', 'nct_id', 'version_id', 'job_id', name='uq_kitsa_smart_match'),
        ],
        schema=schema,
    )

    create_table_safely(
        'kitsa_smart_match_details',
        [
            sa.Column('id', sa.BigInteger(), autoincrement=True, nullable=False),
            sa.Column('org_id', sa.Integer(), nullable=False),
            sa.Column('volunteer_id', sa.Integer(), nullable=False),
            sa.Column('nct_id', sa.String(), nullable=False),
            sa.Column('version_id', sa.Integer(), nullable=False),
            sa.Column('job_id', sa.Integer(), nullable=False),
            sa.Column('criteria_type', sa.String(), nullable=False),
            sa.Column('criteria_id', sa.Integer(), nullable=False),
            sa.Column('criteria_text', sa.String(), nullable=True),
            sa.Column('match', sa.String(), nullable=True),
            sa.Column('match_reference', sa.String(), nullable=True),
            sa.Column('match_detail', sa.ARRAY(sa.String), server_default=sa.text("ARRAY[]::text[]"), nullable=True),
            sa.Column('exclusion_met', sa.Boolean(), nullable=True),
            sa.Column('verified', sa.String(), nullable=True),
            sa.Column('notes', sa.String(), nullable=True),
            sa.Column('rating', sa.Integer(), nullable=True),
            sa.Column('feedback', sa.String(), nullable=True),
            sa.Column('last_updated_user_id', sa.String(), nullable=True),
            sa.Column('created_at'  , sa.DateTime(timezone=True)    , server_default=sa.text('now()'), nullable=False),
            sa.Column('created_by'  , sa.BigInteger()               , nullable=True),
            sa.Column('updated_at'  , sa.DateTime(timezone=True)    , server_default=sa.text('now()'), nullable=False),
            sa.Column('updated_by'  , sa.BigInteger()               , nullable=True)
        ],
        [
            sa.PrimaryKeyConstraint('id'),
            sa.ForeignKeyConstraint(['org_id'], ['users.organizations.id'], ondelete='CASCADE'),
            sa.ForeignKeyConstraint(['volunteer_id'], ['patschema.my_volunteers.id'], ondelete='CASCADE'),
            sa.UniqueConstraint('org_id', 'volunteer_id', 'nct_id', 'version_id', 'job_id', 'criteria_type', 'criteria_id', name='uq_kitsa_smart_match_details'),
        ],
        schema=schema,
    )

    create_table_safely(
        'kitsa_smart_match_jobs',
        [
            sa.Column('id', sa.BigInteger(), autoincrement=True, nullable=False),
            sa.Column('org_id', sa.Integer(), nullable=False),
            sa.Column('nct_id', sa.String(), nullable=False),
            sa.Column('version_id', sa.Integer(), nullable=False),
            sa.Column('job_id', sa.Integer(), nullable=False),
            sa.Column('volunteer_list_names', sa.ARRAY(sa.String), server_default=sa.text("ARRAY[]::text[]"), nullable=True),
            sa.Column('status', sa.String(), nullable=True),
            sa.Column('patients_identified', sa.String(), nullable=True),
            sa.Column('total_patients', sa.String(), nullable=True),
            sa.Column('status_smart_match_ocr', sa.dialects.postgresql.JSONB, server_default=sa.text("'{}'::jsonb"), nullable=True),
            sa.Column('status_smart_match_basic', sa.dialects.postgresql.JSONB, server_default=sa.text("'{}'::jsonb"), nullable=True),
            sa.Column('status_smart_match_interim', sa.dialects.postgresql.JSONB, server_default=sa.text("'{}'::jsonb"), nullable=True),
            sa.Column('status_ehr_embed', sa.dialects.postgresql.JSONB, server_default=sa.text("'{}'::jsonb"), nullable=True),
            sa.Column('status_ehr_relevant_info', sa.dialects.postgresql.JSONB, server_default=sa.text("'{}'::jsonb"), nullable=True),
            sa.Column('status_smart_match_llm_ex', sa.dialects.postgresql.JSONB, server_default=sa.text("'{}'::jsonb"), nullable=True),
            sa.Column('status_smart_match_llm_in', sa.dialects.postgresql.JSONB, server_default=sa.text("'{}'::jsonb"), nullable=True),
            sa.Column('status_smart_match_post', sa.dialects.postgresql.JSONB, server_default=sa.text("'{}'::jsonb"), nullable=True),
            sa.Column('status_smart_match_final', sa.dialects.postgresql.JSONB, server_default=sa.text("'{}'::jsonb"), nullable=True),
            sa.Column('resource_config', sa.dialects.postgresql.JSONB, server_default=sa.text("'{}'::jsonb"), nullable=True),
            sa.Column('job_owner_info', sa.dialects.postgresql.JSONB, server_default=sa.text("'{}'::jsonb"), nullable=True),
            sa.Column('created_user_id', sa.String(), nullable=True),
            sa.Column('created_timestamp', sa.DateTime(), server_default=sa.text('now()'), nullable=True),
            sa.Column('last_updated_user_id', sa.String(), nullable=True),
            sa.Column('created_at'  , sa.DateTime(timezone=True)    , server_default=sa.text('now()'), nullable=False),
            sa.Column('created_by'  , sa.BigInteger()               , nullable=True),
            sa.Column('updated_at'  , sa.DateTime(timezone=True)    , server_default=sa.text('now()'), nullable=False),
            sa.Column('updated_by'  , sa.BigInteger()               , nullable=True)
        ],
        [
            sa.PrimaryKeyConstraint('id'),
            sa.ForeignKeyConstraint(['org_id'], ['users.organizations.id'], ondelete='CASCADE'),
            sa.UniqueConstraint('org_id', 'nct_id', 'version_id', 'job_id', name='uq_kitsa_smart_match_jobs'),
        ],
        schema=schema,
    )

    create_table_safely(
        'kitsa_smart_match_relevant_info',
        [
            sa.Column('id', sa.BigInteger(), autoincrement=True, nullable=False),
            sa.Column('org_id', sa.Integer(), nullable=False),
            sa.Column('volunteer_id', sa.Integer(), nullable=False),
            sa.Column('nct_id', sa.String(), nullable=False),
            sa.Column('version_id', sa.Integer(), nullable=False),
            sa.Column('criteria_type', sa.String(), nullable=False),
            sa.Column('criteria_id', sa.Integer(), nullable=False),
            sa.Column('query_id', sa.Integer(), nullable=False),
            sa.Column('relevant_info_type', sa.String(), nullable=False),
            sa.Column('relevant_info_display_id', sa.Integer(), nullable=False),
            sa.Column('relevant_chunk_id', sa.Integer(), nullable=False),
            sa.Column('embedding_model_name', sa.String(), nullable=True),
            sa.Column('knn_rank', sa.Integer(), nullable=True),
            sa.Column('knn_score', sa.Float(), nullable=True),
            sa.Column('last_updated_user_id', sa.String(), nullable=True),
            sa.Column('created_at'  , sa.DateTime(timezone=True)    , server_default=sa.text('now()'), nullable=False),
            sa.Column('created_by'  , sa.BigInteger()               , nullable=True),
            sa.Column('updated_at'  , sa.DateTime(timezone=True)    , server_default=sa.text('now()'), nullable=False),
            sa.Column('updated_by'  , sa.BigInteger()               , nullable=True)
        ],
        [
            sa.PrimaryKeyConstraint('id'),
            sa.ForeignKeyConstraint(['org_id'], ['users.organizations.id'], ondelete='CASCADE'),
            sa.ForeignKeyConstraint(['volunteer_id'], ['patschema.my_volunteers.id'], ondelete='CASCADE'),
            sa.UniqueConstraint('org_id', 'volunteer_id', 'nct_id', 'version_id',
                                'criteria_type', 'criteria_id', 'query_id', 'relevant_info_type', 'relevant_info_display_id', 'relevant_chunk_id',
                                name='uq_kitsa_smart_match_relevant_info'),
        ],
        schema=schema,
    )

    create_table_safely(
        'kitsa_smart_match_status',
        [
            sa.Column('id', sa.BigInteger(), autoincrement=True, nullable=False),
            sa.Column('org_id', sa.Integer(), nullable=False),
            sa.Column('volunteer_id', sa.Integer(), nullable=False),
            sa.Column('nct_id', sa.String(), nullable=False),
            sa.Column('version_id', sa.Integer(), nullable=False),
            sa.Column('job_id', sa.Integer(), nullable=False),
            sa.Column('stage_id', sa.String(), nullable=False),
            sa.Column('stage_status_id', sa.String(), nullable=False),
            sa.Column('stage_order', sa.Integer(), nullable=True),
            sa.Column('stage_title', sa.String(), nullable=True),
            sa.Column('stage_status_order', sa.Integer(), nullable=True),
            sa.Column('stage_status_title', sa.String(), nullable=True),
            sa.Column('stage_status_type', sa.String(), nullable=True),
            sa.Column('init_stage_status', sa.Boolean(), nullable=True),
            sa.Column('exit_stage_status', sa.Boolean(), nullable=True),
            sa.Column('current_stage', sa.Boolean(), nullable=True),
            sa.Column('last_updated_user_id', sa.String(), nullable=True),
            sa.Column('last_updated_timestamp', sa.DateTime(), server_default=sa.text('now()'), onupdate=sa.text('now()'), nullable=True),
            sa.Column('created_at'  , sa.DateTime(timezone=True)    , server_default=sa.text('now()'), nullable=False),
            sa.Column('created_by'  , sa.BigInteger()               , nullable=True),
            sa.Column('updated_at'  , sa.DateTime(timezone=True)    , server_default=sa.text('now()'), nullable=False),
            sa.Column('updated_by'  , sa.BigInteger()               , nullable=True)
        ],
        [
            sa.PrimaryKeyConstraint('id'),
            sa.ForeignKeyConstraint(['org_id'], ['users.organizations.id'], ondelete='CASCADE'),
            sa.ForeignKeyConstraint(['volunteer_id'], ['patschema.my_volunteers.id'], ondelete='CASCADE'),
            sa.UniqueConstraint('org_id', 'volunteer_id', 'nct_id', 'version_id', 'job_id', 'stage_id', 'stage_status_id', name='uq_kitsa_smart_match_status'),
        ],
        schema=schema,
    )

    create_table_safely(
        'kitsa_smart_match_facility',
        [
            sa.Column('id', sa.BigInteger(), autoincrement=True, nullable=False),
            sa.Column('org_id', sa.Integer(), nullable=False),
            sa.Column('nct_id', sa.String(), nullable=False),
            sa.Column('version_id', sa.Integer(), nullable=False),
            sa.Column('volunteer_id', sa.Integer(), nullable=False),
            sa.Column('kitsa_facility_id', sa.String(), nullable=False),
            sa.Column('eligible', sa.Boolean(), nullable=True),
            sa.Column('enrolled', sa.Boolean(), nullable=True),
            sa.Column('created_at'  , sa.DateTime(timezone=True)    , server_default=sa.text('now()'), nullable=False),
            sa.Column('created_by'  , sa.BigInteger()               , nullable=True),
            sa.Column('updated_at'  , sa.DateTime(timezone=True)    , server_default=sa.text('now()'), nullable=False),
            sa.Column('updated_by'  , sa.BigInteger()               , nullable=True)
        ],
        [
            sa.PrimaryKeyConstraint('id'),
            sa.ForeignKeyConstraint(['org_id'], ['users.organizations.id'], ondelete='CASCADE'),
            sa.ForeignKeyConstraint(['volunteer_id'], ['patschema.my_volunteers.id'], ondelete='CASCADE'),
            sa.UniqueConstraint('org_id', 'nct_id', 'version_id', 'volunteer_id', 'kitsa_facility_id', name='uq_kitsa_smart_match_facility'),
        ],
        schema=schema,
    )

    create_table_safely(
        'kitsa_smart_match_llm_results',
        [
            sa.Column('id', sa.BigInteger(), autoincrement=True, nullable=False),
            sa.Column('org_id', sa.Integer(), nullable=False),
            sa.Column('nct_id', sa.String(), nullable=False),
            sa.Column('version_id', sa.Integer(), nullable=False),
            sa.Column('job_id', sa.Integer(), nullable=False),
            sa.Column('volunteer_id', sa.Integer(), nullable=False),
            sa.Column('group_id', sa.Integer(), nullable=False),
            sa.Column('subgroup_id', sa.Integer(), nullable=False),
            sa.Column('embedding_model_name', sa.String(), nullable=False),
            sa.Column('llm_model_name', sa.String(), nullable=False),
            sa.Column('criteria_type', sa.String(), nullable=False),
            sa.Column('criteria_id', sa.Integer(), nullable=False),
            sa.Column('criterion_text', sa.String(), nullable=False),
            sa.Column('query_id', sa.Integer(), nullable=False),
            sa.Column('rationale', sa.String(), nullable=True),
            sa.Column('is_met', sa.String(), nullable=True),
            sa.Column('details', sa.dialects.postgresql.JSONB, server_default=sa.text("'{}'::jsonb"), nullable=True),
            sa.Column('last_updated_user_id', sa.String(), nullable=True),
            sa.Column('last_updated_timestamp', sa.DateTime(), server_default=sa.text('now()'), onupdate=sa.text('now()'), nullable=True),
            sa.Column('created_at'  , sa.DateTime(timezone=True)    , server_default=sa.text('now()'), nullable=False),
            sa.Column('created_by'  , sa.BigInteger()               , nullable=True),
            sa.Column('updated_at'  , sa.DateTime(timezone=True)    , server_default=sa.text('now()'), nullable=False),
            sa.Column('updated_by'  , sa.BigInteger()               , nullable=True)
        ],
        [
            sa.PrimaryKeyConstraint('id'),
            sa.ForeignKeyConstraint(['org_id'], ['users.organizations.id'], ondelete='CASCADE'),
            sa.ForeignKeyConstraint(['volunteer_id'], ['patschema.my_volunteers.id'], ondelete='CASCADE'),
            sa.UniqueConstraint('org_id', 'nct_id', 'version_id', 'job_id', 'volunteer_id',
                                'group_id', 'subgroup_id', 'embedding_model_name', 'llm_model_name',
                                'criteria_type', 'criteria_id', 'query_id', 'criterion_text', name='uq_kitsa_smart_match_llm_results'),
        ],
        schema=schema,
    )

    create_table_safely(
        'kitsa_smart_match_interim_local_code',
        [
            sa.Column('id', sa.BigInteger(), autoincrement=True, nullable=False),
            sa.Column('org_id', sa.Integer(), nullable=False),
            sa.Column('nct_id', sa.String(), nullable=False),
            sa.Column('version_id', sa.Integer(), nullable=False),
            sa.Column('execution_type', sa.String(), nullable=False),
            sa.Column('criteria_id', sa.Integer(), nullable=False),
            sa.Column('criteria_type', sa.String(), nullable=False),
            sa.Column('criteria_heading', sa.String(), nullable=True),
            sa.Column('criteria_text', sa.String(), nullable=True),
            sa.Column('criteria_code', sa.dialects.postgresql.JSONB, server_default=sa.text("'{}'::jsonb"), nullable=True),
            sa.Column('tags', sa.ARRAY(sa.String), server_default=sa.text("ARRAY[]::text[]"), nullable=True),
            sa.Column('notes', sa.String(), nullable=True),
            sa.Column('additional_info', sa.dialects.postgresql.JSONB, server_default=sa.text("'{}'::jsonb"), nullable=True),
            sa.Column('last_updated_user_id', sa.String(), nullable=True),
            sa.Column('created_at'  , sa.DateTime(timezone=True)    , server_default=sa.text('now()'), nullable=False),
            sa.Column('created_by'  , sa.BigInteger()               , nullable=True),
            sa.Column('updated_at'  , sa.DateTime(timezone=True)    , server_default=sa.text('now()'), nullable=False),
            sa.Column('updated_by'  , sa.BigInteger()               , nullable=True)
        ],
        [
            sa.PrimaryKeyConstraint('id'),
            sa.ForeignKeyConstraint(['org_id'], ['users.organizations.id'], ondelete='CASCADE'),
            sa.UniqueConstraint('org_id', 'nct_id', 'version_id', 'execution_type', 'criteria_id', 'criteria_type', name='uq_kitsa_smart_match_interim_local_code'),
        ],
        schema=schema,
    )

    create_table_safely(
        'kitsa_smart_match_interim_global_code',
        [
            sa.Column('id', sa.BigInteger(), autoincrement=True, nullable=False),
            sa.Column('nct_id', sa.String(), nullable=False),
            sa.Column('version_id', sa.Integer(), nullable=False),
            sa.Column('execution_type', sa.String(), nullable=False),
            sa.Column('criteria_id', sa.Integer(), nullable=False),
            sa.Column('criteria_type', sa.String(), nullable=False),
            sa.Column('criteria_heading', sa.String(), nullable=True),
            sa.Column('criteria_text', sa.String(), nullable=True),
            sa.Column('criteria_code', sa.dialects.postgresql.JSONB, server_default=sa.text("'{}'::jsonb"), nullable=True),
            sa.Column('tags', sa.ARRAY(sa.String), server_default=sa.text("ARRAY[]::text[]"), nullable=True),
            sa.Column('notes', sa.String(), nullable=True),
            sa.Column('additional_info', sa.dialects.postgresql.JSONB, server_default=sa.text("'{}'::jsonb"), nullable=True),
            sa.Column('last_updated_user_id', sa.String(), nullable=True),
            sa.Column('created_at'  , sa.DateTime(timezone=True)    , server_default=sa.text('now()'), nullable=False),
            sa.Column('created_by'  , sa.BigInteger()               , nullable=True),
            sa.Column('updated_at'  , sa.DateTime(timezone=True)    , server_default=sa.text('now()'), nullable=False),
            sa.Column('updated_by'  , sa.BigInteger()               , nullable=True)
        ],
        [
            sa.PrimaryKeyConstraint('id'),
            sa.UniqueConstraint('nct_id', 'version_id', 'execution_type', 'criteria_id', 'criteria_type', name='uq_kitsa_smart_match_interim_global_code'),
        ],
        schema=schema,
    )

    create_table_safely(
        'kitsa_smart_match_trial_volunteer_details',
        [
            sa.Column('id', sa.BigInteger(), autoincrement=True, nullable=False),
            sa.Column('org_id', sa.Integer(), nullable=False),
            sa.Column('nct_id', sa.String(), nullable=False),
            sa.Column('version_id', sa.Integer(), nullable=False),
            sa.Column('volunteer_id', sa.Integer(), nullable=False),
            sa.Column('notes', sa.String(), nullable=True),
            sa.Column('tags', sa.ARRAY(sa.String), server_default=sa.text("ARRAY[]::text[]"), nullable=True),
            sa.Column('current_stage_id', sa.String(), nullable=True),
            sa.Column('current_stage_status_id', sa.String(), nullable=True),
            sa.Column('workflow_initiated', sa.Boolean(), nullable=True),
            sa.Column('last_updated_user_id', sa.String(), nullable=True),
            sa.Column('created_at'  , sa.DateTime(timezone=True)    , server_default=sa.text('now()'), nullable=False),
            sa.Column('created_by'  , sa.BigInteger()               , nullable=True),
            sa.Column('updated_at'  , sa.DateTime(timezone=True)    , server_default=sa.text('now()'), nullable=False),
            sa.Column('updated_by'  , sa.BigInteger()               , nullable=True)
        ],
        [
            sa.PrimaryKeyConstraint('id'),
            sa.ForeignKeyConstraint(['org_id'], ['users.organizations.id'], ondelete='CASCADE'),
            sa.ForeignKeyConstraint(['volunteer_id'], ['patschema.my_volunteers.id'], ondelete='CASCADE'),
            sa.UniqueConstraint('org_id', 'nct_id', 'version_id', 'volunteer_id', name='uq_kitsa_smart_match_trial_volunteer_details'),
        ],
        schema=schema,
    )

    # IE (Inclusion/Exclusion) tables in 'kitsa' schema
    kitsa_schema = 'kitsa'

    create_table_safely(
        'kitsa_ie_source',
        [
            sa.Column('id', sa.BigInteger(), autoincrement=True, nullable=False),
            sa.Column('nct_id', sa.String(), nullable=False),
            sa.Column('version_id', sa.Integer(), nullable=False),
            sa.Column('version_name', sa.String(), nullable=True),
            sa.Column('source', sa.String(), nullable=True),
            sa.Column('split_yn', sa.Boolean(), nullable=True),
            sa.Column('query_mapped_yn', sa.Boolean(), nullable=True),
            sa.Column('query_registered_yn', sa.Boolean(), nullable=True),
            sa.Column('query_dnf_yn', sa.Boolean(), nullable=True),
            sa.Column('criteria_final_yn', sa.Boolean(), nullable=True),
            sa.Column('interim_yn', sa.Boolean(), nullable=True),
            sa.Column('status', sa.dialects.postgresql.JSONB, server_default=sa.text("'{}'::jsonb"), nullable=True),
            sa.Column('criteria', sa.String(), nullable=True),
            sa.Column('gender', sa.String(), nullable=True),
            sa.Column('minimum_age', sa.String(), nullable=True),
            sa.Column('maximum_age', sa.String(), nullable=True),
            sa.Column('healthy_volunteers', sa.String(), nullable=True),
            sa.Column('population', sa.String(), nullable=True),
            sa.Column('gender_description', sa.String(), nullable=True),
            sa.Column('gender_based', sa.String(), nullable=True),
            sa.Column('adult', sa.String(), nullable=True),
            sa.Column('child', sa.String(), nullable=True),
            sa.Column('older_adult', sa.String(), nullable=True),
            sa.Column('notes', sa.String(), nullable=True),
            sa.Column('tags', sa.ARRAY(sa.String), server_default=sa.text("ARRAY[]::text[]"), nullable=True),
            sa.Column('last_updated_user_id', sa.String(), nullable=True),
            sa.Column('created_at'  , sa.DateTime(timezone=True)    , server_default=sa.text('now()'), nullable=False),
            sa.Column('created_by'  , sa.BigInteger()               , nullable=True),
            sa.Column('updated_at'  , sa.DateTime(timezone=True)    , server_default=sa.text('now()'), nullable=False),
            sa.Column('updated_by'  , sa.BigInteger()               , nullable=True)
        ],
        [
            sa.PrimaryKeyConstraint('id'),
            sa.UniqueConstraint('nct_id', 'version_id', name='uq_kitsa_ie_source'),
        ],
        schema=kitsa_schema,
    )

    create_table_safely(
        'kitsa_ie_split',
        [
            sa.Column('id', sa.BigInteger(), autoincrement=True, nullable=False),
            sa.Column('nct_id', sa.String(), nullable=False),
            sa.Column('version_id', sa.Integer(), nullable=False),
            sa.Column('criteria_type', sa.String(), nullable=False),
            sa.Column('criteria_id', sa.Integer(), nullable=False),
            sa.Column('criteria_text', sa.String(), nullable=True),
            sa.Column('criteria_weight', sa.Float(), nullable=True),
            sa.Column('query_mapping_relation', sa.String(), nullable=True),
            sa.Column('query_mapping_description', sa.String(), nullable=True),
            sa.Column('criteria_info', sa.dialects.postgresql.JSONB, server_default=sa.text("'{}'::jsonb"), nullable=True),
            sa.Column('criteria_run_mechanism', sa.dialects.postgresql.JSONB, server_default=sa.text("'{}'::jsonb"), nullable=True),
            sa.Column('last_updated_user_id', sa.String(), nullable=True),
            sa.Column('created_at'  , sa.DateTime(timezone=True)    , server_default=sa.text('now()'), nullable=False),
            sa.Column('created_by'  , sa.BigInteger()               , nullable=True),
            sa.Column('updated_at'  , sa.DateTime(timezone=True)    , server_default=sa.text('now()'), nullable=False),
            sa.Column('updated_by'  , sa.BigInteger()               , nullable=True)
        ],
        [
            sa.PrimaryKeyConstraint('id'),
            sa.UniqueConstraint('nct_id', 'version_id', 'criteria_type', 'criteria_id', name='uq_kitsa_ie_split'),
        ],
        schema=kitsa_schema,
    )

    create_table_safely(
        'kitsa_ie_query_mapping',
        [
            sa.Column('id', sa.BigInteger(), autoincrement=True, nullable=False),
            sa.Column('criteria_type', sa.String(), nullable=False),
            sa.Column('criteria_id', sa.Integer(), nullable=False),
            sa.Column('criteria_text', sa.String(), nullable=False),
            sa.Column('query_id', sa.Integer(), nullable=False),
            sa.Column('query_heading', sa.String(), nullable=False),
            sa.Column('query_text', sa.String(), nullable=False),
            sa.Column('nct_id', sa.String(), nullable=False),
            sa.Column('version_id', sa.Integer(), nullable=False),
            sa.Column('last_updated_user_id', sa.String(), nullable=True),
            sa.Column('created_at'  , sa.DateTime(timezone=True)    , server_default=sa.text('now()'), nullable=False),
            sa.Column('created_by'  , sa.BigInteger()               , nullable=True),
            sa.Column('updated_at'  , sa.DateTime(timezone=True)    , server_default=sa.text('now()'), nullable=False),
            sa.Column('updated_by'  , sa.BigInteger()               , nullable=True)
        ],
        [
            sa.PrimaryKeyConstraint('id'),
            sa.UniqueConstraint('criteria_type', 'criteria_id', 'criteria_text', 'query_id', 'query_heading', 'query_text', 'nct_id', 'version_id', name='uq_kitsa_ie_query_mapping'),
        ],
        schema=kitsa_schema,
    )

    create_table_safely(
        'kitsa_ie_query_registry',
        [
            sa.Column('id', sa.BigInteger(), autoincrement=True, nullable=False),
            sa.Column('query_id', sa.Integer(), nullable=False),
            sa.Column('query_heading', sa.String(), nullable=True),
            sa.Column('query_text', sa.String(), nullable=True),
            sa.Column('query_text_hash', sa.String(), nullable=True),
            sa.Column('query_info', sa.dialects.postgresql.JSONB, server_default=sa.text("'{}'::jsonb"), nullable=True),
            sa.Column('query_run_mechanism', sa.dialects.postgresql.JSONB, server_default=sa.text("'{}'::jsonb"), nullable=True),
            sa.Column('last_updated_user_id', sa.String(), nullable=True),
            sa.Column('created_at'  , sa.DateTime(timezone=True)    , server_default=sa.text('now()'), nullable=False),
            sa.Column('created_by'  , sa.BigInteger()               , nullable=True),
            sa.Column('updated_at'  , sa.DateTime(timezone=True)    , server_default=sa.text('now()'), nullable=False),
            sa.Column('updated_by'  , sa.BigInteger()               , nullable=True)
        ],
        [
            sa.PrimaryKeyConstraint('id'),
            sa.UniqueConstraint('query_id', name='uq_kitsa_ie_query_registry'),
        ],
        schema=kitsa_schema,
    )

    create_table_safely(
        'kitsa_ie_interim_global_code',
        [
            sa.Column('id', sa.BigInteger(), autoincrement=True, nullable=False),
            sa.Column('nct_id', sa.String(), nullable=False),
            sa.Column('version_id', sa.Integer(), nullable=False),
            sa.Column('query_title', sa.String(), nullable=True),
            sa.Column('query', sa.dialects.postgresql.JSONB, server_default=sa.text("'{}'::jsonb"), nullable=True),
            sa.Column('query_display', sa.String(), nullable=True),
            sa.Column('notes', sa.String(), nullable=True),
            sa.Column('tags', sa.ARRAY(sa.String), server_default=sa.text("ARRAY[]::text[]"), nullable=True),
            sa.Column('additional_info', sa.dialects.postgresql.JSONB, server_default=sa.text("'{}'::jsonb"), nullable=True),
            sa.Column('last_updated_user_id', sa.String(), nullable=True),
            sa.Column('created_at'  , sa.DateTime(timezone=True)    , server_default=sa.text('now()'), nullable=False),
            sa.Column('created_by'  , sa.BigInteger()               , nullable=True),
            sa.Column('updated_at'  , sa.DateTime(timezone=True)    , server_default=sa.text('now()'), nullable=False),
            sa.Column('updated_by'  , sa.BigInteger()               , nullable=True)
        ],
        [
            sa.PrimaryKeyConstraint('id'),
            sa.UniqueConstraint('nct_id', 'version_id', name='uq_kitsa_ie_interim_global_code'),
        ],
        schema=kitsa_schema,
    )

    create_table_safely(
        'kitsa_ie_interim_local_code',
        [
            sa.Column('id', sa.BigInteger(), autoincrement=True, nullable=False),
            sa.Column('org_id', sa.Integer(), nullable=False),
            sa.Column('nct_id', sa.String(), nullable=False),
            sa.Column('version_id', sa.Integer(), nullable=False),
            sa.Column('query_title', sa.String(), nullable=True),
            sa.Column('query', sa.dialects.postgresql.JSONB, server_default=sa.text("'{}'::jsonb"), nullable=True),
            sa.Column('query_display', sa.String(), nullable=True),
            sa.Column('notes', sa.String(), nullable=True),
            sa.Column('tags', sa.ARRAY(sa.String), server_default=sa.text("ARRAY[]::text[]"), nullable=True),
            sa.Column('additional_info', sa.dialects.postgresql.JSONB, server_default=sa.text("'{}'::jsonb"), nullable=True),
            sa.Column('last_updated_user_id', sa.String(), nullable=True),
            sa.Column('created_at'  , sa.DateTime(timezone=True)    , server_default=sa.text('now()'), nullable=False),
            sa.Column('created_by'  , sa.BigInteger()               , nullable=True),
            sa.Column('updated_at'  , sa.DateTime(timezone=True)    , server_default=sa.text('now()'), nullable=False),
            sa.Column('updated_by'  , sa.BigInteger()               , nullable=True)
        ],
        [
            sa.PrimaryKeyConstraint('id'),
            sa.ForeignKeyConstraint(['org_id'], ['users.organizations.id'], ondelete='CASCADE'),
            sa.UniqueConstraint('org_id', 'nct_id', 'version_id', name='uq_kitsa_ie_interim_local_code'),
        ],
        schema=kitsa_schema,
    )


def downgrade() -> None:
    """Downgrade schema."""
    schema = 'smart_match'
    kitsa_schema = 'kitsa'
    
    # drop IE tables in reverse order of creation
    op.drop_table('kitsa_ie_interim_local_code', schema=kitsa_schema)
    op.drop_table('kitsa_ie_interim_global_code', schema=kitsa_schema)
    op.drop_table('kitsa_ie_query_registry', schema=kitsa_schema)
    op.drop_table('kitsa_ie_query_mapping', schema=kitsa_schema)
    op.drop_table('kitsa_ie_split', schema=kitsa_schema)
    op.drop_table('kitsa_ie_source', schema=kitsa_schema)
    
    # drop smart_match tables in reverse order of creation to avoid FK constraint issues
    op.drop_table('kitsa_smart_match_trial_volunteer_details', schema=schema)
    op.drop_table('kitsa_smart_match_interim_global_code', schema=schema)
    op.drop_table('kitsa_smart_match_interim_local_code', schema=schema)
    op.drop_table('kitsa_smart_match_llm_results', schema=schema)
    op.drop_table('kitsa_smart_match_facility', schema=schema)
    op.drop_table('kitsa_smart_match_status', schema=schema)
    op.drop_table('kitsa_smart_match_relevant_info', schema=schema)
    op.drop_table('kitsa_smart_match_jobs', schema=schema)
    op.drop_table('kitsa_smart_match_details', schema=schema)
    op.drop_table('kitsa_smart_match', schema=schema)