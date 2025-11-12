"""terms_conditions

Revision ID: e9f4c6b1d2a3
Revises: a77d4ee746cb
Create Date: 2025-11-12 12:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from common.utils.utils_alembic import create_table_safely


# revision identifiers, used by Alembic.
revision: str = 'e9f4c6b1d2a3'
down_revision: Union[str, None] = 'a77d4ee746cb'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema: create terms & conditions tables in users schema."""

    # Master definitions table
    create_table_safely(
        'terms_conditions_def',
        [
            sa.Column('id', sa.BigInteger(), autoincrement=True, nullable=False),
            sa.Column('version', sa.String(50), nullable=False),
            sa.Column('description', sa.Text(), nullable=True),
            sa.Column('active', sa.Boolean(), server_default='true', nullable=False),
            sa.Column('content', sa.Text(), nullable=False),

            sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
            sa.Column('created_by', sa.BigInteger(), nullable=True),
            sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
            sa.Column('updated_by', sa.BigInteger(), nullable=True),
        ],
        [
            sa.PrimaryKeyConstraint('id'),
            sa.UniqueConstraint('version', name='uq_tc_def_version'),
        ],
        schema='users'
    )

    # Acceptance table
    create_table_safely(
        'terms_conditions_user',
        [
            sa.Column('id', sa.BigInteger(), autoincrement=True, nullable=False),
            sa.Column('tc_id', sa.BigInteger(), nullable=False),
            sa.Column('org_id', sa.BigInteger(), nullable=False),
            sa.Column('user_id', sa.BigInteger(), nullable=False),
            # Tri-state: NULL / TRUE / FALSE
            sa.Column('tc_accept', sa.Boolean(), nullable=True),

            sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
            sa.Column('created_by', sa.BigInteger(), nullable=True),
            sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
            sa.Column('updated_by', sa.BigInteger(), nullable=True),
        ],
        [
            sa.PrimaryKeyConstraint('id'),
            sa.ForeignKeyConstraint(['tc_id'], ['users.terms_conditions_def.id'], ondelete='CASCADE'),
            sa.ForeignKeyConstraint(['org_id'], ['users.organizations.id'], ondelete='CASCADE'),
            sa.ForeignKeyConstraint(['user_id'], ['users.users.id'], ondelete='CASCADE'),
            sa.UniqueConstraint('tc_id', 'org_id', 'user_id', name='uq_tc_user_accept'),
        ],
        schema='users'
    )


def downgrade() -> None:
    # Drop child first due to FK
    op.drop_table('terms_conditions_user', schema='users')
    op.drop_table('terms_conditions_def', schema='users')
