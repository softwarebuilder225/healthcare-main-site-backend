import logging
from fastapi import APIRouter, Query, Depends, Path, Request
from typing import Dict, Any, List, Optional, Annotated


from common.db.dependencies     import DBSession
from common.auth.dependencies   import CurrentUserContext

from volunteers.handler_volunteer_list          import handler as list_volunteers_handler, GetVolunteersForm
from volunteers.handler_volunteer_details       import handler as get_volunteer_details_handler, GetVolunteerDetailsForm
from volunteers.handler_volunteer_update        import handler as update_volunteer_handler, UpdateVolunteerForm
from volunteers.handler_volunteer_doc_download  import handler as get_document_url_handler, GetDocumentUrlForm

from volunteers.queries.handler_query_list      import handler as list_queries_handler, GetVolunteerQueriesForm
from volunteers.queries.hanlder_query_create    import handler as create_query_handler, CreateVolunteerQueryForm
from volunteers.queries.handler_query_update    import handler as update_query_handler, UpdateVolunteerQueryForm
from volunteers.queries.handler_query_delete    import handler as delete_query_handler, DeleteVolunteerQueryForm
from volunteers.queries.handler_query_run       import handler as execute_query_handler, ExecuteVolunteerQueryForm


logger = logging.getLogger(__name__)
volunteers_router = APIRouter()


@volunteers_router.get('/list', summary='List and filter volunteers with pagination')
async def list_volunteers(
    db: DBSession,
    user_context: CurrentUserContext,
    request: Request,
    minimum_age: Optional[int] = Query(None, ge=0, description="Minimum age filter"),
    maximum_age: Optional[int] = Query(None, le=120, description="Maximum age filter"),
    gender: Optional[List[str]] = Query(default=None, description="Gender filter (male, female, other)"),
    race: Optional[List[str]] = Query(default=None, description="Race filter"),
    ethnicity: Optional[List[str]] = Query(default=None, description="Ethnicity filter"),
    tags: Optional[List[str]] = Query(default=None, description="Tags filter"),
    notes: Optional[str] = Query(None, description="Notes search text (partial match)"),
    notes_not: bool = Query(False, description="Negate notes filter"),
    conditions: Optional[str] = Query(None, description="Conditions search text (partial match)"),
    conditions_not: bool = Query(False, description="Negate conditions filter"),
    medications: Optional[str] = Query(None, description="Medications search text (partial match)"),
    medications_not: bool = Query(False, description="Negate medications filter"),
    last_seen_days: Optional[int] = Query(None, ge=0, description="Filter by volunteers seen within last N days"),
    volunteer_name: Optional[str] = Query(None, description="Volunteer name search (partial match)"),
    volunteer_id: Optional[str] = Query(None, description="Volunteer source_id search (partial match)"),
    page: int = Query(0, ge=0, description="Page number (0-based indexing)"),
    limit: int = Query(25, gt=0, le=100, description="Max number of results per page"),
):
    """
    List and filter volunteers with comprehensive filtering options and pagination.
    
    **Filters available:**
    - **Age range**: Filter by minimum and maximum age
    - **Demographics**: Filter by gender, race, and ethnicity (send multiple times: gender=male&gender=female)
    - **Tags**: Filter by volunteer tags
    - **Notes**: Search in volunteer notes (supports negation)
    - **Medical**: Search by conditions or medications (supports negation)
    - **Activity**: Filter by last seen date (within N days)
    - **Name**: Search by volunteer name
    
    **Pagination:**
    - Page numbers start at 0 (first page)
    - Default limit is 25, maximum is 100
    
    **Returns:**
    - List of volunteers matching the filters
    - Pagination metadata (total count, current page, etc.)
    """
    
    # Handle array notation from query params (gender[], race[], etc.)
    query_params = dict(request.query_params)
    
    # Process gender with array notation
    if 'gender[]' in query_params and not gender:
        gender_values = request.query_params.getlist('gender[]')
        gender = gender_values if gender_values else None
    
    # Process race with array notation
    if 'race[]' in query_params and not race:
        race_values = request.query_params.getlist('race[]')
        race = race_values if race_values else None
    
    # Process ethnicity with array notation
    if 'ethnicity[]' in query_params and not ethnicity:
        ethnicity_values = request.query_params.getlist('ethnicity[]')
        ethnicity = ethnicity_values if ethnicity_values else None
    
    # Process tags with array notation
    if 'tags[]' in query_params and not tags:
        tags_values = request.query_params.getlist('tags[]')
        tags = tags_values if tags_values else None
    
    # Create the form object with the request parameters
    form = GetVolunteersForm(
        user_id=user_context["user_id"],
        org_id=user_context['active_org_id'],
        minimum_age=minimum_age,
        maximum_age=maximum_age,
        gender=gender,
        race=race,
        ethnicity=ethnicity,
        tags=tags,
        notes=notes,
        notes_not=notes_not,
        conditions=conditions,
        conditions_not=conditions_not,
        medications=medications,
        medications_not=medications_not,
        last_seen_days=last_seen_days,
        volunteer_name=volunteer_name,
        volunteer_id=volunteer_id,
        page=page,
        limit=limit,
    )
    
    return await list_volunteers_handler(form, db)


@volunteers_router.get('/details/{volunteer_id}', summary='Get complete volunteer details')
async def get_volunteer_details(
    db: DBSession,
    user_context: CurrentUserContext,
    volunteer_id: int = Path(..., description="Volunteer ID to retrieve"),
):
    """
    Get complete volunteer information including all demographics and clinical data.
    
    **Returns all information:**
    - **Demographics**: Name, age, gender, birth date, race, ethnicity
    - **Clinical Notes**: Patient notes and clinical observations
    - **Medications**: Current and past medications with dosages
    - **Conditions**: Medical conditions and diagnoses
    - **Diagnostic Reports**: Lab and imaging reports
    - **Vital Signs**: Blood pressure, heart rate, temperature, etc.
    - **Lab Results**: Laboratory test results and values
    - **Care Plans**: Treatment and care plans
    - **Documents**: Medical documents and files
    - **Procedures**: Medical procedures performed
    - **Allergies**: Allergies and intolerances
    
    All dates are formatted as "DD MMM YYYY"
    """
    
    # Create the form object with the request parameters
    form = GetVolunteerDetailsForm(
        user_id=user_context["user_id"],
        org_id=user_context["active_org_id"],
        volunteer_id=volunteer_id,
    )
    
    return await get_volunteer_details_handler(form, db)


@volunteers_router.patch('/update/{volunteer_id}', summary='Update volunteer notes or tags')
async def update_volunteer(
    db: DBSession,
    user_context: CurrentUserContext,
    form: UpdateVolunteerForm,
    volunteer_id: int = Path(..., description="Volunteer ID to update"),
):
    """
    Update volunteer's notes and/or tags.
    
    **Updatable Fields:**
    - **notes**: Free text notes about the volunteer
    - **tags**: List of tags for categorizing/filtering volunteers
    
    At least one field must be provided for the update.

    **Returns:**
    - Updated volunteer information
    - List of fields that were updated
    """

    form.volunteer_id = volunteer_id
    form.org_id = user_context['active_org_id']
    form.user_id = user_context['user_id']
    
    return await update_volunteer_handler(form, db)


@volunteers_router.post('/documents/url', summary='Get signed URL for document access')
async def get_document_url(
    db: DBSession,
    user_context: CurrentUserContext,
    form: GetDocumentUrlForm,
):
    """
    Generate a presigned URL for accessing a document stored in S3.
    
    **Parameters in form:**
    - **s3_key**: Full S3 key path to the document (e.g., "org/kitsa/100/NCT02760030/20241001153110/report.pdf")
    - **expires_in**: How long the URL should remain valid (in seconds)
      - Default: 3600 seconds (1 hour)
      - Minimum: 60 seconds (1 minute)
      - Maximum: 604800 seconds (7 days)
    
    **Returns:**
        - **presigned_url**: Temporary URL for downloading the document
        - **s3_key**: The S3 key of the document
        - **expires_in**: Expiration time in seconds
        - **bucket**: S3 bucket name
    
    **Example Response:**
    ```json
        {
            "status": "success",
            "message": "Document URL generated successfully",
            "data": {
                "s3_key": "org/kitsa/100/NCT02760030/report.pdf",
                "presigned_url": "https://s3.amazonaws.com/bucket/...",
                "expires_in": 3600,
                "bucket": "my-documents-bucket"
            }
        }
```
    
    **Usage:**
    The presigned URL can be used directly in a browser or with any HTTP client to download the document.
    The URL will expire after the specified time period.
    """
    
    # Create the form object with the request parameters
    form.user_id = user_context["user_id"]
    form.org_id = user_context['active_org_id']

    return await get_document_url_handler(form, db)


@volunteers_router.get('/queries/list', summary='List saved volunteer queries')
async def list_volunteer_queries(
    db: DBSession,
    user_context: CurrentUserContext,
    page: int = Query(0, ge=0, description="Page number (0-based indexing)"),
    limit: int = Query(25, gt=0, le=100, description="Max number of results per page"),
):
    """
    Get list of saved volunteer queries for an organization.
    
    **Returns:**
    - List of saved queries with their configurations
    - Each query includes:
      - **id**: Unique query identifier
      - **query_title**: Human-readable query name
      - **query**: Query configuration/filters (JSON object)
      - **query_display**: Display configuration for the query
    
    **Pagination:**
    - Page numbers start at 0 (first page)
    - Default limit is 25, maximum is 100
    - Results ordered by last updated timestamp (newest first)
    
    **Example Response:**
    ```json
        {
            "status": "success",
            "message": "Volunteer queries retrieved successfully",
            "data": {
                "queries": [
                    {
                        "id": 1,
                        "query_title": "High Priority Volunteers",
                        "query": {"tags": ["high-priority"], "minimum_age": 18},
                        "query_display": "High priority volunteers aged 18+"
                    }
                ],
                "pagination": {
                    "total_count": 10,
                    "page": 0,
                    "limit": 25,
                    "total_pages": 1
                }
            }
        }
    ```
    """
    
    # Create the form object with the request parameters
    form = GetVolunteerQueriesForm(
        user_id=user_context["user_id"],
        org_id=user_context["active_org_id"],
        page=page,
        limit=limit,
    )
    
    return await list_queries_handler(form, db)


@volunteers_router.post('/queries/create', summary='Create a new saved volunteer query')
async def create_volunteer_query(
    db: DBSession,
    user_context: CurrentUserContext,
    form: CreateVolunteerQueryForm,
):
    """
    Create a new saved volunteer query for filtering volunteers.
    
    **Request Body:**
    ```json
        {
            "query_title": "High Priority Diabetes Patients",
            "query": {
                "conditions": [
                    {
                        "table": "patschema.my_volunteers",
                        "column": "gender",
                        "comparator": "=",
                        "value": "male"
                    },
                    {
                        "table": "patschema.my_volunteers_observation_vs",
                        "column": "vs_name",
                        "comparator": "LIKE",
                        "value": "weight"
                    },
                    {
                        "table": "patschema.my_volunteers_observation_vs",
                        "column": "vs_result_value",
                        "comparator": ">",
                        "value": "200"
                    }
                ],
                "operators": ["AND", "AND"],
                "leftBrackets": [1],
                "rightBrackets": [2]
            },
            "query_display": "Male volunteers with weight > 200"
        }
    ```
    
    **Query Structure:**
    - **query_title**: Unique name for the query (required)
    - **query**: Query configuration object with conditions, operators, and brackets (required)
      - **conditions**: Array of filter conditions
      - **operators**: Array of logical operators (AND/OR) connecting conditions
      - **leftBrackets**: Array of indices for opening parentheses
      - **rightBrackets**: Array of indices for closing parentheses
    - **query_display**: Human-readable description of the query (optional)
    
    **Returns:**
    - Created query with assigned ID
    - Query title, configuration, and display text
    
    **Validation:**
    - Query title must be unique within the organization
    - Returns 409 Conflict if title already exists
    
    **Example Response:**
    ```json
        {
            "status": "success",
            "message": "Volunteer query created successfully",
            "data": {
                "id": 1,
                "query_title": "High Priority Diabetes Patients",
                "query": { ... },
                "query_display": "Male volunteers with weight > 200"
            }
        }
    ```
    """

    # Create the form object with the request parameters
    form.user_id = user_context["user_id"]
    form.org_id = user_context["active_org_id"]

    return await create_query_handler(form, db)


@volunteers_router.patch('/queries/update/{query_id}', summary='Update an existing saved volunteer query')
async def update_volunteer_query(
    db: DBSession,
    user_context: CurrentUserContext,
    form: UpdateVolunteerQueryForm,
    query_id: int = Path(..., description="Query ID to update"),
):
    """
    Update an existing saved volunteer query.
    
    **Path Parameters:**
    - **query_id**: ID of the query to update
    
    **Request Body (all fields optional, at least one required):**
    ```json
        {
            "query_title": "Updated Query Title",
            "query": {
                "conditions": [
                    {
                        "table": "patschema.my_volunteers",
                        "column": "age",
                        "comparator": ">=",
                        "value": "25"
                    }
                ],
                "operators": [],
                "leftBrackets": [],
                "rightBrackets": []
            },
            "query_display": "Volunteers aged 25 and above"
        }
    ```
    
    **Updatable Fields:**
    - **query_title**: Unique name for the query (must be unique within organization)
    - **query**: Query configuration object with conditions and operators
    - **query_display**: Human-readable description of the query
    
    At least one field must be provided for the update.
    
    **Validation:**
    - Query must exist and belong to the specified organization
    - If updating query_title, the new title must be unique within the organization
    - Returns 404 if query not found
    - Returns 409 if new title conflicts with existing query
    
    **Returns:**
    - Updated query information
    - List of fields that were updated
    
    **Example Response:**
    ```json
        {
            "status": "success",
            "message": "Volunteer query updated successfully. Updated fields: query_title, query",
            "data": {
                "id": 5,
                "query_title": "Updated Query Title",
                "query": { ... },
                "query_display": "Volunteers aged 25 and above",
                "updated_fields": ["query_title", "query"]
            }
        }
    ```
    """
    
    # Create the form object with the request parameters
    form.user_id = user_context["user_id"]
    form.org_id = user_context["active_org_id"]
    form.query_id = query_id

    return await update_query_handler(form, db)


@volunteers_router.delete('/queries/delete/{query_id}', summary='Delete a saved volunteer query')
async def delete_volunteer_query(
    db: DBSession,
    user_context: CurrentUserContext,
    query_id: int = Path(..., description="Query ID to delete"),
):
    """
    Delete an existing saved volunteer query.
    
    **Path Parameters:**
    - **query_id**: ID of the query to delete
    
    **Validation:**
    - Query must exist and belong to the specified organization
    - Returns 404 if query not found
    
    **Returns:**
    - Information about the deleted query
    - Confirmation message
    
    **Example Response:**
    ```json
        {
            "status": "success",
            "message": "Volunteer query 'High Priority Patients' deleted successfully",
            "data": {
                "id": 5,
                "query_title": "High Priority Patients",
                "query_display": "Patients with high priority tags"
            }
        }
    ```
    
    **Note:** This operation cannot be undone. The query will be permanently deleted.
    """
    
    # Create the form object with the request parameters
    form = DeleteVolunteerQueryForm(
        user_id=user_context["user_id"],
        org_id=user_context["active_org_id"],
        query_id=query_id,
    )
    
    return await delete_query_handler(form, db)


@volunteers_router.post('/queries/execute', summary='Execute a dynamic volunteer query')
async def execute_volunteer_query(
    db: DBSession,
    user_context: CurrentUserContext,
    form: ExecuteVolunteerQueryForm
):
    """
    Execute a dynamic volunteer query and return matching volunteers.
    
    **Request Body:**
    ```json
        {
            "query": {
                "conditions": [
                    {
                        "table": "patschema.my_volunteers",
                        "column": "gender",
                        "comparator": "=",
                        "value": "male"
                    },
                    {
                        "table": "patschema.my_volunteers_observation_vs",
                        "column": "vs_name",
                        "comparator": "LIKE",
                        "value": "weight"
                    },
                    {
                        "table": "patschema.my_volunteers_observation_vs",
                        "column": "vs_result_value",
                        "comparator": ">",
                        "value": "200"
                    }
                ],
                "operators": ["AND", "AND"],
                "left_brackets": [1],
                "right_brackets": [2]
            }
        }
    ```
    
    **Query Structure:**
    - **conditions**: Array of filter conditions
      - **table**: Database table to query (e.g., "patschema.my_volunteers")
      - **column**: Column name to filter on
      - **comparator**: Comparison operator (=, >, <, >=, <=, LIKE, etc.)
      - **value**: Value to compare against
    - **operators**: Array of logical operators (AND/OR) connecting conditions
    - **left_brackets**: Array of indices where opening parentheses should be placed
    - **right_brackets**: Array of indices where closing parentheses should be placed
    
    **Pagination:**
    - Page numbers start at 0 (first page)
    - Default limit is 25, maximum is 100
    
    **Returns:**
    - List of volunteers matching the query criteria
    - Pagination metadata (total count, current page, etc.)
    - Same format as the volunteer list endpoint
    
    **Example Complex Query:**
    ```json
        {
            "query": {
                "conditions": [
                    {"table": "patschema.my_volunteers", "column": "gender", "comparator": "=", "value": "male"},
                    {"table": "patschema.my_volunteers_observation_vs", "column": "vs_name", "comparator": "LIKE", "value": "weight"},
                    {"table": "patschema.my_volunteers_observation_vs", "column": "vs_result_value", "comparator": ">", "value": "200"},
                    {"table": "patschema.my_volunteers_observation_vs", "column": "vs_name", "comparator": "LIKE", "value": "hba1c"},
                    {"table": "patschema.my_volunteers_observation_vs", "column": "vs_result_value", "comparator": ">", "value": "6.5"}
                ],
                "operators": ["AND", "AND", "OR", "AND"],
                "left_brackets": [1, 3],
                "right_brackets": [2, 4]
            }
        }
    ```
    This creates: gender = 'male' AND (weight > 200) OR (hba1c > 6.5)
    
    **Example Response:**
    ```json
        {
            "status": "success",
            "message": "Query executed successfully",
            "data": {
                "volunteers": [
                    {
                        "id": 123,
                        "org_id": 1,
                        "display_name": "John Doe",
                        "gender": "male",
                        "age": 45,
                        ...
                    }
                ],
                "pagination": {
                    "total_count": 15,
                    "page": 0,
                    "limit": 25,
                    "total_pages": 1
                }
            }
        }
    ```
    """
    
    # Create the form object with the request parameters
    form.user_id = user_context["user_id"]
    form.org_id = user_context["active_org_id"]

    return await execute_query_handler(form, db)
