import logging
from typing import Dict, Any, Optional
from fastapi import HTTPException, status
from sqlalchemy.exc import SQLAlchemyError
from pydantic import BaseModel, Field

from common.db.dependencies import DBSession
from common.models.api_models import StandardResponse, ResponseStatus
from common.utils.pagination import get_pagination_dict
from common.utils.utils_volunteer_query import VolunteerQueryBuilder


logger = logging.getLogger(__name__)


class ExecuteVolunteerQueryForm(BaseModel):
    """Request parameters for executing a volunteer query"""
    query   : Dict[str, Any]    = Field(..., description="Query configuration object to execute")
    page    : Optional[int]     = Field(0, ge=0, description="Page number (0-based indexing)")
    limit   : Optional[int]     = Field(25, gt=0, le=100, description="Results per page")
    
    user_id : Optional[int] = Field(None, description="User ID making the request")
    org_id  : Optional[int] = Field(None, description="Organization ID")
    
    model_config = {
        "json_schema_extra": {
            "example": {
                "user_id": 1,
                "org_id": 1,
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
                    "left_brackets": [1],
                    "right_brackets": [2]
                },
                "page": 0,
                "limit": 25
            }
        }
    }


async def execute_volunteer_query(form: ExecuteVolunteerQueryForm, db: DBSession):
    """
    Execute a dynamic volunteer query and return matching volunteers
    """
    try:
        # Initialize query builder
        query_builder = VolunteerQueryBuilder()
        
        # Execute the query with pagination
        # Note: Using synchronous session from db for compatibility with VolunteerQueryBuilder
        result, total_count = await query_builder.execute_query(
            query_params=form.query,
            session=db,
            org_ids=[form.org_id],
            page=form.page,
            limit=form.limit
        )
        
        # Process results to extract demographic details
        volunteers_data = []
        for item in result:
            display_demographic_details = item.get('display_demographic_details') or {}
            
            volunteer_dict = {
                "id": item.get('id'),
                "org_id": item.get('org_id'),
                "source_id": item.get('source_id'),
                "display_name": display_demographic_details.get('display_name', ''),
                "gender": item.get('gender'),
                "age": item.get('age'),
                "display_race": display_demographic_details.get('display_race', ''),
                "display_ethnicity": display_demographic_details.get('display_ethnicity', ''),
                "key_trial": item.get('key_trial'),
                "display_enrollment_status": item.get('display_enrollment_status'),
                "last_seen_datetime": item.get('last_seen_datetime'),
                "closest_facility": item.get('closest_facility'),
                "notes": item.get('notes'),
                "tags": item.get('tags'),
                "volunteer_list_names": item.get('volunteer_list_names'),
            }
            volunteers_data.append(volunteer_dict)
        
        # Get pagination metadata
        pagination = get_pagination_dict(
            total_count=total_count,
            page=form.page,
            limit=form.limit
        )
        
        return {
            "volunteers": volunteers_data,
            "pagination": pagination
        }
        
    except Exception as e:
        logger.error(f"Error executing volunteer query: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Error executing query: {str(e)}"
        )


async def handler(form: ExecuteVolunteerQueryForm, db: DBSession):
    """
    Execute a dynamic volunteer query.
    Returns volunteers matching the query criteria with pagination.
    """
    try:
        result = await execute_volunteer_query(form, db)
        
        return StandardResponse(
            status=ResponseStatus.SUCCESS,
            message="Query executed successfully",
            data=result
        )
            
    except HTTPException:
        raise
    except SQLAlchemyError as dbe:
        logger.error(f"Database error executing volunteer query: {str(dbe)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Database error occurred while executing query"
        )
    except Exception as e:
        logger.error(f"Unexpected error executing volunteer query: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="An error occurred executing query"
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
            # {
            #     "table": "patschema.my_volunteers_observation_vs",
            #     "column": "vs_name",
            #     "comparator": "LIKE",
            #     "value": "weight"
            # },
            # {
            #     "table": "patschema.my_volunteers_observation_vs",
            #     "column": "vs_result_value",
            #     "comparator": ">",
            #     "value": "200"
            # },
            # {
            #     "table": "patschema.my_volunteers_observation_vs",
            #     "column": "vs_name",
            #     "comparator": "LIKE",
            #     "value": "hba1c"
            # },
            # {
            #     "table": "patschema.my_volunteers_observation_vs",
            #     "column": "vs_result_value",
            #     "comparator": ">",
            #     "value": "6.5"
            # },
        ],
        "operators": [],  # "AND", "AND", "OR", "AND"],
        "left_brackets": [],  # 1, 3],
        "right_brackets": [],  # 2, 4]
    }

    request = ExecuteVolunteerQueryForm(
        user_id=1,
        org_id=1,
        query=sample_query,
        page=0,
        limit=25
    )
    
    result = test_handler(handler, request, stage='dev')
    print(result)
