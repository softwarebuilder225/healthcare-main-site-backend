import logging
from typing import Optional
from fastapi import HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy.exc import SQLAlchemyError

from common.db.dependencies import DBSession
from common.models.api_models import StandardResponse, ResponseStatus
from common.sqlalchemy_models.operations.pipelines import KitsaOperationsPipelineDefinition
from common.sqlalchemy_models.user.user import User


# Set up logging
logger = logging.getLogger(__name__)

# Define request model
class UpdatePipelineDefintionForm(BaseModel):
    """Organization creation request model"""
    pipeline_name   : str = Field(..., min_length=2, max_length=255, description="Human readable pipeline name")
    resource_config : dict = Field(..., description="Configuration for the pipeline resources")

    model_config = {
        "use_enum_values": False,
        "from_attributes": True,
        "json_schema_extra": {
            "example": {
                "pipeline_name": "Refresh Ctgov AACT Data",
                "resource_config": {
                    "cpu": 2048,
                    "memory": 4096
                }
            }
        }
    }


async def handler(pipeline_id: int, form: UpdatePipelineDefintionForm, db: DBSession, user_id: Optional[int] = None) -> StandardResponse:
    """
    Update an existing pipeline definition in the Kitsa Operations database.
    """
    try:
        # TODO: need to check permissions of the user
        # Ensure the user is authenticated and has permission to update pipeline definitions

        # Fetch the existing pipeline definition
        logger.debug(f"Fetching pipeline definition with pipeline_id={pipeline_id}...")
        pipeline_definition = await db.get(KitsaOperationsPipelineDefinition, pipeline_id)
        if not pipeline_definition:
            logger.warning(f"Pipeline Definition not found: {pipeline_id}")
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Pipeline Definition not found"
            )

        # Update fields
        pipeline_definition.pipeline_name = form.pipeline_name
        pipeline_definition.resource_config = form.resource_config
        pipeline_definition.updated_by = user_id

        await db.commit()
        await db.refresh(pipeline_definition)

        # Return the updated pipeline definition details
        logger.info(f"Pipeline Definition updated successfully: {pipeline_definition.pipeline_id}")

        return StandardResponse(
            status=ResponseStatus.SUCCESS,
            message="Pipeline Definition updated successfully",
            data={
                "id": pipeline_definition.id,
                "pipeline_id": pipeline_definition.pipeline_id,
                "pipeline_name": pipeline_definition.pipeline_name,
                "resource_config": pipeline_definition.resource_config,
                "created_at": str(pipeline_definition.created_at),
                "updated_at": str(pipeline_definition.updated_at)
            }
        )

    except SQLAlchemyError as dbe:
        await db.rollback()
        logger.error(f"Database error updating pipeline definition: {str(dbe)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Database error occurred while updating pipeline definition"
        )
    except Exception as e:
        await db.rollback()
        if isinstance(e, HTTPException):
            raise
        logger.error(f"Unexpected error updating pipeline definition: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="An error occurred while updating pipeline definition"
        )
