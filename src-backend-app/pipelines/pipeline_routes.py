from fastapi import APIRouter, Path, Query, Depends
from typing import Optional, List, Annotated

from common.db.dependencies import DBSession
from common.auth.dependencies import get_current_user_id

# Import handlers

#--------------------------
# Pipeline Defition handlers
#--------------------------
from .definitions.handler_pipeline_definition_list    import handler as handler_pipeline_definition_list
from .definitions.handler_pipeline_definition_create  import handler as handler_pipeline_definition_create, CreatePipelineDefintionForm
from .definitions.handler_pipeline_definition_get     import handler as handler_pipeline_definition_get
from .definitions.handler_pipeline_definition_update  import (
    handler as handler_pipeline_definition_update, UpdatePipelineDefintionForm,
    update_pipeline_parameters as handler_pipeline_parameter_update, UpdatePipelineParameterForm
)
from .definitions.handler_pipeline_definition_delete  import handler as handler_pipeline_definition_delete
from .definitions.handler_pipeline_start              import handler_run_pipeline, PipelineStartForm
from .runs.handler_runs_list                          import handler_pipeline_run_list
# Type aliases
UserID = Annotated[int, Depends(get_current_user_id)]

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
    return await handler_pipeline_definition_list(db, keyword=keyword, page=page, limit=limit)


@pipelines_router.post("/definitions", summary="Create a new Pipeline definition")
async def create_pipeline_definition(
    db: DBSession,
    form: CreatePipelineDefintionForm,
    user_id: UserID,
):
    """
    Create a new Pipeline definition.
    
    - **form**: The form data for creating a new Pipeline definition
    - **user_id**: The ID of the user creating the Pipeline definition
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
    return await handler_pipeline_definition_get(db, pipeline_id=pipeline_id)


@pipelines_router.put("/definitions/{pipeline_id}", summary="Update an existing Pipeline definition")
async def update_pipeline_definition(
    db: DBSession,
    form: UpdatePipelineDefintionForm,
    user_id: UserID,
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
    return await handler_pipeline_definition_update(pipeline_id, form, db, user_id=user_id)


@pipelines_router.put("/definitions/{pipeline_id}/parameters", summary="Update an existing Pipeline parameters")
async def update_pipeline_parameters(
    db: DBSession,
    form: UpdatePipelineParameterForm,
    user_id: UserID,
    pipeline_id: str = Path(..., description="The unique identifier of the Pipeline parameters to update"),
):
    """
    Update an existing Pipeline parameters.
    
    - **pipeline_id**: The unique identifier of the Pipeline parameters to update
    - **form**: The form data for updating the Pipeline parameters
    - **user_id**: The ID of the user updating the Pipeline parameters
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
    return await handler_pipeline_parameter_update(pipeline_id, form, db, user_id=user_id)


@pipelines_router.delete("/definitions/{pipeline_id}", summary="Delete a Pipeline definition")
async def delete_pipeline_definition(
    db: DBSession,
    user_id: UserID,
    pipeline_id: str = Path(..., description="The unique identifier of the Pipeline definition to delete"),
):
    """
    Delete a Pipeline definition by its ID.
    
    - **pipeline_id**: The unique identifier of the Pipeline definition to delete
    - **user_id**: The ID of the user deleting the Pipeline definition
    - **db**: Database session dependency
    Example request:
    ```
    DELETE /pipelines/definitions/ctgov
    ```
    """
    return await handler_pipeline_definition_delete(pipeline_id, db, user_id=user_id)

@pipelines_router.put("/definitions/{pipeline_id}/run", summary="Update an existing Pipeline parameters")
async def run_pipeline(
    db: DBSession,
    form: PipelineStartForm,
    user_id: UserID,
    pipeline_id: str = Path(..., description="The unique identifier of the Pipeline parameters to update"),
):
    """
    Update an existing Pipeline parameters.
    
    - **pipeline_id**: The unique identifier of the Pipeline parameters to update
    - **form**: The form data for updating the Pipeline parameters
    - **user_id**: The ID of the user updating the Pipeline parameters
    - **db**: Database session dependency
    Example request:
    ```
    PUT /pipelines/definitions/ctgov/start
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
    return await handler_run_pipeline(pipeline_id, form, db, user_id=user_id)

@pipelines_router.get("/runs", summary="List the Pipeline runs")
async def list_pipeline_definitions(
    db: DBSession,
    keyword: Optional[str] = Query(None, description="Keyword to filter pipeline runs by ID or name"),
    page: int = Query(0, ge=0, description="Page number for pagination (0-indexed)"),
    limit: int = Query(20, ge=1, le=100, description="Number of results per page (default is 20)"),
):
    """
    Filter Pipeline runs based on keyword, page, and limit.
    
    - **keyword**: The keyword to filter pipeline runs by ID or name
    - **page**: The page number for pagination (0-indexed)
    - **limit**: The number of results per page (default is 20)
    - **db**: Database session dependency
    Example request:
    ```
    GET /pipelines/runs/?keyword=ctgov&page=0&limit=20
    ```
    """
    return await handler_pipeline_run_list(db, keyword=keyword, page=page, limit=limit)
