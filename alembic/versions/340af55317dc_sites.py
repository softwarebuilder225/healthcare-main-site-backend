"""Sites

Revision ID: 340af55317dc
Revises: 69219333a9e6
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
down_revision: Union[str, None] = '69219333a9e6'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
      
    organization_type = ENUM(
        'site', 'smo', 'cro', 'network', 'hospital', 'academic', 'other',
        name='organizationtype',
        schema='sites',
        create_type=False,
    )
    
    data_source = ENUM(
        'site_submitted', 'sponsor_requested', 'scraped', 'imported', 'manual',
        name='datasource',
        schema='sites',
        create_type=False
    )
    
    media_type = ENUM(
        'photo', 'document', 'video', 'logo', 'other',
        name='mediatype',
        schema='sites',
        create_type=False
    )
    
    site_status = ENUM(
        'active', 'inactive', 'suspended', 'pending_verification', 'closed',
        name='sitestatus',
        schema='sites',
        create_type=False
    )
    
    site_relationship_type = ENUM(
        'parent', 'subsidiary', 'affiliate', 'network_member', 'partnership', 'smo_managed', 'smo_entity',
        name='siterelationshiptype',
        schema='sites',
        create_type=False
    )
    
    # Create therapeutic_areas table
    create_table_safely('therapeutic_areas',
    [
        sa.Column('id', sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column('name', sa.String(255), nullable=False, unique=True),
        sa.Column('parent_id', sa.BigInteger(), nullable=True),
        sa.Column('created_at'          , sa.DateTime(timezone=True)    , server_default=sa.text('now()'), nullable=False),
        sa.Column('created_by'          , sa.BigInteger()               , nullable=True),
        sa.Column('updated_at'          , sa.DateTime(timezone=True)    , server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_by'          , sa.BigInteger()               , nullable=True),
    ],
    [
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('name', name='uq_therapeutic_area_name'),
        sa.ForeignKeyConstraint(['parent_id'], ['sites.therapeutic_areas.id']),
    ],
        schema='sites'
    )

    # Create site_organizations table
    create_table_safely('site_organizations',
    [
        sa.Column('id', sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column('organization_id', sa.String(16), nullable=False),
        sa.Column('name', sa.String(255), nullable=False),
        sa.Column('organization_type', organization_type, nullable=False),
        sa.Column('description', sa.Text(), nullable=True),
        sa.Column('website_url', sa.String(512), nullable=True),
        sa.Column('logo_url', sa.String(512), nullable=True),
        sa.Column('founded_year', sa.Integer(), nullable=True),
        sa.Column('headquarters_address', sa.String(255), nullable=True),
        sa.Column('headquarters_city', sa.String(100), nullable=True),
        sa.Column('headquarters_state', sa.String(100), nullable=True),
        sa.Column('headquarters_country', sa.String(100), nullable=True),
        sa.Column('phone', sa.String(50), nullable=True),
        sa.Column('email', sa.String(255), nullable=True),
        sa.Column('social_links', postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column('created_at'          , sa.DateTime(timezone=True)    , server_default=sa.text('now()'), nullable=False),
        sa.Column('created_by'          , sa.BigInteger()               , nullable=True),
        sa.Column('updated_at'          , sa.DateTime(timezone=True)    , server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_by'          , sa.BigInteger()               , nullable=True),
    ],
    [
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('organization_id', name='uq_organization_id'),
        sa.Index('ix_site_organizations_organization_type', 'organization_type'),
    ],
        schema='sites'
    )

    # Create sites table
    create_table_safely('sites',
    [
        sa.Column('id', sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column('kitsa_id', sa.String(16), nullable=False),
        sa.Column('profile_id', sa.String(255), nullable=False),
        sa.Column('website_url', sa.String(512), nullable=True),
        sa.Column('phone', sa.String(50), nullable=True),
        sa.Column('email', sa.String(255), nullable=True),
        sa.Column('organization_type', organization_type, nullable=True),
        sa.Column('organization_id', sa.BigInteger(), nullable=True),
        sa.Column('created_at'          , sa.DateTime(timezone=True)    , server_default=sa.text('now()'), nullable=False),
        sa.Column('created_by'          , sa.BigInteger()               , nullable=True),
        sa.Column('updated_at'          , sa.DateTime(timezone=True)    , server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_by'          , sa.BigInteger()               , nullable=True),
    ],
    [
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('profile_id', name='uq_sites_profile_id'),
        sa.UniqueConstraint('kitsa_id', name='uq_sites_kitsa_id'),
        sa.ForeignKeyConstraint(['organization_id'], ['sites.site_organizations.id']),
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
        sa.Column('address', sa.String(255), nullable=True),
        sa.Column('address2', sa.String(255), nullable=True),
        sa.Column('city', sa.String(100), nullable=True),
        sa.Column('state', sa.String(100), nullable=True),
        sa.Column('zip', sa.String(20), nullable=True),
        sa.Column('country', sa.String(100), nullable=True),
        sa.Column('latitude', sa.Numeric(10, 6), nullable=True),
        sa.Column('longitude', sa.Numeric(10, 6), nullable=True),
        sa.Column('is_primary', sa.Boolean(), default=False),
        sa.Column('phone', sa.String(50), nullable=True),
        sa.Column('email', sa.String(255), nullable=True),
        sa.Column('hours_of_operation', postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column('created_at'          , sa.DateTime(timezone=True)    , server_default=sa.text('now()'), nullable=False),
        sa.Column('created_by'          , sa.BigInteger()               , nullable=True),
        sa.Column('updated_at'          , sa.DateTime(timezone=True)    , server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_by'          , sa.BigInteger()               , nullable=True),
    ],
    [
        sa.PrimaryKeyConstraint('id'),
        sa.ForeignKeyConstraint(['site_id'], ['sites.sites.id']),
        sa.UniqueConstraint('site_id', 'is_primary', name='uq_site_primary_location', deferrable=True, initially='DEFERRED'),
        sa.Index('ix_site_locations_site_id', 'site_id'),
    ],
        schema='sites'
    )

    # Create ctgov_site_mappings table
    create_table_safely('ctgov_site_mappings',
    [
        sa.Column('id', sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column('site_id', sa.BigInteger(), nullable=False),
        sa.Column('ctgov_facility_id', sa.Integer(), nullable=False),
        sa.Column('confidence_score', sa.Numeric(5, 2), default=100.0),
        sa.Column('created_at'          , sa.DateTime(timezone=True)    , server_default=sa.text('now()'), nullable=False),
        sa.Column('created_by'          , sa.BigInteger()               , nullable=True),
        sa.Column('updated_at'          , sa.DateTime(timezone=True)    , server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_by'          , sa.BigInteger()               , nullable=True),
    ],
    [
        sa.PrimaryKeyConstraint('id'),
        sa.ForeignKeyConstraint(['site_id'], ['sites.sites.id']),
        sa.UniqueConstraint('site_id', 'ctgov_facility_id', name='uq_ctgov_site_mapping'),
        sa.UniqueConstraint('ctgov_facility_id', name='uq_ctgov_site_mapping_ctgov_facility_id'),
        sa.Index('ix_ctgov_site_mappings_site_id', 'site_id'),
        sa.Index('ix_ctgov_site_mappings_ctgov_facility_id', 'ctgov_facility_id'),
    ],
        schema='sites'
    )

    # Create site_capabilities table
    create_table_safely('site_capabilities',
    [
        sa.Column('id', sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column('site_id', sa.BigInteger(), nullable=False),
        sa.Column('category', sa.String(100), nullable=False),
        sa.Column('name', sa.String(255), nullable=False),
        sa.Column('description', sa.Text(), nullable=True),
        sa.Column('details', postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column('source', data_source, nullable=False),
        sa.Column('source_reference', sa.String(255), nullable=True),
        sa.Column('created_at'          , sa.DateTime(timezone=True)    , server_default=sa.text('now()'), nullable=False),
        sa.Column('created_by'          , sa.BigInteger()               , nullable=True),
        sa.Column('updated_at'          , sa.DateTime(timezone=True)    , server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_by'          , sa.BigInteger()               , nullable=True),
    ],
    [
        sa.PrimaryKeyConstraint('id'),
        sa.ForeignKeyConstraint(['site_id'], ['sites.sites.id']),
        sa.Index('ix_site_capabilities_site_id', 'site_id'),
        sa.Index('ix_site_capabilities_category', 'category'),
    ],
        schema='sites'
    )

    # Create site_staff_members table
    create_table_safely('site_staff_members',
    [
        sa.Column('id', sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column('site_id', sa.BigInteger(), nullable=False),
        sa.Column('name', sa.String(255), nullable=False),
        sa.Column('title', sa.String(255), nullable=True),
        sa.Column('role', sa.String(100), nullable=True),
        sa.Column('credentials', postgresql.ARRAY(sa.String()), nullable=True),
        sa.Column('specialties', postgresql.ARRAY(sa.String()), nullable=True),
        sa.Column('bio', sa.Text(), nullable=True),
        sa.Column('email', sa.String(255), nullable=True),
        sa.Column('phone', sa.String(50), nullable=True),
        sa.Column('photo_url', sa.String(255), nullable=True),
        sa.Column('social_links', postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column('source', data_source, nullable=False),
        sa.Column('source_reference', sa.String(255), nullable=True),
        sa.Column('created_at'          , sa.DateTime(timezone=True)    , server_default=sa.text('now()'), nullable=False),
        sa.Column('created_by'          , sa.BigInteger()               , nullable=True),
        sa.Column('updated_at'          , sa.DateTime(timezone=True)    , server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_by'          , sa.BigInteger()               , nullable=True),
    ],
    [
        sa.PrimaryKeyConstraint('id'),
        sa.ForeignKeyConstraint(['site_id'], ['sites.sites.id']),
        sa.Index('ix_site_staff_members_site_id', 'site_id'),
        sa.Index('ix_site_staff_members_role', 'role'),
    ],
        schema='sites'
    )

    # Create scrape_job table
    create_table_safely('scrape_job',
    [
        sa.Column('id', sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column('source', sa.String(100), nullable=False),
        sa.Column('started_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('completed_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('status', sa.String(50), default="in_progress"),
        sa.Column('total_sites', sa.Integer(), default=0),
        sa.Column('successful_sites', sa.Integer(), default=0),
        sa.Column('failed_sites', sa.Integer(), default=0),
        sa.Column('error_log', postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column('created_at'          , sa.DateTime(timezone=True)    , server_default=sa.text('now()'), nullable=False),
        sa.Column('created_by'          , sa.BigInteger()               , nullable=True),
        sa.Column('updated_at'          , sa.DateTime(timezone=True)    , server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_by'          , sa.BigInteger()               , nullable=True),
    ],
    [
        sa.PrimaryKeyConstraint('id'),
    ],
        schema='sites'
    )

    # Create site_scraped_data table
    create_table_safely('site_scraped_data',
    [
        sa.Column('id', sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column('site_id', sa.BigInteger(), nullable=False),
        sa.Column('job_id', sa.BigInteger(), nullable=False),
        sa.Column('data_type', sa.String(100), nullable=False),
        sa.Column('data', postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column('url_source', sa.String(255), nullable=True),
        sa.Column('scraped_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('confidence_score', sa.Numeric(5, 2), nullable=True),
        sa.Column('is_processed', sa.Boolean(), default=False),
        sa.Column('processed_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('created_at'          , sa.DateTime(timezone=True)    , server_default=sa.text('now()'), nullable=False),
        sa.Column('created_by'          , sa.BigInteger()               , nullable=True),
        sa.Column('updated_at'          , sa.DateTime(timezone=True)    , server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_by'          , sa.BigInteger()               , nullable=True),
    ],
    [
        sa.PrimaryKeyConstraint('id'),
        sa.ForeignKeyConstraint(['site_id'], ['sites.sites.id']),
        sa.ForeignKeyConstraint(['job_id'], ['sites.scrape_job.id']),
        sa.Index('ix_site_scraped_data_site_id', 'site_id'),
        sa.Index('ix_site_scraped_data_data_type', 'data_type'),
    ],
        schema='sites'
    )

    # Create site_media table
    create_table_safely('site_media',
    [
        sa.Column('id', sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column('site_id', sa.BigInteger(), nullable=False),
        sa.Column('media_type', media_type, nullable=False),
        sa.Column('title', sa.String(255), nullable=True),
        sa.Column('description', sa.Text(), nullable=True),
        sa.Column('url', sa.String(512), nullable=False),
        sa.Column('thumbnail_url', sa.String(512), nullable=True),
        sa.Column('source', data_source, nullable=False),
        sa.Column('source_reference', sa.String(255), nullable=True),
        sa.Column('file_metadata', postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column('created_at'          , sa.DateTime(timezone=True)    , server_default=sa.text('now()'), nullable=False),
        sa.Column('created_by'          , sa.BigInteger()               , nullable=True),
        sa.Column('updated_at'          , sa.DateTime(timezone=True)    , server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_by'          , sa.BigInteger()               , nullable=True),
    ],
    [
        sa.PrimaryKeyConstraint('id'),
        sa.ForeignKeyConstraint(['site_id'], ['sites.sites.id']),
        sa.Index('ix_site_media_site_id', 'site_id'),
        sa.Index('ix_site_media_media_type', 'media_type'),
    ],
        schema='sites'
    )

    # Create site_therapeutic_areas table
    create_table_safely('site_therapeutic_areas',
    [
        sa.Column('id', sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column('site_id', sa.BigInteger(), nullable=False),
        sa.Column('therapeutic_area_id', sa.BigInteger(), nullable=False),
        sa.Column('expertise_level', sa.String(50), nullable=True),
        sa.Column('years_experience', sa.Integer(), nullable=True),
        sa.Column('trial_count', sa.Integer(), nullable=True),
        sa.Column('source', data_source, nullable=False),
        sa.Column('source_reference', sa.String(255), nullable=True),
        sa.Column('created_at'          , sa.DateTime(timezone=True)    , server_default=sa.text('now()'), nullable=False),
        sa.Column('created_by'          , sa.BigInteger()               , nullable=True),
        sa.Column('updated_at'          , sa.DateTime(timezone=True)    , server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_by'          , sa.BigInteger()               , nullable=True),
    ],
    [
        sa.PrimaryKeyConstraint('id'),
        sa.ForeignKeyConstraint(['site_id'], ['sites.sites.id']),
        sa.ForeignKeyConstraint(['therapeutic_area_id'], ['sites.therapeutic_areas.id']),
        sa.UniqueConstraint('site_id', 'therapeutic_area_id', name='uq_site_therapeutic_area'),
        sa.Index('ix_site_therapeutic_areas_site_id', 'site_id'),
    ],
        schema='sites'
    )

    # Create site_operational_info table
    create_table_safely('site_operational_info',
    [
        sa.Column('id', sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column('site_id', sa.BigInteger(), nullable=False),
        sa.Column('status', site_status, nullable=False, server_default='pending_verification'),
        sa.Column('status_reason', sa.Text(), nullable=True),
        sa.Column('status_changed_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('staff_count', sa.Integer(), nullable=True),
        sa.Column('max_concurrent_trials', sa.Integer(), nullable=True),
        sa.Column('current_trial_count', sa.Integer(), nullable=True),
        sa.Column('available_capacity', sa.Integer(), nullable=True),
        sa.Column('total_beds', sa.Integer(), nullable=True),
        sa.Column('total_exam_rooms', sa.Integer(), nullable=True),
        sa.Column('square_footage', sa.Integer(), nullable=True),
        sa.Column('has_pharmacy', sa.Boolean(), nullable=True),
        sa.Column('has_lab', sa.Boolean(), nullable=True),
        sa.Column('has_imaging', sa.Boolean(), nullable=True),
        sa.Column('created_at'          , sa.DateTime(timezone=True)    , server_default=sa.text('now()'), nullable=False),
        sa.Column('created_by'          , sa.BigInteger()               , nullable=True),
        sa.Column('updated_at'          , sa.DateTime(timezone=True)    , server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_by'          , sa.BigInteger()               , nullable=True),
    ],
    [
        sa.PrimaryKeyConstraint('id'),
        sa.ForeignKeyConstraint(['site_id'], ['sites.sites.id']),
        sa.UniqueConstraint('site_id', name='uq_site_operational_info'),
        sa.Index('ix_site_operational_info_site_id', 'site_id'),
    ],
        schema='sites'
    )

    # Create site_relationships table
    create_table_safely('site_relationships',
    [
        sa.Column('id', sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column('source_site_id', sa.BigInteger(), nullable=False),
        sa.Column('target_site_id', sa.BigInteger(), nullable=False),
        sa.Column('relationship_type', site_relationship_type, nullable=False),
        sa.Column('description', sa.Text(), nullable=True),
        sa.Column('start_date', sa.DateTime(timezone=True), nullable=True),
        sa.Column('end_date', sa.DateTime(timezone=True), nullable=True),
        sa.Column('created_at'          , sa.DateTime(timezone=True)    , server_default=sa.text('now()'), nullable=False),
        sa.Column('created_by'          , sa.BigInteger()               , nullable=True),
        sa.Column('updated_at'          , sa.DateTime(timezone=True)    , server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_by'          , sa.BigInteger()               , nullable=True),
    ],
    [
        sa.PrimaryKeyConstraint('id'),
        sa.ForeignKeyConstraint(['source_site_id'], ['sites.sites.id']),
        sa.ForeignKeyConstraint(['target_site_id'], ['sites.sites.id']),
        sa.UniqueConstraint('source_site_id', 'target_site_id', 'relationship_type', name='uq_site_relationship'),
        sa.Index('ix_site_relationships_source_site_id', 'source_site_id'),
        sa.Index('ix_site_relationships_target_site_id', 'target_site_id'),
    ],
        schema='sites'
    )

    # Create site_organization_management table
    create_table_safely('site_organization_management',
    [
        sa.Column('id', sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column('site_id', sa.BigInteger(), nullable=False),
        sa.Column('organization_id', sa.BigInteger(), nullable=False),
        sa.Column('relationship_type', site_relationship_type, nullable=False, server_default='smo_managed'),
        sa.Column('management_level', sa.String(50), nullable=True),
        sa.Column('start_date', sa.DateTime(timezone=True), nullable=True),
        sa.Column('created_at'          , sa.DateTime(timezone=True)    , server_default=sa.text('now()'), nullable=False),
        sa.Column('created_by'          , sa.BigInteger()               , nullable=True),
        sa.Column('updated_at'          , sa.DateTime(timezone=True)    , server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_by'          , sa.BigInteger()               , nullable=True),
    ],
    [
        sa.PrimaryKeyConstraint('id'),
        sa.ForeignKeyConstraint(['site_id'], ['sites.sites.id']),
        sa.ForeignKeyConstraint(['organization_id'], ['sites.site_organizations.id']),
        sa.UniqueConstraint('site_id', 'organization_id', name='uq_site_organization'),
        sa.Index('ix_site_organization_management_site_id', 'site_id'),
        sa.Index('ix_site_organization_management_organization_id', 'organization_id'),
    ],
        schema='sites'
    )


def downgrade() -> None:
    # Drop tables in reverse order
    op.drop_table('site_organization_management', schema='sites')
    op.drop_table('site_relationships', schema='sites')
    op.drop_table('site_operational_info', schema='sites')
    op.drop_table('site_therapeutic_areas', schema='sites')
    op.drop_table('site_media', schema='sites')
    op.drop_table('site_scraped_data', schema='sites')
    op.drop_table('scrape_job', schema='sites')
    op.drop_table('site_staff_members', schema='sites')
    op.drop_table('site_capabilities', schema='sites')
    op.drop_table('ctgov_site_mappings', schema='sites')
    op.drop_table('site_locations', schema='sites')
    op.drop_table('sites', schema='sites')
    op.drop_table('site_organizations', schema='sites')
    op.drop_table('therapeutic_areas', schema='sites')
    
    # Drop enum types
    op.execute('DROP TYPE IF EXISTS sites.siterelationshiptype')
    op.execute('DROP TYPE IF EXISTS sites.sitestatus')
    op.execute('DROP TYPE IF EXISTS sites.mediatype')
    op.execute('DROP TYPE IF EXISTS sites.datasource')
    op.execute('DROP TYPE IF EXISTS sites.organizationtype')
    
    # Drop schema if needed
    # op.execute('DROP SCHEMA IF EXISTS sites')