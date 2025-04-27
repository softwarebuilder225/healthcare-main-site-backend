""" Schema and Enums

Revision ID: 50ff38718df8
Revises: 61c1461fdee7
Create Date: 2025-04-27 02:10:41.869089

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '50ff38718df8'
down_revision: Union[str, None] = '61c1461fdee7'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:

    op.execute('CREATE SCHEMA IF NOT EXISTS users')
    op.execute('CREATE SCHEMA IF NOT EXISTS sites')

    # -----------------
    # User ENUMS 
    # -----------------

    org_type = sa.Enum('sponsor', 'site', 'cro', 'smo', 'provider', 'kitsa', name='orgtype',  schema='users' )
    org_type.create(op.get_bind())

    organization_role_type = sa.Enum('admin', 'member', 'viewer', name='organizationroletype', schema='users')
    organization_role_type.create(op.get_bind())

    # -----------------
    # Site ENUMS
    # -----------------
    organization_type = sa.Enum('site', 'smo', 'cro', 'network', 'hospital', 'academic', 'other', name='organizationtype', schema='sites')
    organization_type.create(op.get_bind())
    
    data_source = sa.Enum('site_submitted', 'sponsor_requested', 'scraped', 'imported', 'manual', 'calculated', name='datasource', schema='sites')
    data_source.create(op.get_bind())
    
    media_type = sa.Enum('photo', 'document', 'video', 'logo', 'other', name='mediatype', schema='sites')
    media_type.create(op.get_bind())
    
    site_status = sa.Enum('active', 'inactive', 'suspended', 'pending_verification', 'closed', name='sitestatus', schema='sites')
    site_status.create(op.get_bind())
    
    site_relationship_type = sa.Enum('parent', 'subsidiary', 'affiliate', 'network_member', 'partnership', 'smo_managed', 'smo_entity', name='siterelationshiptype', schema='sites')
    site_relationship_type.create(op.get_bind())

    # -----------------
    # Site Form ENUMS
    # -----------------

    form_status = sa.Enum('draft', 'submitted', 'approved', 'rejected', 'archived', 'under_review', 'verified', 'requires_update', name='formstatus', schema='sites')
    form_status.create(op.get_bind())

    
    form_field_type = sa.Enum('text', 'textarea', 'number', 'select', 'multiselect', 'checkbox', 'radio', 'date', 'time', 'datetime', 'email', 
                              'phone', 'url', 'file', 'image', 'signature', 'address', 'boolean', name='formfieldtype', schema='sites')
    form_field_type.create(op.get_bind())

    # -----------------
    # Site Metric ENUMS
    # -----------------

    metric_value_type = sa.Enum('numeric', 'boolean', 'rating', 'text', 'list', 'json', 'date',name='metricvaluetype', schema='sites')
    metric_value_type.create(op.get_bind())

    metric_category = sa.Enum('performance', 'operational', 'quality', 'compliance', 'financial', 'other', name='metriccategory', schema='sites')
    metric_category.create(op.get_bind())


def downgrade() -> None:

    op.execute('DROP TYPE IF EXISTS sites.metriccategory')
    op.execute('DROP TYPE IF EXISTS sites.metricvaluetype')

    op.execute('DROP TYPE IF EXISTS sites.formfieldtype')
    op.execute('DROP TYPE IF EXISTS sites.formstatus')

    op.execute('DROP TYPE IF EXISTS sites.siterelationshiptype')
    op.execute('DROP TYPE IF EXISTS sites.sitestatus')
    op.execute('DROP TYPE IF EXISTS sites.mediatype')
    op.execute('DROP TYPE IF EXISTS sites.datasource')
    op.execute('DROP TYPE IF EXISTS sites.organizationtype')

    op.execute('DROP TYPE IF EXISTS users.orgtype')
    op.execute('DROP TYPE IF EXISTS users.organizationroletype')
