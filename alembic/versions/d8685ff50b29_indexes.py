"""Indexes

Revision ID: d8685ff50b29
Revises: 6328c8d9b523
Create Date: 2025-04-08 12:55:43.975091

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy import text
from common.utils.utils_alembic import create_index_if_not_exists, get_unique_constraints_and_indexes, create_indexes_for_unique_constraints


# revision identifiers, used by Alembic.
revision: str = 'd8685ff50b29'
down_revision: Union[str, None] = '6328c8d9b523'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:

    list_uq_idx = get_unique_constraints_and_indexes()

    # --------------------------------------------
    # Indexes for Users Schema
    # --------------------------------------------

    create_indexes_for_unique_constraints(list_uq_idx, 'users'                  , 'users')
    create_indexes_for_unique_constraints(list_uq_idx, 'accounts'               , 'users')
    create_indexes_for_unique_constraints(list_uq_idx, 'sessions'               , 'users')
    create_indexes_for_unique_constraints(list_uq_idx, 'verification_tokens'    , 'users')
    create_indexes_for_unique_constraints(list_uq_idx, 'oauth_state'            , 'users')

    create_index_if_not_exists('idx_users_oauth_state_expires', 'oauth_state', ['expires'], 'users')


def downgrade() -> None:
    """Downgrade schema."""
    pass
