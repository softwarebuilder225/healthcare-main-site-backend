import logging
from typing import Optional
from fastapi import HTTPException, status
from sqlalchemy.future import select
from sqlalchemy.exc import SQLAlchemyError

from common.db.dependencies import DBSession
from common.models.api_models import StandardResponse, ResponseStatus
from common.sqlalchemy_models.operations.pipelines import KitsaOperationsPipelineDefinition


# Set up logging
logger = logging.getLogger(__name__)


async def handler(pipeline_id: str, db: DBSession, user_id: Optional[int] = None) -> StandardResponse:
    """
    Delete an existing pipeline definition in the Kitsa Operations database.
    """
    try:
        # TODO: need to check permissions of the user
        # Ensure the user is authenticated and has permission to delete pipeline definitions

        # Fetch the existing pipeline definition
        logger.debug(f"Fetching pipeline definition with pipeline_id={pipeline_id} for deletion...")
        result = await db.execute(
            select(KitsaOperationsPipelineDefinition).where(KitsaOperationsPipelineDefinition.pipeline_id == pipeline_id)
        )
        pipeline_definition = result.scalar_one_or_none()
        if not pipeline_definition:
            logger.warning(f"Pipeline Definition not found: {pipeline_id}")
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Pipeline Definition not found"
            )

        # Delete the pipeline definition
        await db.delete(pipeline_definition)
        await db.commit()

        logger.info(f"Pipeline Definition deleted successfully: {pipeline_id}")

        return StandardResponse(
            status=ResponseStatus.SUCCESS,
            message="Pipeline Definition deleted successfully",
            data={"pipeline_id": pipeline_id}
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
