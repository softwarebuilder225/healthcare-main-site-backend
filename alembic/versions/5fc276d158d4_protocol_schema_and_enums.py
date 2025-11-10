"""protocol schema and enums

Revision ID: 5fc276d158d4
Revises: cc806bb48ae4
Create Date: 2025-09-26 11:15:17.908401

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from common.utils.utils_alembic import create_enum_if_not_exists

# revision identifiers, used by Alembic.
revision: str = '5fc276d158d4'
down_revision: Union[str, None] = 'cc806bb48ae4'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:

    op.execute('CREATE SCHEMA IF NOT EXISTS protocol')

    # -----------------
    # Protocol ENUMS
    # -----------------

    # Core protocol enums
    create_enum_if_not_exists('protocolstatus', ['draft', 'in_progress', 'in_review', 'approved', 'finalized', 'archived'], schema='protocol')

    # Section related enums
    create_enum_if_not_exists('sectiontype', [
        'objectives_endpoints', 'study_design', 'eligibility_criteria', 
        'study_intervention', 'schedule_activities', 'statistical_considerations',
        'knowledge_base', 'general', 'benchmarking', 'delta', 'regulatory', 'medical_writing'
    ], schema='protocol')
    
    create_enum_if_not_exists('sectionstatus', [
        'not_started', 'in_progress', 'draft', 'ai_generated', 'in_review', 
        'revision_requested', 'approved', 'locked'
    ], schema='protocol')

    # Study design enums
    create_enum_if_not_exists('studyphase', ['phase_i', 'phase_ii', 'phase_iii', 'phase_iv'], schema='protocol')
    create_enum_if_not_exists('studytype', ['interventional', 'observational'], schema='protocol')
    create_enum_if_not_exists('blindingtype', ['open_label', 'single_blind', 'double_blind', 'triple_blind'], schema='protocol')
    create_enum_if_not_exists('endpointtype', ['primary', 'secondary'], schema='protocol')
    create_enum_if_not_exists('allocationmethod', ['randomized', 'non_randomized', 'single_group'], schema='protocol')

    # Workflow and approval enums
    create_enum_if_not_exists('workflowtype', ['section_approval', 'protocol_approval'], schema='protocol')
    create_enum_if_not_exists('workflowstagetype', ['author', 'review', 'approve'], schema='protocol')
    create_enum_if_not_exists('contentversionstatus', ['draft', 'submitted', 'approved', 'rejected', 'archived'], schema='protocol')
    create_enum_if_not_exists('workflowstatus', ['not_started', 'in_progress', 'pending', 'completed'], schema='protocol')
    create_enum_if_not_exists('workflowaction', ['submit_for_review', 'submit_for_approval', 'request_changes', 'reject', 'approve'], schema='protocol')
    create_enum_if_not_exists('commenttype', ['comment', 'feedback'], schema='protocol')

    # Team and role enums
    create_enum_if_not_exists('protocolrole', ['admin', 'editor', 'viewer'], schema='protocol')

    # Agent related enums
    create_enum_if_not_exists('agenttype', [
        'objectives_endpoints', 'study_design', 'eligibility_criteria', 
        'study_intervention', 'schedule_activities', 'statistical_considerations',
        'knowledge_base', 'generate_protocol', 'general_assistance', 'conversation_summary'
    ], schema='protocol')
    
    create_enum_if_not_exists('agentsectiontype', [
        'section', 'knowledge_base', 'general', 'benchmarking', 
        'delta', 'regulatory', 'medical_writing'
    ], schema='protocol')

    # Conversation enums
    create_enum_if_not_exists('conversationstatus', ['active', 'draft_ready', 'pending_approval', 'approved', 'rejected'], schema='protocol')

    # Knowledge base enums
    create_enum_if_not_exists('knowledgebasetype', [
        'internal', 'external', 'clinical_trials_gov', 'research_agent', 'protocol_specific'
    ], schema='protocol')
    create_enum_if_not_exists('knowledgebasescope', [
        'global', 'protocol'
    ], schema='protocol')


def downgrade() -> None:

    # Drop enums in reverse order
    op.execute('DROP TYPE IF EXISTS protocol.knowledgebasescope')
    op.execute('DROP TYPE IF EXISTS protocol.knowledgebasetype')
    op.execute('DROP TYPE IF EXISTS protocol.conversationstatus')
    op.execute('DROP TYPE IF EXISTS protocol.agentsectiontype')
    op.execute('DROP TYPE IF EXISTS protocol.agenttype')
    op.execute('DROP TYPE IF EXISTS protocol.protocolrole')
    op.execute('DROP TYPE IF EXISTS protocol.workflowaction')
    op.execute('DROP TYPE IF EXISTS protocol.workflowstatus')
    op.execute('DROP TYPE IF EXISTS protocol.contentversionstatus')
    op.execute('DROP TYPE IF EXISTS protocol.workflowstagetype')
    op.execute('DROP TYPE IF EXISTS protocol.workflowtype')
    op.execute('DROP TYPE IF EXISTS protocol.allocationmethod')
    op.execute('DROP TYPE IF EXISTS protocol.endpointtype')
    op.execute('DROP TYPE IF EXISTS protocol.blindingtype')
    op.execute('DROP TYPE IF EXISTS protocol.studytype')
    op.execute('DROP TYPE IF EXISTS protocol.studyphase')
    op.execute('DROP TYPE IF EXISTS protocol.sectionstatus')
    op.execute('DROP TYPE IF EXISTS protocol.sectiontype')
    op.execute('DROP TYPE IF EXISTS protocol.protocolstatus')
    op.execute('DROP TYPE IF EXISTS protocol.commenttype')
