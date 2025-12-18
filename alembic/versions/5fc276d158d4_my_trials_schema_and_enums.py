"""my_trials schema and enums

Revision ID: 5fc276d158d4
Revises: ccdaa2247de1
Create Date: 2025-09-26 11:15:17.908401

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from common.utils.utils_alembic import create_enum_if_not_exists

# revision identifiers, used by Alembic.
revision: str = '5fc276d158d4'
down_revision: Union[str, None] = 'ccdaa2247de1'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:

    op.execute('CREATE SCHEMA IF NOT EXISTS my_trials')

    # -----------------
    # My Trials ENUMS
    # -----------------

    # Core trial status
    create_enum_if_not_exists('mytrialsstatus', ['draft', 'in_progress', 'in_review', 'approved', 'finalized', 'archived'], schema='my_trials')

    # Deliverable types - all regulatory and clinical trial deliverables
    create_enum_if_not_exists('deliverabletype', [
        # Strategy & Planning
        'reg_strategy_memo', 'tpp_profile', 'label_gap_assess',
        # Protocol Documents
        'protocol_synopsis', 'full_protocol', 'elig_criteria_pkg',
        # Clinical Documents
        'investigator_brochure', 'informed_consent_form', 'stat_analysis_plan',
        # Meeting Materials
        'preind_slide_deck', 'meeting_request_letter', 'briefing_package', 'minutes_recon', 'eop_meeting_package',
        # Designations
        'odd_designation', 'fasttrack_designation', 'bt_rmat_prime_pkg',
        # Pediatric Plans
        'ipsp_plan', 'pip_plan',
        # Submission Materials
        'ind_readiness_map', 'cta_impd_package', 'ind_amendments', 'ind_annual_report',
        # Study Reports
        'clinical_study_report',
        # NDA/BLA Module 2
        'clinical_overview_25', 'clinical_summaries_27', 'nonclinical_overview_24', 'nonclinical_summaries_26',
        # Quality & Labeling
        'quality_overall_summary', 'labeling_pack',
        # Advisory
        'adcom_briefing_book'
    ], schema='my_trials')

    # Section related enums
    create_enum_if_not_exists('sectiontype', [
        # Content sections (appear in protocol document)
        'objectives_endpoints', 'study_design', 'eligibility_criteria', 
        'study_intervention', 'schedule_activities', 'statistical_considerations',
        # CSR content sections (appear in Clinical Study Report document)
        'csr_synopsis', 'csr_introduction', 'csr_study_objectives', 'csr_investigational_plan',
        'csr_study_patients', 'csr_efficacy_evaluation', 'csr_safety_evaluation', 'csr_discussion_conclusions',
        # Virtual sections (for agent interactions, not in protocol document)
        'knowledge_base', 'general', 'benchmarking', 'delta', 'regulatory', 'medical_writing'
    ], schema='my_trials')
    
    create_enum_if_not_exists('sectionstatus', [
        'not_started', 'in_progress', 'draft', 'ai_generated', 'in_review', 
        'revision_requested', 'approved', 'locked'
    ], schema='my_trials')

    # Workflow and approval enums
    create_enum_if_not_exists('workflowtype', ['section_approval', 'protocol_approval'], schema='my_trials')
    create_enum_if_not_exists('workflowstagetype', ['author', 'review', 'approve'], schema='my_trials')
    create_enum_if_not_exists('contentversionstatus', ['draft', 'submitted', 'approved', 'rejected', 'archived'], schema='my_trials')
    create_enum_if_not_exists('workflowstatus', ['not_started', 'in_progress', 'completed', 'pending'], schema='my_trials')
    create_enum_if_not_exists('workflowaction', ['submit_for_review', 'submit_for_approval', 'request_changes', 'reject', 'approve'], schema='my_trials')
    create_enum_if_not_exists('commenttype', ['comment', 'feedback'], schema='my_trials')

    # Agent related enums
    create_enum_if_not_exists('agenttype', [
        # Protocol agents
        'objectives_endpoints', 'study_design', 'eligibility_criteria', 
        'study_intervention', 'schedule_activities', 'statistical_considerations',
        # CSR agents
        'csr_synopsis', 'csr_introduction', 'csr_study_objectives', 'csr_investigational_plan',
        'csr_study_patients', 'csr_efficacy_evaluation', 'csr_safety_evaluation', 'csr_discussion_conclusions',
        # Utility agents
        'knowledge_base', 'generate_protocol', 'general_assistance', 'conversation_summary'
    ], schema='my_trials')
    
    create_enum_if_not_exists('agentsectiontype', [
        'section', 'knowledge_base', 'general', 'benchmarking', 
        'delta', 'regulatory', 'medical_writing'
    ], schema='my_trials')

    # Conversation enums
    create_enum_if_not_exists('conversationstatus', ['initializing', 'in_progress', 'active', 'draft_ready', 'pending_approval', 'approved', 'rejected'], schema='my_trials')

    # Knowledge base enums
    create_enum_if_not_exists('knowledgebasetype', [
        'internal', 'external', 'clinical_trials_gov', 'research_agent', 'protocol_specific'
    ], schema='my_trials')
    create_enum_if_not_exists('knowledgebasescope', [
        'global', 'protocol'
    ], schema='my_trials')


def downgrade() -> None:

    # Drop enums in reverse order
    op.execute('DROP TYPE IF EXISTS my_trials.knowledgebasescope')
    op.execute('DROP TYPE IF EXISTS my_trials.knowledgebasetype')
    op.execute('DROP TYPE IF EXISTS my_trials.conversationstatus')
    op.execute('DROP TYPE IF EXISTS my_trials.agentsectiontype')
    op.execute('DROP TYPE IF EXISTS my_trials.agenttype')
    op.execute('DROP TYPE IF EXISTS my_trials.commenttype')
    op.execute('DROP TYPE IF EXISTS my_trials.workflowaction')
    op.execute('DROP TYPE IF EXISTS my_trials.workflowstatus')
    op.execute('DROP TYPE IF EXISTS my_trials.contentversionstatus')
    op.execute('DROP TYPE IF EXISTS my_trials.workflowstagetype')
    op.execute('DROP TYPE IF EXISTS my_trials.workflowtype')
    op.execute('DROP TYPE IF EXISTS my_trials.sectionstatus')
    op.execute('DROP TYPE IF EXISTS my_trials.sectiontype')
    op.execute('DROP TYPE IF EXISTS my_trials.deliverabletype')
    op.execute('DROP TYPE IF EXISTS my_trials.mytrialsstatus')
    
    # Drop schema
    op.execute('DROP SCHEMA IF EXISTS my_trials CASCADE')
