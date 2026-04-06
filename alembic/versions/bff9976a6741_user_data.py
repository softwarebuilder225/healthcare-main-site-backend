"""User Data

Revision ID: bff9976a6741
Revises: e9f4c6b1d2a3
Create Date: 2026-04-03 10:53:01.945318

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql
from common.utils.utils_alembic import create_table_safely
from sqlalchemy.dialects.postgresql import ENUM


# revision identifiers, used by Alembic.
revision: str = 'bff9976a6741'
down_revision: Union[str, None] = '21293fff54de'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""

    # Define enum types for table creation (already exist from org_data migration)
    question_form_field_type = ENUM(
        'text', 'textarea', 'number', 'select', 'multiselect', 'multiselect_with_other', 'checkbox', 'radio', 'date', 'time',
        'datetime', 'email', 'phone', 'url', 'file', 'image', 'signature', 'address', 'boolean', 'json', 'richtext',
        name='questionformfieldtype',
        schema='users',
        create_type=False
    )

    question_data_type = ENUM(
        'array', 'boolean', 'date', 'datetime', 'time', 'float', 'integer', 'json', 'string',
        name='questiondatatype',
        schema='users',
        create_type=False
    )

    # Create user_data_question_groups table
    create_table_safely('user_data_question_groups',
    [
        sa.Column('id', sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column('name', sa.String(100), nullable=False),
        sa.Column('label', sa.String(512), nullable=False),
        sa.Column('order', sa.Integer(), nullable=False, server_default='0'),
        sa.Column('is_active', sa.Boolean(), nullable=False, server_default='true'),
        sa.Column('is_public', sa.Boolean(), nullable=False, server_default='false'),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('created_by', sa.BigInteger(), nullable=True),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_by', sa.BigInteger(), nullable=True),
    ],
    [
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('name', name='uq_user_data_question_groups'),
    ],
        schema='users'
    )

    # Create user_data_question_registry table
    create_table_safely('user_data_question_registry',
    [
        sa.Column('id', sa.String(100), nullable=False),
        sa.Column('question_group_id', sa.BigInteger(), nullable=False),
        sa.Column('label', sa.String(200), nullable=False),
        sa.Column('order', sa.Integer(), nullable=False, server_default='0'),
        sa.Column('category', sa.String(100), nullable=False),
        sa.Column('subcategory', sa.String(100), nullable=True),
        sa.Column('form_field_type', question_form_field_type, nullable=True),
        sa.Column('answer_data_type', question_data_type, nullable=True),
        sa.Column('is_required', sa.Boolean(), nullable=False, server_default='false'),
        sa.Column('default_value', postgresql.JSONB(), nullable=False, server_default='{}'),
        sa.Column('allow_multiple', sa.Boolean(), nullable=True),
        sa.Column('allowed_values', postgresql.JSONB(), nullable=False, server_default='{}'),
        sa.Column('is_active', sa.Boolean(), nullable=False, server_default='true'),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('created_by', sa.BigInteger(), nullable=True),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_by', sa.BigInteger(), nullable=True),
    ],
    [
        sa.PrimaryKeyConstraint('id'),
        sa.ForeignKeyConstraint(['question_group_id'], ['users.user_data_question_groups.id'], ondelete='CASCADE'),
    ],
        schema='users'
    )

    # Create user_data_answer_registry table
    create_table_safely('user_data_answer_registry',
    [
        sa.Column('id', sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column('user_id', sa.BigInteger(), nullable=False),
        sa.Column('question_id', sa.String(100), nullable=False),
        sa.Column('value_public', postgresql.JSONB(), nullable=False, server_default='{}'),
        sa.Column('value_google', postgresql.JSONB(), nullable=False, server_default='{}'),
        sa.Column('value_ai', postgresql.JSONB(), nullable=False, server_default='{}'),
        sa.Column('value_override', postgresql.JSONB(), nullable=False, server_default='{}'),
        sa.Column('source_id_public', sa.String(255), nullable=True),
        sa.Column('source_id_google', sa.String(255), nullable=True),
        sa.Column('is_active', sa.Boolean(), nullable=False, server_default='true'),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('created_by', sa.BigInteger(), nullable=True),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_by', sa.BigInteger(), nullable=True),
    ],
    [
        sa.PrimaryKeyConstraint('id'),
        sa.ForeignKeyConstraint(['user_id'], ['users.users.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['question_id'], ['users.user_data_question_registry.id'], ondelete='RESTRICT'),
        sa.UniqueConstraint('user_id', 'question_id', name='uq_user_data_answer_registry'),
    ],
        schema='users'
    )


def downgrade() -> None:
    """Downgrade schema."""

    # Drop tables in reverse order of dependencies
    op.drop_table('user_data_answer_registry', schema='users')
    op.drop_table('user_data_question_registry', schema='users')
    op.drop_table('user_data_question_groups', schema='users')
