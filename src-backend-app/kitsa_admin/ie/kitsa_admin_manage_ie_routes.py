import re
import json
import uuid
import asyncio
from typing import List, Optional

from fastapi import Cookie, APIRouter, Query, Depends, Path, Form, UploadFile, File, Request, WebSocket, WebSocketDisconnect

from common.db.dependencies     import DBSession
from common.auth.dependencies   import KitsaAdminContext, decode_token
from common.utils.utils_websocket                                import websocket_manager, Message

# Manage IE
from kitsa_admin.ie.dashboard.handler_ie_list                import handler as handler_ie_dashboard, KitsaAdminIEDashboardForm
from kitsa_admin.ie.dashboard.handler_ie_create              import handler as handler_criteria_create, CreateIESourceForm
from kitsa_admin.ie.dashboard.handler_ie_update              import handler as handler_criteria_update, UpdateIESourceForm
from kitsa_admin.ie.dashboard.handler_ie_details             import handler as handler_criteria_details, GetIESourceDetailsForm
from kitsa_admin.ie.dashboard.handler_ie_delete              import handler as handler_criteria_delete, DeleteIESourceForm
from kitsa_admin.ie.dashboard.handler_ie_org_update          import handler as handler_assign_criteria_to_org, UpdateOrganizationsForm

from prescreening.dashboard.handler_prescreening_list     import handler as list_prescreening_handler, GetPrescreeningsForm
from prescreening.dashboard.handler_prescreening_details  import handler as get_prescreening_details_handler, GetPreScreeningDetailsForm
from prescreening.dashboard.handler_prescreening_update   import handler as update_prescreening_handler, UpdatePreScreeningForm
from prescreening.dashboard.handler_prescreening_delete   import handler as delete_prescreening_handler, DeletePreScreeningForm

from kitsa_admin.ie.split.detail.handler_kitsa_admin_ie_split_detail     import handler as handler_ie_split_details, KitsaAdminIESplitDetailForm
from kitsa_admin.ie.split.generate.handler_kitsa_admin_ie_split_generate import handler as handler_ie_split_generate, handler_send_split_ws_message, IESplitGenerateRequestForm
from kitsa_admin.ie.split.edit.handler_kitsa_admin_ie_split_edit         import handler as handler_ie_split_update, CriteriaSplitEditForm

from kitsa_admin.ie.criteria_query_map.detail.handler_kitsa_admin_ie_cqm_detail      import handler as handler_ie_query_map_details, IECQMDetailRequest
from kitsa_admin.ie.criteria_query_map.generate.handler_kitsa_admin_ie_cqm_generate  import handler as handler_ie_query_map_generate, IECQMGenerateRequestForm, handler_send_map_ws_message
from kitsa_admin.ie.criteria_query_map.edit.handler_kitsa_admin_ie_cqm_edit          import handler as handler_ie_query_map_edit, CriteriaQueryMapEditRequest

from kitsa_admin.ie.queries.glob.dashboard.handler_ie_queries_global_dashboard       import handler as handler_ie_global_query_details, IEInterimGlobalQueryDetailsForm
from kitsa_admin.ie.queries.glob.save.handler_ie_queries_global_save                 import handler as handler_ie_global_query_update, IEInterimGlobalQueryUpdateForm


manage_ie_router = APIRouter()


@manage_ie_router.get('/prescreening/list', summary='List and filter prescreenings with pagination')
async def list_prescreenings(
    db: DBSession,
    user_context: KitsaAdminContext,
    request: Request,
    org_id: Optional[int] = Query(None, description="Organization ID filter"),
    status: Optional[List[str]] = Query(default=None, description="Status filter (draft, in_progress, in_review, approved, finalized, archived)"),
    tags: Optional[List[str]] = Query(default=None, description="Tags filter"),
    notes: Optional[str] = Query(None, description="Notes search text (partial match)"),
    trial_name: Optional[str] = Query(None, description="Trial name/title search (partial match)"),
    page: int = Query(0, ge=0, description="Page number (0-based indexing)"),
    limit: int = Query(25, gt=0, le=100, description="Max number of results per page"),
):
    # Handle array notation from query params (status[], tags[])
    query_params = dict(request.query_params)
    
    # Process status with array notation
    if 'status[]' in query_params and not status:
        status_values = request.query_params.getlist('status[]')
        status = status_values if status_values else None
    
    # Process tags with array notation
    if 'tags[]' in query_params and not tags:
        tags_values = request.query_params.getlist('tags[]')
        tags = tags_values if tags_values else None
    
    # Create the form object with the request parameters
    form = GetPrescreeningsForm(
        user_id=user_context["user_id"],
        org_id=org_id,
        status=status,
        tags=tags,
        notes=notes,
        trial_name=trial_name,
        page=page,
        limit=limit,
        is_admin=True,
    )
    
    return await list_prescreening_handler(form, db)


@manage_ie_router.get('/prescreening/{prescreening_id}/details', summary='Get complete prescreening details')
async def get_prescreening_details(
    db: DBSession,
    user_context: KitsaAdminContext,
    prescreening_id: int = Path(..., description="Unique ID to retrieve prescreening details"),
):
    # Create the form object with the request parameters
    form = GetPreScreeningDetailsForm(
        user_id=user_context["user_id"],
        org_id=user_context["active_org_id"],
        prescreening_id=prescreening_id,
        is_admin=True
    )

    return await get_prescreening_details_handler(form, db)


@manage_ie_router.patch('/prescreening/{prescreening_id}/update', summary='Update prescreening status, notes, or tags')
async def update_prescreening(
    db: DBSession,
    user_context: KitsaAdminContext,
    form: UpdatePreScreeningForm,
    prescreening_id: int = Path(..., description="PK"),
):
    form.prescreening_id = prescreening_id
    form.org_id = user_context['active_org_id']
    form.user_id = user_context['user_id']
    form.is_admin = True

    return await update_prescreening_handler(form, db)


@manage_ie_router.post('/prescreening/delete', summary='Delete or archive multiple prescreenings')
async def delete_prescreenings(
    db: DBSession,
    user_context: KitsaAdminContext,
    form: DeletePreScreeningForm,
):
    form.org_id = user_context['active_org_id']
    form.user_id = user_context['user_id']
    form.is_admin = True

    return await delete_prescreening_handler(form, db)


# Manage IE routes
@manage_ie_router.get('/list', summary='List and filter IE with pagination')
async def list_prescreenings(
    db: DBSession,
    user_context: KitsaAdminContext,
    request: Request,
    trial_id: Optional[str] = Query(None, description="Trial ID"),
    version_name: Optional[str] = Query(None, description="Version Name"),
    split_yn: Optional[bool] = Query(None, description="Split yes or not"),
    query_mapped_yn: Optional[bool] = Query(None, description="Query mapped yes or not"),
    tags: Optional[List[str]] = Query(default=None, description="Tags filter"),
    notes: Optional[str] = Query(None, description="Notes search text (partial match)"),
    page: int = Query(0, ge=0, description="Page number (0-based indexing)"),
    limit: int = Query(25, gt=0, le=100, description="Max number of results per page"),
):  
    # Handle array notation from query params (status[], tags[])
    query_params = dict(request.query_params)

    # Process tags with array notation
    if 'tags[]' in query_params and not tags:
        tags_values = request.query_params.getlist('tags[]')
        tags = tags_values if tags_values else None
    
    # Create the form object with the request parameters
    form = KitsaAdminIEDashboardForm(
        trial_id=trial_id,
        version_name=version_name,
        split_yn=split_yn,
        query_mapped_yn=query_mapped_yn,
        tags=tags,
        notes=notes,
        page=page,
        limit=limit,
    )
    
    return await handler_ie_dashboard(form, db)


@manage_ie_router.post('/create', summary='Create a new IESource version')
async def create_ie_source(
    db: DBSession,
    user_context: KitsaAdminContext,
    form: CreateIESourceForm,
):
    """
    Create a new IESource (Inclusion/Exclusion criteria source) version.
    
    This endpoint creates a new version of eligibility criteria for a trial.
    The version_id will be auto-incremented based on existing versions for the trial_id.
    
    **Key Points:**
    - Stores eligibility criteria and basic demographic criteria
    - Does NOT create prescreening records (use prescreening endpoints for that)
    
    **Request Body:**
    ```json
    {
        "trial_id": "NCT00001159",
        "version_id": null,
        "version_name": "Protocol v1.2",
        "trial_display_name": "Drug X Diabetes Study",
        "trial_title": "Phase III Study of Drug X in Type 2 Diabetes",
        "conditions": ["Type 2 Diabetes", "Hyperglycemia"],
        "sponsors": [
            {
                "name": "Pharma Corporation",
                "agency_class": "industry",
                "lead_or_collaborator": "lead"
            }
        ],
        "eligibility_criteria": "Inclusion Criteria:\\n- Age 18-65\\n- Diagnosed with Type 2 Diabetes\\n\\nExclusion Criteria:\\n- Pregnant or nursing",
        "basic_criteria": [
            {
                "criteria_id": 1,
                "criteria_type": "minimum_age",
                "criteria_text": "18"
            },
            {
                "criteria_id": 2,
                "criteria_type": "maximum_age",
                "criteria_text": "65"
            },
            {
                "criteria_id": 3,
                "criteria_type": "gender",
                "criteria_text": "All"
            }
        ],
        "tags": ["diabetes", "phase-3"],
        "notes": "New IE source for Q1 2025"
    }
    ```
    
    **Response:**
    ```json
    {
        "status": "success",
        "message": "IESource created successfully for trial NCT00001159 version 1",
        "data": {
            "ie_source": {
                "id": 456,
                "trial_id": "NCT00001159",
                "version_id": 1,
                "version_name": "Protocol v1.2",
                "gender": "ALL",
                "minimum_age": "18",
                "maximum_age": "65",
                "tags": ["diabetes", "phase-3"],
                "notes": "New IE source for Q1 2025"
            },
            "trial_info": {
                "trial_title": "Phase III Study of Drug X in Type 2 Diabetes",
                "trial_display_name": "Drug X Diabetes Study",
                "conditions": ["Type 2 Diabetes", "Hyperglycemia"],
                "sponsors": [...]
            },
            "operation": "created",
            "version_id": 1
        }
    }
    ```
    
    **Notes:**
    - trial_info (title, conditions, sponsors) is returned for reference but NOT stored in IESource
    - These should be stored separately in prescreening tables if needed
    - version_id will be auto-incremented (1, 2, 3, ...) per trial_id
    """
    
    form.user_id = user_context['user_id']

    return await handler_criteria_create(form, db)


@manage_ie_router.patch('/{trial_id}/update', summary='Update an existing IESource version')
async def update_ie_source(
    db: DBSession,
    user_context: KitsaAdminContext,
    form: UpdateIESourceForm,
    trial_id: int = Path(..., description="PK of IE Source table"),
):
    """
    Update an existing IESource (Inclusion/Exclusion criteria source) version.
    
    This endpoint updates eligibility criteria for a specific trial_id and version_id.
    
    **Key Points:**
    - Uses trial_id (NCT ID) and version_id as natural key
    - version_id MUST be provided in request body
    - Updates the existing IESource record
    - Does NOT create prescreening records
    
    **Request Body:**
    ```json
    {
        "trial_id": 123,
        "version_name": "Protocol v1.3 - Updated",
        "trial_title": "Phase III Study of Drug X in Type 2 Diabetes - Updated",
        "conditions": ["Type 2 Diabetes", "Hyperglycemia", "Obesity"],
        "sponsors": [
            {
                "name": "Pharma Corporation",
                "agency_class": "industry",
                "lead_or_collaborator": "lead"
            }
        ],
        "eligibility_criteria": "Updated eligibility criteria text",
        "basic_criteria": [
            {
                "criteria_id": 1,
                "criteria_type": "minimum_age",
                "criteria_text": "21"
            },
            {
                "criteria_id": 2,
                "criteria_type": "maximum_age",
                "criteria_text": "70"
            },
            {
                "criteria_id": 3,
                "criteria_type": "gender",
                "criteria_text": "All"
            }
        ],
        "tags": ["diabetes", "phase-3", "updated"],
        "notes": "Updated IE source"
    }
    ```
    
    **Response:**
    ```json
    {
        "status": "success",
        "message": "IESource updated successfully for trial NCT00001159 version 1",
        "data": {
            "ie_source": {
                "id": 456,
                "trial_id": "NCT00001159",
                "version_id": 1,
                "version_name": "Protocol v1.3 - Updated",
                "gender": "ALL",
                "minimum_age": "21",
                "maximum_age": "70",
                "tags": ["diabetes", "phase-3", "updated"],
                "notes": "Updated IE source"
            },
            "trial_info": {...},
            "operation": "updated",
            "version_id": 1
        }
    }
    ```
    
    **Error Responses:**
    - 404: IESource not found for the given trial_id and version_id
    """
    form.trial_id = trial_id
    form.user_id = user_context['user_id']

    return await handler_criteria_update(form, db)


@manage_ie_router.get('/{trial_id}/details', summary='Get IESource details by trial_id')
async def get_ie_source_details(
    db: DBSession,
    user_context: KitsaAdminContext,
    trial_id: int = Path(..., description="PK of IE Source table"),
):
    """
    Get complete IESource (Inclusion/Exclusion criteria source) details.
    
    **Path Parameters:**
    - **trial_id**: PK
    
    **Example Request:**
    ```
    GET /manage/ie/1/details
    ```
    
    **Response:**
    ```json
    {
        "status": "success",
        "message": "IESource details retrieved successfully for trial NCT00001159 version 1",
        "data": {
            "id": 456,
            "trial_id": "NCT00001159",
            "version_id": 1,
            "version_name": "Protocol v1.2",
            "eligibility_criteria": "Inclusion Criteria:\\n- Age 18-65\\n...",
            "basic_criteria": [
                {
                    "criteria_id": 1,
                    "criteria_type": "minimum_age",
                    "criteria_text": "18"
                },
                {
                    "criteria_id": 2,
                    "criteria_type": "maximum_age",
                    "criteria_text": "65"
                },
                {
                    "criteria_id": 3,
                    "criteria_type": "gender",
                    "criteria_text": "ALL"
                }
            ],
            "tags": ["diabetes", "phase-3"],
            "notes": "IE source notes",
            "source": null,
            "split_yn": false,
            "query_mapped_yn": false,
            "query_registered_yn": false,
            "query_dnf_yn": false,
            "criteria_final_yn": false,
            "interim_yn": false,
            "status": {},
            "gender": "ALL",
            "minimum_age": "18",
            "maximum_age": "65",
            "healthy_volunteers": null,
            "population": null,
            "gender_description": null,
            "gender_based": null,
            "adult": null,
            "child": null,
            "older_adult": null
        }
    }
    ```
    
    **Use Cases:**
    - Viewing eligibility criteria before creating a prescreening
    - Checking version information
    - Reviewing basic demographic criteria
    - Verifying IE processing status (split_yn, query_mapped_yn, etc.)
    
    **Error Responses:**
    - 404: IESource not found for the given trial_id and version_id
    """
    
    form = GetIESourceDetailsForm(
        user_id=user_context["user_id"],
        trial_id=trial_id,
    )
    
    return await handler_criteria_details(form, db)


@manage_ie_router.patch('/{trial_id}/org', summary='Update organization assignments for an IESource')
async def update_ie_source_organizations(
    db: DBSession,
    user_context: KitsaAdminContext,
    form: UpdateOrganizationsForm,
    trial_id: int = Path(..., description="PK of IE Source table"),
):
    """
    Update organization assignments for an IESource by syncing to the desired state.
    
    This endpoint compares the input org_ids with current assignments and automatically:
    - **Adds** new organizations (creates MyPreScreening records)
    - **Removes** unassigned organizations (archives or deletes based on permanently_delete flag)
    - **Reactivates** archived organizations if they're in the input
    - **Keeps** existing active assignments unchanged

    **Path Parameters:**
    - **trial_id**: Trial PK
    
    **Request Body:**
    ```json
    {
        "org_ids": [881, 882, 883],
        "permanently_delete": false
    }
    ```
    
    **Parameters:**
    - **org_ids**: List of organization IDs that should be assigned (can be empty to remove all)
    - **permanently_delete**: Boolean flag for handling removed organizations
      - `false` (default): Archive prescreenings for orgs not in the list (can be reactivated later)
      - `true`: Permanently delete prescreenings for orgs not in the list (cannot be recovered)
    
    **Process Flow:**
    1. Get current organization assignments for this IESource
    2. Compare with input org_ids to determine:
       - Organizations to add (in input but not in current)
       - Organizations to remove (in current but not in input)
       - Organizations to keep (in both)
    3. Execute changes:
       - Create MyPreScreening + PreScreeningTrialInfo for new organizations
       - Copy IESplit records from existing prescreenings
       - Reactivate archived prescreenings if they're in the input
       - Archive or delete removed organizations based on flag
    
    **Examples:**
    
    **Example 1: Initial Assignment**
    ```
    Current: []
    Input: [881, 882, 883]
    Result: Creates 3 new prescreenings
    ```
    
    **Example 2: Adding Organizations**
    ```
    Current: [881, 882]
    Input: [881, 882, 883, 884]
    Result: Keeps 881, 882 unchanged; Creates 883, 884
    ```
    
    **Example 3: Removing Organizations (Archive)**
    ```
    Current: [881, 882, 883]
    Input: [881, 882]
    permanently_delete: false
    Result: Keeps 881, 882 unchanged; Archives 883
    ```
    
    **Example 4: Removing Organizations (Permanent)**
    ```
    Current: [881, 882, 883]
    Input: [881]
    permanently_delete: true
    Result: Keeps 881 unchanged; Permanently deletes 882, 883
    ```
    
    **Example 5: Reactivating Archived**
    ```
    Current: [881 (active), 882 (archived)]
    Input: [881, 882]
    Result: Keeps 881 unchanged; Reactivates 882 to DRAFT
    ```
    
    **Example 6: Remove All**
    ```
    Current: [881, 882, 883]
    Input: []
    permanently_delete: false
    Result: Archives all 3 organizations
    ```
    
    **Returns:**
    - Details of all changes made
    - Summary statistics
    
    **Example Response:**
    ```json
    {
        "status": "success",
        "message": "Added 2 new organization(s). Archived 1 organization(s). 2 organization(s) unchanged.",
        "data": {
            "ie_source": {
                "id": 123,
                "trial_id": "NCT05966480",
                "version_id": 1,
                "version_name": "v1.0"
            },
            "created": [
                {
                    "org_id": 884,
                    "pre_screening_uq_id": "KSM-A1B2C3D4",
                    "id": 457,
                    "copied_ie_splits": 15
                }
            ],
            "reactivated": [],
            "unchanged": [
                {
                    "org_id": 881,
                    "pre_screening_uq_id": "KSM-E5F6G7H8",
                    "id": 455,
                    "status": "in_progress"
                }
            ],
            "archived": [
                {
                    "org_id": 882,
                    "pre_screening_uq_id": "KSM-I9J0K1L2",
                    "id": 456
                }
            ],
            "deleted": [],
            "summary": {
                "input_org_count": 3,
                "added": 1,
                "reactivated": 0,
                "unchanged": 2,
                "archived": 1,
                "deleted": 0,
                "action": "archiving"
            }
        }
    }
    ```
    
    **Warning:**
    Permanent deletion will cascade to all related records including:
    - PreScreeningTrialInfo
    - PreScreeningEligibilitiesWeight
    - SmartMatch records and all related smart match tables
    - All volunteer-specific data
    
    Use with caution - archived prescreenings can be reactivated, but deleted ones cannot be recovered.
    """
    
    # Override form values with path parameters and user context
    form.trial_id = trial_id
    form.user_id = user_context['user_id']
    
    return await handler_assign_criteria_to_org(form, db)


@manage_ie_router.delete('/{trial_id}/delete', summary='Delete IESource by PK')
async def delete_ie_source(
    db: DBSession,
    user_context: KitsaAdminContext,
    trial_id: int = Path(..., description="PK of IE Source table"),
    force: Optional[bool] = Query(False, description="Safe mode indicator"),
):
    """
    Delete an IESource (Inclusion/Exclusion criteria source) by trial_id
    
    **⚠️ CASCADE WARNING:**
    
    If MyPreScreening records reference this IESource (via trial_id_ie_source FK), 
    deleting the IESource will CASCADE DELETE all those prescreenings and ALL their related data:
    - MyPreScreening records (potentially across multiple organizations)
    - PreScreeningTrialInfo
    - SmartMatch records
    - SmartMatchDetails
    - SmartMatchStatus
    - SmartMatchFacility
    - LlmResults
    - InterimLocalCode
    - InterimGlobalCode
    - TrialVolunteerDetails
    - IESplit records
    - IEQueryMapping records
    - IEInterimGlobalCode
    - IEInterimLocalCode
    
    **Safety Mechanism:**
    
    This endpoint provides two modes:
    
    1. **Safe Mode (force=false, default):**
       - Checks if any MyPreScreening records reference this IESource
       - If references exist, returns 409 Conflict error
       - Prevents accidental data loss
       - Recommended for normal use
    
    2. **Force Mode (force=true):**
       - Allows deletion even if prescreenings reference this IESource
       - Cascade deletes ALL dependent records
       - **DESTRUCTIVE** - use with extreme caution!
       - Only use when you're certain you want to delete everything
    
    
    **Example Response (Safe Mode - Prevented):**
    ```json
    {
        "status": "error",
        "detail": "Cannot delete IESource: 3 prescreening(s) reference this IESource. Deleting will cascade delete all prescreenings and their related data (smart match, etc.). Set force=true to explicitly allow cascade deletion."
    }
    ```
    
    **Example Response (Safe Mode - Success):**
    ```json
    {
        "status": "success",
        "message": "Successfully deleted IESource for trial NCT00001159 version 1",
        "data": {
            "deleted_ie_source": {
                "trial_id": 123,
                "id": 456
            },
            "cascade_info": {
                "prescreenings_deleted": 0,
                "cascade_occurred": false
            }
        }
    }
    ```
    
    **Example Response (Force Mode - Cascade Delete):**
    ```json
    {
        "status": "success",
        "message": "Successfully deleted IESource for trial NCT00001159 version 1 (cascade deleted 3 prescreening(s))",
        "data": {
            "deleted_ie_source": {
                "trial_id": "NCT00001159",
                "version_id": 1,
                "id": 456
            },
            "cascade_info": {
                "prescreenings_deleted": 3,
                "cascade_occurred": true
            }
        }
    }
    ```
    """
    form = DeleteIESourceForm(
        user_id = user_context['user_id'],
        trial_id=trial_id,
        force=force
    )
    
    return await handler_criteria_delete(form, db)


@manage_ie_router.get('/{trial_id}/split/details', description="Retrieve the split details for the given criteria")
async def get_ie_split_details(
    db      : DBSession,
    user_context: KitsaAdminContext,
    trial_id: int = Path(..., description="PK of IE Source table"),
):
    form = KitsaAdminIESplitDetailForm(
        user_id = user_context['user_id'],
        trial_id = trial_id,
    )
    return await handler_ie_split_details(form, db)


@manage_ie_router.post('/{trial_id}/split/generate', description="Generate the split for the given criteria")
async def generate_ie_split(
    db      : DBSession,
    user_context: KitsaAdminContext,
    form: IESplitGenerateRequestForm,
    trial_id: int = Path(..., description="PK of IE Source table"),
):
    form.user_id = user_context['user_id']
    form.trial_id = trial_id

    return await handler_ie_split_generate(form, db)


@manage_ie_router.patch('/{trial_id}/split/edit', description="Edit the IE split")
async def edit_ie_split(
    db      : DBSession,
    user_context: KitsaAdminContext,
    form: CriteriaSplitEditForm,
    trial_id: int = Path(..., description="PK of IE Source table"),
):
    form.user_id = user_context['user_id']
    form.trial_id = trial_id

    return await handler_ie_split_update(form, db)


@manage_ie_router.get('/{trial_id}/map/details', description="Retrieve the Criteria Query Map details")
async def get_ie_query_map_details(
    db : DBSession,
    user_context: KitsaAdminContext,
    request: Request,
    trial_id: int = Path(..., description="PK of IE Source table"),
    inclusion: Optional[List[int]] = Query(None, description="inclusion criteria IDs"),
    exclusion: Optional[List[int]] = Query(None, description="exclusion criteria IDs"),
):
    query_params = dict(request.query_params)

    if 'inclusion[]' in query_params and not inclusion:
        inclusion_values = request.query_params.getlist('inclusion[]')
        inclusion = inclusion_values if inclusion_values else None

    if 'exclusion[]' in query_params and not exclusion:
        exclusion_values = request.query_params.getlist('exclusion[]')
        exclusion = exclusion_values if exclusion_values else None

    form = IECQMDetailRequest(
        user_id=user_context['user_id'],
        trial_id=trial_id,
        criteria_id_list={
            'inclusion': inclusion or [],
            'exclusion': exclusion or []
        }
    )

    return await handler_ie_query_map_details(form, db)


@manage_ie_router.post('/{trial_id}/map/generate', description="Generate the query map for the given criteria")
async def generate_ie_split(
    db : DBSession,
    user_context: KitsaAdminContext,
    form: IECQMGenerateRequestForm,
    trial_id: int = Path(..., description="PK of IE Source table"),
):
    form.user_id = user_context['user_id']
    form.trial_id = trial_id

    return await handler_ie_query_map_generate(form, db)


@manage_ie_router.patch('/{trial_id}/map/edit', description="Edit the IE query map")
async def edit_ie_split(
    db      : DBSession,
    user_context: KitsaAdminContext,
    form: CriteriaQueryMapEditRequest,
    trial_id: int = Path(..., description="PK of IE Source table"),
):
    form.user_id = user_context['user_id']
    form.trial_id = trial_id

    return await handler_ie_query_map_edit(form, db)


@manage_ie_router.get('/{trial_id}/interim/details', description="Retrieve the Criteria Interim Query details")
async def get_ie_interim_query_details(
    db : DBSession,
    user_context: KitsaAdminContext,
    trial_id: int = Path(..., description="PK of IE Source table"),
):
    form = IEInterimGlobalQueryDetailsForm(
        user_id=user_context['user_id'],
        trial_id=trial_id,
    )

    return await handler_ie_global_query_details(form, db)


@manage_ie_router.patch('/{trial_id}/interim/edit', description="Edit the IE Interim global query")
async def edit_ie_split(
    db      : DBSession,
    user_context: KitsaAdminContext,
    form: IEInterimGlobalQueryUpdateForm,
    trial_id: int = Path(..., description="PK of IE Source table"),
):
    form.user_id = user_context['user_id']
    form.trial_id = trial_id

    return await handler_ie_global_query_update(form, db)


@manage_ie_router.websocket('/{trial_id}/ws')
async def send_message(
    trial_id: int,
    websocket: WebSocket,
    kitsa_access_token: Optional[str] = Cookie(None),
):
    """Send a message - MODERNIZED with simplified parameters
    
    Note: No db parameter - handlers create their own sessions per operation
    to avoid transaction conflicts and connection pool exhaustion.
    """
    
    try:
        # Connect the WebSocket
        connection_id = await websocket_manager.connect(websocket, kitsa_access_token)

        if not kitsa_access_token:
            await websocket_manager.send_message(
                connection_id,
                Message(type='error', message='expired')
            )
            websocket_manager.disconnect(connection_id)
            return

        current_user = decode_token(kitsa_access_token)

        if not current_user or not current_user.get('sub'):
            await websocket_manager.send_message(
                connection_id,
                Message(type='error', message='expired')
            )
            websocket_manager.disconnect(connection_id)
            return

        # Listen for messages
        while True:
            # Receive message from client
            client_message = json.loads(await websocket.receive_text())

            if not isinstance(client_message.get('action'), str):
                await websocket_manager.send_message(
                    connection_id,
                    Message(
                        type='error',
                        message=f"Invalid action: {client_message.get('action')}"
                    )
                )
                continue

            action = client_message['action']

            if action == 'split':
                if not client_message.get('source_criteria'):
                    await websocket_manager.send_message(
                        connection_id,
                        Message(
                            type='error',
                            message="source_criteria is required for split action"
                        )
                    )

                form = IESplitGenerateRequestForm(
                    user_id=current_user['sub'],
                    trial_id=trial_id,
                    source_criteria=client_message['source_criteria'],
                    confirm=True
                )

                # Process the message (this creates a background task)
                # Handler creates its own DB session to avoid transaction conflicts
                asyncio.create_task(handler_send_split_ws_message(form, connection_id))

            elif action == 'map':
                form = IECQMGenerateRequestForm(
                    user_id=current_user['sub'],
                    trial_id=trial_id,
                    criteria_id_list=client_message.get('criteria_id_list'),
                    generate_all=client_message.get('generate_all', False),
                    batch_size=client_message.get('batch_size', 10),
                    max_workers=client_message.get('max_workers', 5),
                )

                # Process the message (this creates a background task)
                asyncio.create_task(handler_send_map_ws_message(form, connection_id))
            else:
                await websocket_manager.send_message(
                    connection_id,
                    Message(
                        type='error',
                        message=f"Invalid action: {client_message.get('action')}"
                    )
                )
                continue

    except WebSocketDisconnect:
        websocket_manager.disconnect(connection_id)
        print(f"Client {connection_id} disconnected")
        
    except Exception as e:
        print(f"Unexpected error in WebSocket connection {connection_id}: {e}")
        websocket_manager.disconnect(connection_id)
        await websocket.close()
