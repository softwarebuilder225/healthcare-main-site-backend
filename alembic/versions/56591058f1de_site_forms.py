"""Site Forms

Revision ID: 56591058f1de
Revises: 340af55317dc
Create Date: 2025-04-21 00:10:40.156480

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql
from sqlalchemy.dialects.postgresql import ENUM
from common.utils.utils_alembic import create_table_safely


# revision identifiers, used by Alembic.
revision: str = '56591058f1de'
down_revision: Union[str, None] = '340af55317dc'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    
    
    # Create enum types using PostgreSQL dialect ENUM
    form_status = ENUM(
        'draft', 'submitted', 'approved', 'rejected', 'archived', 'under_review', 'verified', 'requires_update',
        name='formstatus',
        schema='sites',
        create_type=False
    )
    
    form_field_type = ENUM(
        'text', 'textarea', 'number', 'select', 'multiselect', 'checkbox', 'radio', 'date', 
        'time', 'datetime', 'email', 'phone', 'url', 'file', 'image', 'signature', 'address', 'boolean',
        name='formfieldtype',
        schema='sites',
        create_type=False
    )

    # Create form_templates table
    create_table_safely('form_templates',
    [
        sa.Column('id', sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column('name', sa.String(255), nullable=False),
        sa.Column('description', sa.Text(), nullable=True),
        sa.Column('version', sa.String(50), nullable=False),
        sa.Column('is_active', sa.Boolean(), server_default='true', nullable=False),
        sa.Column('category', sa.String(100), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('created_by', sa.BigInteger(), nullable=True),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_by', sa.BigInteger(), nullable=True),
    ],
    [
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('name', 'version', name='uq_form_template_name_version'),
        sa.Index('ix_form_templates_category', 'category'),
    ],
        schema='sites'
    )

    # Create form_sections table
    create_table_safely('form_sections',
    [
        sa.Column('id', sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column('template_id', sa.BigInteger(), nullable=False),
        sa.Column('name', sa.String(255), nullable=False),
        sa.Column('description', sa.Text(), nullable=True),
        sa.Column('order', sa.Integer(), nullable=False),
        sa.Column('is_required', sa.Boolean(), server_default='true', nullable=False),
        sa.Column('conditional_logic', postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('created_by', sa.BigInteger(), nullable=True),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_by', sa.BigInteger(), nullable=True),
    ],
    [
        sa.PrimaryKeyConstraint('id'),
        sa.ForeignKeyConstraint(['template_id'], ['sites.form_templates.id'], ondelete='CASCADE'),
        sa.Index('ix_form_sections_template_id', 'template_id'),
    ],
        schema='sites'
    )

    # Create form_fields table
    create_table_safely('form_fields',
    [
        sa.Column('id', sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column('section_id', sa.BigInteger(), nullable=False),
        sa.Column('field_key', sa.String(100), nullable=False),
        sa.Column('label', sa.String(255), nullable=False),
        sa.Column('field_type', form_field_type, nullable=False),
        sa.Column('description', sa.Text(), nullable=True),
        sa.Column('placeholder', sa.String(255), nullable=True),
        sa.Column('default_value', sa.Text(), nullable=True),
        sa.Column('options', postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column('validation_rules', postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column('order', sa.Integer(), nullable=False),
        sa.Column('is_required', sa.Boolean(), server_default='false', nullable=False),
        sa.Column('is_hidden', sa.Boolean(), server_default='false', nullable=False),
        sa.Column('conditional_logic', postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('created_by', sa.BigInteger(), nullable=True),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_by', sa.BigInteger(), nullable=True),
    ],
    [
        sa.PrimaryKeyConstraint('id'),
        sa.ForeignKeyConstraint(['section_id'], ['sites.form_sections.id'], ondelete='CASCADE'),
        sa.UniqueConstraint('section_id', 'field_key', name='uq_form_field_section_key'),
        sa.Index('ix_form_fields_section_id', 'section_id'),
    ],
        schema='sites'
    )

    # Create form_submissions table
    create_table_safely('form_submissions',
    [
        sa.Column('id', sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column('template_id', sa.BigInteger(), nullable=False),
        sa.Column('submission_id', sa.String(36), nullable=False),
        sa.Column('user_id', sa.BigInteger(), nullable=True),
        sa.Column('site_id', sa.BigInteger(), nullable=True),
        sa.Column('status', form_status, nullable=False, server_default='draft'),
        sa.Column('submitted_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('reviewed_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('reviewed_by', sa.BigInteger(), nullable=True),
        sa.Column('reviewer_comments', sa.Text(), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('created_by', sa.BigInteger(), nullable=True),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_by', sa.BigInteger(), nullable=True),
    ],
    [
        sa.PrimaryKeyConstraint('id'),
        sa.ForeignKeyConstraint(['template_id'], ['sites.form_templates.id']),
        sa.ForeignKeyConstraint(['site_id'], ['sites.sites.id']),
        sa.ForeignKeyConstraint(['user_id'], ['users.users.id']),
        sa.UniqueConstraint('submission_id', name='uq_form_submission_id'),
        sa.Index('ix_form_submissions_template_id', 'template_id'),
        sa.Index('ix_form_submissions_site_id', 'site_id'),
        sa.Index('ix_form_submissions_user_id', 'user_id'),
        sa.Index('ix_form_submissions_status', 'status'),
    ],
        schema='sites'
    )

    # Create form_submission_values table
    create_table_safely('form_submission_values',
    [
        sa.Column('id', sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column('submission_id', sa.BigInteger(), nullable=False),
        sa.Column('field_id', sa.BigInteger(), nullable=False),
        sa.Column('field_key', sa.String(100), nullable=False),
        sa.Column('value', sa.Text(), nullable=True),
        sa.Column('value_json', postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column('file_url', sa.String(512), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('created_by', sa.BigInteger(), nullable=True),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_by', sa.BigInteger(), nullable=True),
    ],
    [
        sa.PrimaryKeyConstraint('id'),
        sa.ForeignKeyConstraint(['submission_id'], ['sites.form_submissions.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['field_id'], ['sites.form_fields.id']),
        sa.UniqueConstraint('submission_id', 'field_id', name='uq_form_submission_field'),
        sa.Index('ix_form_submission_values_submission_id', 'submission_id'),
        sa.Index('ix_form_submission_values_field_key', 'field_key'),
    ],
        schema='sites'
    )

    # Create form_attachments table
    create_table_safely('form_attachments',
    [
        sa.Column('id', sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column('submission_id', sa.BigInteger(), nullable=False),
        sa.Column('field_id', sa.BigInteger(), nullable=True),
        sa.Column('file_name', sa.String(255), nullable=False),
        sa.Column('file_type', sa.String(100), nullable=False),
        sa.Column('file_size', sa.Integer(), nullable=False),
        sa.Column('file_url', sa.String(512), nullable=False),
        sa.Column('description', sa.Text(), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('created_by', sa.BigInteger(), nullable=True),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_by', sa.BigInteger(), nullable=True),
    ],
    [
        sa.PrimaryKeyConstraint('id'),
        sa.ForeignKeyConstraint(['submission_id'], ['sites.form_submissions.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['field_id'], ['sites.form_fields.id']),
        sa.Index('ix_form_attachments_submission_id', 'submission_id'),
    ],
        schema='sites'
    )
    
    # Create a link between sites and form submissions
    create_table_safely('site_submitted_forms',
    [
        sa.Column('id', sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column('site_id', sa.BigInteger(), nullable=False),
        sa.Column('form_submission_id', sa.BigInteger(), nullable=False),
        sa.Column('form_type', sa.String(100), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('created_by', sa.BigInteger(), nullable=True),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_by', sa.BigInteger(), nullable=True),
    ],
    [
        sa.PrimaryKeyConstraint('id'),
        sa.ForeignKeyConstraint(['site_id'], ['sites.sites.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['form_submission_id'], ['sites.form_submissions.id'], ondelete='CASCADE'),
        sa.UniqueConstraint('site_id', 'form_submission_id', name='uq_site_form_submission'),
        sa.Index('ix_site_submitted_forms_site_id', 'site_id'),
        sa.Index('ix_site_submitted_forms_form_type', 'form_type'),
    ],
        schema='sites'
    )


def downgrade() -> None:
    # Drop tables in reverse order
    op.drop_table('site_submitted_forms', schema='sites')
    op.drop_table('form_attachments', schema='sites')
    op.drop_table('form_submission_values', schema='sites')
    op.drop_table('form_submissions', schema='sites')
    op.drop_table('form_fields', schema='sites')
    op.drop_table('form_sections', schema='sites')
    op.drop_table('form_templates', schema='sites')
    