import logging

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import selectinload
from sqlalchemy.exc import SQLAlchemyError

from common.db.dependencies import DBSession
from common.models.api_models import StandardResponse, ResponseStatus
from common.sqlalchemy_models.operations.pipelines import KitsaOperationsPipelineRecurringRun

from common.utils.utils_scheduler   import eventbridge_helper


logger = logging.getLogger(__name__)


async def handler(
    pipeline_id: str,
    recurring_run_id: int,
    db: DBSession,
) -> StandardResponse:
    """
    Delete a recurring run and its associated EventBridge schedule
    
    Args:
        pipeline_id: ID of the pipeline the recurring run belongs to
        recurring_run_id: ID of the recurring run to delete
        db: Database session
        user_id: ID of the user deleting the recurring run
        
    Returns:
        StandardResponse confirming deletion
    """
    try:
        # 1. Get recurring run
        result = await db.execute(
            select(KitsaOperationsPipelineRecurringRun).options(
                selectinload(KitsaOperationsPipelineRecurringRun.pipeline)
            )
            .where(
                KitsaOperationsPipelineRecurringRun.id == recurring_run_id,
                KitsaOperationsPipelineRecurringRun.pipeline_id == pipeline_id
            )
        )
        recurring_run = result.scalar_one_or_none()
        
        if not recurring_run:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Recurring run {recurring_run_id} not found"
            )
        
        # TODO: Add permission check
        
        # 2. Delete EventBridge schedule first
        try:
            logger.info(f"Deleting EventBridge schedule for recurring_run_id: {recurring_run_id}")
            eventbridge_helper.delete_schedule(recurring_run_id)
        except Exception as eb_error:
            logger.warning(f"Failed to delete EventBridge schedule (may not exist): {str(eb_error)}")
            # Continue with DB deletion even if EventBridge deletion fails
        
        # 3. Delete from database
        await db.delete(recurring_run)
        await db.commit()
        
        logger.info(f"Successfully deleted recurring run: {recurring_run_id}")
        
        return StandardResponse(
            status=ResponseStatus.SUCCESS,
            message="Recurring run deleted successfully",
            data={"deleted_id": recurring_run_id}
        )
        
    except SQLAlchemyError as dbe:
        await db.rollback()
        logger.error(f"Database error deleting recurring run: {str(dbe)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Database error occurred while deleting recurring run"
        )
    except Exception as e:
        await db.rollback()
        if isinstance(e, HTTPException):
            raise
        logger.error(f"Unexpected error deleting recurring run: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="An error occurred while deleting recurring run"
        )
