"""pipelines

Revision ID: 711335217df3
Revises: 6498f2a6dbff
Create Date: 2025-06-25 16:05:18.230583

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql
from sqlalchemy.dialects.postgresql import ENUM

from common.utils.utils_alembic import create_table_safely


# revision identifiers, used by Alembic.
revision: str = '711335217df3'
down_revision: Union[str, None] = '6498f2a6dbff'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""

    # Define pipeline enums
    pipeline_run_status = ENUM(
        'initiated', 'queued', 'running', 'completed', 'failed', 'cancelled', 'timeout',
        name='pipelinerunstatus',
        schema='pipelines',
        create_type=False,
    )
    
    pipeline_stage_status = ENUM(
        'pending', 'queued', 'running', 'completed', 'failed', 'skipped', 'cancelled', 'timeout',
        name='pipelinestagestatus',
        schema='pipelines',
        create_type=False,
    )
    
    recurring_schedule_type = ENUM(
        'interval', 'cron', 'daily', 'weekly', 'monthly', 'manual',
        name='recurringscheduletype',
        schema='pipelines',
        create_type=False,
    )
    
    recurring_run_status = ENUM(
        'active', 'paused', 'disabled', 'expired',
        name='recurringrunstatus',
        schema='pipelines',
        create_type=False,
    )

    pipeline_param_type = ENUM(
        'text', 'number', 'select',
        name='parametertype',
        schema='pipelines',
        create_type=False,
    )

    # 1. Pipeline Definition Table
    create_table_safely(
        'pipelines_operations_pipeline_definition',
        [
            sa.Column('id', sa.BigInteger(), autoincrement=True, nullable=False),
            sa.Column('pipeline_id', sa.String(), nullable=False),
            sa.Column('pipeline_name', sa.String(), nullable=False),
            sa.Column('ecs_params', sa.String(), nullable=False),
            sa.Column('resource_config', postgresql.JSONB(), nullable=False, server_default='{}'),
            # Base columns
            sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
            sa.Column('created_by', sa.BigInteger(), nullable=True),
            sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
            sa.Column('updated_by', sa.BigInteger(), nullable=True),
        ],
        [
            sa.PrimaryKeyConstraint('id'),
            sa.UniqueConstraint('pipeline_id', name='uq_pipelines_operations_pipeline_definition'),
        ],
        schema='pipelines'
    )

    # 2. Pipeline Stage Definition Table
    create_table_safely(
        'pipelines_operations_pipeline_stage_definition',
        [
            sa.Column('id', sa.BigInteger(), autoincrement=True, nullable=False),
            sa.Column('pipeline_id', sa.String(), nullable=False),
            sa.Column('stage_id', sa.String(), nullable=False),
            sa.Column('stage_name', sa.String(), nullable=False),
            sa.Column('display_order', sa.Integer(), nullable=False, server_default='1'),
            sa.Column('stage_description', sa.String(), nullable=True),
            sa.Column('stage_run_config', postgresql.JSONB(), nullable=False, server_default='{}'),
            sa.Column('details', postgresql.JSONB(), nullable=False, server_default='{}'),
            sa.Column('tags', sa.ARRAY(sa.String()), nullable=False, server_default='{}'),
            sa.Column('notes', sa.String(), nullable=True),
            # Base columns
            sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
            sa.Column('created_by', sa.BigInteger(), nullable=True),
            sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
            sa.Column('updated_by', sa.BigInteger(), nullable=True),
        ],
        [
            sa.PrimaryKeyConstraint('id'),
            sa.ForeignKeyConstraint(['pipeline_id'], ['pipelines.pipelines_operations_pipeline_definition.pipeline_id'], ondelete='CASCADE'),
            sa.UniqueConstraint('pipeline_id', 'stage_id', name='uq_pipelines_operations_pipeline_stage_definition'),
        ],
        schema='pipelines'
    )

    # 3. Pipeline Recurring Run Table
    create_table_safely(
        'pipelines_operations_pipeline_recurring_run',
        [
            sa.Column('id', sa.BigInteger(), autoincrement=True, nullable=False),
            sa.Column('pipeline_id', sa.String(), nullable=False),
            sa.Column('recurring_run_name', sa.String(), nullable=False),
            sa.Column('schedule_type', recurring_schedule_type, nullable=False),
            sa.Column('schedule_expression', sa.String(), nullable=False),
            sa.Column('schedule_config', postgresql.JSONB(), nullable=False, server_default='{}'),
            sa.Column('status', recurring_run_status, nullable=False, server_default='active'),
            sa.Column('last_run_time', sa.DateTime(timezone=True), nullable=True),
            sa.Column('start_date', sa.DateTime(timezone=True), nullable=True),
            sa.Column('end_date', sa.DateTime(timezone=True), nullable=True),
            sa.Column('run_owner', sa.BigInteger(), nullable=True),
            sa.Column('team_info', sa.ARRAY(sa.BigInteger()), nullable=True),
            sa.Column('default_run_config', postgresql.JSONB(), nullable=False, server_default='{}'),
            sa.Column('total_runs', sa.Integer(), nullable=False, server_default='0'),
            sa.Column('successful_runs', sa.Integer(), nullable=False, server_default='0'),
            sa.Column('failed_runs', sa.Integer(), nullable=False, server_default='0'),
            sa.Column('max_failures', sa.Integer(), nullable=True),
            sa.Column('notify_on_failure', sa.Boolean(), nullable=False, server_default=sa.text('true')),
            sa.Column('notification_config', postgresql.JSONB(), nullable=False, server_default='{}'),
            sa.Column('tags', sa.ARRAY(sa.String()), nullable=False, server_default='{}'),
            sa.Column('notes', sa.String(), nullable=True),
            sa.Column('scheduler_arn', sa.String(), nullable=True),
            # Base columns
            sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
            sa.Column('created_by', sa.BigInteger(), nullable=True),
            sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
            sa.Column('updated_by', sa.BigInteger(), nullable=True),
        ],
        [
            sa.PrimaryKeyConstraint('id'),
            sa.ForeignKeyConstraint(['pipeline_id'], ['pipelines.pipelines_operations_pipeline_definition.pipeline_id'], ondelete='CASCADE'),
            sa.ForeignKeyConstraint(['run_owner'], ['users.users.id'], ondelete='SET NULL'),
            sa.UniqueConstraint('pipeline_id', 'recurring_run_name', name='uq_pipelines_operations_pipeline_recurring_run'),
        ],
        schema='pipelines'
    )

    # 4. Pipeline Run Table
    create_table_safely(
        'pipelines_operations_pipeline_run',
        [
            sa.Column('id', sa.BigInteger(), autoincrement=True, nullable=False),
            sa.Column('pipeline_id', sa.String(), nullable=False),
            sa.Column('pipeline_name', sa.String(), nullable=False),
            sa.Column('recurring_run_id', sa.BigInteger(), nullable=True),
            sa.Column('status', pipeline_run_status, nullable=False, server_default='initiated'),
            sa.Column('started_at', sa.DateTime(timezone=True), nullable=False),
            sa.Column('completed_at', sa.DateTime(timezone=True), nullable=True),
            sa.Column('run_owner', sa.BigInteger(), nullable=True),
            sa.Column('team_info', sa.ARRAY(sa.BigInteger()), nullable=True),
            sa.Column('run_config', postgresql.JSONB(), nullable=False, server_default='{}'),
            sa.Column('run_summary', postgresql.JSONB(), nullable=False, server_default='{}'),
            sa.Column('run_count', sa.Integer(), nullable=False, server_default='0'),
            sa.Column('error_details', postgresql.JSONB(), nullable=True),
            sa.Column('notify_on_failure', sa.Boolean(), nullable=False, server_default=sa.text('false')),
            sa.Column('notify_on_success', sa.Boolean(), nullable=False, server_default=sa.text('false')),
            sa.Column('tags', sa.ARRAY(sa.String()), nullable=False, server_default='{}'),
            sa.Column('notes', sa.String(), nullable=True),
            # Base columns
            sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
            sa.Column('created_by', sa.BigInteger(), nullable=True),
            sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
            sa.Column('updated_by', sa.BigInteger(), nullable=True),
        ],
        [
            sa.PrimaryKeyConstraint('id'),
            sa.ForeignKeyConstraint(['pipeline_id'], ['pipelines.pipelines_operations_pipeline_definition.pipeline_id'], ondelete='CASCADE'),
            sa.ForeignKeyConstraint(['recurring_run_id'], ['pipelines.pipelines_operations_pipeline_recurring_run.id'], ondelete='CASCADE'),
            sa.ForeignKeyConstraint(['run_owner'], ['users.users.id'], ondelete='SET NULL'),
        ],
        schema='pipelines'
    )

    # 5. Pipeline Run Detail Table
    create_table_safely(
        'pipelines_operations_pipeline_run_detail',
        [
            sa.Column('id', sa.BigInteger(), autoincrement=True, nullable=False),
            sa.Column('run_id', sa.BigInteger(), nullable=False),
            sa.Column('pipeline_stage_id', sa.BigInteger(), nullable=False),
            sa.Column('pipeline_stage_key', sa.String(), nullable=False),
            sa.Column('pipeline_stage_name', sa.String(), nullable=False),
            sa.Column('stage_status', pipeline_stage_status, nullable=False, server_default='pending'),
            sa.Column('stage_order', sa.Integer(), nullable=False),
            sa.Column('started_at', sa.DateTime(timezone=True), nullable=True),
            sa.Column('completed_at', sa.DateTime(timezone=True), nullable=True),
            sa.Column('stage_run_config', postgresql.JSONB(), nullable=False, server_default='{}'),
            sa.Column('details', postgresql.JSONB(), nullable=False, server_default='{}'),
            sa.Column('run_count', sa.Integer(), nullable=False, server_default='0'),
            sa.Column('notes', sa.String(), nullable=True),
            # Base columns
            sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
            sa.Column('created_by', sa.BigInteger(), nullable=True),
            sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
            sa.Column('updated_by', sa.BigInteger(), nullable=True),
        ],
        [
            sa.PrimaryKeyConstraint('id'),
            sa.ForeignKeyConstraint(['run_id'], ['pipelines.pipelines_operations_pipeline_run.id'], ondelete='CASCADE'),
            sa.ForeignKeyConstraint(['pipeline_stage_id'], ['pipelines.pipelines_operations_pipeline_stage_definition.id'], ondelete='CASCADE'),
            sa.UniqueConstraint('run_id', 'pipeline_stage_id', name='uq_pipelines_operations_pipeline_run_detail'),
        ],
        schema='pipelines'
    )

    # 6. Pipeline Parameter Table
    create_table_safely(
        'pipelines_pipeline_parameter',
        [
            sa.Column('id', sa.BigInteger(), autoincrement=True, nullable=False),
            sa.Column('pipeline_id', sa.String(), nullable=False),
            sa.Column('name', sa.String(), nullable=False),
            sa.Column('description', sa.String(), nullable=True),
            sa.Column('param_type', pipeline_param_type, nullable=False),
            sa.Column('default', sa.String(), nullable=True),
            sa.Column('choices', postgresql.ARRAY(sa.String()), nullable=True),
            # Base columns
            sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
            sa.Column('created_by', sa.BigInteger(), nullable=True),
            sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
            sa.Column('updated_by', sa.BigInteger(), nullable=True),
        ],
        [
            sa.PrimaryKeyConstraint('id'),
            sa.ForeignKeyConstraint(['pipeline_id'], ['pipelines.pipelines_operations_pipeline_definition.pipeline_id'], ondelete='CASCADE'),
            # NOTE: we don't need this because we can define the same parameter for different stages
            # sa.UniqueConstraint('pipeline_id', 'name', name='uq_pipelines_pipeline_parameter'),
        ],
        schema='pipelines'
    )

    # 7. Stage Parameter Association Table
    create_table_safely(
        'pipelines_stage_parameter_association',
        [
            sa.Column('id', sa.BigInteger(), autoincrement=True, nullable=False),
            sa.Column('stage_id', sa.BigInteger(), nullable=False),
            sa.Column('parameter_id', sa.BigInteger(), nullable=False),
            # Base columns
            sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
            sa.Column('created_by', sa.BigInteger(), nullable=True),
            sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
            sa.Column('updated_by', sa.BigInteger(), nullable=True),
        ],
        [
            sa.PrimaryKeyConstraint('id'),
            sa.ForeignKeyConstraint(['stage_id'], ['pipelines.pipelines_operations_pipeline_stage_definition.id'], ondelete='CASCADE'),
            sa.ForeignKeyConstraint(['parameter_id'], ['pipelines.pipelines_pipeline_parameter.id'], ondelete='CASCADE'),
            sa.UniqueConstraint('stage_id', 'parameter_id', name='uq_stage_parameter'),
        ],
        schema='pipelines'
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_table('pipelines_stage_parameter_association', schema='pipelines')
    op.drop_table('pipelines_pipeline_parameter', schema='pipelines')
    op.drop_table('pipelines_operations_pipeline_run_detail', schema='pipelines')
    op.drop_table('pipelines_operations_pipeline_run', schema='pipelines')
    op.drop_table('pipelines_operations_pipeline_stage_definition', schema='pipelines')
    op.drop_table('pipelines_operations_pipeline_recurring_run', schema='pipelines')
    op.drop_table('pipelines_operations_pipeline_definition', schema='pipelines')
