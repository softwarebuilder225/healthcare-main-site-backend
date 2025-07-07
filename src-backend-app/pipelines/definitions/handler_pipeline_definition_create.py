import logging
from typing import Optional
from fastapi import HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy.exc import SQLAlchemyError

from common.db.dependencies import DBSession
from common.models.api_models import StandardResponse, ResponseStatus
from common.sqlalchemy_models.operations.pipelines import (
    KitsaOperationsPipelineDefinition, KitsaOperationsPipelineStageDefinition
)
from common.sqlalchemy_models.user.user import User


# Set up logging
logger = logging.getLogger(__name__)


class StageDefinitionForm(BaseModel):
    stage_id: str = Field(..., min_length=2, max_length=255)
    stage_name: str = Field(..., min_length=2, max_length=255)
    stage_description: Optional[str] = None
    display_order: int = Field(..., ge=1)
    stage_run_config: dict = Field(...)


# Define request model
class CreatePipelineDefintionForm(BaseModel):
    """Organization creation request model"""

    pipeline_id     : str = Field(..., min_length=2, max_length=255, description="Unique pipeline identifier")
    pipeline_name   : str = Field(..., min_length=2, max_length=255, description="Human readable pipeline name")
    resource_config : dict = Field(..., description="Configuration for the pipeline resources")

    stages          : list[StageDefinitionForm] = Field(..., description="List of stage definitions")

    model_config = {
        "use_enum_values": False,
        "from_attributes": True,
        "json_schema_extra": {
            "example": {
                "pipeline_id": "ctgov",
                "pipeline_name": "Refresh Ctgov AACT Data",
                "resource_config": {
                    "cpu": 2048,
                    "memory": 4096
                },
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
        pipeline_definition = KitsaOperationsPipelineDefinition(
            pipeline_id=form.pipeline_id,
            pipeline_name=form.pipeline_name,
            resource_config=form.resource_config,
            created_by=user_id,
            updated_by=user_id
        )

        # Create and add stage definitions
        stage_definitions = []
        for stage in form.stages:
            stage_def = KitsaOperationsPipelineStageDefinition(
                pipeline_id=form.pipeline_id,
                stage_id=stage.stage_id,
                stage_name=stage.stage_name,
                stage_description=stage.stage_description,
                display_order=stage.display_order,
                stage_run_config=stage.stage_run_config,
                details={},  # or stage.details if you want to support it
                tags=[],
                notes=None
            )
            stage_definitions.append(stage_def)
        pipeline_definition.stage_definitions = stage_definitions

        db.add(pipeline_definition)
        await db.commit()
        await db.refresh(pipeline_definition)

        # Return the created pipeline definition details
        logger.info(f"Pipeline Definition created successfully: {pipeline_definition.pipeline_id}")

        return StandardResponse(
            status=ResponseStatus.SUCCESS,
            message="Pipeline Definition created successfully",
            data={
                "id" : pipeline_definition.id,
                "pipeline_id" : pipeline_definition.pipeline_id,
                "pipeline_name" : pipeline_definition.pipeline_name,
                "resource_config" : pipeline_definition.resource_config,
                "created_at" : str(pipeline_definition.created_at),
                "updated_at" : str(pipeline_definition.updated_at),
                "stages": [
                    {
                        "id": s.id,
                        "stage_id": s.stage_id,
                        "stage_name": s.stage_name,
                        "stage_description": s.stage_description,
                        "display_order": s.display_order,
                        "stage_run_config": s.stage_run_config
                    } for s in pipeline_definition.stage_definitions
                ]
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
    profile_data = CreatePipelineDefintionForm(
        pipeline_id="demo-pipeline-123",
        pipeline_name="Demo Pipeline",
        resource_config={
            "cpu": 2048,
            "memory": 4096
        }
    )
    result = test_handler(handler, profile_data, stage='dev')
    print(result)
