import logging
from pydantic import BaseModel
from typing import Optional, List
from sqlalchemy import select, func, or_
from sqlalchemy.orm import selectinload, joinedload

from common.db.dependencies import DBSession
from common.models.api_models import StandardResponse, ResponseStatus
from common.utils.pagination import get_pagination_dict
from common.sqlalchemy_models.operations.pipelines import (
    KitsaOperationsPipelineDefinition, KitsaStageParameterAssociation,
    KitsaOperationsPipelineStageDefinition, KitsaPipelineParameter,
    KitsaOperationsPipelineRun, KitsaOperationsPipelineRunDetail
)

logger = logging.getLogger(__name__)


async def handler_pipeline_run_list(
    db: DBSession,
    keyword: Optional[str] = None,
    page: int = 1,
    limit: int = 20,
) -> StandardResponse:
    """List pipeline runs with filtering and include stages and parameters"""

    # Build the main query for pipeline runs with eager loading
    query = select(KitsaOperationsPipelineRun).options(
        selectinload(KitsaOperationsPipelineRun.run_details)
    )

    # Handle keyword filtering with proper joins
    if keyword:
        # Create a subquery that joins with run_details for keyword filtering
        subquery = select(KitsaOperationsPipelineRun.id).distinct()
        
        # Join with run_details for stage-level filtering
        subquery = subquery.outerjoin(KitsaOperationsPipelineRunDetail)
        
        # Apply keyword filters
        subquery = subquery.where(or_(
            KitsaOperationsPipelineRun.pipeline_id.ilike(f"%{keyword}%"),
            KitsaOperationsPipelineRun.pipeline_name.ilike(f"%{keyword}%"),
            KitsaOperationsPipelineRunDetail.pipeline_stage_key.ilike(f"%{keyword}%"),
            KitsaOperationsPipelineRunDetail.pipeline_stage_name.ilike(f"%{keyword}%"),
        ))
        
        # Filter main query using the subquery
        query = query.where(KitsaOperationsPipelineRun.id.in_(subquery))

    # Get total count
    count_query = select(func.count()).select_from(query.subquery())
    total = await db.scalar(count_query)

    # Apply ordering and pagination
    query = query.order_by(KitsaOperationsPipelineRun.started_at.desc())
    query = query.offset((max(page, 1) - 1) * limit).limit(limit)

    # Execute the query
    result = await db.execute(query)
    pipeline_runs = result.scalars().all()

    # Get unique pipeline_ids to fetch parameter definitions
    pipeline_ids = list(set(run.pipeline_id for run in pipeline_runs))
    
    # Fetch pipeline definitions with parameters for all runs
    pipeline_defs_result = await db.execute(
        select(KitsaOperationsPipelineDefinition)
        .options(
            selectinload(KitsaOperationsPipelineDefinition.parameters)
            .selectinload(KitsaPipelineParameter.associations)
            .selectinload(KitsaStageParameterAssociation.stage)
        )
        .where(KitsaOperationsPipelineDefinition.pipeline_id.in_(pipeline_ids))
    )
    pipeline_definitions = {
        pd.pipeline_id: pd for pd in pipeline_defs_result.scalars().all()
    }

    # Build the response
    runs_data = []
    for run in pipeline_runs:
        # Get pipeline definition for this run
        pipeline_def = pipeline_definitions.get(run.pipeline_id)
        
        # Build stages data from run_details
        stages_data = []
        for detail in sorted(run.run_details, key=lambda x: x.stage_order):
            stages_data.append({
                "id": detail.id,
                "pipeline_stage_id": detail.pipeline_stage_id,
                "pipeline_stage_key": detail.pipeline_stage_key,
                "pipeline_stage_name": detail.pipeline_stage_name,
                "stage_status": detail.stage_status.value,
                "stage_order": detail.stage_order,
                "started_at": detail.started_at.isoformat() if detail.started_at else None,
                "completed_at": detail.completed_at.isoformat() if detail.completed_at else None,
                "stage_run_config": detail.stage_run_config,
                "details": detail.details,
                "run_count": detail.run_count,
                "notes": detail.notes
            })

        # Build parameters data from pipeline definition
        parameters_data = []
        if pipeline_def:
            # Create a map of stage_id to stage info for this run
            run_stage_map = {
                detail.pipeline_stage_key: {
                    "id": detail.id,
                    "pipeline_stage_key": detail.pipeline_stage_key,
                    "pipeline_stage_name": detail.pipeline_stage_name,
                    "stage_order": detail.stage_order
                }
                for detail in run.run_details
            }

            # Build parameter to stages mapping
            param_to_stages = {}
            for param in pipeline_def.parameters:
                param_data = {
                    "id": param.id,
                    "name": param.name,
                    "param_type": param.param_type.value,
                    "default": param.default,
                    "choices": param.choices,
                    "description": param.description,
                    "stages": []
                }
                
                # Add stages that use this parameter (only for stages in this run)
                for assoc in param.associations:
                    stage_key = assoc.stage.stage_id  # Get stage_id from the association
                    if stage_key in run_stage_map:
                        param_data["stages"].append(run_stage_map[stage_key])
                
                parameters_data.append(param_data)

        # Extract user parameter values from run_config
        user_parameters = {}
        if run.run_config and "user_parameters" in run.run_config:
            user_parameters = run.run_config["user_parameters"]

        runs_data.append({
            "id": run.id,
            "pipeline_id": run.pipeline_id,
            "pipeline_name": run.pipeline_name,
            "recurring_run_id": run.recurring_run_id,
            "status": run.status.value,
            "started_at": run.started_at.isoformat(),
            "completed_at": run.completed_at.isoformat() if run.completed_at else None,
            "run_owner": run.run_owner,
            "team_info": run.team_info,
            "run_config": run.run_config,
            "run_summary": run.run_summary,
            "run_count": run.run_count,
            "error_details": run.error_details,
            "notify_on_failure": run.notify_on_failure,
            "notify_on_success": run.notify_on_success,
            "tags": run.tags,
            "notes": run.notes,
            "stages": stages_data,
            "parameters": parameters_data,
            "user_parameters": user_parameters  # Actual parameter values used in this run
        })

    return StandardResponse(
        status=ResponseStatus.SUCCESS,
        message="Pipeline runs retrieved successfully",
        data={
            "pipeline_runs": runs_data,
            "pagination": get_pagination_dict(total_count=total, page=page, limit=limit)
        }
    )
