"""Feasibility form tables and enums

Revision ID: 64f5934ab9ef
Revises: e9f4c6b1d2a3
Create Date: 2026-01-21

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import ENUM
from sqlalchemy.dialects import postgresql

from common.utils.utils_alembic import create_table_safely, create_enum_if_not_exists


# revision identifiers, used by Alembic.
revision: str = '64f5934ab9ef'
down_revision: Union[str, None] = 'e9f4c6b1d2a3'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.execute('CREATE SCHEMA IF NOT EXISTS site_selection')

    # --------------------------
    # Feasibility Form ENUMS
    # --------------------------
    create_enum_if_not_exists('feasibilityformstatus', ['draft', 'active', 'completed', 'archived'], schema='site_selection')
    create_enum_if_not_exists(
        'feasibilityformresponsestatus',
        ['sent', 'viewed', 'in_progress', 'submitted', 'under_review', 'accepted', 'rejected', 'completed'],
        schema='site_selection',
    )

    feasibility_form_status = ENUM(
        'draft',
        'active',
        'completed',
        'archived',
        name='feasibilityformstatus',
        schema='site_selection',
        create_type=False,
    )

    feasibility_form_response_status = ENUM(
        'sent',
        'viewed',
        'in_progress',
        'submitted',
        'under_review',
        'accepted',
        'rejected',
        'completed',
        name='feasibilityformresponsestatus',
        schema='site_selection',
        create_type=False,
    )

    # --------------------------
    # Feasibility Form Tables
    # --------------------------

    create_table_safely(
        'feasibility_form_question_bank',
        [
            sa.Column('id', sa.String(100), nullable=False),

            # Question details
            sa.Column('question_text', sa.Text(), nullable=False),
            sa.Column('question_type', sa.String(50), nullable=False),
            sa.Column('helper_text', sa.Text(), nullable=True),

            # Configuration
            sa.Column('options', postgresql.JSONB(), server_default='{}', nullable=False),
            sa.Column('validation_rules', postgresql.JSONB(), server_default='{}', nullable=False),
            sa.Column('default_value', postgresql.JSONB(), server_default='{}', nullable=False),

            # Categorization
            sa.Column('category', sa.String(100), nullable=True),
            sa.Column('tags', postgresql.ARRAY(sa.String()), server_default='{}', nullable=False),

            # Metadata
            sa.Column('is_active', sa.Boolean(), nullable=False, server_default=sa.text('true')),
            sa.Column('usage_count', sa.Integer(), nullable=False, server_default='0'),

            # Base class columns
            sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
            sa.Column('created_by', sa.BigInteger(), nullable=True),
            sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
            sa.Column('updated_by', sa.BigInteger(), nullable=True),
        ],
        [
            sa.PrimaryKeyConstraint('id'),
        ],
        schema='site_selection',
    )

    create_table_safely(
        'feasibility_form_org',
        [
            sa.Column('id', sa.BigInteger(), autoincrement=True, nullable=False),
            sa.Column('form_uq_id', sa.String(16), nullable=False),
            sa.Column('org_id', sa.BigInteger(), nullable=False),
            sa.Column('site_selection_id', sa.BigInteger(), nullable=False),

            # Form details
            sa.Column('title', sa.String(255), nullable=False),
            sa.Column('description', sa.Text(), nullable=True),
            sa.Column('status', feasibility_form_status, nullable=False, server_default='draft'),

            # Form structure
            sa.Column('form_structure', postgresql.JSONB(), server_default='{}', nullable=False),

            # Metadata
            sa.Column('tags', postgresql.ARRAY(sa.String()), server_default='{}', nullable=False),
            sa.Column('notes', sa.Text(), nullable=True),
            sa.Column('additional_info', postgresql.JSONB(), server_default='{}', nullable=False),

            # Base class columns
            sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
            sa.Column('created_by', sa.BigInteger(), nullable=True),
            sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
            sa.Column('updated_by', sa.BigInteger(), nullable=True),
        ],
        [
            sa.PrimaryKeyConstraint('id'),
            sa.UniqueConstraint('form_uq_id', name='uq_feasibility_form_id'),
            sa.ForeignKeyConstraint(['org_id'], ['users.organizations.id'], ondelete='CASCADE'),
            sa.ForeignKeyConstraint(['site_selection_id'], ['site_selection.my_site_selection.id'], ondelete='CASCADE'),
        ],
        schema='site_selection',
    )

    create_table_safely(
        'feasibility_forms_sent',
        [
            sa.Column('id', sa.BigInteger(), autoincrement=True, nullable=False),
            sa.Column('form_uq_id', sa.String(16), nullable=False),
            sa.Column('site_selection_id', sa.BigInteger(), nullable=True),
            sa.Column('sender_org_id', sa.BigInteger(), nullable=False),
            sa.Column('response_org_id', sa.BigInteger(), nullable=False),

            # Response tracking
            sa.Column('status', feasibility_form_response_status, nullable=False, server_default='sent'),

            # Metadata
            sa.Column('sent_at', sa.DateTime(timezone=True), nullable=True),
            sa.Column('responded_at', sa.DateTime(timezone=True), nullable=True),
            sa.Column('score', sa.Float(), nullable=True),
            sa.Column('tags', postgresql.ARRAY(sa.String()), server_default='{}', nullable=False),
            sa.Column('notes', sa.Text(), nullable=True),

            # Base class columns
            sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
            sa.Column('created_by', sa.BigInteger(), nullable=True),
            sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
            sa.Column('updated_by', sa.BigInteger(), nullable=True),
        ],
        [
            sa.PrimaryKeyConstraint('id'),
            sa.UniqueConstraint('form_uq_id', 'sender_org_id', 'response_org_id', name='uq_feasibility_form_org'),
            sa.ForeignKeyConstraint(['form_uq_id'], ['site_selection.feasibility_form_org.form_uq_id'], ondelete='CASCADE'),
            sa.ForeignKeyConstraint(['site_selection_id'], ['site_selection.my_site_selection.id'], ondelete='CASCADE'),
            sa.ForeignKeyConstraint(['sender_org_id'], ['users.organizations.id'], ondelete='CASCADE'),
            sa.ForeignKeyConstraint(['response_org_id'], ['users.organizations.id'], ondelete='CASCADE'),
        ],
        schema='site_selection',
    )

    create_table_safely(
        'feasibility_form_responses',
        [
            sa.Column('id', sa.BigInteger(), autoincrement=True, nullable=False),
            sa.Column('form_uq_id', sa.String(16), nullable=False),
            sa.Column('question_id', sa.String(100), nullable=False),
            sa.Column('site_selection_id', sa.BigInteger(), nullable=True),

            # Organization tracking
            sa.Column('sender_org_id', sa.BigInteger(), nullable=False),
            sa.Column('response_org_id', sa.BigInteger(), nullable=False),

            # Response data
            sa.Column('response_data', postgresql.JSONB(), server_default='{}', nullable=False),

            # Metadata
            sa.Column('responded_by', sa.BigInteger(), nullable=True),
            sa.Column('notes', sa.Text(), nullable=True),

            # Base class columns
            sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
            sa.Column('created_by', sa.BigInteger(), nullable=True),
            sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
            sa.Column('updated_by', sa.BigInteger(), nullable=True),
        ],
        [
            sa.PrimaryKeyConstraint('id'),
            sa.UniqueConstraint('form_uq_id', 'sender_org_id', 'response_org_id', 'question_id', name='uq_feasibility_form_response'),
            sa.ForeignKeyConstraint(['form_uq_id'], ['site_selection.feasibility_form_org.form_uq_id'], ondelete='CASCADE'),
            sa.ForeignKeyConstraint(['question_id'], ['site_selection.feasibility_form_question_bank.id'], ondelete='CASCADE'),
            sa.ForeignKeyConstraint(['site_selection_id'], ['site_selection.my_site_selection.id'], ondelete='CASCADE'),
            sa.ForeignKeyConstraint(['sender_org_id'], ['users.organizations.id'], ondelete='CASCADE'),
            sa.ForeignKeyConstraint(['response_org_id'], ['users.organizations.id'], ondelete='CASCADE'),
            sa.ForeignKeyConstraint(['responded_by'], ['users.users.id'], ondelete='SET NULL'),
        ],
        schema='site_selection',
    )


def downgrade() -> None:
    op.drop_table('feasibility_form_responses', schema='site_selection')
    op.drop_table('feasibility_forms_sent', schema='site_selection')
    op.drop_table('feasibility_form_org', schema='site_selection')
    op.drop_table('feasibility_form_question_bank', schema='site_selection')

    op.execute('DROP TYPE IF EXISTS site_selection.feasibilityformresponsestatus')
    op.execute('DROP TYPE IF EXISTS site_selection.feasibilityformstatus')
