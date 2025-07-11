import logging
from pydantic import BaseModel, Field
from typing import Optional, List, Dict, Any
from sqlalchemy import select, func, or_
from sqlalchemy.orm import selectinload

from common.db.dependencies import DBSession
from common.models.api_models import StandardResponse, ResponseStatus
from common.sqlalchemy_models.operations.pipelines import (
    KitsaOperationsPipelineDefinition, KitsaOperationsPipelineStageDefinition, KitsaPipelineParameter, KitsaStageParameterAssociation
)

logger = logging.getLogger(__name__)


class PipelineDefinitionResponse(BaseModel):
    """Response model for a curation master"""
    id: int
    pipeline_id: str
    pipeline_name: str
    resource_config: dict
    stages: List[str]
    created_at: str
    updated_at: str


async def handler(
    db: DBSession,
    pipeline_id: str
) -> StandardResponse:
    """List curation master records with filtering"""
    try:
        # Retrieve a specific pipeline definition by ID
        query = select(KitsaOperationsPipelineDefinition).options(
            selectinload(KitsaOperationsPipelineDefinition.stage_definitions)).where(
            KitsaOperationsPipelineDefinition.pipeline_id == pipeline_id
        )
        result = await db.execute(query)
        pipeline_definition = result.scalar_one_or_none()

        if pipeline_definition is None:
            return StandardResponse(
                status=ResponseStatus.ERROR,
                message=f"Pipeline Definition with ID '{pipeline_id}' not found",
                data=None
            )

        return StandardResponse(
            status=ResponseStatus.SUCCESS,
            message="Pipeline Definitions retrieved successfully",
            data=PipelineDefinitionResponse(
                id=pipeline_definition.id,
                pipeline_id=pipeline_definition.pipeline_id,
                pipeline_name=pipeline_definition.pipeline_name,
                resource_config=pipeline_definition.resource_config,
                stages=[item.stage_id for item in pipeline_definition.stage_definitions],
                created_at=str(pipeline_definition.created_at),
                updated_at=str(pipeline_definition.updated_at)
            )
        )

    except Exception as e:
        logger.error(f"Error listing Pipeline Definitions: {str(e)}")
        return StandardResponse(
            status=ResponseStatus.ERROR,
            message=f"Error listing Pipeline Definitions: {str(e)}",
            data=None
        )


async def get_pipeline_parameters(db: DBSession, pipeline_id: str) -> StandardResponse:
    # Step 1: Get all stage IDs of the pipeline
    result = await db.execute(
        select(KitsaOperationsPipelineStageDefinition)
        .where(KitsaOperationsPipelineStageDefinition.pipeline_id == pipeline_id)
        .options(selectinload(KitsaOperationsPipelineStageDefinition.parameters)
                 .selectinload(KitsaStageParameterAssociation.parameter))
    )
    stages = result.scalars().all()

    # Map stage ID -> stage (id, stage_id)
    stage_map = {stage.id: {"id": stage.id, "stage_id": stage.stage_id} for stage in stages}

    # Step 2: Collect parameters with stage references
    param_to_stages = {}

    for stage in stages:
        for assoc in stage.parameters:
            param = assoc.parameter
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
            param_to_stages[param.id]["stages"].append(stage_map[stage.id])

    return StandardResponse(
        status=ResponseStatus.SUCCESS,
        message="Pipeline Parameters retrieved successfully",
        data=list(param_to_stages.values())
    )
