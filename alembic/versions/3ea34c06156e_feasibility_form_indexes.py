"""Feasibility form indexes

Revision ID: 3ea34c06156e
Revises: 64f5934ab9ef
Create Date: 2026-01-21

"""
from typing import Sequence, Union

from alembic import op

from common.utils.utils_alembic import (
    create_index_if_not_exists,
    get_unique_constraints_and_indexes,
    create_indexes_for_unique_constraints,
)


# revision identifiers, used by Alembic.
revision: str = '3ea34c06156e'
down_revision: Union[str, None] = '64f5934ab9ef'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    list_uq_idx = get_unique_constraints_and_indexes()

    # --------------------------------------------
    # Indexes for Site Selection Schema - Feasibility Forms
    # --------------------------------------------

    # feasibility_form_question_bank
    create_indexes_for_unique_constraints(list_uq_idx, 'feasibility_form_question_bank', 'site_selection')
    create_index_if_not_exists('idx_site_selection_feasibility_form_question_bank_is_active', 'feasibility_form_question_bank', ['is_active'], 'site_selection')
    create_index_if_not_exists('idx_site_selection_feasibility_form_question_bank_category', 'feasibility_form_question_bank', ['category'], 'site_selection')
    create_index_if_not_exists('idx_site_selection_feasibility_form_question_bank_question_type', 'feasibility_form_question_bank', ['question_type'], 'site_selection')

    # GIN index for tags array
    op.execute("""
        CREATE INDEX IF NOT EXISTS idx_site_selection_feasibility_form_question_bank_tags_gin
        ON site_selection.feasibility_form_question_bank USING GIN (tags)
    """)

    # feasibility_form_org
    create_indexes_for_unique_constraints(list_uq_idx, 'feasibility_form_org', 'site_selection')
    create_index_if_not_exists('idx_site_selection_feasibility_form_org_org_id', 'feasibility_form_org', ['org_id'], 'site_selection')
    create_index_if_not_exists('idx_site_selection_feasibility_form_org_site_selection_id', 'feasibility_form_org', ['site_selection_id'], 'site_selection')
    create_index_if_not_exists('idx_site_selection_feasibility_form_org_status', 'feasibility_form_org', ['status'], 'site_selection')

    op.execute("""
        CREATE INDEX IF NOT EXISTS idx_site_selection_feasibility_form_org_tags_gin
        ON site_selection.feasibility_form_org USING GIN (tags)
    """)

    # feasibility_forms_sent
    create_indexes_for_unique_constraints(list_uq_idx, 'feasibility_forms_sent', 'site_selection')
    create_index_if_not_exists('idx_site_selection_feasibility_forms_sent_form_uq_id', 'feasibility_forms_sent', ['form_uq_id'], 'site_selection')
    create_index_if_not_exists('idx_site_selection_feasibility_forms_sent_site_selection_id', 'feasibility_forms_sent', ['site_selection_id'], 'site_selection')
    create_index_if_not_exists('idx_site_selection_feasibility_forms_sent_sender_org_id', 'feasibility_forms_sent', ['sender_org_id'], 'site_selection')
    create_index_if_not_exists('idx_site_selection_feasibility_forms_sent_response_org_id', 'feasibility_forms_sent', ['response_org_id'], 'site_selection')
    create_index_if_not_exists('idx_site_selection_feasibility_forms_sent_status', 'feasibility_forms_sent', ['status'], 'site_selection')

    # Common lookup patterns
    create_index_if_not_exists('idx_site_selection_feasibility_forms_sent_sender_status', 'feasibility_forms_sent', ['sender_org_id', 'status'], 'site_selection')
    create_index_if_not_exists('idx_site_selection_feasibility_forms_sent_response_status', 'feasibility_forms_sent', ['response_org_id', 'status'], 'site_selection')

    op.execute("""
        CREATE INDEX IF NOT EXISTS idx_site_selection_feasibility_forms_sent_tags_gin
        ON site_selection.feasibility_forms_sent USING GIN (tags)
    """)

    # feasibility_form_responses
    create_indexes_for_unique_constraints(list_uq_idx, 'feasibility_form_responses', 'site_selection')
    create_index_if_not_exists('idx_site_selection_feasibility_form_responses_form_uq_id', 'feasibility_form_responses', ['form_uq_id'], 'site_selection')
    create_index_if_not_exists('idx_site_selection_feasibility_form_responses_question_id', 'feasibility_form_responses', ['question_id'], 'site_selection')
    create_index_if_not_exists('idx_site_selection_feasibility_form_responses_site_selection_id', 'feasibility_form_responses', ['site_selection_id'], 'site_selection')
    create_index_if_not_exists('idx_site_selection_feasibility_form_responses_sender_org_id', 'feasibility_form_responses', ['sender_org_id'], 'site_selection')
    create_index_if_not_exists('idx_site_selection_feasibility_form_responses_response_org_id', 'feasibility_form_responses', ['response_org_id'], 'site_selection')
    create_index_if_not_exists('idx_site_selection_feasibility_form_responses_responded_by', 'feasibility_form_responses', ['responded_by'], 'site_selection')

    create_index_if_not_exists(
        'idx_site_selection_feasibility_form_responses_form_response_org',
        'feasibility_form_responses',
        ['form_uq_id', 'response_org_id'],
        'site_selection',
    )


def downgrade() -> None:
    # Index downgrade is intentionally a no-op (consistent with existing index migrations).
    pass
