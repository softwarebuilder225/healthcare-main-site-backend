"""Site Data

Revision ID: ace5643f4e00
Revises: ce0a95fb8a06
Create Date: 2025-08-02 10:05:17.483584

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql
from sqlalchemy.dialects.postgresql import ENUM
from common.utils.utils_alembic import create_table_safely, create_enum_if_not_exists


# revision identifiers, used by Alembic.
revision: str = 'ace5643f4e00'
down_revision: Union[str, None] = 'ce0a95fb8a06'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    
    # Create enum types for site data questions
    create_enum_if_not_exists('questionformfieldtype', [
        'text', 'textarea', 'number', 'select', 'multiselect', 'checkbox', 'radio', 'date', 
        'time', 'datetime', 'email', 'phone', 'url', 'file', 'image', 'signature', 'address', 'boolean'
    ], schema='sites')
    
    create_enum_if_not_exists('questiondatatype', [
        'string', 'integer', 'float', 'boolean', 'date', 'datetime', 'time'
    ], schema='sites')
    
    
    # Define enum types for table creation
    recruitment_status = ENUM(
        'TERMINATED', 'WITHDRAWN', 'ENROLLING_BY_INVITATION', 'RECRUITING', 
        'ACTIVE_NOT_RECRUITING', 'SUSPENDED', 'COMPLETED', 'AVAILABLE', 'NOT_YET_RECRUITING',
        name='recruitmentstatus',
        schema='sites',
        create_type=False
    )
    
    
    # Define enum types for table creation
    question_form_field_type = ENUM(
        'text', 'textarea', 'number', 'select', 'multiselect', 'checkbox', 'radio', 'date', 
        'time', 'datetime', 'email', 'phone', 'url', 'file', 'image', 'signature', 'address', 'boolean',
        name='questionformfieldtype',
        schema='sites',
        create_type=False
    )
    
    question_data_type = ENUM(
        'string', 'integer', 'float', 'boolean', 'date', 'datetime', 'time',
        name='questiondatatype',
        schema='sites',
        create_type=False
    )
    

    # Create site_data_question_groups table
    create_table_safely('site_data_question_groups',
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
        sa.UniqueConstraint('name', name='uq_site_data_question_groups'),
    ],
        schema='sites'
    )

    # Create site_data_question_registry table
    create_table_safely('site_data_question_registry',
    [
        sa.Column('id', sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column('question_group_id', sa.BigInteger(), nullable=False),
        sa.Column('name', sa.String(100), nullable=False),
        sa.Column('label', sa.String(200), nullable=False),
        sa.Column('order', sa.Integer(), nullable=False, server_default='0'),
        sa.Column('category', sa.String(100), nullable=False),
        sa.Column('subcategory', sa.String(100), nullable=True),
        sa.Column('form_field_type', question_form_field_type, nullable=False),
        sa.Column('answer_data_type', question_data_type, nullable=False),
        sa.Column('is_required', sa.Boolean(), nullable=False, server_default='false'),
        sa.Column('default_value', postgresql.JSONB(), nullable=False, server_default='{}'),
        sa.Column('allow_multiple', sa.Boolean(), nullable=False, server_default='false'),
        sa.Column('allowed_values', postgresql.JSONB(), nullable=False, server_default='{}'),
        sa.Column('is_active', sa.Boolean(), nullable=False, server_default='true'),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('created_by', sa.BigInteger(), nullable=True),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_by', sa.BigInteger(), nullable=True),
    ],
    [
        sa.PrimaryKeyConstraint('id'),
        sa.ForeignKeyConstraint(['question_group_id'], ['sites.site_data_question_groups.id'], ondelete='CASCADE'),
        sa.UniqueConstraint('name', name='uq_site_data_question_registry_name'),
    ],
        schema='sites'
    )

    # Create site_data_answer_registry table
    create_table_safely('site_data_answer_registry',
    [
        sa.Column('id', sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column('site_id', sa.BigInteger(), nullable=False),
        sa.Column('question_id', sa.BigInteger(), nullable=False),
        sa.Column('value_ctgov', postgresql.JSONB(), nullable=False, server_default='{}'),
        sa.Column('value_google', postgresql.JSONB(), nullable=False, server_default='{}'),
        sa.Column('value_public', postgresql.JSONB(), nullable=False, server_default='{}'),
        sa.Column('value_ai', postgresql.JSONB(), nullable=False, server_default='{}'),
        sa.Column('value_override', postgresql.JSONB(), nullable=False, server_default='{}'),
        sa.Column('source_id_ctgov', sa.Integer(), nullable=True),
        sa.Column('source_id_google', sa.Integer(), nullable=True),
        sa.Column('source_id_public', sa.Integer(), nullable=True),
        sa.Column('is_active', sa.Boolean(), nullable=False, server_default='true'),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('created_by', sa.BigInteger(), nullable=True),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_by', sa.BigInteger(), nullable=True),
    ],
    [
        sa.PrimaryKeyConstraint('id'),
        sa.ForeignKeyConstraint(['site_id'], ['sites.sites.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['question_id'], ['sites.site_data_question_registry.id'], ondelete='CASCADE'),
        sa.UniqueConstraint('site_id', 'question_id', name='uq_site_public_data'),
    ],
        schema='sites'
    )

    # Create site_data_ctgov_trials table
    create_table_safely('site_data_ctgov_trials',
    [
        sa.Column('id', sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column('site_id', sa.BigInteger(), nullable=False),
        sa.Column('trial_id', sa.String(100), nullable=False),
        sa.Column('from_user', sa.Boolean(), nullable=False, server_default='false'),
        sa.Column('recruitment_status', recruitment_status, nullable=True),
        sa.Column('is_visible', sa.Boolean(), nullable=False, server_default='true'),
        sa.Column('tags', sa.ARRAY(sa.String()), nullable=False, server_default='{}'),
        sa.Column('notes', sa.Text(), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('created_by', sa.BigInteger(), nullable=True),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_by', sa.BigInteger(), nullable=True),
    ],
    [
        sa.PrimaryKeyConstraint('id'),
        sa.ForeignKeyConstraint(['site_id'], ['sites.sites.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['trial_id'], ['ctgov.studies.nct_id'], ondelete='CASCADE'),
        sa.UniqueConstraint('site_id', 'trial_id', name='uq_site_data_ctgov_trials'),
    ],
        schema='sites'
    )

    # Create site_data_google_maps table
    create_table_safely('site_data_google_maps',
    [
        sa.Column('id', sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column('site_id', sa.BigInteger(), nullable=False),
        sa.Column('field_name', sa.String(256), nullable=False),
        sa.Column('field_label', sa.String(512), nullable=False),
        sa.Column('field_data_type', question_data_type, nullable=False),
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
        sa.ForeignKeyConstraint(['site_id'], ['sites.sites.id'], ondelete='CASCADE'),
        sa.UniqueConstraint('site_id', 'field_name', name='uq_site_data_google_maps'),
    ],
        schema='sites'
    )

    # Create site_data_public_source table
    create_table_safely('site_data_public_source',
    [
        sa.Column('id', sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column('site_id', sa.BigInteger(), nullable=False),
        sa.Column('field_name', sa.String(256), nullable=False),
        sa.Column('field_label', sa.String(512), nullable=False),
        sa.Column('field_data_type', question_data_type, nullable=False),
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
        sa.ForeignKeyConstraint(['site_id'], ['sites.sites.id'], ondelete='CASCADE'),
        sa.UniqueConstraint('site_id', 'field_name', name='uq_site_data_public_source'),
    ],
        schema='sites'
    )


def downgrade() -> None:
    """Downgrade schema."""
    
    # Drop tables in reverse order of dependencies
    op.drop_table('site_data_public_source', schema='sites')
    op.drop_table('site_data_google_maps', schema='sites')
    op.drop_table('site_data_ctgov_trials', schema='sites')
    op.drop_table('site_data_answer_registry', schema='sites')
    op.drop_table('site_data_question_registry', schema='sites')
    op.drop_table('site_data_question_groups', schema='sites')
    
    # Drop enum types
    op.execute('DROP TYPE IF EXISTS sites.questiondatatype')
    op.execute('DROP TYPE IF EXISTS sites.questionformfieldtype')
