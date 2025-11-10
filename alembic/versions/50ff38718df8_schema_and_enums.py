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
                              'datetime', 'email', 'phone', 'url', 'file', 'image', 'signature', 'address', 'boolean', 'json'], schema='sites')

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
    # Protocol ENUMS
    # -----------------

    create_enum_if_not_exists('conversationstatus', ['active', 'draft_ready', 'pending_approval', 'approved', 'rejected'], schema='kitsa')

    create_enum_if_not_exists('sectiontype', ['objectives_endpoints', 'study_design', 'eligibility_criteria', 'study_intervention', 'schedule_activities', 'statistical_considerations',
                                              'knowledge_base', 'general', 'benchmarking', 'delta', 'regulatory', 'medical_writing'], schema='kitsa')

    create_enum_if_not_exists('sectionstatus', ['not_started', 'in_progress', 'draft', 'ai_generated', 'in_review', 'revision_requested', 'approved', 'locked'], schema='kitsa')

    create_enum_if_not_exists('knowledgebasescope', ['global', 'section', 'study', 'therapeutic_area'], schema='kitsa')

    create_enum_if_not_exists('contentversionstatus', ['draft', 'under_review', 'approved', 'published', 'archived', 'deprecated'], schema='kitsa')

    create_enum_if_not_exists('approvalaction', ['approve', 'reject', 'request_changes', 'escalate'], schema='kitsa')

    create_enum_if_not_exists('workflowaction', ['submit_for_review', 'approve', 'reject', 'request_revision', 'publish', 'archive'], schema='kitsa')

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
    create_enum_if_not_exists('parametertype', ['text', 'number', 'select'], schema='pipelines')
    
    # -----------------
    # Smart Match ENUMS
    # -----------------

    create_enum_if_not_exists('prescreeningstatus', ['draft', 'in_progress', 'in_review', 'approved', 'finalized', 'archived'], schema='smart_match')

    # ------------------
    # MyTrials ENUMs
    # ------------------
    create_enum_if_not_exists('mytrialsstatus', ['draft', 'in_progress', 'in_review', 'approved', 'finalized', 'archived'], schema='my_trials')

def downgrade() -> None:
    
    # MyTrials enums
    op.execute('DROP TYPE IF EXISTS my_trials.mytrialsstatus')

    # pipeline enums
    op.execute("DROP TYPE IF EXISTS pipelines.pipelinestagestatus")
    op.execute("DROP TYPE IF EXISTS pipelines.pipelinerunstatus")
    op.execute("DROP TYPE IF EXISTS pipelines.recurringrunstatus")
    op.execute("DROP TYPE IF EXISTS pipelines.recurringscheduletype")
    op.execute("DROP TYPE IF EXISTS pipelines.parametertype")

    # MLops enums
    op.execute('DROP TYPE IF EXISTS kitsa.modeltype')
    op.execute('DROP TYPE IF EXISTS kitsa.purposetype')

    # Protocol enums
    op.execute('DROP TYPE IF EXISTS kitsa.workflowaction')
    op.execute('DROP TYPE IF EXISTS kitsa.approvalaction')
    op.execute('DROP TYPE IF EXISTS kitsa.contentversionstatus')
    op.execute('DROP TYPE IF EXISTS kitsa.knowledgebasescope')
    op.execute('DROP TYPE IF EXISTS kitsa.knowledgebasetype')
    op.execute('DROP TYPE IF EXISTS kitsa.allocationmethod')
    op.execute('DROP TYPE IF EXISTS kitsa.sectionstatus')
    op.execute('DROP TYPE IF EXISTS kitsa.sectiontype')
    op.execute('DROP TYPE IF EXISTS kitsa.conversationstatus')

    # Pipeline enums
    op.execute('DROP TYPE IF EXISTS kitsa.parametertype')
    op.execute('DROP TYPE IF EXISTS kitsa.recurringrunstatus')
    op.execute('DROP TYPE IF EXISTS kitsa.recurringscheduletype')
    op.execute('DROP TYPE IF EXISTS kitsa.pipelinestagestatus')
    op.execute('DROP TYPE IF EXISTS kitsa.pipelinerunstatus')

    # Curation enums
    op.execute('DROP TYPE IF EXISTS kitsa.sitecurationteamrole')
    op.execute('DROP TYPE IF EXISTS kitsa.curationstatus')
    op.execute('DROP TYPE IF EXISTS kitsa.curationverificationstatus')

    # Manage enums
    op.execute('DROP TYPE IF EXISTS sites.requestsitestatus')

    # Site form enums
    op.execute('DROP TYPE IF EXISTS sites.questiondatatype')
    op.execute('DROP TYPE IF EXISTS sites.questionformfieldtype')

    # Site enums
    op.execute('DROP TYPE IF EXISTS sites.sitestatus')
    op.execute('DROP TYPE IF EXISTS sites.recruitmentstatus')
    op.execute('DROP TYPE IF EXISTS sites.mediatype')
    op.execute('DROP TYPE IF EXISTS sites.organizationtype')

    # User enums
    op.execute('DROP TYPE IF EXISTS users.organizationroletype')
    op.execute('DROP TYPE IF EXISTS users.orgtype')

    # Smart Match enums
    op.execute('DROP TYPE IF EXISTS smart_match.prescreeningstatus')

 