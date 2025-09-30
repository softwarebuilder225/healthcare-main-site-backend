import logging
from pydantic import BaseModel
from typing import Dict, Optional, List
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
            selectinload(KitsaOperationsPipelineDefinition.stage_definitions),
            selectinload(KitsaOperationsPipelineDefinition.parameters)
            .selectinload(KitsaPipelineParameter.associations)
            .selectinload(KitsaStageParameterAssociation.stage)
        )
        .where(KitsaOperationsPipelineDefinition.pipeline_id.in_(pipeline_ids))
    )
    pipeline_definitions = {
        pd.pipeline_id: pd for pd in pipeline_defs_result.scalars().all()
    }

    parameter_dict: Dict[str, List[dict]] = {}

    for pipeline_id, pipeline_data in pipeline_definitions.items():
        stage_map = {
            stage.id: {
                "id": stage.id, 
                "stage_id": stage.stage_id,
                "stage_name": stage.stage_name
            } 
            for stage in pipeline_data.stage_definitions
        }

        parameter_dict[pipeline_id] = [
            {
                'id': item.id,
                'name': item.name,
                'param_type': item.param_type.value,
                'choices': item.choices,
                'default': item.default, # TODO: need to replaced with value from run_config
                'stages': [stage_map[assoc.stage_id] for assoc in item.associations]
            } for item in pipeline_data.parameters]

    # Build the response
    runs_data = []
    for run in pipeline_runs:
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
            "pagination": get_pagination_dict(total_count=total, page=page, limit=limit)
        }
    )
