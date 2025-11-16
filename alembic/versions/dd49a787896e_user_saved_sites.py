"""User Saved Sites

Revision ID: dd49a787896e
Revises: 31ca1aaf726f
Create Date: 2025-04-28 23:18:03.861929

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql
from common.utils.utils_alembic import create_table_safely



# revision identifiers, used by Alembic.
revision: str = 'dd49a787896e'
down_revision: Union[str, None] = '31ca1aaf726f'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None



def upgrade() -> None:

    # Create user saved sites table
    create_table_safely('user_saved_sites',
    [
        sa.Column('id'          , sa.BigInteger()               , autoincrement=True, nullable=False),
        sa.Column('user_id'     , sa.BigInteger()               , nullable=False),
        sa.Column('site_id'     , sa.BigInteger()               , nullable=False),

        sa.Column('tags', sa.ARRAY(sa.String()), nullable=False, server_default='{}'),
        sa.Column('notes'       , sa.Text()                     , nullable=True),

        sa.Column('created_at'  , sa.DateTime(timezone=True)    , server_default=sa.text('now()'), nullable=False),
        sa.Column('created_by'  , sa.BigInteger()               , nullable=True),
        sa.Column('updated_at'  , sa.DateTime(timezone=True)    , server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_by'  , sa.BigInteger()               , nullable=True),
    ],
    [
        sa.ForeignKeyConstraint(['user_id'], ['users.users.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['site_id'], ['sites.sites.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['created_by'], ['users.users.id']),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('user_id', 'site_id', name='uq_user_saved_sites'),
    ],
        schema='users'
    )
    

def downgrade() -> None:
    # Drop tables in reverse order to respect foreign key constraints
    op.drop_table('user_saved_sites', schema='users')
