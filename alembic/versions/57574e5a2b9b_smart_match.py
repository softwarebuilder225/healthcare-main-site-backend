"""smart_match

Revision ID: 57574e5a2b9b
Revises: cff7dc7c265f
Create Date: 2025-10-27 17:30:59.188508

"""
from typing import Sequence, Union
from common.utils.utils_alembic import create_table_safely, create_enum_if_not_exists
from alembic import op
import sqlalchemy as sa
from sqlalchemy import Text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.dialects.postgresql import ENUM
from pgvector.sqlalchemy import Vector

# revision identifiers, used by Alembic.
revision: str = '57574e5a2b9b'
down_revision: Union[str, None] = 'cff7dc7c265f'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # schema name used by the SQLAlchemy models
    schema = 'smart_match'

    # -----------------
    # Smart Match ENUMS
    # -----------------
    
    PreScreeningStatus = ENUM(
        'draft', 'in_progress', 'in_review', 'approved', 'finalized', 'archived',
        name='prescreeningstatus',
        schema='smart_match',
        create_type=False
    )

    create_table_safely(
        'my_pre_screening',
        [
            sa.Column('id', sa.BigInteger(), autoincrement=True, nullable=False),
            sa.Column('pre_screening_uq_id', sa.String(16), nullable=False, unique=True),
            sa.Column('org_id', sa.BigInteger(), nullable=False),
            sa.Column('trial_id', sa.String(255), nullable=False),
            sa.Column('protocol_version_name', sa.String(100), nullable=False),
            sa.Column('status',     PreScreeningStatus, server_default='draft', nullable=False),
            sa.Column('tags', sa.ARRAY(sa.String()), server_default='{}'),
            sa.Column('notes', sa.Text()),
            sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
            sa.Column('created_by', sa.BigInteger(), nullable=True),
            sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
            sa.Column('updated_by', sa.BigInteger(), nullable=True)
        ],
        [
            sa.PrimaryKeyConstraint('id'),
            sa.ForeignKeyConstraint(['org_id'], ['users.organizations.id'], ondelete='CASCADE'),
            sa.UniqueConstraint('pre_screening_uq_id', name='uq_my_pre_screening_uq_id'),
        ],
        schema=schema,
    )

    create_table_safely(
        'pre_screening_eligibilities_weight',
        [
            sa.Column('id', sa.Integer(), autoincrement=True, nullable=False),
            sa.Column('org_id', sa.Integer(), nullable=False),
            sa.Column('trial_id', sa.BigInteger(), nullable=False),
            sa.Column('version_id', sa.Integer(), nullable=False),
            sa.Column('criteria_type', sa.String(50), nullable=False),
            sa.Column('criteria_id', sa.Integer(), nullable=False),
            sa.Column('criteria_text', sa.Text(), nullable=True),
            sa.Column('criteria_weight', sa.Float(), nullable=True),
            sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
            sa.Column('created_by', sa.BigInteger(), nullable=True),
            sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
            sa.Column('updated_by', sa.BigInteger(), nullable=True)
        ],
        [
            sa.PrimaryKeyConstraint('id'),
            sa.ForeignKeyConstraint(['org_id'], ['users.organizations.id'], ondelete='CASCADE'),
            sa.ForeignKeyConstraint(['trial_id'], ['smart_match.my_pre_screening.id'], ondelete='CASCADE'),
            sa.UniqueConstraint('org_id', 'trial_id', 'version_id', 'criteria_type', 'criteria_id', name='uq_pre_screening_eligibilities_weight'),
        ],
        schema=schema,
    )

    create_table_safely(
        'pre_screening_trial_info',
        [
            sa.Column('id', sa.BigInteger(), autoincrement=True, nullable=False),
            sa.Column('trial_id', sa.BigInteger(), nullable=False),
            sa.Column('trial_title', sa.String(512), nullable=True),
            sa.Column('conditions', sa.ARRAY(sa.String), nullable=True),
            sa.Column('background_scientific', Text, nullable=True),
            sa.Column('trial_rationale', Text, nullable=True),
            sa.Column('trial_constraints', Text, nullable=True),
            sa.Column('target_demographic', JSONB, server_default='{}', nullable=True),
            sa.Column('sponsors', sa.ARRAY(sa.String(100)), server_default='{}', nullable=True),
            sa.Column('primary_indication', sa.String(255), nullable=True),
            sa.Column('study_phase', sa.String(50), nullable=True),
            sa.Column('study_type', sa.String(100), nullable=True),
            sa.Column('intervention_model', sa.String(100), nullable=True),
            sa.Column('primary_purpose', sa.String(255), nullable=True),
            sa.Column('study_design', JSONB, server_default='{}', nullable=True),
            sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
            sa.Column('created_by', sa.BigInteger(), nullable=True),
            sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
            sa.Column('updated_by', sa.BigInteger(), nullable=True)
        ],
        [
            sa.PrimaryKeyConstraint('id'),
            sa.ForeignKeyConstraint(['trial_id'], ['smart_match.my_pre_screening.id'], ondelete='CASCADE'),
            sa.UniqueConstraint('trial_id', name='uq_pre_screening_trial_info'),
        ],
        schema=schema,
    )


    create_table_safely(
        'kitsa_smart_match',
        [
            sa.Column('id', sa.BigInteger(), autoincrement=True, nullable=False),
            sa.Column('org_id', sa.Integer(), nullable=False),
            sa.Column('volunteer_id', sa.Integer(), nullable=False),
            sa.Column('trial_id', sa.BigInteger(), nullable=False),
            sa.Column('version_id', sa.Integer(), nullable=False),
            sa.Column('job_id', sa.Integer(), nullable=False),
            sa.Column('closest_facility', sa.String(255), nullable=True),
            sa.Column('smart_match_score', sa.Integer(), nullable=True),
            sa.Column('run_basic_smart_match', sa.Boolean(), nullable=True),
            sa.Column('run_interim_smart_match', sa.Boolean(), nullable=True),
            sa.Column('run_relevant_info', sa.Boolean(), nullable=True),
            sa.Column('run_smart_match_llm_ex', sa.Boolean(), nullable=True),
            sa.Column('run_smart_match_llm_in', sa.Boolean(), nullable=True),
            sa.Column('run_smart_match_llm_post', sa.Boolean(), nullable=True),
            sa.Column('status_smart_match_basic', JSONB, server_default='{}', nullable=True),
            sa.Column('status_smart_match_interim', JSONB, server_default='{}', nullable=True),
            sa.Column('status_relevant_info', JSONB, server_default='{}', nullable=True),
            sa.Column('status_smart_match_final', JSONB, server_default='{}', nullable=True),
            sa.Column('smart_match_basic_exclusion_met', sa.Boolean(), nullable=True),
            sa.Column('smart_match_interim_exclusion_met', sa.Boolean(), nullable=True),
            sa.Column('smart_match_final_exclusion_met', sa.Boolean(), nullable=True),
            sa.Column('current_stage_id', sa.String(100), nullable=True),
            sa.Column('current_stage_status_id', sa.String(100), nullable=True),
            sa.Column('workflow_initiated', sa.Boolean(), nullable=True),
            sa.Column('created_at'  , sa.DateTime(timezone=True)    , server_default=sa.text('now()'), nullable=False),
            sa.Column('created_by'  , sa.BigInteger()               , nullable=True),
            sa.Column('updated_at'  , sa.DateTime(timezone=True)    , server_default=sa.text('now()'), nullable=False),
            sa.Column('updated_by'  , sa.BigInteger()               , nullable=True)
        ],
        [
            sa.PrimaryKeyConstraint('id'),
            sa.ForeignKeyConstraint(['org_id'], ['users.organizations.id'], ondelete='CASCADE'),
            sa.ForeignKeyConstraint(['volunteer_id'], ['patschema.my_volunteers.id'], ondelete='CASCADE'),
            sa.ForeignKeyConstraint(['trial_id'], ['smart_match.my_pre_screening.id'], ondelete='CASCADE'),

            sa.UniqueConstraint('org_id', 'volunteer_id', 'trial_id', 'version_id', 'job_id', name='uq_kitsa_smart_match'),
        ],
        schema=schema,
    )

    create_table_safely(
        'kitsa_smart_match_details',
        [
            sa.Column('id', sa.BigInteger(), autoincrement=True, nullable=False),
            sa.Column('org_id', sa.Integer(), nullable=False),
            sa.Column('volunteer_id', sa.Integer(), nullable=False),
            sa.Column('trial_id', sa.BigInteger(), nullable=False),
            sa.Column('version_id', sa.Integer(), nullable=False),
            sa.Column('job_id', sa.Integer(), nullable=False),
            sa.Column('criteria_type', sa.String(50), nullable=False),
            sa.Column('criteria_id', sa.Integer(), nullable=False),
            sa.Column('criteria_text', Text, nullable=True),
            sa.Column('match', sa.String(50), nullable=True),
            sa.Column('match_reference', sa.String(500), nullable=True),
            sa.Column('match_detail', sa.ARRAY(sa.String), server_default='{}', nullable=True),
            sa.Column('exclusion_met', sa.Boolean(), nullable=True),
            sa.Column('verified', sa.String(50), nullable=True),
            sa.Column('notes', Text, nullable=True),
            sa.Column('rating', sa.Integer(), nullable=True),
            sa.Column('feedback', Text, nullable=True),
            sa.Column('created_at'  , sa.DateTime(timezone=True)    , server_default=sa.text('now()'), nullable=False),
            sa.Column('created_by'  , sa.BigInteger()               , nullable=True),
            sa.Column('updated_at'  , sa.DateTime(timezone=True)    , server_default=sa.text('now()'), nullable=False),
            sa.Column('updated_by'  , sa.BigInteger()               , nullable=True)
        ],
        [
            sa.PrimaryKeyConstraint('id'),
            sa.ForeignKeyConstraint(['org_id'], ['users.organizations.id'], ondelete='CASCADE'),
            sa.ForeignKeyConstraint(['volunteer_id'], ['patschema.my_volunteers.id'], ondelete='CASCADE'),
            sa.ForeignKeyConstraint(['trial_id'], ['smart_match.my_pre_screening.id'], ondelete='CASCADE'),
            sa.UniqueConstraint('org_id', 'volunteer_id', 'trial_id', 'version_id', 'job_id', 'criteria_type', 'criteria_id', name='uq_kitsa_smart_match_details'),
        ],
        schema=schema,
    )

    create_table_safely(
        'kitsa_smart_match_jobs',
        [
            sa.Column('id', sa.BigInteger(), autoincrement=True, nullable=False),
            sa.Column('org_id', sa.Integer(), nullable=False),
            sa.Column('trial_id', sa.BigInteger(), nullable=False),
            sa.Column('version_id', sa.Integer(), nullable=False),
            sa.Column('job_id', sa.Integer(), nullable=False),
            sa.Column('volunteer_list_names', sa.ARRAY(sa.String), server_default='{}', nullable=True),
            sa.Column('status', sa.String(100), nullable=True),
            sa.Column('patients_identified', sa.String(100), nullable=True),
            sa.Column('total_patients', sa.String(100), nullable=True),
            sa.Column('status_smart_match_ocr', JSONB, server_default='{}', nullable=True),
            sa.Column('status_smart_match_basic', JSONB, server_default='{}', nullable=True),
            sa.Column('status_smart_match_interim', JSONB, server_default='{}', nullable=True),
            sa.Column('status_ehr_embed', JSONB, server_default='{}', nullable=True),
            sa.Column('status_ehr_relevant_info', JSONB, server_default='{}', nullable=True),
            sa.Column('status_smart_match_llm_ex', JSONB, server_default='{}', nullable=True),
            sa.Column('status_smart_match_llm_in', JSONB, server_default='{}', nullable=True),
            sa.Column('status_smart_match_post', JSONB, server_default='{}', nullable=True),
            sa.Column('status_smart_match_final', JSONB, server_default='{}', nullable=True),
            sa.Column('resource_config', JSONB, server_default='{}', nullable=True),
            sa.Column('job_owner_info', JSONB, server_default='{}', nullable=True),
            sa.Column('created_user_id', sa.String(100), nullable=True),
            sa.Column('created_timestamp', sa.DateTime(), server_default=sa.text('now()'), nullable=True),
            sa.Column('created_at'  , sa.DateTime(timezone=True)    , server_default=sa.text('now()'), nullable=False),
            sa.Column('created_by'  , sa.BigInteger()               , nullable=True),
            sa.Column('updated_at'  , sa.DateTime(timezone=True)    , server_default=sa.text('now()'), nullable=False),
            sa.Column('updated_by'  , sa.BigInteger()               , nullable=True)
        ],
        [
            sa.PrimaryKeyConstraint('id'),
            sa.ForeignKeyConstraint(['org_id'], ['users.organizations.id'], ondelete='CASCADE'),
            sa.ForeignKeyConstraint(['trial_id'], ['smart_match.my_pre_screening.id'], ondelete='CASCADE'),
            sa.UniqueConstraint('org_id', 'trial_id', 'version_id', 'job_id', name='uq_kitsa_smart_match_jobs'),
        ],
        schema=schema,
    )

    create_table_safely(
        'kitsa_smart_match_relevant_info',
        [
            sa.Column('id', sa.BigInteger(), autoincrement=True, nullable=False),
            sa.Column('org_id', sa.Integer(), nullable=False),
            sa.Column('volunteer_id', sa.Integer(), nullable=False),
            sa.Column('trial_id', sa.BigInteger(), nullable=False),
            sa.Column('version_id', sa.Integer(), nullable=False),
            sa.Column('criteria_type', sa.String(50), nullable=False),
            sa.Column('criteria_id', sa.Integer(), nullable=False),
            sa.Column('query_id', sa.Integer(), nullable=False),
            sa.Column('relevant_info_type', sa.String(100), nullable=False),
            sa.Column('relevant_info_display_id', sa.Integer(), nullable=False),
            sa.Column('relevant_chunk_id', sa.Integer(), nullable=False),
            sa.Column('embedding_model_name', sa.String(255), nullable=True),
            sa.Column('knn_rank', sa.Integer(), nullable=True),
            sa.Column('knn_score', sa.Float(), nullable=True),
            sa.Column('created_at'  , sa.DateTime(timezone=True)    , server_default=sa.text('now()'), nullable=False),
            sa.Column('created_by'  , sa.BigInteger()               , nullable=True),
            sa.Column('updated_at'  , sa.DateTime(timezone=True)    , server_default=sa.text('now()'), nullable=False),
            sa.Column('updated_by'  , sa.BigInteger()               , nullable=True)
        ],
        [
            sa.PrimaryKeyConstraint('id'),
            sa.ForeignKeyConstraint(['org_id'], ['users.organizations.id'], ondelete='CASCADE'),
            sa.ForeignKeyConstraint(['volunteer_id'], ['patschema.my_volunteers.id'], ondelete='CASCADE'),
            sa.ForeignKeyConstraint(['trial_id'], ['smart_match.my_pre_screening.id'], ondelete='CASCADE'),
            sa.UniqueConstraint('org_id', 'volunteer_id', 'trial_id', 'version_id',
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
            sa.Column('trial_id', sa.BigInteger(), nullable=False),
            sa.Column('version_id', sa.Integer(), nullable=False),
            sa.Column('job_id', sa.Integer(), nullable=False),
            sa.Column('stage_id', sa.String(100), nullable=False),
            sa.Column('stage_status_id', sa.String(100), nullable=False),
            sa.Column('stage_order', sa.Integer(), nullable=True),
            sa.Column('stage_title', sa.String(255), nullable=True),
            sa.Column('stage_status_order', sa.Integer(), nullable=True),
            sa.Column('stage_status_title', sa.String(255), nullable=True),
            sa.Column('stage_status_type', sa.String(100), nullable=True),
            sa.Column('init_stage_status', sa.Boolean(), nullable=True),
            sa.Column('exit_stage_status', sa.Boolean(), nullable=True),
            sa.Column('current_stage', sa.Boolean(), nullable=True),

            sa.Column('created_at'  , sa.DateTime(timezone=True)    , server_default=sa.text('now()'), nullable=False),
            sa.Column('created_by'  , sa.BigInteger()               , nullable=True),
            sa.Column('updated_at'  , sa.DateTime(timezone=True)    , server_default=sa.text('now()'), nullable=False),
            sa.Column('updated_by'  , sa.BigInteger()               , nullable=True)
        ],
        [
            sa.PrimaryKeyConstraint('id'),
            sa.ForeignKeyConstraint(['org_id'], ['users.organizations.id'], ondelete='CASCADE'),
            sa.ForeignKeyConstraint(['volunteer_id'], ['patschema.my_volunteers.id'], ondelete='CASCADE'),
            sa.ForeignKeyConstraint(['trial_id'], ['smart_match.my_pre_screening.id'], ondelete='CASCADE'),
            sa.UniqueConstraint('org_id', 'volunteer_id', 'trial_id', 'version_id', 'job_id', 'stage_id', 'stage_status_id', name='uq_kitsa_smart_match_status'),
        ],
        schema=schema,
    )

    create_table_safely(
        'kitsa_smart_match_facility',
        [
            sa.Column('id', sa.BigInteger(), autoincrement=True, nullable=False),
            sa.Column('org_id', sa.Integer(), nullable=False),
            sa.Column('trial_id', sa.BigInteger(), nullable=False),
            sa.Column('version_id', sa.Integer(), nullable=False),
            sa.Column('volunteer_id', sa.Integer(), nullable=False),
            sa.Column('kitsa_facility_id', sa.String(100), nullable=False),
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
            sa.ForeignKeyConstraint(['trial_id'], ['smart_match.my_pre_screening.id'], ondelete='CASCADE'),
            sa.UniqueConstraint('org_id', 'trial_id', 'version_id', 'volunteer_id', 'kitsa_facility_id', name='uq_kitsa_smart_match_facility'),
        ],
        schema=schema,
    )

    create_table_safely(
        'kitsa_smart_match_llm_results',
        [
            sa.Column('id', sa.BigInteger(), autoincrement=True, nullable=False),
            sa.Column('org_id', sa.Integer(), nullable=False),
            sa.Column('trial_id', sa.BigInteger(), nullable=False),
            sa.Column('version_id', sa.Integer(), nullable=False),
            sa.Column('job_id', sa.Integer(), nullable=False),
            sa.Column('volunteer_id', sa.Integer(), nullable=False),
            sa.Column('group_id', sa.Integer(), nullable=False),
            sa.Column('subgroup_id', sa.Integer(), nullable=False),
            sa.Column('embedding_model_name', sa.String(255), nullable=False),
            sa.Column('llm_model_name', sa.String(255), nullable=False),
            sa.Column('criteria_type', sa.String(50), nullable=False),
            sa.Column('criteria_id', sa.Integer(), nullable=False),
            sa.Column('criterion_text', Text, nullable=False),
            sa.Column('query_id', sa.Integer(), nullable=False),
            sa.Column('rationale', Text, nullable=True),
            sa.Column('is_met', sa.String(50), nullable=True),
            sa.Column('details', JSONB, server_default=sa.text("'{}'::jsonb"), nullable=True),

            sa.Column('created_at'  , sa.DateTime(timezone=True)    , server_default=sa.text('now()'), nullable=False),
            sa.Column('created_by'  , sa.BigInteger()               , nullable=True),
            sa.Column('updated_at'  , sa.DateTime(timezone=True)    , server_default=sa.text('now()'), nullable=False),
            sa.Column('updated_by'  , sa.BigInteger()               , nullable=True)
        ],
        [
            sa.PrimaryKeyConstraint('id'),
            sa.ForeignKeyConstraint(['org_id'], ['users.organizations.id'], ondelete='CASCADE'),
            sa.ForeignKeyConstraint(['volunteer_id'], ['patschema.my_volunteers.id'], ondelete='CASCADE'),
            sa.ForeignKeyConstraint(['trial_id'], ['smart_match.my_pre_screening.id'], ondelete='CASCADE'),
            sa.UniqueConstraint('org_id', 'trial_id', 'version_id', 'job_id', 'volunteer_id',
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
            sa.Column('trial_id', sa.BigInteger(), nullable=False),
            sa.Column('version_id', sa.Integer(), nullable=False),
            sa.Column('execution_type', sa.String(100), nullable=False),
            sa.Column('criteria_id', sa.Integer(), nullable=False),
            sa.Column('criteria_type', sa.String(50), nullable=False),
            sa.Column('criteria_heading', sa.String(500), nullable=True),
            sa.Column('criteria_text', Text, nullable=True),
            sa.Column('criteria_code', JSONB, server_default='{}', nullable=True),
            sa.Column('tags', sa.ARRAY(sa.String), server_default='{}', nullable=True),
            sa.Column('notes', Text, nullable=True),
            sa.Column('additional_info', JSONB, server_default='{}', nullable=True),

            sa.Column('created_at'  , sa.DateTime(timezone=True)    , server_default=sa.text('now()'), nullable=False),
            sa.Column('created_by'  , sa.BigInteger()               , nullable=True),
            sa.Column('updated_at'  , sa.DateTime(timezone=True)    , server_default=sa.text('now()'), nullable=False),
            sa.Column('updated_by'  , sa.BigInteger()               , nullable=True)
        ],
        [
            sa.PrimaryKeyConstraint('id'),
            sa.ForeignKeyConstraint(['org_id'], ['users.organizations.id'], ondelete='CASCADE'),
            sa.ForeignKeyConstraint(['trial_id'], ['smart_match.my_pre_screening.id'], ondelete='CASCADE'),
            sa.UniqueConstraint('org_id', 'trial_id', 'version_id', 'execution_type', 'criteria_id', 'criteria_type', name='uq_kitsa_smart_match_interim_local_code'),
        ],
        schema=schema,
    )

    create_table_safely(
        'kitsa_smart_match_interim_global_code',
        [
            sa.Column('id', sa.BigInteger(), autoincrement=True, nullable=False),
            sa.Column('trial_id', sa.BigInteger(), nullable=False),
            sa.Column('version_id', sa.Integer(), nullable=False),
            sa.Column('execution_type', sa.String(100), nullable=False),
            sa.Column('criteria_id', sa.Integer(), nullable=False),
            sa.Column('criteria_type', sa.String(50), nullable=False),
            sa.Column('criteria_heading', sa.String(500), nullable=True),
            sa.Column('criteria_text', Text, nullable=True),
            sa.Column('criteria_code', JSONB, server_default='{}', nullable=True),
            sa.Column('tags', sa.ARRAY(sa.String), server_default='{}', nullable=True),
            sa.Column('notes', Text, nullable=True),
            sa.Column('additional_info', JSONB, server_default='{}', nullable=True),
            sa.Column('created_at'  , sa.DateTime(timezone=True)    , server_default=sa.text('now()'), nullable=False),
            sa.Column('created_by'  , sa.BigInteger()               , nullable=True),
            sa.Column('updated_at'  , sa.DateTime(timezone=True)    , server_default=sa.text('now()'), nullable=False),
            sa.Column('updated_by'  , sa.BigInteger()               , nullable=True)
        ],
        [
            sa.PrimaryKeyConstraint('id'),
            sa.ForeignKeyConstraint(['trial_id'], ['smart_match.my_pre_screening.id'], ondelete='CASCADE'),
            sa.UniqueConstraint('trial_id', 'version_id', 'execution_type', 'criteria_id', 'criteria_type', name='uq_kitsa_smart_match_interim_global_code'),
        ],
        schema=schema,
    )

    create_table_safely(
        'kitsa_smart_match_trial_volunteer_details',
        [
            sa.Column('id', sa.BigInteger(), autoincrement=True, nullable=False),
            sa.Column('org_id', sa.Integer(), nullable=False),
            sa.Column('trial_id', sa.BigInteger(), nullable=False),
            sa.Column('version_id', sa.Integer(), nullable=False),
            sa.Column('volunteer_id', sa.Integer(), nullable=False),
            sa.Column('notes', Text, nullable=True),
            sa.Column('tags', sa.ARRAY(sa.String), server_default='{}', nullable=True),
            sa.Column('current_stage_id', sa.String(100), nullable=True),
            sa.Column('current_stage_status_id', sa.String(100), nullable=True),
            sa.Column('workflow_initiated', sa.Boolean(), nullable=True),
            sa.Column('created_at'  , sa.DateTime(timezone=True)    , server_default=sa.text('now()'), nullable=False),
            sa.Column('created_by'  , sa.BigInteger()               , nullable=True),
            sa.Column('updated_at'  , sa.DateTime(timezone=True)    , server_default=sa.text('now()'), nullable=False),
            sa.Column('updated_by'  , sa.BigInteger()               , nullable=True)
        ],
        [
            sa.PrimaryKeyConstraint('id'),
            sa.ForeignKeyConstraint(['org_id'], ['users.organizations.id'], ondelete='CASCADE'),
            sa.ForeignKeyConstraint(['volunteer_id'], ['patschema.my_volunteers.id'], ondelete='CASCADE'),
            sa.ForeignKeyConstraint(['trial_id'], ['smart_match.my_pre_screening.id'], ondelete='CASCADE'),
            sa.UniqueConstraint('org_id', 'trial_id', 'version_id', 'volunteer_id', name='uq_kitsa_smart_match_trial_volunteer_details'),
        ],
        schema=schema,
    )

    create_table_safely(
        'kitsa_ie_source',
        [
            sa.Column('id', sa.BigInteger(), autoincrement=True, nullable=False),
            sa.Column('trial_id', sa.BigInteger(), nullable=False),
            sa.Column('version_id', sa.Integer(), nullable=False),
            sa.Column('version_name', sa.String(255), nullable=True),
            sa.Column('source', sa.String(255), nullable=True),
            sa.Column('split_yn', sa.Boolean(), nullable=True),
            sa.Column('query_mapped_yn', sa.Boolean(), nullable=True),
            sa.Column('query_registered_yn', sa.Boolean(), nullable=True),
            sa.Column('query_dnf_yn', sa.Boolean(), nullable=True),
            sa.Column('criteria_final_yn', sa.Boolean(), nullable=True),
            sa.Column('interim_yn', sa.Boolean(), nullable=True),
            sa.Column('status', JSONB, server_default='{}', nullable=True),
            sa.Column('criteria', Text, nullable=True),
            sa.Column('gender', sa.String(20), nullable=True),
            sa.Column('minimum_age', sa.String(20), nullable=True),
            sa.Column('maximum_age', sa.String(20), nullable=True),
            sa.Column('healthy_volunteers', sa.String(20), nullable=True),
            sa.Column('population', Text, nullable=True),
            sa.Column('gender_description', Text, nullable=True),
            sa.Column('gender_based', sa.String(20), nullable=True),
            sa.Column('adult', sa.String(20), nullable=True),
            sa.Column('child', sa.String(20), nullable=True),
            sa.Column('older_adult', sa.String(20), nullable=True),
            sa.Column('notes', Text, nullable=True),
            sa.Column('tags', sa.ARRAY(sa.String), server_default='{}', nullable=True),

            sa.Column('created_at'  , sa.DateTime(timezone=True)    , server_default=sa.text('now()'), nullable=False),
            sa.Column('created_by'  , sa.BigInteger()               , nullable=True),
            sa.Column('updated_at'  , sa.DateTime(timezone=True)    , server_default=sa.text('now()'), nullable=False),
            sa.Column('updated_by'  , sa.BigInteger()               , nullable=True)
        ],
        [
            sa.PrimaryKeyConstraint('id'),
            sa.ForeignKeyConstraint(['trial_id'], ['smart_match.my_pre_screening.id'], ondelete='CASCADE'),
            sa.UniqueConstraint('trial_id', 'version_id', name='uq_smart_match_ie_source'),
        ],
        schema=schema,
    )

    create_table_safely(
        'kitsa_ie_split',
        [
            sa.Column('id', sa.BigInteger(), autoincrement=True, nullable=False),
            sa.Column('trial_id', sa.BigInteger(), nullable=False),
            sa.Column('version_id', sa.Integer(), nullable=False),
            sa.Column('criteria_type', sa.String(50), nullable=False),
            sa.Column('criteria_id', sa.Integer(), nullable=False),
            sa.Column('criteria_text', Text, nullable=True),
            sa.Column('criteria_weight', sa.Float(), nullable=True),
            sa.Column('query_mapping_relation', sa.String(100), nullable=True),
            sa.Column('query_mapping_description', Text, nullable=True),
            sa.Column('criteria_info', JSONB, server_default='{}', nullable=True),
            sa.Column('criteria_run_mechanism', JSONB, server_default='{}', nullable=True),

            sa.Column('created_at'  , sa.DateTime(timezone=True)    , server_default=sa.text('now()'), nullable=False),
            sa.Column('created_by'  , sa.BigInteger()               , nullable=True),
            sa.Column('updated_at'  , sa.DateTime(timezone=True)    , server_default=sa.text('now()'), nullable=False),
            sa.Column('updated_by'  , sa.BigInteger()               , nullable=True)
        ],
        [
            sa.PrimaryKeyConstraint('id'),
            sa.ForeignKeyConstraint(['trial_id'], ['smart_match.my_pre_screening.id'], ondelete='CASCADE'),
            sa.UniqueConstraint('trial_id', 'version_id', 'criteria_type', 'criteria_id', name='uq_smart_match_ie_split'),
        ],
        schema=schema,
    )

    create_table_safely(
        'kitsa_ie_query_mapping',
        [
            sa.Column('id', sa.BigInteger(), autoincrement=True, nullable=False),
            sa.Column('criteria_type', sa.String(50), nullable=False),
            sa.Column('criteria_id', sa.Integer(), nullable=False),
            sa.Column('criteria_text', Text, nullable=False),
            sa.Column('query_id', sa.Integer(), nullable=False),
            sa.Column('query_heading', sa.String(500), nullable=False),
            sa.Column('query_text', Text, nullable=False),
            sa.Column('trial_id', sa.BigInteger(), nullable=False),
            sa.Column('version_id', sa.Integer(), nullable=False),
            sa.Column('created_at'  , sa.DateTime(timezone=True)    , server_default=sa.text('now()'), nullable=False),
            sa.Column('created_by'  , sa.BigInteger()               , nullable=True),
            sa.Column('updated_at'  , sa.DateTime(timezone=True)    , server_default=sa.text('now()'), nullable=False),
            sa.Column('updated_by'  , sa.BigInteger()               , nullable=True)
        ],
        [
            sa.PrimaryKeyConstraint('id'),
            sa.ForeignKeyConstraint(['trial_id'], ['smart_match.my_pre_screening.id'], ondelete='CASCADE'),
            sa.UniqueConstraint('criteria_type', 'criteria_id', 'criteria_text', 'query_id', 'query_heading', 'query_text', 'trial_id', 'version_id', name='uq_smart_match_ie_query_mapping'),
        ],
        schema=schema,
    )

    create_table_safely(
        'kitsa_ie_query_registry',
        [
            sa.Column('id', sa.BigInteger(), autoincrement=True, nullable=False),
            sa.Column('query_id', sa.Integer(), nullable=False),
            sa.Column('query_heading', sa.String(500), nullable=True),
            sa.Column('query_text', Text, nullable=True),
            sa.Column('query_text_hash', sa.String(255), nullable=True),
            sa.Column('query_info', JSONB, server_default='{}', nullable=True),
            sa.Column('query_run_mechanism', JSONB, server_default='{}', nullable=True),
            sa.Column('created_at'  , sa.DateTime(timezone=True)    , server_default=sa.text('now()'), nullable=False),
            sa.Column('created_by'  , sa.BigInteger()               , nullable=True),
            sa.Column('updated_at'  , sa.DateTime(timezone=True)    , server_default=sa.text('now()'), nullable=False),
            sa.Column('updated_by'  , sa.BigInteger()               , nullable=True)
        ],
        [
            sa.PrimaryKeyConstraint('id'),
            sa.UniqueConstraint('query_id', name='uq_smart_match_ie_query_registry'),
        ],
        schema=schema,
    )

    create_table_safely(
        'kitsa_ie_interim_global_code',
        [
            sa.Column('id', sa.BigInteger(), autoincrement=True, nullable=False),
            sa.Column('trial_id', sa.BigInteger(), nullable=False),
            sa.Column('version_id', sa.Integer(), nullable=False),
            sa.Column('query_title', sa.String(500), nullable=True),
            sa.Column('query', JSONB, server_default='{}', nullable=True),
            sa.Column('query_display', Text, nullable=True),
            sa.Column('notes', Text, nullable=True),
            sa.Column('tags', sa.ARRAY(sa.String), server_default='{}', nullable=True),
            sa.Column('additional_info', JSONB, server_default='{}', nullable=True),
            sa.Column('created_at'  , sa.DateTime(timezone=True)    , server_default=sa.text('now()'), nullable=False),
            sa.Column('created_by'  , sa.BigInteger()               , nullable=True),
            sa.Column('updated_at'  , sa.DateTime(timezone=True)    , server_default=sa.text('now()'), nullable=False),
            sa.Column('updated_by'  , sa.BigInteger()               , nullable=True)
        ],
        [
            sa.PrimaryKeyConstraint('id'),
            sa.ForeignKeyConstraint(['trial_id'], ['smart_match.my_pre_screening.id'], ondelete='CASCADE'),
            sa.UniqueConstraint('trial_id', 'version_id', name='uq_smart_match_ie_interim_global_code'),
        ],
        schema=schema,
    )

    create_table_safely(
        'kitsa_ie_interim_local_code',
        [
            sa.Column('id', sa.BigInteger(), autoincrement=True, nullable=False),
            sa.Column('org_id', sa.Integer(), nullable=False),
            sa.Column('trial_id', sa.BigInteger(), nullable=False),
            sa.Column('version_id', sa.Integer(), nullable=False),
            sa.Column('query_title', sa.String(500), nullable=True),
            sa.Column('query', JSONB, server_default='{}', nullable=True),
            sa.Column('query_display', Text, nullable=True),
            sa.Column('notes', Text, nullable=True),
            sa.Column('tags', sa.ARRAY(sa.String), server_default='{}', nullable=True),
            sa.Column('additional_info', JSONB, server_default='{}', nullable=True),
            sa.Column('created_at'  , sa.DateTime(timezone=True)    , server_default=sa.text('now()'), nullable=False),
            sa.Column('created_by'  , sa.BigInteger()               , nullable=True),
            sa.Column('updated_at'  , sa.DateTime(timezone=True)    , server_default=sa.text('now()'), nullable=False),
            sa.Column('updated_by'  , sa.BigInteger()               , nullable=True)
        ],
        [
            sa.PrimaryKeyConstraint('id'),
            sa.ForeignKeyConstraint(['org_id'], ['users.organizations.id'], ondelete='CASCADE'),
            sa.ForeignKeyConstraint(['trial_id'], ['smart_match.my_pre_screening.id'], ondelete='CASCADE'),
            sa.UniqueConstraint('org_id', 'trial_id', 'version_id', name='uq_smart_match_ie_interim_local_code'),
        ],
        schema=schema,
    )

    create_table_safely(
        'kitsa_ie_query_registry_embeddings',
        [
            sa.Column('id', sa.BigInteger(), autoincrement=True, nullable=False),
            sa.Column('query_id', sa.Integer(), nullable=False),
            sa.Column('embedding_model_name', sa.String(70), nullable=False),
            sa.Column('query_token_length', sa.Integer(), nullable=True),
            sa.Column('query_text_hash', sa.String(50), nullable=True),
            sa.Column('query_embeddings_1024', Vector(1024), nullable=True),
            sa.Column('embedding_model_length', sa.Integer(), nullable=True),
            sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
            sa.Column('created_by', sa.BigInteger(), nullable=True),
            sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
            sa.Column('updated_by', sa.BigInteger(), nullable=True)
        ],
        [
            sa.PrimaryKeyConstraint('id'),
            sa.UniqueConstraint('query_id', 'embedding_model_name', name='uq_kitsa_ie_query_registry_embeddings'),
        ],
        schema=schema,
    )

    create_table_safely(
        'pre_screening_studies',
        [
            sa.Column('id', sa.BigInteger(), autoincrement=True, nullable=False),
            sa.Column('trial_id', sa.BigInteger(), nullable=False),
            sa.Column('version_id', sa.Integer(), nullable=False),
            sa.Column('trial_display_name', sa.String(255), nullable=True),
            sa.Column('study_first_submitted_date', sa.Date(), nullable=True),
            sa.Column('start_date', sa.Date(), nullable=True),
            sa.Column('completion_date_type', sa.String(50), nullable=True),
            sa.Column('completion_date', sa.Date(), nullable=True),
            sa.Column('target_duration', sa.String(100), nullable=True),
            sa.Column('study_type', sa.String(100), nullable=True),
            sa.Column('acronym', sa.String(50), nullable=True),
            sa.Column('brief_title', sa.String(512), nullable=True),
            sa.Column('official_title', sa.String(1000), nullable=True),
            sa.Column('overall_status', sa.String(100), nullable=True),
            sa.Column('phase', sa.String(50), nullable=True),
            sa.Column('enrollment', sa.Integer(), nullable=True),
            sa.Column('enrollment_type', sa.String(50), nullable=True),
            sa.Column('source', sa.String(255), nullable=True),
            sa.Column('limitations_and_caveats', sa.String(1000), nullable=True),
            sa.Column('number_of_arms', sa.Integer(), nullable=True),
            sa.Column('number_of_groups', sa.Integer(), nullable=True),
            sa.Column('why_stopped', sa.String(500), nullable=True),
            sa.Column('has_expanded_access', sa.Boolean(), nullable=True),
            sa.Column('is_fda_regulated_drug', sa.Boolean(), nullable=True),
            sa.Column('is_fda_regulated_device', sa.Boolean(), nullable=True),
            sa.Column('is_unapproved_device', sa.Boolean(), nullable=True),
            sa.Column('source_class', sa.String(100), nullable=True),
            sa.Column('trial_status', sa.String(100), nullable=True),
            sa.Column('status', sa.String(100), nullable=True),
            sa.Column('notes', sa.String(2000), nullable=True),
            sa.Column('tags', sa.ARRAY(sa.String), server_default='{}', nullable=True),
        ],
        [
            sa.PrimaryKeyConstraint('id'),
            sa.ForeignKeyConstraint(['trial_id'], ['smart_match.my_pre_screening.id'], ondelete='CASCADE'),
            sa.UniqueConstraint('trial_id', 'version_id', name='uq_pre_screening_studies'),
        ],
        schema=schema,
    )

def downgrade() -> None:
    """Downgrade schema."""
    schema = 'smart_match'

    # drop pre-screening tables first
    op.drop_table('pre_screening_trial_info', schema=schema)
    op.drop_table('my_pre_screening', schema=schema)
    op.drop_table('pre_screening_eligibilities_weight', schema=schema)
    op.drop_table('pre_screening_studies', schema=schema)
    
    # drop IE tables in reverse order of creation
    op.drop_table('kitsa_ie_interim_local_code', schema=schema)
    op.drop_table('kitsa_ie_interim_global_code', schema=schema)
    op.drop_table('kitsa_ie_query_registry', schema=schema)
    op.drop_table('kitsa_ie_query_mapping', schema=schema)
    op.drop_table('kitsa_ie_split', schema=schema)
    op.drop_table('kitsa_ie_source', schema=schema)
    op.drop_table('kitsa_ie_query_registry_embeddings', schema=schema)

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