import logging
from pydantic import BaseModel, Field
from typing import Optional, List, Dict, Any
from sqlalchemy import select, func, or_
from sqlalchemy.orm import selectinload

from common.db.dependencies import DBSession
from common.models.api_models import StandardResponse, ResponseStatus
from common.utils.pagination import get_pagination_dict
from common.sqlalchemy_models.operations.pipelines import (
    KitsaOperationsPipelineDefinition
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
    """List curation master records with filtering"""
    # Build base query
    query = select(KitsaOperationsPipelineDefinition).options(
        selectinload(KitsaOperationsPipelineDefinition.stage_definitions))

    # Apply filters
    if keyword:
        query = query.where(or_(
            KitsaOperationsPipelineDefinition.pipeline_id.ilike(f"%{keyword}%"),
            KitsaOperationsPipelineDefinition.pipeline_name.ilike(f"%{keyword}%")
        ))

    # Get total count
    count_query = select(func.count()).select_from(query.subquery())
    total = await db.scalar(count_query)
    
    # Apply pagination
    query = query.order_by(KitsaOperationsPipelineDefinition.updated_at.desc())
    query = query.offset((max(page, 1) - 1) * limit).limit(limit)

    # Execute query
    result = await db.execute(query)
    pipeline_definitions = result.scalars().all()

    # Get pagination metadata
    pagination = get_pagination_dict(
        total_count=total,
        page=page,
        limit=limit
    )

    pipelines = [
        PipelineDefinitionResponse(
            id=pipe.id,
            pipeline_id=pipe.pipeline_id,
            pipeline_name=pipe.pipeline_name,
            resource_config=pipe.resource_config,
            stages=[{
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
            created_at=str(pipe.created_at),
            updated_at=str(pipe.updated_at)
        )
        for pipe in pipeline_definitions
    ]

    return StandardResponse(
        status=ResponseStatus.SUCCESS,
        message="Pipeline Definitions retrieved successfully",
        data={
            "pipelines": pipelines,
            "pagination": pagination
        }
    )
