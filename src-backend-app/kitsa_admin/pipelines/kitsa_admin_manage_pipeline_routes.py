from fastapi import APIRouter, Path, Query, Depends
from typing import Optional, List, Annotated

from common.db.dependencies import DBSession
from common.auth.dependencies import CurrentUserContext

# Import handlers

#--------------------------
# Pipeline Defition handlers
#--------------------------
from kitsa_admin.pipelines.definitions.handler_pipeline_definition_list    import handler as handler_pipeline_definition_list, ListPipelineDefinitionsRequest
from kitsa_admin.pipelines.definitions.handler_pipeline_definition_create  import handler as handler_pipeline_definition_create, CreatePipelineDefintionForm
from kitsa_admin.pipelines.definitions.handler_pipeline_definition_get     import handler as handler_pipeline_definition_get, GetPipelineDefinitionRequest
from kitsa_admin.pipelines.definitions.handler_pipeline_definition_update  import (
    handler as handler_pipeline_definition_update, UpdatePipelineDefintionForm,
    update_pipeline_parameters as handler_pipeline_parameter_update, UpdatePipelineParameterForm
)
from kitsa_admin.pipelines.definitions.handler_pipeline_definition_delete  import handler as handler_pipeline_definition_delete, DeletePipelineDefinitionRequest
from kitsa_admin.pipelines.definitions.handler_pipeline_start              import handler_run_pipeline, PipelineStartForm
from kitsa_admin.pipelines.runs.handler_runs_list                          import handler_pipeline_run_list, ListPipelineRunsRequest
from kitsa_admin.pipelines.runs.handler_runs_start                         import handler_rerun_pipeline, PipelineRerunForm
from kitsa_admin.pipelines.recurring_runs.handler_recurring_run_create     import handler as handler_recurring_run_create, CreateRecurringRunForm
from kitsa_admin.pipelines.recurring_runs.handler_recurring_run_update     import handler as handler_recurring_run_update, UpdateRecurringRunForm
from kitsa_admin.pipelines.recurring_runs.handler_recurring_run_delete     import handler as handler_recurring_run_delete, DeleteRecurringRunForm

pipelines_router = APIRouter(tags=["Site Curation"])

#=========================
# DELETION ROUTES
#=========================

@pipelines_router.get("/definitions", summary="List the Pipeline definitions")
async def list_pipeline_definitions(
    db: DBSession,
    keyword: Optional[str] = Query(None, description="Keyword to filter pipeline definitions by ID or name"),
    page: int = Query(0, ge=0, description="Page number for pagination (0-indexed)"),
    limit: int = Query(20, ge=1, le=100, description="Number of results per page (default is 20)"),
):
    """
    Filter Pipeline definitions based on keyword, page, and limit.
    
    - **keyword**: The keyword to filter pipeline definitions by ID or name
    - **page**: The page number for pagination (0-indexed)
    - **limit**: The number of results per page (default is 20)
    - **db**: Database session dependency
    Example request:
    ```
    GET /pipelines/definitions/?keyword=ctgov&page=0&limit=20
    ```
    """
    request = ListPipelineDefinitionsRequest(
        keyword=keyword,
        page=page,
        limit=limit
    )
    return await handler_pipeline_definition_list(request, db)


@pipelines_router.post("/definitions", summary="Create a new Pipeline definition")
async def create_pipeline_definition(
    db: DBSession,
    form: CreatePipelineDefintionForm,
    user_context: CurrentUserContext,
):
    """
    Create a new Pipeline definition.
    
    - **form**: The form data for creating a new Pipeline definition
    - **user_context**: The authenticated user context
    - **db**: Database session dependency
    Example request:
    ```
    POST /pipelines/definitions/
    {
        pipeline_id: "ctgov",
        pipeline_name: "ClinicalTrials.gov Pipeline",
        resource_config: {
            "cpu": 2048,
            "memory": 4096
        }
    }
    ```
    """
    # Extract user ID from context
    user_id = user_context["user_id"]
    
    return await handler_pipeline_definition_create(form, db, user_id=user_id)


@pipelines_router.get("/definitions/{pipeline_id}", summary="Get a specific Pipeline definition by ID")
async def get_pipeline_definition(
    db: DBSession,
    pipeline_id: str = Path(..., description="The unique identifier of the Pipeline definition to retrieve")
):
    """
    Retrieve a specific Pipeline definition by its ID.
    
    - **pipeline_id**: The unique identifier of the Pipeline definition to retrieve
    - **db**: Database session dependency
    Example request:
    ```
    GET /pipelines/definitions/ctgov
    ```
    """
    request = GetPipelineDefinitionRequest(pipeline_id=pipeline_id)
    return await handler_pipeline_definition_get(request, db)


@pipelines_router.put("/definitions/{pipeline_id}", summary="Update an existing Pipeline definition")
async def update_pipeline_definition(
    db: DBSession,
    form: UpdatePipelineDefintionForm,
    user_context: CurrentUserContext,
    pipeline_id: str = Path(..., description="The unique identifier of the Pipeline definition to update"),
):
    """
    Update an existing Pipeline definition.
    
    - **pipeline_id**: The unique identifier of the Pipeline definition to update
    - **form**: The form data for updating the Pipeline definition
    - **user_id**: The ID of the user updating the Pipeline definition
    - **db**: Database session dependency
    Example request:
    ```
    PUT /pipelines/definitions/ctgov
    {
        pipeline_name: "Updated ClinicalTrials.gov Pipeline",
        resource_config: {
            "cpu": 2048,
            "memory": 4096
        }
    }
    ```
    """
    # Extract user ID from context
    user_id = user_context["user_id"]
    
    return await handler_pipeline_definition_update(pipeline_id, form, db, user_id=user_id)


@pipelines_router.put("/definitions/{pipeline_id}/parameters", summary="Update an existing Pipeline parameters")
async def update_pipeline_parameters(
    db: DBSession,
    form: UpdatePipelineParameterForm,
    user_context: CurrentUserContext,
    pipeline_id: str = Path(..., description="The unique identifier of the Pipeline parameters to update"),
):
    """
    Update an existing Pipeline parameters.
    
    - **pipeline_id**: The unique identifier of the Pipeline parameters to update
    - **form**: The form data for updating the Pipeline parameters
    - **user_context**: The authenticated user context
    - **db**: Database session dependency
    Example request:
    ```
    PUT /pipelines/definitions/ctgov/parameters
    {
        parameters: [
            {
                'name': 'batch_size',
                'param_type': 'number',
                'default': '1000',
                'stages': [1,2,3]
            }
        ]
    }
    ```
    """
    # Extract user ID from context
    user_id = user_context["user_id"]
    
    return await handler_pipeline_parameter_update(pipeline_id, form, db, user_id=user_id)


@pipelines_router.delete("/definitions/{pipeline_id}", summary="Delete a Pipeline definition")
async def delete_pipeline_definition(
    db: DBSession,
    user_context: CurrentUserContext,
    pipeline_id: str = Path(..., description="The unique identifier of the Pipeline definition to delete"),
):
    """
    Delete a Pipeline definition by its ID.
    
    - **pipeline_id**: The unique identifier of the Pipeline definition to delete
    - **user_context**: The authenticated user context
    - **db**: Database session dependency
    Example request:
    ```
    DELETE /pipelines/definitions/ctgov
    ```
    """
    # Extract user ID from context
    user_id = user_context["user_id"]
    
    request = DeletePipelineDefinitionRequest(
        pipeline_id=pipeline_id,
        user_id=user_id
    )
    return await handler_pipeline_definition_delete(request, db)

@pipelines_router.post("/recurring-run/create/{pipeline_id}", summary="Create a new recurring run for a Pipeline definition")
async def create_recurring_run(
    db: DBSession,
    form: CreateRecurringRunForm,
    user_context: CurrentUserContext,
    pipeline_id: str = Path(..., description="The unique identifier of the Pipeline definition to create a recurring run for"),
):
    """
    Create a new recurring run for a Pipeline definition.
    
    - **pipeline_id**: The unique identifier of the Pipeline definition to create a recurring run for
    - **form**: The form data for creating a new recurring run
    - **user_context**: The authenticated user context
    - **db**: Database session dependency
    Example request:
    ```
    POST /pipelines/recurring-run/create/ctgov
    {
        "recurring_run_name": "Daily CT.gov Update",
        "schedule_type": "CRON",
        "schedule_expression": "0 2 * * ? *",
        "enabled": true
    }
    ```
    """
    # Extract user ID from context
    user_id = user_context["user_id"]
    
    # Set pipeline_id and user_id in form
    form.pipeline_id = pipeline_id
    form.user_id = user_id
    
    # Set pipeline_id and user_id in form
    form.pipeline_id = pipeline_id
    form.user_id = user_id
    
    return await handler_recurring_run_create(form, db)

@pipelines_router.put('/recurring-run/update/{pipeline_id}/{recurring_run_id}', summary="Update an existing recurring run for a Pipeline definition")
async def update_recurring_run(
    db: DBSession,
    form: UpdateRecurringRunForm,
    user_context: CurrentUserContext,
    pipeline_id: str = Path(..., description="The unique identifier of the Pipeline definition"),
    recurring_run_id: int = Path(..., description="The unique identifier of the recurring run to update"),
):
    """
    Update an existing recurring run for a Pipeline definition.
    
    - **pipeline_id**: The unique identifier of the Pipeline definition
    - **recurring_run_id**: The unique identifier of the recurring run to update
    - **form**: The form data for updating the recurring run
    - **user_context**: The authenticated user context
    - **db**: Database session dependency
    Example request:
    ```
    PUT /pipelines/recurring-run/update/ctgov/1
    {
        "recurring_run_name": "Updated Daily CT.gov Update",
        "schedule_expression": "0 3 * * ? *",
        "enabled": false
    }
    ```
    """
    # Extract user ID from context and set form fields
    form.user_id = user_context["user_id"]
    form.pipeline_id = pipeline_id
    form.recurring_run_id = recurring_run_id

    return await handler_recurring_run_update(form, db)

@pipelines_router.delete("/recurring-run/delete/{pipeline_id}/{recurring_run_id}", summary="Delete a recurring run for a Pipeline definition")
async def delete_recurring_run(
    db: DBSession,
    user_context: CurrentUserContext,
    pipeline_id: str = Path(..., description="The unique identifier of the Pipeline definition"),
    recurring_run_id: int = Path(..., description="The unique identifier of the recurring run to delete"),
):
    """
    Delete a recurring run for a Pipeline definition.
    
    - **pipeline_id**: The unique identifier of the Pipeline definition
    - **recurring_run_id**: The unique identifier of the recurring run to delete
    - **user_context**: The authenticated user context
    - **db**: Database session dependency
    Example request:
    ```
    DELETE /pipelines/recurring-run/delete/ctgov/1
    ```
    """
    # Extract user ID from context
    user_id = user_context["user_id"]
    
    # Create form with path parameters
    form = DeleteRecurringRunForm(
        pipeline_id=pipeline_id,
        recurring_run_id=recurring_run_id,
        user_id=user_id
    )
    
    return await handler_recurring_run_delete(form, db)

@pipelines_router.put("/definitions/{pipeline_id}/run", summary="Run a Pipeline definition")
async def run_pipeline(
    db: DBSession,
    form: PipelineStartForm,
    user_context: CurrentUserContext,
    pipeline_id: str = Path(..., description="The unique identifier of the Pipeline to run"),
):
    """
    Run a Pipeline definition.
    
    - **pipeline_id**: The unique identifier of the Pipeline to run
    - **form**: The form data for running the Pipeline
    - **user_context**: The authenticated user context
    - **db**: Database session dependency
    Example request:
    ```
    PUT /pipelines/definitions/ctgov/run
    {
        'stages': [1,2],
        'parameters': [
            {
                'parameter_id': 4,
                'parameter_value': 'example'
            }
        ],
        'resource_config': {
            'cpu': 1024,
            'memory': 2048
        }
    }
    ```
    """
    # Extract user ID from context
    user_id = user_context["user_id"]
    
    return await handler_run_pipeline(pipeline_id, form, db, user_id=user_id)

@pipelines_router.get("/runs", summary="List the Pipeline runs")
async def list_pipeline_runs(
    db: DBSession,
    keyword: Optional[str] = Query(None, description="Keyword to filter pipeline runs by ID or name"),
    page: int = Query(0, ge=0, description="Page number (0-based indexing)"),
    limit: int = Query(20, ge=1, le=100, description="Number of results per page (default is 20)"),
):
    """
    Filter Pipeline runs based on keyword, page, and limit.
    
    - **keyword**: The keyword to filter pipeline runs by ID or name
    - **page**: The page number for pagination (0-based indexing)
    - **limit**: The number of results per page (default is 20)
    - **db**: Database session dependency
    Example request:
    ```
    GET /pipelines/runs/?keyword=modmed&page=0&limit=20
    ```
    """
    request = ListPipelineRunsRequest(
        keyword=keyword,
        page=page,
        limit=limit
    )
    return await handler_pipeline_run_list(request, db)


@pipelines_router.put(
    "/runs/{run_id}/rerun",
    summary="Rerun an existing pipeline run",
    description="""
    Rerun an existing pipeline run with customizable configuration.
    
    This endpoint allows you to:
    - Run a subset of stages from the original pipeline
    - Update resource configuration (CPU/memory)
    - Modify parameter values
    - Override notification settings
    
    The rerun updates the existing pipeline run record and increments the run_count
    while maintaining a history of previous attempts in the run_summary.
    """
)
async def rerun_pipeline(
    form: PipelineRerunForm,
    db: DBSession,
    user_context: CurrentUserContext,
    run_id: int = Path(..., description="ID of the pipeline run to rerun"),
):
    """
    Rerun an existing pipeline run with updated configuration
    
    Args:
        run_id: ID of the pipeline run to rerun (same record will be updated)
        form: Rerun configuration including stages, resources, and parameters
        db: Database session
        user_context: The authenticated user context
        
    Returns:
        StandardResponse with updated run details and task information
        
    Raises:
        404: If pipeline run not found
        400: If invalid stages or parameters provided
        500: If database or ECS task creation fails
    """
    # Extract user ID from context and set in form
    form.user_id = user_context["user_id"]
    form.run_id = run_id
    
    return await handler_rerun_pipeline(form=form, db=db)
