import logging
from typing import Dict, List, Optional, Tuple, Union
from datetime import datetime, timezone
from collections import defaultdict
from fastapi import HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.future import select

from common.db.dependencies import DBSession
from common.models.api_models import StandardResponse, ResponseStatus
from common.sqlalchemy_models.operations.pipelines import (
    PipelineDefinition, 
    PipelineStageDefinition,
    PipelineParameter, 
    PipelineStageParameterAssociation,
    PipelineRun,
    PipelineRunDetail,
    PipelineRunStatus,
    PipelineStageStatus
)
from common.sqlalchemy_models.user.user import User
from common.utils.config_settings import get_settings
from common.utils.utils_ecs import ECSFargateHelper, FargateTaskRequest

from common.models.pipeline_models import ParameterValueForm, ResourceConfig


logger = logging.getLogger(__name__)


class PipelineStartForm(BaseModel):
    stages: List[int]
    parameters: List[ParameterValueForm]
    resource_config: ResourceConfig


class StartPipelineRequest(BaseModel):
    """Request wrapper for starting a pipeline"""
    pipeline_id: str = Field(..., description="The unique identifier of the pipeline to start")
    payload: PipelineStartForm = Field(..., description="The pipeline start configuration")
    user_id: Optional[int] = Field(None, description="User ID making the request - Added by system")


async def handler_run_pipeline(
    pipeline_id: str,
    payload: PipelineStartForm,
    db: DBSession,
    user_id: Optional[int] = None
):
    ecs_helper = ECSFargateHelper()
    pipeline_run = None

    try:
        # Step 1: Fetch and validate pipeline definition exists
        pipeline_result = await db.execute(
            select(PipelineDefinition)
            .where(PipelineDefinition.pipeline_id == pipeline_id)
        )
        pipeline_definition = pipeline_result.scalar_one_or_none()

        if not pipeline_definition:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND, 
                detail=f'Pipeline with id {pipeline_id} not found'
            )

        # Fetch stages separately
        stages_result = await db.execute(
            select(PipelineStageDefinition)
            .where(PipelineStageDefinition.pipeline_id == pipeline_id)
        )
        stage_definitions = stages_result.scalars().all()

        # Step 2: Validate stages belong to the pipeline
        valid_stage_ids = {stage.id: stage.stage_id for stage in stage_definitions}
        if payload.stages:
            invalid_stages = set(payload.stages) - set(valid_stage_ids.keys())
            if invalid_stages:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail=f'Invalid stages for pipeline {pipeline_id}: {list(invalid_stages)}'
                )
        else:
            # If no stages specified, use all stages
            payload.stages = list(valid_stage_ids.keys())

        # Fetch parameters separately
        params_result = await db.execute(
            select(PipelineParameter)
            .where(PipelineParameter.pipeline_id == pipeline_id)
        )
        pipeline_parameters = params_result.scalars().all()

        # Step 3: Validate parameters belong to the pipeline
        valid_parameter_names = {param.id: param.name for param in pipeline_parameters}

        invalid_parameters = set([item.parameter_id for item in payload.parameters]) - set(valid_parameter_names.keys())
        if invalid_parameters:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f'Invalid parameters for pipeline {pipeline_id}: {list(invalid_parameters)}'
            )

        missing_parameters = set(valid_parameter_names.keys()) - set([item.parameter_id for item in payload.parameters])
        if missing_parameters:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f'Missing parameters for pipeline {pipeline_id}: {list(missing_parameters)}'
            )

        # Step 4: Create pipeline run record
        current_time = datetime.now(timezone.utc)

        # NOTE: generate the payload
        # Fetch parameter associations using JOIN
        assoc_result = await db.execute(
            select(
                PipelineParameter,
                PipelineStageParameterAssociation.stage_id
            )
            .outerjoin(
                PipelineStageParameterAssociation,
                PipelineParameter.id == PipelineStageParameterAssociation.parameter_id
            )
            .where(PipelineParameter.pipeline_id == pipeline_id)
        )
        
        # Build parameters dict with their stage associations
        parameters_dict: Dict[int, Tuple[str, List[int]]] = {}
        for param, stage_id in assoc_result.all():
            if param.id not in parameters_dict:
                parameters_dict[param.id] = (param.name, [])
            if stage_id is not None:
                parameters_dict[param.id][1].append(stage_id)
        
        task_payload = defaultdict(dict)
        for parameter in payload.parameters:
            param_name, param_stages = parameters_dict[parameter.parameter_id]
            if param_stages:
                for stage_pk in param_stages:
                    if param_name in task_payload[valid_stage_ids[stage_pk]]:
                        logger.warning(f'Duplicated parameter found: {param_name} for {valid_stage_ids[stage_pk]} stage.')

                    task_payload[valid_stage_ids[stage_pk]][param_name] = parameter.parameter_value
            else:
                task_payload['common'][param_name] = parameter.parameter_value

        pipeline_run = PipelineRun(
            pipeline_id=pipeline_definition.pipeline_id,
            pipeline_name=pipeline_definition.pipeline_name,
            status=PipelineRunStatus.INITIATED,
            started_at=current_time,
            run_owner=user_id,
            run_config={
                'resource_config': {
                    'cpu': payload.resource_config.cpu,
                    'memory': payload.resource_config.memory
                },
                'payload': task_payload,
                'selected_stages': [valid_stage_ids[item] for item in payload.stages],
            },
            run_summary={},
            run_count=0,
            notify_on_failure=getattr(payload, 'notify_on_failure', False),
            notify_on_success=getattr(payload, 'notify_on_success', False),
            tags=getattr(payload, 'tags', []),
            notes=getattr(payload, 'notes', None),
            created_by=user_id,
            updated_by=user_id
        )

        db.add(pipeline_run)
        await db.flush()  # Get the run ID

        # Step 5: Create pipeline run detail records for selected stages
        stage_details: List[PipelineRunDetail] = []
        selected_stages = [
            stage for stage in stage_definitions 
            if stage.id in payload.stages
        ]

        # Sort by display order to maintain execution sequence
        selected_stages.sort(key=lambda x: x.display_order)

        for order, stage in enumerate(selected_stages, 1):
            # Merge stage run config with parameters
            stage_run_config = stage.stage_run_config.copy()
            stage_run_config.update(task_payload.get('common', {}))
            stage_run_config.update(task_payload[stage.stage_id])

            run_detail = PipelineRunDetail(
                run_id=pipeline_run.id,
                pipeline_stage_id=stage.id,
                pipeline_stage_key=stage.stage_id,
                pipeline_stage_name=stage.stage_name,
                stage_status=PipelineStageStatus.PENDING,
                stage_order=order,
                stage_run_config=stage_run_config,
                details=stage.details.copy(),
                run_count=0,
                notes=stage.notes,
                created_by=user_id,
                updated_by=user_id
            )

            stage_details.append(run_detail)
            db.add(run_detail)

        # Step 6: Commit the transaction
        await db.commit()

        # Step 7: Initialize ECS Fargate task execution
        try:
            parameter_store_path = pipeline_definition.ecs_params
            
            if not parameter_store_path:
                logger.error(f"No parameter store path found for pipeline {pipeline_id}. Pipeline run created but not executed.")
                # Update status to indicate manual execution needed
                pipeline_run.status = PipelineRunStatus.FAILED
                pipeline_run.run_summary = {
                    "message": "Pipeline failed - no ECS task configuration found",
                    "requires_manual_execution": True
                }
                await db.commit()
            else:
                # Retrieve task definition info from parameter store
                cluster_info = await ecs_helper.get_cluster_info(parameter_store_path)

                if not cluster_info.tasks:
                    logger.error(f'No task definition found: {pipeline_id}')
                    pipeline_run.status = PipelineRunStatus.FAILED
                    pipeline_run.run_summary = {
                        "message": f'No task definition found: {pipeline_id}',
                        "requires_manual_execution": True
                    }
                    await db.commit()

                else:
                    if len(cluster_info.tasks.keys()) > 1:
                        logger.warning(f'Multiple task definitions found for pipeline {pipeline_id}. Using the first one.')
                        # TODO: need to implement the case when the cluster has multiple task definitions

                    task_definition_info, *_ = cluster_info.tasks.values()
                    # Create Fargate task request
                    fargate_request = FargateTaskRequest(
                        cluster_name=cluster_info.name,
                        pipeline_id=pipeline_id,
                        cpu=payload.resource_config.cpu,
                        memory=payload.resource_config.memory,
                        stages=[stage.pipeline_stage_key for stage in stage_details],
                        run_id=pipeline_run.id,
                        task_definition_info=task_definition_info,
                        run_config=pipeline_run.run_config
                    )

                    # Start the Fargate task
                    task_arn = await ecs_helper.start_fargate_task(fargate_request)

                    # Update pipeline run with task information and status
                    pipeline_run.status = PipelineRunStatus.QUEUED
                    pipeline_run.run_summary = {
                        "ecs_task_arn": task_arn,
                        "task_definition_arn": task_definition_info.task_definition_arn,
                        "container_name": task_definition_info.container_name,
                        "started_by_api": True
                    }

                    # Update the first stage to queued status
                    if stage_details:
                        stage_details[0].stage_status = PipelineStageStatus.QUEUED
                    
                    await db.commit()

                    logger.info(f"Fargate task started successfully for pipeline run {pipeline_run.id}: {task_arn}")

        except ValueError as e:
            # Handle parameter store or validation errors
            logger.error(f"Configuration error starting Fargate task: {str(e)}")
            pipeline_run.status = PipelineRunStatus.FAILED
            pipeline_run.error_details = {
                "error_type": "configuration_error",
                "error_message": str(e),
                "failed_at": "task_startup"
            }
            pipeline_run.completed_at = datetime.now(timezone.utc)
            await db.commit()
            
            # Don't raise the exception - return the pipeline run info with error status
            
        except Exception as e:
            # Handle unexpected errors in task execution
            logger.error(f"Unexpected error starting Fargate task: {str(e)}")
            pipeline_run.status = PipelineRunStatus.FAILED
            pipeline_run.error_details = {
                "error_type": "execution_error", 
                "error_message": str(e),
                "failed_at": "task_startup"
            }
            pipeline_run.completed_at = datetime.now(timezone.utc)
            await db.commit()

        logger.info(
            f"Pipeline run processed successfully: run_id={pipeline_run.id}, "
            f"pipeline_id={pipeline_id}, stages={len(stage_details)}, "
            f"status={pipeline_run.status.value}, user_id={user_id}"
        )

        return StandardResponse(
            status=ResponseStatus.SUCCESS,
            message="Pipeline run initiated successfully",
            data={
                "run_id": pipeline_run.id,
                "pipeline_id": pipeline_id,
                "pipeline_name": pipeline_definition.pipeline_name,
                "status": pipeline_run.status.value,
                "started_at": pipeline_run.started_at.isoformat(),
                "stages_count": len(stage_details),
                "ecs_task_arn": pipeline_run.run_summary.get("ecs_task_arn") if pipeline_run.run_summary else None,
                "stages": [
                    {
                        "stage_id": detail.pipeline_stage_key,
                        "stage_name": detail.pipeline_stage_name,
                        "order": detail.stage_order,
                        "status": detail.stage_status.value
                    }
                    for detail in stage_details
                ],
                "error_details": pipeline_run.error_details
            }
        )

    except HTTPException:
        # Re-raise HTTP exceptions as-is
        raise
    except SQLAlchemyError as e:
        logger.error(f"Database error in pipeline run creation: {str(e)}")
        await db.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Database error occurred while creating pipeline run"
        )
    except Exception as e:
        logger.error(f"Unexpected error in pipeline run creation: {str(e)}")
        await db.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="An unexpected error occurred while creating pipeline run"
        )


if __name__ == "__main__":
    from common.utils.utils_test import test_handler
    from common.models.pipeline_models import ParameterValueForm, ResourceConfig
    
    # Test starting a pipeline run
    pipeline_id = "test-pipeline-123"
    
    request = PipelineStartForm(
        stages=[1, 2],  # Stage IDs to run
        parameters=[
            ParameterValueForm(
                parameter_id=1,
                parameter_value="test_value"
            )
        ],
        resource_config=ResourceConfig(
            cpu=2048,
            memory=4096
        )
    )
    
    import asyncio
    from common.utils.utils_test import get_db_session
    
    async def test_start():
        db = await get_db_session(stage='dev')
        result = await handler_run_pipeline(
            pipeline_id=pipeline_id,
            payload=request,
            db=db,
            user_id=5
        )
        print(result)
    
    asyncio.run(test_start())
