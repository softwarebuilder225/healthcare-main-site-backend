import logging
from typing import Dict, List, Optional, Tuple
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
from common.utils.utils_ecs import ECSFargateHelper, FargateTaskRequest

from common.models.pipeline_models import ParameterValueForm, ResourceConfig

logger = logging.getLogger(__name__)


class PipelineRerunForm(BaseModel):
    """Form for rerunning an existing pipeline run with custom parameters"""
    
    run_id          : Optional[int]             = Field(default=None, description="ID of the pipeline run to rerun")
    user_id         : Optional[int]             = Field(default=None, description="ID of the user initiating the rerun")
    
    stages          : Optional[List[int]]       = Field(default=None, description="List of stage keys to run. If None, runs all original stages")
    resource_config : ResourceConfig            = Field(description="Resource configuration for the rerun")
    parameters      : List[ParameterValueForm]  = Field(default_factory=list, description="Updated parameter values for the rerun")

    notify_on_failure   : Optional[bool]        = Field(default=None, description="Override notification on failure setting")
    notify_on_success   : Optional[bool]        = Field(default=None, description="Override notification on success setting")

    tags            : Optional[List[str]]       = Field(default=None, description="Additional tags for the rerun")
    notes           : Optional[str]             = Field(default=None, description="Notes for the rerun")
    
    model_config = {
        "json_schema_extra": {
            "example": {
                "stages": [1, 2],
                "resource_config": {
                    "cpu": "512",
                    "memory": "1024"
                },
                "parameters": [
                    {
                        "parameter_id": 1,
                        "parameter_value": "updated_value"
                    }
                ],
                "notify_on_failure": True,
                "notes": "Rerun with updated parameters"
            }
        }
    }


async def handler_rerun_pipeline(
    form: PipelineRerunForm,
    db: DBSession,
) -> StandardResponse:
    ecs_helper = ECSFargateHelper()

    try:
        # Step 1: Fetch and validate existing pipeline run
        pipeline_run_result = await db.execute(
            select(PipelineRun)
            .where(PipelineRun.id == form.run_id)
        )
        pipeline_run = pipeline_run_result.scalar_one_or_none()

        if not pipeline_run:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f'Pipeline run with id {form.run_id} not found'
            )
        
        # Fetch run details separately
        run_details_result = await db.execute(
            select(PipelineRunDetail)
            .where(PipelineRunDetail.run_id == form.run_id)
        )
        run_details = run_details_result.scalars().all()

        # Step 2: Fetch the pipeline definition
        pipeline_result = await db.execute(
            select(PipelineDefinition)
            .where(PipelineDefinition.pipeline_id == pipeline_run.pipeline_id)
        )
        pipeline_definition = pipeline_result.scalar_one_or_none()

        if not pipeline_definition:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f'Pipeline definition for run {form.run_id} not found'
            )
        
        # Fetch stage definitions separately
        stage_defs_result = await db.execute(
            select(PipelineStageDefinition)
            .where(PipelineStageDefinition.pipeline_id == pipeline_run.pipeline_id)
        )
        stage_definitions = stage_defs_result.scalars().all()
        
        # Fetch parameters separately
        params_result = await db.execute(
            select(PipelineParameter)
            .where(PipelineParameter.pipeline_id == pipeline_run.pipeline_id)
        )
        parameters = params_result.scalars().all()

        # Step 3: Validate stages belong to the pipeline
        valid_stage_ids = {stage.id: stage.stage_id for stage in stage_definitions}
        existing_stage_details = {detail.pipeline_stage_id: detail for detail in run_details}

        if form.stages:
            invalid_stages = set(form.stages) - set(valid_stage_ids.keys())
            if invalid_stages:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail=f'Invalid stages for pipeline {pipeline_run.pipeline_id}: {list(invalid_stages)}'
                )
            selected_stage_ids = form.stages
        else:
            # If no stages specified, use all existing stages from the original run
            selected_stage_ids = list(existing_stage_details.keys())

        # Step 4: Handle parameters - merge with existing run parameters
        valid_parameter_ids = {param.id: param.name for param in parameters}

        # Start with existing run's parameter configuration
        existing_payload = pipeline_run.run_config.get('payload', {})

        # Validate new parameters
        if form.parameters:
            provided_parameter_ids = set([item.parameter_id for item in form.parameters])
            invalid_parameters = provided_parameter_ids - set(valid_parameter_ids.keys())
            if invalid_parameters:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail=f'Invalid parameters for pipeline {pipeline_run.pipeline_id}: {list(invalid_parameters)}'
                )

        parameter_ids = [p.id for p in parameters]
        associations_result = await db.execute(
            select(PipelineStageParameterAssociation)
            .where(PipelineStageParameterAssociation.parameter_id.in_(parameter_ids))
        )
        all_associations = associations_result.scalars().all()

        param_to_stages_map: Dict[int, List[int]] = defaultdict(list)
        for assoc in all_associations:
            param_to_stages_map[assoc.parameter_id].append(assoc.stage_id)

        parameters_dict: Dict[int, Tuple[str, List[int]]] = {
            param.id: (param.name, param_to_stages_map.get(param.id, [])) 
            for param in parameters
        }

        # Start with existing configuration and apply updates
        run_config = defaultdict(dict)
        for stage_key, stage_params in existing_payload.items():
            run_config[stage_key] = stage_params.copy()

        # Apply parameter updates
        for parameter in form.parameters:
            param_name, param_stage_ids = parameters_dict[parameter.parameter_id]

            if param_stage_ids:
                for stage_pk in param_stage_ids:
                    stage_key = valid_stage_ids.get(stage_pk)
                    if stage_key:
                        if stage_key not in run_config:
                            run_config[stage_key] = {}

                        if param_name in run_config[stage_key]:
                            logger.info(f'Updating parameter {param_name} for {stage_key} stage in rerun.')
                        run_config[stage_key][param_name] = parameter.parameter_value
            else:
                if 'common' not in run_config:
                    run_config['common'] = {}

                if param_name in run_config['common']:
                    logger.info(f'Updating common parameter {param_name} in rerun.')
                run_config['common'][param_name] = parameter.parameter_value

        # Step 5: Update existing pipeline run record
        current_time = datetime.now(timezone.utc)

        # Reset and update pipeline run for rerun
        pipeline_run.status = PipelineRunStatus.INITIATED
        pipeline_run.started_at = current_time
        pipeline_run.completed_at = None
        pipeline_run.error_details = None
        pipeline_run.run_count += 1
        pipeline_run.updated_by = form.user_id
        
        # FIXED: Properly handle JSONB updates (ensure run_config is a dict, not defaultdict)
        pipeline_run.run_config = {
            **pipeline_run.run_config,  # Preserve existing keys
            'resource_config': {
                'cpu': form.resource_config.cpu,
                'memory': form.resource_config.memory
            },
            'payload': dict(run_config),  # Convert defaultdict to dict
            'selected_stages': [valid_stage_ids[stage_id] for stage_id in selected_stage_ids],
            'last_rerun_at': current_time.isoformat(),
            'rerun_by': form.user_id
        }

        # Update notification and metadata settings if provided
        if form.notify_on_failure is not None:
            pipeline_run.notify_on_failure = form.notify_on_failure
        if form.notify_on_success is not None:
            pipeline_run.notify_on_success = form.notify_on_success
        if form.tags:
            # Merge new tags with existing ones, avoiding duplicates
            existing_tags = set(pipeline_run.tags or [])
            new_tags = set(form.tags)
            pipeline_run.tags = list(existing_tags.union(new_tags))
        if form.notes:
            pipeline_run.notes = f"{pipeline_run.notes or ''}\n[Rerun #{pipeline_run.run_count}] {form.notes}".strip()

        # Step 6: Build a mapping of stage definitions by ID for easy lookup
        stage_definitions_by_id = {stage.id: stage for stage in stage_definitions}

        # Get selected stages and sort by display order
        selected_stages = [
            stage_definitions_by_id[stage_id] 
            for stage_id in selected_stage_ids 
            if stage_id in stage_definitions_by_id
        ]
        selected_stages.sort(key=lambda x: x.display_order)

        stage_details_to_run = []
        
        # Reset status for all existing stage details first
        for stage_detail in run_details:
            stage_detail.stage_status = PipelineStageStatus.SKIPPED
            stage_detail.started_at = None
            stage_detail.completed_at = None
            stage_detail.updated_by = form.user_id

        # Update selected stages for execution
        for order, stage in enumerate(selected_stages, 1):
            existing_detail = existing_stage_details.get(stage.id)
            
            # FIXED: Properly merge stage run config
            stage_run_config = stage.stage_run_config.copy() if stage.stage_run_config else {}
            stage_run_config.update(run_config.get('common', {}))
            stage_run_config.update(run_config.get(stage.stage_id, {}))
            
            if existing_detail:
                # Update existing stage detail
                existing_detail.stage_status = PipelineStageStatus.PENDING
                existing_detail.stage_order = order
                existing_detail.started_at = None
                existing_detail.completed_at = None
                existing_detail.run_count += 1
                existing_detail.stage_run_config = stage_run_config  # FIXED: Assign merged config
                existing_detail.updated_by = form.user_id

                stage_details_to_run.append(existing_detail)
            else:
                # Create new stage detail if it doesn't exist (edge case)
                new_detail = PipelineRunDetail(
                    run_id=pipeline_run.id,
                    pipeline_stage_id=stage.id,
                    pipeline_stage_key=stage.stage_id,
                    pipeline_stage_name=stage.stage_name,
                    stage_status=PipelineStageStatus.PENDING,
                    stage_order=order,
                    stage_run_config=stage_run_config,
                    details=stage.details.copy() if stage.details else {},
                    run_count=1,
                    notes=stage.notes,
                    created_by=form.user_id,
                    updated_by=form.user_id
                )

                stage_details_to_run.append(new_detail)
                db.add(new_detail)

        # Step 7: Commit the transaction
        await db.commit()

        # Step 8: Initialize ECS Fargate task execution
        try:
            parameter_store_path = pipeline_definition.ecs_params
            
            if not parameter_store_path:
                logger.error(f"No parameter store path found for pipeline {pipeline_run.pipeline_id}. Pipeline rerun failed.")
                pipeline_run.status = PipelineRunStatus.FAILED
                # FIXED: Properly update JSONB field
                current_summary = pipeline_run.run_summary or {}
                current_summary.update({
                    "message": "Pipeline rerun failed - no ECS task configuration found",
                    "requires_manual_execution": True,
                    "rerun_attempt": pipeline_run.run_count
                })
                pipeline_run.run_summary = current_summary
                await db.commit()
            else:
                # Retrieve task definition info from parameter store
                cluster_info = await ecs_helper.get_cluster_info(parameter_store_path)

                if not cluster_info.tasks:
                    logger.error(f'No task definition found: {pipeline_run.pipeline_id}')
                    pipeline_run.status = PipelineRunStatus.FAILED
                    # FIXED: Properly update JSONB field
                    current_summary = pipeline_run.run_summary or {}
                    current_summary.update({
                        "message": f'No task definition found: {pipeline_run.pipeline_id}',
                        "requires_manual_execution": True,
                        "rerun_attempt": pipeline_run.run_count
                    })
                    pipeline_run.run_summary = current_summary
                    await db.commit()
                else:
                    if len(cluster_info.tasks.keys()) > 1:
                        logger.warning(f'Multiple task definitions found for pipeline {pipeline_run.pipeline_id}. Using the first one.')
                        # TODO: need to implement the case when the cluster has multiple task definitions

                    task_definition_info, *_ = cluster_info.tasks.values()
                    
                    # Create Fargate task request
                    fargate_request = FargateTaskRequest(
                        cluster_name=cluster_info.name,
                        pipeline_id=pipeline_run.pipeline_id,
                        cpu=form.resource_config.cpu,
                        memory=form.resource_config.memory,
                        stages=[stage.pipeline_stage_key for stage in stage_details_to_run],
                        run_id=pipeline_run.id,
                        task_definition_info=task_definition_info,
                        run_config=pipeline_run.run_config
                    )

                    # Start the Fargate task
                    task_arn = await ecs_helper.start_fargate_task(fargate_request)

                    # Update pipeline run with task information and status
                    pipeline_run.status = PipelineRunStatus.QUEUED
                    # FIXED: Properly update JSONB field
                    current_summary = pipeline_run.run_summary or {}
                    current_summary.update({
                        "ecs_task_arn": task_arn,
                        "task_definition_arn": task_definition_info.task_definition_arn,
                        "container_name": task_definition_info.container_name,
                        "started_by_api": True,
                        "rerun_task_started": True,
                        "rerun_attempt": pipeline_run.run_count
                    })
                    pipeline_run.run_summary = current_summary

                    # Update the first stage to queued status
                    if stage_details_to_run:
                        stage_details_to_run[0].stage_status = PipelineStageStatus.QUEUED
                    
                    await db.commit()

                    logger.info(f"Fargate task started successfully for pipeline rerun {pipeline_run.id} (attempt #{pipeline_run.run_count}): {task_arn}")

        except ValueError as e:
            # Handle parameter store or validation errors
            logger.error(f"Configuration error starting Fargate task for rerun: {str(e)}")
            pipeline_run.status = PipelineRunStatus.FAILED
            pipeline_run.error_details = {
                "error_type": "configuration_error",
                "error_message": str(e),
                "failed_at": "rerun_task_startup",
                "rerun_attempt": pipeline_run.run_count
            }
            pipeline_run.completed_at = datetime.now(timezone.utc)
            await db.commit()
            
        except Exception as e:
            # Handle unexpected errors in task execution
            logger.error(f"Unexpected error starting Fargate task for rerun: {str(e)}")
            pipeline_run.status = PipelineRunStatus.FAILED
            pipeline_run.error_details = {
                "error_type": "execution_error", 
                "error_message": str(e),
                "failed_at": "rerun_task_startup",
                "rerun_attempt": pipeline_run.run_count
            }
            pipeline_run.completed_at = datetime.now(timezone.utc)
            await db.commit()

        logger.info(
            f"Pipeline rerun processed successfully: run_id={pipeline_run.id}, "
            f"pipeline_id={pipeline_run.pipeline_id}, attempt={pipeline_run.run_count}, "
            f"stages={len(stage_details_to_run)}, status={pipeline_run.status.value}, user_id={form.user_id}"
        )

        return StandardResponse(
            status=ResponseStatus.SUCCESS,
            message="Pipeline rerun initiated successfully",
            data={
                "run_id": pipeline_run.id,  # Same run ID
                "pipeline_id": pipeline_run.pipeline_id,
                "pipeline_name": pipeline_run.pipeline_name,
                "status": pipeline_run.status.value,
                "started_at": pipeline_run.started_at.isoformat(),
                "run_count": pipeline_run.run_count,  # Incremented count
                "stages_count": len(stage_details_to_run),
                "ecs_task_arn": pipeline_run.run_summary.get("ecs_task_arn") if pipeline_run.run_summary else None,
                "stages": [
                    {
                        "stage_id": detail.pipeline_stage_key,
                        "stage_name": detail.pipeline_stage_name,
                        "order": detail.stage_order,
                        "status": detail.stage_status.value
                    }
                    for detail in stage_details_to_run
                ],
                "rerun_info": {
                    "is_rerun": True,
                    "attempt_number": pipeline_run.run_count,
                    "previous_attempts": len(pipeline_run.run_summary.get('rerun_history', [])) if pipeline_run.run_summary else 0,
                    "resource_config": {
                        "cpu": form.resource_config.cpu,
                        "memory": form.resource_config.memory
                    },
                    "updated_parameters_count": len(form.parameters),
                    "selected_stages_count": len(selected_stage_ids),
                    "total_available_stages": len(valid_stage_ids)
                },
                "error_details": pipeline_run.error_details
            }
        )

    except HTTPException:
        # Re-raise HTTP exceptions as-is
        raise
    except SQLAlchemyError as e:
        logger.error(f"Database error in pipeline rerun: {str(e)}")
        await db.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Database error occurred while processing pipeline rerun"
        )
    except Exception as e:
        logger.error(f"Unexpected error in pipeline rerun: {str(e)}")
        await db.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="An unexpected error occurred while processing pipeline rerun"
        )


if __name__ == "__main__":
    from common.utils.utils_test import test_handler
    
    # Test rerunning a pipeline with updated parameters
    test_request = PipelineRerunForm(
        run_id=1,
        user_id=47,
        stages=[1, 2],  # Run only stages 1 and 2
        resource_config=ResourceConfig(
            cpu="1024",
            memory="2048"
        ),
        parameters=[
            ParameterValueForm(
                parameter_id=1,
                parameter_value="updated_test_value"
            )
        ],
        notify_on_failure=True,
        tags=["rerun-test"],
        notes="Test rerun from handler"
    )

    result = test_handler(handler_rerun_pipeline, test_request, stage='dev')
    print(result)
