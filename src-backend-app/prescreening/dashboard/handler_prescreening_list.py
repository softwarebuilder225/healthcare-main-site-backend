import logging
from fastapi import HTTPException, status
from sqlalchemy.future import select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy import and_, or_, func, desc
from typing import Optional, List
from pydantic import BaseModel, Field

from common.db.dependencies import DBSession
from common.models.api_models import StandardResponse, ResponseStatus
from common.utils.pagination import get_pagination_dict
from common.sqlalchemy_models.my_trials.prescreening.pre_screening import (
    MyPreScreening,
    PreScreeningTrialInfo,
    PreScreeningStatus
)


logger = logging.getLogger(__name__)


class GetPrescreeningsForm(BaseModel):
    """Request parameters for filtering prescreenings"""
    user_id:    int = Field(..., description="User ID making the request")
    org_id:     Optional[int]       = Field(None, description="Organization ID to filter prescreenings")

    status:     Optional[List[str]] = Field(None, description="Status filter (draft, in_progress, in_review, approved, finalized, archived)")
    tags:       Optional[List[str]] = Field(None, description="Tags filter")
    notes:      Optional[str]       = Field(None, description="Notes search text")
    trial_name: Optional[str]       = Field(None, description="Trial name/title search")

    page:   int = Field(0, ge=0, description="Page number (0-based indexing)")
    limit:  int = Field(25, gt=0, le=100, description="Results per page")

    is_admin:   Optional[bool] = Field(False, description="Flag to indicate whether if the request is for admin or not.")

    model_config = {
        "json_schema_extra": {
            "example": {
                "user_id": 1,
                "org_id": 1,
                "status": ["in_progress", "approved"],
                "tags": ["high-priority"],
                "notes": "diabetes",
                "trial_name": "Phase III",
                "page": 0,
                "limit": 25,
            }
        }
    }


async def get_trials(form: GetPrescreeningsForm, db: DBSession):
    """
    Get prescreenings with optional filters and pagination.
    """
    # Build base query - join with trial info for additional fields
    query = (
        select(
            MyPreScreening.id,
            MyPreScreening.pre_screening_uq_id,
            MyPreScreening.org_id,
            MyPreScreening.trial_identifier,
            MyPreScreening.protocol_version_name,
            MyPreScreening.status,
            MyPreScreening.notes,
            MyPreScreening.tags,
            PreScreeningTrialInfo.trial_title,
            PreScreeningTrialInfo.conditions,
            PreScreeningTrialInfo.sponsors,
        )
        .outerjoin(
            PreScreeningTrialInfo,
            MyPreScreening.id == PreScreeningTrialInfo.trial_id
        )
    )

    if form.org_id:
        query = query.where(MyPreScreening.org_id == form.org_id)

    if not form.is_admin:
        # hide archived prescreenings from non-admin users
        query = query.where(MyPreScreening.status != PreScreeningStatus.ARCHIVED.value)

    if form.status:
        # Validate status values
        valid_statuses = [e.value for e in PreScreeningStatus]
        invalid_statuses = [s for s in form.status if s not in valid_statuses]
        if invalid_statuses:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Invalid status values: {invalid_statuses}. Valid values are: {valid_statuses}"
            )
        
        query = query.where(
            MyPreScreening.status.in_(form.status)
        )

    if form.tags:
        query = query.where(MyPreScreening.tags.op('&&')(form.tags))

    if form.notes:
        query = query.where(MyPreScreening.notes.ilike(f'%{form.notes}%'))

    if form.trial_name:
        query = query.where(
            or_(
                PreScreeningTrialInfo.trial_title.ilike(f'%{form.trial_name}%'),
                MyPreScreening.trial_identifier.ilike(f'%{form.trial_name}%')
            )
        )

    # Order by ID (descending) - you might want to add a timestamp field for better ordering
    query = query.order_by(desc(MyPreScreening.id))

    # Get total count before pagination
    count_query = select(func.count()).select_from(query.subquery())
    count_result = await db.execute(count_query)
    total_count = count_result.scalar()

    query = query.offset(form.page * form.limit).limit(form.limit)

    result = await db.execute(query)
    prescreenings = result.all()

    items = []
    for item in prescreenings:
        trial_dict = {
            "id": item.id,
            "org_id": item.org_id,
            "pre_screening_uq_id": item.pre_screening_uq_id,
            "trial_identifier": item.trial_identifier,
            "protocol_version_name": item.protocol_version_name,
            "status": item.status,
            "trial_title": item.trial_title,
            "conditions": item.conditions,
            "sponsors": item.sponsors,
            "notes": item.notes,
            "tags": item.tags,
        }
        items.append(trial_dict)

    # Get pagination metadata
    pagination = get_pagination_dict(
        total_count=total_count,
        page=form.page,
        limit=form.limit
    )

    return StandardResponse(
        status=ResponseStatus.SUCCESS,
        message="Trials retrieved successfully",
        data={
            "prescreenings": items,
            "pagination": pagination
        }
    )


async def handler(form: GetPrescreeningsForm, db: DBSession):
    """
    Get prescreenings based on search parameters.
    Returns prescreenings for the specified organization with various filtering options.
    """
    try:
        if not form.is_admin and not form.org_id:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="org_id is required."
            )
        else:
            return await get_trials(form, db)

    except SQLAlchemyError as dbe:
        logger.error(f"Database error retrieving prescreenings: {str(dbe)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Database error occurred while retrieving prescreenings"
        )
    except Exception as e:
        if isinstance(e, HTTPException):
            raise
        logger.error(f"Unexpected error retrieving prescreenings: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="An error occurred retrieving prescreenings"
        )


if __name__ == "__main__":
    from common.utils.utils_test import test_handler

    request = GetPrescreeningsForm(
        user_id=47,
        org_id=881,
        status=["draft"],
        tags=["crp"],
        notes="diabetes",
        page=0,
        limit=10
    )
    
    result = test_handler(handler, request, stage='dev')
    print(result)
