import logging

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import selectinload
from sqlalchemy.exc import SQLAlchemyError

from common.db.dependencies import DBSession
from common.models.api_models import StandardResponse, ResponseStatus
from common.sqlalchemy_models.operations.pipelines import (
    KitsaOperationsPipelineDefinition,
    KitsaOperationsPipelineRecurringRun,
    RecurringRunStatus
)
from common.utils.utils_scheduler   import eventbridge_helper
from common.utils.utils_ecs         import ECSFargateHelper

from pipelines.forms import CreateRecurringRunForm, RecurringScheduleType, validate_schedule_expression


logger = logging.getLogger(__name__)


async def handler(form: CreateRecurringRunForm, db: DBSession) -> StandardResponse:
    """
    Create a new recurring run for a pipeline definition
    
    Args:
        form: Recurring run creation form
        db: Database session
        
    Returns:
        StandardResponse with created recurring run data
    """
    try:
        # 1. Verify pipeline exists
        logger.debug(f"Verifying pipeline exists: {form.pipeline_id}")
        pipeline_result = await db.execute(
            select(KitsaOperationsPipelineDefinition).options(
                selectinload(KitsaOperationsPipelineDefinition.recurring_runs)
            )
            .where(KitsaOperationsPipelineDefinition.pipeline_id == form.pipeline_id)
        )
        pipeline = pipeline_result.scalar_one_or_none()
        
        if not pipeline:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Pipeline '{form.pipeline_id}' not found"
            )
        
        if pipeline.recurring_runs:
            logger.warning(f"Pipeline '{form.pipeline_id}' already has recurring runs.")
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Pipeline '{form.pipeline_id}' has existing recurring runs"
            )
        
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
        
        # 2. Validate schedule expression format based on schedule type
        validate_schedule_expression(form.schedule_type.value, form.schedule_expression)
        
        # 3. Create recurring run record in database
        logger.debug("Creating recurring run database record")
        recurring_run = KitsaOperationsPipelineRecurringRun(
            pipeline_id=form.pipeline_id,
            recurring_run_name=form.recurring_run_name,
            schedule_type=form.schedule_type,
            schedule_expression=form.schedule_expression,
            schedule_config=form.schedule_config or {},
            status=RecurringRunStatus.ACTIVE if form.enabled else RecurringRunStatus.PAUSED,
            run_owner=form.user_id,
            team_info=form.team_info or [],
            start_date=form.start_date,
            end_date=form.end_date,
            max_failures=form.max_failures,
            notify_on_failure=form.notify_on_failure,
            notification_config=form.notification_config or {},
            tags=form.tags or [],
            notes=form.notes,
            created_by=form.user_id,
            updated_by=form.user_id
        )
        
        db.add(recurring_run)
        await db.commit()
        await db.refresh(recurring_run)
        
        # 4. Create EventBridge schedule
        try:
            logger.info(f"Creating EventBridge schedule for recurring_run_id: {recurring_run.id}")
            recurring_run.schedule_config.update({
                "PIPELINE_ID": form.pipeline_id,
                'RECURRING_RUN_ID': str(recurring_run.id)
            })
            scheduler_arn = eventbridge_helper.create_schedule(
                schedule_name=recurring_run.scheduler_name,
                schedule_type=form.schedule_type.value,
                schedule_expression=form.schedule_expression,
                ecs_cluster_name=cluster_info.name,
                ecs_task_definition_arn=task_definition_info.task_definition_arn,
                container_name=task_definition_info.container_name,
                run_config=recurring_run.schedule_config,
                start_date=form.start_date,
                end_date=form.end_date,
                state='ENABLED' if form.enabled else 'DISABLED'
            )
            
            # 5. Store schedule ARN in database
            recurring_run.scheduler_arn = scheduler_arn
            await db.commit()
            await db.refresh(recurring_run)
            
            logger.info(f"Successfully created recurring run: {recurring_run.id}")
            
            return StandardResponse(
                status=ResponseStatus.SUCCESS,
                message="Recurring run created successfully",
                data={
                    "id": recurring_run.id,
                    "pipeline_id": recurring_run.pipeline_id,
                    "recurring_run_name": recurring_run.recurring_run_name,
                    "schedule_type": recurring_run.schedule_type.value,
                    "schedule_expression": recurring_run.schedule_expression,
                    "status": recurring_run.status.value,
                    "start_date": str(recurring_run.start_date) if recurring_run.start_date else None,
                    "end_date": str(recurring_run.end_date) if recurring_run.end_date else None,
                    "default_run_config": recurring_run.default_run_config,
                    "notify_on_failure": recurring_run.notify_on_failure,
                    "max_failures": recurring_run.max_failures,
                    "total_runs": recurring_run.total_runs,
                    "successful_runs": recurring_run.successful_runs,
                    "failed_runs": recurring_run.failed_runs,
                    "tags": recurring_run.tags,
                    "notes": recurring_run.notes,
                    "created_at": str(recurring_run.created_at),
                    "updated_at": str(recurring_run.updated_at)
                }
            )
            
        except Exception as eb_error:
            # Rollback database if EventBridge creation fails
            logger.error(f"EventBridge schedule creation failed: {str(eb_error)}")
            await db.delete(recurring_run)
            await db.commit()
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail=f"Failed to create EventBridge schedule: {str(eb_error)}"
            )
    
    except SQLAlchemyError as dbe:
        await db.rollback()
        logger.error(f"Database error creating recurring run: {str(dbe)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Database error occurred while creating recurring run"
        )
    except Exception as e:
        await db.rollback()
        if isinstance(e, HTTPException):
            raise
        logger.error(f"Unexpected error creating recurring run: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="An error occurred while creating recurring run"
        )


if __name__ == "__main__":
    from common.utils.utils_test import test_handler

    request = CreateRecurringRunForm(
        recurring_run_name="Test Recurring Run",
        schedule_type=RecurringScheduleType.INTERVAL.value,
        schedule_expression="15 minutes",
        pipeline_id="modmed-patshcema-loader",
        user_id=47,
    )

    result = test_handler(handler, request, stage='dev')
    print(result)
