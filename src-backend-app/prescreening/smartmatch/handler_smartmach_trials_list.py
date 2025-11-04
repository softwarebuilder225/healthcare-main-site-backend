# handler_prescreening_volunteers.py

import logging
from fastapi import HTTPException, status
from sqlalchemy.future import select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy import and_, or_, func, desc
from pydantic import BaseModel, Field
from typing import Optional, List, Dict, Any
from datetime import datetime, timedelta

from common.db.dependencies import DBSession
from common.models.api_models import StandardResponse, ResponseStatus
from common.utils.pagination import get_pagination_dict
from common.sqlalchemy_models.smart_match.pre_screening import MyPreScreening
from common.sqlalchemy_models.smart_match import (
    SmartMatch,
    SmartMatchJobs,
    SmartMatchTrialVolunteerDetails,
)
from common.sqlalchemy_models.ehr.patschema import MyVolunteers


logger = logging.getLogger(__name__)


class GetPreScreeningVolunteersForm(BaseModel):
    """Request parameters for getting prescreening volunteers"""
    user_id: int = Field(..., description="User ID making the request")
    org_id: int = Field(..., description="Organization ID")
    trial_id: str = Field(..., description="Trial ID (NCT ID)")
    
    # Job and version filters
    job_id: Optional[int] = Field(None, description="Specific job ID (if not provided, uses last completed job)")
    
    # Smart match score filters
    minimum_smart_match_score: Optional[int] = Field(None, ge=0, le=100, description="Minimum smart match score")
    maximum_smart_match_score: Optional[int] = Field(None, ge=0, le=100, description="Maximum smart match score")
    
    # Demographic filters
    minimum_age: Optional[int] = Field(None, ge=0, description="Minimum age filter")
    maximum_age: Optional[int] = Field(None, le=120, description="Maximum age filter")
    gender: Optional[List[str]] = Field(None, description="Gender filter (male, female, other)")
    race: Optional[List[str]] = Field(None, description="Race filter")
    ethnicity: Optional[List[str]] = Field(None, description="Ethnicity filter")
    
    # Activity and location filters
    last_seen_days: Optional[int] = Field(None, ge=0, description="Filter by last seen within N days")
    closest_facility: Optional[float] = Field(None, ge=0, description="Maximum distance to closest facility")
    
    # List and tag filters
    volunteer_list_names: Optional[List[str]] = Field(["all"], description="Volunteer list names filter")
    tags: Optional[List[str]] = Field(None, description="Tags filter")
    notes: Optional[str] = Field(None, description="Notes search text")
    
    # Status filter
    sm_status: Optional[List[str]] = Field(None, description="Smart match status filter (use null string for None)")
    
    # Search filters
    volunteer_id: Optional[str] = Field(None, description="Volunteer ID search")
    volunteer_name: Optional[str] = Field(None, description="Volunteer name search")
    
    # Special functionality
    get_next_volunteer_id: Optional[int] = Field(None, description="Get next volunteer after this ID")  # Changed to int
    
    # Pagination
    page: Optional[int] = Field(None, ge=0, description="Page number (0-based indexing)")
    limit: Optional[int] = Field(None, gt=0, le=100, description="Max number of results per page")
    
    model_config = {
        "json_schema_extra": {
            "example": {
                "user_id": 1,
                "org_id": 1,
                "trial_id": "NCT05966480",
                "job_id": 1,
                "minimum_smart_match_score": 0,
                "maximum_smart_match_score": 100,
                "minimum_age": 18,
                "maximum_age": 65,
                "gender": ["male", "female"],
                "sm_status": ["smart_match_success"],
                "page": 0,
                "limit": 25
            }
        }
    }


def get_next_volunteer_from_list(all_volunteers: List[Any], current_volunteer_id: int) -> Optional[Dict[str, Any]]:
    """Helper function to get the next volunteer in the list"""
    if not all_volunteers:
        return None
    
    # Find the current volunteer's index
    current_index = -1
    for i, rec in enumerate(all_volunteers):
        if rec.volunteer_id == current_volunteer_id:
            current_index = i
            break
    
    # If current volunteer is found
    if current_index != -1:
        # If it's the last one, return the first volunteer
        if current_index == len(all_volunteers) - 1:
            return all_volunteers[0]
        # Otherwise return the next volunteer
        return all_volunteers[current_index + 1]
    
    # If current_volunteer_id is not found, return the first volunteer
    return all_volunteers[0] if all_volunteers else None


async def get_prescreening_volunteers(form: GetPreScreeningVolunteersForm, db: DBSession):
    """
    Get volunteers matched to a prescreening with comprehensive filtering.
    """
    result = {}
    
    ##############################################################################
    # Find the MyPreScreening record by NCT ID
    ##############################################################################
    prescreening_query = select(MyPreScreening).where(
        MyPreScreening.org_id == form.org_id,
        MyPreScreening.trial_id == form.trial_id  # This is the NCT ID (String)
    )
    prescreening_result = await db.execute(prescreening_query)
    prescreening = prescreening_result.scalar_one_or_none()
    
    if prescreening is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"No prescreening found for trial_id {form.trial_id} in org {form.org_id}"
        )
    
    # This is the internal prescreening ID used in foreign keys
    prescreening_id = prescreening.id
    
    ##############################################################################
    # Find Last Completed Job ID
    ##############################################################################
    last_completed_job_id = form.job_id
    version_id = None
    
    if last_completed_job_id is None:
        # Find the last completed job for this prescreening
        # Note: trial_id in SmartMatchJobs is now a BigInteger FK to MyPreScreening.id
        job_query = (
            select(SmartMatchJobs.job_id, SmartMatchJobs.version_id)
            .where(
                SmartMatchJobs.org_id == form.org_id,
                SmartMatchJobs.trial_id == prescreening_id,  # Use prescreening internal ID
                SmartMatchJobs.status == 'SUCCESS'
            )
            .order_by(desc(SmartMatchJobs.job_id))
            .limit(1)
        )
        job_result = await db.execute(job_query)
        job_data = job_result.first()
        
        if job_data is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="No completed smart match job found for this prescreening"
            )
        
        last_completed_job_id = job_data.job_id
        version_id = job_data.version_id
        
        # Get full job details
        job_details_query = select(SmartMatchJobs).where(
            SmartMatchJobs.org_id == form.org_id,
            SmartMatchJobs.trial_id == prescreening_id,
            SmartMatchJobs.job_id == last_completed_job_id
        )
        job_details_result = await db.execute(job_details_query)
        job_details = job_details_result.scalar_one_or_none()
        
        if job_details:
            result['job_details'] = {
                'job_id': job_details.job_id,
                'version_id': job_details.version_id,
                'patients_identified': job_details.patients_identified,
                'total_patients': job_details.total_patients
            }
    else:
        # If job_id is provided, get the version_id
        job_details_query = select(SmartMatchJobs).where(
            SmartMatchJobs.org_id == form.org_id,
            SmartMatchJobs.trial_id == prescreening_id,
            SmartMatchJobs.job_id == last_completed_job_id
        )
        job_details_result = await db.execute(job_details_query)
        job_details = job_details_result.scalar_one_or_none()
        
        if job_details:
            version_id = job_details.version_id
            result['job_details'] = {
                'job_id': job_details.job_id,
                'version_id': job_details.version_id,
                'patients_identified': job_details.patients_identified,
                'total_patients': job_details.total_patients
            }
    
    ##############################################################################
    # Build Smart Match Query
    ##############################################################################
    query = (
        select(
            SmartMatch.org_id,
            SmartMatch.volunteer_id,
            SmartMatch.job_id,
            SmartMatch.version_id,
            SmartMatch.smart_match_score,
            SmartMatch.current_stage_id,
            SmartMatch.current_stage_status_id,
            MyVolunteers.source_id.label('volunteer_source_id'),  # Add source_id for display
            MyVolunteers.age,
            MyVolunteers.gender,
            MyVolunteers.key_trial,
            MyVolunteers.display_demographic_details,
            MyVolunteers.last_seen_datetime,
            MyVolunteers.closest_facility,
            MyVolunteers.volunteer_list_names,
            SmartMatchTrialVolunteerDetails.notes,
            SmartMatchTrialVolunteerDetails.tags
        )
        .join(
            MyVolunteers,
            and_(
                SmartMatch.org_id == MyVolunteers.org_id,
                SmartMatch.volunteer_id == MyVolunteers.id  # volunteer_id is now Integer FK
            )
        )
        .outerjoin(
            SmartMatchTrialVolunteerDetails,
            and_(
                SmartMatch.org_id == SmartMatchTrialVolunteerDetails.org_id,
                SmartMatch.trial_id == SmartMatchTrialVolunteerDetails.trial_id,
                SmartMatch.version_id == SmartMatchTrialVolunteerDetails.version_id,
                SmartMatch.volunteer_id == SmartMatchTrialVolunteerDetails.volunteer_id,
            )
        )
        .where(
            SmartMatch.org_id == form.org_id,
            SmartMatch.trial_id == prescreening_id,  # Use prescreening internal ID
            SmartMatch.job_id == last_completed_job_id,
            SmartMatch.current_stage_id == 'smart_match',
        )
    )
    
    ##############################################################################
    # Apply Filters
    ##############################################################################
    
    # Smart match score filters
    if form.minimum_smart_match_score is not None:
        query = query.where(SmartMatch.smart_match_score >= form.minimum_smart_match_score)
    
    if form.maximum_smart_match_score is not None:
        query = query.where(SmartMatch.smart_match_score <= form.maximum_smart_match_score)
    
    # Age filters
    if form.minimum_age is not None:
        query = query.where(MyVolunteers.age >= form.minimum_age)
    
    if form.maximum_age is not None:
        query = query.where(MyVolunteers.age <= form.maximum_age)
    
    # Gender filter
    if form.gender:
        gender_conditions = []
        for value in form.gender:
            if value.lower() != 'other':
                gender_conditions.append(func.lower(MyVolunteers.gender) == value.lower())
        
        if 'other' in [g.lower() for g in form.gender]:
            gender_conditions.append(
                and_(
                    MyVolunteers.gender.isnot(None),
                    func.lower(MyVolunteers.gender).notin_(['male', 'female'])
                )
            )
        
        if gender_conditions:
            query = query.where(or_(*gender_conditions))
    
    # Race filter
    if form.race:
        race_conditions = [
            func.lower(
                func.jsonb_extract_path_text(
                    MyVolunteers.display_demographic_details, 'display_race'
                )
            ).ilike(f'%{value.lower()}%')
            for value in form.race
        ]
        query = query.where(or_(*race_conditions))
    
    # Ethnicity filter
    if form.ethnicity:
        ethnicity_conditions = [
            func.lower(
                func.jsonb_extract_path_text(
                    MyVolunteers.display_demographic_details, 'display_ethnicity'
                )
            ).ilike(f'%{value.lower()}%')
            for value in form.ethnicity
        ]
        query = query.where(or_(*ethnicity_conditions))
    
    # Status filter
    if form.sm_status:
        status_conditions = []
        for status_value in form.sm_status:
            if status_value is None or status_value.lower() == 'null':
                status_conditions.append(SmartMatch.current_stage_status_id.is_(None))
            else:
                status_conditions.append(SmartMatch.current_stage_status_id == status_value)
        query = query.where(or_(*status_conditions))
    
    # Last seen filter
    if form.last_seen_days is not None and form.last_seen_days > 0:
        cutoff_date = datetime.now() - timedelta(days=form.last_seen_days)
        query = query.where(
            and_(
                MyVolunteers.last_seen_datetime.isnot(None),
                MyVolunteers.last_seen_datetime >= cutoff_date
            )
        )
    
    # Closest facility filter
    if form.closest_facility is not None and form.closest_facility > 0:
        query = query.where(
            and_(
                MyVolunteers.closest_facility.isnot(None),
                MyVolunteers.closest_facility <= form.closest_facility
            )
        )
    
    # Volunteer list names filter
    if form.volunteer_list_names:
        lower_list_names = [name.lower() for name in form.volunteer_list_names]
        if 'all' not in lower_list_names:
            # PostgreSQL array contains any of the specified values
            list_conditions = [
                func.array_to_string(MyVolunteers.volunteer_list_names, ',').ilike(f'%{name}%')
                for name in lower_list_names
            ]
            query = query.where(or_(*list_conditions))
    
    # Tags filter
    if form.tags:
        # PostgreSQL array overlap operator
        query = query.where(SmartMatchTrialVolunteerDetails.tags.op('&&')(form.tags))
    
    # Notes filter
    if form.notes:
        query = query.where(SmartMatchTrialVolunteerDetails.notes.ilike(f'%{form.notes}%'))
    
    # Volunteer ID filter (searching by source_id)
    if form.volunteer_id:
        query = query.where(MyVolunteers.source_id.ilike(f'%{form.volunteer_id}%'))
    
    # Volunteer name filter
    if form.volunteer_name:
        query = query.where(
            func.lower(
                func.jsonb_extract_path_text(
                    MyVolunteers.display_demographic_details, 'display_name'
                )
            ).ilike(f'%{form.volunteer_name.lower()}%')
        )
    
    # Order by smart match score (descending) and volunteer_id
    query = query.order_by(desc(SmartMatch.smart_match_score), SmartMatch.volunteer_id)
    
    # Get total count before pagination
    count_query = select(func.count()).select_from(query.subquery())
    count_result = await db.execute(count_query)
    total_count = count_result.scalar()
    
    # Apply pagination if specified
    if form.page is not None and form.limit is not None:
        query = query.offset(form.page * form.limit).limit(form.limit)
    
    # Execute query
    execute_result = await db.execute(query)
    volunteers = execute_result.all()
    
    ##############################################################################
    # Handle "Get Next Volunteer" functionality
    ##############################################################################
    if form.get_next_volunteer_id is not None:
        next_volunteer = get_next_volunteer_from_list(volunteers, form.get_next_volunteer_id)
        
        if next_volunteer:
            return StandardResponse(
                status=ResponseStatus.SUCCESS,
                message="Next volunteer retrieved successfully",
                data={
                    'org_id': next_volunteer.org_id,
                    'volunteer_id': next_volunteer.volunteer_id,
                    'trial_id': form.trial_id,  # Return the NCT ID
                    'job_id': next_volunteer.job_id,
                    'version_id': next_volunteer.version_id,
                }
            )
        else:
            return StandardResponse(
                status=ResponseStatus.SUCCESS,
                message="No next volunteer found",
                data={'next_volunteer': None}
            )
    
    ##############################################################################
    # Format Response
    ##############################################################################
    volunteers_data = [
        {
            'org_id': rec.org_id,
            'volunteer_id': rec.volunteer_id,
            'volunteer_source_id': rec.volunteer_source_id,  # Include the source_id for display
            'job_id': rec.job_id,
            'version_id': rec.version_id,
            'smart_match_score': rec.smart_match_score,
            'current_stage_id': rec.current_stage_id,
            'current_stage_status_id': rec.current_stage_status_id,
            'age': rec.age,
            'gender': rec.gender,
            'key_trial': rec.key_trial,
            'display_name': rec.display_demographic_details.get('display_name') if rec.display_demographic_details else None,
            'display_race': rec.display_demographic_details.get('display_race') if rec.display_demographic_details else None,
            'display_ethnicity': rec.display_demographic_details.get('display_ethnicity') if rec.display_demographic_details else None,
            'last_seen_datetime': rec.last_seen_datetime.strftime("%d %b %Y") if rec.last_seen_datetime else None,
            'closest_facility': rec.closest_facility,
            'notes': rec.notes,
            'volunteer_list_names': rec.volunteer_list_names,
            'tags': rec.tags,
        }
        for rec in volunteers
    ]
    
    # Prepare response data
    response_data = {
        'volunteers': volunteers_data,
        'total_count': total_count,
        'trial_id': form.trial_id,  # Include the NCT ID in response
        'prescreening_id': prescreening_id,  # Include the internal prescreening ID
    }
    
    # Add job details if available
    if 'job_details' in result:
        response_data['job_details'] = result['job_details']
    
    # Add pagination if used
    if form.page is not None and form.limit is not None:
        response_data['pagination'] = get_pagination_dict(
            total_count=total_count,
            page=form.page,
            limit=form.limit
        )
    
    return StandardResponse(
        status=ResponseStatus.SUCCESS,
        message="Prescreening volunteers retrieved successfully",
        data=response_data
    )


async def handler(form: GetPreScreeningVolunteersForm, db: DBSession):
    """
    Get volunteers matched to a prescreening with comprehensive filtering options.
    """
    try:
        return await get_prescreening_volunteers(form, db)
            
    except SQLAlchemyError as dbe:
        logger.error(f"Database error retrieving prescreening volunteers: {str(dbe)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Database error occurred while retrieving prescreening volunteers"
        )
    except Exception as e:
        if isinstance(e, HTTPException):
            raise
        logger.error(f"Unexpected error retrieving prescreening volunteers: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="An error occurred retrieving prescreening volunteers"
        )


if __name__ == "__main__":
    from common.utils.utils_test import test_handler

    request = GetPreScreeningVolunteersForm(
        user_id=1,
        org_id=1,
        trial_id="NCT05966480",
        job_id=1,
        minimum_smart_match_score=0,
        maximum_smart_match_score=100,
        page=0,
        limit=10
    )
    
    result = test_handler(handler, request, stage='dev')
    print(result)
