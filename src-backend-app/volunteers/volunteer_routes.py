import logging
from fastapi import APIRouter, Query, Depends, Path
from typing import Dict, Any, List, Optional, Annotated


from common.db.dependencies     import DBSession
from common.auth.dependencies   import CurrentUserContext

from volunteers.handler_volunteer_list          import handler as list_volunteers_handler, GetVolunteersForm
from volunteers.handler_volunteer_detais        import handler as get_volunteer_details_handler, GetVolunteerDetailsForm

from volunteers.queries.handler_get_query       import handler as list_volunteer_queries_handler


logger = logging.getLogger(__name__)
volunteers_router = APIRouter()


@volunteers_router.get('/list', summary='List and filter volunteers with pagination')
async def list_volunteers(
    db: DBSession,
    user_context: CurrentUserContext,
    minimum_age: Optional[int] = Query(None, ge=0, description="Minimum age filter"),
    maximum_age: Optional[int] = Query(None, le=120, description="Maximum age filter"),
    gender: Optional[List[str]] = Query(None, description="Gender filter (male, female, other)"),
    race: Optional[List[str]] = Query(None, description="Race filter"),
    ethnicity: Optional[List[str]] = Query(None, description="Ethnicity filter"),
    tags: Optional[List[str]] = Query(None, description="Tags filter"),
    notes: Optional[str] = Query(None, description="Notes search text (partial match)"),
    notes_not: bool = Query(False, description="Negate notes filter"),
    conditions: Optional[str] = Query(None, description="Conditions search text (partial match)"),
    conditions_not: bool = Query(False, description="Negate conditions filter"),
    medications: Optional[str] = Query(None, description="Medications search text (partial match)"),
    medications_not: bool = Query(False, description="Negate medications filter"),
    last_seen_days: Optional[int] = Query(None, ge=0, description="Filter by volunteers seen within last N days"),
    volunteer_name: Optional[str] = Query(None, description="Volunteer name search (partial match)"),
    page: int = Query(0, ge=0, description="Page number (0-based indexing)"),
    limit: int = Query(25, gt=0, le=100, description="Max number of results per page"),
):
    """
    List and filter volunteers with comprehensive filtering options and pagination.
    
    **Filters available:**
    - **Age range**: Filter by minimum and maximum age
    - **Demographics**: Filter by gender, race, and ethnicity
    - **Tags**: Filter by volunteer tags
    - **Notes**: Search in volunteer notes (supports negation)
    - **Medical**: Search by conditions or medications (supports negation)
    - **Activity**: Filter by last seen date (within N days)
    - **Name**: Search by volunteer name
    
    **Pagination:**
    - Page numbers start at 0 (first page)
    - Default limit is 25, maximum is 100
    
    **Returns:**
    - List of volunteers matching the filters
    - Pagination metadata (total count, current page, etc.)
    """
    
    # Create the form object with the request parameters
    form = GetVolunteersForm(
        user_id=user_context["user_id"],
        org_id=user_context['active_org_id'],
        minimum_age=minimum_age,
        maximum_age=maximum_age,
        gender=gender if gender else None,
        race=race if race else None,
        ethnicity=ethnicity if ethnicity else None,
        tags=tags if tags else None,
        notes=notes,
        notes_not=notes_not,
        conditions=conditions,
        conditions_not=conditions_not,
        medications=medications,
        medications_not=medications_not,
        last_seen_days=last_seen_days,
        volunteer_name=volunteer_name,
        page=page,
        limit=limit,
    )
    
    return await list_volunteers_handler(form, db)


@volunteers_router.get('/details/{volunteer_id}', summary='Get complete volunteer details')
async def get_volunteer_details(
    db: DBSession,
    user_context: CurrentUserContext,
    volunteer_id: int = Path(..., description="Volunteer ID to retrieve"),
):
    """
    Get complete volunteer information including all demographics and clinical data.
    
    **Returns all information:**
    - **Demographics**: Name, age, gender, birth date, race, ethnicity
    - **Clinical Notes**: Patient notes and clinical observations
    - **Medications**: Current and past medications with dosages
    - **Conditions**: Medical conditions and diagnoses
    - **Diagnostic Reports**: Lab and imaging reports
    - **Vital Signs**: Blood pressure, heart rate, temperature, etc.
    - **Lab Results**: Laboratory test results and values
    - **Care Plans**: Treatment and care plans
    - **Documents**: Medical documents and files
    - **Procedures**: Medical procedures performed
    - **Allergies**: Allergies and intolerances
    
    All dates are formatted as "DD MMM YYYY"
    """
    
    # Create the form object with the request parameters
    form = GetVolunteerDetailsForm(
        user_id=user_context["user_id"],
        org_id=user_context["active_org_id"],
        volunteer_id=volunteer_id,
    )
    
    return await get_volunteer_details_handler(form, db)


@volunteers_router.get('/queries', summary='List and filter volunteers with pagination')
async def get_volunteer_queries(db: DBSession, user_context: CurrentUserContext):
    return await list_volunteer_queries_handler(db, user_context['user_id'])
