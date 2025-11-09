"""protocol agents

Revision ID: ba33c96256bc
Revises: c87f0971578d
Create Date: 2025-09-26 11:36:10.430868

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

from sqlalchemy.dialects import postgresql
from sqlalchemy.dialects.postgresql import ENUM
from common.utils.utils_alembic import create_table_safely, create_foreign_key_safely


# revision identifiers, used by Alembic.
revision: str = 'ba33c96256bc'
down_revision: Union[str, None] = 'c87f0971578d'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # Create ENUM references for use in tables (enums already exist from schema file)
    agent_type = ENUM('objectives_endpoints', 'study_design', 'eligibility_criteria', 'study_intervention', 'schedule_activities', 'statistical_considerations', 'knowledge_base', 'generate_protocol', 'general_assistance', 'conversation_summary', name='agenttype', schema='protocol', create_type=False)
    agent_section_type = ENUM('section', 'knowledge_base', 'general', 'benchmarking', 'delta', 'regulatory', 'medical_writing', name='agentsectiontype', schema='protocol', create_type=False)
    conversation_status = ENUM('active', 'draft_ready', 'pending_approval', 'approved', 'rejected', name='conversationstatus', schema='protocol', create_type=False)
    knowledge_base_type = ENUM('internal', 'external', 'clinical_trials_gov', 'research_agent', 'protocol_specific', name='knowledgebasetype', schema='protocol', create_type=False)
    knowledge_base_scope = ENUM('global', 'protocol', name='knowledgebasescope', schema='protocol', create_type=False)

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
        schema='protocol'
    )

    # Create agent_master table - exact match to AgentMaster model
    create_table_safely('agent_master',
    [
        sa.Column('id', sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column('agent_type', agent_type, nullable=False, unique=True),
        sa.Column('agent_name', sa.String(255), nullable=False),
        sa.Column('agent_description', sa.Text(), nullable=True),
        sa.Column('default_system_prompt', sa.Text(), nullable=True),
        sa.Column('default_model_id', sa.BigInteger(), sa.ForeignKey('protocol.agent_model_list.id', ondelete='SET NULL'), nullable=True),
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
        sa.ForeignKeyConstraint(['default_model_id'], ['protocol.agent_model_list.id'], ondelete='SET NULL'),
        sa.UniqueConstraint('agent_name', name='uq_agent_master'),
    ],
        schema='protocol'
    )

    create_table_safely('section_agent_settings',
    [
        sa.Column('id', sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column('protocol_id', sa.BigInteger(), sa.ForeignKey('protocol.my_protocols.id', ondelete='CASCADE'), nullable=False),
        sa.Column('section_id', sa.BigInteger(), sa.ForeignKey('protocol.section_list.id', ondelete='CASCADE'), nullable=False),
        sa.Column('agent_master_id', sa.BigInteger(), sa.ForeignKey('protocol.agent_master.id', ondelete='CASCADE'), nullable=False),
        sa.Column('instance_description', sa.Text(), nullable=True),
        sa.Column('system_prompt', sa.Text(), nullable=True),
        sa.Column('model_id', sa.BigInteger(), sa.ForeignKey('protocol.agent_model_list.id', ondelete='SET NULL'), nullable=True),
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
        sa.ForeignKeyConstraint(['protocol_id'], ['protocol.my_protocols.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['section_id'], ['protocol.section_list.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['agent_master_id'], ['protocol.agent_master.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['model_id'], ['protocol.agent_model_list.id'], ondelete='SET NULL'),
        sa.UniqueConstraint('protocol_id', 'section_id', name='uq_section_agent_settings'),
    ],
        schema='protocol'
    )

    create_table_safely('conversations',
    [
        sa.Column('id', sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column('protocol_id', sa.BigInteger(), sa.ForeignKey('protocol.my_protocols.id', ondelete='CASCADE'), nullable=False),
        sa.Column('section_id', sa.BigInteger(), sa.ForeignKey('protocol.section_list.id', ondelete='CASCADE'), nullable=False),
        sa.Column('agent_settings_id', sa.BigInteger(), sa.ForeignKey('protocol.section_agent_settings.id', ondelete='CASCADE'), nullable=False),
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
        sa.ForeignKeyConstraint(['protocol_id'], ['protocol.my_protocols.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['section_id'], ['protocol.section_list.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['agent_settings_id'], ['protocol.section_agent_settings.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['user_id'], ['users.users.id'], ondelete='CASCADE'),
    ],
        schema='protocol'
    )

    # Create conversation_messages table - exact match to ConversationMessage model
    create_table_safely('conversation_messages',
    [
        sa.Column('id', sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column('conversation_id', sa.BigInteger(), sa.ForeignKey('protocol.conversations.id', ondelete='CASCADE'), nullable=False),
        sa.Column('role', sa.String(20), nullable=False),
        sa.Column('content', sa.Text(), nullable=False),
        sa.Column('token_count', sa.Integer(), nullable=True),
        sa.Column('model_id', sa.BigInteger(), sa.ForeignKey('protocol.agent_model_list.id', ondelete='SET NULL'), nullable=False),
        sa.Column('parent_message_id', sa.BigInteger(), sa.ForeignKey('protocol.conversation_messages.id', ondelete='SET NULL'), nullable=True),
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
        sa.ForeignKeyConstraint(['conversation_id'], ['protocol.conversations.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['model_id'], ['protocol.agent_model_list.id'], ondelete='SET NULL'),
        sa.ForeignKeyConstraint(['parent_message_id'], ['protocol.conversation_messages.id'], ondelete='SET NULL'),
    ],
        schema='protocol'
    )

    # Create conversation_summaries table - exact match to ConversationSummary model
    create_table_safely('conversation_summaries',
    [
        sa.Column('id', sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column('conversation_id', sa.BigInteger(), sa.ForeignKey('protocol.conversations.id', ondelete='CASCADE'), nullable=False),
        sa.Column('summary_type', sa.String(50), nullable=False),
        sa.Column('content', sa.Text(), nullable=False),
        sa.Column('key_topics', postgresql.JSONB(), server_default='{}', nullable=True),
        sa.Column('important_facts', postgresql.JSONB(), server_default='{}', nullable=True),
        sa.Column('user_preferences', postgresql.JSONB(), server_default='{}', nullable=True),
        sa.Column('start_message_id', sa.BigInteger(), sa.ForeignKey('protocol.conversation_messages.id', ondelete='SET NULL'), nullable=False),
        sa.Column('end_message_id', sa.BigInteger(), sa.ForeignKey('protocol.conversation_messages.id', ondelete='SET NULL'), nullable=False),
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
        sa.ForeignKeyConstraint(['conversation_id'], ['protocol.conversations.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['start_message_id'], ['protocol.conversation_messages.id'], ondelete='SET NULL'),
        sa.ForeignKeyConstraint(['end_message_id'], ['protocol.conversation_messages.id'], ondelete='SET NULL'),
    ],
        schema='protocol'
    )
    
    # Add foreign key constraint for last_summary_message_id in conversations
    create_foreign_key_safely(
        'fk_conversations_last_summary_message_id',
        'conversations', 'conversation_summaries',
        ['last_summary_message_id'], ['id'],
        ondelete='SET NULL',
        source_schema='protocol',
        referent_schema='protocol'
    )

    # Create knowledge_base table - exact match to KnowledgeBase model
    create_table_safely('knowledge_base',
    [
        sa.Column('id', sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column('scope', knowledge_base_scope, server_default='protocol', nullable=False),
        sa.Column('protocol_id', sa.BigInteger(), sa.ForeignKey('protocol.my_protocols.id', ondelete='CASCADE'), nullable=True),
        sa.Column('type', knowledge_base_type, nullable=False),
        sa.Column('source_id', sa.String(255), nullable=False),
        sa.Column('source_type', sa.String(100), nullable=False),
        sa.Column('title', sa.String(512), nullable=True),
        sa.Column('s3_url', sa.Text(), nullable=True),
        sa.Column('source_url', sa.Text(), nullable=True),
        sa.Column('is_active', sa.Boolean(), server_default='true', nullable=True),
        sa.Column('research_context', postgresql.JSONB(), server_default='{}', nullable=True),
        sa.Column('tags', sa.ARRAY(sa.String()), server_default='{}', nullable=False),
        sa.Column('notes', sa.Text(), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('created_by', sa.BigInteger(), nullable=True),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_by', sa.BigInteger(), nullable=True),
    ],
    [
        sa.PrimaryKeyConstraint('id'),
        sa.ForeignKeyConstraint(['protocol_id'], ['protocol.my_protocols.id'], ondelete='CASCADE'),
        sa.UniqueConstraint('source_id', 'source_type', 'scope', 'protocol_id', name='uq_kb_source_scope'),
    ],
        schema='protocol'
    )

    # Create knowledge_base_research_queries table - exact match to ResearchQuery model
    create_table_safely('knowledge_base_research_queries',
    [
        sa.Column('id', sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column('query_text', sa.Text(), nullable=False),
        sa.Column('source_type', sa.String(100), nullable=False),
        sa.Column('results_count', sa.Integer(), nullable=True),
        sa.Column('execution_time_ms', sa.Integer(), nullable=True),
        sa.Column('research_metadata', postgresql.JSONB(), server_default='{}', nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('created_by', sa.BigInteger(), nullable=True),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_by', sa.BigInteger(), nullable=True),
    ],
    [
        sa.PrimaryKeyConstraint('id'),
    ],
        schema='protocol'
    )

    # Create knowledge_base_agent_summaries table first (no dependencies on agent_results)
    create_table_safely('knowledge_base_agent_summaries',
    [
        sa.Column('id', sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column('protocol_id', sa.BigInteger(), sa.ForeignKey('protocol.my_protocols.id', ondelete='CASCADE'), nullable=False),
        sa.Column('summary', sa.Text(), nullable=False),
        sa.Column('agent_output', postgresql.JSONB(), server_default='{}', nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('created_by', sa.BigInteger(), nullable=True),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_by', sa.BigInteger(), nullable=True),
    ],
    [
        sa.PrimaryKeyConstraint('id'),
        sa.ForeignKeyConstraint(['protocol_id'], ['protocol.my_protocols.id'], ondelete='CASCADE'),
        sa.UniqueConstraint('protocol_id', 'summary', name='uq_kb_agent_summaries'),
    ],
        schema='protocol'
    )

    # Create knowledge_base_embeddings table
    create_table_safely('knowledge_base_embeddings',
    [
        sa.Column('id', sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column('knowledge_base_id', sa.BigInteger(), sa.ForeignKey('protocol.knowledge_base.id', ondelete='CASCADE'), nullable=False),
        sa.Column('content_token_length', sa.Integer(), nullable=True),
        sa.Column('embeddings', postgresql.ARRAY(sa.Float()), nullable=True),  # Using ARRAY instead of Vector for now
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('created_by', sa.BigInteger(), nullable=True),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_by', sa.BigInteger(), nullable=True),
    ],
    [
        sa.PrimaryKeyConstraint('id'),
        sa.ForeignKeyConstraint(['knowledge_base_id'], ['protocol.knowledge_base.id'], ondelete='CASCADE'),
    ],
        schema='protocol'
    )

    # Create knowledge_base_agent_results table - exact match to KnowledgeBaseAgentResults model
    create_table_safely('knowledge_base_agent_results',
    [
        sa.Column('id', sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column('protocol_id', sa.BigInteger(), sa.ForeignKey('protocol.my_protocols.id', ondelete='CASCADE'), nullable=False),
        sa.Column('conversation_id', sa.BigInteger(), nullable=True),
        sa.Column('title', sa.String(512), nullable=False),
        sa.Column('url', sa.Text(), nullable=True),
        sa.Column('date', sa.DateTime(timezone=True), nullable=False),
        sa.Column('summary', sa.Text(), nullable=True),
        sa.Column('in_kb', sa.Boolean(), server_default='false', nullable=False),
        sa.Column('summary_id', sa.BigInteger(), sa.ForeignKey('protocol.knowledge_base_agent_summaries.id', ondelete='CASCADE'), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('created_by', sa.BigInteger(), nullable=True),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_by', sa.BigInteger(), nullable=True),
    ],
    [
        sa.PrimaryKeyConstraint('id'),
        sa.ForeignKeyConstraint(['protocol_id'], ['protocol.my_protocols.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['summary_id'], ['protocol.knowledge_base_agent_summaries.id'], ondelete='CASCADE'),
        sa.UniqueConstraint('protocol_id', 'url', 'conversation_id', name='uq_kb_agent_results'),
    ],
        schema='protocol'
    )

    # Create knowledge_base_content table - exact match to KnowledgeBaseContent model
    create_table_safely('knowledge_base_content',
    [
        sa.Column('id', sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column('knowledge_base_id', sa.BigInteger(), sa.ForeignKey('protocol.knowledge_base.id', ondelete='CASCADE'), nullable=False),
        sa.Column('content', sa.Text(), nullable=True),
        sa.Column('summary', sa.Text(), nullable=True),
        sa.Column('structured_data', postgresql.JSONB(), server_default='{}', nullable=True),
        sa.Column('embedding_id', sa.BigInteger(), sa.ForeignKey('protocol.knowledge_base_embeddings.id', ondelete='SET NULL'), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('created_by', sa.BigInteger(), nullable=True),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_by', sa.BigInteger(), nullable=True),
    ],
    [
        sa.PrimaryKeyConstraint('id'),
        sa.ForeignKeyConstraint(['knowledge_base_id'], ['protocol.knowledge_base.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['embedding_id'], ['protocol.knowledge_base_embeddings.id'], ondelete='SET NULL'),
    ],
        schema='protocol'
    )

    # Create shared_conversations table - exact match to SharedConversation model
    create_table_safely('shared_conversations',
    [
        sa.Column('id', sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column('protocol_id', sa.BigInteger(), sa.ForeignKey('protocol.my_protocols.id', ondelete='CASCADE'), nullable=False),
        sa.Column('section_id', sa.BigInteger(), sa.ForeignKey('protocol.section_list.id', ondelete='CASCADE'), nullable=True),
        sa.Column('agent_settings_id', sa.BigInteger(), sa.ForeignKey('protocol.section_agent_settings.id', ondelete='CASCADE'), nullable=True),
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
        sa.ForeignKeyConstraint(['protocol_id'], ['protocol.my_protocols.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['section_id'], ['protocol.section_list.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['agent_settings_id'], ['protocol.section_agent_settings.id'], ondelete='CASCADE'),
        sa.UniqueConstraint('share_token', name='uq_shared_conversation_share_token'),
    ],
        schema='protocol'
    )

    # Create shared_conversation_messages table - exact match to SharedConversationMessage model
    create_table_safely('shared_conversation_messages',
    [
        sa.Column('id', sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column('conversation_id', sa.BigInteger(), sa.ForeignKey('protocol.shared_conversations.id', ondelete='CASCADE'), nullable=False),
        sa.Column('role', sa.String(20), nullable=False),
        sa.Column('content', sa.Text(), nullable=False),
        sa.Column('token_count', sa.Integer(), nullable=True),
        sa.Column('model_id', sa.BigInteger(), sa.ForeignKey('protocol.agent_model_list.id', ondelete='SET NULL'), nullable=False),
        sa.Column('parent_message_id', sa.BigInteger(), sa.ForeignKey('protocol.shared_conversation_messages.id', ondelete='SET NULL'), nullable=True),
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
        sa.ForeignKeyConstraint(['conversation_id'], ['protocol.shared_conversations.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['model_id'], ['protocol.agent_model_list.id'], ondelete='SET NULL'),
        sa.ForeignKeyConstraint(['parent_message_id'], ['protocol.shared_conversation_messages.id'], ondelete='SET NULL'),
    ],
        schema='protocol'
    )

    # Create shared_conversation_summaries table - exact match to SharedConversationSummary model
    create_table_safely('shared_conversation_summaries',
    [
        sa.Column('id', sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column('conversation_id', sa.BigInteger(), sa.ForeignKey('protocol.shared_conversations.id', ondelete='CASCADE'), nullable=False),
        sa.Column('summary_type', sa.String(50), nullable=False),
        sa.Column('content', sa.Text(), nullable=False),
        sa.Column('key_topics', postgresql.JSONB(), server_default='{}', nullable=True),
        sa.Column('important_facts', postgresql.JSONB(), server_default='{}', nullable=True),
        sa.Column('user_preferences', postgresql.JSONB(), server_default='{}', nullable=True),
        sa.Column('start_message_id', sa.BigInteger(), sa.ForeignKey('protocol.shared_conversation_messages.id', ondelete='SET NULL'), nullable=False),
        sa.Column('end_message_id', sa.BigInteger(), sa.ForeignKey('protocol.shared_conversation_messages.id', ondelete='SET NULL'), nullable=False),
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
        sa.ForeignKeyConstraint(['conversation_id'], ['protocol.shared_conversations.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['start_message_id'], ['protocol.shared_conversation_messages.id'], ondelete='SET NULL'),
        sa.ForeignKeyConstraint(['end_message_id'], ['protocol.shared_conversation_messages.id'], ondelete='SET NULL'),
    ],
        schema='protocol'
    )

    # Add foreign key constraint for last_summary_message_id in shared_conversations
    create_foreign_key_safely(
        'fk_shared_conversations_last_summary_message_id',
        'shared_conversations', 'shared_conversation_summaries',
        ['last_summary_message_id'], ['id'],
        ondelete='SET NULL',
        source_schema='protocol',
        referent_schema='protocol'
    )

    # Create agent_states table - supports both regular and shared conversations
    create_table_safely('agent_states',
    [
        sa.Column('id', sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column('section_id', sa.BigInteger(), sa.ForeignKey('protocol.section_list.id', ondelete='CASCADE'), nullable=True),
        sa.Column('conversation_id', sa.BigInteger(), sa.ForeignKey('protocol.conversations.id', ondelete='CASCADE'), nullable=True),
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
        sa.ForeignKeyConstraint(['section_id'], ['protocol.section_list.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['conversation_id'], ['protocol.conversations.id'], ondelete='CASCADE'),
        sa.UniqueConstraint('section_id', 'conversation_id', name='uq_agent_state'),
    ],
        schema='protocol'
    )


def downgrade() -> None:

    op.drop_table('agent_states', schema='protocol')
    op.drop_table('shared_conversation_summaries', schema='protocol')
    op.drop_table('shared_conversation_messages', schema='protocol')
    op.drop_table('shared_conversations', schema='protocol')
    op.drop_table('knowledge_base_content', schema='protocol')
    op.drop_table('knowledge_base_agent_results', schema='protocol')
    op.drop_table('knowledge_base_embeddings', schema='protocol')
    op.drop_table('knowledge_base_agent_summaries', schema='protocol')
    op.drop_table('knowledge_base_research_queries', schema='protocol')
    op.drop_table('knowledge_base', schema='protocol')
    op.drop_table('conversation_summaries', schema='protocol')
    op.drop_table('conversation_messages', schema='protocol')
    op.drop_table('conversations', schema='protocol')
    op.drop_table('section_agent_settings', schema='protocol')
    op.drop_table('agent_master', schema='protocol')
    op.drop_table('agent_model_list', schema='protocol')
