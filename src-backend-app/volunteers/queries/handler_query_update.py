import logging
from fastapi import HTTPException, status
from sqlalchemy.future import select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy import and_
from typing import Optional, Dict, Any
from pydantic import BaseModel, Field

from common.db.dependencies import DBSession
from common.models.api_models import StandardResponse, ResponseStatus
from common.sqlalchemy_models.ehr.patschema import MyVolunteersQueries


logger = logging.getLogger(__name__)


class UpdateVolunteerQueryForm(BaseModel):
    """Request parameters for updating a volunteer query"""
    query_id        : Optional[int]             = Field(None, description="Query ID to update")

    query_title     : Optional[str]             = Field(None, min_length=1, max_length=255, description="Title of the query")
    query           : Optional[Dict[str, Any]]  = Field(None, description="Query configuration object")
    query_display   : Optional[str]             = Field(None, description="Human-readable display of the query")

    user_id : Optional[int] = Field(None, description="User ID making the request")
    org_id  : Optional[int] = Field(None, description="Organization ID")
    
    model_config = {
        "json_schema_extra": {
            "example": {
                "user_id": 1,
                "org_id": 1,
                "query_id": 5,
                "query_title": "Updated Query Title",
                "query": {
                    "conditions": [
                        {
                            "table": "patschema.my_volunteers",
                            "column": "gender",
                            "comparator": "=",
                            "value": "female"
                        }
                    ],
                    "operators": [],
                    "leftBrackets": [],
                    "rightBrackets": []
                },
                "query_display": "Female volunteers"
            }
        }
    }


async def update_volunteer_query(form: UpdateVolunteerQueryForm, db: DBSession):
    """
    Update an existing saved volunteer query
    """
    # Check if at least one field is being updated
    if form.query_title is None and form.query is None and form.query_display is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="At least one field (query_title, query, or query_display) must be provided for update"
        )
    
    # Find the query to update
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
    
    # If updating query_title, check for duplicates
    if form.query_title is not None and form.query_title != existing_query.query_title:
        duplicate_check = await db.execute(
            select(MyVolunteersQueries).where(
                and_(
                    MyVolunteersQueries.org_id == form.org_id,
                    MyVolunteersQueries.query_title == form.query_title,
                    MyVolunteersQueries.id != form.query_id
                )
            )
        )
        duplicate = duplicate_check.scalar_one_or_none()
        
        if duplicate:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"Query title '{form.query_title}' already exists. Please choose another title."
            )
    
    # Track what was updated
    updated_fields = []
    
    # Update fields if provided
    if form.query_title is not None:
        existing_query.query_title = form.query_title
        updated_fields.append('query_title')
    
    if form.query is not None:
        existing_query.query = form.query
        updated_fields.append('query')
    
    if form.query_display is not None:
        existing_query.query_display = form.query_display
        updated_fields.append('query_display')

    if updated_fields and existing_query.updated_by != form.user_id:
        existing_query.updated_by = form.user_id

    # Commit the changes
    await db.commit()
    await db.refresh(existing_query)
    
    return {
        "id": existing_query.id,
        "query_title": existing_query.query_title,
        "query": existing_query.query,
        "query_display": existing_query.query_display,
        "updated_fields": updated_fields
    }


async def handler(form: UpdateVolunteerQueryForm, db: DBSession):
    """
    Update an existing saved volunteer query.
    Returns the updated query information.
    """
    try:
        updated_query = await update_volunteer_query(form, db)
        
        return StandardResponse(
            status=ResponseStatus.SUCCESS,
            message=f"Volunteer query updated successfully. Updated fields: {', '.join(updated_query['updated_fields'])}",
            data=updated_query
        )
            
    except HTTPException:
        raise
    except SQLAlchemyError as dbe:
        logger.error(f"Database error updating volunteer query: {str(dbe)}")
        await db.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Database error occurred while updating volunteer query"
        )
    except Exception as e:
        logger.error(f"Unexpected error updating volunteer query: {str(e)}")
        await db.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="An error occurred updating volunteer query"
        )


if __name__ == "__main__":
    from common.utils.utils_test import test_handler

    sample_query = {
        "conditions": [
            {
                "table": "patschema.my_volunteers",
                "column": "age",
                "comparator": ">=",
                "value": "25"
            }
        ],
        "operators": [],
        "leftBrackets": [],
        "rightBrackets": []
    }

    request = UpdateVolunteerQueryForm(
        user_id=47,
        org_id=1,
        query_id=1,
        query_title="Updated Sample Query",
        query=sample_query,
        query_display="Volunteers aged 25 and above"
    )
    
    result = test_handler(handler, request, stage='dev')
    print(result)
