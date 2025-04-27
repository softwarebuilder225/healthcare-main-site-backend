"""Indexes

Revision ID: d8685ff50b29
Revises: 887bacbb266e
Create Date: 2025-04-08 12:55:43.975091

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy import text
from common.utils.utils_alembic import create_index_if_not_exists, get_unique_constraints_and_indexes, create_indexes_for_unique_constraints


# revision identifiers, used by Alembic.
revision: str = 'd8685ff50b29'
down_revision: Union[str, None] = '887bacbb266e'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:

    list_uq_idx = get_unique_constraints_and_indexes()

    # --------------------------------------------
    # Indexes for Users Schema
    # --------------------------------------------

    create_indexes_for_unique_constraints(list_uq_idx, 'users'                      , 'users')
    create_indexes_for_unique_constraints(list_uq_idx, 'accounts'                   , 'users')
    create_indexes_for_unique_constraints(list_uq_idx, 'sessions'                   , 'users')
    create_indexes_for_unique_constraints(list_uq_idx, 'verification_tokens'        , 'users')
    create_indexes_for_unique_constraints(list_uq_idx, 'oauth_state'                , 'users')

    create_index_if_not_exists('idx_users_oauth_state_expires', 'oauth_state', ['expires'], 'users')

    create_indexes_for_unique_constraints(list_uq_idx, 'user_contact'               , 'users')
    create_indexes_for_unique_constraints(list_uq_idx, 'user_profile'               , 'users')

    create_indexes_for_unique_constraints(list_uq_idx, 'organizations'              , 'users')
    create_indexes_for_unique_constraints(list_uq_idx, 'organization_relationships' , 'users')
    create_indexes_for_unique_constraints(list_uq_idx, 'organization_members'       , 'users')


    # --------------------------------------------
    # Indexes for Sites Schema
    # --------------------------------------------

    create_indexes_for_unique_constraints(list_uq_idx, 'site_organization_management'   ,'sites')
    create_indexes_for_unique_constraints(list_uq_idx, 'site_relationships'             ,'sites')
    create_indexes_for_unique_constraints(list_uq_idx, 'site_operational_info'          ,'sites')
    create_indexes_for_unique_constraints(list_uq_idx, 'site_therapeutic_areas'         ,'sites')
    create_indexes_for_unique_constraints(list_uq_idx, 'site_media'                     ,'sites')
    create_indexes_for_unique_constraints(list_uq_idx, 'site_scraped_data'              ,'sites')
    create_indexes_for_unique_constraints(list_uq_idx, 'scrape_job'                     ,'sites')
    create_indexes_for_unique_constraints(list_uq_idx, 'site_staff_members'             ,'sites')
    create_indexes_for_unique_constraints(list_uq_idx, 'site_capabilities'              ,'sites')
    create_indexes_for_unique_constraints(list_uq_idx, 'ctgov_site_mappings'            ,'sites')
    create_indexes_for_unique_constraints(list_uq_idx, 'site_locations'                 ,'sites')
    create_indexes_for_unique_constraints(list_uq_idx, 'sites'                          ,'sites')
    create_indexes_for_unique_constraints(list_uq_idx, 'site_organizations'             ,'sites')
    create_indexes_for_unique_constraints(list_uq_idx, 'therapeutic_areas'              ,'sites')


def downgrade() -> None:
    """Downgrade schema."""
    pass
