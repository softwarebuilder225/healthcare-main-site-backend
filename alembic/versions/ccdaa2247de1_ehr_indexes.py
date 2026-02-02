"""EHR Indexes

Revision ID: ccdaa2247de1
Revises: cc806bb48ae4
Create Date: 2025-12-18 07:42:06.318806

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

from common.utils.utils_alembic import create_index_if_not_exists

# revision identifiers, used by Alembic.
revision: str = 'ccdaa2247de1'
down_revision: Union[str, None] = 'cc806bb48ae4'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    # ============================================================================
    # SECTION 1: Main MyVolunteers Table Indexes
    # Critical for volunteers filter handler performance
    # ============================================================================

    # Basic lookup indexes
    create_index_if_not_exists('idx_mv_volunteers_org_id', 'my_volunteers', ['org_id'], 'patschema')
    create_index_if_not_exists('idx_mv_volunteers_org_source', 'my_volunteers', ['org_id', 'source_id'], 'patschema')
    
    # Age filtering
    create_index_if_not_exists('idx_mv_volunteers_org_age', 'my_volunteers', ['org_id', 'age'], 'patschema')
    
    # Gender filtering
    create_index_if_not_exists('idx_mv_volunteers_org_gender', 'my_volunteers', ['org_id', 'gender'], 'patschema')
    
    # Last seen datetime (for sorting and filtering)
    create_index_if_not_exists('idx_mv_volunteers_org_last_seen', 'my_volunteers', ['org_id', 'last_seen_datetime'], 'patschema')
    
    # Volunteer status (to filter out deleted volunteers)
    create_index_if_not_exists('idx_mv_volunteers_org_status', 'my_volunteers', ['org_id', 'volunteer_status'], 'patschema')
    
    # Combined index for common filter patterns
    create_index_if_not_exists('idx_mv_volunteers_org_age_gender', 'my_volunteers', ['org_id', 'age', 'gender'], 'patschema')
    

    # ============================================================================
    # SECTION 2: Conditions Table Indexes
    # For filtering volunteers by conditions (EXISTS queries)
    # ============================================================================    
    
    # Basic foreign key index
    create_index_if_not_exists('idx_mv_conditions_org_vol', 'my_volunteers_condition', ['org_id', 'volunteer_id'], 'patschema')
    
    # For condition name searches (EXISTS queries in filter handler)
    create_index_if_not_exists('idx_mv_conditions_org_vol_name', 'my_volunteers_condition', ['org_id', 'volunteer_id', 'condition_name'], 'patschema')
    
    # For filtering by status
    create_index_if_not_exists('idx_mv_conditions_status', 'my_volunteers_condition', ['org_id', 'volunteer_id', 'condition_status'], 'patschema')

    # SmartMatch LLM Optimization Index
    create_index_if_not_exists(
        'idx_mv_conditions_for_smartmatch_llm_optimization', 'my_volunteers_condition',
        columns=['org_id', 'volunteer_id', 'condition_name', 'condition_start_date'],
        schema='patschema')


    # ============================================================================
    # SECTION 3: Medications Table Indexes
    # For filtering volunteers by medications (EXISTS queries)
    # ============================================================================
    
    # Basic foreign key index
    create_index_if_not_exists('idx_mv_medications_org_vol', 'my_volunteers_medication', ['org_id', 'volunteer_id'], 'patschema')
    
    # For medication name searches (EXISTS queries in filter handler)
    create_index_if_not_exists('idx_mv_medications_org_vol_name', 'my_volunteers_medication', ['org_id', 'volunteer_id', 'med_name'], 'patschema')
    
    # For filtering by status
    create_index_if_not_exists('idx_mv_medications_status', 'my_volunteers_medication', ['org_id', 'volunteer_id', 'med_status'], 'patschema')

    # SmartMatch LLM Optimization Index
    create_index_if_not_exists(
        'idx_mv_medications_for_smartmatch_llm_optimization',
        'my_volunteers_medication',
        columns=['org_id', 'volunteer_id', 'med_name', 'med_start_date'],
        schema='patschema'
    )
    create_index_if_not_exists(
        'idx_mv_medical_history_for_smartmatch_llm_optimization',
        'my_volunteers_medical_history',
        columns=['org_id', 'volunteer_id', 'mh_name', 'mh_start_date'],
        schema='patschema'
    )


    # ============================================================================
    # SECTION 4: Clinical Data Tables - Basic Indexes
    # For details handler - fetching all data for one volunteer
    # ============================================================================

    # Diagnostic Reports
    create_index_if_not_exists('idx_mv_diagnostic_org_vol', 'my_volunteers_diagnostic_report', ['org_id', 'volunteer_id'], 'patschema')
    create_index_if_not_exists(
        'idx_mv_diagnostic_report_for_smartmatch_llm_optimization',
        'my_volunteers_diagnostic_report',
        columns=['org_id', 'volunteer_id', 'report_name', 'report_start_date'],
        schema='patschema'
    )
    
    # Vital Signs
    create_index_if_not_exists('idx_mv_vital_signs_org_vol', 'my_volunteers_observation_vs', ['org_id', 'volunteer_id'], 'patschema')
    create_index_if_not_exists(
        'idx_mv_vital_signs_for_smartmatch_llm_optimization',
        'my_volunteers_observation_vs',
        columns=['org_id', 'volunteer_id', 'vs_name', 'vs_start_date'],
        schema='patschema'
    )
    
    # Lab Results
    create_index_if_not_exists('idx_mv_lab_results_org_vol', 'my_volunteers_observation_lb', ['org_id', 'volunteer_id'], 'patschema')
    create_index_if_not_exists(
        'idx_mv_lab_results_for_smartmatch_llm_optimization',
        'my_volunteers_observation_lb',
        columns=['org_id', 'volunteer_id', 'lb_name', 'lb_start_date'],
        schema='patschema'
    )
    
    # Care Plans
    create_index_if_not_exists('idx_mv_care_plan_org_vol', 'my_volunteers_care_plan', ['org_id', 'volunteer_id'], 'patschema')
    create_index_if_not_exists(
        'idx_mv_care_plan_for_smartmatch_llm_optimization',
        'my_volunteers_care_plan',
        columns=['org_id', 'volunteer_id', 'created_date'],
        schema='patschema'
    )
    
    # Documents
    create_index_if_not_exists('idx_mv_documents_org_vol', 'my_volunteers_documents', ['org_id', 'volunteer_id'], 'patschema')
    create_index_if_not_exists('idx_mv_documents_type', 'my_volunteers_documents', ['org_id', 'volunteer_id', 'doc_type'], 'patschema')
    create_index_if_not_exists('idx_mv_documents_category', 'my_volunteers_documents', ['org_id', 'volunteer_id', 'doc_category'], 'patschema')
    
    # Procedures
    create_index_if_not_exists('idx_mv_procedures_org_vol', 'my_volunteers_procedure', ['org_id', 'volunteer_id'], 'patschema')
    create_index_if_not_exists(
        'idx_mv_procedures_for_smartmatch_llm_optimization',
        'my_volunteers_procedure',
        columns=['org_id', 'volunteer_id', 'proc_name', 'proc_start_date'],
        schema='patschema'
    )
    
    # Allergies
    create_index_if_not_exists('idx_mv_allergies_org_vol', 'my_volunteers_allergy_intolerance', ['org_id', 'volunteer_id'], 'patschema')
    create_index_if_not_exists(
        'idx_mv_allergy_intolerance_for_smartmatch_llm_optimization',
        'my_volunteers_allergy_intolerance',
        columns=['org_id', 'volunteer_id', 'alrgint_name', 'alrgint_start_date'],
        schema='patschema'
    )
    
    # Patient Notes
    create_index_if_not_exists('idx_mv_notes_org_vol', 'my_volunteers_patient_notes', ['org_id', 'volunteer_id'], 'patschema')
    
    # Document References
    create_index_if_not_exists('idx_mv_doc_ref_org_vol', 'my_volunteers_document_reference', ['org_id', 'volunteer_id'], 'patschema')
    
    # Medical History
    create_index_if_not_exists('idx_mv_med_history_org_vol', 'my_volunteers_medical_history', ['org_id', 'volunteer_id'], 'patschema')

    # ============================================================================
    # SECTION 5: Supporting Tables
    # ============================================================================

    # Data Store
    create_index_if_not_exists('idx_mv_data_store_org_vol', 'my_volunteers_data_store', ['org_id', 'volunteer_id'], 'patschema')
    
    # Activities
    create_index_if_not_exists('idx_mv_activities_org_vol', 'my_volunteers_activity', ['org_id', 'volunteer_id'], 'patschema')
    create_index_if_not_exists('idx_mv_activities_nct', 'my_volunteers_activity', ['org_id', 'volunteer_id', 'nct_id'], 'patschema')
    
    # Enrollment Status
    create_index_if_not_exists('idx_mv_enrollment_org_vol', 'my_volunteers_enrollment_status', ['org_id', 'volunteer_id'], 'patschema')
    create_index_if_not_exists('idx_mv_enrollment_nct', 'my_volunteers_enrollment_status', ['org_id', 'volunteer_id', 'nct_id'], 'patschema')
    create_index_if_not_exists('idx_mv_enrollment_current', 'my_volunteers_enrollment_status', ['org_id', 'volunteer_id', 'current_stage'], 'patschema')
    
    # Addresses
    create_index_if_not_exists('idx_mv_address_org_vol', 'my_volunteers_address', ['org_id', 'volunteer_id'], 'patschema')
    create_index_if_not_exists('idx_mv_address_type', 'my_volunteers_address', ['org_id', 'volunteer_id', 'address_type'], 'patschema')
    
    # Queries
    create_index_if_not_exists('idx_mv_queries_org_id', 'my_volunteers_queries', ['org_id'], 'patschema')
    

    # ============================================================================
    # SECTION 6: Embedding Tables
    # For semantic search and similarity queries
    # ============================================================================

    # EHR Embeddings
    create_index_if_not_exists('idx_mv_ehr_embeddings_org_vol', 'my_volunteers_ehr_embeddings', ['org_id', 'volunteer_id'], 'patschema')
    create_index_if_not_exists('idx_mv_ehr_embeddings_section', 'my_volunteers_ehr_embeddings', ['org_id', 'volunteer_id', 'ehr_section_name'], 'patschema')
    create_index_if_not_exists('idx_mv_ehr_embeddings_model', 'my_volunteers_ehr_embeddings', ['embedding_model_name'], 'patschema')
    
    # Notes Embeddings
    create_index_if_not_exists('idx_mv_notes_embeddings_org_vol', 'my_volunteers_patient_notes_embeddings', ['org_id', 'volunteer_id'], 'patschema')
    create_index_if_not_exists('idx_mv_notes_embeddings_internal_id', 'my_volunteers_patient_notes_embeddings', ['org_id', 'volunteer_id', 'internal_id'], 'patschema')
    create_index_if_not_exists('idx_mv_notes_embeddings_model', 'my_volunteers_patient_notes_embeddings', ['embedding_model_name'], 'patschema')

    # Added to optimize the LLM process
    create_index_if_not_exists(
        'idx_mv_notes_embeddings_for_llm_optimization', 'my_volunteers_patient_notes_embeddings',
        columns=['embedding_model_name', 'org_id', 'volunteer_id', 'internal_id', 'chunk_id'],
        schema='patschema')
    

    # ============================================================================
    # Run ANALYZE to update statistics after creating indexes
    # ============================================================================
    
    op.execute("ANALYZE patschema.my_volunteers")
    op.execute("ANALYZE patschema.my_volunteers_medication")
    op.execute("ANALYZE patschema.my_volunteers_condition")
    op.execute("ANALYZE patschema.my_volunteers_diagnostic_report")
    op.execute("ANALYZE patschema.my_volunteers_observation_vs")
    op.execute("ANALYZE patschema.my_volunteers_observation_lb")
    op.execute("ANALYZE patschema.my_volunteers_care_plan")
    op.execute("ANALYZE patschema.my_volunteers_documents")
    op.execute("ANALYZE patschema.my_volunteers_procedure")
    op.execute("ANALYZE patschema.my_volunteers_allergy_intolerance")
    op.execute("ANALYZE patschema.my_volunteers_patient_notes")


def downgrade() -> None:
    """Downgrade schema."""
    pass
