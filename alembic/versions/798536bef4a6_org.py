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
    
    media_type = ENUM(
        'photo', 'document', 'video', 'logo', 'other',
        name='mediatype',
        schema='users',
        create_type=False
    )
    
    # Create organizations table
    create_table_safely('organizations',
    [
        sa.Column('id'          , sa.BigInteger()               , autoincrement=True, nullable=False),
        sa.Column('org_uq_id'   , sa.String(255)                , nullable=False),
        sa.Column('profile_id'  , sa.String(255)                , nullable=False),
        sa.Column('org_type'    , org_type                      , nullable=False),
        sa.Column('name'        , sa.String(255)                , nullable=False),
        sa.Column('description' , sa.Text()                     , nullable=True),
        sa.Column('logo_url'    , sa.String(512)                , nullable=True),
        sa.Column('is_profile_visible', sa.Boolean()            , server_default='false', nullable=True),

        sa.Column('profile_photo_original_url'  , sa.String(512)  , nullable=True),
        sa.Column('profile_photo_thumbnail_url' , sa.String(512)  , nullable=True),
        sa.Column('profile_photo_medium_url'    , sa.String(512)  , nullable=True),
        sa.Column('qr_code_url'                 , sa.String(512)  , nullable=True),

        # Additional organization data
        sa.Column('address1'    , sa.String(255)                , nullable=True),
        sa.Column('address2'    , sa.String(255)                , nullable=True),
        sa.Column('city'        , sa.String(100)                , nullable=True),
        sa.Column('state'       , sa.String(100)                , nullable=True),
        sa.Column('postal_code' , sa.String(20)                 , nullable=True),
        sa.Column('country'     , sa.String(100)                , nullable=True),
        sa.Column('latitude'    , sa.Numeric(10, 6)             , nullable=True),
        sa.Column('longitude'   , sa.Numeric(10, 6)             , nullable=True),
        
        sa.Column('created_at'  , sa.DateTime(timezone=True)    , server_default=sa.text('now()'), nullable=False),
        sa.Column('created_by'  , sa.BigInteger()               , nullable=True),
        sa.Column('updated_at'  , sa.DateTime(timezone=True)    , server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_by'  , sa.BigInteger()               , nullable=True),
    ],
    [
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('org_uq_id', name='uq_users_orgs'),
        sa.UniqueConstraint('profile_id', name='uq_users_orgs_profile_id'),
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
        sa.Column('permissions'     , postgresql.JSONB()            , nullable=False, server_default='{}'),
        sa.Column('is_active'       , sa.Boolean()                  , server_default='false', nullable=False),
        sa.Column('is_public'       , sa.Boolean()                  , server_default='false', nullable=False),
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

    # Create organization_contact table
    create_table_safely('organization_contact',
    [
        sa.Column('id', sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column('org_id', sa.BigInteger(), nullable=False),
        sa.Column('website_url', sa.String(512), nullable=True),
        sa.Column('phone', sa.String(50), nullable=True),
        sa.Column('email', sa.String(255), nullable=True),
        sa.Column('primary_contact_info', postgresql.JSONB(), server_default='{}', nullable=True),
        sa.Column('secondary_contact_info', postgresql.JSONB(), server_default='{}', nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('created_by', sa.BigInteger(), nullable=True),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_by', sa.BigInteger(), nullable=True),
    ],
    [
        sa.PrimaryKeyConstraint('id'),
        sa.ForeignKeyConstraint(['org_id'], ['users.organizations.id'], ondelete='CASCADE'),
        sa.UniqueConstraint('org_id', name='uq_users_organization_contact'),
    ],
        schema='users'
    )

    # Create organization_media table
    create_table_safely('organization_media',
    [
        sa.Column('id', sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column('org_id', sa.BigInteger(), nullable=False),
        sa.Column('media_type', media_type, nullable=False),
        sa.Column('media_order', sa.Integer(), nullable=True),
        sa.Column('title', sa.String(255), nullable=True),
        sa.Column('description', sa.Text(), nullable=True),
        sa.Column('url', sa.String(512), nullable=False),
        sa.Column('thumbnail_url', sa.String(512), nullable=True),
        sa.Column('medium_url', sa.String(512), nullable=True),
        sa.Column('source', sa.String(255), nullable=True),
        sa.Column('source_url', sa.String(512), nullable=True),
        sa.Column('latitude', sa.Numeric(10, 6), nullable=True),
        sa.Column('longitude', sa.Numeric(10, 6), nullable=True),
        sa.Column('source_timestamp', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=True),
        sa.Column('is_primary', sa.Boolean(), server_default='false', nullable=True),
        sa.Column('is_active', sa.Boolean(), server_default='true', nullable=True),
        sa.Column('source_reference', sa.String(255), nullable=True),
        sa.Column('file_metadata', postgresql.JSONB(), nullable=False, server_default='{}'),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('created_by', sa.BigInteger(), nullable=True),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_by', sa.BigInteger(), nullable=True),
    ],
    [
        sa.PrimaryKeyConstraint('id'),
        sa.ForeignKeyConstraint(['org_id'], ['users.organizations.id'], ondelete='CASCADE'),
        sa.UniqueConstraint('org_id', 'media_type', 'url', name='uq_users_organization_media'),
    ],
        schema='users'
    )

    # Create admin_active_org table — stores Kitsa admins' currently visited org
    # without polluting the real organization_members table.
    create_table_safely('admin_active_org',
    [
        sa.Column('id'         , sa.BigInteger()             , autoincrement=True , nullable=False),
        sa.Column('user_id'    , sa.BigInteger()             , nullable=False),
        sa.Column('org_id'     , sa.BigInteger()             , nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('created_by', sa.BigInteger(), nullable=True),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_by', sa.BigInteger(), nullable=True),
    ],
    [
        sa.ForeignKeyConstraint(['user_id'], ['users.users.id']         , ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['org_id'] , ['users.organizations.id'] , ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('user_id', name='uq_users_admin_active_org_user'),
    ],
        schema='users'
    )

    # Create organization_team_members table
    create_table_safely('organization_team_members',
    [
        sa.Column('id', sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column('org_id', sa.BigInteger(), nullable=False),
        sa.Column('first_name', sa.String(100), nullable=False),
        sa.Column('last_name', sa.String(100), nullable=False),
        sa.Column('middle_name', sa.String(100), nullable=True),
        sa.Column('title', sa.String(255), nullable=True),
        sa.Column('email', sa.String(255), nullable=True),
        sa.Column('phone', sa.String(50), nullable=True),
        sa.Column('mobile_phone', sa.String(50), nullable=True),
        sa.Column('department', sa.String(255), nullable=True),
        sa.Column('role', sa.String(100), nullable=False),
        sa.Column('job_title', sa.String(255), nullable=True),
        sa.Column('is_active', sa.Boolean(), server_default='true', nullable=True),
        sa.Column('credentials', postgresql.ARRAY(sa.String()), nullable=False, server_default='{}'),
        sa.Column('qualifications', postgresql.JSONB(), nullable=False, server_default='{}'),
        sa.Column('social_profiles', postgresql.JSONB(), nullable=False, server_default='{}'),
        sa.Column('cv_url', sa.String(512), nullable=True),
        sa.Column('cv_filename', sa.String(255), nullable=True),
        sa.Column('cv_info', postgresql.ARRAY(sa.String()), nullable=False, server_default='{}'),
        sa.Column('tags', postgresql.ARRAY(sa.String()), nullable=False, server_default='{}'),
        sa.Column('notes', sa.Text(), nullable=True),
        sa.Column('external_references', postgresql.JSONB(), nullable=False, server_default='{}'),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('created_by', sa.BigInteger(), nullable=True),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_by', sa.BigInteger(), nullable=True),
    ],
    [
        sa.PrimaryKeyConstraint('id'),
        sa.ForeignKeyConstraint(['org_id'], ['users.organizations.id'], ondelete='CASCADE'),
    ],
        schema='users'
    )



def downgrade() -> None:
    # Drop tables in reverse order to respect foreign key constraints
    op.drop_table('admin_active_org', schema='users')
    op.drop_table('organization_team_members', schema='users')
    op.drop_table('organization_media', schema='users')
    op.drop_table('organization_contact', schema='users')
    op.drop_table('organization_members', schema='users')
    op.drop_table('organizations', schema='users')
    
    # Drop enum types
    op.execute("DROP TYPE users.mediatype")
    op.execute("DROP TYPE users.organizationroletype")
    op.execute("DROP TYPE users.orgtype")
