import logging
from typing import Optional
from fastapi import HTTPException, status
from sqlalchemy.future import select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy import and_, delete
from pydantic import BaseModel, Field

from common.db.dependencies import DBSession
from common.models.api_models import StandardResponse, ResponseStatus
from common.sqlalchemy_models.ehr.patschema import MyVolunteersQueries

# Set up logging
logger = logging.getLogger(__name__)
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)


class DeleteVolunteerQueryForm(BaseModel):
    """Request parameters for deleting a volunteer query"""
    query_id: int = Field(..., description="Query ID to delete")
    
    user_id : Optional[int] = Field(None, description="User ID making the request")
    org_id  : Optional[int] = Field(None, description="Organization ID")
    
    model_config = {
        "json_schema_extra": {
            "example": {
                "user_id": 1,
                "org_id": 1,
                "query_id": 5
            }
        }
    }


async def delete_volunteer_query(form: DeleteVolunteerQueryForm, db: DBSession):
    """
    Delete an existing saved volunteer query
    """
    # Find the query to delete
    query_result = await db.execute(
        select(MyVolunteersQueries).where(
            and_(
                MyVolunteersQueries.org_id == form.org_id,
                MyVolunteersQueries.id == form.query_id
            )
        )
    )
    existing_query = query_result.scalar_one_or_none()
    
    if not existing_query:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Query with ID {form.query_id} not found"
        )
    
    # Store query info before deletion for response
    deleted_query_info = {
        "id": existing_query.id,
        "query_title": existing_query.query_title,
        "query_display": existing_query.query_display
    }
    
    # Delete the query
    await db.delete(existing_query)
    await db.commit()
    
    return deleted_query_info


async def handler(form: DeleteVolunteerQueryForm, db: DBSession):
    """
    Delete an existing saved volunteer query.
    Returns information about the deleted query.
    """
    try:
        deleted_query = await delete_volunteer_query(form, db)
        
        return StandardResponse(
            status=ResponseStatus.SUCCESS,
            message=f"Volunteer query '{deleted_query['query_title']}' deleted successfully",
            data=deleted_query
        )
            
    except HTTPException:
        raise
    except SQLAlchemyError as dbe:
        logger.error(f"Database error deleting volunteer query: {str(dbe)}")
        await db.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Database error occurred while deleting volunteer query"
        )
    except Exception as e:
        logger.error(f"Unexpected error deleting volunteer query: {str(e)}")
        await db.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="An error occurred deleting volunteer query"
        )


if __name__ == "__main__":
    from common.utils.utils_test import test_handler

    request = DeleteVolunteerQueryForm(
        user_id=47,
        org_id=1,
        query_id=1
    )
    
    result = test_handler(handler, request, stage='dev')
    print(result)
