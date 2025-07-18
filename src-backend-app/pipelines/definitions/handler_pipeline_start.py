import logging
from typing import Dict, List, Optional, Tuple
from datetime import datetime, timezone
from collections import defaultdict
from fastapi import HTTPException, status
from sqlalchemy.orm import selectinload
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.future import select

from common.db.dependencies import DBSession
from common.models.api_models import StandardResponse, ResponseStatus
from common.sqlalchemy_models.operations.pipelines import (
    KitsaOperationsPipelineDefinition, 
    KitsaPipelineParameter, 
    KitsaOperationsPipelineRun,
    KitsaOperationsPipelineRunDetail,
    PipelineRunStatus,
    PipelineStageStatus
)
from common.sqlalchemy_models.user.user import User

from .forms import PipelineStartForm


logger = logging.getLogger(__name__)


def get_pipeline_handler(name: str):
    pass


async def handler_run_pipeline(
    pipeline_id: str,
    payload: PipelineStartForm,
    db: DBSession,
    user_id: Optional[int] = None
):
    try:
        # Step 1: Fetch and validate pipeline definition exists
        pipeline_result = await db.execute(
            select(KitsaOperationsPipelineDefinition)
            .options(
                selectinload(KitsaOperationsPipelineDefinition.stage_definitions),
                selectinload(KitsaOperationsPipelineDefinition.parameters)
            )
            .where(KitsaOperationsPipelineDefinition.pipeline_id == pipeline_id)
        )
        pipeline_definition = pipeline_result.scalar_one_or_none()

        if not pipeline_definition:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND, 
                detail=f'Pipeline with id {pipeline_id} not found'
            )

        # Step 2: Validate stages belong to the pipeline
        valid_stage_ids = {stage.id: stage.stage_id for stage in pipeline_definition.stage_definitions}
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

        # Step 3: Validate parameters belong to the pipeline
        valid_parameter_names = {param.id: param.name for param in pipeline_definition.parameters}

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
        parameters_result = await db.execute(
            select(KitsaPipelineParameter)
            .options(selectinload(KitsaPipelineParameter.associations))
            .where(KitsaPipelineParameter.pipeline_id == pipeline_id)
        )
        parameters = parameters_result.scalars().all()
        parameters_dict: Dict[int, Tuple[str, List[int]]] = {param.id: (param.name, [item.stage_id for item in param.associations]) for param in parameters}
        run_config = defaultdict(dict)
        for parameter in payload.parameters:
            param_name, param_stages = parameters_dict[parameter.parameter_id]
            for stage_pk in param_stages:
                if param_name in run_config[valid_stage_ids[stage_pk]]:
                    logger.warning(f'Duplicated parameter found: {param_name} for {valid_stage_ids[stage_pk]} stage.')

                run_config[valid_stage_ids[stage_pk]][param_name] = parameter.parameter_value

        pipeline_run = KitsaOperationsPipelineRun(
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
                'payload': run_config,
                'selected_stages': [valid_stage_ids[item] for item in payload.stages],
            },
            run_summary={},
            run_count=1,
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
        stage_details = []
        selected_stages = [
            stage for stage in pipeline_definition.stage_definitions 
            if stage.id in payload.stages
        ]

        # Sort by display order to maintain execution sequence
        selected_stages.sort(key=lambda x: x.display_order)

        for order, stage in enumerate(selected_stages, 1):
            # Merge stage run config with parameters
            stage_run_config = stage.stage_run_config.copy()
            stage_run_config.update(run_config[stage.stage_id])

            run_detail = KitsaOperationsPipelineRunDetail(
                run_id=pipeline_run.id,
                pipeline_stage_id=stage.id,
                pipeline_stage_key=stage.stage_id,
                pipeline_stage_name=stage.stage_name,
                stage_status=PipelineStageStatus.PENDING,
                stage_order=order,
                stage_run_config=stage_run_config,
                details=stage.details.copy(),
                run_count=1,
                notes=stage.notes,
                created_by=user_id,
                updated_by=user_id
            )

            stage_details.append(run_detail)
            db.add(run_detail)

        # Step 6: Commit the transaction
        await db.commit()

        # step 7: run the specific ECS fargate task
        # get_pipeline_handler()

        logger.info(
            f"Pipeline run created successfully: run_id={pipeline_run.id}, "
            f"pipeline_id={pipeline_id}, stages={len(stage_details)}, user_id={user_id}"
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
                "stages": [
                    {
                        "stage_id": detail.pipeline_stage_key,
                        "stage_name": detail.pipeline_stage_name,
                        "order": detail.stage_order,
                        "status": detail.stage_status.value
                    }
                    for detail in stage_details
                ]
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
