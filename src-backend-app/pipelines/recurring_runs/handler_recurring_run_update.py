import logging
from datetime import datetime
from typing import List, Optional

from fastapi import HTTPException, status
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError

from common.db.dependencies import DBSession
from common.models.api_models import StandardResponse, ResponseStatus
from common.sqlalchemy_models.operations.pipelines import (
    PipelineDefinition,
    PipelineRecurringRun,
    RecurringRunStatus,
    RecurringScheduleType
)
from common.utils.utils_scheduler   import eventbridge_helper
from common.utils.utils_ecs         import ECSFargateHelper
from common.utils.utils_pipeline    import validate_schedule_expression


logger = logging.getLogger(__name__)


class UpdateRecurringRunForm(BaseModel):
    """Form for updating an existing recurring run"""
    pipeline_id         : Optional[str]         = Field(None, description="ID of the Pipeline")
    recurring_run_id    : Optional[str]         = Field(None, description="ID of the Recurring run")
    user_id             : Optional[int]         = Field(None, description="ID of the user creating this recurring run")

    recurring_run_name  : Optional[str] = Field(default=None, min_length=2, max_length=255, description="Updated name for this recurring run")
    schedule_type       : Optional[RecurringScheduleType] = Field(default=None, description="Updated schedule type")
    schedule_expression : Optional[str] = Field(default=None, description="Updated schedule expression")
    schedule_config     : Optional[dict] = Field(default=None, description="Updated schedule configuration")
    status              : Optional[RecurringRunStatus] = Field(default=None, description="Updated status (active, paused, disabled)")
    start_date          : Optional[datetime] = Field(default=None, description="Updated start date")
    end_date            : Optional[datetime] = Field(default=None, description="Updated end date")
    max_failures        : Optional[int] = Field(default=None, ge=1, description="Updated max failures threshold")
    notify_on_failure   : Optional[bool] = Field(default=None, description="Updated notification preference")
    notification_config : Optional[dict] = Field(default=None, description="Updated notification configuration")
    tags                : Optional[List[str]] = Field(default=None, description="Updated tags")
    notes               : Optional[str] = Field(default=None, description="Updated notes")

    model_config = {
        "use_enum_values": False,
        "json_schema_extra": {
            "examples": [
                {
                    "recurring_run_name": "Updated Daily Refresh",
                    "schedule_expression": "03:00",
                    "tags": ["production", "aact", "updated"]
                },
                {
                    "status": "paused",
                    "notes": "Temporarily paused for maintenance"
                },
                {
                    "max_failures": 5
                }
            ]
        }
    }


async def handler(
    form: UpdateRecurringRunForm,
    db: DBSession,
) -> StandardResponse:
    """
    Update an existing recurring run
    
    Args:
        form: Update form with new values
        db: Database session
        
    Returns:
        StandardResponse with updated recurring run data
    """
    try:
        # 1. Get existing recurring run
        result = await db.execute(
            select(PipelineRecurringRun)
            .where(PipelineRecurringRun.id == form.recurring_run_id)
        )
        recurring_run: PipelineRecurringRun = result.scalar_one_or_none()
        
        if not recurring_run:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Recurring run {form.recurring_run_id} not found"
            )
        
        # Fetch pipeline separately
        pipeline_result = await db.execute(
            select(PipelineDefinition)
            .where(PipelineDefinition.pipeline_id == recurring_run.pipeline_id)
        )
        pipeline = pipeline_result.scalar_one_or_none()
        
        if not pipeline:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Pipeline {recurring_run.pipeline_id} not found"
            )
        
        # TODO: Add permission check

        parameter_store_path = pipeline.ecs_params
        ecs_helper = ECSFargateHelper()
            
        if not parameter_store_path:
            logger.error(f"No parameter store path found for pipeline {form.pipeline_id}. Pipeline run created but not executed.")
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Pipeline '{form.pipeline_id}' has no ecs params"
            )
        
        # Retrieve task definition info from parameter store
        cluster_info = await ecs_helper.get_cluster_info(parameter_store_path)

        if not cluster_info.tasks:
            logger.error(f'No task definition found: {form.pipeline_id}')
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Pipeline '{form.pipeline_id}' has no task definitions"
            )
        else:
            if len(cluster_info.tasks.keys()) > 1:
                logger.warning(f'Multiple task definitions found for pipeline {form.pipeline_id}. Using the first one.')
                # TODO: need to implement the case when the cluster has multiple task definitions

        task_definition_info, *_ = cluster_info.tasks.values()
        
        # Track what needs to be updated in EventBridge
        schedule_changed = False
        state_changed = False
        config_changed = False
        
        # 2. Update database fields
        if form.recurring_run_name is not None:
            recurring_run.recurring_run_name = form.recurring_run_name
        
        if form.schedule_type is not None or form.schedule_expression is not None:
            if form.schedule_type:
                recurring_run.schedule_type = form.schedule_type
            if form.schedule_expression:
                validate_schedule_expression(
                    recurring_run.schedule_type.value,
                    form.schedule_expression
                )
                recurring_run.schedule_expression = form.schedule_expression
            schedule_changed = True
        
        if form.schedule_config is not None:
            recurring_run.schedule_config.update(form.schedule_config)
        
        if form.status is not None:
            if recurring_run.status != form.status:
                recurring_run.status = form.status
                state_changed = True

        if form.start_date is not None:
            recurring_run.start_date = form.start_date
            schedule_changed = True
        
        if form.end_date is not None:
            recurring_run.end_date = form.end_date
            schedule_changed = True
        
        if form.max_failures is not None:
            recurring_run.max_failures = form.max_failures
        
        if form.notify_on_failure is not None:
            recurring_run.notify_on_failure = form.notify_on_failure
        
        if form.notification_config is not None:
            recurring_run.notification_config = form.notification_config
        
        if form.tags is not None:
            recurring_run.tags = form.tags
        
        if form.notes is not None:
            recurring_run.notes = form.notes
        
        recurring_run.updated_by = form.user_id
        
        await db.commit()
        
        # 3. Update EventBridge schedule if necessary
        if schedule_changed or state_changed or config_changed:
            try:
                logger.info(f"Updating EventBridge schedule for recurring_run_id: {form.recurring_run_id}")
                
                scheduler_arn = eventbridge_helper.update_schedule(
                    schedule_name=recurring_run.scheduler_name,
                    schedule_type=recurring_run.schedule_type.value if schedule_changed else None,
                    schedule_expression=recurring_run.schedule_expression if schedule_changed else None,
                    run_config=recurring_run.schedule_config,
                    state='ENABLED' if recurring_run.status == RecurringRunStatus.ACTIVE else 'DISABLED' if state_changed else None,
                    start_date=recurring_run.start_date if schedule_changed else None,
                    end_date=recurring_run.end_date if schedule_changed else None
                )
                
                # Update schedule ARN if it changed
                if scheduler_arn != recurring_run.scheduler_arn:
                    recurring_run.scheduler_arn = scheduler_arn
                    await db.commit()
                    
            except Exception as eb_error:
                logger.error(f"Failed to update EventBridge schedule: {str(eb_error)}")
                # Don't rollback DB changes, but notify user of EventBridge issue
                return StandardResponse(
                    status=ResponseStatus.WARNING,
                    message="Recurring run updated in database, but EventBridge update failed",
                    data={
                        "recurring_run": {
                            "id": recurring_run.id,
                            "pipeline_id": recurring_run.pipeline_id,
                            "recurring_run_name": recurring_run.recurring_run_name,
                            "schedule_type": recurring_run.schedule_type.value,
                            "schedule_expression": recurring_run.schedule_expression,
                            "schedule_config": recurring_run.schedule_config,
                            "status": recurring_run.status.value,
                            "last_run_time": str(recurring_run.last_run_time) if recurring_run.last_run_time else None,
                            "start_date": str(recurring_run.start_date) if recurring_run.start_date else None,
                            "end_date": str(recurring_run.end_date) if recurring_run.end_date else None,
                            "run_owner": recurring_run.run_owner,
                            "team_info": recurring_run.team_info,
                            "default_run_config": recurring_run.default_run_config,
                            "total_runs": recurring_run.total_runs,
                            "successful_runs": recurring_run.successful_runs,
                            "failed_runs": recurring_run.failed_runs,
                            "max_failures": recurring_run.max_failures,
                            "notify_on_failure": recurring_run.notify_on_failure,
                            "notification_config": recurring_run.notification_config,
                            "tags": recurring_run.tags,
                            "notes": recurring_run.notes,
                            "created_at": str(recurring_run.created_at),
                            "updated_at": str(recurring_run.updated_at)
                        },
                        "eventbridge_error": str(eb_error)
                    }
                )
        
        await db.refresh(recurring_run)
        
        logger.info(f"Successfully updated recurring run: {form.recurring_run_id}")
        
        return StandardResponse(
            status=ResponseStatus.SUCCESS,
            message="Recurring run updated successfully",
            data={
                "id": recurring_run.id,
                "pipeline_id": recurring_run.pipeline_id,
                "recurring_run_name": recurring_run.recurring_run_name,
                "schedule_type": recurring_run.schedule_type.value,
                "schedule_expression": recurring_run.schedule_expression,
                "schedule_config": recurring_run.schedule_config,
                "status": recurring_run.status.value,
                "last_run_time": str(recurring_run.last_run_time) if recurring_run.last_run_time else None,
                "start_date": str(recurring_run.start_date) if recurring_run.start_date else None,
                "end_date": str(recurring_run.end_date) if recurring_run.end_date else None,
                "run_owner": recurring_run.run_owner,
                "team_info": recurring_run.team_info,
                "default_run_config": recurring_run.default_run_config,
                "total_runs": recurring_run.total_runs,
                "successful_runs": recurring_run.successful_runs,
                "failed_runs": recurring_run.failed_runs,
                "max_failures": recurring_run.max_failures,
                "notify_on_failure": recurring_run.notify_on_failure,
                "notification_config": recurring_run.notification_config,
                "tags": recurring_run.tags,
                "notes": recurring_run.notes,
                "created_at": str(recurring_run.created_at),
                "updated_at": str(recurring_run.updated_at)
            }
        )

    except SQLAlchemyError as dbe:
        await db.rollback()
        logger.error(f"Database error updating recurring run: {str(dbe)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Database error occurred while updating recurring run"
        )
    except Exception as e:
        await db.rollback()
        if isinstance(e, HTTPException):
            raise
        logger.error(f"Unexpected error updating recurring run: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="An error occurred while updating recurring run"
        )


if __name__ == "__main__":
    from common.utils.utils_test import test_handler

    # Test updating a recurring run
    request = UpdateRecurringRunForm(
        pipeline_id="modmed-patshcema-loader",
        recurring_run_id=1,
        user_id=47,
        recurring_run_name="Updated Test Recurring Run",
        schedule_expression="30 minutes",
        status=RecurringRunStatus.ACTIVE,
        tags=["updated", "test"],
        notes="Updated via test handler"
    )

    result = test_handler(handler, request, stage='dev')
    print(result)
