import logging

from fastapi import HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError

from common.db.dependencies import DBSession
from common.models.api_models import StandardResponse, ResponseStatus
from common.sqlalchemy_models.operations.pipelines import PipelineRecurringRun

from common.utils.utils_scheduler   import eventbridge_helper


logger = logging.getLogger(__name__)


class DeleteRecurringRunForm(BaseModel):
    """Form for deleting a recurring run"""
    pipeline_id: str = Field(..., description="ID of the pipeline the recurring run belongs to")
    recurring_run_id: int = Field(..., description="ID of the recurring run to delete")
    user_id: int = Field(..., description="ID of the user deleting the recurring run")


async def handler(form: DeleteRecurringRunForm, db: DBSession) -> StandardResponse:
    """
    Delete a recurring run and its associated EventBridge schedule
    
    Args:
        form: Delete recurring run form
        db: Database session
        
    Returns:
        StandardResponse confirming deletion
    """
    try:
        # 1. Get recurring run
        result = await db.execute(
            select(PipelineRecurringRun)
            .where(
                PipelineRecurringRun.id == form.recurring_run_id,
                PipelineRecurringRun.pipeline_id == form.pipeline_id
            )
        )
        recurring_run = result.scalar_one_or_none()
        
        if not recurring_run:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Recurring run {form.recurring_run_id} not found"
            )
        
        # TODO: Add permission check
        
        # 2. Delete EventBridge schedule first
        try:
            logger.info(f"Deleting EventBridge schedule for recurring_run_id: {form.recurring_run_id}")
            eventbridge_helper.delete_schedule(form.recurring_run_id)
        except Exception as eb_error:
            logger.warning(f"Failed to delete EventBridge schedule (may not exist): {str(eb_error)}")
            # Continue with DB deletion even if EventBridge deletion fails
        
        # 3. Delete from database
        await db.delete(recurring_run)
        await db.commit()
        
        logger.info(f"Successfully deleted recurring run: {form.recurring_run_id}")
        
        return StandardResponse(
            status=ResponseStatus.SUCCESS,
            message="Recurring run deleted successfully",
            data={"deleted_id": form.recurring_run_id}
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


if __name__ == "__main__":
    from common.utils.utils_test import test_handler

    request = DeleteRecurringRunForm(
        pipeline_id="modmed-patshcema-loader",
        recurring_run_id=1,
        user_id=47,
    )

    result = test_handler(handler, request, stage='dev')
    print(result)
