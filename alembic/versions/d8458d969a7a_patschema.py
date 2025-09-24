"""patschema

Revision ID: d8458d969a7a
Revises: d8685ff50b29
Create Date: 2025-09-15 15:38:18.701765

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.sql import func
from sqlalchemy.dialects.postgresql import JSONB
from common.utils.utils_alembic import create_table_safely
from pgvector.sqlalchemy    import Vector


# revision identifiers, used by Alembic.
revision: str = 'd8458d969a7a'
down_revision: Union[str, None] = 'd8685ff50b29'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade():

    op.execute('CREATE SCHEMA IF NOT EXISTS patschema')

    # -------------------------------------
    # Create base My Volunteers tables
    # -------------------------------------
    
    create_table_safely('my_volunteers',
        [
        sa.Column('id', sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column('org_id', sa.BigInteger(), nullable=False),
        sa.Column('ehr', sa.String()),
        
        # Derived from fhir.fhir_patient
        sa.Column('race', sa.String()),
        sa.Column('ethnicity', sa.String()),
        sa.Column('birthsex', sa.String()),
        sa.Column('gender', sa.String()),
        sa.Column('name', JSONB(), nullable=False, server_default='{}'),
        sa.Column('active', sa.Boolean()),
        sa.Column('source_id', sa.String()),
        sa.Column('birth_date', sa.Date()),
        
        # Derived from other sources
        sa.Column('age', sa.Integer()),
        sa.Column('deceased', sa.Boolean()),
        sa.Column('do_not_contact', sa.Boolean()),
        sa.Column('volunteer_list_names', sa.ARRAY(sa.String()), nullable=False, server_default='{}'),
        sa.Column('volunteer_status', sa.String()),
        
        # My Volunteers specific fields
        sa.Column('display_demographic_details', JSONB(), nullable=False, server_default='{}'),
        sa.Column('display_smart_match_status', JSONB(), nullable=False, server_default='{}'),
        sa.Column('display_enrollment_status', JSONB(), nullable=False, server_default='{}'),
        sa.Column('key_trial', sa.String()),
        sa.Column('last_seen_datetime', sa.DateTime()),
        sa.Column('closest_facility', sa.Float()),
        sa.Column('all_assigned_trials', sa.ARRAY(sa.String()), nullable=False, server_default='{}'),
        
        sa.Column('observations', sa.ARRAY(JSONB()), nullable=False, server_default='{}'),
        sa.Column('notes', sa.String()),
        sa.Column('tags', sa.ARRAY(sa.String()), nullable=False, server_default='{}'),
        sa.Column('additional_info', JSONB(), nullable=False, server_default='{}'),
        
        sa.Column('created_at'  , sa.DateTime(timezone=True)    , server_default=sa.text('now()'), nullable=False),
        sa.Column('created_by'  , sa.BigInteger()               , nullable=True),
        sa.Column('updated_at'  , sa.DateTime(timezone=True)    , server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_by'  , sa.BigInteger()               , nullable=True),
        ],
        [
        sa.PrimaryKeyConstraint('id'),
        sa.ForeignKeyConstraint(['org_id'], ['users.organizations.id'], ondelete='CASCADE'),
        sa.UniqueConstraint('org_id', 'source_id',name='uq_my_volunteers_org_id_source_id'),
        ],
        schema='patschema'
    )

    create_table_safely('my_volunteers_address',
        [
        sa.Column('id', sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column('org_id', sa.BigInteger(), nullable=False),
        sa.Column('volunteer_id', sa.BigInteger(), nullable=False),

        sa.Column('address_type', sa.String(), nullable=False),
        
        sa.Column('line', sa.ARRAY(sa.String()), nullable=False, server_default='{}'),
        sa.Column('city', sa.String()),
        sa.Column('district', sa.String()),
        sa.Column('state', sa.String()),
        sa.Column('postal_code', sa.String()),
        sa.Column('iso_country_code', sa.String()),

        sa.Column('location_id', sa.String()),
        sa.Column('latitude', sa.Float()),
        sa.Column('longitude', sa.Float()),
        sa.Column('created_at'  , sa.DateTime(timezone=True)    , server_default=sa.text('now()'), nullable=False),
        sa.Column('created_by'  , sa.BigInteger()               , nullable=True),
        sa.Column('updated_at'  , sa.DateTime(timezone=True)    , server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_by'  , sa.BigInteger()               , nullable=True),
        ],
        [
        sa.PrimaryKeyConstraint('id'),
        sa.ForeignKeyConstraint(['org_id'], ['users.organizations.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['volunteer_id'], ['patschema.my_volunteers.id'], ondelete='CASCADE'),
        sa.UniqueConstraint('org_id', 'volunteer_id', 'address_type', name='uq_my_volunteers_address')
        ],
        schema='patschema'
    )
            
    # -------------------------------------
    # Create base My Volunteers Portal Tables
    # -------------------------------------
    
    create_table_safely('my_volunteers_data_store',
        [
        sa.Column('id', sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column('org_id', sa.BigInteger(), nullable=False),
        sa.Column('volunteer_id', sa.BigInteger(), nullable=False),
        sa.Column('data_id', sa.String(), nullable=False),
        
        sa.Column('data_date', sa.DateTime(), server_default=sa.func.now()),
        sa.Column('upload_date', sa.DateTime(), server_default=sa.func.now()),
        sa.Column('data_type', sa.ARRAY(sa.String()), nullable=False, server_default='{}'),
        sa.Column('data_location', sa.String()),
        sa.Column('data_description', sa.String()),
        sa.Column('ocr_done', sa.Boolean()),
        
        sa.Column('notes', sa.String()),
        sa.Column('tags', sa.ARRAY(sa.String()), nullable=False, server_default='{}'),
        
        sa.Column('additional_info', JSONB(), nullable=False, server_default='{}'),
        sa.Column('created_at'  , sa.DateTime(timezone=True)    , server_default=sa.text('now()'), nullable=False),
        sa.Column('created_by'  , sa.BigInteger()               , nullable=True),
        sa.Column('updated_at'  , sa.DateTime(timezone=True)    , server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_by'  , sa.BigInteger()               , nullable=True),
        ],
        [        
        sa.PrimaryKeyConstraint('id'),
        sa.ForeignKeyConstraint(['org_id'], ['users.organizations.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['volunteer_id'], ['patschema.my_volunteers.id'], ondelete='CASCADE'),
        sa.UniqueConstraint('org_id', 'volunteer_id', 'data_id', name='uq_my_volunteers_data_store'),
        ],
        schema='patschema'
    )
    

    create_table_safely('my_volunteers_activity',
        [
        sa.Column('id', sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column('org_id', sa.BigInteger(), nullable=False),
        sa.Column('volunteer_id', sa.BigInteger(), nullable=False),
        sa.Column('nct_id', sa.String(), nullable=False),
        sa.Column('activity_id', sa.BigInteger(), nullable=False),
        sa.Column('activity_type', sa.String(), nullable=False),
        sa.Column('activity_detail', JSONB(), nullable=False, server_default='{}'),
        
        sa.Column('notes', sa.String()),
        sa.Column('tags', sa.ARRAY(sa.String()), nullable=False, server_default='{}'),
        
        sa.Column('created_at'  , sa.DateTime(timezone=True)    , server_default=sa.text('now()'), nullable=False),
        sa.Column('created_by'  , sa.BigInteger()               , nullable=True),
        sa.Column('updated_at'  , sa.DateTime(timezone=True)    , server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_by'  , sa.BigInteger()               , nullable=True),
        ],
        [       
        sa.PrimaryKeyConstraint('id'),
        sa.ForeignKeyConstraint(['org_id'], ['users.organizations.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['volunteer_id'], ['patschema.my_volunteers.id'], ondelete='CASCADE'),
        sa.UniqueConstraint('org_id', 'volunteer_id', 'nct_id', 'activity_id', 'activity_type', name='uq_my_volunteers_activity'),
        ],        
        schema='patschema'
    )
    

# Create enrollment_status table

    create_table_safely('my_volunteers_enrollment_status',
        [
        sa.Column('id', sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column('org_id', sa.BigInteger(), nullable=False),
        sa.Column('volunteer_id', sa.BigInteger(), nullable=False),
        sa.Column('nct_id', sa.String(), nullable=False),
        sa.Column('stage_id', sa.String(), nullable=False),
        sa.Column('stage_status_id', sa.String(), nullable=False),
        
        # Enrollment fields
        sa.Column('version_id', sa.Integer()),
        sa.Column('job_id', sa.Integer()),
        sa.Column('stage_order', sa.Integer()),
        sa.Column('stage_title', sa.String()),
        sa.Column('stage_status_order', sa.Integer()),
        sa.Column('stage_status_title', sa.String()),
        sa.Column('stage_status_type', sa.String()),
        sa.Column('init_stage_status', sa.Boolean()),
        sa.Column('exit_stage_status', sa.Boolean()),
        sa.Column('current_stage', sa.Boolean()),
        sa.Column('created_at'  , sa.DateTime(timezone=True)    , server_default=sa.text('now()'), nullable=False),
        sa.Column('created_by'  , sa.BigInteger()               , nullable=True),
        sa.Column('updated_at'  , sa.DateTime(timezone=True)    , server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_by'  , sa.BigInteger()               , nullable=True),
        ],
        [
        sa.PrimaryKeyConstraint('id'),
        sa.ForeignKeyConstraint(['org_id'], ['users.organizations.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['volunteer_id'], ['patschema.my_volunteers.id'], ondelete='CASCADE'),
        sa.UniqueConstraint('org_id', 'volunteer_id', 'nct_id', 'stage_id', 'stage_status_id', name='uq_my_volunteers_enrollment_status'),
        ],        
        schema='patschema'
    )
    

    create_table_safely('my_volunteers_care_plan',
        [
        sa.Column('id', sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column('org_id', sa.BigInteger(), nullable=False),
        sa.Column('volunteer_id', sa.BigInteger(), nullable=False),
        
        # IDs from FHIR Model
        sa.Column('ehr', sa.String(), nullable=False),
        sa.Column('source_id', sa.String(), nullable=False),
        
        # Care plan fields - derived from KitsaFhirCarePlan
        sa.Column('care_plan_text', sa.Text()),
        sa.Column('created_date', sa.DateTime(timezone=True)),
        sa.Column('care_plan_category', sa.String()),
        sa.Column('care_plan_status', sa.String()),
        sa.Column('care_plan_intent', sa.String()),
        
        sa.Column('care_plan_other_info', JSONB(), nullable=False, server_default='{}'),
        sa.Column('created_at'  , sa.DateTime(timezone=True)    , server_default=sa.text('now()'), nullable=False),
        sa.Column('created_by'  , sa.BigInteger()               , nullable=True),
        sa.Column('updated_at'  , sa.DateTime(timezone=True)    , server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_by'  , sa.BigInteger()               , nullable=True),
        ],
        [
        sa.PrimaryKeyConstraint('id'),
        sa.ForeignKeyConstraint(['org_id'], ['users.organizations.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['volunteer_id'], ['patschema.my_volunteers.id'], ondelete='CASCADE'),
        sa.UniqueConstraint('org_id', 'volunteer_id', 'ehr', 'source_id', name='uq_my_volunteers_care_plan'),
        ],        
        schema='patschema'
    )
    

    create_table_safely('my_volunteers_condition',
        [
        sa.Column('id', sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column('org_id', sa.BigInteger(), nullable=False),
        sa.Column('volunteer_id', sa.BigInteger(), nullable=False),
        
        # IDs from FHIR Model
        sa.Column('ehr', sa.String(), nullable=False),
        sa.Column('source_id', sa.String(), nullable=False),
        
        # Condition fields - derived from KitsaFhirCondition
        sa.Column('condition_code', sa.String()),
        sa.Column('condition_name', sa.String()),
        sa.Column('condition_start_date', sa.DateTime()),
        sa.Column('condition_end_date', sa.DateTime()),
        
        sa.Column('condition_category', sa.String()),
        sa.Column('condition_status', sa.String()),
        sa.Column('condition_severity', sa.String()),
        
        sa.Column('condition_other_info', JSONB(), nullable=False, server_default='{}'),
        
        sa.Column('created_at'  , sa.DateTime(timezone=True)    , server_default=sa.text('now()'), nullable=False),
        sa.Column('created_by'  , sa.BigInteger()               , nullable=True),
        sa.Column('updated_at'  , sa.DateTime(timezone=True)    , server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_by'  , sa.BigInteger()               , nullable=True),
        ],
        [
        sa.PrimaryKeyConstraint('id'),
        sa.ForeignKeyConstraint(['org_id'], ['users.organizations.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['volunteer_id'], ['patschema.my_volunteers.id'], ondelete='CASCADE'),
        sa.UniqueConstraint('org_id', 'volunteer_id', 'ehr', 'source_id', name='uq_my_volunteers_conditions'),
        ],        
        schema='patschema'
    )
    

    create_table_safely('my_volunteers_diagnostic_report',
        [
        sa.Column('id', sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column('org_id', sa.BigInteger(), nullable=False),
        sa.Column('volunteer_id', sa.BigInteger(), nullable=False),
        
        # IDs from FHIR Model
        sa.Column('ehr', sa.String(), nullable=False),
        sa.Column('source_id', sa.String(), nullable=False),
        
        # Diagnostic report fields - derived from KitsaFhirDiagnosticReport
        sa.Column('report_name', sa.String()),
        sa.Column('report_start_date', sa.DateTime(timezone=True)),
        sa.Column('report_end_date', sa.DateTime(timezone=True)),
        sa.Column('report_category', sa.String()),
        sa.Column('report_status', sa.String()),
        
        sa.Column('report_type', sa.String()),
        sa.Column('report_url', sa.String()),
        sa.Column('report_title', sa.String()),
        sa.Column('report_size', sa.String()),
        sa.Column('report_identifier', sa.String()),
        sa.Column('report_custodian', sa.String()),
        sa.Column('report_author', sa.String()),
        
        sa.Column('report_other_info', JSONB(), nullable=False, server_default='{}'),
        
        sa.Column('created_at'  , sa.DateTime(timezone=True)    , server_default=sa.text('now()'), nullable=False),
        sa.Column('created_by'  , sa.BigInteger()               , nullable=True),
        sa.Column('updated_at'  , sa.DateTime(timezone=True)    , server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_by'  , sa.BigInteger()               , nullable=True),
        ],
        [
        sa.PrimaryKeyConstraint('id'),
        sa.ForeignKeyConstraint(['org_id'], ['users.organizations.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['volunteer_id'], ['patschema.my_volunteers.id'], ondelete='CASCADE'),
        sa.UniqueConstraint('org_id', 'volunteer_id', 'ehr', 'source_id', name='uq_my_volunteers_diagnostic_report'),
        ],        
        schema='patschema'
    )

    
    create_table_safely('my_volunteers_document_reference',
        [
        sa.Column('id', sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column('org_id', sa.BigInteger(), nullable=False),
        sa.Column('volunteer_id', sa.BigInteger(), nullable=False),
        
        # IDs from FHIR Model
        sa.Column('ehr', sa.String(), nullable=False),
        sa.Column('source_id', sa.String(), nullable=False),
        
        # Document reference fields - derived from KitsaFhirDocumentReference
        sa.Column('doc_content', sa.Text()),
        sa.Column('doc_start_date', sa.DateTime(timezone=True)),
        sa.Column('doc_end_date', sa.DateTime(timezone=True)),
        
        sa.Column('doc_category', sa.String()),
        sa.Column('doc_status', sa.String()),
        
        sa.Column('doc_type', sa.String()),
        sa.Column('doc_url', sa.String()),
        sa.Column('doc_title', sa.String()),
        sa.Column('doc_size', sa.String()),
        sa.Column('doc_identifier', sa.String()),
        sa.Column('doc_custodian', sa.String()),
        sa.Column('doc_author', sa.String()),
        
        sa.Column('doc_other_info', JSONB(), nullable=False, server_default='{}'),
        
        sa.Column('created_at'  , sa.DateTime(timezone=True)    , server_default=sa.text('now()'), nullable=False),
        sa.Column('created_by'  , sa.BigInteger()               , nullable=True),
        sa.Column('updated_at'  , sa.DateTime(timezone=True)    , server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_by'  , sa.BigInteger()               , nullable=True),
        ],
        [
        sa.PrimaryKeyConstraint('id'),
        sa.ForeignKeyConstraint(['org_id'], ['users.organizations.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['volunteer_id'], ['patschema.my_volunteers.id'], ondelete='CASCADE'),
        sa.UniqueConstraint('org_id', 'volunteer_id', 'ehr', 'source_id', name='uq_my_volunteers_document_reference'),
        ],        
        schema='patschema'
    )
    


    create_table_safely('my_volunteers_medication',
        [
        sa.Column('id', sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column('org_id', sa.BigInteger(), nullable=False),
        sa.Column('volunteer_id', sa.BigInteger(), nullable=False),
        
        # IDs from FHIR Model
        sa.Column('ehr', sa.String(), nullable=False),
        sa.Column('source_id', sa.String(), nullable=False),
        
        # Medication fields - derived from KitsaFhirMedicationRequest
        sa.Column('med_code', sa.String()),
        sa.Column('med_name', sa.String()),
        sa.Column('med_other_name', sa.String()),
        sa.Column('med_start_date', sa.DateTime()),
        sa.Column('med_end_date', sa.DateTime()),
        
        sa.Column('med_dosage', sa.String()),
        sa.Column('med_frequency', sa.String()),
        sa.Column('med_route', sa.String()),
        sa.Column('med_reason', sa.String()),
        
        sa.Column('med_category', sa.String()),
        sa.Column('med_status', sa.String()),
        sa.Column('med_intent', sa.String()),
        
        sa.Column('med_reference', sa.String()),

        sa.Column('med_other_info', JSONB(), nullable=False, server_default='{}'),
        sa.Column('created_at'  , sa.DateTime(timezone=True)    , server_default=sa.text('now()'), nullable=False),
        sa.Column('created_by'  , sa.BigInteger()               , nullable=True),
        sa.Column('updated_at'  , sa.DateTime(timezone=True)    , server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_by'  , sa.BigInteger()               , nullable=True),
        ],
        [
        sa.PrimaryKeyConstraint('id'),
        sa.ForeignKeyConstraint(['org_id'], ['users.organizations.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['volunteer_id'], ['patschema.my_volunteers.id'], ondelete='CASCADE'),
        sa.UniqueConstraint('org_id', 'volunteer_id', 'ehr', 'source_id', name='uq_my_volunteers_medications'),
        ],        
        schema='patschema'
    )
    

    create_table_safely('my_volunteers_observation_vs',
        [
        sa.Column('id', sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column('org_id', sa.BigInteger(), nullable=False),
        sa.Column('volunteer_id', sa.BigInteger(), nullable=False),
        
        # IDs from FHIR Model
        sa.Column('ehr', sa.String(), nullable=False),
        sa.Column('source_id', sa.String(), nullable=False),
        
        # Vital sign fields - derived from KitsaFhirObservationVitalSign
        sa.Column('vs_code', sa.String()),
        sa.Column('vs_name', sa.String()),
        sa.Column('vs_start_date', sa.DateTime()),
        sa.Column('vs_end_date', sa.DateTime()),
        
        sa.Column('vs_result_value', sa.String()),
        sa.Column('vs_result_unit', sa.String()),
        sa.Column('vs_ref_range', sa.String()),
        sa.Column('vs_ref_range_low', sa.String()),
        sa.Column('vs_ref_range_high', sa.String()),
        
        sa.Column('vs_position', sa.String()),
        sa.Column('vs_method', sa.String()),
        
        sa.Column('vs_category', sa.String()),
        sa.Column('vs_status', sa.String()),
        sa.Column('vs_severity', sa.String()),
        
        sa.Column('vs_other_info', JSONB(), nullable=False, server_default='{}'),
        sa.Column('created_at'  , sa.DateTime(timezone=True)    , server_default=sa.text('now()'), nullable=False),
        sa.Column('created_by'  , sa.BigInteger()               , nullable=True),
        sa.Column('updated_at'  , sa.DateTime(timezone=True)    , server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_by'  , sa.BigInteger()               , nullable=True),
        ],
        [
        sa.PrimaryKeyConstraint('id'),
        sa.ForeignKeyConstraint(['org_id'], ['users.organizations.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['volunteer_id'], ['patschema.my_volunteers.id'], ondelete='CASCADE'),
        sa.UniqueConstraint('org_id', 'volunteer_id', 'ehr', 'source_id', name='uq_my_volunteers_vital_signs'),
        ],        
        schema='patschema'
    )
    
    

    create_table_safely('my_volunteers_observation_lb',
        [
        sa.Column('id', sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column('org_id', sa.BigInteger(), nullable=False),
        sa.Column('volunteer_id', sa.BigInteger(), nullable=False),
        
        # IDs from FHIR Model
        sa.Column('ehr', sa.String(), nullable=False),
        sa.Column('source_id', sa.String(), nullable=False),
        
        # Lab result fields - derived from KitsaFhirObservationLabResult
        sa.Column('lb_code', sa.String()),
        sa.Column('lb_name', sa.String()),
        sa.Column('lb_start_date', sa.DateTime()),
        sa.Column('lb_end_date', sa.DateTime()),
        
        sa.Column('lb_result_value', sa.String()),
        sa.Column('lb_result_unit', sa.String()),
        sa.Column('lb_ref_range', sa.String()),
        sa.Column('lb_ref_range_low', sa.String()),
        sa.Column('lb_ref_range_high', sa.String()),
        
        sa.Column('lb_category', sa.String()),
        sa.Column('lb_status', sa.String()),
        sa.Column('lb_severity', sa.String()),
        
        sa.Column('lb_other_info', JSONB(), nullable=False, server_default='{}'),
        sa.Column('created_at'  , sa.DateTime(timezone=True)    , server_default=sa.text('now()'), nullable=False),
        sa.Column('created_by'  , sa.BigInteger()               , nullable=True),
        sa.Column('updated_at'  , sa.DateTime(timezone=True)    , server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_by'  , sa.BigInteger()               , nullable=True),
        ],
        [
        sa.PrimaryKeyConstraint('id'),
        sa.ForeignKeyConstraint(['org_id'], ['users.organizations.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['volunteer_id'], ['patschema.my_volunteers.id'], ondelete='CASCADE'),
        sa.UniqueConstraint('org_id', 'volunteer_id', 'ehr', 'source_id', name='uq_my_volunteers_lab_results'),
        ],        
        schema='patschema'
    )


    create_table_safely('my_volunteers_patient_notes',
        [
        sa.Column('id', sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column('org_id', sa.BigInteger(), nullable=False),
        sa.Column('volunteer_id', sa.BigInteger(), nullable=False),
        
        # IDs from FHIR Model
        sa.Column('ehr', sa.String(), nullable=False),
        sa.Column('internal_id', sa.Integer(), nullable=False),
        sa.Column('source_id', sa.String()),
        
        # Notes fields - from KitsaFhirPatientNotes
        sa.Column('clinical_notes_text', sa.Text()),
        sa.Column('clinical_notes_date', sa.String()),
        sa.Column('clinical_notes_category', sa.String()),
        sa.Column('clinical_notes_text_hash', sa.String()),
        
        sa.Column('created_at'  , sa.DateTime(timezone=True)    , server_default=sa.text('now()'), nullable=False),
        sa.Column('created_by'  , sa.BigInteger()               , nullable=True),
        sa.Column('updated_at'  , sa.DateTime(timezone=True)    , server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_by'  , sa.BigInteger()               , nullable=True),
        ],
        [
        sa.PrimaryKeyConstraint('id'),
        sa.ForeignKeyConstraint(['org_id'], ['users.organizations.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['volunteer_id'], ['patschema.my_volunteers.id'], ondelete='CASCADE'),
        sa.UniqueConstraint('org_id', 'volunteer_id', 'ehr', 'internal_id' , name='uq_my_volunteers_notes'),
        ],        
        schema='patschema'
    )
    

    create_table_safely('my_volunteers_patient_notes_embeddings',
       [
        sa.Column('id', sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column('org_id', sa.BigInteger(), nullable=False),
        sa.Column('volunteer_id', sa.BigInteger(), nullable=False),
        
        sa.Column('ehr', sa.String(), nullable=False),
        sa.Column('internal_id', sa.Integer(), nullable=False),
        sa.Column('embedding_model_name', sa.String(), nullable=False),
        sa.Column('chunk_id', sa.Integer(), nullable=False),

        sa.Column('clinical_notes_token_count', sa.Integer()),
        sa.Column('clinical_notes_text_hash', sa.String()),
        sa.Column('chunk_text', sa.String()),
        sa.Column('chunk_start', sa.Integer()),
        sa.Column('chunk_token_count', sa.Integer()),
        sa.Column('chunk_embeddings_1024', Vector(1024)),
        sa.Column('embedding_model_length', sa.Integer()),
        sa.Column('created_at'  , sa.DateTime(timezone=True)    , server_default=sa.text('now()'), nullable=False),
        sa.Column('created_by'  , sa.BigInteger()               , nullable=True),
        sa.Column('updated_at'  , sa.DateTime(timezone=True)    , server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_by'  , sa.BigInteger()               , nullable=True),
        ],
        [
        sa.PrimaryKeyConstraint('id'),
        sa.ForeignKeyConstraint(['org_id'], ['users.organizations.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['volunteer_id'], ['patschema.my_volunteers.id'], ondelete='CASCADE'),
        sa.UniqueConstraint('org_id', 'volunteer_id', 'ehr', 'internal_id', 'embedding_model_name', 'chunk_id', name='uq_my_volunteers_notes_embeddings'),
        ],
        schema='patschema'
    )

    create_table_safely('my_volunteers_procedure',
        [
        sa.Column('id', sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column('org_id', sa.BigInteger(), nullable=False),
        sa.Column('volunteer_id', sa.BigInteger(), nullable=False),
        
        # IDs from FHIR Model
        sa.Column('ehr', sa.String(), nullable=False),
        sa.Column('source_id', sa.String(), nullable=False),
        
        # Procedure fields - derived from KitsaFhirPatientProcedure
        sa.Column('proc_code', sa.String()),
        sa.Column('proc_name', sa.String()),
        sa.Column('proc_start_date', sa.DateTime(timezone=True)),
        sa.Column('proc_end_date', sa.DateTime()),
        
        sa.Column('proc_result_value', sa.String()),
        sa.Column('proc_result_unit', sa.String()),
        
        sa.Column('proc_category', sa.String()),
        sa.Column('proc_status', sa.String()),
        sa.Column('proc_severity', sa.String()),
        
        sa.Column('proc_other_info', JSONB(), nullable=False, server_default='{}'),
        sa.Column('created_at'  , sa.DateTime(timezone=True)    , server_default=sa.text('now()'), nullable=False),
        sa.Column('created_by'  , sa.BigInteger()               , nullable=True),
        sa.Column('updated_at'  , sa.DateTime(timezone=True)    , server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_by'  , sa.BigInteger()               , nullable=True),
        ],
        [
        sa.PrimaryKeyConstraint('id'),
        sa.ForeignKeyConstraint(['org_id'], ['users.organizations.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['volunteer_id'], ['patschema.my_volunteers.id'], ondelete='CASCADE'),
        sa.UniqueConstraint('org_id', 'volunteer_id', 'ehr', 'source_id', name='uq_my_volunteers_procedures'),
        ],        
        schema='patschema'
    )


    create_table_safely('my_volunteers_medical_history',
        [
        sa.Column('id', sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column('org_id', sa.BigInteger(), nullable=False),
        sa.Column('volunteer_id', sa.BigInteger(), nullable=False),
        
        # IDs from FHIR Model
        sa.Column('ehr', sa.String(), nullable=False),
        sa.Column('source_id', sa.String(), nullable=False),
        
        # Medical history fields
        sa.Column('mh_code', sa.String()),
        sa.Column('mh_name', sa.String()),
        sa.Column('mh_start_date', sa.DateTime()),
        sa.Column('mh_end_date', sa.DateTime()),
        
        sa.Column('mh_category', sa.String()),
        sa.Column('mh_status', sa.String()),
        sa.Column('mh_severity', sa.String()),
        
        sa.Column('mh_other_info', JSONB(), nullable=False, server_default='{}'),
        sa.Column('created_at'  , sa.DateTime(timezone=True)    , server_default=sa.text('now()'), nullable=False),
        sa.Column('created_by'  , sa.BigInteger()               , nullable=True),
        sa.Column('updated_at'  , sa.DateTime(timezone=True)    , server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_by'  , sa.BigInteger()               , nullable=True),
        ],
        [
        sa.PrimaryKeyConstraint('id'),
        sa.ForeignKeyConstraint(['org_id'], ['users.organizations.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['volunteer_id'], ['patschema.my_volunteers.id'], ondelete='CASCADE'),
        sa.UniqueConstraint('org_id', 'volunteer_id', 'ehr', 'source_id', name='uq_my_volunteers_medical_history'),
        ],        
        schema='patschema'
    )
    
    create_table_safely('my_volunteers_allergy_intolerance',
        [
        sa.Column('id', sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column('org_id', sa.BigInteger(), nullable=False),
        sa.Column('volunteer_id', sa.BigInteger(), nullable=False),
        
        # IDs from FHIR Model
        sa.Column('ehr', sa.String(), nullable=False),
        sa.Column('source_id', sa.String(), nullable=False),

        # Allergy Intolerance fields - derived from KitsaFhirAllergyIntolerance
        sa.Column('alrgint_code', sa.String()),
        sa.Column('alrgint_name', sa.String()),
        sa.Column('alrgint_start_date', sa.DateTime(timezone=True)),
        sa.Column('alrgint_end_date', sa.DateTime()),
        
        sa.Column('alrgint_reaction', sa.String()),
        
        sa.Column('alrgint_category', sa.String()),
        sa.Column('alrgint_status', sa.String()),
        sa.Column('alrgint_severity', sa.String()),
        
        sa.Column('alrgint_other_info', JSONB(), nullable=False, server_default='{}'),
        sa.Column('created_at'  , sa.DateTime(timezone=True)    , server_default=sa.text('now()'), nullable=False),
        sa.Column('created_by'  , sa.BigInteger()               , nullable=True),
        sa.Column('updated_at'  , sa.DateTime(timezone=True)    , server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_by'  , sa.BigInteger()               , nullable=True),
        ],
        [
        sa.PrimaryKeyConstraint('id'),
        sa.ForeignKeyConstraint(['org_id'], ['users.organizations.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['volunteer_id'], ['patschema.my_volunteers.id'], ondelete='CASCADE'),
        sa.UniqueConstraint('org_id', 'ehr', 'volunteer_id', 'source_id', name='uq_my_volunteers_allergy_intolerance'),
        ],
        schema='patschema'
    )

    create_table_safely('my_volunteers_queries',
        [
        sa.Column('id', sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column('org_id', sa.BigInteger(), nullable=False),

        sa.Column('query_title', sa.String(), nullable=False),
        sa.Column('query', JSONB(), nullable=False, server_default='{}'),
        sa.Column('query_display', sa.String()),

        sa.Column('notes', sa.String()),
        sa.Column('tags', sa.ARRAY(sa.String()), nullable=False, server_default='{}'),
        sa.Column('additional_info', JSONB(), nullable=False, server_default='{}'),
        sa.Column('created_at'  , sa.DateTime(timezone=True)    , server_default=sa.text('now()'), nullable=False),
        sa.Column('created_by'  , sa.BigInteger()               , nullable=True),
        sa.Column('updated_at'  , sa.DateTime(timezone=True)    , server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_by'  , sa.BigInteger()               , nullable=True),
        ],
        [
        sa.PrimaryKeyConstraint('id'),
        sa.ForeignKeyConstraint(['org_id'], ['users.organizations.id'], ondelete='CASCADE'),
        sa.UniqueConstraint('org_id', 'query_title', name='uq_my_volunteers_queries')
        ],
        schema='patschema'
    )

    create_table_safely('my_volunteers_documents',
        [
        sa.Column('id', sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column('org_id', sa.BigInteger(), nullable=False),
        sa.Column('volunteer_id', sa.BigInteger(), nullable=False),
        sa.Column('source_id', sa.String(), nullable=False),

        sa.Column('source', sa.String()),
        sa.Column('fhir_reference', sa.String()),
        sa.Column('doc_title', sa.String()),
        sa.Column('doc_filetype', sa.String()),
        sa.Column('doc_hash', sa.Text()),
        sa.Column('doc_date', sa.DateTime()),
        sa.Column('doc_type', sa.String()),
        sa.Column('doc_category', sa.String()),
        sa.Column('doc_status', sa.String()),

        sa.Column('doc_filename', sa.String()),
        sa.Column('ocr_status', JSONB(), nullable=False, server_default='{}'),
        sa.Column('s3_key', sa.String()),

        sa.Column('notes', sa.String()),
        sa.Column('tags', sa.ARRAY(sa.String()), nullable=False, server_default='{}'),
        sa.Column('additional_info', JSONB(), nullable=False, server_default='{}'),
        
        sa.Column('created_at'  , sa.DateTime(timezone=True)    , server_default=sa.text('now()'), nullable=False),
        sa.Column('created_by'  , sa.BigInteger()               , nullable=True),
        sa.Column('updated_at'  , sa.DateTime(timezone=True)    , server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_by'  , sa.BigInteger()               , nullable=True),
        ],
        [
        sa.PrimaryKeyConstraint('id'),
        sa.ForeignKeyConstraint(['org_id'], ['users.organizations.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['volunteer_id'], ['patschema.my_volunteers.id'], ondelete='CASCADE'),
        sa.UniqueConstraint('org_id', 'volunteer_id', 'source_id', name='uq_my_volunteers_documents'),
        ],        
        schema='patschema'
    )

    create_table_safely('my_volunteers_ehr_embeddings',
       [
        sa.Column('id', sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column('org_id', sa.BigInteger(), nullable=False),
        sa.Column('volunteer_id', sa.BigInteger(), nullable=False),
        
        sa.Column('ehr', sa.String(), nullable=False),
        sa.Column('embedding_model_name', sa.String(), nullable=False),
        sa.Column('ehr_section_name', sa.String(), nullable=False),
        sa.Column('ehr_section_hash', sa.String(), nullable=False),
        sa.Column('chunk_id', sa.Integer(), nullable=False),

        sa.Column('chunk_text', sa.String()),
        sa.Column('chunk_embeddings_1024', Vector(1024)),
        sa.Column('chunk_token_count', sa.Integer()),

        sa.Column('created_at'  , sa.DateTime(timezone=True)    , server_default=sa.text('now()'), nullable=False),
        sa.Column('created_by'  , sa.BigInteger()               , nullable=True),
        sa.Column('updated_at'  , sa.DateTime(timezone=True)    , server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_by'  , sa.BigInteger()               , nullable=True),
        ],
        [
        sa.PrimaryKeyConstraint('id'),
        sa.ForeignKeyConstraint(['org_id'], ['users.organizations.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['volunteer_id'], ['patschema.my_volunteers.id'], ondelete='CASCADE'),
        sa.UniqueConstraint('org_id', 'volunteer_id', 'ehr', 'embedding_model_name', 'ehr_section_name', 'ehr_section_hash', 'chunk_id', name='uq_my_volunteers_ehr_embeddings'),
        ],
        schema='patschema'
    )

def downgrade() -> None:
    # Drop all tables in reverse order
    op.drop_table('my_volunteers_ehr_embeddings'            , schema='patschema')
    op.drop_table('my_volunteers_documents'                 , schema='patschema')
    op.drop_table('my_volunteers_queries'                   , schema='patschema')

    op.drop_table('my_volunteers_medical_history'           , schema='patschema')
    op.drop_table('my_volunteers_procedure'                 , schema='patschema')
    op.drop_table('my_volunteers_patient_notes'             , schema='patschema')
    op.drop_table('my_volunteers_patient_notes_embeddings'  , schema='patschema')
    
    op.drop_table('my_volunteers_observation_lb'            , schema='patschema')
    op.drop_table('my_volunteers_observation_vs'            , schema='patschema')
    op.drop_table('my_volunteers_medication'                , schema='patschema')
    op.drop_table('my_volunteers_document_reference'        , schema='patschema')
    op.drop_table('my_volunteers_diagnostic_report'         , schema='patschema')
    op.drop_table('my_volunteers_condition'                 , schema='patschema')
    op.drop_table('my_volunteers_care_plan'                 , schema='patschema')
    op.drop_table('my_volunteers_allergy_intolerance'       , schema='patschema')

    # My Volunteer Portal Tables    
    op.drop_table('my_volunteers_enrollment_status'         , schema='patschema')
    op.drop_table('my_volunteers_activity'                  , schema='patschema')
    op.drop_table('my_volunteers_data_store'                , schema='patschema')

    # Base My Volunteer Tables  
    op.drop_table('my_volunteers_address'                   , schema='patschema')
    op.drop_table('my_volunteers'                           , schema='patschema')