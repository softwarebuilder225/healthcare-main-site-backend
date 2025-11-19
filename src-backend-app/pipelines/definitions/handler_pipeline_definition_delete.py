import logging
from typing import Optional
from fastapi import HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy.future import select
from sqlalchemy.exc import SQLAlchemyError

from common.db.dependencies import DBSession
from common.models.api_models import StandardResponse, ResponseStatus
from common.sqlalchemy_models.operations.pipelines import PipelineDefinition


# Set up logging
logger = logging.getLogger(__name__)


class DeletePipelineDefinitionRequest(BaseModel):
    """Request model for deleting a pipeline definition"""
    pipeline_id: str = Field(..., description="The unique identifier of the pipeline definition to delete")
    user_id: Optional[int] = Field(None, description="User ID making the request - Added by system")
    
    model_config = {
        "json_schema_extra": {
            "example": {
                "pipeline_id": "test-pipeline-123"
            }
        }
    }


async def handler(request: DeletePipelineDefinitionRequest, db: DBSession) -> StandardResponse:
    """
    Delete an existing pipeline definition in the Kitsa Operations database.
    """
    try:
        # TODO: need to check permissions of the user
        # Ensure the user is authenticated and has permission to delete pipeline definitions

        # Fetch the existing pipeline definition
        logger.debug(f"Fetching pipeline definition with pipeline_id={request.pipeline_id} for deletion...")
        result = await db.execute(
            select(PipelineDefinition).where(PipelineDefinition.pipeline_id == request.pipeline_id)
        )
        pipeline_definition = result.scalar_one_or_none()
        if not pipeline_definition:
            logger.warning(f"Pipeline Definition not found: {request.pipeline_id}")
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Pipeline Definition not found"
            )

        # Delete the pipeline definition
        await db.delete(pipeline_definition)
        await db.commit()

        logger.info(f"Pipeline Definition deleted successfully: {request.pipeline_id}")

        return StandardResponse(
            status=ResponseStatus.SUCCESS,
            message="Pipeline Definition deleted successfully",
            data={"pipeline_id": request.pipeline_id}
        )

    except SQLAlchemyError as dbe:
        await db.rollback()
        logger.error(f"Database error deleting pipeline definition: {str(dbe)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Database error occurred while deleting pipeline definition"
        )
    except Exception as e:
        await db.rollback()
        if isinstance(e, HTTPException):
            raise
        logger.error(f"Unexpected error deleting pipeline definition: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="An error occurred while deleting pipeline definition"
        )


if __name__ == "__main__":
    from common.utils.utils_test import test_handler
    
    request = DeletePipelineDefinitionRequest(
        pipeline_id="test-pipeline-123"
    )
    
    result = test_handler(handler, request, stage='dev')
    print(result)
