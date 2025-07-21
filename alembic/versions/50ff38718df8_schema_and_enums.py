""" Schema and Enums

Revision ID: 50ff38718df8
Revises: 61c1461fdee7
Create Date: 2025-04-27 02:10:41.869089

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from common.utils.utils_alembic import create_enum_if_not_exists


# revision identifiers, used by Alembic.
revision: str = '50ff38718df8'
down_revision: Union[str, None] = '61c1461fdee7'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:

    op.execute('CREATE SCHEMA IF NOT EXISTS sites')
    op.execute("CREATE SCHEMA IF NOT EXISTS map_layers")


    # -----------------
    # User ENUMS 
    # -----------------

    create_enum_if_not_exists('orgtype', ['sponsor', 'site', 'cro', 'smo', 'provider', 'kitsa'], schema='users')

    create_enum_if_not_exists('organizationroletype', ['admin', 'member', 'viewer'], schema='users')

    # -----------------
    # Site ENUMS
    # -----------------
    create_enum_if_not_exists('organizationtype', ['site', 'smo', 'cro', 'network', 'hospital', 'academic', 'other'], schema='sites')
    
    create_enum_if_not_exists('datasource', ['site_submitted', 'sponsor_requested', 'scraped', 'imported', 'manual', 'calculated'], schema='sites')

    create_enum_if_not_exists('mediatype', ['photo', 'document', 'video', 'logo', 'other'], schema='sites')

    create_enum_if_not_exists('sitestatus', ['active', 'inactive', 'suspended', 'pending_verification', 'closed'], schema='sites')
    
    create_enum_if_not_exists('siterelationshiptype', ['parent', 'subsidiary', 'affiliate', 'network_member', 'partnership', 'smo_managed', 'smo_entity'], schema='sites')

    # -----------------
    # Site Form ENUMS
    # -----------------

    create_enum_if_not_exists('formstatus', ['draft', 'submitted', 'approved', 'rejected', 'archived', 'under_review', 'verified', 'requires_update'], schema='sites')

    create_enum_if_not_exists('formfieldtype', ['text', 'textarea', 'number', 'select', 'multiselect', 'checkbox', 'radio', 'date', 'time', 
                              'datetime', 'email', 'phone', 'url', 'file', 'image', 'signature', 'address', 'boolean'], schema='sites')

    # -----------------
    # Site Metric ENUMS
    # -----------------

    create_enum_if_not_exists('metricvaluetype', ['numeric', 'boolean', 'rating', 'text', 'list', 'json', 'date'], schema='sites')

    create_enum_if_not_exists('metriccategory', ['performance', 'operational', 'quality', 'compliance', 'financial', 'other'], schema='sites')

    # -----------------
    # Curation ENUMS
    # -----------------

    create_enum_if_not_exists('curationstatus', [ 'CREATED', 'DELETED', 'MERGED', 'UPDATED'], schema='kitsa')

    create_enum_if_not_exists('curationverificationstatus', ['PENDING', 'APPROVED', 'REJECTED'], schema='kitsa')

    # -----------------
    # Pipeline ENUMS
    # -----------------

    create_enum_if_not_exists('pipelinerunstatus', ['initiated', 'queued', 'running', 'completed', 'failed', 'cancelled', 'timeout'], schema='kitsa')

    create_enum_if_not_exists('pipelinestagestatus', ['pending', 'queued', 'running', 'completed', 'failed', 'skipped', 'cancelled', 'timeout'], schema='kitsa')

    create_enum_if_not_exists('recurringscheduletype', ['interval', 'cron', 'daily', 'weekly', 'monthly', 'manual'], schema='kitsa')

    create_enum_if_not_exists('recurringrunstatus', ['active', 'paused', 'disabled', 'expired'], schema='kitsa')


def downgrade() -> None:

    op.execute('DROP TYPE IF EXISTS kitsa.recurringrunstatus')
    op.execute('DROP TYPE IF EXISTS kitsa.recurringscheduletype')
    op.execute('DROP TYPE IF EXISTS kitsa.pipelinestagestatus')
    op.execute('DROP TYPE IF EXISTS kitsa.pipelinerunstatus')

    op.execute('DROP TYPE IF EXISTS kitsa.curationstatus')
    op.execute('DROP TYPE IF EXISTS kitsa.curationverificationstatus')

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
