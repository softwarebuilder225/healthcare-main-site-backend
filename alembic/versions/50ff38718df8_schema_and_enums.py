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

    # -----------------
    # User ENUMS 
    # -----------------

    create_enum_if_not_exists('orgtype', ['sponsor', 'site', 'cro', 'smo', 'provider', 'kitsa'], schema='users')

    create_enum_if_not_exists('organizationroletype', ['superadmin', 'admin', 'member', 'viewer'], schema='users')

    create_enum_if_not_exists('mediatype', ['photo', 'document', 'video', 'logo', 'other'], schema='users')

    create_enum_if_not_exists('questionformfieldtype', ['text', 'textarea', 'number', 'select', 'multiselect', 'multiselect_with_other', 'checkbox', 'radio', 'date', 'time', 
                              'datetime', 'email', 'phone', 'url', 'file', 'image', 'signature', 'address', 'boolean', 'json', 'richtext'], schema='users')

    create_enum_if_not_exists('questiondatatype', ['array', 'boolean', 'date', 'datetime', 'time',  'float', 'integer', 'json', 'string'], schema='users')

    # -----------------
    # Site ENUMS
    # -----------------
    create_enum_if_not_exists('organizationtype', ['site', 'smo', 'cro', 'network', 'hospital', 'academic', 'other'], schema='sites')


    create_enum_if_not_exists('mediatype', ['photo', 'document', 'video', 'logo', 'other'], schema='sites')

    create_enum_if_not_exists('sitestatus', ['active', 'inactive', 'suspended', 'pending_verification', 'closed'], schema='sites')

    create_enum_if_not_exists('recruitmentstatus', [
        'TERMINATED', 'WITHDRAWN', 'ENROLLING_BY_INVITATION', 'RECRUITING', 
        'ACTIVE_NOT_RECRUITING', 'SUSPENDED', 'COMPLETED', 'AVAILABLE', 'NOT_YET_RECRUITING'
    ], schema='sites')

    # -----------------
    # Site Form ENUMS
    # -----------------

    create_enum_if_not_exists('questionformfieldtype', ['text', 'textarea', 'number', 'select', 'multiselect', 'multiselect_with_other', 'checkbox', 'radio', 'date', 'time', 
                              'datetime', 'email', 'phone', 'url', 'file', 'image', 'signature', 'address', 'boolean', 'json', 'richtext'], schema='sites')

    create_enum_if_not_exists('questiondatatype', ['array', 'boolean', 'date', 'datetime', 'time',  'float', 'integer', 'json', 'string'], schema='sites')

    # -----------------
    # Manage ENUMS
    # -----------------

    create_enum_if_not_exists('requestsitestatus', ['new_request', 'in_review', 'approved', 'rejected'], schema='sites')

    # -----------------
    # Curation ENUMS
    # -----------------

    create_enum_if_not_exists('curationstatus', ['CREATED', 'DELETED', 'MERGED', 'UPDATED'], schema='kitsa')

    create_enum_if_not_exists('curationverificationstatus', ['PENDING', 'APPROVED', 'REJECTED'], schema='kitsa')

    create_enum_if_not_exists('sitecurationteamrole', ['KITSA_SITE_OWNER', 'CURATION_TEAM_MEMBER'], schema='kitsa')


    # -----------------
    # MLops ENUMS  
    # -----------------

    create_enum_if_not_exists('purposetype', ['finetuning', 'benchmarking'], schema='kitsa')

    create_enum_if_not_exists('modeltype', ['base', 'finetuned'], schema='kitsa')

    # ------------------
    # pipelines ENUMs
    # ------------------
    create_enum_if_not_exists('pipelinerunstatus', ['initiated', 'queued', 'running', 'completed', 'failed', 'cancelled', 'timeout'], schema='pipelines')
    create_enum_if_not_exists('pipelinestagestatus', ['pending', 'queued', 'running', 'completed', 'failed', 'skipped', 'cancelled', 'timeout'], schema='pipelines')
    create_enum_if_not_exists('recurringscheduletype', ['interval', 'cron', 'daily', 'weekly', 'monthly', 'manual'], schema='pipelines')
    create_enum_if_not_exists('recurringrunstatus', ['active', 'paused', 'disabled', 'expired'], schema='pipelines')
    create_enum_if_not_exists('parametertype', ['text', 'number', 'select', 'organization'], schema='pipelines')
    
    # -----------------
    # Smart Match ENUMS
    # -----------------

    create_enum_if_not_exists('prescreeningstatus', ['draft', 'in_progress', 'in_review', 'approved', 'finalized', 'archived'], schema='smart_match')
    create_enum_if_not_exists('smartmatchstatus', ['smart_match_failure', 'evaluation_in_progress', 'patient_qualified', 'patient_disqualified'], schema='smart_match')

    # -----------------
    # Social Media ENUMS
    # -----------------

    create_enum_if_not_exists('entitytype', ['user', 'org'], schema='social')

    create_enum_if_not_exists('posttype', ['general', 'update', 'achievement', 'question', 'poll', 'repost', 
                              'trial_announcement', 'trial_update', 'advertisement', 'highlight', 'publication', 
                              'event', 'kitsa_announcement', 'job_posting', 'other'], schema='social')

    create_enum_if_not_exists('visibilitytype', ['public', 'network', 'organization', 'private'], schema='social')

    create_enum_if_not_exists('commentstatus', ['active', 'edited', 'deleted', 'flagged'], schema='social')

def downgrade() -> None:
    
    # Social Media enums
    op.execute('DROP TYPE IF EXISTS social.commentstatus')
    op.execute('DROP TYPE IF EXISTS social.visibilitytype')
    op.execute('DROP TYPE IF EXISTS social.posttype')
    op.execute('DROP TYPE IF EXISTS social.entitytype')

    # Smart Match enums
    op.execute('DROP TYPE IF EXISTS smart_match.prescreeningstatus')

    # Pipeline enums
    op.execute("DROP TYPE IF EXISTS pipelines.parametertype")
    op.execute("DROP TYPE IF EXISTS pipelines.recurringrunstatus")
    op.execute("DROP TYPE IF EXISTS pipelines.recurringscheduletype")
    op.execute("DROP TYPE IF EXISTS pipelines.pipelinestagestatus")
    op.execute("DROP TYPE IF EXISTS pipelines.pipelinerunstatus")

    # MLops enums
    op.execute('DROP TYPE IF EXISTS kitsa.modeltype')
    op.execute('DROP TYPE IF EXISTS kitsa.purposetype')

    # Curation enums
    op.execute('DROP TYPE IF EXISTS kitsa.sitecurationteamrole')
    op.execute('DROP TYPE IF EXISTS kitsa.curationverificationstatus')
    op.execute('DROP TYPE IF EXISTS kitsa.curationstatus')

    # Manage enums
    op.execute('DROP TYPE IF EXISTS sites.requestsitestatus')

    # Site form enums
    op.execute('DROP TYPE IF EXISTS sites.questiondatatype')
    op.execute('DROP TYPE IF EXISTS sites.questionformfieldtype')

    # Site enums
    op.execute('DROP TYPE IF EXISTS sites.recruitmentstatus')
    op.execute('DROP TYPE IF EXISTS sites.sitestatus')
    op.execute('DROP TYPE IF EXISTS sites.mediatype')
    op.execute('DROP TYPE IF EXISTS sites.organizationtype')

    # User enums
    op.execute('DROP TYPE IF EXISTS users.questiondatatype')
    op.execute('DROP TYPE IF EXISTS users.questionformfieldtype')
    op.execute('DROP TYPE IF EXISTS users.mediatype')
    op.execute('DROP TYPE IF EXISTS users.organizationroletype')
    op.execute('DROP TYPE IF EXISTS users.orgtype')

 