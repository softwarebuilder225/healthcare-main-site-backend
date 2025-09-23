"""fhir

Revision ID: cc806bb48ae4
Revises: d8458d969a7a
Create Date: 2025-09-15 15:31:37.525209

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.sql import func
from sqlalchemy.dialects import postgresql
from sqlalchemy.dialects.postgresql import JSONB
from common.utils.utils_alembic import create_table_safely


# revision identifiers, used by Alembic.
revision: str = 'cc806bb48ae4'
down_revision: Union[str, None] = 'd8458d969a7a'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:

    # Create the fhir schema
    op.execute('CREATE SCHEMA IF NOT EXISTS fhir')

    # Create fhir_patient table
   
    create_table_safely('fhir_patient',
        [
        sa.Column('id', sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column('org_id', sa.BigInteger(), nullable=False),
        sa.Column('ehr', sa.String(), nullable=False),
        sa.Column('source_id', sa.String(), nullable=False),

        sa.Column('mrn', sa.String(), nullable=True),
        sa.Column('birth_date', sa.Date(), nullable=True),
        sa.Column('age', sa.Integer(), nullable=True),
        sa.Column('race', sa.String(), nullable=True),
        sa.Column('ethnicity', sa.String(), nullable=True),
        sa.Column('birthsex', sa.String(), nullable=True),
        sa.Column('gender_identity', sa.String(), nullable=True),
        sa.Column('gender', sa.String(), nullable=True),
        sa.Column('name', postgresql.JSONB, nullable=True),
        sa.Column('active', sa.Boolean(), nullable=True),
        sa.Column('telecom', postgresql.JSONB, nullable=True),
        sa.Column('communication', postgresql.JSONB, nullable=True),

        sa.Column('other_info', postgresql.JSONB, nullable=True),
        sa.Column('created_at'  , sa.DateTime(timezone=True)    , server_default=sa.text('now()'), nullable=False),
        sa.Column('created_by'  , sa.BigInteger()               , nullable=True),
        sa.Column('updated_at'  , sa.DateTime(timezone=True)    , server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_by'  , sa.BigInteger()               , nullable=True),
        ],
        [
        sa.PrimaryKeyConstraint('id'),
        sa.ForeignKeyConstraint(['org_id'], ['users.organizations.id'], ondelete='CASCADE'),
        sa.UniqueConstraint('org_id', 'ehr', 'source_id', name='uq_fhir_patient'),
        ],
        schema='fhir'
    )


    # Create fhir_patient_address table
    create_table_safely('fhir_patient_address',
        [
        sa.Column('id', sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column('org_id', sa.BigInteger(), nullable=False),
        sa.Column('ehr', sa.String(), nullable=False),
        sa.Column('fhir_patient_id', sa.BigInteger(), nullable=False),
        sa.Column('source_id', sa.String(), nullable=False),

        sa.Column('period_start', sa.DateTime(timezone=True), nullable=True),
        sa.Column('city', sa.String(), nullable=True),
        sa.Column('line', postgresql.JSONB, nullable=True),
        sa.Column('postal_code', sa.String(), nullable=True),
        sa.Column('state', sa.String(), nullable=True),
        sa.Column('iso_country_code', sa.String()),

        sa.Column('other_info', postgresql.JSONB, nullable=True),
        sa.Column('created_at'  , sa.DateTime(timezone=True)    , server_default=sa.text('now()'), nullable=False),
        sa.Column('created_by'  , sa.BigInteger()               , nullable=True),
        sa.Column('updated_at'  , sa.DateTime(timezone=True)    , server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_by'  , sa.BigInteger()               , nullable=True),
        ],
        [
        sa.PrimaryKeyConstraint('id'),
        sa.ForeignKeyConstraint(['org_id'], ['users.organizations.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['fhir_patient_id'], ['fhir.fhir_patient.id'], ondelete='CASCADE'),
        sa.UniqueConstraint('org_id', 'ehr', 'fhir_patient_id', 'source_id', name='uq_fhir_patient_address'),
        ],
        schema='fhir'
    )

    # Create fhir_care_plan table
    create_table_safely('fhir_care_plan',
        [
        sa.Column('id', sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column('org_id', sa.BigInteger(), nullable=False),
        sa.Column('ehr', sa.String(), nullable=False),
        sa.Column('fhir_patient_id', sa.BigInteger(), nullable=False),
        sa.Column('source_id', sa.String(), nullable=False),

        sa.Column('created', sa.DateTime(timezone=True), nullable=True),
        sa.Column('subject_reference', sa.String(), nullable=True),
        sa.Column('subject_display', sa.String(), nullable=True),
        sa.Column('text_div', sa.Text(), nullable=True),
        sa.Column('text_status', sa.String(), nullable=True),
        sa.Column('category_coding_code', postgresql.JSONB, nullable=True),
        sa.Column('intent', sa.String(), nullable=True),
        sa.Column('status', sa.String(), nullable=True),

        sa.Column('other_info', postgresql.JSONB, nullable=True),
        sa.Column('created_at'  , sa.DateTime(timezone=True)    , server_default=sa.text('now()'), nullable=False),
        sa.Column('created_by'  , sa.BigInteger()               , nullable=True),
        sa.Column('updated_at'  , sa.DateTime(timezone=True)    , server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_by'  , sa.BigInteger()               , nullable=True),
        ],
        [
        sa.PrimaryKeyConstraint('id'),
        sa.ForeignKeyConstraint(['org_id'], ['users.organizations.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['fhir_patient_id'], ['fhir.fhir_patient.id'], ondelete='CASCADE'),
        sa.UniqueConstraint('org_id', 'ehr', 'fhir_patient_id', 'source_id', name='uq_fhir_care_plan'),
        ],
        schema='fhir'
    )
    

    # Create fhir_condition table
    create_table_safely('fhir_condition',
        [
        sa.Column('id', sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column('org_id', sa.BigInteger(), nullable=False),
        sa.Column('ehr', sa.String(), nullable=False),
        sa.Column('fhir_patient_id', sa.BigInteger(), nullable=False),
        sa.Column('source_id', sa.String(), nullable=False),

        sa.Column('code_coding', postgresql.JSONB, nullable=True),
        sa.Column('verification_status_coding', postgresql.JSONB, nullable=True),
        sa.Column('subject_reference', sa.String(), nullable=True),
        sa.Column('subject_display', sa.String(), nullable=True),
        sa.Column('recorded_date', sa.DateTime(timezone=True), nullable=True),
        sa.Column('encounter_reference', sa.String(), nullable=True),
        sa.Column('category', postgresql.JSONB, nullable=True),
        sa.Column('clinical_status_coding', postgresql.JSONB, nullable=True),
        sa.Column('onset_date_time', sa.DateTime(timezone=True), nullable=True),

        sa.Column('other_info', postgresql.JSONB, nullable=True),
        sa.Column('created_at'  , sa.DateTime(timezone=True)    , server_default=sa.text('now()'), nullable=False),
        sa.Column('created_by'  , sa.BigInteger()               , nullable=True),
        sa.Column('updated_at'  , sa.DateTime(timezone=True)    , server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_by'  , sa.BigInteger()               , nullable=True),
        ],
        [
        sa.PrimaryKeyConstraint('id'),
        sa.ForeignKeyConstraint(['org_id'], ['users.organizations.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['fhir_patient_id'], ['fhir.fhir_patient.id'], ondelete='CASCADE'),
        sa.UniqueConstraint('org_id', 'ehr', 'fhir_patient_id', 'source_id', name='uq_fhir_condition'),
        ],
        schema='fhir'
    )

    # Create fhir_diagnostic_report table
    create_table_safely('fhir_diagnostic_report',
        [
        sa.Column('id', sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column('org_id', sa.BigInteger(), nullable=False),
        sa.Column('ehr', sa.String(), nullable=False),
        sa.Column('fhir_patient_id', sa.BigInteger(), nullable=False),
        sa.Column('source_id', sa.String(), nullable=False),

        sa.Column('result', postgresql.JSONB, nullable=True),
        sa.Column('code_text', sa.String(), nullable=True),
        sa.Column('effective_date_time', sa.DateTime(timezone=True), nullable=True),
        sa.Column('subject_reference', sa.String(), nullable=True),
        sa.Column('subject_display', sa.String(), nullable=True),
        sa.Column('encounter_reference', sa.String(), nullable=True),
        sa.Column('category', postgresql.JSONB, nullable=True),
        sa.Column('issued', sa.DateTime(timezone=True), nullable=True),
        sa.Column('status', sa.String(), nullable=True),

        sa.Column('other_info', postgresql.JSONB, nullable=True),
        sa.Column('created_at'  , sa.DateTime(timezone=True)    , server_default=sa.text('now()'), nullable=False),
        sa.Column('created_by'  , sa.BigInteger()               , nullable=True),
        sa.Column('updated_at'  , sa.DateTime(timezone=True)    , server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_by'  , sa.BigInteger()               , nullable=True),
        ],
        [
        sa.PrimaryKeyConstraint('id'),
        sa.ForeignKeyConstraint(['org_id'], ['users.organizations.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['fhir_patient_id'], ['fhir.fhir_patient.id'], ondelete='CASCADE'),
        sa.UniqueConstraint('org_id', 'ehr', 'fhir_patient_id', 'source_id', name='uq_fhir_diagnostic_report'),
        ],
        schema='fhir'
    )

    # Create fhir_document_reference table
    create_table_safely('fhir_document_reference',
        [
        sa.Column('id', sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column('org_id', sa.BigInteger(), nullable=False),
        sa.Column('ehr', sa.String(), nullable=False),
        sa.Column('fhir_patient_id', sa.BigInteger(), nullable=False),
        sa.Column('source_id', sa.String(), nullable=False),

        sa.Column('date', sa.DateTime(timezone=True), nullable=True),
        sa.Column('identifier', postgresql.JSONB, nullable=True),
        sa.Column('custodian_reference', sa.String(), nullable=True),
        sa.Column('author', postgresql.JSONB, nullable=True),
        sa.Column('subject_reference', sa.String(), nullable=True),
        sa.Column('subject_display', sa.String(), nullable=True),
        sa.Column('type_coding', postgresql.JSONB, nullable=True),
        sa.Column('content', postgresql.JSONB, nullable=True),
        sa.Column('context_period_start', sa.DateTime(timezone=True), nullable=True),
        sa.Column('context_period_end', sa.DateTime(timezone=True), nullable=True),
        sa.Column('context_encounter', postgresql.JSONB, nullable=True),
        sa.Column('category', postgresql.JSONB, nullable=True),
        sa.Column('status', sa.String(), nullable=True),

        sa.Column('other_info', postgresql.JSONB, nullable=True),     
        sa.Column('created_at'  , sa.DateTime(timezone=True)    , server_default=sa.text('now()'), nullable=False),
        sa.Column('created_by'  , sa.BigInteger()               , nullable=True),
        sa.Column('updated_at'  , sa.DateTime(timezone=True)    , server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_by'  , sa.BigInteger()               , nullable=True),   ],
        [
        sa.PrimaryKeyConstraint('id'),
        sa.ForeignKeyConstraint(['org_id'], ['users.organizations.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['fhir_patient_id'], ['fhir.fhir_patient.id'], ondelete='CASCADE'),
        sa.UniqueConstraint('org_id', 'ehr', 'fhir_patient_id', 'source_id', name='uq_fhir_document_reference'),
        ],
        schema='fhir'
    )

    # Create fhir_medication table
    create_table_safely('fhir_medication',
        [
        sa.Column('id', sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column('org_id', sa.BigInteger(), nullable=False),
        sa.Column('ehr', sa.String(), nullable=False),
        sa.Column('fhir_patient_id', sa.BigInteger(), nullable=False),
        sa.Column('source_id', sa.String(), nullable=False),

        sa.Column('code_coding', postgresql.JSONB, nullable=True),

        sa.Column('other_info', postgresql.JSONB, nullable=True),      
        sa.Column('created_at'  , sa.DateTime(timezone=True)    , server_default=sa.text('now()'), nullable=False),
        sa.Column('created_by'  , sa.BigInteger()               , nullable=True),
        sa.Column('updated_at'  , sa.DateTime(timezone=True)    , server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_by'  , sa.BigInteger()               , nullable=True),  ],
        [
        sa.PrimaryKeyConstraint('id'),
        sa.ForeignKeyConstraint(['org_id'], ['users.organizations.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['fhir_patient_id'], ['fhir.fhir_patient.id'], ondelete='CASCADE'),
        sa.UniqueConstraint('org_id', 'ehr', 'fhir_patient_id', 'source_id', name='uq_fhir_medication'),
        ],
        schema='fhir'
    )

    # Create fhir_medication_request table
    create_table_safely('fhir_medication_request',
        [
        sa.Column('id', sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column('org_id', sa.BigInteger(), nullable=False),
        sa.Column('ehr', sa.String(), nullable=False),
        sa.Column('fhir_patient_id', sa.BigInteger(), nullable=False),
        sa.Column('source_id', sa.String(), nullable=False),

        sa.Column('requester_reference', sa.String(), nullable=True),
        sa.Column('medication_reference_reference', sa.String(), nullable=True),
        sa.Column('reported_boolean', sa.Boolean(), nullable=True),
        sa.Column('authored_on', sa.DateTime(timezone=True), nullable=True),
        sa.Column('dosage_instruction', postgresql.JSONB, nullable=True),
        sa.Column('subject_reference', sa.String(), nullable=True),
        sa.Column('subject_display', sa.String(), nullable=True),
        sa.Column('encounter_reference', sa.String(), nullable=True),
        sa.Column('intent', sa.String(), nullable=True),
        sa.Column('status', sa.String(), nullable=True),

        sa.Column('other_info', postgresql.JSONB, nullable=True),      
        sa.Column('created_at'  , sa.DateTime(timezone=True)    , server_default=sa.text('now()'), nullable=False),
        sa.Column('created_by'  , sa.BigInteger()               , nullable=True),
        sa.Column('updated_at'  , sa.DateTime(timezone=True)    , server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_by'  , sa.BigInteger()               , nullable=True),  ],
        [
        sa.PrimaryKeyConstraint('id'),
        sa.ForeignKeyConstraint(['org_id'], ['users.organizations.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['fhir_patient_id'], ['fhir.fhir_patient.id'], ondelete='CASCADE'),
        sa.UniqueConstraint('org_id', 'ehr', 'fhir_patient_id', 'source_id', name='uq_fhir_medication_request'),
        ],
        schema='fhir'
    )

    # Create the fhir_medication_administration table
    create_table_safely('fhir_medication_administration',
        [
        sa.Column('id', sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column('org_id', sa.BigInteger(), nullable=False),
        sa.Column('ehr', sa.String(), nullable=False),
        sa.Column('fhir_patient_id', sa.BigInteger(), nullable=False),
        sa.Column('source_id', sa.String(), nullable=False),

        sa.Column('medication', sa.String(), nullable=True),
        sa.Column('dosage', JSONB(), nullable=True),
        sa.Column('recorded', sa.DateTime(timezone=True), nullable=True),
        sa.Column('occurrence_date_time', sa.DateTime(timezone=True), nullable=True),

        sa.Column('other_info', JSONB(), nullable=True),
        sa.Column('created_at'  , sa.DateTime(timezone=True)    , server_default=sa.text('now()'), nullable=False),
        sa.Column('created_by'  , sa.BigInteger()               , nullable=True),
        sa.Column('updated_at'  , sa.DateTime(timezone=True)    , server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_by'  , sa.BigInteger()               , nullable=True),
        ],
        [
        sa.PrimaryKeyConstraint('id'),
        sa.ForeignKeyConstraint(['org_id'], ['users.organizations.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['fhir_patient_id'], ['fhir.fhir_patient.id'], ondelete='CASCADE'),
        sa.UniqueConstraint('org_id', 'ehr', 'fhir_patient_id', 'source_id', name='uq_fhir_medication_administration'),
        ],
        schema='fhir'
    )    

    # Create fhir_observation_vs table
    create_table_safely('fhir_observation_vs',
        [
        sa.Column('id', sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column('org_id', sa.BigInteger(), nullable=False),
        sa.Column('ehr', sa.String(), nullable=False),
        sa.Column('fhir_patient_id', sa.BigInteger(), nullable=False),
        sa.Column('source_id', sa.String(), nullable=False),

        sa.Column('component', postgresql.JSONB, nullable=True),
        sa.Column('code_coding', postgresql.JSONB, nullable=True),
        sa.Column('effective_date_time', sa.Date(), nullable=True),
        sa.Column('subject_reference', sa.String(), nullable=True),
        sa.Column('subject_display', sa.String(), nullable=True),
        sa.Column('category', postgresql.JSONB, nullable=True),
        sa.Column('status', sa.String(), nullable=True),
        sa.Column('value_quantity_unit', sa.String(), nullable=True),
        sa.Column('value_quantity_code', sa.String(), nullable=True),
        sa.Column('value_quantity_value', sa.String(), nullable=True),
        sa.Column('code_text', sa.String(), nullable=True),
        sa.Column('value_string', sa.String(), nullable=True),
        sa.Column('value_codeable_concept_coding', postgresql.JSONB, nullable=True),

        sa.Column('other_info', postgresql.JSONB, nullable=True),
        sa.Column('created_at'  , sa.DateTime(timezone=True)    , server_default=sa.text('now()'), nullable=False),
        sa.Column('created_by'  , sa.BigInteger()               , nullable=True),
        sa.Column('updated_at'  , sa.DateTime(timezone=True)    , server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_by'  , sa.BigInteger()               , nullable=True),
        ],
        [
        sa.PrimaryKeyConstraint('id'),
        sa.ForeignKeyConstraint(['org_id'], ['users.organizations.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['fhir_patient_id'], ['fhir.fhir_patient.id'], ondelete='CASCADE'),
        sa.UniqueConstraint('org_id', 'ehr', 'fhir_patient_id', 'source_id', name='uq_fhir_observation_vs'),
        ],
        schema='fhir'
    )

    # Create fhir_observation_lb table
    create_table_safely('fhir_observation_lb',
        [
        sa.Column('id', sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column('org_id', sa.BigInteger(), nullable=False),
        sa.Column('ehr', sa.String(), nullable=False),
        sa.Column('fhir_patient_id', sa.BigInteger(), nullable=False),
        sa.Column('source_id', sa.String(), nullable=False),

        sa.Column('component', postgresql.JSONB, nullable=True),
        sa.Column('code_coding', postgresql.JSONB, nullable=True),
        sa.Column('effective_date_time', sa.Date(), nullable=True),
        sa.Column('subject_reference', sa.String(), nullable=True),
        sa.Column('subject_display', sa.String(), nullable=True),
        sa.Column('category', postgresql.JSONB, nullable=True),
        sa.Column('status', sa.String(), nullable=True),
        sa.Column('value_quantity_unit', sa.String(), nullable=True),
        sa.Column('value_quantity_code', sa.String(), nullable=True),
        sa.Column('value_quantity_value', sa.String(), nullable=True),
        sa.Column('reference_range', sa.String(), nullable=True),
        sa.Column('code_text', sa.String(), nullable=True),
        sa.Column('value_string', sa.String(), nullable=True),
        sa.Column('value_codeable_concept_coding', postgresql.JSONB, nullable=True),

        sa.Column('other_info', postgresql.JSONB, nullable=True),
        sa.Column('created_at'  , sa.DateTime(timezone=True)    , server_default=sa.text('now()'), nullable=False),
        sa.Column('created_by'  , sa.BigInteger()               , nullable=True),
        sa.Column('updated_at'  , sa.DateTime(timezone=True)    , server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_by'  , sa.BigInteger()               , nullable=True),
        ],
        [
        sa.PrimaryKeyConstraint('id'),
        sa.ForeignKeyConstraint(['org_id'], ['users.organizations.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['fhir_patient_id'], ['fhir.fhir_patient.id'], ondelete='CASCADE'),
        sa.UniqueConstraint('org_id', 'ehr', 'fhir_patient_id', 'source_id', name='uq_fhir_observation_lb'),
        ],
        schema='fhir'
    )    


    # Create fhir_patient_notes table
    create_table_safely('fhir_patient_notes',
        [
        sa.Column('id', sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column('org_id', sa.BigInteger()),
        sa.Column('ehr', sa.String(), nullable=False),
        sa.Column('fhir_patient_id', sa.BigInteger()),
        sa.Column('internal_id', sa.Integer(), nullable=False),
        sa.Column('source_id', sa.String(), nullable=True),

        sa.Column('clinical_notes_type', sa.String()),
        sa.Column('clinical_notes_date', sa.String()),
        sa.Column('clinical_notes_text', sa.String()),
        sa.Column('clinical_notes_text_hash', sa.String()),

        sa.Column('other_info', postgresql.JSONB, nullable=True),
        sa.Column('created_at'  , sa.DateTime(timezone=True)    , server_default=sa.text('now()'), nullable=False),
        sa.Column('created_by'  , sa.BigInteger()               , nullable=True),
        sa.Column('updated_at'  , sa.DateTime(timezone=True)    , server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_by'  , sa.BigInteger()               , nullable=True),
        ],
        [
        sa.PrimaryKeyConstraint('id'),
        sa.ForeignKeyConstraint(['org_id'], ['users.organizations.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['fhir_patient_id'], ['fhir.fhir_patient.id'], ondelete='CASCADE'),
        sa.UniqueConstraint('org_id', 'ehr', 'fhir_patient_id', 'internal_id', name='uq_fhir_patient_notes'),
        ],
        schema='fhir'
    )


    # Create the fhir_patient_procedure table
    create_table_safely('fhir_patient_procedure',
        [
        sa.Column('id', sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column('org_id', sa.BigInteger(), nullable=False),
        sa.Column('ehr', sa.String(), nullable=False),
        sa.Column('fhir_patient_id', sa.BigInteger(), nullable=False),
        sa.Column('source_id', sa.String(), nullable=False),

        sa.Column('status', sa.String(), nullable=True),
        sa.Column('code_coding', JSONB(), nullable=True),
        sa.Column('code_text', sa.String(), nullable=True),
        sa.Column('subject_reference', sa.String(), nullable=True),
        sa.Column('subject_display', sa.String(), nullable=True),
        sa.Column('performed_date_time', sa.DateTime(timezone=True), nullable=True),
        sa.Column('based_on', JSONB(), nullable=False, server_default='{}'),

        sa.Column('other_info', JSONB(), nullable=True),
        sa.Column('created_at'  , sa.DateTime(timezone=True)    , server_default=sa.text('now()'), nullable=False),
        sa.Column('created_by'  , sa.BigInteger()               , nullable=True),
        sa.Column('updated_at'  , sa.DateTime(timezone=True)    , server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_by'  , sa.BigInteger()               , nullable=True),
        ],
        [
        sa.PrimaryKeyConstraint('id'),
        sa.ForeignKeyConstraint(['org_id'], ['users.organizations.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['fhir_patient_id'], ['fhir.fhir_patient.id'], ondelete='CASCADE'),
        sa.UniqueConstraint('org_id', 'ehr', 'fhir_patient_id', 'source_id', name='uq_fhir_patient_procedure'),
        ],
        schema='fhir'
    )


    create_table_safely('fhir_allergy_intolerance',
        [
        sa.Column('id', sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column('org_id', sa.BigInteger(), nullable=False),
        sa.Column('ehr', sa.String(), nullable=False),
        sa.Column('fhir_patient_id', sa.BigInteger(), nullable=False),
        sa.Column('source_id', sa.String(), nullable=False),

        sa.Column('clinical_status_coding', postgresql.JSONB(), nullable=True),
        sa.Column('verification_status_coding', postgresql.JSONB(), nullable=True),
        sa.Column('code_coding', postgresql.JSONB(), nullable=True),
        sa.Column('code_text', sa.String(), nullable=True),
        sa.Column('patient_reference', sa.String(), nullable=True),
        sa.Column('patient_display', sa.String(), nullable=True),
        sa.Column('reaction', postgresql.JSONB(), nullable=True),
        sa.Column('category', postgresql.JSONB(), nullable=True),
        sa.Column('criticality', sa.String(), nullable=True),
        sa.Column('recorded_date', sa.DateTime(timezone=True), nullable=True),
        sa.Column('onset_date_time', sa.DateTime(timezone=True), nullable=True),
        sa.Column('last_occurrence_date', sa.DateTime(timezone=True), nullable=True),

        sa.Column('other_info', postgresql.JSONB(), nullable=True),    
        sa.Column('created_at'  , sa.DateTime(timezone=True)    , server_default=sa.text('now()'), nullable=False),
        sa.Column('created_by'  , sa.BigInteger()               , nullable=True),
        sa.Column('updated_at'  , sa.DateTime(timezone=True)    , server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_by'  , sa.BigInteger()               , nullable=True)
        ],
        [
        sa.PrimaryKeyConstraint('id'),
        sa.ForeignKeyConstraint(['org_id'], ['users.organizations.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['fhir_patient_id'], ['fhir.fhir_patient.id'], ondelete='CASCADE'),
        sa.UniqueConstraint('org_id', 'ehr', 'fhir_patient_id', 'source_id', name='uq_fhir_allergy_intolerance'),
        ],
        schema='fhir'
    )



def downgrade() -> None:
    # Drop all tables in reverse order
    op.drop_table('fhir_observation_vs', schema='fhir')
    op.drop_table('fhir_medication_request', schema='fhir')
    op.drop_table('fhir_medication', schema='fhir')
    op.drop_table('fhir_document_reference', schema='fhir')
    op.drop_table('fhir_diagnostic_report', schema='fhir')
    op.drop_table('fhir_condition', schema='fhir')
    op.drop_table('fhir_care_plan', schema='fhir')
    op.drop_table('fhir_patient_address', schema='fhir')
    op.drop_table('fhir_patient', schema='fhir')
    op.drop_table('fhir_medication_administration', schema='fhir')
    op.drop_table('fhir_observation_lb', schema='fhir')
    op.drop_table('fhir_patient_procedure', schema='fhir')
    op.drop_table('fhir_patient_notes', schema='fhir')
    op.drop_table('fhir_allergy_intolerance', schema='fhir')

    # Drop the schema if it's empty (optional)
    op.execute('DROP SCHEMA IF EXISTS fhir CASCADE')