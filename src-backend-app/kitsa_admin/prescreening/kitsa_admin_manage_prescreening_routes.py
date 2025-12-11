from typing import List, Optional
from fastapi import APIRouter, Query, Path, Request

from common.db.dependencies     import DBSession
from common.auth.dependencies   import KitsaAdminContext

# Import handlers
from prescreening.dashboard.handler_prescreening_list     import handler as list_prescreening_handler, GetPrescreeningsForm
from prescreening.dashboard.handler_prescreening_update   import handler as update_prescreening_handler, UpdatePreScreeningForm
from prescreening.dashboard.handler_prescreening_delete   import handler as delete_prescreening_handler, DeletePreScreeningForm


# Create router for prescreening management
manage_prescreening_router = APIRouter()


@manage_prescreening_router.get('/list', summary='List and filter prescreenings with pagination')
async def list_prescreenings(
    db: DBSession,
    user_context: KitsaAdminContext,
    request: Request,
    org_id: Optional[int] = Query(None, description="Organization ID"),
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
    - **org_id**: Filter by Organization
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
        org_id=org_id,
        status=status,
        tags=tags,
        notes=notes,
        trial_name=trial_name,
        page=page,
        limit=limit,
    )
    
    return await list_prescreening_handler(form, db)


@manage_prescreening_router.patch('/{prescreening_id}/update', summary='Update prescreening status, notes, or tags')
async def update_prescreening(
    db: DBSession,
    user_context: KitsaAdminContext,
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
    form.is_admin = True

    return await update_prescreening_handler(form, db)


@manage_prescreening_router.post('/delete', summary='Delete or archive multiple prescreenings')
async def delete_prescreenings(
    db: DBSession,
    user_context: KitsaAdminContext,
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
    form.is_admin = True

    return await delete_prescreening_handler(form, db)
