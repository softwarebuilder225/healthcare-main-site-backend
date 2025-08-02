"""Queries

Revision ID: 4e46e3d94715
Revises: ace5643f4e00
Create Date: 2025-05-09 20:50:46.272990

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql
from common.utils.utils_alembic import create_table_safely



# revision identifiers, used by Alembic.
revision: str = '4e46e3d94715'
down_revision: Union[str, None] = 'ace5643f4e00'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None



def upgrade() -> None:
    # Create queries table
    create_table_safely('queries',
    [
        sa.Column('id'                 , sa.BigInteger()               , autoincrement=True, nullable=False),
        sa.Column('normalized_text'    , sa.Text()                     , nullable=False),
        sa.Column('query_hash'         , sa.String(64)                 , nullable=False),
        sa.Column('llm_model'          , sa.String(100)                , nullable=False),
        sa.Column('search_context'     , sa.String(50)                 , nullable=False),
        sa.Column('expires_at'         , sa.DateTime(timezone=True)    , nullable=True),
        sa.Column('processed_result'   , postgresql.JSONB(), nullable=False, server_default='{}'),
        sa.Column('total_searches'     , sa.Integer()                  , nullable=True),
        sa.Column('created_at'         , sa.DateTime(timezone=True)    , server_default=sa.text('now()'), nullable=False),
        sa.Column('created_by'         , sa.BigInteger()               , nullable=True),
        sa.Column('updated_at'         , sa.DateTime(timezone=True)    , server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_by'         , sa.BigInteger()               , nullable=True),
    ],
    [
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('query_hash', 'llm_model', 'search_context', name='uq_users_queries')
    ],
        schema='kitsa'
    )
    
    # Create query_feedback table
    create_table_safely('query_feedback',
    [
        sa.Column('id'                , sa.BigInteger()               , autoincrement=True, nullable=False),
        sa.Column('query_id'          , sa.BigInteger()               , nullable=False),
        sa.Column('user_id'           , sa.BigInteger()               , nullable=False),
        sa.Column('rating_num'        , sa.Integer()                  , nullable=True),
        sa.Column('rating_bool'       , sa.Boolean()                  , nullable=True),
        sa.Column('feedback_text'     , sa.Text()                     , nullable=True),
        sa.Column('created_at'        , sa.DateTime(timezone=True)    , server_default=sa.text('now()'), nullable=False),
        sa.Column('created_by'        , sa.BigInteger()               , nullable=True),
        sa.Column('updated_at'        , sa.DateTime(timezone=True)    , server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_by'        , sa.BigInteger()               , nullable=True),
    ],
    [
        sa.ForeignKeyConstraint(['query_id'], ['kitsa.queries.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['user_id'], ['users.users.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('query_id', 'user_id', name='uq_users_query_feedback')
    ],
        schema='kitsa'
    )


def downgrade() -> None:
    op.drop_table('query_feedback', schema='kitsa')
    op.drop_table('queries', schema='kitsa')