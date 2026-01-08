"""my_trials agents

Revision ID: ba33c96256bc
Revises: c87f0971578d
Create Date: 2025-09-26 11:36:10.430868

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

from sqlalchemy.dialects import postgresql
from sqlalchemy.dialects.postgresql import ENUM
from pgvector.sqlalchemy import Vector
from common.utils.utils_alembic import create_table_safely, create_foreign_key_safely


# revision identifiers, used by Alembic.
revision: str = 'ba33c96256bc'
down_revision: Union[str, None] = 'c87f0971578d'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # Create ENUM references for use in tables (enums already exist from schema file)
    agent_type = ENUM('objectives_endpoints', 'study_design', 'eligibility_criteria', 'study_intervention', 'schedule_activities', 'statistical_considerations',
                      'csr_synopsis', 'csr_introduction', 'csr_study_objectives', 'csr_investigational_plan', 'csr_study_patients', 'csr_efficacy_evaluation', 'csr_safety_evaluation', 'csr_discussion_conclusions',
                      'knowledge_base', 'generate_protocol', 'general_assistance', 'conversation_summary', name='agenttype', schema='my_trials', create_type=False)
    agent_section_type = ENUM('section', 'knowledge_base', 'general', 'benchmarking', 'delta', 'regulatory', 'medical_writing', name='agentsectiontype', schema='my_trials', create_type=False)
    conversation_status = ENUM('initializing', 'in_progress', 'active', 'draft_ready', 'pending_approval', 'approved', 'rejected', name='conversationstatus', schema='my_trials', create_type=False)
    knowledge_base_type = ENUM('internal', 'external', 'clinical_trials_gov', 'research_agent', 'protocol_specific', name='knowledgebasetype', schema='my_trials', create_type=False)
    knowledge_base_scope = ENUM('global', 'protocol', name='knowledgebasescope', schema='my_trials', create_type=False)

    # Create agent_model_list table - exact match to AgentModelList model
    create_table_safely('agent_model_list',
    [
        sa.Column('id', sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column('model_name', sa.String(255), nullable=False),
        sa.Column('model_provider', sa.String(255), nullable=False),
        sa.Column('model_path', sa.String(512), nullable=False),
        sa.Column('max_tokens', sa.Integer(), nullable=True),
        sa.Column('max_output_tokens', sa.Integer(), nullable=True),
        sa.Column('supports_tools', sa.Boolean(), server_default='true', nullable=True),
        sa.Column('supports_streaming', sa.Boolean(), server_default='true', nullable=True),
        sa.Column('cost_per_input_token', sa.Float(), nullable=True),
        sa.Column('cost_per_output_token', sa.Float(), nullable=True),
        sa.Column('is_active', sa.Boolean(), server_default='true', nullable=True),
        sa.Column('config', postgresql.JSONB(), server_default='{}', nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('created_by', sa.BigInteger(), nullable=True),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_by', sa.BigInteger(), nullable=True),
    ],
    [
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('model_name', 'model_provider', name='uq_agent_model_name_provider'),
    ],
        schema='my_trials'
    )

    # Create agent_master table - exact match to AgentMaster model
    create_table_safely('agent_master',
    [
        sa.Column('id', sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column('agent_type', agent_type, nullable=False, unique=True),
        sa.Column('agent_name', sa.String(255), nullable=False),
        sa.Column('agent_description', sa.Text(), nullable=True),
        sa.Column('default_system_prompt', sa.Text(), nullable=True),
        sa.Column('default_model_id', sa.BigInteger(), sa.ForeignKey('my_trials.agent_model_list.id', ondelete='SET NULL'), nullable=True),
        sa.Column('default_temperature', sa.Float(), server_default='0', nullable=True),
        sa.Column('default_max_tokens', sa.Integer(), server_default='100000', nullable=True),
        sa.Column('is_active', sa.Boolean(), server_default='true', nullable=True),
        sa.Column('agent_config', postgresql.JSONB(), server_default='{}', nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('created_by', sa.BigInteger(), nullable=True),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_by', sa.BigInteger(), nullable=True),
    ],
    [
        sa.PrimaryKeyConstraint('id'),
        sa.ForeignKeyConstraint(['default_model_id'], ['my_trials.agent_model_list.id'], ondelete='SET NULL'),
        sa.UniqueConstraint('agent_name', name='uq_agent_master'),
    ],
        schema='my_trials'
    )

    create_table_safely('section_agent_settings',
    [
        sa.Column('id', sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column('deliverable_id', sa.BigInteger(), sa.ForeignKey('my_trials.my_trials_deliverables.id', ondelete='CASCADE'), nullable=False),
        sa.Column('section_id', sa.BigInteger(), sa.ForeignKey('my_trials.section_list.id', ondelete='CASCADE'), nullable=False),
        sa.Column('agent_master_id', sa.BigInteger(), sa.ForeignKey('my_trials.agent_master.id', ondelete='CASCADE'), nullable=False),
        sa.Column('instance_description', sa.Text(), nullable=True),
        sa.Column('system_prompt', sa.Text(), nullable=True),
        sa.Column('model_id', sa.BigInteger(), sa.ForeignKey('my_trials.agent_model_list.id', ondelete='SET NULL'), nullable=True),
        sa.Column('max_tokens', sa.Integer(), nullable=True),
        sa.Column('max_output_tokens', sa.Integer(), nullable=True),
        sa.Column('temperature', sa.Float(), nullable=True),
        sa.Column('instance_config', postgresql.JSONB(), server_default='{}', nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('created_by', sa.BigInteger(), nullable=True),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_by', sa.BigInteger(), nullable=True),
    ],
    [
        sa.PrimaryKeyConstraint('id'),
        sa.ForeignKeyConstraint(['deliverable_id'], ['my_trials.my_trials_deliverables.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['section_id'], ['my_trials.section_list.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['agent_master_id'], ['my_trials.agent_master.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['model_id'], ['my_trials.agent_model_list.id'], ondelete='SET NULL'),
        sa.UniqueConstraint('deliverable_id', 'section_id', name='uq_section_agent_settings'),
    ],
        schema='my_trials'
    )

    create_table_safely('conversations',
    [
        sa.Column('id', sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column('deliverable_id', sa.BigInteger(), sa.ForeignKey('my_trials.my_trials_deliverables.id', ondelete='CASCADE'), nullable=False),
        sa.Column('section_id', sa.BigInteger(), sa.ForeignKey('my_trials.section_list.id', ondelete='CASCADE'), nullable=False),
        sa.Column('agent_settings_id', sa.BigInteger(), sa.ForeignKey('my_trials.section_agent_settings.id', ondelete='CASCADE'), nullable=False),
        sa.Column('user_id', sa.BigInteger(), sa.ForeignKey('users.users.id', ondelete='CASCADE'), nullable=False),
        sa.Column('title', sa.String(255), nullable=True),
        sa.Column('status', conversation_status, server_default='active', nullable=True),
        sa.Column('max_context_length', sa.Integer(), server_default='100000', nullable=True),
        sa.Column('temperature', sa.Float(), server_default='0', nullable=True),
        sa.Column('message_count', sa.Integer(), server_default='0', nullable=True),
        sa.Column('total_tokens', sa.Integer(), server_default='0', nullable=True),
        sa.Column('last_summary_message_id', sa.BigInteger(), nullable=True),
        sa.Column('chat_metadata', postgresql.JSONB(), server_default='{}', nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('created_by', sa.BigInteger(), nullable=True),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_by', sa.BigInteger(), nullable=True),
    ],
    [
        sa.PrimaryKeyConstraint('id'),
        sa.ForeignKeyConstraint(['deliverable_id'], ['my_trials.my_trials_deliverables.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['section_id'], ['my_trials.section_list.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['agent_settings_id'], ['my_trials.section_agent_settings.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['user_id'], ['users.users.id'], ondelete='CASCADE'),
    ],
        schema='my_trials'
    )

    # Create conversation_messages table - exact match to ConversationMessage model
    create_table_safely('conversation_messages',
    [
        sa.Column('id', sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column('conversation_id', sa.BigInteger(), sa.ForeignKey('my_trials.conversations.id', ondelete='CASCADE'), nullable=False),
        sa.Column('role', sa.String(20), nullable=False),
        sa.Column('content', sa.Text(), nullable=False),
        sa.Column('token_count', sa.Integer(), nullable=True),
        sa.Column('model_id', sa.BigInteger(), sa.ForeignKey('my_trials.agent_model_list.id', ondelete='SET NULL'), nullable=False),
        sa.Column('parent_message_id', sa.BigInteger(), sa.ForeignKey('my_trials.conversation_messages.id', ondelete='SET NULL'), nullable=True),
        sa.Column('is_current', sa.Boolean(), server_default='true', nullable=True),
        sa.Column('is_edited', sa.Boolean(), server_default='false', nullable=True),
        sa.Column('edit_history', postgresql.JSONB(), server_default='{}', nullable=True),
        sa.Column('additional_metadata', postgresql.JSONB(), server_default='{}', nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('created_by', sa.BigInteger(), nullable=True),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_by', sa.BigInteger(), nullable=True),
    ],
    [
        sa.PrimaryKeyConstraint('id'),
        sa.ForeignKeyConstraint(['conversation_id'], ['my_trials.conversations.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['model_id'], ['my_trials.agent_model_list.id'], ondelete='SET NULL'),
        sa.ForeignKeyConstraint(['parent_message_id'], ['my_trials.conversation_messages.id'], ondelete='SET NULL'),
    ],
        schema='my_trials'
    )

    # Create conversation_summaries table - exact match to ConversationSummary model
    create_table_safely('conversation_summaries',
    [
        sa.Column('id', sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column('conversation_id', sa.BigInteger(), sa.ForeignKey('my_trials.conversations.id', ondelete='CASCADE'), nullable=False),
        sa.Column('summary_type', sa.String(50), nullable=False),
        sa.Column('content', sa.Text(), nullable=False),
        sa.Column('key_topics', postgresql.JSONB(), server_default='{}', nullable=True),
        sa.Column('important_facts', postgresql.JSONB(), server_default='{}', nullable=True),
        sa.Column('user_preferences', postgresql.JSONB(), server_default='{}', nullable=True),
        sa.Column('start_message_id', sa.BigInteger(), sa.ForeignKey('my_trials.conversation_messages.id', ondelete='SET NULL'), nullable=False),
        sa.Column('end_message_id', sa.BigInteger(), sa.ForeignKey('my_trials.conversation_messages.id', ondelete='SET NULL'), nullable=False),
        sa.Column('message_count', sa.Integer(), nullable=False),
        sa.Column('token_count', sa.Integer(), nullable=False),
        sa.Column('version', sa.Integer(), server_default='1', nullable=True),
        sa.Column('additional_metadata', postgresql.JSONB(), server_default='{}', nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('created_by', sa.BigInteger(), nullable=True),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_by', sa.BigInteger(), nullable=True),
    ],
    [
        sa.PrimaryKeyConstraint('id'),
        sa.ForeignKeyConstraint(['conversation_id'], ['my_trials.conversations.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['start_message_id'], ['my_trials.conversation_messages.id'], ondelete='SET NULL'),
        sa.ForeignKeyConstraint(['end_message_id'], ['my_trials.conversation_messages.id'], ondelete='SET NULL'),
    ],
        schema='my_trials'
    )
    
    # Add foreign key constraint for last_summary_message_id in conversations
    create_foreign_key_safely(
        'fk_conversations_last_summary_message_id',
        'conversations', 'conversation_summaries',
        ['last_summary_message_id'], ['id'],
        ondelete='SET NULL',
        source_schema='my_trials',
        referent_schema='my_trials'
    )

    # Create shared_conversations table - exact match to SharedConversation model
    create_table_safely('shared_conversations',
    [
        sa.Column('id', sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column('deliverable_id', sa.BigInteger(), sa.ForeignKey('my_trials.my_trials_deliverables.id', ondelete='CASCADE'), nullable=False),
        sa.Column('section_id', sa.BigInteger(), sa.ForeignKey('my_trials.section_list.id', ondelete='CASCADE'), nullable=True),
        sa.Column('agent_settings_id', sa.BigInteger(), sa.ForeignKey('my_trials.section_agent_settings.id', ondelete='CASCADE'), nullable=True),
        sa.Column('title', sa.String(255), nullable=True),
        sa.Column('status', conversation_status, server_default='active', nullable=True),
        sa.Column('is_public', sa.Boolean(), server_default='true', nullable=True),
        sa.Column('share_token', sa.String(255), nullable=True),
        sa.Column('max_context_length', sa.Integer(), server_default='100000', nullable=True),
        sa.Column('temperature', sa.Float(), server_default='0', nullable=True),
        sa.Column('message_count', sa.Integer(), server_default='0', nullable=True),
        sa.Column('total_tokens', sa.Integer(), server_default='0', nullable=True),
        sa.Column('last_summary_message_id', sa.BigInteger(), nullable=True),
        sa.Column('chat_metadata', postgresql.JSONB(), server_default='{}', nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('created_by', sa.BigInteger(), nullable=True),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_by', sa.BigInteger(), nullable=True),
    ],
    [
        sa.PrimaryKeyConstraint('id'),
        sa.ForeignKeyConstraint(['deliverable_id'], ['my_trials.my_trials_deliverables.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['section_id'], ['my_trials.section_list.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['agent_settings_id'], ['my_trials.section_agent_settings.id'], ondelete='CASCADE'),
        sa.UniqueConstraint('share_token', name='uq_shared_conversation_share_token'),
    ],
        schema='my_trials'
    )

    # Create shared_conversation_messages table - exact match to SharedConversationMessage model
    create_table_safely('shared_conversation_messages',
    [
        sa.Column('id', sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column('conversation_id', sa.BigInteger(), sa.ForeignKey('my_trials.shared_conversations.id', ondelete='CASCADE'), nullable=False),
        sa.Column('role', sa.String(20), nullable=False),
        sa.Column('content', sa.Text(), nullable=False),
        sa.Column('token_count', sa.Integer(), nullable=True),
        sa.Column('model_id', sa.BigInteger(), sa.ForeignKey('my_trials.agent_model_list.id', ondelete='SET NULL'), nullable=False),
        sa.Column('parent_message_id', sa.BigInteger(), sa.ForeignKey('my_trials.shared_conversation_messages.id', ondelete='SET NULL'), nullable=True),
        sa.Column('is_current', sa.Boolean(), server_default='true', nullable=True),
        sa.Column('is_edited', sa.Boolean(), server_default='false', nullable=True),
        sa.Column('edit_history', postgresql.JSONB(), server_default='{}', nullable=True),
        sa.Column('additional_metadata', postgresql.JSONB(), server_default='{}', nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('created_by', sa.BigInteger(), nullable=True),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_by', sa.BigInteger(), nullable=True),
    ],
    [
        sa.PrimaryKeyConstraint('id'),
        sa.ForeignKeyConstraint(['conversation_id'], ['my_trials.shared_conversations.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['model_id'], ['my_trials.agent_model_list.id'], ondelete='SET NULL'),
        sa.ForeignKeyConstraint(['parent_message_id'], ['my_trials.shared_conversation_messages.id'], ondelete='SET NULL'),
    ],
        schema='my_trials'
    )

    # Create shared_conversation_summaries table - exact match to SharedConversationSummary model
    create_table_safely('shared_conversation_summaries',
    [
        sa.Column('id', sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column('conversation_id', sa.BigInteger(), sa.ForeignKey('my_trials.shared_conversations.id', ondelete='CASCADE'), nullable=False),
        sa.Column('summary_type', sa.String(50), nullable=False),
        sa.Column('content', sa.Text(), nullable=False),
        sa.Column('key_topics', postgresql.JSONB(), server_default='{}', nullable=True),
        sa.Column('important_facts', postgresql.JSONB(), server_default='{}', nullable=True),
        sa.Column('user_preferences', postgresql.JSONB(), server_default='{}', nullable=True),
        sa.Column('start_message_id', sa.BigInteger(), sa.ForeignKey('my_trials.shared_conversation_messages.id', ondelete='SET NULL'), nullable=False),
        sa.Column('end_message_id', sa.BigInteger(), sa.ForeignKey('my_trials.shared_conversation_messages.id', ondelete='SET NULL'), nullable=False),
        sa.Column('message_count', sa.Integer(), nullable=False),
        sa.Column('token_count', sa.Integer(), nullable=False),
        sa.Column('version', sa.Integer(), server_default='1', nullable=True),
        sa.Column('additional_metadata', postgresql.JSONB(), server_default='{}', nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('created_by', sa.BigInteger(), nullable=True),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_by', sa.BigInteger(), nullable=True),
    ],
    [
        sa.PrimaryKeyConstraint('id'),
        sa.ForeignKeyConstraint(['conversation_id'], ['my_trials.shared_conversations.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['start_message_id'], ['my_trials.shared_conversation_messages.id'], ondelete='SET NULL'),
        sa.ForeignKeyConstraint(['end_message_id'], ['my_trials.shared_conversation_messages.id'], ondelete='SET NULL'),
    ],
        schema='my_trials'
    )

    # Add foreign key constraint for last_summary_message_id in shared_conversations
    create_foreign_key_safely(
        'fk_shared_conversations_last_summary_message_id',
        'shared_conversations', 'shared_conversation_summaries',
        ['last_summary_message_id'], ['id'],
        ondelete='SET NULL',
        source_schema='my_trials',
        referent_schema='my_trials'
    )

    # Create agent_states table - supports both regular and shared conversations
    create_table_safely('agent_states',
    [
        sa.Column('id', sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column('section_id', sa.BigInteger(), sa.ForeignKey('my_trials.section_list.id', ondelete='CASCADE'), nullable=True),
        sa.Column('conversation_id', sa.BigInteger(), sa.ForeignKey('my_trials.conversations.id', ondelete='CASCADE'), nullable=True),
        sa.Column('gathered_information', postgresql.JSONB(), server_default='{}', nullable=True),
        sa.Column('completeness_score', sa.Integer(), nullable=True),
        sa.Column('missing_elements', postgresql.JSONB(), server_default='{}', nullable=True),
        sa.Column('conversation_summary', sa.Text(), nullable=True),
        sa.Column('ready_for_finalization', sa.Boolean(), server_default='false', nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('created_by', sa.BigInteger(), nullable=True),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_by', sa.BigInteger(), nullable=True),
    ],
    [
        sa.PrimaryKeyConstraint('id'),
        sa.ForeignKeyConstraint(['section_id'], ['my_trials.section_list.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['conversation_id'], ['my_trials.conversations.id'], ondelete='CASCADE'),
        sa.UniqueConstraint('section_id', 'conversation_id', name='uq_agent_state'),
    ],
        schema='my_trials'
    )

    # =========================================================================================
    # KNOWLEDGE BASE TABLES (NEW REFACTORED STRUCTURE)
    # =========================================================================================

    # kb_research_agent - stores content from Research Agent (shared across all protocols/orgs)
    create_table_safely('kb_research_agent',
    [
        sa.Column('id', sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column('source_id_hash', sa.String(255), nullable=False),
        sa.Column('source_url', sa.Text(), nullable=False),
        sa.Column('source_content_hash', sa.String(64), nullable=False),
        sa.Column('content', sa.Text(), nullable=True),
        sa.Column('summary', sa.Text(), nullable=True),
        sa.Column('title', sa.String(512), nullable=True),
        sa.Column('additional_metadata', postgresql.JSONB(), server_default='{}', nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('created_by', sa.BigInteger(), nullable=True),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_by', sa.BigInteger(), nullable=True),
    ],
    [
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('source_content_hash', name='uq_kb_research_agent_hash'),
    ],
        schema='my_trials'
    )

    # kb_research_agent_embeddings
    create_table_safely('kb_research_agent_embeddings',
    [
        sa.Column('id', sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column('kb_research_agent_id', sa.BigInteger(), sa.ForeignKey('my_trials.kb_research_agent.id', ondelete='CASCADE'), nullable=False),
        sa.Column('embedding_type', sa.String(50), server_default='summary', nullable=False),
        sa.Column('chunk_index', sa.Integer(), nullable=True),
        sa.Column('text_content', sa.Text(), nullable=False),
        sa.Column('content_token_length', sa.Integer(), nullable=True),
        sa.Column('embedding', Vector(1536), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('created_by', sa.BigInteger(), nullable=True),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_by', sa.BigInteger(), nullable=True),
    ],
    [
        sa.PrimaryKeyConstraint('id'),
        sa.ForeignKeyConstraint(['kb_research_agent_id'], ['my_trials.kb_research_agent.id'], ondelete='CASCADE'),
    ],
        schema='my_trials'
    )

    # my_trials_data_hub - organization-specific private documents
    create_table_safely('my_trials_data_hub',
    [
        sa.Column('id', sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column('org_id', sa.BigInteger(), sa.ForeignKey('users.organizations.id', ondelete='CASCADE'), nullable=False),
        sa.Column('trial_id', sa.BigInteger(), sa.ForeignKey('my_trials.my_trials.id', ondelete='CASCADE'), nullable=False),
        sa.Column('source_id_hash', sa.String(255), nullable=False),
        sa.Column('s3_url', sa.Text(), nullable=False),
        sa.Column('source_content_hash', sa.String(64), nullable=False),
        sa.Column('content', sa.Text(), nullable=True),
        sa.Column('summary', sa.Text(), nullable=True),
        sa.Column('title', sa.String(512), nullable=True),
        sa.Column('file_name', sa.String(512), nullable=True),
        sa.Column('file_type', sa.String(50), nullable=True),
        sa.Column('file_size_bytes', sa.BigInteger(), nullable=True),
        sa.Column('category', sa.String(255), nullable=True),
        sa.Column('source', sa.String(255), nullable=True),
        sa.Column('tags', postgresql.ARRAY(sa.String()), server_default='{}', nullable=True),
        sa.Column('notes', sa.Text(), nullable=True),
        sa.Column('additional_metadata', postgresql.JSONB(), server_default='{}', nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('created_by', sa.BigInteger(), nullable=True),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_by', sa.BigInteger(), nullable=True),
    ],
    [
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('org_id', 'source_content_hash', name='uq_data_hub_content_hash'),
        sa.ForeignKeyConstraint(['org_id'], ['users.organizations.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['trial_id'], ['my_trials.my_trials.id'], ondelete='CASCADE'),
    ],
        schema='my_trials'
    )

    # my_trials_data_hub_embeddings
    create_table_safely('my_trials_data_hub_embeddings',
    [
        sa.Column('id', sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column('data_hub_id', sa.BigInteger(), sa.ForeignKey('my_trials.my_trials_data_hub.id', ondelete='CASCADE'), nullable=False),
        sa.Column('embedding_type', sa.String(50), server_default='summary', nullable=False),
        sa.Column('chunk_index', sa.Integer(), nullable=True),
        sa.Column('text_content', sa.Text(), nullable=False),
        sa.Column('content_token_length', sa.Integer(), nullable=True),
        sa.Column('embedding', Vector(1536), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('created_by', sa.BigInteger(), nullable=True),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_by', sa.BigInteger(), nullable=True),
    ],
    [
        sa.PrimaryKeyConstraint('id'),
        sa.ForeignKeyConstraint(['data_hub_id'], ['my_trials.my_trials_data_hub.id'], ondelete='CASCADE'),
    ],
        schema='my_trials'
    )

    # my_trials_data_hub_deliverables - junction table for many-to-many relationship
    create_table_safely('my_trials_data_hub_deliverables',
    [
        sa.Column('id', sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column('data_hub_id', sa.BigInteger(), sa.ForeignKey('my_trials.my_trials_data_hub.id', ondelete='CASCADE'), nullable=False),
        sa.Column('deliverable_id', sa.BigInteger(), sa.ForeignKey('my_trials.my_trials_deliverables.id', ondelete='CASCADE'), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('created_by', sa.BigInteger(), nullable=True),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_by', sa.BigInteger(), nullable=True),
    ],
    [
        sa.PrimaryKeyConstraint('id'),
        sa.ForeignKeyConstraint(['data_hub_id'], ['my_trials.my_trials_data_hub.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['deliverable_id'], ['my_trials.my_trials_deliverables.id'], ondelete='CASCADE'),
        sa.UniqueConstraint('data_hub_id', 'deliverable_id', name='uq_data_hub_deliverable'),
    ],
        schema='my_trials'
    )

    # knowledge_base - protocol-level knowledge base entries (references to content)
    # Note: This is the NEW structure - replaces old knowledge_base table
    create_table_safely('knowledge_base',
    [
        sa.Column('id', sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column('deliverable_id', sa.BigInteger(), sa.ForeignKey('my_trials.my_trials_deliverables.id', ondelete='CASCADE'), nullable=False),
        sa.Column('type', knowledge_base_type, nullable=False),
        sa.Column('scope', knowledge_base_scope, server_default='protocol', nullable=False),
        sa.Column('kb_research_agent_id', sa.BigInteger(), sa.ForeignKey('my_trials.kb_research_agent.id', ondelete='CASCADE'), nullable=True),
        sa.Column('ctgov_content_id', sa.BigInteger(), sa.ForeignKey('ctgov.ctgov_content.id', ondelete='CASCADE'), nullable=True),
        sa.Column('my_trials_data_hub_id', sa.BigInteger(), sa.ForeignKey('my_trials.my_trials_data_hub.id', ondelete='CASCADE'), nullable=True),
        sa.Column('is_active', sa.Boolean(), server_default='true', nullable=False),
        sa.Column('tags', postgresql.ARRAY(sa.String()), server_default='{}', nullable=False),
        sa.Column('notes', sa.Text(), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('created_by', sa.BigInteger(), nullable=True),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_by', sa.BigInteger(), nullable=True),
    ],
    [
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('deliverable_id', 'kb_research_agent_id', name='uq_kb_protocol_research_agent'),
        sa.UniqueConstraint('deliverable_id', 'ctgov_content_id', name='uq_kb_protocol_ctgov'),
        sa.ForeignKeyConstraint(['deliverable_id'], ['my_trials.my_trials_deliverables.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['kb_research_agent_id'], ['my_trials.kb_research_agent.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['ctgov_content_id'], ['ctgov.ctgov_content.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['my_trials_data_hub_id'], ['my_trials.my_trials_data_hub.id'], ondelete='CASCADE'),
    ],
        schema='my_trials'
    )

    # kb_research_agent_results - tracks research agent search results per conversation
    create_table_safely('kb_research_agent_results',
    [
        sa.Column('id', sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column('deliverable_id', sa.BigInteger(), sa.ForeignKey('my_trials.my_trials_deliverables.id', ondelete='CASCADE'), nullable=False),
        sa.Column('conversation_id', sa.BigInteger(), nullable=False),
        sa.Column('title', sa.String(512), nullable=False),
        sa.Column('url', sa.Text(), nullable=False),
        sa.Column('snippet', sa.Text(), nullable=True),
        sa.Column('date', sa.String(50), nullable=True),
        sa.Column('in_kb', sa.Boolean(), server_default='false', nullable=False),
        sa.Column('kb_research_agent_id', sa.BigInteger(), sa.ForeignKey('my_trials.kb_research_agent.id', ondelete='SET NULL'), nullable=True),
        sa.Column('search_query', sa.Text(), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('created_by', sa.BigInteger(), nullable=True),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_by', sa.BigInteger(), nullable=True),
    ],
    [
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('deliverable_id', 'conversation_id', 'url', name='uq_kb_research_agent_results'),
        sa.ForeignKeyConstraint(['deliverable_id'], ['my_trials.my_trials_deliverables.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['kb_research_agent_id'], ['my_trials.kb_research_agent.id'], ondelete='SET NULL'),
    ],
        schema='my_trials'
    )


def downgrade() -> None:
    # Drop new knowledge base tables
    op.drop_table('kb_research_agent_results', schema='my_trials')
    op.drop_table('knowledge_base', schema='my_trials')
    op.drop_table('my_trials_data_hub_deliverables', schema='my_trials')
    op.drop_table('my_trials_data_hub_embeddings', schema='my_trials')
    op.drop_table('my_trials_data_hub', schema='my_trials')
    op.drop_table('kb_research_agent_embeddings', schema='my_trials')
    op.drop_table('kb_research_agent', schema='my_trials')
    
    # Drop agent and conversation tables
    op.drop_table('agent_states', schema='my_trials')
    op.drop_table('shared_conversation_summaries', schema='my_trials')
    op.drop_table('shared_conversation_messages', schema='my_trials')
    op.drop_table('shared_conversations', schema='my_trials')
    op.drop_table('conversation_summaries', schema='my_trials')
    op.drop_table('conversation_messages', schema='my_trials')
    op.drop_table('conversations', schema='my_trials')
    op.drop_table('section_agent_settings', schema='my_trials')
    op.drop_table('agent_master', schema='my_trials')
    op.drop_table('agent_model_list', schema='my_trials')
    op.drop_table('section_agent_settings', schema='my_trials')
    op.drop_table('agent_master', schema='my_trials')
    op.drop_table('agent_model_list', schema='my_trials')
