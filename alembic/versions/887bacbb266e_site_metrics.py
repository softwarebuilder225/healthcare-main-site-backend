"""Site Metrics

Revision ID: 887bacbb266e
Revises: 56591058f1de
Create Date: 2025-04-21 00:10:46.709963

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql
from sqlalchemy.dialects.postgresql import ENUM
from common.utils.utils_alembic import create_table_safely


# revision identifiers, used by Alembic.
revision: str = '887bacbb266e'
down_revision: Union[str, None] = '56591058f1de'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    
    # Create enum types using PostgreSQL dialect ENUM
    metric_value_type = ENUM(
        'numeric', 'boolean', 'rating', 'text', 'list', 'json', 'date',
        name='metricvaluetype',
        schema='sites',
        create_type=False
    )

    metric_category = ENUM(
        'performance', 'operational', 'quality', 'compliance', 'financial', 'other',
        name='metriccategory',
        schema='sites',
        create_type=False
    )


    data_source = ENUM(
        'site_submitted', 'sponsor_requested', 'scraped', 'imported', 'manual', 'calculated',
        name='datasource',
        schema='sites',
        create_type=False
    )


    # Create site_statistics table
    create_table_safely('site_statistics',
    [
        sa.Column('id'                          , sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column('site_id'                     , sa.BigInteger(), nullable=False),

        # Trial statistics
        sa.Column('active_trials_count'         , sa.Integer(), default=0, nullable=True),
        sa.Column('recruiting_trials_count'     , sa.Integer(), default=0, nullable=True),
        sa.Column('completed_trials_count'      , sa.Integer(), default=0, nullable=True),
        sa.Column('total_trials_count'          , sa.Integer(), default=0, nullable=True),
    
        # Sponsor statistics
        sa.Column('unique_sponsors_count'       , sa.Integer(), default=0, nullable=True),
        sa.Column('sponsor_list'                , postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column('sponsor_list_manual'         , postgresql.JSONB(astext_type=sa.Text()), nullable=True),
    
        # Condition statistics  
        sa.Column('unique_conditions_count'     , sa.Integer(), default=0, nullable=True),
        sa.Column('top_conditions'              , postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column('all_conditions'              , postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column('all_conditions_manual'       , postgresql.JSONB(astext_type=sa.Text()), nullable=True),

        # Performance metrics   
        sa.Column('total_patients'              , sa.Integer(), default=0, nullable=True),
        sa.Column('total_patients_manual'       , sa.Integer(), default=0, nullable=True),
        sa.Column('total_enrolled_patients'     , sa.Integer(), default=0, nullable=True),
        sa.Column('total_screened_patients'     , sa.Integer(), default=0, nullable=True),

        sa.Column('avg_enrollment_rate'         , sa.Numeric(10, 2), nullable=True),
        sa.Column('avg_screening_failure_rate'  , sa.Numeric(5, 2), nullable=True),
        sa.Column('avg_retention_rate'          , sa.Numeric(5, 2), nullable=True),

        # Recruitment status summary
        sa.Column('recruitment_status_summary'  , postgresql.JSONB(astext_type=sa.Text()), nullable=True),

        # Time-based metrics
        sa.Column('first_trial_date'            , sa.DateTime(), nullable=True),
        sa.Column('last_trial_date'             , sa.DateTime(), nullable=True),
    
        sa.Column('created_at'                  , sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('created_by'                  , sa.BigInteger(), nullable=True),
        sa.Column('updated_at'                  , sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_by'                  , sa.BigInteger(), nullable=True),
    ],
    [
        sa.PrimaryKeyConstraint('id'),
        sa.ForeignKeyConstraint(['site_id'], ['sites.sites.id'], ondelete='CASCADE'),
        sa.UniqueConstraint('site_id', name='uq_site_statistics'),
        sa.Index('ix_site_statistics_site_id', 'site_id'),
    ],
        schema='sites'
    )


    # Create site_metric_definitions table
    create_table_safely('site_metric_definitions',
    [
        sa.Column('id'                  , sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column('metric_key'          , sa.String(100), nullable=False),
        sa.Column('display_name'        , sa.String(255), nullable=False),
        sa.Column('description'         , sa.Text(), nullable=True),
        sa.Column('metric_category'     , metric_category, nullable=False),
        sa.Column('metric_value_type'   , metric_value_type, nullable=False),

        sa.Column('unit'                , sa.String(50), nullable=True),
        sa.Column('min_value'           , sa.Numeric(), nullable=True),
        sa.Column('max_value'           , sa.Numeric(), nullable=True),
        sa.Column('options'             , postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column('category'            , sa.String(100), nullable=True),
        sa.Column('is_public'           , sa.Boolean(), server_default='true', nullable=False),
        sa.Column('source_description'  , sa.Text(), nullable=True),

        sa.Column('created_at'          , sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('created_by'          , sa.BigInteger(), nullable=True),
        sa.Column('updated_at'          , sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_by'          , sa.BigInteger(), nullable=True),
    ],
    [
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('metric_key', name='uq_metric_definition_key'),
        sa.Index('ix_site_metric_definitions_metric_key', 'metric_key'),
        sa.Index('ix_site_metric_definitions_category', 'category'),
    ],
        schema='sites'
    )

    # Create site_metric_values table
    create_table_safely('site_metric_values',
    [
        sa.Column('id'                  , sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column('site_id'             , sa.BigInteger(), nullable=False),
        sa.Column('definition_id'       , sa.BigInteger(), nullable=False),

        # Value fields based on metric type
        sa.Column('numeric_value'       , sa.Numeric(), nullable=True),
        sa.Column('boolean_value'       , sa.Boolean(), nullable=True),
        sa.Column('text_value'          , sa.Text(), nullable=True),
        sa.Column('json_value'          , postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column('date_value'          , sa.DateTime(), nullable=True),

        # Metadata
        sa.Column('source'              , data_source, nullable=False),
        sa.Column('source_reference'    , sa.String(255), nullable=True),
        sa.Column('confidence_score'    , sa.Numeric(5, 2), nullable=True),
        sa.Column('calculated_at'       , sa.DateTime(), server_default=sa.text('now()'), nullable=True),
        sa.Column('effective_date'      , sa.DateTime(), nullable=True),
        sa.Column('expiration_date'     , sa.DateTime(), nullable=True),

        sa.Column('created_at'          , sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('created_by'          , sa.BigInteger(), nullable=True),
        sa.Column('updated_at'          , sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_by'          , sa.BigInteger(), nullable=True),
    ],
    [
        sa.PrimaryKeyConstraint('id'),
        sa.ForeignKeyConstraint(['site_id'], ['sites.sites.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['definition_id'], ['sites.site_metric_definitions.id']),
        sa.UniqueConstraint('site_id', 'definition_id', name='uq_site_metric_values'),
        sa.Index('ix_site_metric_values_site_id', 'site_id'),
        sa.Index('ix_site_metric_values_definition_id', 'definition_id'),
    ],
        schema='sites'
    )



    # Create site_statistics_snapshots table
    create_table_safely('site_statistics_snapshots',
    [
        sa.Column('id', sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column('site_id', sa.BigInteger(), nullable=False),
        sa.Column('snapshot_date', sa.DateTime(), nullable=False, server_default=sa.text('now()')),

        # Core metrics at time of snapshot
        sa.Column('total_patients_count', sa.Integer(), nullable=True),
        sa.Column('active_trials_count', sa.Integer(), nullable=True),
        sa.Column('recruiting_trials_count', sa.Integer(), nullable=True),
        sa.Column('completed_trials_count', sa.Integer(), nullable=True),
        sa.Column('unique_sponsors_count', sa.Integer(), nullable=True), 
        sa.Column('unique_conditions_count', sa.Integer(), nullable=True),
        sa.Column('avg_enrollment_rate', sa.Numeric(10, 2), nullable=True),
        sa.Column('avg_screening_failure_rate', sa.Numeric(5, 2), nullable=True),
        sa.Column('avg_retention_rate', sa.Numeric(5, 2), nullable=True),
        sa.Column('full_statistics', postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('created_by', sa.BigInteger(), nullable=True),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_by', sa.BigInteger(), nullable=True),
    ],
    [
        sa.PrimaryKeyConstraint('id'),
        sa.ForeignKeyConstraint(['site_id'], ['sites.sites.id'], ondelete='CASCADE'),
        sa.UniqueConstraint('site_id', 'snapshot_date', name='uq_site_statistics_snapshot'),
        sa.Index('ix_site_statistics_snapshots_site_id', 'site_id'),
    ],
        schema='sites'
    )

    # Create site_compliance_records table
    create_table_safely('site_compliance_records',
    [
        sa.Column('id', sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column('site_id', sa.BigInteger(), nullable=False),

        # Certifications
        sa.Column('has_irb', sa.Boolean(), nullable=True),
        sa.Column('irb_name', sa.String(255), nullable=True),
        sa.Column('irb_contact', sa.String(255), nullable=True),
        sa.Column('irb_expiration', sa.DateTime(), nullable=True),

        # Regulatory inspections
        sa.Column('last_fda_inspection_date', sa.DateTime(), nullable=True),
        sa.Column('fda_inspection_result', sa.String(100), nullable=True),
        sa.Column('fda_483_issued', sa.Boolean(), nullable=True),
        sa.Column('fda_483_details', postgresql.JSONB(astext_type=sa.Text()), nullable=True),

        # Certifications and accreditations
        sa.Column('certifications', postgresql.JSONB(astext_type=sa.Text()), nullable=True),

        # Training records
        sa.Column('gcp_training_status', sa.String(50), nullable=True),
        sa.Column('gcp_training_date', sa.DateTime(), nullable=True),

        # Audit history
        sa.Column('last_sponsor_audit_date', sa.DateTime(), nullable=True),
        sa.Column('sponsor_audit_findings', postgresql.JSONB(astext_type=sa.Text()), nullable=True),

        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('created_by', sa.BigInteger(), nullable=True),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_by', sa.BigInteger(), nullable=True),
    ],
    [
        sa.PrimaryKeyConstraint('id'),
        sa.ForeignKeyConstraint(['site_id'], ['sites.sites.id'], ondelete='CASCADE'),
        sa.UniqueConstraint('site_id', name='uq_site_compliance_record'),
        sa.Index('ix_site_compliance_records_site_id', 'site_id'),
    ],
        schema='sites'
    )


def downgrade() -> None:
    # Drop tables in reverse order
    op.drop_table('site_compliance_records', schema='sites')
    op.drop_table('site_statistics_snapshots', schema='sites')
    op.drop_table('site_statistics', schema='sites')
    op.drop_table('site_metric_values', schema='sites')
    op.drop_table('site_metric_definitions', schema='sites')