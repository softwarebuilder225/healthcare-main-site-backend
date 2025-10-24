import logging
from fastapi import HTTPException, status
from sqlalchemy.future import select
from sqlalchemy.exc import SQLAlchemyError
from typing import Optional, Dict, Any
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


class CreateVolunteerQueryForm(BaseModel):
    """Request parameters for creating a volunteer query"""
    query_title     : str = Field(..., min_length=1, max_length=255, description="Title of the query")
    query           : Dict[str, Any] = Field(..., description="Query configuration object")
    query_display   : Optional[str] = Field(None, description="Human-readable display of the query")

    user_id : Optional[int] = Field(None, description="User ID making the request")
    org_id  : Optional[int] = Field(None, description="Organization ID")

    model_config = {
        "json_schema_extra": {
            "example": {
                "user_id": 1,
                "org_id": 1,
                "query_title": "High Priority Diabetes Patients",
                "query": {
                    "conditions": [
                        {
                            "table": "patschema.my_volunteers",
                            "column": "gender",
                            "comparator": "=",
                            "value": "male"
                        },
                        {
                            "table": "patschema.my_volunteers_observation_vs",
                            "column": "vs_name",
                            "comparator": "LIKE",
                            "value": "weight"
                        },
                        {
                            "table": "patschema.my_volunteers_observation_vs",
                            "column": "vs_result_value",
                            "comparator": ">",
                            "value": "200"
                        }
                    ],
                    "operators": ["AND", "AND"],
                    "leftBrackets": [1],
                    "rightBrackets": [2]
                },
                "query_display": "Male volunteers with weight > 200"
            }
        }
    }


async def create_volunteer_query(form: CreateVolunteerQueryForm, db: DBSession):
    """
    Create a new saved volunteer query
    """
    # Check if query title already exists for this organization
    existing_query = await db.execute(
        select(MyVolunteersQueries).where(
            MyVolunteersQueries.org_id == form.org_id,
            MyVolunteersQueries.query_title == form.query_title
        )
    )
    existing = existing_query.scalar_one_or_none()
    
    if existing:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Query title '{form.query_title}' already exists. Please choose another title."
        )
    
    # Create new query
    new_query = MyVolunteersQueries(
        org_id=form.org_id,
        query_title=form.query_title,
        query=form.query,
        query_display=form.query_display,
        created_by=form.user_id,
        updated_by=form.user_id
    )
    
    db.add(new_query)
    await db.commit()
    await db.refresh(new_query)
    
    return {
        "id": new_query.id,
        "query_title": new_query.query_title,
        "query": new_query.query,
        "query_display": new_query.query_display
    }


async def handler(form: CreateVolunteerQueryForm, db: DBSession):
    """
    Create a new saved volunteer query.
    Returns the created query with its ID.
    """
    try:
        created_query = await create_volunteer_query(form, db)
        
        return StandardResponse(
            status=ResponseStatus.SUCCESS,
            message="Volunteer query created successfully",
            data=created_query
        )
            
    except HTTPException:
        raise
    except SQLAlchemyError as dbe:
        logger.error(f"Database error creating volunteer query: {str(dbe)}")
        await db.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Database error occurred while creating volunteer query"
        )
    except Exception as e:
        logger.error(f"Unexpected error creating volunteer query: {str(e)}")
        await db.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="An error occurred creating volunteer query"
        )


if __name__ == "__main__":
    from common.utils.utils_test import test_handler

    sample_query = {
        "conditions": [
            {
                "table": "patschema.my_volunteers",
                "column": "gender",
                "comparator": "=",
                "value": "male"
            },
            {
                "table": "patschema.my_volunteers_observation_vs",
                "column": "vs_name",
                "comparator": "LIKE",
                "value": "weight"
            },
            {
                "table": "patschema.my_volunteers_observation_vs",
                "column": "vs_result_value",
                "comparator": ">",
                "value": "200"
            },
            {
                "table": "patschema.my_volunteers_observation_vs",
                "column": "vs_name",
                "comparator": "LIKE",
                "value": "hba1c"
            },
            {
                "table": "patschema.my_volunteers_observation_vs",
                "column": "vs_result_value",
                "comparator": ">",
                "value": "6.5"
            },
        ],
        "operators": ["AND", "AND", "OR", "AND"],
        "leftBrackets": [1, 3],
        "rightBrackets": [2, 4]
    }

    request = CreateVolunteerQueryForm(
        user_id=47,
        org_id=1,
        query_title="Sample Query",
        query=sample_query,
        query_display="Male volunteers with weight > 200 and HbA1c > 6.5"
    )
    
    result = test_handler(handler, request, stage='dev')
    print(result)
