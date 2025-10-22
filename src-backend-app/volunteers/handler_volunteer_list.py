import logging
from fastapi import HTTPException, status
from sqlalchemy.future import select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy import and_, or_, any_, func, cast, String, not_, desc
from typing import Optional, List
from datetime import datetime, timedelta
from pydantic import BaseModel, Field

from common.db.dependencies import DBSession
from common.models.api_models import StandardResponse, ResponseStatus
from common.utils.pagination import get_pagination_dict
from common.sqlalchemy_models.ehr.patschema import (
    MyVolunteers,
    MyVolunteersConditions,
    MyVolunteersMedications,
)

# Set up logging
logger = logging.getLogger(__name__)
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)


class GetVolunteersForm(BaseModel):
    """Request parameters for filtering volunteers"""
    user_id         : int                   = Field(..., description="User ID making the request")
    org_id          : int                   = Field(..., description="Organization ID to filter volunteers")
    minimum_age     : Optional[int]         = Field(None, description="Minimum age filter")
    maximum_age     : Optional[int]         = Field(None, description="Maximum age filter")
    gender          : Optional[List[str]]   = Field(None, description="Gender filter (male, female, other)")
    race            : Optional[List[str]]   = Field(None, description="Race filter")
    ethnicity       : Optional[List[str]]   = Field(None, description="Ethnicity filter")
    tags            : Optional[List[str]]   = Field(None, description="Tags filter")
    notes           : Optional[str]         = Field(None, description="Notes search text")
    notes_not       : bool                  = Field(False, description="Negate notes filter")
    conditions      : Optional[str]         = Field(None, description="Conditions search text")
    conditions_not  : bool                  = Field(False, description="Negate conditions filter")
    medications     : Optional[str]         = Field(None, description="Medications search text")
    medications_not : bool                  = Field(False, description="Negate medications filter")
    last_seen_days  : Optional[int]         = Field(None, description="Filter by last seen within N days")
    volunteer_name  : Optional[str]         = Field(None, description="Volunteer name search")

    page            : int                   = Field(0, ge=0, description="Page number (0-based indexing)")
    limit           : int                   = Field(25, gt=0, le=100, description="Results per page")
    
    model_config = {
        "json_schema_extra": {
            "example": {
                "user_id": 1,
                "org_id": 1,
                "minimum_age": 18,
                "maximum_age": 65,
                "gender": ["male", "female"],
                "race": ["white"],
                "ethnicity": ["hispanic"],
                "tags": ["high-priority"],
                "notes": "diabetes",
                "notes_not": False,
                "conditions": "hypertension",
                "conditions_not": False,
                "medications": "aspirin",
                "medications_not": False,
                "last_seen_days": 30,
                "volunteer_name": "John",
                "page": 0,
                "limit": 25,
            }
        }
    }


def make_display_status(display_enrollment_status: dict, default1: str, default2: str) -> dict:
    """Helper function to format enrollment status"""
    if not display_enrollment_status:
        return {}
    return display_enrollment_status


async def get_volunteers(form: GetVolunteersForm, db: DBSession):
    """
    Get volunteers with optional filters and pagination.
    """
    # Build base query - only for the user's organization
    query = select(MyVolunteers).where(MyVolunteers.org_id == form.org_id)

    # Filter out deleted volunteers
    query = query.where(
        or_(
            MyVolunteers.volunteer_status != "TBD",
            MyVolunteers.volunteer_status.is_(None)
        )
    )

    # Apply age filters
    if form.minimum_age is not None:
        query = query.where(MyVolunteers.age >= form.minimum_age)
    
    if form.maximum_age is not None:
        query = query.where(MyVolunteers.age <= form.maximum_age)

    # Apply gender filter
    if form.gender:
        gender_conditions = []
        for value in form.gender:
            if value.lower() != 'other':
                gender_conditions.append(MyVolunteers.gender.ilike(value))
        
        if 'other' in [g.lower() for g in form.gender]:
            gender_conditions.append(
                and_(
                    func.lower(MyVolunteers.gender).notin_(['male', 'female'])
                )
            )
        
        if gender_conditions:
            query = query.where(or_(*gender_conditions))

    # Apply race filter
    if form.race:
        race_conditions = [
            func.lower(
                func.jsonb_extract_path_text(
                    MyVolunteers.display_demographic_details, 'display_race'
                )
            ).ilike(func.lower(value))
            for value in form.race
        ]
        query = query.where(or_(*race_conditions))

    # Apply ethnicity filter
    if form.ethnicity:
        ethnicity_conditions = [
            func.lower(
                func.jsonb_extract_path_text(
                    MyVolunteers.display_demographic_details, 'display_ethnicity'
                )
            ).ilike(func.lower(value))
            for value in form.ethnicity
        ]
        query = query.where(or_(*ethnicity_conditions))

    # Apply tags filter
    if form.tags:
        # Filter volunteers that have any of the specified tags
        query = query.where(MyVolunteers.tags.op('&&')(form.tags))

    # Apply notes filter
    if form.notes:
        if form.notes_not:
            query = query.where(not_(MyVolunteers.notes.ilike(f'%{form.notes}%')))
        else:
            query = query.where(MyVolunteers.notes.ilike(f'%{form.notes}%'))

    # Apply volunteer name filter
    if form.volunteer_name:
        query = query.where(
            func.lower(
                func.jsonb_extract_path_text(
                    MyVolunteers.display_demographic_details, 'display_name'
                )
            ).ilike(f'%{form.volunteer_name.lower()}%')
        )

    # Apply last seen days filter
    if form.last_seen_days is not None and form.last_seen_days > 0:
        cutoff_date = datetime.now() - timedelta(days=form.last_seen_days)
        query = query.where(
            and_(
                MyVolunteers.last_seen_datetime.isnot(None),
                MyVolunteers.last_seen_datetime >= cutoff_date
            )
        )

    # Apply conditions filter
    if form.conditions:
        conditions_subquery = (
            select(
                MyVolunteersConditions.org_id,
                MyVolunteersConditions.volunteer_id,
                func.array_agg(MyVolunteersConditions.condition_name).label('con_results')
            )
            .group_by(
                MyVolunteersConditions.org_id,
                MyVolunteersConditions.volunteer_id
            )
            .subquery()
        )

        if form.conditions_not:
            query = query.outerjoin(
                conditions_subquery,
                and_(
                    MyVolunteers.org_id == conditions_subquery.c.org_id,
                    MyVolunteers.id == conditions_subquery.c.volunteer_id
                )
            ).where(
                or_(
                    conditions_subquery.c.con_results.is_(None),
                    not_(cast(conditions_subquery.c.con_results, String).ilike(f'%{form.conditions}%'))
                )
            )
        else:
            query = query.outerjoin(
                conditions_subquery,
                and_(
                    MyVolunteers.org_id == conditions_subquery.c.org_id,
                    MyVolunteers.id == conditions_subquery.c.volunteer_id
                )
            ).where(
                cast(conditions_subquery.c.con_results, String).ilike(f'%{form.conditions}%')
            )

    # Apply medications filter
    if form.medications:
        medications_subquery = (
            select(
                MyVolunteersMedications.org_id,
                MyVolunteersMedications.volunteer_id,
                func.array_agg(MyVolunteersMedications.med_name).label('med_results')
            )
            .group_by(
                MyVolunteersMedications.org_id,
                MyVolunteersMedications.volunteer_id
            )
            .subquery()
        )

        if form.medications_not:
            query = query.outerjoin(
                medications_subquery,
                and_(
                    MyVolunteers.org_id == medications_subquery.c.org_id,
                    MyVolunteers.id == medications_subquery.c.volunteer_id
                )
            ).where(
                or_(
                    medications_subquery.c.med_results.is_(None),
                    not_(cast(medications_subquery.c.med_results, String).ilike(f'%{form.medications}%'))
                )
            )
        else:
            query = query.outerjoin(
                medications_subquery,
                and_(
                    MyVolunteers.org_id == medications_subquery.c.org_id,
                    MyVolunteers.id == medications_subquery.c.volunteer_id
                )
            ).where(
                cast(medications_subquery.c.med_results, String).ilike(f'%{form.medications}%')
            )

    # Order by last seen datetime
    query = query.order_by(desc(MyVolunteers.last_seen_datetime))

    # Get total count before pagination
    count_query = select(func.count()).select_from(query.subquery())
    count_result = await db.execute(count_query)
    total_count = count_result.scalar()

    # Apply pagination
    query = query.offset(form.page * form.limit).limit(form.limit)

    # Execute query
    result = await db.execute(query)
    volunteers = result.scalars().all()

    # Format response data
    volunteers_data = []
    for volunteer in volunteers:
        volunteer_dict = {
            "id": volunteer.id,
            "org_id": volunteer.org_id,
            "source_id": volunteer.source_id,
            "display_name": volunteer.display_demographic_details.get('display_name') if volunteer.display_demographic_details else None,
            "gender": volunteer.gender,
            "age": volunteer.age,
            "display_race": volunteer.display_demographic_details.get('display_race') if volunteer.display_demographic_details else None,
            "display_ethnicity": volunteer.display_demographic_details.get('display_ethnicity') if volunteer.display_demographic_details else None,
            "key_trial": volunteer.key_trial,
            "display_enrollment_status": make_display_status(volunteer.display_enrollment_status, '', ''),
            "last_seen_datetime": volunteer.last_seen_datetime.strftime("%d %b %Y") if volunteer.last_seen_datetime else None,
            "closest_facility": volunteer.closest_facility,
            "notes": volunteer.notes,
            "tags": volunteer.tags,
            "volunteer_list_names": volunteer.volunteer_list_names,
        }
        volunteers_data.append(volunteer_dict)

    # Get pagination metadata
    pagination = get_pagination_dict(
        total_count=total_count,
        page=form.page,
        limit=form.limit
    )

    return StandardResponse(
        status=ResponseStatus.SUCCESS,
        message="Volunteers retrieved successfully",
        data={
            "volunteers": volunteers_data,
            "pagination": pagination
        }
    )


async def handler(form: GetVolunteersForm, db: DBSession):
    """
    Get volunteers based on search parameters.
    Returns volunteers for the specified organization with various filtering options.
    """
    try:
        return await get_volunteers(form, db)
            
    except SQLAlchemyError as dbe:
        logger.error(f"Database error retrieving volunteers: {str(dbe)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Database error occurred while retrieving volunteers"
        )
    except Exception as e:
        if isinstance(e, HTTPException):
            raise
        logger.error(f"Unexpected error retrieving volunteers: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="An error occurred retrieving volunteers"
        )


if __name__ == "__main__":
    from common.utils.utils_test import test_handler

    request = GetVolunteersForm(
        user_id=47,
        org_id=1,
        minimum_age=18,
        maximum_age=65,
        gender=["male"],
        # conditions="diabetes",
        # medications="aspirin",
        # last_seen_days=30,
        # volunteer_name="John",
        page=0,
        limit=10
    )
    
    result = test_handler(handler, request, stage='dev')
    print(result)
