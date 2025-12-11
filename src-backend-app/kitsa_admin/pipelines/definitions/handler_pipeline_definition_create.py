import logging
from typing import List, Optional
from fastapi import HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError

from common.db.dependencies import DBSession
from common.models.api_models import StandardResponse, ResponseStatus
from common.sqlalchemy_models.operations.pipelines import (
    PipelineDefinition, PipelineStageDefinition, PipelineParameter, PipelineStageParameterAssociation
)
from common.sqlalchemy_models.user.user import User

from common.models.pipeline_models import PipelineParameterForm, StageDefinitionForm


# Set up logging
logger = logging.getLogger(__name__)


class CreatePipelineDefintionForm(BaseModel):
    """Organization creation request model"""

    pipeline_id     : str = Field(..., min_length=2, max_length=255, description="Unique pipeline identifier")
    pipeline_name   : str = Field(..., min_length=2, max_length=255, description="Human readable pipeline name")
    ecs_params      : str = Field(..., min_length=2, max_length=255, description="SSM Parameter name for task definitions")
    resource_config : dict = Field(..., description="Configuration for the pipeline resources")
    parameters      : Optional[List[PipelineParameterForm]] = Field(
        default_factory=list,
        description="List of pipeline parameters"
    )

    stages          : list[StageDefinitionForm] = Field(..., description="List of stage definitions")

    model_config = {
        "use_enum_values": False,
        "from_attributes": True,
        "json_schema_extra": {
            "example": {
                "pipeline_id": "ctgov",
                "pipeline_name": "Refresh Ctgov AACT Data",
                "ecs_params": "/kitsa/dev/aact/pipeline/tasks",
                "resource_config": {
                    "cpu": 8192,
                    "memory": 16384
                },
                "parameters": [],
                "stages": [
                    {
                        "stage_id": "stage-1",
                        "stage_name": "first demo stage",
                        "stage_description": "never mind this",
                        "display_order": 1,
                        "stage_run_config": {
                            "first": "1",
                            "second": 2
                        }
                    },
                    {
                        "stage_id": "stage-2",
                        "stage_name": "second demo stage",
                        "stage_description": "never mind this",
                        "display_order": 2,
                        "stage_run_config": {
                            "first": "1",
                            "second": 2
                        }
                    }
                ]
            }
        }
    }


async def handler(form: CreatePipelineDefintionForm, db: DBSession, user_id: Optional[int] = None) -> StandardResponse:
    """
    Create a new pipeline definition in the Kitsa Operations database.
    """
    try:
        # TODO: need to check permissions of the user
        # Ensure the user is authenticated and has permission to create pipeline definitions

        # Create new Pipeline Definition
        logger.debug("Creating new pipeline definition...")
        pipeline_definition = PipelineDefinition(
            pipeline_id=form.pipeline_id,
            pipeline_name=form.pipeline_name,
            ecs_params=form.ecs_params,
            resource_config=form.resource_config or {},
            created_by=user_id,
            updated_by=user_id
        )
        db.add(pipeline_definition)

        # Create stage definitions
        stage_definitions = []
        for stage in form.stages:
            stage_def = PipelineStageDefinition(
                pipeline_id=form.pipeline_id,
                stage_id=stage.stage_id,
                stage_name=stage.stage_name,
                stage_description=stage.stage_description,
                display_order=stage.display_order,
                stage_run_config=stage.stage_run_config or {},
                details=stage.details if hasattr(stage, 'details') else {},
                tags=stage.tags if hasattr(stage, 'tags') else [],
                notes=stage.notes if hasattr(stage, 'notes') else None,
                created_by=user_id,
                updated_by=user_id
            )
            stage_definitions.append(stage_def)
            db.add(stage_def)

        # Create pipeline-level parameters only
        pipeline_parameters = []
        for param_form in form.parameters:
            parameter = PipelineParameter(
                pipeline_id=form.pipeline_id,
                name=param_form.name,
                description=param_form.description,
                param_type=param_form.param_type,
                default=str(param_form.default) if param_form.default else None,
                choices=param_form.choices or [],
                created_by=user_id,
                updated_by=user_id
            )
            pipeline_parameters.append(parameter)
            db.add(parameter)

        # Set relationships
        pipeline_definition.stage_definitions = stage_definitions

        # Commit the basic structure first
        await db.commit()

        # Now handle stage-level parameters if they exist
        # We need to query back to get the actual database IDs
        if any(hasattr(stage, 'parameters') and stage.parameters for stage in form.stages):
            # Get the created stages with their IDs
            stages_result = await db.execute(
                select(PipelineStageDefinition)
                .where(PipelineStageDefinition.pipeline_id == form.pipeline_id)
                .order_by(PipelineStageDefinition.display_order)
            )
            created_stages = stages_result.scalars().all()
            stage_id_map = {stage.stage_id: stage.id for stage in created_stages}

            # Create stage-level parameters and their associations
            for stage in form.stages:
                if hasattr(stage, 'parameters') and stage.parameters:
                    stage_db_id = stage_id_map[stage.stage_id]
                    
                    for param_form in stage.parameters:
                        # Create the parameter
                        parameter = PipelineParameter(
                            pipeline_id=form.pipeline_id,
                            name=param_form.name,
                            description=param_form.description,
                            param_type=param_form.param_type,
                            default=str(param_form.default) if param_form.default else None,
                            choices=param_form.choices or [],
                            created_by=user_id,
                            updated_by=user_id
                        )
                        db.add(parameter)
                        await db.flush()  # Get the parameter ID
                        
                        # Create the stage association
                        association = PipelineStageParameterAssociation(
                            stage_id=stage_db_id,
                            parameter_id=parameter.id
                        )
                        db.add(association)
            
            # Commit stage parameters and associations
            await db.commit()
        
        # Fetch the complete pipeline with all relationships for response
        # Fetch stages
        stages_result = await db.execute(
            select(PipelineStageDefinition)
            .where(PipelineStageDefinition.pipeline_id == form.pipeline_id)
            .order_by(PipelineStageDefinition.display_order)
        )
        stages = stages_result.scalars().all()
        
        # Fetch parameters with their stage associations using JOIN
        params_assoc_result = await db.execute(
            select(
                PipelineParameter,
                PipelineStageParameterAssociation.stage_id
            )
            .outerjoin(
                PipelineStageParameterAssociation,
                PipelineParameter.id == PipelineStageParameterAssociation.parameter_id
            )
            .where(PipelineParameter.pipeline_id == form.pipeline_id)
        )
        
        # Build parameter map with their associations
        parameters_map = {}
        for param, stage_id in params_assoc_result.all():
            if param.id not in parameters_map:
                parameters_map[param.id] = {
                    'param': param,
                    'stage_ids': []
                }
            if stage_id is not None:
                parameters_map[param.id]['stage_ids'].append(stage_id)

        # Build stage map for parameter response
        stage_map = {
            stage.id: {
                "id": stage.id, 
                "stage_id": stage.stage_id,
                "stage_name": stage.stage_name
            } 
            for stage in stages
        }

        # Format parameters with their stage associations
        formatted_parameters = []
        for param_id, param_data in parameters_map.items():
            param = param_data['param']
            associated_stages = []
            for stage_id in param_data['stage_ids']:
                if stage_id in stage_map:
                    associated_stages.append(stage_map[stage_id])
                    
            formatted_parameters.append({
                "id": param.id,
                "name": param.name,
                "description": param.description,
                "param_type": param.param_type,
                "default": param.default,
                "choices": param.choices,
                "stages": associated_stages
            })

        # Return the created pipeline definition details
        logger.info(f"Pipeline Definition created successfully: {pipeline_definition.pipeline_id}")

        return StandardResponse(
            status=ResponseStatus.SUCCESS,
            message="Pipeline Definition created successfully",
            data={
                "id": pipeline_definition.id,
                "pipeline_id": pipeline_definition.pipeline_id,
                "pipeline_name": pipeline_definition.pipeline_name,
                "resource_config": pipeline_definition.resource_config,
                "created_at": str(pipeline_definition.created_at),
                "updated_at": str(pipeline_definition.updated_at),
                "stages": [{
                    "id": stage.id,
                    "pipeline_id": stage.pipeline_id,
                    "stage_id": stage.stage_id,
                    "stage_name": stage.stage_name,
                    "stage_description": stage.stage_description,
                    "display_order": stage.display_order,
                    "stage_run_config": stage.stage_run_config,
                    "details": stage.details,
                    "tags": stage.tags,
                    "notes": stage.notes
                } for stage in stages],
                "parameters": formatted_parameters
            }
        )

    except SQLAlchemyError as dbe:
        await db.rollback()
        logger.error(f"Database error creating pipeline definition: {str(dbe)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Database error occurred while creating pipeline definition"
        )
    except Exception as e:
        await db.rollback()
        if isinstance(e, HTTPException):
            raise
        logger.error(f"Unexpected error creating pipeline definition: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="An error occurred while creating pipeline definition"
        )


if __name__ == "__main__":
    from common.utils.utils_test import test_handler
    from common.models.pipeline_models import PipelineParameterForm, StageDefinitionForm
    
    request = CreatePipelineDefintionForm(
        pipeline_id="ctgov_clone",
        pipeline_name="Clone CTGOV",
        ecs_params="/kitsa/dev/aact/pipeline/tasks",
        resource_config={
            "cpu": 8192,
            "memory": 16384
        },
        stages=[
            StageDefinitionForm(
                stage_id="clone",
                stage_name="Clone the AACT Ctgov Data",
                stage_description="Clone the AACT Ctgov data and load it to database",
                display_order=1,
                stage_run_config={}
            )
        ]
    )
    
    result = test_handler(handler, request, stage='dev')
    print(result)
