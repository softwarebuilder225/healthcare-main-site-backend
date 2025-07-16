import logging
from pydantic import BaseModel
from typing import Optional, List
from sqlalchemy import select, func, or_
from sqlalchemy.orm import selectinload

from common.db.dependencies import DBSession
from common.models.api_models import StandardResponse, ResponseStatus
from common.utils.pagination import get_pagination_dict
from common.sqlalchemy_models.operations.pipelines import (
    KitsaOperationsPipelineDefinition, KitsaStageParameterAssociation,
    KitsaOperationsPipelineStageDefinition
)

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

    # Fixed eager loading - properly load the relationships
    query = select(KitsaOperationsPipelineDefinition).options(
        selectinload(KitsaOperationsPipelineDefinition.stage_definitions)
        .selectinload(KitsaOperationsPipelineStageDefinition.parameters)
        .selectinload(KitsaStageParameterAssociation.parameter),
        selectinload(KitsaOperationsPipelineDefinition.parameters)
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
        # Create a map of stage info for parameter association
        stage_map = {
            stage.id: {
                "id": stage.id, 
                "stage_id": stage.stage_id,
                "stage_name": stage.stage_name
            } 
            for stage in pipe.stage_definitions
        }
        
        # Build parameter to stages mapping
        param_to_stages = {}
        
        for stage in pipe.stage_definitions:
            for param_assoc in stage.parameters:  # This is KitsaStageParameterAssociation
                param = param_assoc.parameter  # This is KitsaPipelineParameter
                if param.id not in param_to_stages:
                    param_to_stages[param.id] = {
                        "id": param.id,
                        "name": param.name,
                        "param_type": param.param_type.value,
                        "default": param.default,
                        "choices": param.choices,
                        "description": param.description,
                        "stages": []
                    }
                # Add stage info to this parameter
                param_to_stages[param.id]["stages"].append(stage_map[stage.id])

        pipelines.append({
            "id": pipe.id,
            "pipeline_id": pipe.pipeline_id,
            "pipeline_name": pipe.pipeline_name,
            "resource_config": pipe.resource_config,
            "created_at": str(pipe.created_at),
            "updated_at": str(pipe.updated_at),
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
            "parameters": list(param_to_stages.values())
        })

    return StandardResponse(
        status=ResponseStatus.SUCCESS,
        message="Pipeline Definitions retrieved successfully",
        data={
            "pipelines": pipelines,
            "pagination": get_pagination_dict(total_count=total, page=page, limit=limit)
        }
    )
