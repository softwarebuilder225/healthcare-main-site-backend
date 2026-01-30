"""smart_match_indexes

Revision ID: a77d4ee746cb
Revises: 57574e5a2b9b
Create Date: 2025-10-29 21:44:42.702504

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy import text
from common.utils.utils_alembic import (create_index_if_not_exists, get_unique_constraints_and_indexes, create_indexes_for_unique_constraints, 
                                        create_postgis_location_index, create_lower_index_if_not_exists, create_postgis_index_if_not_exists)


# revision identifiers, used by Alembic.
revision: str = 'a77d4ee746cb'
down_revision: Union[str, None] = '57574e5a2b9b'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    list_uq_idx = get_unique_constraints_and_indexes()

    # -------------------------------------------------
    # Indexes for Kitsa Schema - Smart Match Tables
    # -------------------------------------------------    
    
    create_indexes_for_unique_constraints(list_uq_idx, 'kitsa_smart_match'                          , 'smart_match')
    create_indexes_for_unique_constraints(list_uq_idx, 'kitsa_smart_match_details'                  , 'smart_match')
    create_indexes_for_unique_constraints(list_uq_idx, 'kitsa_smart_match_relevant_info'            , 'smart_match')
    create_indexes_for_unique_constraints(list_uq_idx, 'kitsa_smart_match_facility'                 , 'smart_match')
    create_indexes_for_unique_constraints(list_uq_idx, 'kitsa_smart_match_llm_results'              , 'smart_match')
    create_indexes_for_unique_constraints(list_uq_idx, 'kitsa_smart_match_interim_local_code'       , 'smart_match')
    create_indexes_for_unique_constraints(list_uq_idx, 'kitsa_smart_match_interim_global_code'      , 'smart_match')
    create_indexes_for_unique_constraints(list_uq_idx, 'kitsa_smart_match_trial_volunteer_details'  , 'smart_match')
    create_indexes_for_unique_constraints(list_uq_idx, 'my_pre_screening'                           , 'smart_match')
    create_indexes_for_unique_constraints(list_uq_idx, 'my_pre_screening_trial_info'                , 'smart_match')

    create_index_if_not_exists(
        'idx_smart_match_filtering', 'kitsa_smart_match',
        columns=[
            'org_id', 'trial_id', 'run_basic_smart_match', 'smart_match_basic_exclusion_met',
            'smart_match_interim_exclusion_met', 'run_relevant_info'
        ],
        schema='smart_match')


def downgrade() -> None:
    """Downgrade schema."""
    pass
