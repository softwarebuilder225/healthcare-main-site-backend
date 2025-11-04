"""My Trials

Revision ID: 3952e61f1959
Revises: cff7dc7c265f
Create Date: 2025-10-22 13:37:22.378802

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql
from sqlalchemy.dialects.postgresql import ENUM
from common.utils.utils_alembic import create_table_safely


# revision identifiers, used by Alembic.
revision: str = '3952e61f1959'
down_revision: Union[str, None] = 'a77d4ee746cb'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    
    """Upgrade schema."""
    
    # Define enum object for use in table columns
    my_trials_status = ENUM('draft', 'in_progress', 'in_review', 'approved', 'finalized', 'archived', name='mytrialsstatus', schema='my_trials', create_type=False)
    
    # Create my_trials main table
    create_table_safely('my_trials',
    [
        sa.Column('id', sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column('my_trials_uq_id', sa.String(16), nullable=False),
        sa.Column('org_id', sa.BigInteger(), nullable=False),
        sa.Column('trial_id', sa.String(255), nullable=False),
        sa.Column('my_trials_version_name', sa.String(100), nullable=False),
        sa.Column('status', my_trials_status, nullable=False, server_default='draft'),
        sa.Column('tags', postgresql.ARRAY(sa.String()), nullable=True, server_default='{}'),
        sa.Column('notes', sa.Text(), nullable=True),
        
        # Base class columns
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('created_by', sa.BigInteger(), nullable=True),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_by', sa.BigInteger(), nullable=True),
    ],
    [
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('my_trials_uq_id', name='uq_my_trials_my_trials'),
    ],
        schema='my_trials'
    )
    
    # Create my_trials_trial_info table
    create_table_safely('my_trials_trial_info',
    [
        sa.Column('id', sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column('my_trials_id', sa.BigInteger(), nullable=False),
        sa.Column('trial_title', sa.String(512), nullable=True),
        sa.Column('conditions', postgresql.ARRAY(sa.String()), nullable=True),
        sa.Column('trial_info', sa.Text(), nullable=True),
        
        # Base class columns
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('created_by', sa.BigInteger(), nullable=True),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_by', sa.BigInteger(), nullable=True),
    ],
    [
        sa.PrimaryKeyConstraint('id'),
        sa.ForeignKeyConstraint(['my_trials_id'], ['my_trials.my_trials.id'], ondelete='CASCADE'),
        sa.UniqueConstraint('my_trials_id', name='uq_my_trials_trial_info'),
    ],
        schema='my_trials'
    )
    
    # Create my_trials_documents table
    create_table_safely('my_trials_documents',
    [
        sa.Column('id', sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column('my_trials_id', sa.BigInteger(), nullable=False),
        sa.Column('document_type', sa.String(20), nullable=False),
        sa.Column('file_name', sa.String(255), nullable=False),
        sa.Column('file_path', sa.String(512), nullable=False),
        sa.Column('file_size', sa.BigInteger(), nullable=True),
        sa.Column('mime_type', sa.String(100), nullable=True),
        sa.Column('description', sa.Text(), nullable=True),
        sa.Column('is_processed', sa.Boolean(), nullable=True, server_default='false'),
        sa.Column('processed_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('extracted_content', sa.Text(), nullable=True),
        sa.Column('additional_metadata', postgresql.JSONB(), nullable=True),
        
        # Base class columns
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('created_by', sa.BigInteger(), nullable=True),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_by', sa.BigInteger(), nullable=True),
    ],
    [
        sa.PrimaryKeyConstraint('id'),
        sa.ForeignKeyConstraint(['my_trials_id'], ['my_trials.my_trials.id'], ondelete='CASCADE'),
        sa.UniqueConstraint('my_trials_id', 'file_name', name='uq_my_trials_document'),
    ],
        schema='my_trials'
    )
    
    # Create my_trials_team_members table
    create_table_safely('my_trials_team_members',
    [
        sa.Column('id', sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column('my_trials_id', sa.BigInteger(), nullable=False),
        sa.Column('user_id', sa.BigInteger(), nullable=False),
        sa.Column('role', sa.String(100), nullable=False),
        sa.Column('can_edit', sa.Boolean(), nullable=False, server_default='false'),
        sa.Column('can_manage_team', sa.Boolean(), nullable=False, server_default='false'),
        
        # Base class columns
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('created_by', sa.BigInteger(), nullable=True),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_by', sa.BigInteger(), nullable=True),
    ],
    [
        sa.PrimaryKeyConstraint('id'),
        sa.ForeignKeyConstraint(['my_trials_id'], ['my_trials.my_trials.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['user_id'], ['users.users.id'], ondelete='CASCADE'),
        sa.UniqueConstraint('my_trials_id', 'user_id', name='uq_my_trials_team_member'),
    ],
        schema='my_trials'
    )


def downgrade() -> None:
    """Downgrade schema."""

    # Drop tables in reverse order
    op.drop_table('my_trials_team_members', schema='my_trials')
    op.drop_table('my_trials_documents', schema='my_trials')
    op.drop_table('my_trials_trial_info', schema='my_trials')
    op.drop_table('my_trials', schema='my_trials')
