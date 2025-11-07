import logging
from fastapi import HTTPException, status
from sqlalchemy.future import select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy import desc, func
from typing import Optional
from pydantic import BaseModel, Field

from common.db.dependencies import DBSession
from common.models.api_models import StandardResponse, ResponseStatus
from common.utils.pagination import get_pagination_dict
from common.sqlalchemy_models.smart_match.smart_match import SmartMatchJobs


logger = logging.getLogger(__name__)


class GetSmartMatchJobsForm(BaseModel):
    """Request parameters for filtering smart match jobs"""
    user_id: int = Field(..., description="User ID making the request")
    org_id: int = Field(..., description="Organization ID to filter jobs")
    trial_id: int = Field(..., description="Trial ID (prescreening ID) to get jobs for")
    
    status: Optional[str] = Field(None, description="Job status filter")
    
    page: int = Field(0, ge=0, description="Page number (0-based indexing)")
    limit: int = Field(25, gt=0, le=100, description="Results per page")
    
    model_config = {
        "json_schema_extra": {
            "example": {
                "user_id": 1,
                "org_id": 881,
                "trial_id": 123,
                "status": "completed",
                "page": 0,
                "limit": 25,
            }
        }
    }


async def get_smartmatch_jobs(form: GetSmartMatchJobsForm, db: DBSession):
    """
    Get smart match jobs for a specific trial with optional status filter and pagination.
    """
    # Build base query
    query = (
        select(SmartMatchJobs)
        .where(
            SmartMatchJobs.org_id == form.org_id,
            SmartMatchJobs.trial_id == form.trial_id
        )
    )
    
    # Apply status filter if provided
    if form.status:
        query = query.where(SmartMatchJobs.status == form.status)
    
    # Order by last updated timestamp descending
    query = query.order_by(desc(SmartMatchJobs.created_at))
    
    # Get total count before pagination
    count_query = select(func.count()).select_from(query.subquery())
    count_result = await db.execute(count_query)
    total_count = count_result.scalar()
    
    # Apply pagination
    query = query.offset(form.page * form.limit).limit(form.limit)
    
    # Execute query
    result = await db.execute(query)
    jobs = result.scalars().all()
    
    # Build response data
    items = []
    for job in jobs:
        job_dict = {
            'id': job.id,
            'org_id': job.org_id,
            'trial_id': job.trial_id,
            'job_id': job.job_id,
            'version_id': job.version_id,
            'status': job.status,
            'patients_identified': job.patients_identified,
            'total_patients': job.total_patients,
            'volunteer_list_names': job.volunteer_list_names,
            'status_smart_match_ocr': job.status_smart_match_ocr,
            'status_smart_match_basic': job.status_smart_match_basic,
            'status_smart_match_interim': job.status_smart_match_interim,
            'status_ehr_embed': job.status_ehr_embed,
            'status_ehr_relevant_info': job.status_ehr_relevant_info,
            'status_smart_match_llm_ex': job.status_smart_match_llm_ex,
            'status_smart_match_llm_in': job.status_smart_match_llm_in,
            'status_smart_match_post': job.status_smart_match_post,
            'status_smart_match_final': job.status_smart_match_final,
            'resource_config': job.resource_config,
            'job_owner_info': job.job_owner_info,
            'created_by': job.created_by,
            'created_at': job.created_at.strftime("%d %b %Y") if job.created_at else None,
            'updated_at': job.updated_at.strftime("%d %b %Y") if job.updated_at else None,
        }
        items.append(job_dict)
    
    # Get pagination metadata
    pagination = get_pagination_dict(
        total_count=total_count,
        page=form.page,
        limit=form.limit
    )
    
    return StandardResponse(
        status=ResponseStatus.SUCCESS,
        message="Smart match jobs retrieved successfully",
        data={
            "jobs": items,
            "total": total_count,
            "pagination": pagination
        }
    )


async def handler(form: GetSmartMatchJobsForm, db: DBSession):
    """
    Get smart match jobs for a specific trial.
    Returns paginated list of jobs with optional status filtering.
    """
    try:
        return await get_smartmatch_jobs(form, db)
            
    except SQLAlchemyError as dbe:
        logger.error(f"Database error retrieving smart match jobs: {str(dbe)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Database error occurred while retrieving smart match jobs"
        )
    except Exception as e:
        if isinstance(e, HTTPException):
            raise
        logger.error(f"Unexpected error retrieving smart match jobs: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="An error occurred retrieving smart match jobs"
        )


if __name__ == "__main__":
    from common.utils.utils_test import test_handler

    request = GetSmartMatchJobsForm(
        user_id=47,
        org_id=1,
        trial_id=1,
        # status="completed",
        page=0,
        limit=25
    )
    
    result = test_handler(handler, request, stage='dev')
    print(result)
