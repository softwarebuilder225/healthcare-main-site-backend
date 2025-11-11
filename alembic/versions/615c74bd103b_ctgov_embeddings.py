"""CTGov Embeddings

Revision ID: 615c74bd103b
Revises: 61c1461fdee7
Create Date: 2025-11-11 12:35:06.309895

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql
from pgvector.sqlalchemy import Vector
from common.utils.utils_alembic import create_table_safely


# revision identifiers, used by Alembic.
revision: str = '615c74bd103b'
down_revision: Union[str, None] = '61c1461fdee7'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    
    # =========================================================================================
    # CLINICALTRIALS.GOV CONTENT & EMBEDDINGS (Public, shared across all protocols/orgs)
    # =========================================================================================
    
    # Create ctgov_content table
    create_table_safely('ctgov_content',
    [
        sa.Column('id', sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column('nct_id', sa.String(50), sa.ForeignKey('ctgov.studies.nct_id', ondelete='CASCADE'), nullable=False),
        sa.Column('source_content_hash', sa.String(64), nullable=False),
        sa.Column('content', sa.Text(), nullable=False),
        sa.Column('summary', sa.Text(), nullable=True),
        sa.Column('title', sa.String(512), nullable=True),
        sa.Column('trial_title', sa.String(1024), nullable=True),
        sa.Column('additional_metadata', postgresql.JSONB(), server_default='{}', nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('created_by', sa.BigInteger(), nullable=True),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_by', sa.BigInteger(), nullable=True),
    ],
    [
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('nct_id', name='uq_ctgov_content_nct_id'),
        sa.UniqueConstraint('source_content_hash', name='uq_ctgov_content_hash'),
        sa.ForeignKeyConstraint(['nct_id'], ['ctgov.studies.nct_id'], ondelete='CASCADE'),
    ],
        schema='ctgov'
    )

    # Create ctgov_content_embeddings table
    create_table_safely('ctgov_content_embeddings',
    [
        sa.Column('id', sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column('ctgov_content_id', sa.BigInteger(), sa.ForeignKey('ctgov.ctgov_content.id', ondelete='CASCADE'), nullable=False),
        sa.Column('embedding_type', sa.String(50), server_default='summary', nullable=False),
        sa.Column('chunk_index', sa.Integer(), nullable=True),
        sa.Column('text_content', sa.Text(), nullable=False),
        sa.Column('content_token_length', sa.Integer(), nullable=True),
        sa.Column('embedding', Vector(1536), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('created_by', sa.BigInteger(), nullable=True),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_by', sa.BigInteger(), nullable=True),
    ],
    [
        sa.PrimaryKeyConstraint('id'),
        sa.ForeignKeyConstraint(['ctgov_content_id'], ['ctgov.ctgov_content.id'], ondelete='CASCADE'),
    ],
        schema='ctgov'
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_table('ctgov_content_embeddings', schema='ctgov')
    op.drop_table('ctgov_content', schema='ctgov')
