import logging
from pydantic import BaseModel
from typing import Optional, List
from sqlalchemy import select, func, or_
from sqlalchemy.orm import selectinload

from common.db.dependencies import DBSession
from common.models.api_models import StandardResponse, ResponseStatus
from common.utils.pagination import get_pagination_dict
from common.sqlalchemy_models.operations.pipelines import KitsaOperationsPipelineDefinition, KitsaPipelineParameter, PipelineRunStatus

logger = logging.getLogger(__name__)


class PipelineDefinitionResponse(BaseModel):
    """Response model for a curation master"""
    id: int
    pipeline_id: str
    pipeline_name: str
    resource_config: dict
    stages: List[dict]
    created_at: str
    updated_at: str


async def handler(
    db: DBSession,
    keyword: Optional[str] = None,
    page: int = 1,
    limit: int = 20,
) -> StandardResponse:
    """List pipeline definitions with filtering and include parameters"""

    # Updated eager loading to include direct parameters relationship
    query = select(KitsaOperationsPipelineDefinition).options(
        selectinload(KitsaOperationsPipelineDefinition.stage_definitions),
        selectinload(KitsaOperationsPipelineDefinition.pipeline_runs),
        selectinload(KitsaOperationsPipelineDefinition.recurring_runs),
        selectinload(KitsaOperationsPipelineDefinition.parameters)
            .selectinload(KitsaPipelineParameter.associations)
    )


    if keyword:
        query = query.where(or_(
            KitsaOperationsPipelineDefinition.pipeline_id.ilike(f"%{keyword}%"),
            KitsaOperationsPipelineDefinition.pipeline_name.ilike(f"%{keyword}%")
        ))

    # Get total count
    count_query = select(func.count()).select_from(query.subquery())
    total = await db.scalar(count_query)

    # Pagination
    query = query.order_by(KitsaOperationsPipelineDefinition.updated_at.desc())
    query = query.offset((max(page, 1) - 1) * limit).limit(limit)

    result = await db.execute(query)
    pipeline_definitions = result.scalars().all()

    pipelines = []
    for pipe in pipeline_definitions:
        # Create a map of stage info
        stage_map = {
            stage.id: {
                "id": stage.id, 
                "stage_id": stage.stage_id,
                "stage_name": stage.stage_name
            } 
            for stage in pipe.stage_definitions
        }

        # Alternative approach: Query ALL parameters for this pipeline directly
        # This ensures we get every parameter, regardless of association method
        params_result = await db.execute(
            select(KitsaPipelineParameter)
            .options(selectinload(KitsaPipelineParameter.associations))
            .where(KitsaPipelineParameter.pipeline_id == pipe.pipeline_id)
        )
        all_pipeline_parameters = params_result.scalars().all()

        # Build parameters list with their stage associations
        parameters_list = []
        complete_runs = [item for item in pipe.pipeline_runs if item.status == PipelineRunStatus.COMPLETED and item.run_config and item.run_config.get('resource_config')]

        if complete_runs:
            resource_config = sorted(complete_runs, key=lambda x: x.completed_at, reverse=True)[0].run_config.get('resource_config')
        else:
            resource_config = None
        
        for param in all_pipeline_parameters:
            # Find which stages this parameter is associated with
            associated_stages = []
            for association in param.associations:
                if association.stage_id in stage_map:
                    associated_stages.append(stage_map[association.stage_id])
            
            parameters_list.append({
                "id": param.id,
                "name": param.name,
                "param_type": param.param_type.value,
                "default": param.default,
                "choices": param.choices,
                "description": param.description,
                "stages": associated_stages  # Empty list for pipeline-level, populated for stage-level
            })

        pipelines.append({
            "id": pipe.id,
            "pipeline_id": pipe.pipeline_id,
            "pipeline_name": pipe.pipeline_name,
            "ecs_params": pipe.ecs_params,
            "resource_config": pipe.resource_config,
            "created_at": str(pipe.created_at),
            "updated_at": str(pipe.updated_at),
            'recurring_run': {
                'pipeline_id': pipe.recurring_runs[0].pipeline_id,
                'id': pipe.recurring_runs[0].id,
                'start_date': pipe.recurring_runs[0].start_date,
                'end_date': pipe.recurring_runs[0].end_date,
                'recurring_run_name': pipe.recurring_runs[0].recurring_run_name,
                'schedule_type': pipe.recurring_runs[0].schedule_type.value,
                'schedule_expression': pipe.recurring_runs[0].schedule_expression,
                'status': pipe.recurring_runs[0].status
            } if pipe.recurring_runs else None,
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
            } for stage in pipe.stage_definitions],
            "latest_successful_run_resource_config": resource_config,
            "parameters": parameters_list  # ALL parameters: pipeline-level + stage-level
        })

    return StandardResponse(
        status=ResponseStatus.SUCCESS,
        message="Pipeline Definitions retrieved successfully",
        data={
            "pipelines": pipelines,
            "pagination": get_pagination_dict(total_count=total, page=page, limit=limit)
        }
    )
