"""User Saved Sites

Revision ID: dd49a787896e
Revises: 798536bef4a6
Create Date: 2025-04-28 23:18:03.861929

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql
from common.utils.utils_alembic import create_table_safely



# revision identifiers, used by Alembic.
revision: str = 'dd49a787896e'
down_revision: Union[str, None] = '798536bef4a6'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None



def upgrade() -> None:
    # Create saved site groups table
    create_table_safely('saved_site_groups',
    [
        sa.Column('id'          , sa.BigInteger()               , autoincrement=True, nullable=False),
        sa.Column('user_id'     , sa.BigInteger()               , nullable=False),
        sa.Column('name'        , sa.String(255)                , nullable=False),
        sa.Column('description' , sa.Text()                     , nullable=True),
        sa.Column('created_at'  , sa.DateTime(timezone=True)    , server_default=sa.text('now()'), nullable=False),
        sa.Column('created_by'  , sa.BigInteger()               , nullable=True),
        sa.Column('updated_at'  , sa.DateTime(timezone=True)    , server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_by'  , sa.BigInteger()               , nullable=True),
    ],
    [
        sa.ForeignKeyConstraint(['user_id'], ['users.users.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['created_by'], ['users.users.id']),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('user_id', 'name', name='uq_users_saved_site_groups'),
    ],
        schema='users'
    )
    
    # Create saved site tags table
    create_table_safely('saved_site_tags',
    [
        sa.Column('id'          , sa.BigInteger()               , autoincrement=True, nullable=False),
        sa.Column('user_id'     , sa.BigInteger()               , nullable=False),
        sa.Column('name'        , sa.String(100)                , nullable=False),
        sa.Column('color'       , sa.String(50)                 , nullable=True),
        sa.Column('created_at'  , sa.DateTime(timezone=True)    , server_default=sa.text('now()'), nullable=False),
        sa.Column('created_by'  , sa.BigInteger()               , nullable=True),
        sa.Column('updated_at'  , sa.DateTime(timezone=True)    , server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_by'  , sa.BigInteger()               , nullable=True),
    ],
    [
        sa.ForeignKeyConstraint(['user_id'], ['users.users.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['created_by'], ['users.users.id']),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('user_id', 'name', name='uq_users_saved_site_tags'),
    ],
        schema='users'
    )
    
    # Create user saved sites table
    create_table_safely('user_saved_sites',
    [
        sa.Column('id'          , sa.BigInteger()               , autoincrement=True, nullable=False),
        sa.Column('user_id'     , sa.BigInteger()               , nullable=False),
        sa.Column('site_id'     , sa.BigInteger()               , nullable=False),
        sa.Column('group_id'    , sa.BigInteger()               , nullable=True),
        sa.Column('notes'       , sa.Text()                     , nullable=True),
        sa.Column('is_favorite' , sa.Boolean()                  , server_default='false', nullable=False),
        sa.Column('created_at'  , sa.DateTime(timezone=True)    , server_default=sa.text('now()'), nullable=False),
        sa.Column('created_by'  , sa.BigInteger()               , nullable=True),
        sa.Column('updated_at'  , sa.DateTime(timezone=True)    , server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_by'  , sa.BigInteger()               , nullable=True),
    ],
    [
        sa.ForeignKeyConstraint(['user_id'], ['users.users.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['site_id'], ['sites.sites.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['group_id'], ['users.saved_site_groups.id'], ondelete='SET NULL'),
        sa.ForeignKeyConstraint(['created_by'], ['users.users.id']),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('user_id', 'site_id', name='uq_user_saved_sites'),
    ],
        schema='users'
    )
    
    # Create saved site tag association table (many-to-many)
    create_table_safely('saved_site_tag_association',
    [
        sa.Column('saved_site_id'   , sa.BigInteger()               , nullable=False),
        sa.Column('tag_id'          , sa.BigInteger()               , nullable=False),
        sa.Column('created_at'      , sa.DateTime(timezone=True)    , server_default=sa.text('now()'), nullable=False),
        sa.Column('created_by'      , sa.BigInteger()               , nullable=True),
        sa.Column('updated_at'      , sa.DateTime(timezone=True)    , server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_by'      , sa.BigInteger()               , nullable=True),
    ],
    [
        sa.ForeignKeyConstraint(['saved_site_id'], ['users.user_saved_sites.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['tag_id'], ['users.saved_site_tags.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('saved_site_id', 'tag_id'),
    ],
        schema='users'
    )


def downgrade() -> None:
    # Drop tables in reverse order to respect foreign key constraints
    op.drop_table('saved_site_tag_association', schema='users')
    op.drop_table('user_saved_sites', schema='users')
    op.drop_table('saved_site_tags', schema='users')
    op.drop_table('saved_site_groups', schema='users')