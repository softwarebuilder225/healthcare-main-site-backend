"""Org

Revision ID: 798536bef4a6
Revises: 340af55317dc
Create Date: 2025-04-27 00:31:04.592052

"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql
from common.utils.utils_alembic import create_table_safely

from sqlalchemy.dialects.postgresql import ENUM


# revision identifiers, used by Alembic.
revision: str = '798536bef4a6'
down_revision: Union[str, None] = '340af55317dc'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:

    org_type = ENUM(
        'sponsor', 'site', 'cro', 'smo', 'provider', 'kitsa',
        name='orgtype',
        schema='users',
        create_type=False
    )
    
    organization_role_type = ENUM(
        'superadmin', 'admin', 'member', 'viewer',
        name='organizationroletype',
        schema='users',
        create_type=False,
    )
    
    # Create organizations table
    create_table_safely('organizations',
    [
        sa.Column('id'          , sa.BigInteger()               , autoincrement=True, nullable=False),
        sa.Column('org_uq_id'   , sa.String(255)                , nullable=False),
        sa.Column('org_type'    , org_type                      , nullable=False),
        sa.Column('name'        , sa.String(255)                , nullable=False),
        sa.Column('description' , sa.Text()                     , nullable=True),
        sa.Column('website'     , sa.String(512)                , nullable=True),
        sa.Column('logo_url'    , sa.String(512)                , nullable=True),
        
        # Additional organization data
        sa.Column('address1'    , sa.String(255)                , nullable=True),
        sa.Column('address2'    , sa.String(255)                , nullable=True),
        sa.Column('city'        , sa.String(100)                , nullable=True),
        sa.Column('state'       , sa.String(100)                , nullable=True),
        sa.Column('postal_code' , sa.String(20)                 , nullable=True),
        sa.Column('country'     , sa.String(100)                , nullable=True),
        sa.Column('phone'       , sa.String(50)                 , nullable=True),
        sa.Column('email'       , sa.String(255)                , nullable=True),
        
        sa.Column('created_at'  , sa.DateTime(timezone=True)    , server_default=sa.text('now()'), nullable=False),
        sa.Column('created_by'  , sa.BigInteger()               , nullable=True),
        sa.Column('updated_at'  , sa.DateTime(timezone=True)    , server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_by'  , sa.BigInteger()               , nullable=True),
    ],
    [
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('org_uq_id', name='uq_users_orgs'),
    ],
        schema='users'
    )
    
    # Create organization relationships table
    create_table_safely('organization_relationships',
    [
        sa.Column('id'                  , sa.BigInteger()               , autoincrement=True, nullable=False),
        sa.Column('parent_id'           , sa.BigInteger()               , nullable=False),
        sa.Column('child_id'            , sa.BigInteger()               , nullable=False),
        sa.Column('relationship_type'   , sa.String(50)                 , server_default='smo', nullable=True),
        sa.Column('created_at'          , sa.DateTime(timezone=True)    , server_default=sa.text('now()'), nullable=False),
        sa.Column('created_by'          , sa.BigInteger()               , nullable=True),
        sa.Column('updated_at'          , sa.DateTime(timezone=True)    , server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_by'          , sa.BigInteger()               , nullable=True),
    ],
    [
        sa.ForeignKeyConstraint(['parent_id'], ['users.organizations.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['child_id'], ['users.organizations.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('parent_id', 'child_id', name='uq_users_orgs_relationships'),
    ],
        schema='users'
    )
    
    # Create organization members table
    create_table_safely('organization_members',
    [
        sa.Column('id'              , sa.BigInteger()               , autoincrement=True, nullable=False),
        sa.Column('org_id'          , sa.BigInteger()               , nullable=False),
        sa.Column('user_id'         , sa.BigInteger()               , nullable=False),
        sa.Column('role'            , organization_role_type        , server_default='member', nullable=False),
        sa.Column('permissions'     , postgresql.JSONB(astext_type=sa.Text()), server_default='{}', nullable=True),
        sa.Column('is_active'       , sa.Boolean()                  , server_default='false', nullable=False),
        sa.Column('created_at'      , sa.DateTime(timezone=True)    , server_default=sa.text('now()'), nullable=False),
        sa.Column('created_by'      , sa.BigInteger()               , nullable=True),
        sa.Column('updated_at'      , sa.DateTime(timezone=True)    , server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_by'      , sa.BigInteger()               , nullable=True),
    ],
    [
        sa.ForeignKeyConstraint(['org_id'], ['users.organizations.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['user_id'], ['users.users.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('org_id', 'user_id', name='uq_users_org_members'),
    ],
        schema='users'
    )

    # Organization saved site groups
    create_table_safely('org_saved_site_groups',
    [
        sa.Column('id'              , sa.BigInteger()               , autoincrement=True, nullable=False),
        sa.Column('org_id'          , sa.BigInteger()               , nullable=False),
        sa.Column('name'            , sa.String(255)                , nullable=False),
        sa.Column('description'     , sa.Text()                     , nullable=True),
        sa.Column('created_at'      , sa.DateTime(timezone=True)    , server_default=sa.text('now()'), nullable=False),
        sa.Column('created_by'      , sa.BigInteger()               , nullable=True),
        sa.Column('updated_at'      , sa.DateTime(timezone=True)    , server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_by'      , sa.BigInteger()               , nullable=True),
    ],
    [
        sa.ForeignKeyConstraint(['org_id'], ['users.organizations.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['created_by'], ['users.users.id']),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('org_id', 'name', name='uq_users_org_saved_site_groups_name'),

    ],
        schema='users'
    )

    # Organization saved site tags
    create_table_safely('org_saved_site_tags',
    [
        sa.Column('id'              , sa.BigInteger()               , autoincrement=True, nullable=False),
        sa.Column('org_id'          , sa.BigInteger()               , nullable=False),
        sa.Column('name'            , sa.String(100)                , nullable=False),
        sa.Column('color'           , sa.String(50)                 , nullable=True),
        sa.Column('created_at'      , sa.DateTime(timezone=True)    , server_default=sa.text('now()'), nullable=False),
        sa.Column('created_by'      , sa.BigInteger()               , nullable=True),
        sa.Column('updated_at'      , sa.DateTime(timezone=True)    , server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_by'      , sa.BigInteger()               , nullable=True),
    ],
    [
        sa.ForeignKeyConstraint(['org_id'], ['users.organizations.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['created_by'], ['users.users.id']),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('org_id', 'name', name='uq_users_org_saved_site_tags_name'),
    ],
        schema='users'
    )

    # Organization saved sites
    create_table_safely('org_saved_sites',
    [
        sa.Column('id'              , sa.BigInteger()               , autoincrement=True, nullable=False),
        sa.Column('org_id'          , sa.BigInteger()               , nullable=False),
        sa.Column('site_id'         , sa.BigInteger()               , nullable=False),
        sa.Column('group_id'        , sa.BigInteger()               , nullable=True),
        sa.Column('notes'           , sa.Text()                     , nullable=True),
        sa.Column('is_featured'     , sa.Boolean()                  , server_default='false', nullable=False),
        sa.Column('created_at'      , sa.DateTime(timezone=True)    , server_default=sa.text('now()'), nullable=False),
        sa.Column('created_by'      , sa.BigInteger()               , nullable=True),
        sa.Column('updated_at'      , sa.DateTime(timezone=True)    , server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_by'      , sa.BigInteger()               , nullable=True),
    ],
    [
        sa.ForeignKeyConstraint(['org_id'], ['users.organizations.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['site_id'], ['sites.sites.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['group_id'], ['users.org_saved_site_groups.id'], ondelete='SET NULL'),
        sa.ForeignKeyConstraint(['created_by'], ['users.users.id']),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('org_id', 'site_id', name='uq_users_org_saved_sites_site'),
    ],
        schema='users'
    )

    # Organization saved site tag association (many-to-many)
    create_table_safely('org_saved_site_tag_association',
    [
        sa.Column('saved_site_id'   , sa.BigInteger()               , nullable=False),
        sa.Column('tag_id'          , sa.BigInteger()               , nullable=False),
        sa.Column('created_at'      , sa.DateTime(timezone=True)    , server_default=sa.text('now()'), nullable=False),
        sa.Column('created_by'      , sa.BigInteger()               , nullable=True),
        sa.Column('updated_at'      , sa.DateTime(timezone=True)    , server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_by'      , sa.BigInteger()               , nullable=True),
    ],
    [
        sa.ForeignKeyConstraint(['saved_site_id'], ['users.org_saved_sites.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['tag_id'], ['users.org_saved_site_tags.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('saved_site_id', 'tag_id'),
    ],
        schema='users'
    )


def downgrade() -> None:
    # Drop tables in reverse order to respect foreign key constraints
    op.drop_table('org_saved_site_tag_association', schema='users')
    op.drop_table('org_saved_sites', schema='users')
    op.drop_table('org_saved_site_tags', schema='users')
    op.drop_table('org_saved_site_groups', schema='users')
    op.drop_table('organization_members', schema='users')
    op.drop_table('organization_relationships', schema='users')
    op.drop_table('organizations', schema='users')
    
    # Drop enum types
    op.execute("DROP TYPE users.organizationroletype")
    op.execute("DROP TYPE users.orgtype")
