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
        'number', 'percentage', 'boolean', 'text', 'date', 'datetime', 'json',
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

    # Create metric_definitions table
    create_table_safely('metric_definitions',
    [
        sa.Column('id', sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column('name', sa.String(255), nullable=False),
        sa.Column('key', sa.String(100), nullable=False),
        sa.Column('description', sa.Text(), nullable=True),
        sa.Column('category', metric_category, nullable=False),
        sa.Column('value_type', metric_value_type, nullable=False),
        sa.Column('unit', sa.String(50), nullable=True),
        sa.Column('display_format', sa.String(100), nullable=True),
        sa.Column('min_value', sa.Numeric(20, 6), nullable=True),
        sa.Column('max_value', sa.Numeric(20, 6), nullable=True),
        sa.Column('is_active', sa.Boolean(), server_default='true', nullable=False),
        sa.Column('calculation_formula', sa.Text(), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('created_by', sa.BigInteger(), nullable=True),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_by', sa.BigInteger(), nullable=True),
    ],
    [
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('key', name='uq_metric_key'),
        sa.Index('ix_metric_definitions_category', 'category'),
        sa.Index('ix_metric_definitions_value_type', 'value_type'),
    ],
        schema='sites'
    )

    # Create site_metric_values table
    create_table_safely('site_metric_values',
    [
        sa.Column('id', sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column('site_id', sa.BigInteger(), nullable=False),
        sa.Column('metric_id', sa.BigInteger(), nullable=False),
        sa.Column('value_numeric', sa.Numeric(20, 6), nullable=True),
        sa.Column('value_boolean', sa.Boolean(), nullable=True),
        sa.Column('value_text', sa.Text(), nullable=True),
        sa.Column('value_date', sa.Date(), nullable=True),
        sa.Column('value_datetime', sa.DateTime(timezone=True), nullable=True),
        sa.Column('value_json', postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column('source', data_source, nullable=False),
        sa.Column('source_reference', sa.String(255), nullable=True),
        sa.Column('effective_date', sa.Date(), nullable=False),
        sa.Column('expiration_date', sa.Date(), nullable=True),
        sa.Column('confidence_score', sa.Numeric(5, 2), nullable=True),
        sa.Column('notes', sa.Text(), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('created_by', sa.BigInteger(), nullable=True),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_by', sa.BigInteger(), nullable=True),
    ],
    [
        sa.PrimaryKeyConstraint('id'),
        sa.ForeignKeyConstraint(['site_id'], ['sites.sites.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['metric_id'], ['sites.metric_definitions.id']),
        sa.Index('ix_site_metric_values_site_id', 'site_id'),
        sa.Index('ix_site_metric_values_metric_id', 'metric_id'),
        sa.Index('ix_site_metric_values_effective_date', 'effective_date'),
    ],
        schema='sites'
    )

    # Create metric_thresholds table
    create_table_safely('metric_thresholds',
    [
        sa.Column('id', sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column('metric_id', sa.BigInteger(), nullable=False),
        sa.Column('name', sa.String(255), nullable=False),
        sa.Column('description', sa.Text(), nullable=True),
        sa.Column('min_value', sa.Numeric(20, 6), nullable=True),
        sa.Column('max_value', sa.Numeric(20, 6), nullable=True),
        sa.Column('color_code', sa.String(50), nullable=True),
        sa.Column('severity_level', sa.Integer(), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('created_by', sa.BigInteger(), nullable=True),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_by', sa.BigInteger(), nullable=True),
    ],
    [
        sa.PrimaryKeyConstraint('id'),
        sa.ForeignKeyConstraint(['metric_id'], ['sites.metric_definitions.id'], ondelete='CASCADE'),
        sa.Index('ix_metric_thresholds_metric_id', 'metric_id'),
    ],
        schema='sites'
    )

    # Create metric_aggregates table for storing calculated aggregate metric values
    create_table_safely('metric_aggregates',
    [
        sa.Column('id', sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column('metric_id', sa.BigInteger(), nullable=False),
        sa.Column('aggregate_type', sa.String(50), nullable=False),  # e.g., avg, min, max, sum, count
        sa.Column('filter_criteria', postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column('value_numeric', sa.Numeric(20, 6), nullable=True),
        sa.Column('value_json', postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column('sample_size', sa.Integer(), nullable=True),
        sa.Column('calculation_date', sa.DateTime(timezone=True), nullable=False),
        sa.Column('effective_date', sa.Date(), nullable=False),
        sa.Column('expiration_date', sa.Date(), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('created_by', sa.BigInteger(), nullable=True),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_by', sa.BigInteger(), nullable=True),
    ],
    [
        sa.PrimaryKeyConstraint('id'),
        sa.ForeignKeyConstraint(['metric_id'], ['sites.metric_definitions.id']),
        sa.Index('ix_metric_aggregates_metric_id', 'metric_id'),
        sa.Index('ix_metric_aggregates_aggregate_type', 'aggregate_type'),
        sa.Index('ix_metric_aggregates_effective_date', 'effective_date'),
    ],
        schema='sites'
    )


def downgrade() -> None:
    # Drop tables in reverse order
    op.drop_table('metric_aggregates', schema='sites')
    op.drop_table('metric_thresholds', schema='sites')
    op.drop_table('site_metric_values', schema='sites')
    op.drop_table('metric_definitions', schema='sites')