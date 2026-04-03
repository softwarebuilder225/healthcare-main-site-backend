"""Sites

Revision ID: 340af55317dc
Revises: 21293fff54de
Create Date: 2025-04-21 00:10:31.601014

"""
from typing import Sequence, Union
import enum

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql
from common.utils.utils_alembic import create_table_safely

from sqlalchemy.dialects.postgresql import ENUM


# revision identifiers, used by Alembic.
revision: str = '340af55317dc'
down_revision: Union[str, None] = 'bff9976a6741'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
      
    organization_type = ENUM(
        'site', 'smo', 'cro', 'network', 'hospital', 'academic', 'other',
        name='organizationtype',
        schema='sites',
        create_type=False,
    )
    
    
    media_type = ENUM(
        'photo', 'document', 'video', 'logo', 'other',
        name='mediatype',
        schema='sites',
        create_type=False
    )    

    request_site_status = ENUM(
        'new_request', 'in_review', 'approved', 'rejected',
        name='requestsitestatus',
        schema='sites',
        create_type=False
    )
    
    # Create sites table
    create_table_safely('sites',
    [
        sa.Column('id'                              , sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column('kitsa_id'                        , sa.String(16), nullable=False),
        sa.Column('profile_id'                      , sa.String(255), nullable=False),
        sa.Column('organization_type'               , organization_type , nullable=True),
        sa.Column('is_verified'                     , sa.Boolean()      , server_default='false', nullable=True),
        sa.Column('is_active'                       , sa.Boolean()      , server_default='true', nullable=True),
        sa.Column('is_ehr_connected'                , sa.Boolean()      , server_default='false', nullable=True),
        sa.Column('is_parent'                       , sa.Boolean()      , server_default='false', nullable=True),
        sa.Column('profile_completion'              , sa.Float()        , server_default='0.0', nullable=True),

        sa.Column('profile_photo_original_url'      , sa.String(512)        , nullable=True),
        sa.Column('profile_photo_thumbnail_url'     , sa.String(512)        , nullable=True),
        sa.Column('profile_photo_medium_url'        , sa.String(512)        , nullable=True),
        sa.Column('qr_code_url'                     , sa.String(512)        , nullable=True),

        sa.Column('site_tags'                       , postgresql.ARRAY(sa.String()), nullable=False, server_default='{}'),
        sa.Column('affiliated_groups'               , postgresql.ARRAY(sa.String()), nullable=False, server_default='{}'),

        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('created_by', sa.BigInteger(), nullable=True),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_by', sa.BigInteger(), nullable=True),
    ],
    [
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('profile_id', name='uq_sites_profile_id'),
        sa.UniqueConstraint('kitsa_id', name='uq_sites_kitsa_id'),
    ],
        schema='sites'
    )

    # Create site_contact table
    create_table_safely('site_contact',
    [
        sa.Column('id', sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column('site_id', sa.BigInteger(), nullable=False),
        sa.Column('website_url', sa.String(512), nullable=True),
        sa.Column('phone', sa.String(50), nullable=True),
        sa.Column('email', sa.String(255), nullable=True),
        sa.Column('primary_contact_info', postgresql.JSONB, server_default='{}'),
        sa.Column('secondary_contact_info', postgresql.JSONB, server_default='{}'),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('created_by', sa.BigInteger(), nullable=True),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_by', sa.BigInteger(), nullable=True),
    ],
    [
        sa.PrimaryKeyConstraint('id'),
        sa.ForeignKeyConstraint(['site_id'], ['sites.sites.id'], ondelete='CASCADE'),
        sa.UniqueConstraint('site_id', name='uq_sites_site_contact'),
    ],
        schema='sites'
    )

    # Create site_locations table
    create_table_safely('site_locations',
    [
        sa.Column('id', sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column('site_id', sa.BigInteger(), nullable=False),
        sa.Column('name', sa.String(255), nullable=False),
        sa.Column('alternate_name', sa.String(255), nullable=True),
        sa.Column('address', sa.String(512), nullable=True),
        sa.Column('address2', sa.String(512), nullable=True),
        sa.Column('city', sa.String(100), nullable=True),
        sa.Column('state', sa.String(100), nullable=True),
        sa.Column('zip', sa.String(100), nullable=True),
        sa.Column('country', sa.String(100), nullable=True),
        sa.Column('latitude', sa.Numeric(10, 6), nullable=True),
        sa.Column('longitude', sa.Numeric(10, 6), nullable=True),
        sa.Column('google_place_id', sa.String(100), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('created_by', sa.BigInteger(), nullable=True),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_by', sa.BigInteger(), nullable=True),
    ],
    [
        sa.PrimaryKeyConstraint('id'),
        sa.ForeignKeyConstraint(['site_id'], ['sites.sites.id'], ondelete='CASCADE'),
        sa.UniqueConstraint('site_id', name='uq_sites_site_locations', deferrable=True, initially='DEFERRED'),
    ],
        schema='sites'
    )

    # Create ctgov_site_mappings table
    create_table_safely('ctgov_site_mappings',
    [
        sa.Column('id', sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column('site_id', sa.BigInteger(), nullable=False),
        sa.Column('ctgov_facility_id', sa.Integer(), nullable=False),
        sa.Column('confidence_score', sa.Numeric(5, 2), default=100.0, nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('created_by', sa.BigInteger(), nullable=True),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_by', sa.BigInteger(), nullable=True),
    ],
    [
        sa.PrimaryKeyConstraint('id'),
        sa.ForeignKeyConstraint(['site_id'], ['sites.sites.id'], ondelete='CASCADE'),
        sa.UniqueConstraint('site_id', 'ctgov_facility_id', name='uq_ctgov_site_mapping'),
        sa.UniqueConstraint('ctgov_facility_id', name='uq_ctgov_site_mapping_ctgov_facility_id'),
    ],
        schema='sites'
    )


    # Create site_media table
    create_table_safely('site_media',
    [
        sa.Column('id', sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column('site_id', sa.BigInteger(), nullable=False),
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
        sa.ForeignKeyConstraint(['site_id'], ['sites.sites.id'], ondelete='CASCADE'),
        sa.UniqueConstraint('site_id', 'media_type', 'url', name='uq_sites_site_media'),
    ],
        schema='sites'
    )


    # Create ClaimSiteRequest table
    create_table_safely(
        'claim_site_request',
        [
            sa.Column('id', sa.BigInteger(), primary_key=True, autoincrement=True),
            sa.Column('site_id', sa.BigInteger(), nullable=False),
            sa.Column('name', sa.String(255), nullable=False),
            sa.Column('contact_email', sa.String(255), nullable=False),
            sa.Column('contact_phone', sa.String(255), nullable=True),
            sa.Column('role', sa.String(255), nullable=True),
            sa.Column('comment', sa.String(500), nullable=True),
            sa.Column('status', request_site_status, nullable=False, server_default='new_request'),
            sa.Column('tags', sa.ARRAY(sa.String()), nullable=False, server_default='{}'),
            sa.Column('notes', sa.Text(), nullable=True),
            # Base columns (added by default)
            sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
            sa.Column('created_by', sa.BigInteger(), nullable=True),
            sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
            sa.Column('updated_by', sa.BigInteger(), nullable=True),
        ],
        [   
            sa.PrimaryKeyConstraint('id'),
            sa.ForeignKeyConstraint(['site_id'], ['sites.sites.id'], ondelete='CASCADE'),
            sa.UniqueConstraint('site_id', 'contact_email', name='uq_claim_site_request'),
        ],
        schema='sites'
    )

    # Create RegisterSiteRequest table
    create_table_safely(
        'register_site_request',
        [
            sa.Column('id', sa.BigInteger(), primary_key=True, autoincrement=True),
            sa.Column('site_id', sa.BigInteger(), nullable=True),
            sa.Column('site_name', sa.String(255), nullable=False),
            sa.Column('site_address', sa.String(255), nullable=False),
            sa.Column('site_address2', sa.String(255), nullable=True),
            sa.Column('site_city', sa.String(255), nullable=False),
            sa.Column('site_state', sa.String(255), nullable=False),
            sa.Column('site_zip_code', sa.String(255), nullable=False),
            sa.Column('site_country', sa.String(255), nullable=False),
            sa.Column('site_latitude', sa.Numeric(10, 6), nullable=True),
            sa.Column('site_longitude', sa.Numeric(10, 6), nullable=True),
            sa.Column('contact_name', sa.String(255), nullable=False),
            sa.Column('contact_email', sa.String(255), nullable=False),
            sa.Column('contact_phone', sa.String(255), nullable=True),
            sa.Column('role', sa.String(255), nullable=True),
            sa.Column('comment', sa.String(500), nullable=True),
            sa.Column('status', request_site_status, nullable=False, server_default='new_request'),
            sa.Column('tags', sa.ARRAY(sa.String()), nullable=False, server_default='{}'),
            sa.Column('notes', sa.Text(), nullable=True),
            # Additional workflow columns
            sa.Column('approved_by', sa.BigInteger(), nullable=True),
            sa.Column('approved_at', sa.DateTime(timezone=True), nullable=True),
            sa.Column('rejection_reason', sa.Text(), nullable=True),
            # Base columns (added by default)
            sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
            sa.Column('created_by', sa.BigInteger(), nullable=True),
            sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
            sa.Column('updated_by', sa.BigInteger(), nullable=True),
        ],
        [   
            sa.PrimaryKeyConstraint('id'),
            sa.ForeignKeyConstraint(['site_id'], ['sites.sites.id'], ondelete='SET NULL'),
            sa.ForeignKeyConstraint(['approved_by'], ['users.users.id'], ondelete='SET NULL'),
            sa.UniqueConstraint('site_name', 'contact_email', name='uq_register_site_request'),
        ],
        schema='sites'
    )

    create_table_safely(
        'organization_site_association',
        [
            sa.Column('id', sa.BigInteger(), primary_key=True, autoincrement=True),
            sa.Column('org_id', sa.BigInteger(), nullable=False),
            sa.Column('site_id', sa.BigInteger(), nullable=False),
            sa.Column('tags', sa.ARRAY(sa.String()), nullable=False, server_default='{}'),
            sa.Column('notes', sa.Text(), nullable=True),
            sa.Column('is_public', sa.Boolean(), nullable=False, server_default='true'),

            # Base columns
            sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
            sa.Column('created_by', sa.BigInteger(), nullable=True),
            sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
            sa.Column('updated_by', sa.BigInteger(), nullable=True),
        ],
        [   
            sa.PrimaryKeyConstraint('id'),
            sa.ForeignKeyConstraint(['org_id'], ['users.organizations.id'], ondelete='CASCADE'),
            sa.ForeignKeyConstraint(['site_id'], ['sites.sites.id'], ondelete='CASCADE'),
            sa.UniqueConstraint('org_id', 'site_id', name='uq_organization_site_association'),
        ],
        schema='sites'
    )

    # Create site_team_members table
    create_table_safely(
        'site_team_members',
        [
            sa.Column('id', sa.BigInteger(), primary_key=True, autoincrement=True),
            sa.Column('site_id', sa.BigInteger(), nullable=False),
            
            # Personal Information
            sa.Column('first_name', sa.String(100), nullable=False),
            sa.Column('last_name', sa.String(100), nullable=False),
            sa.Column('middle_name', sa.String(100), nullable=True),
            sa.Column('title', sa.String(255), nullable=True),
            sa.Column('email', sa.String(255), nullable=True),
            sa.Column('phone', sa.String(50), nullable=True),
            sa.Column('mobile_phone', sa.String(50), nullable=True),
            
            # Role and Status
            sa.Column('department', sa.String(255), nullable=True),
            sa.Column('role', sa.String(100), nullable=False),
            sa.Column('job_title', sa.String(255), nullable=True),
            sa.Column('is_active', sa.Boolean(), server_default='true', nullable=True),
            
            sa.Column('credentials', postgresql.ARRAY(sa.String()), server_default='{}', nullable=True),
            sa.Column('qualifications', postgresql.JSONB(), server_default='{}', nullable=True),
            sa.Column('social_profiles', postgresql.JSONB(), server_default='{}', nullable=True),

            # CV and Documents
            sa.Column('cv_url', sa.String(512), nullable=True),
            sa.Column('cv_filename', sa.String(255), nullable=True),
            sa.Column('cv_info', postgresql.ARRAY(sa.String()), server_default='{}', nullable=True),
            
            # Additional metadata
            sa.Column('tags', postgresql.ARRAY(sa.String()), server_default='{}', nullable=True),
            sa.Column('notes', sa.Text(), nullable=True),
            sa.Column('external_references', postgresql.JSONB(), server_default='{}', nullable=True),
            
            # Base columns
            sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
            sa.Column('created_by', sa.BigInteger(), nullable=True),
            sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
            sa.Column('updated_by', sa.BigInteger(), nullable=True),
        ],
        [   
            sa.PrimaryKeyConstraint('id'),
            sa.ForeignKeyConstraint(['site_id'], ['sites.sites.id'], ondelete='CASCADE'),
        ],
        schema='sites'
    )


def downgrade() -> None:
    # Drop tables in reverse order
    op.drop_table('site_team_members', schema='sites')
    op.drop_table('organization_site_association', schema='sites')
    op.drop_table('register_site_request', schema='sites')
    op.drop_table('claim_site_request', schema='sites')
    op.drop_table('site_media', schema='sites')
    op.drop_table('ctgov_site_mappings', schema='sites')
    op.drop_table('site_locations', schema='sites')
    op.drop_table('site_contact', schema='sites')
    op.drop_table('sites', schema='sites')
