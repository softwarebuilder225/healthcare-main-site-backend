"""Org Data

Revision ID: 31ca1aaf726f
Revises: 798536bef4a6
Create Date: 2025-11-14 18:20:47.838629

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql
from common.utils.utils_alembic import create_table_safely
from sqlalchemy.dialects.postgresql import ENUM


# revision identifiers, used by Alembic.
revision: str = '31ca1aaf726f'
down_revision: Union[str, None] = '798536bef4a6'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    
    # Define enum types for table creation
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

    # Create org_data_question_groups table
    create_table_safely('org_data_question_groups',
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
        sa.UniqueConstraint('name', name='uq_org_data_question_groups'),
    ],
        schema='users'
    )

    # Create org_data_question_registry table
    create_table_safely('org_data_question_registry',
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
        sa.ForeignKeyConstraint(['question_group_id'], ['users.org_data_question_groups.id'], ondelete='CASCADE'),
    ],
        schema='users'
    )

    # Create org_data_answer_registry table
    create_table_safely('org_data_answer_registry',
    [
        sa.Column('id', sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column('org_id', sa.BigInteger(), nullable=False),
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
        sa.ForeignKeyConstraint(['org_id'], ['users.organizations.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['question_id'], ['users.org_data_question_registry.id'], ondelete='RESTRICT'),
        sa.UniqueConstraint('org_id', 'question_id', name='uq_org_public_data'),
    ],
        schema='users'
    )

    # Create org_data_public_source table
    create_table_safely('org_data_public_source',
    [
        sa.Column('id', sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column('org_id', sa.BigInteger(), nullable=False),
        sa.Column('field_name', sa.String(256), nullable=False),
        sa.Column('field_label', sa.String(512), nullable=False),
        sa.Column('field_data_type', question_data_type, nullable=False, default='string'),
        sa.Column('field_value', postgresql.JSONB(), nullable=False, server_default='{}'),
        sa.Column('category', sa.String(100), nullable=True),
        sa.Column('subcategory', sa.String(100), nullable=True),
        sa.Column('source_record_id', sa.String(255), nullable=True),
        sa.Column('source_updated_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('created_by', sa.BigInteger(), nullable=True),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_by', sa.BigInteger(), nullable=True),
    ],
    [
        sa.PrimaryKeyConstraint('id'),
        sa.ForeignKeyConstraint(['org_id'], ['users.organizations.id'], ondelete='CASCADE'),
        sa.UniqueConstraint('org_id', 'field_name', name='uq_org_data_public_source'),
    ],
        schema='users'
    )


def downgrade() -> None:
    """Downgrade schema."""
    
    # Drop tables in reverse order of dependencies
    op.drop_table('org_data_public_source', schema='users')
    op.drop_table('org_data_answer_registry', schema='users')
    op.drop_table('org_data_question_registry', schema='users')
    op.drop_table('org_data_question_groups', schema='users')
    
    # Drop enum types
    op.execute('DROP TYPE IF EXISTS users.questiondatatype')
    op.execute('DROP TYPE IF EXISTS users.questionformfieldtype')
