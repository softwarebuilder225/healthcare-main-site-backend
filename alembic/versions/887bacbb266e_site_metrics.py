"""Site Metrics

Revision ID: 887bacbb266e
Revises: dd49a787896e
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
down_revision: Union[str, None] = 'dd49a787896e'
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
        sa.Column('all_sponsors'                , sa.ARRAY(sa.String()), server_default='{}', nullable=True),
        sa.Column('top_sponsors_manual'         , postgresql.JSONB(astext_type=sa.Text()), nullable=True),
    
        # Condition statistics  
        sa.Column('unique_conditions_count'     , sa.Integer(), default=0, nullable=True),
        sa.Column('all_conditions'              , sa.ARRAY(sa.String()), server_default='{}', nullable=True),
        sa.Column('top_conditions_manual'       , postgresql.JSONB(astext_type=sa.Text()), nullable=True),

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
    ],
        schema='sites'
    )


def downgrade() -> None:
    # Drop tables in reverse order
    op.drop_table('site_statistics', schema='sites')
