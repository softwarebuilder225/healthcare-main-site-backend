"""mlops

Revision ID: 57e1c8002ca5
Revises: e5f6bbcef989
Create Date: 2026-01-18 20:38:30.725369

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql
from sqlalchemy.dialects.postgresql import ENUM
from common.utils.utils_alembic import create_table_safely


# revision identifiers, used by Alembic.
revision: str = '57e1c8002ca5'
down_revision: Union[str, None] = 'e5f6bbcef989'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    
    # Define enum types for table creation (enums already exist from schema file)
    purpose_type = ENUM('finetuning', 'benchmarking', name='purposetype', schema='kitsa', create_type=False)
    model_type = ENUM('base', 'finetuned', name='modeltype', schema='kitsa', create_type=False)
    
    # Create source_data_list table (referenced by other tables)
    create_table_safely('source_data_list',
    [
        sa.Column('id', sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column('name', sa.String(), nullable=False),
        sa.Column('version_id', sa.Integer(), nullable=False),
        sa.Column('description', sa.Text(), nullable=True),
        sa.Column('category', sa.String(100), nullable=False),
        sa.Column('purpose', purpose_type, nullable=False),
        sa.Column('num_samples', sa.Integer(), nullable=True),
        sa.Column('dataset_location', postgresql.JSONB(), server_default='{}', nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('created_by', sa.BigInteger(), nullable=True),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_by', sa.BigInteger(), nullable=True),
    ],
    [
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('name', 'version_id', name='uq_source_dataset_list'),
    ],
        schema='mlops'
    )
    
    # Create source_data_generation_jobs table
    create_table_safely('source_data_generation_jobs',
    [
        sa.Column('id', sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column('dataset_id', sa.BigInteger(), nullable=False),
        sa.Column('llm_model', sa.String(), nullable=False),
        sa.Column('status', sa.String(), nullable=True),
        sa.Column('stage_status', postgresql.JSONB(), server_default='{}', nullable=True),
        sa.Column('data_stats', postgresql.JSONB(), server_default='{}', nullable=True),
        sa.Column('token_usage_details', postgresql.JSONB(), server_default='{}', nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('created_by', sa.BigInteger(), nullable=True),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_by', sa.BigInteger(), nullable=True),
    ],
    [
        sa.PrimaryKeyConstraint('id'),
        sa.ForeignKeyConstraint(['dataset_id'], ['mlops.source_data_list.id'], ondelete='CASCADE'),
    ],
        schema='mlops'
    )
    
    # Create llm_model_list table (referenced by finetuning/benchmarking tables)
    create_table_safely('llm_model_list',
    [
        sa.Column('id', sa.Integer(), autoincrement=True, nullable=False),
        sa.Column('model_name', sa.String(255), nullable=False),
        sa.Column('model_type', model_type, nullable=False),
        sa.Column('model_location', postgresql.JSONB(), server_default='{}', nullable=True),
        sa.Column('config', postgresql.JSONB(), server_default='{}', nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('created_by', sa.BigInteger(), nullable=True),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_by', sa.BigInteger(), nullable=True),
    ],
    [
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('model_name', 'model_type', name='uq_llm_model_list'),
    ],
        schema='mlops'
    )
    
    # Create model_finetuning_results table
    create_table_safely('model_finetuning_results',
    [
        sa.Column('id', sa.Integer(), autoincrement=True, nullable=False),
        sa.Column('dataset_id', sa.BigInteger(), nullable=False),
        sa.Column('base_llm_model_id', sa.Integer(), nullable=False),
        sa.Column('finetuned_llm_model_id', sa.Integer(), nullable=False),
        sa.Column('hyperparameters', postgresql.JSONB(), server_default='{}', nullable=True),
        sa.Column('train_accuracy', sa.Float(), nullable=True),
        sa.Column('train_f1', sa.Float(), nullable=True),
        sa.Column('train_precision', sa.Float(), nullable=True),
        sa.Column('train_recall', sa.Float(), nullable=True),
        sa.Column('val_accuracy', sa.Float(), nullable=True),
        sa.Column('val_f1', sa.Float(), nullable=True),
        sa.Column('val_precision', sa.Float(), nullable=True),
        sa.Column('val_recall', sa.Float(), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('created_by', sa.BigInteger(), nullable=True),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_by', sa.BigInteger(), nullable=True),
    ],
    [
        sa.PrimaryKeyConstraint('id'),
        sa.ForeignKeyConstraint(['dataset_id'], ['mlops.source_data_list.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['base_llm_model_id'], ['mlops.llm_model_list.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['finetuned_llm_model_id'], ['mlops.llm_model_list.id'], ondelete='CASCADE'),
    ],
        schema='mlops'
    )
    
    # Create model_benchmarking_results table
    create_table_safely('model_benchmarking_results',
    [
        sa.Column('id', sa.Integer(), autoincrement=True, nullable=False),
        sa.Column('dataset_id', sa.BigInteger(), nullable=False),
        sa.Column('base_llm_model_id', sa.Integer(), nullable=False),
        sa.Column('finetuned_llm_model_id', sa.Integer(), nullable=False),
        sa.Column('accuracy', sa.Float(), nullable=True),
        sa.Column('precision', sa.Float(), nullable=True),
        sa.Column('recall', sa.Float(), nullable=True),
        sa.Column('f1_score', sa.Float(), nullable=True),
        sa.Column('report', postgresql.JSONB(), server_default='{}', nullable=True),
        sa.Column('execution_time_seconds', sa.BigInteger(), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('created_by', sa.BigInteger(), nullable=True),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_by', sa.BigInteger(), nullable=True),
    ],
    [
        sa.PrimaryKeyConstraint('id'),
        sa.ForeignKeyConstraint(['dataset_id'], ['mlops.source_data_list.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['base_llm_model_id'], ['mlops.llm_model_list.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['finetuned_llm_model_id'], ['mlops.llm_model_list.id'], ondelete='CASCADE'),
    ],
        schema='mlops'
    )
    
    # Create model_finetuning_jobs table
    create_table_safely('model_finetuning_jobs',
    [
        sa.Column('id', sa.Integer(), autoincrement=True, nullable=False),
        sa.Column('finetuning_results_id', sa.Integer(), nullable=True),
        sa.Column('status', sa.String(), nullable=True),
        sa.Column('stage_status', postgresql.JSONB(), server_default='{}', nullable=True),
        sa.Column('execution_time_seconds', sa.BigInteger(), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('created_by', sa.BigInteger(), nullable=True),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_by', sa.BigInteger(), nullable=True),
    ],
    [
        sa.PrimaryKeyConstraint('id'),
        sa.ForeignKeyConstraint(['finetuning_results_id'], ['mlops.model_finetuning_results.id'], ondelete='CASCADE'),
    ],
        schema='mlops'
    )


def downgrade() -> None:
    """Downgrade schema."""
    
    # Drop tables in reverse order of dependencies
    op.drop_table('model_finetuning_jobs', schema='mlops')
    op.drop_table('model_benchmarking_results', schema='mlops')
    op.drop_table('model_finetuning_results', schema='mlops')
    op.drop_table('llm_model_list', schema='mlops')
    op.drop_table('source_data_generation_jobs', schema='mlops')
    op.drop_table('source_data_list', schema='mlops')
