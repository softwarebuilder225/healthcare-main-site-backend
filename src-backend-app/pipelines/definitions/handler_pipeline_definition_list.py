import logging
from pydantic import BaseModel, Field
from typing import Optional, List
from sqlalchemy import select, func, or_

from common.db.dependencies import DBSession
from common.models.api_models import StandardResponse, ResponseStatus
from common.utils.pagination import get_pagination_dict
from common.sqlalchemy_models.operations.pipelines import (
    PipelineDefinition, 
    PipelineStageDefinition,
    PipelineParameter, 
    PipelineStageParameterAssociation,
    PipelineRun,
    PipelineRecurringRun,
    PipelineRunStatus
)

logger = logging.getLogger(__name__)


class ListPipelineDefinitionsRequest(BaseModel):
    """Request model for listing pipeline definitions"""
    keyword: Optional[str] = Field(None, description="Search keyword for pipeline ID or name")
    page: int = Field(0, ge=0, description="Page number (0-based indexing)")
    limit: int = Field(20, gt=0, le=100, description="Results per page")
    
    model_config = {
        "json_schema_extra": {
            "example": {
                "keyword": "ctgov",
                "page": 0,
                "limit": 20
            }
        }
    }


class PipelineDefinitionResponse(BaseModel):
    """Response model for a curation master"""
    id: int
    pipeline_id: str
    pipeline_name: str
    resource_config: dict
    stages: List[dict]
    created_at: str
    updated_at: str


async def handler(request: ListPipelineDefinitionsRequest, db: DBSession) -> StandardResponse:
    """List pipeline definitions with filtering and include parameters"""

    # Build the main query for pipeline definitions
    query = select(PipelineDefinition)

    if request.keyword:
        query = query.where(or_(
            PipelineDefinition.pipeline_id.ilike(f"%{request.keyword}%"),
            PipelineDefinition.pipeline_name.ilike(f"%{request.keyword}%")
        ))

    # Get total count
    count_query = select(func.count()).select_from(query.subquery())
    total = await db.scalar(count_query)

    # Pagination
    query = query.order_by(PipelineDefinition.updated_at.desc())
    query = query.offset(request.page * request.limit).limit(request.limit)

    result = await db.execute(query)
    pipeline_definitions = result.scalars().all()

    # Get pipeline IDs for batch queries
    pipeline_ids = [pipe.pipeline_id for pipe in pipeline_definitions]

    if not pipeline_ids:
        return StandardResponse(
            status=ResponseStatus.SUCCESS,
            message="Pipeline Definitions retrieved successfully",
            data={
                "pipelines": [],
                "pagination": get_pagination_dict(total_count=total, page=request.page, limit=request.limit)
            }
        )

    # Combined Query 1: Get all stages, parameters, and their associations in ONE query
    # This joins stages with parameters and their associations
    combined_query = (
        select(
            PipelineStageDefinition,
            PipelineParameter,
            PipelineStageParameterAssociation.stage_id.label('assoc_stage_id')
        )
        .outerjoin(
            PipelineStageParameterAssociation,
            PipelineStageDefinition.id == PipelineStageParameterAssociation.stage_id
        )
        .outerjoin(
            PipelineParameter,
            PipelineStageParameterAssociation.parameter_id == PipelineParameter.id
        )
        .where(PipelineStageDefinition.pipeline_id.in_(pipeline_ids))
        .order_by(
            PipelineStageDefinition.pipeline_id,
            PipelineStageDefinition.display_order
        )
    )
    
    combined_result = await db.execute(combined_query)
    combined_rows = combined_result.all()
    
    # Process combined results
    stages_by_pipeline = {}
    stage_map_by_pipeline = {}
    params_by_pipeline = {}
    
    for stage, param, assoc_stage_id in combined_rows:
        # Process stage
        if stage.pipeline_id not in stages_by_pipeline:
            stages_by_pipeline[stage.pipeline_id] = {}
            stage_map_by_pipeline[stage.pipeline_id] = {}
        
        if stage.id not in stages_by_pipeline[stage.pipeline_id]:
            stages_by_pipeline[stage.pipeline_id][stage.id] = stage
            stage_map_by_pipeline[stage.pipeline_id][stage.id] = {
                "id": stage.id,
                "stage_id": stage.stage_id,
                "stage_name": stage.stage_name
            }
        
        # Process parameter if exists
        if param:
            if param.pipeline_id not in params_by_pipeline:
                params_by_pipeline[param.pipeline_id] = {}
            
            if param.id not in params_by_pipeline[param.pipeline_id]:
                params_by_pipeline[param.pipeline_id][param.id] = {
                    "id": param.id,
                    "name": param.name,
                    "param_type": param.param_type.value,
                    "default": param.default,
                    "choices": param.choices,
                    "description": param.description,
                    "stages": []
                }
            
            # Add stage association if exists
            if assoc_stage_id and param.pipeline_id in stage_map_by_pipeline:
                stage_map = stage_map_by_pipeline[param.pipeline_id]
                if assoc_stage_id in stage_map:
                    stage_info = stage_map[assoc_stage_id]
                    # Check if this stage isn't already added (avoid duplicates)
                    if stage_info not in params_by_pipeline[param.pipeline_id][param.id]["stages"]:
                        params_by_pipeline[param.pipeline_id][param.id]["stages"].append(stage_info)
    
    # Query 2: Get pipeline-level parameters (those without stage associations)
    # These won't be in the combined query above
    pipeline_params_query = (
        select(PipelineParameter)
        .outerjoin(
            PipelineStageParameterAssociation,
            PipelineParameter.id == PipelineStageParameterAssociation.parameter_id
        )
        .where(
            PipelineParameter.pipeline_id.in_(pipeline_ids),
            PipelineStageParameterAssociation.id.is_(None)  # Only params without stage associations
        )
    )
    
    pipeline_params_result = await db.execute(pipeline_params_query)
    pipeline_params = pipeline_params_result.scalars().all()
    
    # Add pipeline-level parameters
    for param in pipeline_params:
        if param.pipeline_id not in params_by_pipeline:
            params_by_pipeline[param.pipeline_id] = {}
        
        if param.id not in params_by_pipeline[param.pipeline_id]:
            params_by_pipeline[param.pipeline_id][param.id] = {
                "id": param.id,
                "name": param.name,
                "param_type": param.param_type.value,
                "default": param.default,
                "choices": param.choices,
                "description": param.description,
                "stages": []  # Empty list for pipeline-level params
            }

    # Query 3: Get pipeline runs and recurring runs in parallel
    runs_query = select(PipelineRun).where(
        PipelineRun.pipeline_id.in_(pipeline_ids),
        PipelineRun.status == PipelineRunStatus.COMPLETED
    ).order_by(PipelineRun.completed_at.desc())
    
    recurring_query = select(PipelineRecurringRun).where(
        PipelineRecurringRun.pipeline_id.in_(pipeline_ids)
    )
    
    # Execute both queries
    runs_result = await db.execute(runs_query)
    all_runs = runs_result.scalars().all()
    
    recurring_result = await db.execute(recurring_query)
    all_recurring = recurring_result.scalars().all()
    
    # Group runs by pipeline_id and find latest with resource_config
    latest_run_config_by_pipeline = {}
    for run in all_runs:
        if run.pipeline_id not in latest_run_config_by_pipeline:
            if run.run_config and run.run_config.get('resource_config'):
                latest_run_config_by_pipeline[run.pipeline_id] = run.run_config.get('resource_config')
    
    # Group recurring runs by pipeline_id (take first one)
    recurring_by_pipeline = {}
    for recurring in all_recurring:
        if recurring.pipeline_id not in recurring_by_pipeline:
            recurring_by_pipeline[recurring.pipeline_id] = recurring

    # Build response for each pipeline
    pipelines = []
    for pipe in pipeline_definitions:
        # Get stages for this pipeline (convert dict values to list)
        stages_dict = stages_by_pipeline.get(pipe.pipeline_id, {})
        stages = list(stages_dict.values())
        
        # Get parameters for this pipeline
        parameters_dict = params_by_pipeline.get(pipe.pipeline_id, {})
        parameters_list = list(parameters_dict.values())
        
        # Get latest resource config
        resource_config = latest_run_config_by_pipeline.get(pipe.pipeline_id)
        
        # Get recurring run
        recurring_run = recurring_by_pipeline.get(pipe.pipeline_id)

        pipelines.append({
            "id": pipe.id,
            "pipeline_id": pipe.pipeline_id,
            "pipeline_name": pipe.pipeline_name,
            "ecs_params": pipe.ecs_params,
            "resource_config": pipe.resource_config,
            "created_at": str(pipe.created_at),
            "updated_at": str(pipe.updated_at),
            'recurring_run': {
                'pipeline_id': recurring_run.pipeline_id,
                'id': recurring_run.id,
                'start_date': recurring_run.start_date,
                'end_date': recurring_run.end_date,
                'recurring_run_name': recurring_run.recurring_run_name,
                'schedule_type': recurring_run.schedule_type.value,
                'schedule_expression': recurring_run.schedule_expression,
                'status': recurring_run.status
            } if recurring_run else None,
            "stages": [{
                'id': stage.id,
                'pipeline_id': stage.pipeline_id,
                'stage_id': stage.stage_id,
                'stage_name': stage.stage_name,
                'display_order': stage.display_order,
                'stage_description': stage.stage_description,
                'stage_run_config': stage.stage_run_config,
                'details': stage.details,
                'tags': stage.tags,
                'notes': stage.notes,
            } for stage in stages],
            "latest_successful_run_resource_config": resource_config,
            "parameters": parameters_list
        })

    return StandardResponse(
        status=ResponseStatus.SUCCESS,
        message="Pipeline Definitions retrieved successfully",
        data={
            "pipelines": pipelines,
            "pagination": get_pagination_dict(total_count=total, page=request.page, limit=request.limit)
        }
    )


if __name__ == "__main__":
    from common.utils.utils_test import test_handler
    
    request = ListPipelineDefinitionsRequest(
        keyword=None,
        page=0,
        limit=10
    )
    
    result = test_handler(handler, request, stage='dev')
    print(result)
