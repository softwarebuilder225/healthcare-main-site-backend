import logging
from fastapi import HTTPException, status
from sqlalchemy.future import select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy import func, desc
from pydantic import BaseModel, Field

from common.db.dependencies import DBSession
from common.models.api_models import StandardResponse, ResponseStatus
from common.utils.pagination import get_pagination_dict
from common.sqlalchemy_models.ehr.patschema import MyVolunteersQueries

# Set up logging
logger = logging.getLogger(__name__)
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)


class GetVolunteerQueriesForm(BaseModel):
    """Request parameters for listing volunteer queries"""
    user_id: int = Field(..., description="User ID making the request")
    org_id: int = Field(..., description="Organization ID")
    page: int = Field(0, ge=0, description="Page number (0-based indexing)")
    limit: int = Field(25, gt=0, le=100, description="Results per page")
    
    model_config = {
        "json_schema_extra": {
            "example": {
                "user_id": 1,
                "org_id": 1,
                "page": 0,
                "limit": 25
            }
        }
    }


async def get_volunteer_queries(form: GetVolunteerQueriesForm, db: DBSession):
    """
    Get list of saved volunteer queries with pagination
    """
    # Build query
    query = select(
        MyVolunteersQueries.id,
        MyVolunteersQueries.query_title,
        MyVolunteersQueries.query,
        MyVolunteersQueries.query_display
    ).where(
        MyVolunteersQueries.org_id == form.org_id
    ).order_by(
        desc(MyVolunteersQueries.updated_at)
    )

    # Get total count before pagination
    count_query = select(func.count()).select_from(
        query.subquery()
    )
    count_result = await db.execute(count_query)
    total_count = count_result.scalar()

    # Apply pagination
    query = query.offset(form.page * form.limit).limit(form.limit)

    # Execute query
    result = await db.execute(query)
    queries = result.all()

    # Format response data
    queries_data = [
        {
            "id": q.id,
            "query_title": q.query_title,
            "query": q.query,
            "query_display": q.query_display
        }
        for q in queries
    ]

    # Get pagination metadata
    pagination = get_pagination_dict(
        total_count=total_count,
        page=form.page,
        limit=form.limit
    )

    return {
        "queries": queries_data,
        "pagination": pagination
    }


async def handler(form: GetVolunteerQueriesForm, db: DBSession):
    """
    Get list of saved volunteer queries.
    Returns paginated list of queries for the specified organization.
    """
    try:
        result = await get_volunteer_queries(form, db)
        
        return StandardResponse(
            status=ResponseStatus.SUCCESS,
            message="Volunteer queries retrieved successfully",
            data=result
        )
            
    except SQLAlchemyError as dbe:
        logger.error(f"Database error retrieving volunteer queries: {str(dbe)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Database error occurred while retrieving volunteer queries"
        )
    except Exception as e:
        if isinstance(e, HTTPException):
            raise
        logger.error(f"Unexpected error retrieving volunteer queries: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="An error occurred retrieving volunteer queries"
        )


if __name__ == "__main__":
    from common.utils.utils_test import test_handler

    request = GetVolunteerQueriesForm(
        user_id=1,
        org_id=1,
        page=0,
        limit=25
    )
    
    result = test_handler(handler, request, stage='dev')
    print(result)
