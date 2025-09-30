import logging
from typing import Optional
from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import selectinload
from sqlalchemy.exc import SQLAlchemyError

from common.db.dependencies import DBSession
from common.models.api_models import StandardResponse, ResponseStatus
from common.sqlalchemy_models.operations.pipelines import (
    KitsaOperationsPipelineDefinition, KitsaOperationsPipelineStageDefinition, KitsaPipelineParameter, KitsaStageParameterAssociation
)
from common.sqlalchemy_models.user.user import User

from pipelines.forms import CreatePipelineDefintionForm


# Set up logging
logger = logging.getLogger(__name__)


async def handler(form: CreatePipelineDefintionForm, db: DBSession, user_id: Optional[int] = None) -> StandardResponse:
    """
    Create a new pipeline definition in the Kitsa Operations database.
    """
    try:
        # TODO: need to check permissions of the user
        # Ensure the user is authenticated and has permission to create pipeline definitions

        # Create new Pipeline Definition
        logger.debug("Creating new pipeline definition...")
        pipeline_definition = KitsaOperationsPipelineDefinition(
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
            stage_def = KitsaOperationsPipelineStageDefinition(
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
            parameter = KitsaPipelineParameter(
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
                select(KitsaOperationsPipelineStageDefinition)
                .where(KitsaOperationsPipelineStageDefinition.pipeline_id == form.pipeline_id)
                .order_by(KitsaOperationsPipelineStageDefinition.display_order)
            )
            created_stages = stages_result.scalars().all()
            stage_id_map = {stage.stage_id: stage.id for stage in created_stages}

            # Create stage-level parameters and their associations
            for stage in form.stages:
                if hasattr(stage, 'parameters') and stage.parameters:
                    stage_db_id = stage_id_map[stage.stage_id]
                    
                    for param_form in stage.parameters:
                        # Create the parameter
                        parameter = KitsaPipelineParameter(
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
                        association = KitsaStageParameterAssociation(
                            stage_id=stage_db_id,
                            parameter_id=parameter.id
                        )
                        db.add(association)
            
            # Commit stage parameters and associations
            await db.commit()
        
        # Fetch the complete pipeline with all relationships for response
        stmt = (
            select(KitsaOperationsPipelineDefinition)
            .options(
                selectinload(KitsaOperationsPipelineDefinition.stage_definitions),
                selectinload(KitsaOperationsPipelineDefinition.parameters)
                .selectinload(KitsaPipelineParameter.associations)
            )
            .where(KitsaOperationsPipelineDefinition.pipeline_id == form.pipeline_id)
        )
        result = await db.execute(stmt)
        pipeline_definition = result.scalar_one()

        # Build stage map for parameter response
        stage_map = {
            stage.id: {
                "id": stage.id, 
                "stage_id": stage.stage_id,
                "stage_name": stage.stage_name
            } 
            for stage in pipeline_definition.stage_definitions
        }

        # Format parameters with their stage associations
        formatted_parameters = []
        for param in pipeline_definition.parameters:
            associated_stages = []
            for association in param.associations:
                if association.stage_id in stage_map:
                    associated_stages.append(stage_map[association.stage_id])
                    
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
                } for stage in pipeline_definition.stage_definitions],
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
