"""my_trials indexes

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

    # my_trials_deliverables table indexes
    create_indexes_for_unique_constraints(list_uq_idx, 'my_trials_deliverables', 'my_trials')
    create_index_if_not_exists('idx_my_trials_my_trials_deliverables_deliverable_uq_id', 'my_trials_deliverables', ['deliverable_uq_id'], 'my_trials')
    create_index_if_not_exists('idx_my_trials_my_trials_deliverables_my_trials_id', 'my_trials_deliverables', ['my_trials_id'], 'my_trials')
    create_index_if_not_exists('idx_my_trials_my_trials_deliverables_org_id', 'my_trials_deliverables', ['org_id'], 'my_trials')
    create_index_if_not_exists('idx_my_trials_my_trials_deliverables_org_id_deliverable_uq_id', 'my_trials_deliverables', ['org_id', 'deliverable_uq_id'], 'my_trials')
    create_index_if_not_exists('idx_my_trials_my_trials_deliverables_workflow_definition_id', 'my_trials_deliverables', ['workflow_definition_id'], 'my_trials')
    create_index_if_not_exists('idx_my_trials_my_trials_deliverables_status', 'my_trials_deliverables', ['status'], 'my_trials')
    
    # GIN index for tags array in my_trials_deliverables
    op.execute("""
        CREATE INDEX IF NOT EXISTS idx_my_trials_my_trials_deliverables_tags_gin 
        ON my_trials.my_trials_deliverables USING GIN (tags)
    """)
 
    # section_list table indexes
    create_indexes_for_unique_constraints(list_uq_idx, 'section_list', 'my_trials')
    create_index_if_not_exists('idx_my_trials_section_list_deliverable_id', 'section_list', ['deliverable_id'], 'my_trials')
    create_index_if_not_exists('idx_my_trials_section_list_section_type', 'section_list', ['section_type'], 'my_trials')
    create_index_if_not_exists('idx_my_trials_section_list_status', 'section_list', ['status'], 'my_trials')
    
    # GIN index for tags array in section_list
    op.execute("""
        CREATE INDEX IF NOT EXISTS idx_my_trials_section_list_tags_gin 
        ON my_trials.section_list USING GIN (tags)
    """)

    # protocol_trial_info table indexes
    create_indexes_for_unique_constraints(list_uq_idx, 'my_trials_trial_info', 'my_trials')
    
    # my_trials_documents table indexes
    create_indexes_for_unique_constraints(list_uq_idx, 'my_trials_documents', 'my_trials')
    create_index_if_not_exists('idx_my_trials_documents_my_trials_id', 'my_trials_documents', ['my_trials_id'], 'my_trials')
    create_index_if_not_exists('idx_my_trials_documents_document_type', 'my_trials_documents', ['document_type'], 'my_trials')
    create_index_if_not_exists('idx_my_trials_documents_is_processed', 'my_trials_documents', ['is_processed'], 'my_trials')
        
    # my_trials_team_members table indexes
    create_indexes_for_unique_constraints(list_uq_idx, 'my_trials_team_members', 'my_trials')
    create_index_if_not_exists('idx_my_trials_team_members_my_trials_id', 'my_trials_team_members', ['my_trials_id'], 'my_trials')
    create_index_if_not_exists('idx_my_trials_team_members_user_id', 'my_trials_team_members', ['user_id'], 'my_trials')
    create_index_if_not_exists('idx_my_trials_team_members_role', 'my_trials_team_members', ['role'], 'my_trials')
    create_index_if_not_exists('idx_my_trials_team_members_can_edit', 'my_trials_team_members', ['can_edit'], 'my_trials')
    create_index_if_not_exists('idx_my_trials_team_members_can_manage_team', 'my_trials_team_members', ['can_manage_team'], 'my_trials')
    
    # section_info table indexes
    create_index_if_not_exists('idx_my_trials_section_info_deliverable_id', 'section_info', ['deliverable_id'], 'my_trials')
    create_index_if_not_exists('idx_my_trials_section_info_section_id', 'section_info', ['section_id'], 'my_trials')
    
    # --------------------------------------------
    # Indexes for Protocol Schema - Workflow Tables
    # --------------------------------------------

    # workflow_definitions table indexes
    create_index_if_not_exists('idx_my_trials_workflow_definitions_workflow_type', 'workflow_definitions', ['workflow_type'], 'my_trials')
    create_index_if_not_exists('idx_my_trials_workflow_definitions_is_active', 'workflow_definitions', ['is_active'], 'my_trials')
    create_index_if_not_exists('idx_my_trials_workflow_definitions_is_default', 'workflow_definitions', ['is_default'], 'my_trials')
    
    # GIN index for stages_config JSONB in workflow_definitions
    op.execute("""
        CREATE INDEX IF NOT EXISTS idx_my_trials_workflow_definitions_stages_config_gin 
        ON my_trials.workflow_definitions USING GIN (stages_config)
    """)

    # workflow_stages table indexes
    create_index_if_not_exists('idx_my_trials_workflow_stages_workflow_definition_id', 'workflow_stages', ['workflow_definition_id'], 'my_trials')
    create_index_if_not_exists('idx_my_trials_workflow_stages_stage_type', 'workflow_stages', ['stage_type'], 'my_trials')
    create_index_if_not_exists('idx_my_trials_workflow_stages_stage_order', 'workflow_stages', ['stage_order'], 'my_trials')
    create_index_if_not_exists('idx_my_trials_workflow_stages_is_required', 'workflow_stages', ['is_required'], 'my_trials')
    
    # GIN index for workflow_actions JSONB in workflow_stages
    op.execute("""
        CREATE INDEX IF NOT EXISTS idx_my_trials_workflow_stages_workflow_actions_gin 
        ON my_trials.workflow_stages USING GIN (workflow_actions)
    """)

    # workflow_stage_instances table indexes
    create_index_if_not_exists('idx_my_trials_workflow_stage_instances_deliverable_id', 'workflow_stage_instances', ['deliverable_id'], 'my_trials')
    create_index_if_not_exists('idx_my_trials_workflow_stage_instances_section_id', 'workflow_stage_instances', ['section_id'], 'my_trials')
    create_index_if_not_exists('idx_my_trials_workflow_stage_instances_workflow_stage_id', 'workflow_stage_instances', ['workflow_stage_id'], 'my_trials')
    create_index_if_not_exists('idx_my_trials_workflow_stage_instances_status', 'workflow_stage_instances', ['status'], 'my_trials')
    create_index_if_not_exists('idx_my_trials_workflow_stage_instances_is_current', 'workflow_stage_instances', ['is_current'], 'my_trials')
    create_index_if_not_exists('idx_my_trials_workflow_stage_instances_is_editable', 'workflow_stage_instances', ['is_editable'], 'my_trials')
    
    # GIN indexes for array and JSONB fields in workflow_stage_instances
    op.execute("""
        CREATE INDEX IF NOT EXISTS idx_my_trials_workflow_stage_instances_member_ids_gin 
        ON my_trials.workflow_stage_instances USING GIN (member_ids)
    """)

    # section_content_versions table indexes
    create_index_if_not_exists('idx_my_trials_section_content_versions_section_id', 'section_content_versions', ['section_id'], 'my_trials')
    create_index_if_not_exists('idx_my_trials_section_content_versions_version_number', 'section_content_versions', ['version_number'], 'my_trials')
    create_index_if_not_exists('idx_my_trials_section_content_versions_is_current', 'section_content_versions', ['is_current'], 'my_trials')
    create_index_if_not_exists('idx_my_trials_section_content_versions_status', 'section_content_versions', ['status'], 'my_trials')
    create_index_if_not_exists('idx_my_trials_section_content_versions_is_locked', 'section_content_versions', ['is_locked'], 'my_trials')
    create_index_if_not_exists('idx_my_trials_section_content_versions_locked_by', 'section_content_versions', ['locked_by'], 'my_trials')

    # section_content_comments table indexes
    create_index_if_not_exists('idx_my_trials_section_content_comments_commenter_id', 'section_content_comments', ['commenter_id'], 'my_trials')
    create_index_if_not_exists('idx_my_trials_section_content_comments_is_resolved', 'section_content_comments', ['is_resolved'], 'my_trials')
    create_index_if_not_exists('idx_my_trials_section_content_comments_parent_comment_id', 'section_content_comments', ['parent_comment_id'], 'my_trials')
    create_index_if_not_exists('idx_my_trials_section_content_comments_root_comment_id', 'section_content_comments', ['root_comment_id'], 'my_trials')
    create_index_if_not_exists('idx_my_trials_section_content_comments_comment_type', 'section_content_comments', ['comment_type'], 'my_trials')
    create_index_if_not_exists('idx_my_trials_section_content_comments_depth_level', 'section_content_comments', ['depth_level'], 'my_trials')
    create_index_if_not_exists('idx_my_trials_section_content_comments_is_deleted', 'section_content_comments', ['is_deleted'], 'my_trials')
    
    # section_comment_anchors table indexes
    create_index_if_not_exists('idx_my_trials_section_comment_anchors_comment_id', 'section_comment_anchors', ['comment_id'], 'my_trials')
    create_index_if_not_exists('idx_my_trials_section_comment_anchors_content_version_id', 'section_comment_anchors', ['content_version_id'], 'my_trials')
    create_index_if_not_exists('idx_my_trials_section_comment_anchors_status', 'section_comment_anchors', ['status'], 'my_trials')
    
    # GIN indexes for JSONB fields in section_comment_anchors
    op.execute("""
        CREATE INDEX IF NOT EXISTS idx_my_trials_section_comment_anchors_content_reference_gin 
        ON my_trials.section_comment_anchors USING GIN (content_reference)
    """)
    op.execute("""
        CREATE INDEX IF NOT EXISTS idx_my_trials_section_comment_anchors_position_history_gin 
        ON my_trials.section_comment_anchors USING GIN (position_history)
    """)
    
    # section_event_log table indexes
    create_index_if_not_exists('idx_my_trials_section_event_log_section_id', 'section_event_log', ['section_id'], 'my_trials')
    create_index_if_not_exists('idx_my_trials_section_event_log_content_version_id', 'section_event_log', ['content_version_id'], 'my_trials')
    create_index_if_not_exists('idx_my_trials_section_event_log_action', 'section_event_log', ['action'], 'my_trials')
    create_index_if_not_exists('idx_my_trials_section_event_log_user_id', 'section_event_log', ['user_id'], 'my_trials')
    create_index_if_not_exists('idx_my_trials_section_event_log_from_stage_id', 'section_event_log', ['from_stage_id'], 'my_trials')
    create_index_if_not_exists('idx_my_trials_section_event_log_to_stage_id', 'section_event_log', ['to_stage_id'], 'my_trials')
    create_index_if_not_exists('idx_my_trials_section_event_log_from_status', 'section_event_log', ['from_status'], 'my_trials')
    create_index_if_not_exists('idx_my_trials_section_event_log_to_status', 'section_event_log', ['to_status'], 'my_trials')
    
    # GIN index for action_metadata JSONB in section_event_log
    op.execute("""
        CREATE INDEX IF NOT EXISTS idx_my_trials_section_event_log_action_metadata_gin 
        ON my_trials.section_event_log USING GIN (action_metadata)
    """)

    # --------------------------------------------
    # Indexes for Protocol Schema - Agent Tables
    # --------------------------------------------

    # agent_model_list table indexes
    create_indexes_for_unique_constraints(list_uq_idx, 'agent_model_list', 'my_trials')
    create_index_if_not_exists('idx_my_trials_agent_model_list_model_provider', 'agent_model_list', ['model_provider'], 'my_trials')
    create_index_if_not_exists('idx_my_trials_agent_model_list_is_active', 'agent_model_list', ['is_active'], 'my_trials')
    
    # GIN index for config JSONB in agent_model_list
    op.execute("""
        CREATE INDEX IF NOT EXISTS idx_my_trials_agent_model_list_config_gin 
        ON my_trials.agent_model_list USING GIN (config)
    """)

    # agent_master table indexes
    create_indexes_for_unique_constraints(list_uq_idx, 'agent_master', 'my_trials')
    create_index_if_not_exists('idx_my_trials_agent_master_agent_type', 'agent_master', ['agent_type'], 'my_trials')
    create_index_if_not_exists('idx_my_trials_agent_master_default_model_id', 'agent_master', ['default_model_id'], 'my_trials')
    create_index_if_not_exists('idx_my_trials_agent_master_is_active', 'agent_master', ['is_active'], 'my_trials')
    
    # GIN index for agent_config JSONB in agent_master
    op.execute("""
        CREATE INDEX IF NOT EXISTS idx_my_trials_agent_master_agent_config_gin 
        ON my_trials.agent_master USING GIN (agent_config)
    """)
 
    # section_agent_settings table indexes
    create_indexes_for_unique_constraints(list_uq_idx, 'section_agent_settings', 'my_trials')
    create_index_if_not_exists('idx_my_trials_section_agent_settings_deliverable_id', 'section_agent_settings', ['deliverable_id'], 'my_trials')
    create_index_if_not_exists('idx_my_trials_section_agent_settings_section_id', 'section_agent_settings', ['section_id'], 'my_trials')
    create_index_if_not_exists('idx_my_trials_section_agent_settings_agent_master_id', 'section_agent_settings', ['agent_master_id'], 'my_trials')
    create_index_if_not_exists('idx_my_trials_section_agent_settings_model_id', 'section_agent_settings', ['model_id'], 'my_trials')
    
    # GIN index for instance_config JSONB in section_agent_settings
    op.execute("""
        CREATE INDEX IF NOT EXISTS idx_my_trials_section_agent_settings_instance_config_gin 
        ON my_trials.section_agent_settings USING GIN (instance_config)
    """)
 
    # conversations table indexes
    create_indexes_for_unique_constraints(list_uq_idx, 'conversations', 'my_trials')
    create_index_if_not_exists('idx_my_trials_conversations_deliverable_id', 'conversations', ['deliverable_id'], 'my_trials')
    create_index_if_not_exists('idx_my_trials_conversations_section_id', 'conversations', ['section_id'], 'my_trials')
    create_index_if_not_exists('idx_my_trials_conversations_agent_settings_id', 'conversations', ['agent_settings_id'], 'my_trials')
    create_index_if_not_exists('idx_my_trials_conversations_user_id', 'conversations', ['user_id'], 'my_trials')
    create_index_if_not_exists('idx_my_trials_conversations_status', 'conversations', ['status'], 'my_trials')
    create_index_if_not_exists('idx_my_trials_conversations_user_deliverable', 'conversations', ['user_id', 'deliverable_id'], 'my_trials')
    create_index_if_not_exists('idx_my_trials_conversations_user_agent', 'conversations', ['user_id', 'agent_settings_id'], 'my_trials')
    create_index_if_not_exists('idx_my_trials_conversations_last_summary_message_id', 'conversations', ['last_summary_message_id'], 'my_trials')
    
    # GIN index for chat_metadata JSONB in conversations
    op.execute("""
        CREATE INDEX IF NOT EXISTS idx_my_trials_conversations_chat_metadata_gin 
        ON my_trials.conversations USING GIN (chat_metadata)
    """)
 
    # conversation_messages table indexes
    create_indexes_for_unique_constraints(list_uq_idx, 'conversation_messages', 'my_trials')
    create_index_if_not_exists('idx_my_trials_conversation_messages_conversation_id', 'conversation_messages', ['conversation_id'], 'my_trials')
    create_index_if_not_exists('idx_my_trials_conversation_messages_role', 'conversation_messages', ['role'], 'my_trials')
    create_index_if_not_exists('idx_my_trials_conversation_messages_model_id', 'conversation_messages', ['model_id'], 'my_trials')
    create_index_if_not_exists('idx_my_trials_conversation_messages_parent_message_id', 'conversation_messages', ['parent_message_id'], 'my_trials')
    create_index_if_not_exists('idx_my_trials_conversation_messages_is_current', 'conversation_messages', ['is_current'], 'my_trials')
    create_index_if_not_exists('idx_my_trials_conversation_messages_is_edited', 'conversation_messages', ['is_edited'], 'my_trials')
    
    # GIN indexes for JSONB fields in conversation_messages
    op.execute("""
        CREATE INDEX IF NOT EXISTS idx_my_trials_conversation_messages_edit_history_gin 
        ON my_trials.conversation_messages USING GIN (edit_history)
    """)
    op.execute("""
        CREATE INDEX IF NOT EXISTS idx_my_trials_conversation_messages_additional_metadata_gin 
        ON my_trials.conversation_messages USING GIN (additional_metadata)
    """)
 
    # conversation_summaries table indexes
    create_indexes_for_unique_constraints(list_uq_idx, 'conversation_summaries', 'my_trials')
    create_index_if_not_exists('idx_my_trials_conversation_summaries_conversation_id', 'conversation_summaries', ['conversation_id'], 'my_trials')
    create_index_if_not_exists('idx_my_trials_conversation_summaries_summary_type', 'conversation_summaries', ['summary_type'], 'my_trials')
    create_index_if_not_exists('idx_my_trials_conversation_summaries_start_message_id', 'conversation_summaries', ['start_message_id'], 'my_trials')
    create_index_if_not_exists('idx_my_trials_conversation_summaries_end_message_id', 'conversation_summaries', ['end_message_id'], 'my_trials')
    create_index_if_not_exists('idx_my_trials_conversation_summaries_version', 'conversation_summaries', ['version'], 'my_trials')
    
    # GIN indexes for JSONB fields in conversation_summaries
    op.execute("""
        CREATE INDEX IF NOT EXISTS idx_my_trials_conversation_summaries_key_topics_gin 
        ON my_trials.conversation_summaries USING GIN (key_topics)
    """)
    op.execute("""
        CREATE INDEX IF NOT EXISTS idx_my_trials_conversation_summaries_important_facts_gin 
        ON my_trials.conversation_summaries USING GIN (important_facts)
    """)
    op.execute("""
        CREATE INDEX IF NOT EXISTS idx_my_trials_conversation_summaries_user_preferences_gin 
        ON my_trials.conversation_summaries USING GIN (user_preferences)
    """)
    op.execute("""
        CREATE INDEX IF NOT EXISTS idx_my_trials_conversation_summaries_additional_metadata_gin 
        ON my_trials.conversation_summaries USING GIN (additional_metadata)
    """)
 
    # agent_states table indexes
    create_indexes_for_unique_constraints(list_uq_idx, 'agent_states', 'my_trials')
    create_index_if_not_exists('idx_my_trials_agent_states_section_id', 'agent_states', ['section_id'], 'my_trials')
    create_index_if_not_exists('idx_my_trials_agent_states_conversation_id', 'agent_states', ['conversation_id'], 'my_trials')
    create_index_if_not_exists('idx_my_trials_agent_states_ready_for_finalization', 'agent_states', ['ready_for_finalization'], 'my_trials')
    
    # GIN indexes for JSONB fields in agent_states
    op.execute("""
        CREATE INDEX IF NOT EXISTS idx_my_trials_agent_states_gathered_information_gin 
        ON my_trials.agent_states USING GIN (gathered_information)
    """)
    op.execute("""
        CREATE INDEX IF NOT EXISTS idx_my_trials_agent_states_missing_elements_gin 
        ON my_trials.agent_states USING GIN (missing_elements)
    """)
 
    # --------------------------------------------
    # Indexes for Knowledge Base Tables (NEW REFACTORED STRUCTURE)
    # --------------------------------------------

    # kb_research_agent table indexes (shared public content)
    create_indexes_for_unique_constraints(list_uq_idx, 'kb_research_agent', 'my_trials')
    create_index_if_not_exists('idx_my_trials_kb_research_agent_source_id_hash', 'kb_research_agent', ['source_id_hash'], 'my_trials')
    create_index_if_not_exists('idx_my_trials_kb_research_agent_source_url', 'kb_research_agent', ['source_url'], 'my_trials')
    
    # GIN index for additional_metadata JSONB in kb_research_agent
    op.execute("""
        CREATE INDEX IF NOT EXISTS idx_my_trials_kb_research_agent_additional_metadata_gin 
        ON my_trials.kb_research_agent USING GIN (additional_metadata)
    """)

    # kb_research_agent_embeddings table indexes
    create_indexes_for_unique_constraints(list_uq_idx, 'kb_research_agent_embeddings', 'my_trials')
    create_index_if_not_exists('idx_my_trials_kb_research_agent_embeddings_kb_id', 'kb_research_agent_embeddings', ['kb_research_agent_id'], 'my_trials')
    create_index_if_not_exists('idx_my_trials_kb_research_agent_embeddings_type', 'kb_research_agent_embeddings', ['embedding_type'], 'my_trials')
    create_index_if_not_exists('idx_my_trials_kb_research_agent_embeddings_chunk_index', 'kb_research_agent_embeddings', ['chunk_index'], 'my_trials')
    create_index_if_not_exists('idx_my_trials_kb_research_agent_embeddings_token_length', 'kb_research_agent_embeddings', ['content_token_length'], 'my_trials')
    
    # HNSW vector index for fast similarity search (1536 dimensions from text-embedding-3-large)
    op.execute("""
        CREATE INDEX IF NOT EXISTS idx_my_trials_kb_research_agent_embeddings_hnsw
        ON my_trials.kb_research_agent_embeddings
        USING hnsw (embedding vector_cosine_ops)
    """)

    # kb_private_data_sources table indexes (org-specific private content)
    create_indexes_for_unique_constraints(list_uq_idx, 'kb_private_data_sources', 'my_trials')
    create_index_if_not_exists('idx_my_trials_kb_private_data_sources_org_id', 'kb_private_data_sources', ['org_id'], 'my_trials')
    create_index_if_not_exists('idx_my_trials_kb_private_data_sources_source_id_hash', 'kb_private_data_sources', ['source_id_hash'], 'my_trials')
    create_index_if_not_exists('idx_my_trials_kb_private_data_sources_file_type', 'kb_private_data_sources', ['file_type'], 'my_trials')
    
    # GIN index for additional_metadata JSONB in kb_private_data_sources
    op.execute("""
        CREATE INDEX IF NOT EXISTS idx_my_trials_kb_private_data_sources_additional_metadata_gin 
        ON my_trials.kb_private_data_sources USING GIN (additional_metadata)
    """)

    # kb_private_data_sources_embeddings table indexes
    create_indexes_for_unique_constraints(list_uq_idx, 'kb_private_data_sources_embeddings', 'my_trials')
    create_index_if_not_exists('idx_my_trials_kb_private_embeddings_kb_id', 'kb_private_data_sources_embeddings', ['kb_private_data_sources_id'], 'my_trials')
    create_index_if_not_exists('idx_my_trials_kb_private_embeddings_type', 'kb_private_data_sources_embeddings', ['embedding_type'], 'my_trials')
    create_index_if_not_exists('idx_my_trials_kb_private_embeddings_chunk_index', 'kb_private_data_sources_embeddings', ['chunk_index'], 'my_trials')
    create_index_if_not_exists('idx_my_trials_kb_private_embeddings_token_length', 'kb_private_data_sources_embeddings', ['content_token_length'], 'my_trials')
    
    # HNSW vector index for fast similarity search (1536 dimensions from text-embedding-3-large)
    op.execute("""
        CREATE INDEX IF NOT EXISTS idx_my_trials_kb_private_embeddings_hnsw
        ON my_trials.kb_private_data_sources_embeddings
        USING hnsw (embedding vector_cosine_ops)
    """)

    # knowledge_base table indexes (deliverable-level KB references - NEW structure)
    create_indexes_for_unique_constraints(list_uq_idx, 'knowledge_base', 'my_trials')
    create_index_if_not_exists('idx_my_trials_knowledge_base_deliverable_id', 'knowledge_base', ['deliverable_id'], 'my_trials')
    create_index_if_not_exists('idx_my_trials_knowledge_base_type', 'knowledge_base', ['type'], 'my_trials')
    create_index_if_not_exists('idx_my_trials_knowledge_base_scope', 'knowledge_base', ['scope'], 'my_trials')
    create_index_if_not_exists('idx_my_trials_knowledge_base_kb_research_agent_id', 'knowledge_base', ['kb_research_agent_id'], 'my_trials')
    create_index_if_not_exists('idx_my_trials_knowledge_base_ctgov_content_id', 'knowledge_base', ['ctgov_content_id'], 'my_trials')
    create_index_if_not_exists('idx_my_trials_knowledge_base_kb_private_id', 'knowledge_base', ['kb_private_data_sources_id'], 'my_trials')
    create_index_if_not_exists('idx_my_trials_knowledge_base_is_active', 'knowledge_base', ['is_active'], 'my_trials')
    
    # GIN index for tags array in knowledge_base
    op.execute("""
        CREATE INDEX IF NOT EXISTS idx_my_trials_knowledge_base_tags_gin 
        ON my_trials.knowledge_base USING GIN (tags)
    """)

    # kb_research_agent_results table indexes (conversation tracking)
    create_indexes_for_unique_constraints(list_uq_idx, 'kb_research_agent_results', 'my_trials')
    create_index_if_not_exists('idx_my_trials_kb_research_agent_results_deliverable_id', 'kb_research_agent_results', ['deliverable_id'], 'my_trials')
    create_index_if_not_exists('idx_my_trials_kb_research_agent_results_conversation_id', 'kb_research_agent_results', ['conversation_id'], 'my_trials')
    create_index_if_not_exists('idx_my_trials_kb_research_agent_results_in_kb', 'kb_research_agent_results', ['in_kb'], 'my_trials')
    create_index_if_not_exists('idx_my_trials_kb_research_agent_results_kb_id', 'kb_research_agent_results', ['kb_research_agent_id'], 'my_trials')
    

    # --------------------------------------------
    # Indexes for Document Generation Tables
    # --------------------------------------------

    # document_templates table indexes
    create_indexes_for_unique_constraints(list_uq_idx, 'document_templates', 'my_trials')
    create_index_if_not_exists('idx_my_trials_document_templates_name', 'document_templates', ['name'], 'my_trials')
    create_index_if_not_exists('idx_my_trials_document_templates_is_active', 'document_templates', ['is_active'], 'my_trials')
    
    # GIN index for template_mapping JSONB in document_templates
    op.execute("""
        CREATE INDEX IF NOT EXISTS idx_my_trials_document_templates_template_mapping_gin 
        ON my_trials.document_templates USING GIN (template_mapping)
    """)

    # generated_documents table indexes
    create_indexes_for_unique_constraints(list_uq_idx, 'generated_documents', 'my_trials')
    create_index_if_not_exists('idx_my_trials_generated_documents_deliverable_id', 'generated_documents', ['deliverable_id'], 'my_trials')
    create_index_if_not_exists('idx_my_trials_generated_documents_template_id', 'generated_documents', ['template_id'], 'my_trials')
    create_index_if_not_exists('idx_my_trials_generated_documents_file_name', 'generated_documents', ['file_name'], 'my_trials')
    
    # GIN indexes for JSONB fields in generated_documents
    op.execute("""
        CREATE INDEX IF NOT EXISTS idx_my_trials_generated_documents_sections_included_gin 
        ON my_trials.generated_documents USING GIN (sections_included)
    """)
    op.execute("""
        CREATE INDEX IF NOT EXISTS idx_my_trials_generated_documents_generation_metadata_gin 
        ON my_trials.generated_documents USING GIN (generation_metadata)
    """)
    

def downgrade() -> None:
    pass