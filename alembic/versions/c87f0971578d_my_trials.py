"""my_trials

Revision ID: c87f0971578d
Revises: 5fc276d158d4
Create Date: 2025-09-26 11:34:11.839173

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

from sqlalchemy.dialects import postgresql
from sqlalchemy.dialects.postgresql import ENUM
from common.utils.utils_alembic import create_table_safely
from pgvector.sqlalchemy import Vector

# revision identifiers, used by Alembic.
revision: str = 'c87f0971578d'
down_revision: Union[str, None] = '5fc276d158d4'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # Create ENUM references for use in tables (enums already exist from schema file)
    section_type = ENUM('objectives_endpoints', 'study_design', 'eligibility_criteria', 'study_intervention', 'schedule_activities', 'statistical_considerations',
                        'csr_synopsis', 'csr_introduction', 'csr_study_objectives', 'csr_investigational_plan', 'csr_study_patients', 'csr_efficacy_evaluation', 'csr_safety_evaluation', 'csr_discussion_conclusions',
                        'knowledge_base', 'general', 'benchmarking', 'delta', 'regulatory', 'medical_writing', name='sectiontype', schema='my_trials', create_type=False)
    section_status = ENUM('not_started', 'in_progress', 'draft', 'ai_generated', 'in_review', 'revision_requested', 'approved', 'locked', name='sectionstatus', schema='my_trials', create_type=False)
    my_trials_status = ENUM('draft', 'in_progress', 'in_review', 'approved', 'finalized', 'archived', name='mytrialsstatus', schema='my_trials', create_type=False)
    workflow_type = ENUM('section_approval', 'protocol_approval', name='workflowtype', schema='my_trials', create_type=False)
    workflow_stage_type = ENUM('author', 'review', 'approve', name='workflowstagetype', schema='my_trials', create_type=False)
    content_version_status = ENUM('draft', 'submitted', 'approved', 'rejected', 'archived', name='contentversionstatus', schema='my_trials', create_type=False)
    workflow_status = ENUM('not_started', 'in_progress', 'completed', 'pending', name='workflowstatus', schema='my_trials', create_type=False)
    workflow_action = ENUM('submit_for_review', 'submit_for_approval', 'request_changes', 'reject', 'approve', name='workflowaction', schema='my_trials', create_type=False)
    comment_type = ENUM('comment', 'feedback', name='commenttype', schema='my_trials', create_type=False)
    deliverable_type = ENUM('reg_strategy_memo', 'tpp_profile', 'label_gap_assess', 'protocol_synopsis', 'full_protocol', 'elig_criteria_pkg',
                           'investigator_brochure', 'informed_consent_form', 'stat_analysis_plan', 'preind_slide_deck', 'meeting_request_letter',
                           'briefing_package', 'minutes_recon', 'eop_meeting_package', 'odd_designation', 'fasttrack_designation', 'bt_rmat_prime_pkg',
                           'ipsp_plan', 'pip_plan', 'ind_readiness_map', 'cta_impd_package', 'ind_amendments', 'ind_annual_report',
                           'clinical_study_report', 'clinical_overview_25', 'clinical_summaries_27', 'nonclinical_overview_24', 'nonclinical_summaries_26',
                           'quality_overall_summary', 'labeling_pack', 'adcom_briefing_book', name='deliverabletype', schema='my_trials', create_type=False)

    # Create my_trials main table
    create_table_safely('my_trials',
    [
        sa.Column('id', sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column('my_trials_uq_id', sa.String(16), nullable=False),
        sa.Column('org_id', sa.BigInteger(), nullable=False),
        sa.Column('trial_id', sa.String(255), nullable=False),
        sa.Column('my_trials_version_name', sa.String(100), nullable=False),
        sa.Column('status', my_trials_status, nullable=False, server_default='draft'),
        sa.Column('tags', postgresql.ARRAY(sa.String()), nullable=True, server_default='{}'),
        sa.Column('notes', sa.Text(), nullable=True),
        
        # Base class columns
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('created_by', sa.BigInteger(), nullable=True),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_by', sa.BigInteger(), nullable=True),
    ],
    [
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('my_trials_uq_id', name='uq_my_trials_my_trials'),
    ],
        schema='my_trials'
    )
    
    # Create my_trials_trial_info table
    create_table_safely('my_trials_trial_info',
    [
        sa.Column('id', sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column('my_trials_id', sa.BigInteger(), nullable=False),
        sa.Column('trial_title', sa.String(512), nullable=True),
        sa.Column('conditions', postgresql.ARRAY(sa.String()), nullable=True),
        
        # Base class columns
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('created_by', sa.BigInteger(), nullable=True),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_by', sa.BigInteger(), nullable=True),
    ],
    [
        sa.PrimaryKeyConstraint('id'),
        sa.ForeignKeyConstraint(['my_trials_id'], ['my_trials.my_trials.id'], ondelete='CASCADE'),
        sa.UniqueConstraint('my_trials_id', name='uq_my_trials_trial_info'),
    ],
        schema='my_trials'
    )
    
    # Create my_trials_documents table
    create_table_safely('my_trials_documents',
    [
        sa.Column('id', sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column('my_trials_id', sa.BigInteger(), nullable=False),
        sa.Column('document_type', sa.String(20), nullable=False),
        sa.Column('file_name', sa.String(255), nullable=False),
        sa.Column('file_path', sa.String(512), nullable=False),
        sa.Column('file_size', sa.BigInteger(), nullable=True),
        sa.Column('mime_type', sa.String(100), nullable=True),
        sa.Column('description', sa.Text(), nullable=True),
        sa.Column('is_processed', sa.Boolean(), nullable=True, server_default='false'),
        sa.Column('processed_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('extracted_content', sa.Text(), nullable=True),
        sa.Column('additional_metadata', postgresql.JSONB(), nullable=True),
        
        # Base class columns
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('created_by', sa.BigInteger(), nullable=True),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_by', sa.BigInteger(), nullable=True),
    ],
    [
        sa.PrimaryKeyConstraint('id'),
        sa.ForeignKeyConstraint(['my_trials_id'], ['my_trials.my_trials.id'], ondelete='CASCADE'),
        sa.UniqueConstraint('my_trials_id', 'file_name', name='uq_my_trials_document'),
    ],
        schema='my_trials'
    )
    
    # Create my_trials_team_members table
    create_table_safely('my_trials_team_members',
    [
        sa.Column('id', sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column('my_trials_id', sa.BigInteger(), nullable=False),
        sa.Column('user_id', sa.BigInteger(), nullable=False),
        sa.Column('role', sa.String(100), nullable=False),
        sa.Column('can_edit', sa.Boolean(), nullable=False, server_default='false'),
        sa.Column('can_manage_team', sa.Boolean(), nullable=False, server_default='false'),
        
        # Base class columns
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('created_by', sa.BigInteger(), nullable=True),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_by', sa.BigInteger(), nullable=True),
    ],
    [
        sa.PrimaryKeyConstraint('id'),
        sa.ForeignKeyConstraint(['my_trials_id'], ['my_trials.my_trials.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['user_id'], ['users.users.id'], ondelete='CASCADE'),
        sa.UniqueConstraint('my_trials_id', 'user_id', name='uq_my_trials_team_member'),
    ],
        schema='my_trials'
    )

    # Create ref_deliverables table
    create_table_safely('ref_deliverables',
    [
        sa.Column('id', sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column('deliverable_uq_id', deliverable_type, nullable=False),
        sa.Column('name', sa.String(255), nullable=False),
        sa.Column('description', sa.Text(), nullable=True),
        sa.Column('stage', sa.String(100), nullable=True),
        sa.Column('category', sa.String(100), nullable=True),
        sa.Column('display_order', sa.Integer(), nullable=True),
        sa.Column('notes', sa.Text(), nullable=True),
        sa.Column('tags', postgresql.ARRAY(sa.String()), server_default='{}', nullable=True),
        
        # Base class columns
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('created_by', sa.BigInteger(), nullable=True),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_by', sa.BigInteger(), nullable=True),
    ],
    [
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('deliverable_uq_id', name='uq_ref_deliverables_deliverable_uq_id'),
    ],
        schema='my_trials'
    )

    # Create my_trials_deliverables table
    create_table_safely('my_trials_deliverables',
    [
        sa.Column('id', sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column('my_trials_id', sa.BigInteger(), nullable=False),
        sa.Column('org_id', sa.BigInteger(), nullable=False),
        sa.Column('deliverable_uq_id', deliverable_type, nullable=False),
        sa.Column('workflow_definition_id', sa.BigInteger(), nullable=True),
        sa.Column('status', my_trials_status, nullable=False, server_default='draft'),
        sa.Column('name', sa.String(255), nullable=False),
        sa.Column('description', sa.Text(), nullable=True),
        sa.Column('stage', sa.String(100), nullable=True),
        sa.Column('category', sa.String(100), nullable=True),
        sa.Column('display_order', sa.Integer(), nullable=True),
        sa.Column('notes', sa.Text(), nullable=True),
        sa.Column('tags', postgresql.ARRAY(sa.String()), server_default='{}', nullable=True),
        
        # Base class columns
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('created_by', sa.BigInteger(), nullable=True),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_by', sa.BigInteger(), nullable=True),
    ],
    [
        sa.PrimaryKeyConstraint('id'),
        sa.ForeignKeyConstraint(['my_trials_id'], ['my_trials.my_trials.id'], ondelete='CASCADE'),
        sa.UniqueConstraint('my_trials_id', 'deliverable_uq_id', name='uq_my_trials_deliverables'),
    ],
        schema='my_trials'
    )

    # Create my_trials_deliverables_trial_context table
    create_table_safely('my_trials_deliverables_trial_context',
    [
        sa.Column('id', sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column('deliverable_id', sa.BigInteger(), nullable=False),
        sa.Column('context_type', sa.String(100), nullable=True),
        sa.Column('trial_info', sa.Text(), nullable=False),
        sa.Column('source', sa.String(255), nullable=True),
        sa.Column('notes', sa.Text(), nullable=True),
        sa.Column('tags', postgresql.ARRAY(sa.String()), server_default='{}', nullable=True),
        
        # Base class columns
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('created_by', sa.BigInteger(), nullable=True),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_by', sa.BigInteger(), nullable=True),
    ],
    [
        sa.PrimaryKeyConstraint('id'),
        sa.ForeignKeyConstraint(['deliverable_id'], ['my_trials.my_trials_deliverables.id'], ondelete='CASCADE'),
    ],
        schema='my_trials'
    )

    create_table_safely('workflow_definitions',
    [
        sa.Column('id', sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column('name', sa.String(100), nullable=False),
        sa.Column('description', sa.Text(), nullable=True),
        sa.Column('workflow_type', workflow_type, nullable=False),
        sa.Column('is_active', sa.Boolean(), server_default='true', nullable=True),
        sa.Column('is_default', sa.Boolean(), server_default='false', nullable=True),
        sa.Column('stages_config', postgresql.JSONB(), server_default='{}', nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('created_by', sa.BigInteger(), nullable=True),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_by', sa.BigInteger(), nullable=True),
    ],
    [
        sa.PrimaryKeyConstraint('id'),
    ],
        schema='my_trials'
    )

    # Add FK to my_trials_deliverables table after workflow_definitions exists
    op.create_foreign_key(
        'fk_my_trials_deliverables_workflow_definition',
        'my_trials_deliverables', 'workflow_definitions',
        ['workflow_definition_id'], ['id'],
        source_schema='my_trials',
        referent_schema='my_trials'
    )

    # Create section_list table
    create_table_safely('section_list',
    [
        sa.Column('id', sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column('deliverable_id', sa.BigInteger(), sa.ForeignKey('my_trials.my_trials_deliverables.id', ondelete='CASCADE'), nullable=False),
        sa.Column('section_type', section_type, nullable=False),
        sa.Column('section_number', sa.String(50), nullable=False),
        sa.Column('title', sa.String(255), nullable=False),
        sa.Column('status', section_status, server_default='not_started', nullable=False),
        sa.Column('tags', postgresql.ARRAY(sa.String()), server_default='{}', nullable=True),
        sa.Column('notes', sa.Text(), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('created_by', sa.BigInteger(), nullable=True),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_by', sa.BigInteger(), nullable=True),
    ],
    [
        sa.PrimaryKeyConstraint('id'),
        sa.ForeignKeyConstraint(['deliverable_id'], ['my_trials.my_trials_deliverables.id'], ondelete='CASCADE'),
        sa.UniqueConstraint('deliverable_id', 'section_type', 'section_number', name='uq_section_list'),
    ],
        schema='my_trials'
    )

    # Create section_info table
    create_table_safely('section_info',
    [
        sa.Column('id', sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column('deliverable_id', sa.BigInteger(), sa.ForeignKey('my_trials.my_trials_deliverables.id', ondelete='CASCADE'), nullable=False),
        sa.Column('section_id', sa.BigInteger(), sa.ForeignKey('my_trials.section_list.id', ondelete='CASCADE'), nullable=False),
        sa.Column('info_type', sa.String(50), nullable=False),
        sa.Column('info_content', sa.Text(), nullable=True),
        sa.Column('info_metadata', postgresql.JSONB(), server_default='{}', nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('created_by', sa.BigInteger(), nullable=True),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_by', sa.BigInteger(), nullable=True),
    ],
    [
        sa.PrimaryKeyConstraint('id'),
        sa.ForeignKeyConstraint(['deliverable_id'], ['my_trials.my_trials_deliverables.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['section_id'], ['my_trials.section_list.id'], ondelete='CASCADE'),
    ],
        schema='my_trials'
    )


    create_table_safely('workflow_stages',
    [
        sa.Column('id', sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column('workflow_definition_id', sa.BigInteger(), sa.ForeignKey('my_trials.workflow_definitions.id', ondelete='CASCADE'), nullable=False),
        sa.Column('stage_name', sa.String(100), nullable=False),
        sa.Column('stage_type', workflow_stage_type, nullable=False),
        sa.Column('stage_order', sa.Integer(), nullable=False),
        sa.Column('description', sa.Text(), nullable=True),
        sa.Column('is_required', sa.Boolean(), server_default='true', nullable=True),
        sa.Column('can_skip', sa.Boolean(), server_default='false', nullable=True),
        sa.Column('min_approvers', sa.Integer(), server_default='1', nullable=True),
        sa.Column('max_approvers', sa.Integer(), server_default='1', nullable=True),
        sa.Column('workflow_actions', postgresql.JSONB(), server_default='{}', nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('created_by', sa.BigInteger(), nullable=True),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_by', sa.BigInteger(), nullable=True),
    ],
    [
        sa.PrimaryKeyConstraint('id'),
        sa.ForeignKeyConstraint(['workflow_definition_id'], ['my_trials.workflow_definitions.id'], ondelete='CASCADE'),
    ],
        schema='my_trials'
    )

    create_table_safely('workflow_stage_instances',
    [
        sa.Column('id', sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column('deliverable_id', sa.BigInteger(), sa.ForeignKey('my_trials.my_trials_deliverables.id', ondelete='CASCADE'), nullable=False),
        sa.Column('section_id', sa.BigInteger(), sa.ForeignKey('my_trials.section_list.id', ondelete='CASCADE'), nullable=False),
        sa.Column('workflow_stage_id', sa.BigInteger(), sa.ForeignKey('my_trials.workflow_stages.id', ondelete='CASCADE'), nullable=False),
        sa.Column('member_ids', postgresql.ARRAY(sa.BigInteger()), nullable=False),
        sa.Column('status', workflow_status, server_default='not_started', nullable=False),
        sa.Column('is_current', sa.Boolean(), server_default='false', nullable=False),
        sa.Column('is_editable', sa.Boolean(), server_default='false', nullable=False),
        sa.Column('additional_metadata', postgresql.JSONB(), server_default='{}', nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('created_by', sa.BigInteger(), nullable=True),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_by', sa.BigInteger(), nullable=True),
    ],
    [
        sa.PrimaryKeyConstraint('id'),
        sa.ForeignKeyConstraint(['deliverable_id'], ['my_trials.my_trials_deliverables.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['section_id'], ['my_trials.section_list.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['workflow_stage_id'], ['my_trials.workflow_stages.id'], ondelete='CASCADE'),
    ],
        schema='my_trials'
    )

    create_table_safely('section_content_versions',
    [
        sa.Column('id', sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column('section_id', sa.BigInteger(), sa.ForeignKey('my_trials.section_list.id', ondelete='CASCADE'), nullable=False),
        sa.Column('version_number', sa.Float(), nullable=False),
        sa.Column('version_name', sa.String(100), nullable=True),
        sa.Column('content', sa.Text(), nullable=False),
        sa.Column('is_current', sa.Boolean(), server_default='false', nullable=True),
        sa.Column('status', content_version_status, nullable=False),
        sa.Column('is_locked', sa.Boolean(), server_default='false', nullable=True),
        sa.Column('locked_by', sa.BigInteger(), sa.ForeignKey('users.users.id', ondelete="SET NULL"), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('created_by', sa.BigInteger(), nullable=True),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_by', sa.BigInteger(), nullable=True),
    ],
    [
        sa.PrimaryKeyConstraint('id'),
        sa.ForeignKeyConstraint(['section_id'], ['my_trials.section_list.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['locked_by'], ['users.users.id'], ondelete='SET NULL'),
    ],
        schema='my_trials'
    )

    create_table_safely('section_content_comments',
    [
        sa.Column('id', sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column('parent_comment_id', sa.BigInteger(), sa.ForeignKey('my_trials.section_content_comments.id', ondelete='CASCADE'), nullable=True),
        sa.Column('root_comment_id', sa.BigInteger(), sa.ForeignKey('my_trials.section_content_comments.id', ondelete='CASCADE'), nullable=True),
        sa.Column('depth_level', sa.Integer(), server_default='0', nullable=True),
        sa.Column('comment_type', comment_type, nullable=False),
        sa.Column('commenter_id', sa.BigInteger(), sa.ForeignKey('users.users.id', ondelete="SET NULL"), nullable=False),
        sa.Column('comment_text', sa.Text(), nullable=False),
        sa.Column('thread_position', sa.Integer(), server_default='0', nullable=True),
        sa.Column('reply_count', sa.Integer(), server_default='0', nullable=True),
        sa.Column('is_resolved', sa.Boolean(), server_default='false', nullable=True),
        sa.Column('resolution_note', sa.Text(), nullable=True),
        sa.Column('resolved_by', sa.BigInteger(), sa.ForeignKey('users.users.id', ondelete="SET NULL"), nullable=True),
        sa.Column('resolved_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('is_edited', sa.Boolean(), server_default='false', nullable=True),
        sa.Column('edited_by', sa.BigInteger(), sa.ForeignKey('users.users.id', ondelete="SET NULL"), nullable=True),
        sa.Column('edited_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('is_deleted', sa.Boolean(), server_default='false', nullable=True),
        sa.Column('deleted_by', sa.BigInteger(), sa.ForeignKey('users.users.id', ondelete="SET NULL"), nullable=True),
        sa.Column('deleted_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('additional_metadata', postgresql.JSONB(), server_default='{}', nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('created_by', sa.BigInteger(), nullable=True),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_by', sa.BigInteger(), nullable=True),
    ],
    [
        sa.PrimaryKeyConstraint('id'),
        sa.ForeignKeyConstraint(['parent_comment_id'], ['my_trials.section_content_comments.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['root_comment_id'], ['my_trials.section_content_comments.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['commenter_id'], ['users.users.id'], ondelete='SET NULL'),
        sa.ForeignKeyConstraint(['resolved_by'], ['users.users.id'], ondelete='SET NULL'),
        sa.ForeignKeyConstraint(['edited_by'], ['users.users.id'], ondelete='SET NULL'),
        sa.ForeignKeyConstraint(['deleted_by'], ['users.users.id'], ondelete='SET NULL'),
    ],
        schema='my_trials'
    )

    create_table_safely('section_event_log',
    [
        sa.Column('id', sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column('section_id', sa.BigInteger(), sa.ForeignKey('my_trials.section_list.id', ondelete='CASCADE'), nullable=False),
        sa.Column('content_version_id', sa.BigInteger(), sa.ForeignKey('my_trials.section_content_versions.id', ondelete='CASCADE'), nullable=True),
        sa.Column('action', sa.String(200), nullable=False),
        sa.Column('user_id', sa.BigInteger(), sa.ForeignKey('users.users.id', ondelete='SET NULL'), nullable=True),
        sa.Column('from_stage_id', sa.BigInteger(), sa.ForeignKey('my_trials.workflow_stages.id'), nullable=True),
        sa.Column('to_stage_id', sa.BigInteger(), sa.ForeignKey('my_trials.workflow_stages.id'), nullable=True),
        sa.Column('from_status', workflow_status, nullable=True),
        sa.Column('to_status', workflow_status, nullable=True),
        sa.Column('comments', sa.Text(), nullable=True),
        sa.Column('action_metadata', postgresql.JSONB(), server_default='{}', nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('created_by', sa.BigInteger(), nullable=True),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_by', sa.BigInteger(), nullable=True),
    ],
    [
        sa.PrimaryKeyConstraint('id'),
        sa.ForeignKeyConstraint(['section_id'], ['my_trials.section_list.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['content_version_id'], ['my_trials.section_content_versions.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['user_id'], ['users.users.id'], ondelete='SET NULL'),
    ],
        schema='my_trials'
    )

    # Create document_templates table - exact match to DocumentTemplate model
    create_table_safely('document_templates',
    [
        sa.Column('id', sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column('deliverable_id', sa.BigInteger(), sa.ForeignKey('my_trials.my_trials_deliverables.id', ondelete='CASCADE'), nullable=True),
        sa.Column('name', sa.String(255), nullable=False),
        sa.Column('description', sa.Text(), nullable=True),
        sa.Column('template_file_path', sa.String(500), nullable=True),
        sa.Column('template_mapping', postgresql.JSONB(), server_default='{}', nullable=True),
        sa.Column('is_active', sa.Boolean(), server_default='true', nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('created_by', sa.BigInteger(), nullable=True),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_by', sa.BigInteger(), nullable=True),
    ],
    [
        sa.PrimaryKeyConstraint('id'),
        sa.ForeignKeyConstraint(['deliverable_id'], ['my_trials.my_trials_deliverables.id'], ondelete='CASCADE'),
    ],
        schema='my_trials'
    )

    # Create generated_documents table - exact match to GeneratedDocument model
    create_table_safely('generated_documents',
    [
        sa.Column('id', sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column('deliverable_id', sa.BigInteger(), sa.ForeignKey('my_trials.my_trials_deliverables.id', ondelete='CASCADE'), nullable=False),
        sa.Column('template_id', sa.BigInteger(), sa.ForeignKey('my_trials.document_templates.id', ondelete='SET NULL'), nullable=True),
        sa.Column('file_path', sa.String(500), nullable=True),
        sa.Column('file_name', sa.String(255), nullable=True),
        sa.Column('sections_included', postgresql.JSONB(), server_default='{}', nullable=True),
        sa.Column('generation_metadata', postgresql.JSONB(), server_default='{}', nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('created_by', sa.BigInteger(), nullable=True),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_by', sa.BigInteger(), nullable=True),
    ],
    [
        sa.PrimaryKeyConstraint('id'),
        sa.ForeignKeyConstraint(['deliverable_id'], ['my_trials.my_trials_deliverables.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['template_id'], ['my_trials.document_templates.id'], ondelete='SET NULL'),
    ],
        schema='my_trials'
    )

    # Create section_comment_anchors table - exact match to SectionCommentAnchor model
    create_table_safely('section_comment_anchors',
    [
        sa.Column('id', sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column('comment_id', sa.BigInteger(), sa.ForeignKey('my_trials.section_content_comments.id', ondelete='CASCADE'), nullable=False),
        sa.Column('content_version_id', sa.BigInteger(), sa.ForeignKey('my_trials.section_content_versions.id', ondelete='CASCADE'), nullable=False),
        sa.Column('absolute_start', sa.Integer(), nullable=True),
        sa.Column('absolute_end', sa.Integer(), nullable=True),
        sa.Column('highlighted_text', sa.Text(), nullable=True),
        sa.Column('content_reference', postgresql.JSONB(), server_default='{}', nullable=True),
        sa.Column('status', sa.String(20), server_default='active', nullable=True),
        sa.Column('confidence_score', sa.Float(), server_default='1.0', nullable=True),
        sa.Column('last_verified_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('position_history', postgresql.JSONB(), server_default='[]', nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('created_by', sa.BigInteger(), nullable=True),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_by', sa.BigInteger(), nullable=True),
    ],
    [
        sa.PrimaryKeyConstraint('id'),
        sa.ForeignKeyConstraint(['comment_id'], ['my_trials.section_content_comments.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['content_version_id'], ['my_trials.section_content_versions.id'], ondelete='CASCADE'),
    ],
        schema='my_trials'
    )


def downgrade() -> None:
    # Drop tables in reverse order of creation
    op.drop_table('section_comment_anchors', schema='my_trials')
    op.drop_table('generated_documents', schema='my_trials')
    op.drop_table('document_templates', schema='my_trials')
    op.drop_table('section_event_log', schema='my_trials')
    op.drop_table('section_content_comments', schema='my_trials')
    op.drop_table('section_content_versions', schema='my_trials')
    op.drop_table('workflow_stage_instances', schema='my_trials')
    op.drop_table('workflow_stages', schema='my_trials')
    op.drop_table('section_info', schema='my_trials')
    op.drop_table('section_list', schema='my_trials')
    op.drop_table('workflow_definitions', schema='my_trials')
    op.drop_table('my_trials_deliverables_trial_context', schema='my_trials')
    op.drop_table('my_trials_deliverables', schema='my_trials')
    op.drop_table('ref_deliverables', schema='my_trials')
    op.drop_table('my_trials_team_members', schema='my_trials')
    op.drop_table('my_trials_documents', schema='my_trials')
    op.drop_table('my_trials_trial_info', schema='my_trials')
    op.drop_table('my_trials', schema='my_trials')
