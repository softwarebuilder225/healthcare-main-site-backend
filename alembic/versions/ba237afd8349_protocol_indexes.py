"""protocol indexes

Revision ID: ba237afd8349
Revises: ba33c96256bc
Create Date: 2025-09-26 11:40:20.704358

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

from common.utils.utils_alembic import (create_index_if_not_exists, get_unique_constraints_and_indexes, 
                                        create_indexes_for_unique_constraints, create_lower_index_if_not_exists)

# revision identifiers, used by Alembic.
revision: str = 'ba237afd8349'
down_revision: Union[str, None] = 'ba33c96256bc'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    
    list_uq_idx = get_unique_constraints_and_indexes()

    # --------------------------------------------
    # Indexes for Protocol Schema - Core Tables
    # --------------------------------------------

    # my_protocols table indexes
    create_indexes_for_unique_constraints(list_uq_idx, 'my_protocols', 'protocol')
 
    # section_list table indexes
    create_indexes_for_unique_constraints(list_uq_idx, 'section_list', 'protocol')
    create_index_if_not_exists('idx_protocol_section_list_protocol_id', 'section_list', ['protocol_id'], 'protocol')
    create_index_if_not_exists('idx_protocol_section_list_section_type', 'section_list', ['section_type'], 'protocol')
    

    # protocol_trial_info table indexes
    create_indexes_for_unique_constraints(list_uq_idx, 'protocol_trial_info', 'protocol')
    
    # protocol_documents table indexes
    create_indexes_for_unique_constraints(list_uq_idx, 'protocol_documents', 'protocol')
    
    # protocol_team_members table indexes
    create_indexes_for_unique_constraints(list_uq_idx, 'protocol_team_members', 'protocol')
    create_index_if_not_exists('idx_protocol_team_members_protocol_id', 'protocol_team_members', ['protocol_id'], 'protocol')
    create_index_if_not_exists('idx_protocol_team_members_user_id', 'protocol_team_members', ['user_id'], 'protocol')
    
    # section_info table indexes
    create_indexes_for_unique_constraints(list_uq_idx, 'section_info', 'protocol')
    create_index_if_not_exists('idx_protocol_section_info_protocol_id', 'section_info', ['protocol_id'], 'protocol')
    create_index_if_not_exists('idx_protocol_section_info_section_id', 'section_info', ['section_id'], 'protocol')
    
    # --------------------------------------------
    # Indexes for Protocol Schema - Workflow Tables
    # --------------------------------------------

    # workflow_definitions table indexes
    create_indexes_for_unique_constraints(list_uq_idx, 'workflow_definitions', 'protocol')
    create_index_if_not_exists('idx_protocol_workflow_definitions_workflow_type', 'workflow_definitions', ['workflow_type'], 'protocol')

    # workflow_stages table indexes
    create_indexes_for_unique_constraints(list_uq_idx, 'workflow_stages', 'protocol')
    create_index_if_not_exists('idx_protocol_workflow_stages_workflow_definition_id', 'workflow_stages', ['workflow_definition_id'], 'protocol')

    # workflow_stage_instances table indexes
    create_indexes_for_unique_constraints(list_uq_idx, 'workflow_stage_instances', 'protocol')
    create_index_if_not_exists('idx_protocol_workflow_stage_instances_section_id', 'workflow_stage_instances', ['section_id'], 'protocol')
    create_index_if_not_exists('idx_protocol_workflow_stage_instances_workflow_stage_id', 'workflow_stage_instances', ['workflow_stage_id'], 'protocol')
    

    # section_content_versions table indexes
    create_indexes_for_unique_constraints(list_uq_idx, 'section_content_versions', 'protocol')
    create_index_if_not_exists('idx_protocol_section_content_versions_section_id', 'section_content_versions', ['section_id'], 'protocol')

    # section_content_comments table indexes
    create_indexes_for_unique_constraints(list_uq_idx, 'section_content_comments', 'protocol')
    create_index_if_not_exists('idx_protocol_section_content_comments_commenter_id', 'section_content_comments', ['commenter_id'], 'protocol')
    create_index_if_not_exists('idx_protocol_section_content_comments_is_resolved', 'section_content_comments', ['is_resolved'], 'protocol')
    create_index_if_not_exists('idx_protocol_section_content_comments_parent_comment_id', 'section_content_comments', ['parent_comment_id'], 'protocol')

    # section_comment_anchors table indexes
    create_indexes_for_unique_constraints(list_uq_idx, 'section_comment_anchors', 'protocol')
    create_index_if_not_exists('idx_protocol_section_comment_anchors_comment_id', 'section_comment_anchors', ['comment_id'], 'protocol')
    create_index_if_not_exists('idx_protocol_section_comment_anchors_content_version_id', 'section_comment_anchors', ['content_version_id'], 'protocol')
    
    # section_event_log table indexes
    create_indexes_for_unique_constraints(list_uq_idx, 'section_event_log', 'protocol')
    create_index_if_not_exists('idx_protocol_section_event_log_section_id', 'section_event_log', ['section_id'], 'protocol')
    create_index_if_not_exists('idx_protocol_section_event_log_content_version_id', 'section_event_log', ['content_version_id'], 'protocol')
    create_index_if_not_exists('idx_protocol_section_event_log_action', 'section_event_log', ['action'], 'protocol')
    create_index_if_not_exists('idx_protocol_section_event_log_user_id', 'section_event_log', ['user_id'], 'protocol')

    # --------------------------------------------
    # Indexes for Protocol Schema - Agent Tables
    # --------------------------------------------

    # agent_model_list table indexes
    create_indexes_for_unique_constraints(list_uq_idx, 'agent_model_list', 'protocol')

    # agent_master table indexes
    create_indexes_for_unique_constraints(list_uq_idx, 'agent_master', 'protocol')
    create_index_if_not_exists('idx_protocol_agent_master_agent_type', 'agent_master', ['agent_type'], 'protocol')
 
    # section_agent_relation table indexes
    create_indexes_for_unique_constraints(list_uq_idx, 'section_agent_relation', 'protocol')
    create_index_if_not_exists('idx_protocol_section_agent_relation_protocol_id', 'section_agent_relation', ['protocol_id'], 'protocol')
    create_index_if_not_exists('idx_protocol_section_agent_relation_section_id', 'section_agent_relation', ['section_id'], 'protocol')
    create_index_if_not_exists('idx_protocol_section_agent_relation_agent_master_id', 'section_agent_relation', ['agent_master_id'], 'protocol')
 
    # conversations table indexes
    create_indexes_for_unique_constraints(list_uq_idx, 'conversations', 'protocol')
    create_index_if_not_exists('idx_protocol_conversations_protocol_id', 'conversations', ['protocol_id'], 'protocol')
    create_index_if_not_exists('idx_protocol_conversations_agent_id', 'conversations', ['agent_id'], 'protocol')
    create_index_if_not_exists('idx_protocol_conversations_user_id', 'conversations', ['user_id'], 'protocol')
    create_index_if_not_exists('idx_protocol_conversations_status', 'conversations', ['status'], 'protocol')
    create_index_if_not_exists('idx_protocol_conversations_user_protocol', 'conversations', ['user_id', 'protocol_id'], 'protocol')
    create_index_if_not_exists('idx_protocol_conversations_user_agent', 'conversations', ['user_id', 'agent_id'], 'protocol')
 
    # conversation_messages table indexes
    create_indexes_for_unique_constraints(list_uq_idx, 'conversation_messages', 'protocol')
    create_index_if_not_exists('idx_protocol_conversation_messages_conversation_id', 'conversation_messages', ['conversation_id'], 'protocol')
 
    # conversation_summaries table indexes
    create_indexes_for_unique_constraints(list_uq_idx, 'conversation_summaries', 'protocol')
    create_index_if_not_exists('idx_protocol_conversation_summaries_conversation_id', 'conversation_summaries', ['conversation_id'], 'protocol')
 
    # agent_states table indexes
    create_indexes_for_unique_constraints(list_uq_idx, 'agent_states', 'protocol')
    create_index_if_not_exists('idx_protocol_agent_states_section_id', 'agent_states', ['section_id'], 'protocol')
    create_index_if_not_exists('idx_protocol_agent_states_conversation_id', 'agent_states', ['conversation_id'], 'protocol')
 
    # --------------------------------------------
    # Indexes for Knowledge Base Tables
    # --------------------------------------------

    # knowledge_base table indexes
    create_indexes_for_unique_constraints(list_uq_idx, 'knowledge_base', 'protocol')
    create_index_if_not_exists('idx_protocol_knowledge_base_protocol_id', 'knowledge_base', ['protocol_id'], 'protocol')

    # knowledge_base_research_queries table indexes
    create_indexes_for_unique_constraints(list_uq_idx, 'knowledge_base_research_queries', 'protocol')
    

    # knowledge_base_agent_results table indexes
    create_indexes_for_unique_constraints(list_uq_idx, 'knowledge_base_agent_results', 'protocol')
    create_index_if_not_exists('idx_protocol_kb_agent_results_protocol_id', 'knowledge_base_agent_results', ['protocol_id'], 'protocol')
    create_index_if_not_exists('idx_protocol_kb_agent_results_conversation_id', 'knowledge_base_agent_results', ['conversation_id'], 'protocol')
    
    # knowledge_base_agent_summaries table indexes
    create_indexes_for_unique_constraints(list_uq_idx, 'knowledge_base_agent_summaries', 'protocol')
    create_index_if_not_exists('idx_protocol_kb_agent_summaries_research_protocol_id', 'knowledge_base_agent_summaries', ['protocol_id'], 'protocol')

    # knowledge_base_content table indexes
    create_indexes_for_unique_constraints(list_uq_idx, 'knowledge_base_content', 'protocol')
    create_index_if_not_exists('idx_protocol_kb_content_knowledge_base_id', 'knowledge_base_content', ['knowledge_base_id'], 'protocol')


    # knowledge_base_embeddings table indexes
    create_indexes_for_unique_constraints(list_uq_idx, 'knowledge_base_embeddings', 'protocol')
    create_index_if_not_exists('idx_protocol_kb_embeddings_knowledge_base_id', 'knowledge_base_embeddings', ['knowledge_base_id'], 'protocol')
    create_index_if_not_exists('idx_protocol_kb_embeddings_content_token_length', 'knowledge_base_embeddings', ['content_token_length'], 'protocol')
    
    # GIN index for JSONB columns (embedding and metadata)
    # op.execute("""
    #     CREATE INDEX IF NOT EXISTS idx_protocol_kb_embeddings_embeddings_gin 
    #     ON protocol.knowledge_base_embeddings USING GIN (embeddings)
    # """)

    # index for vector similarity search using ivfflat
    # op.execute("""
    #     CREATE INDEX IF NOT EXISTS idx_protocol_kb_embeddings_embeddings_ivfflat
    #     ON protocol.knowledge_base_embeddings
    #     USING ivfflat (embeddings vector_cosine_ops)
    #     WITH (lists = 100)
    # """)


    # --------------------------------------------
    # Indexes for Document Generation Tables
    # --------------------------------------------

    # document_templates table indexes
    create_indexes_for_unique_constraints(list_uq_idx, 'document_templates', 'protocol')

    # generated_documents table indexes
    create_indexes_for_unique_constraints(list_uq_idx, 'generated_documents', 'protocol')
    create_index_if_not_exists('idx_protocol_generated_documents_protocol_id', 'generated_documents', ['protocol_id'], 'protocol')
    create_index_if_not_exists('idx_protocol_generated_documents_template_id', 'generated_documents', ['template_id'], 'protocol')
    

def downgrade() -> None:
    pass