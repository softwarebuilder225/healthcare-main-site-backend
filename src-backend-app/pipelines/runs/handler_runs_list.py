import logging
from pydantic import BaseModel, Field
from typing import Dict, Optional, List
from sqlalchemy import select, func, or_
from sqlalchemy.orm import joinedload

from common.db.dependencies import DBSession
from common.models.api_models import StandardResponse, ResponseStatus
from common.utils.pagination import get_pagination_dict
from common.sqlalchemy_models.operations.pipelines import (
    PipelineDefinition, PipelineStageParameterAssociation,
    PipelineStageDefinition, PipelineParameter,
    PipelineRun, PipelineRunDetail
)

logger = logging.getLogger(__name__)


class ListPipelineRunsRequest(BaseModel):
    """Request model for listing pipeline runs"""
    keyword: Optional[str] = Field(default=None, description="Keyword to filter pipeline runs by ID or name")
    page: int = Field(default=0, ge=0, description="Page number (0-based indexing)")
    limit: int = Field(default=20, ge=1, le=100, description="Number of results per page")


async def handler_pipeline_run_list(
    request: ListPipelineRunsRequest,
    db: DBSession,
) -> StandardResponse:
    """List pipeline runs with filtering and include stages and parameters"""

    # Build the main query for pipeline runs
    query = select(PipelineRun)

    # Handle keyword filtering with proper joins
    if request.keyword:
        # Create a subquery that joins with run_details for keyword filtering
        subquery = select(PipelineRun.id).distinct()
        
        # Join with run_details for stage-level filtering
        subquery = subquery.outerjoin(PipelineRunDetail)
        
        # Apply keyword filters
        subquery = subquery.where(or_(
            PipelineRun.pipeline_id.ilike(f"%{request.keyword}%"),
            PipelineRun.pipeline_name.ilike(f"%{request.keyword}%"),
            PipelineRunDetail.pipeline_stage_key.ilike(f"%{request.keyword}%"),
            PipelineRunDetail.pipeline_stage_name.ilike(f"%{request.keyword}%"),
        ))
        
        # Filter main query using the subquery
        query = query.where(PipelineRun.id.in_(subquery))

    # Get total count
    count_query = select(func.count()).select_from(query.subquery())
    total = await db.scalar(count_query)

    # Apply ordering and pagination
    query = query.order_by(PipelineRun.started_at.desc())
    query = query.offset((max(request.page, 0)) * request.limit).limit(request.limit)

    # Execute the query
    result = await db.execute(query)
    pipeline_runs = result.scalars().all()

    # Get unique pipeline_ids to fetch parameter definitions and run details
    pipeline_ids = list(set(run.pipeline_id for run in pipeline_runs))
    run_ids = [run.id for run in pipeline_runs]
    
    # Fetch run details for all runs in batch
    run_details_result = await db.execute(
        select(PipelineRunDetail)
        .where(PipelineRunDetail.run_id.in_(run_ids))
        .order_by(PipelineRunDetail.stage_order)
    )
    all_run_details = run_details_result.scalars().all()
    
    # Group run details by run_id
    run_details_map = {}
    for detail in all_run_details:
        if detail.run_id not in run_details_map:
            run_details_map[detail.run_id] = []
        run_details_map[detail.run_id].append(detail)
    
    # Fetch pipeline definitions with parameters for all runs
    pipeline_defs_result = await db.execute(
        select(PipelineDefinition)
        .where(PipelineDefinition.pipeline_id.in_(pipeline_ids))
    )
    pipeline_definitions = {
        pd.pipeline_id: pd for pd in pipeline_defs_result.scalars().all()
    }
    
    # Fetch stage definitions for all pipelines
    stage_defs_result = await db.execute(
        select(PipelineStageDefinition)
        .where(PipelineStageDefinition.pipeline_id.in_(pipeline_ids))
    )
    all_stage_defs = stage_defs_result.scalars().all()
    
    # Group stages by pipeline_id
    stages_map = {}
    for stage in all_stage_defs:
        if stage.pipeline_id not in stages_map:
            stages_map[stage.pipeline_id] = []
        stages_map[stage.pipeline_id].append(stage)
    
    # Fetch parameters with associations for all pipelines
    params_result = await db.execute(
        select(PipelineParameter)
        .options(joinedload(PipelineParameter.associations).joinedload(PipelineStageParameterAssociation.stage))
        .where(PipelineParameter.pipeline_id.in_(pipeline_ids))
    )
    all_params = params_result.unique().scalars().all()
    
    # Group parameters by pipeline_id
    params_map = {}
    for param in all_params:
        if param.pipeline_id not in params_map:
            params_map[param.pipeline_id] = []
        params_map[param.pipeline_id].append(param)

    parameter_dict: Dict[str, List[dict]] = {}

    for pipeline_id in pipeline_ids:
        pipeline_stages = stages_map.get(pipeline_id, [])
        pipeline_params = params_map.get(pipeline_id, [])
        
        stage_map = {
            stage.id: {
                "id": stage.id, 
                "stage_id": stage.stage_id,
                "stage_name": stage.stage_name
            } 
            for stage in pipeline_stages
        }

        parameter_dict[pipeline_id] = [
            {
                'id': item.id,
                'name': item.name,
                'param_type': item.param_type.value,
                'choices': item.choices,
                'default': item.default, # TODO: need to replaced with value from run_config
                'stages': [stage_map[assoc.stage_id] for assoc in item.associations if assoc.stage_id in stage_map]
            } for item in pipeline_params]

    # Build the response
    runs_data = []
    for run in pipeline_runs:
        # Build stages data from run_details
        stages_data = []
        run_details_list = run_details_map.get(run.id, [])
        for detail in run_details_list:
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
        original_payload = run.run_config.get('payload', {})
        parameters = []
        for param in parameter_dict[run.pipeline_id]:
            temp = param.copy()
            if len(temp['stages']) > 0 and temp['stages'][0]['stage_id'] in original_payload and temp['name'] in original_payload[temp['stages'][0]['stage_id']]:
                temp['default'] = original_payload[temp['stages'][0]['stage_id']][temp['name']]
            parameters.append(temp)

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
            "parameters": parameters,
        })

    return StandardResponse(
        status=ResponseStatus.SUCCESS,
        message="Pipeline runs retrieved successfully",
        data={
            "pipeline_runs": runs_data,
            "pagination": get_pagination_dict(total_count=total, page=request.page, limit=request.limit)
        }
    )


if __name__ == "__main__":
    from common.utils.utils_test import test_handler
    
    # Test listing pipeline runs with keyword filter
    request = ListPipelineRunsRequest(
        page=0,
        limit=10
    )
    
    result = test_handler(handler_pipeline_run_list, request, stage='dev')
    print(result)
