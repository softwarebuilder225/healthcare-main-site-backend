import logging
from typing import Optional
from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import selectinload
from sqlalchemy.exc import SQLAlchemyError

from common.db.dependencies import DBSession
from common.models.api_models import StandardResponse, ResponseStatus
from common.sqlalchemy_models.operations.pipelines import (
    KitsaOperationsPipelineDefinition, KitsaOperationsPipelineStageDefinition, KitsaPipelineParameter
)
from common.sqlalchemy_models.user.user import User

from ..forms import CreatePipelineDefintionForm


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
            resource_config=form.resource_config or {},
            created_by=user_id,
            updated_by=user_id
        )

        for param in form.parameters:
            parameter = KitsaPipelineParameter(
                pipeline_id=pipeline_definition.pipeline_id,
                name=param.name,
                description=param.description,
                param_type=param.param_type,
                default=param.default,
                choices=param.choices or [],
                created_by=user_id,
                updated_by=user_id
            )
            db.add(parameter)

        # Create and add stage definitions
        stage_definitions = []
        for stage in form.stages:
            stage_def = KitsaOperationsPipelineStageDefinition(
                pipeline_id=form.pipeline_id,  # This should match the parent pipeline_id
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

        # Add stages to pipeline definition
        pipeline_definition.stage_definitions = stage_definitions

        # Add to session and commit
        db.add(pipeline_definition)
        await db.commit()
        
        stmt = (
            select(KitsaOperationsPipelineDefinition)
            .options(selectinload(KitsaOperationsPipelineDefinition.stage_definitions))
            .where(KitsaOperationsPipelineDefinition.id == pipeline_definition.id)
        )
        result = await db.execute(stmt)
        pipeline_definition = result.scalar_one()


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
                    "stage_id": stage.stage_id,
                    "stage_name": stage.stage_name,
                    "stage_description": stage.stage_description,
                    "display_order": stage.display_order,
                    "stage_run_config": stage.stage_run_config,
                    "details": stage.details,
                    "tags": stage.tags,
                    "notes": stage.notes
                } for stage in pipeline_definition.stage_definitions]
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
