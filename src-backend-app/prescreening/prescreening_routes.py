import logging
from fastapi import APIRouter, Query, Depends, Path, Request
from typing import Dict, Any, List, Optional

from common.db.dependencies import DBSession
from common.auth.dependencies import CurrentUserContext

from prescreening.handler_prescreening_list     import handler as list_prescreening_handler, GetPrescreeningsForm
from prescreening.handler_prescreening_details  import handler as get_prescreening_details_handler, GetPreScreeningDetailsForm
from prescreening.handler_prescreening_update   import handler as update_prescreening_handler, UpdatePreScreeningForm
from prescreening.handler_prescreening_delete   import handler as delete_prescreening_handler, DeletePreScreeningForm

from prescreening.smartmatch.handler_smartmatch_request             import handler as request_smartmatch, RequestSmartmatchForm
from prescreening.smartmatch.handler_smartmach_trials_list          import handler as get_prescreening_volunteers_handler, GetPreScreeningVolunteersForm
from prescreening.smartmatch.handler_smartmatch_details_update              import handler as update_smartmatch_details_handler, UpdateSmartMatchDetailsForm
from prescreening.smartmatch.handler_smartmatch_volunteer_update    import handler as update_volunteer_trial_details_handler, UpdateVolunteerTrialDetailsForm
from prescreening.smartmatch.handler_smartmatch_stage_status_update import handler as update_smartmatch_stage_handler, UpdateSmartMatchStageForm

from prescreening.jobs.handler_smartmatch_job_list          import handler as list_smartmatch_jobs_handler, GetSmartMatchJobsForm


logger = logging.getLogger(__name__)
prescreening_router = APIRouter()


@prescreening_router.get('/list', summary='List and filter prescreenings with pagination')
async def list_prescreenings(
    db: DBSession,
    user_context: CurrentUserContext,
    request: Request,
    status: Optional[List[str]] = Query(default=None, description="Status filter (draft, in_progress, in_review, approved, finalized, archived)"),
    tags: Optional[List[str]] = Query(default=None, description="Tags filter"),
    notes: Optional[str] = Query(None, description="Notes search text (partial match)"),
    trial_name: Optional[str] = Query(None, description="Trial name/title search (partial match)"),
    page: int = Query(0, ge=0, description="Page number (0-based indexing)"),
    limit: int = Query(25, gt=0, le=100, description="Max number of results per page"),
):
    """
    List and filter prescreenings with comprehensive filtering options and pagination.
    
    **Filters available:**
    - **Status**: Filter by prescreening status (draft, in_progress, in_review, approved, finalized, archived)
    - **Tags**: Filter by prescreening tags (send multiple times: tags=high-priority&tags=urgent)
    - **Notes**: Search in prescreening notes (partial match)
    - **Trial Name**: Search by trial title or trial ID (partial match)
    
    **Returns:**
    - List of prescreenings matching the filters
    - Pagination metadata (total count, current page, etc.)
    
    **Example Response:**
    ```json
        {
            "status": "success",
            "message": "Prescreenings retrieved successfully",
            "data": {
                "prescreenings": [
                    {
                        "id": 123,
                        "pre_screening_uq_id": "KSM-A1B2C3D4",
                        "trial_id": "NCT05966480",
                        "protocol_version_name": "v1.2",
                        "status": "in_progress",
                        "trial_title": "Phase III Study of Drug X",
                        "conditions": ["Diabetes", "Hypertension"],
                        "sponsors": ["Pharma Corp"],
                    }
                ],
                "pagination": {
                    "total_count": 45,
                    "page": 0,
                    "limit": 25,
                    "total_pages": 2
                }
            }
        }
    ```
    """
    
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
        org_id=user_context['active_org_id'],
        status=status,
        tags=tags,
        notes=notes,
        trial_name=trial_name,
        page=page,
        limit=limit,
    )
    
    return await list_prescreening_handler(form, db)


@prescreening_router.get('/{prescreening_id}/details', summary='Get complete prescreening details')
async def get_prescreening_details(
    db: DBSession,
    user_context: CurrentUserContext,
    prescreening_id: int = Path(..., description="Unique ID to retrieve prescreening details"),
):
    """
    Get complete prescreening information including all trial details and metadata.
    
    **Path Parameters:**
    - **prescreening_id**: unique identifier
    
    **Returns all information:**
    - **Basic Info**: Prescreening ID, trial ID, protocol version, status
    - **Trial Details**: Title, conditions, sponsors, study type, study phase
    - **Study Design**: Intervention model, primary purpose, study design
    - **Scientific Info**: Background, rationale, constraints
    - **Demographics**: Target demographic information
    - **Contacts**: Central contacts for the prescreening (if available)
    
    **Example Response:**
    ```json
        {
            "status": "success",
            "message": "Prescreening details retrieved successfully",
            "data": {
                "id": 123,
                "pre_screening_uq_id": "KSM-A1B2C3D4",
                "org_id": 1,
                "prescreening_id": 1,
                "protocol_version_name": "v1.2",
                "status": "in_progress",
                "trial_title": "Phase III Clinical Study of Drug X in Patients with Type 2 Diabetes",
                "conditions": ["Type 2 Diabetes Mellitus", "Hyperglycemia"],
                "background_scientific": "Background information about the study...",
                "trial_rationale": "Rationale for conducting this trial...",
                "trial_constraints": "Specific constraints and limitations...",
                "target_demographic": {
                    "age_range": {"min": 18, "max": 65},
                    "gender": ["male", "female"]
                },
                "sponsors": ["Pharma Corporation", "Research Institute"],
                "primary_indication": "Type 2 Diabetes Mellitus",
                "intervention_model": "Parallel Assignment",
                "primary_purpose": "Treatment",
                "study_design": {
                    "allocation": "Randomized",
                    "masking": "Double Blind"
                },
                "central_contacts": [
                    {
                        "id": 1,
                        "contact_type": "primary",
                        "name": "Dr. Jane Smith",
                        "email": "jane.smith@example.com",
                        "phone": "+1-555-0123",
                        "phone_extension": "456",
                        "role": "Principal Investigator"
                    }
                ]
            }
        }
    ```
    """
    
    # Create the form object with the request parameters
    form = GetPreScreeningDetailsForm(
        user_id=user_context["user_id"],
        org_id=user_context["active_org_id"],
        prescreening_id=prescreening_id,
    )
    
    return await get_prescreening_details_handler(form, db)


@prescreening_router.patch('/{prescreening_id}/update', summary='Update prescreening status, notes, or tags')
async def update_prescreening(
    db: DBSession,
    user_context: CurrentUserContext,
    form: UpdatePreScreeningForm,
    prescreening_id: int = Path(..., description="PK"),
):
    """
    Update prescreening status, notes, and/or tags.
    
    **Path Parameters:**
    - **prescreening_id**: PK of prescreening
    
    **Request Body (all fields optional, at least one required):**
    ```json
        {
            "status": "in_progress",
            "notes": "Updated notes for this prescreening",
            "tags": ["high-priority", "diabetes"]
        }
    ```

    **Returns:**
    - Updated prescreening information
    - List of fields that were updated
    
    **Example Response:**
    ```json
        {
            "status": "success",
            "message": "Prescreening updated successfully. Updated fields: status, notes, tags",
            "data": {
                "id": 123,
                "pre_screening_uq_id": "KSM-A1B2C3D4",
                "trial_id": "NCT06354660",
                "protocol_version_name": "v1.2",
                "status": "in_progress",
                "notes": "Updated notes for this prescreening",
                "tags": ["high-priority", "diabetes"],
                "updated_fields": ["status", "notes", "tags"]
            }
        }
    ```
    """
    
    form.prescreening_id = prescreening_id
    form.org_id = user_context['active_org_id']
    form.user_id = user_context['user_id']
    
    return await update_prescreening_handler(form, db)


@prescreening_router.delete('/delete', summary='Delete or archive multiple prescreenings')
async def delete_prescreenings(
    db: DBSession,
    user_context: CurrentUserContext,
    form: DeletePreScreeningForm,
):
    """
    Delete or archive multiple prescreenings in a batch operation.
    
    **Request Body:**
    ```json
        {
            "prescreening_id_list": [1, 2],
            "permanently_delete": false
        }
    ```
    
    **Parameters:**
    - **prescreening_id_list**: Array of trial IDs to delete/archive (required, minimum 1)
    - **permanently_delete**: Boolean flag for deletion behavior
      - `false` (default): Archive prescreenings (set status to 'archived')
      - `true`: Permanently delete prescreenings and all related data
    
    **Returns:**
    - **processed**: List of successfully processed prescreenings with action taken
    - **not_found**: List of trial IDs that were not found
    - **errors**: List of trial IDs that encountered errors during processing
    - **summary**: Aggregate statistics of the operation
    
    **Example Response (Permanent Delete Mode):**
    ```json
        {
            "status": "success",
            "message": "Successfully permanently deleted 1 prescreening(s). 1 not found.",
            "data": {
                "processed": [
                    {
                        "prescreening_id": 1,
                        "action": "deleted",
                        "pre_screening_uq_id": "KSM-A1B2C3D4"
                    }
                ],
                "not_found": [100],
                "errors": [],
                "summary": {
                    "total_requested": 2,
                    "successfully_processed": 1,
                    "not_found": 1,
                    "errors": 0,
                    "action": "permanent_deletion"
                }
            }
        }
    ```
    """
    
    form.org_id = user_context['active_org_id']
    form.user_id = user_context['user_id']

    return await delete_prescreening_handler(form, db)


@prescreening_router.post('/{prescreening_id}/smartmatch/request', summary='Request smart match for a prescreening')
async def request_smartmatch(
    db: DBSession,
    user_context: CurrentUserContext,
    prescreening_id: int = Path(..., description="PreScreening ID to request smart match for"),
):
    """
    Request smart match processing for a specific prescreening.
    
    **Path Parameters:**
    - **prescreening_id**: PK
    
    **Returns:**
    - Confirmation of smart match request initiation
    - Updated prescreening information
    
    **Example Response:**
    ```json
        {
            "status": "success",
            "message": "Smart match requested successfully",
            "data": {
                "id": 123,
                "pre_screening_uq_id": "KSM-A1B2C3D4",
                "trial_id": "NCT06354660",
            }
        }
    ```
    """
    form = RequestSmartmatchForm(
        prescreening_id=prescreening_id,
        org_id=user_context['active_org_id'],
        user_id=user_context['user_id'],
    )
    return await request_smartmatch(form, db)


@prescreening_router.get('/{prescreening_id}/smartmatch/list', summary='Get matched volunteers for a prescreening')
async def get_prescreening_volunteers(
    db: DBSession,
    user_context: CurrentUserContext,
    request: Request,
    prescreening_id: int = Path(..., description="PK"),
    job_id: Optional[int] = Query(None, description="Specific job ID (defaults to last completed job)"),
    minimum_smart_match_score: Optional[int] = Query(None, ge=0, le=100, description="Minimum smart match score"),
    maximum_smart_match_score: Optional[int] = Query(None, ge=0, le=100, description="Maximum smart match score"),
    minimum_age: Optional[int] = Query(None, ge=0, description="Minimum age filter"),
    maximum_age: Optional[int] = Query(None, le=120, description="Maximum age filter"),
    gender: Optional[List[str]] = Query(default=None, description="Gender filter (male, female, other)"),
    race: Optional[List[str]] = Query(default=None, description="Race filter"),
    ethnicity: Optional[List[str]] = Query(default=None, description="Ethnicity filter"),
    last_seen_days: Optional[int] = Query(None, ge=0, description="Filter by volunteers seen within last N days"),
    closest_facility: Optional[float] = Query(None, ge=0, description="Maximum distance to closest facility"),
    volunteer_list_names: Optional[List[str]] = Query(default=["all"], description="Volunteer list names filter"),
    tags: Optional[List[str]] = Query(default=None, description="Tags filter"),
    notes: Optional[str] = Query(None, description="Notes search text"),
    sm_status: Optional[List[str]] = Query(default=None, description="Smart match status filter"),
    volunteer_id: Optional[str] = Query(None, description="Volunteer ID search"),
    volunteer_name: Optional[str] = Query(None, description="Volunteer name search"),
    get_next_volunteer_id: Optional[str] = Query(None, description="Get next volunteer after this ID"),
    page: Optional[int] = Query(None, ge=0, description="Page number (0-based indexing)"),
    limit: Optional[int] = Query(None, gt=0, le=100, description="Max number of results per page"),
):
    """
    Get all volunteers matched to a specific prescreening with comprehensive filtering options.
    
    **Path Parameters:**
    - **prescreening_id**: PK
    
    **Job Selection:**
    - If `job_id` is not provided, uses the last successfully completed smart match job
    - Returns job details including version, patients identified, and total patients

    **Returns:**

    **Standard Response:**
    ```json
        {
            "status": "success",
            "message": "Prescreening volunteers retrieved successfully",
            "data": {
                "job_details": {
                    "job_id": 1,
                    "version_id": 2,
                    "patients_identified": "45",
                    "total_patients": "100"
                },
                "volunteers": [
                    {
                        "org_id": 1,
                        "volunteer_id": 123,
                        "job_id": 1,
                        "version_id": 2,
                        "smart_match_score": 85,
                        "current_stage_id": "smart_match",
                        "current_stage_status_id": "smart_match_success",
                        "age": 45,
                        "gender": "male",
                        "key_trial": "NCT05966480",
                        "display_name": "John Doe",
                        "display_race": "White",
                        "display_ethnicity": "Not Hispanic or Latino",
                        "last_seen_datetime": "15 Jan 2025",
                        "closest_facility": 5.2,
                        "notes": "High priority candidate",
                        "volunteer_list_names": ["diabetes-study", "high-priority"],
                        "tags": ["urgent", "follow-up"]
                    }
                ],
                "total_count": 45,
                "pagination": {
                    "total_count": 45,
                    "page": 0,
                    "limit": 25,
                    "total_pages": 2
                }
            }
        }
    ```
    
    **Next Volunteer Response (when get_next_volunteer_id is provided):**
    ```json
        {
            "status": "success",
            "message": "Next volunteer retrieved successfully",
            "data": {
                "org_id": 1,
                "volunteer_id": 124,
                "prescreening_id": 123,
                "job_id": 1,
                "version_id": 2
            }
        }
    ```
    """
    
    # Handle array notation from query params
    query_params = dict(request.query_params)
    
    # Process arrays with [] notation
    if 'gender[]' in query_params and not gender:
        gender = request.query_params.getlist('gender[]')
    
    if 'race[]' in query_params and not race:
        race = request.query_params.getlist('race[]')
    
    if 'ethnicity[]' in query_params and not ethnicity:
        ethnicity = request.query_params.getlist('ethnicity[]')
    
    if 'volunteer_list_names[]' in query_params and not volunteer_list_names:
        volunteer_list_names = request.query_params.getlist('volunteer_list_names[]')
    
    if 'tags[]' in query_params and not tags:
        tags = request.query_params.getlist('tags[]')
    
    if 'sm_status[]' in query_params and not sm_status:
        sm_status = request.query_params.getlist('sm_status[]')
    
    # Create the form object
    form = GetPreScreeningVolunteersForm(
        user_id=user_context["user_id"],
        org_id=user_context['active_org_id'],
        prescreening_id=prescreening_id,
        job_id=job_id,
        minimum_smart_match_score=minimum_smart_match_score,
        maximum_smart_match_score=maximum_smart_match_score,
        minimum_age=minimum_age,
        maximum_age=maximum_age,
        gender=gender,
        race=race,
        ethnicity=ethnicity,
        last_seen_days=last_seen_days,
        closest_facility=closest_facility,
        volunteer_list_names=volunteer_list_names,
        tags=tags,
        notes=notes,
        sm_status=sm_status,
        volunteer_id=volunteer_id,
        volunteer_name=volunteer_name,
        get_next_volunteer_id=get_next_volunteer_id,
        page=page,
        limit=limit,
    )
    
    return await get_prescreening_volunteers_handler(form, db)


@prescreening_router.patch('/{prescreening_id}/volunteers/{volunteer_id}/update', summary='Update volunteer trial details (notes and tags)')
async def update_volunteer_trial_details(
    db: DBSession,
    user_context: CurrentUserContext,
    form: UpdateVolunteerTrialDetailsForm,
    prescreening_id: int = Path(..., description="PreScreening ID (PK)"),
    volunteer_id: int = Path(..., description="Volunteer ID"),
):
    """
    Update volunteer-specific notes and tags for a trial in the prescreening.
    
    **Path Parameters:**
    - **prescreening_id**: PreScreening ID (PK)
    - **volunteer_id**: Volunteer ID
    
    **Request Body (at least one field required):**
    ```json
            {   "version_id": 1,
                "notes": "Sample notes, this patient is a sample patient",
                "tags": ["sample tag", "no medicine", "no treatment"]
            }
    ```

    **Returns:**
    - Updated volunteer trial details
    - List of fields that were updated
    - Indication of whether record was newly created or updated
    
    **Example Response:**
    ```json
            {
                "status": "success",
                "message": "Volunteer trial details updated successfully. Updated fields: notes, tags",
                "data": {
                    "id": 456,
                    "org_id": 881,
                    "volunteer_id": 1,
                    "trial_id": 123,
                    "nct_id": "NCT06687980",
                    "version_id": 1,
                    "notes": "Sample notes, this patient is a sample patient",
                    "tags": ["sample tag", "no medicine", "no treatment"],
                    "is_new_record": false,
                    "updated_fields": ["notes", "tags"]
                }
            }
    ```
    """

    form.trial_id = prescreening_id
    form.org_id = user_context['active_org_id']
    form.user_id = user_context['user_id']
    form.volunteer_id = volunteer_id

    return await update_volunteer_trial_details_handler(form, db)


@prescreening_router.patch('/{prescreening_id}/volunteers/{volunteer_id}/stage/update', summary='Update smart match stage for a volunteer')
async def update_smartmatch_stage(
    db: DBSession,
    user_context: CurrentUserContext,
    form: UpdateSmartMatchStageForm,
    prescreening_id: int = Path(..., description="PreScreening ID (PK)"),
    volunteer_id: int = Path(..., description="Volunteer ID"),
):
    """
    Update the smart match stage and status for a specific volunteer in a prescreening.
    
    **Path Parameters:**
    - **prescreening_id**: PreScreening ID (PK)
    - **volunteer_id**: Volunteer ID
    
    **Request Body:**
    ```json
            {
                "version_id": 1,
                "job_id": 1,
                "stage_id": "smart_match",
                "stage_status": "smart_match_in_progress",
                "reset_stage": false
            }
    ```
    
    **Parameters:**
    - **version_id**: Version ID of the trial protocol (required)
    - **job_id**: Smart match job ID (required)
    - **stage_id**: Stage to assign (required if reset_stage is false)
      - Valid values: `smart_match`
    - **stage_status**: Status within the stage (required if reset_stage is false)
      - For smart_match stage: `smart_match_in_progress`, `smart_match_failure`, `smart_match_success`
    - **reset_stage**: Boolean flag for resetting the stage (default: false)
      - `false`: Assign the specified stage_id and stage_status
      - `true`: Reset the stage (clears current stage/status and deletes all status records)

    **Returns:**
    - Updated smart match information
    - Action taken (stage_assigned, status_changed, stage_reset, or no_change)
    
    **Example Response (Stage Assigned):**
    ```json
            {
                "status": "success",
                "message": "Stage updated successfully to 'smart_match' with status 'smart_match_in_progress'.",
                "data": {
                    "org_id": 881,
                    "volunteer_id": 1,
                    "prescreening_id": 1,
                    "trial_id": 123,
                    "version_id": 1,
                    "job_id": 1,
                    "current_stage_id": "smart_match",
                    "current_stage_status_id": "smart_match_in_progress",
                    "action_taken": "stage_assigned"
                }
            }
    ```
    
    **Example Response (Status Changed):**
    ```json
            {
                "status": "success",
                "message": "Stage status updated successfully to 'smart_match_success'.",
                "data": {
                    "org_id": 881,
                    "volunteer_id": 1,
                    "prescreening_id": 1,
                    "trial_id": 123,
                    "version_id": 1,
                    "job_id": 1,
                    "current_stage_id": "smart_match",
                    "current_stage_status_id": "smart_match_success",
                    "action_taken": "status_changed"
                }
            }
    ```
    """
    
    # Set context values from user authentication
    form.org_id = user_context['active_org_id']
    form.user_id = user_context['user_id']
    form.trial_id = prescreening_id
    form.volunteer_id = volunteer_id
    
    return await update_smartmatch_stage_handler(form, db)


@prescreening_router.get('/{prescreening_id}/volunteers/{volunteer_id}/details', summary='Get smart match details')
async def smartmatch_details(
    db: DBSession,
    user_context: CurrentUserContext,
    prescreening_id: int = Path(..., description="PreScreening ID (PK)"),
    volunteer_id: int = Path(..., description="Volunteer ID"),
    version_id: int = Query(..., description="Version ID"),
    job_id: int = Query(..., description="Job ID"),
):
    form_data = UpdateSmartMatchDetailsForm(
        org_id=user_context['active_org_id'],
        user_id=user_context['user_id'],
        trial_id=prescreening_id,
        volunteer_id=volunteer_id,
        version_id=version_id,
        job_id=job_id,
        smart_match_details=None
    )
    
    return await update_smartmatch_details_handler(form_data, db)


@prescreening_router.patch('/{prescreening_id}/volunteers/{volunteer_id}/details', summary='Update and get smart match details')
async def smartmatch_details(
    db: DBSession,
    user_context: CurrentUserContext,
    form: UpdateSmartMatchDetailsForm,
    prescreening_id: int = Path(..., description="PreScreening ID (PK)"),
    volunteer_id: int = Path(..., description="Volunteer ID"),
):
    form.org_id = user_context['active_org_id']
    form.user_id = user_context['user_id']
    form.trial_id = prescreening_id
    form.volunteer_id = volunteer_id
    
    return await update_smartmatch_details_handler(form, db)


@prescreening_router.get('/{prescreening_id}/smartmatch/jobs', summary='List smart match jobs for a prescreening')
async def list_smartmatch_jobs(
    db: DBSession,
    user_context: CurrentUserContext,
    prescreening_id: int = Path(..., description="PreScreening ID (PK)"),
    status: Optional[str] = Query(None, description="Job status filter (e.g., 'completed', 'in_progress', 'failed')"),
    page: int = Query(0, ge=0, description="Page number (0-based indexing)"),
    limit: int = Query(25, gt=0, le=100, description="Max number of results per page"),
):
    """
    List all smart match jobs for a specific prescreening with pagination and optional status filtering.
    
    **Path Parameters:**
    - **prescreening_id**: PreScreening ID (PK)
    
    **Query Parameters:**
    - **status**: Optional filter by job status (completed, in_progress, failed, etc.)
    - **page**: Page number for pagination (default: 0)
    - **limit**: Number of results per page (default: 25, max: 100)
    
    **Returns:**
    - List of smart match jobs with complete details
    - Total count of jobs matching the filter
    - Pagination metadata
    
    **Example Response:**
    ```json
    {
        "status": "success",
        "message": "Smart match jobs retrieved successfully",
        "data": {
            "jobs": [
                {
                    "id": 789,
                    "org_id": 881,
                    "trial_id": 123,
                    "job_id": 1,
                    "version_id": 2,
                    "status": "completed",
                    "patients_identified": "45",
                    "total_patients": "100",
                    "volunteer_list_names": ["diabetes-study", "phase-3"],
                    "status_smart_match_basic": {"status": "completed"},
                    "status_smart_match_interim": {"status": "completed"},
                    "status_smart_match_final": {"status": "completed"},
                    "resource_config": {},
                    "job_owner_info": {"user_id": 47, "username": "john.doe"},
                    "created_user_id": "47",
                    "created_timestamp": "15 Jan 2025",
                    "created_timestamp_unix": 1736899200,
                    "last_updated_timestamp": "20 Jan 2025",
                    "last_updated_timestamp_unix": 1737331200
                }
            ],
            "total": 5,
            "pagination": {
                "total_count": 5,
                "page": 0,
                "limit": 25,
                "total_pages": 1
            }
        }
    }
    ```
    """
    
    # Create the form object with the request parameters
    form = GetSmartMatchJobsForm(
        user_id=user_context["user_id"],
        org_id=user_context['active_org_id'],
        trial_id=prescreening_id,
        status=status,
        page=page,
        limit=limit,
    )
    
    return await list_smartmatch_jobs_handler(form, db)
