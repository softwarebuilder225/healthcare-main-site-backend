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
    stages: List[dict]
    parameters: List[dict]


async def handler(
    db: DBSession,
    pipeline_id: str
) -> StandardResponse:
    """List curation master records with filtering"""
    try:
        # Retrieve a specific pipeline definition by ID
        query = select(KitsaOperationsPipelineDefinition).options(
            selectinload(KitsaOperationsPipelineDefinition.stage_definitions)
            .selectinload(KitsaOperationsPipelineStageDefinition.parameters)
            .selectinload(KitsaStageParameterAssociation.parameter),
            selectinload(KitsaOperationsPipelineDefinition.parameters)
        ).where(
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
        
        stage_map = {
            stage.id: {
                "id": stage.id, 
                "stage_id": stage.stage_id,
                "stage_name": stage.stage_name
            } 
            for stage in pipeline_definition.stage_definitions
        }
        
        # Build parameter to stages mapping
        param_to_stages = {}
        
        for stage in pipeline_definition.stage_definitions:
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

        return StandardResponse(
            status=ResponseStatus.SUCCESS,
            message="Pipeline Definitions retrieved successfully",
            data=PipelineDefinitionResponse(
                id=pipeline_definition.id,
                pipeline_id=pipeline_definition.pipeline_id,
                pipeline_name=pipeline_definition.pipeline_name,
                resource_config=pipeline_definition.resource_config,
                created_at=str(pipeline_definition.created_at),
                updated_at=str(pipeline_definition.updated_at),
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
                } for stage in pipeline_definition.stage_definitions],
                parameters=list(param_to_stages.values())
            )
        )

    except Exception as e:
        logger.error(f"Error retrieving Pipeline Definitions: {str(e)}")
        return StandardResponse(
            status=ResponseStatus.ERROR,
            message=f"Error retrieving Pipeline Definitions: {str(e)}",
            data=None
        )
