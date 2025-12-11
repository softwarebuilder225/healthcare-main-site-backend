import logging
from pydantic import BaseModel, Field
from typing import Optional, List, Dict, Any
from sqlalchemy import select, func, or_
from sqlalchemy.orm import aliased

from common.db.dependencies import DBSession
from common.models.api_models import StandardResponse, ResponseStatus
from common.sqlalchemy_models.operations.pipelines import (
    PipelineDefinition, PipelineStageDefinition, PipelineParameter, PipelineStageParameterAssociation
)

logger = logging.getLogger(__name__)


class GetPipelineDefinitionRequest(BaseModel):
    """Request model for getting a specific pipeline definition"""
    pipeline_id: str = Field(..., description="The unique identifier of the pipeline definition")
    
    model_config = {
        "json_schema_extra": {
            "example": {
                "pipeline_id": "ctgov"
            }
        }
    }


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


async def handler(request: GetPipelineDefinitionRequest, db: DBSession) -> StandardResponse:
    """Retrieve a specific pipeline definition by ID"""
    try:
        # First, get the pipeline definition
        pipeline_query = select(PipelineDefinition).where(
            PipelineDefinition.pipeline_id == request.pipeline_id
        )
        pipeline_result = await db.execute(pipeline_query)
        pipeline_definition = pipeline_result.scalar_one_or_none()

        if pipeline_definition is None:
            return StandardResponse(
                status=ResponseStatus.ERROR,
                message=f"Pipeline Definition with ID '{request.pipeline_id}' not found",
                data=None
            )
        
        # Get all stages for this pipeline
        stages_query = select(PipelineStageDefinition).where(
            PipelineStageDefinition.pipeline_id == request.pipeline_id
        ).order_by(PipelineStageDefinition.display_order)
        
        stages_result = await db.execute(stages_query)
        stages = stages_result.scalars().all()
        
        # Build stage map for later use
        stage_map = {
            stage.id: {
                "id": stage.id, 
                "stage_id": stage.stage_id,
                "stage_name": stage.stage_name
            } 
            for stage in stages
        }
        
        # Get all parameters for this pipeline with their stage associations
        # Using explicit LEFT JOIN to get parameters and their stage associations
        params_query = (
            select(
                PipelineParameter,
                PipelineStageParameterAssociation.stage_id
            )
            .outerjoin(
                PipelineStageParameterAssociation,
                PipelineParameter.id == PipelineStageParameterAssociation.parameter_id
            )
            .where(PipelineParameter.pipeline_id == request.pipeline_id)
        )
        
        params_result = await db.execute(params_query)
        params_rows = params_result.all()
        
        # Build parameter to stages mapping
        param_to_stages = {}
        
        for param, stage_id in params_rows:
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
            # Add stage info to this parameter if it has a stage association
            if stage_id and stage_id in stage_map:
                param_to_stages[param.id]["stages"].append(stage_map[stage_id])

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
                } for stage in stages],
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


if __name__ == "__main__":
    from common.utils.utils_test import test_handler
    
    request = GetPipelineDefinitionRequest(
        pipeline_id="ctgov_clone"
    )
    
    result = test_handler(handler, request, stage='dev')
    print(result)
