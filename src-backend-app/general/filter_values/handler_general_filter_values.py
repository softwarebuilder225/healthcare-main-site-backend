import logging
from typing import List, Dict, Any, Optional
from collections import defaultdict
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import selectinload

from common.db.dependencies import DBSession
from common.models.api_models import StandardResponse, ResponseStatus

from common.sqlalchemy_models.user        import Organization, User
from common.sqlalchemy_models.ctgov_clone import Studies, Facilities

logger = logging.getLogger(__name__)


class OrgInfo(BaseModel):
    """Organization information model"""
    org_id: str
    org_name: str
    org_type: Optional[str] = None


class GeneralFilterValuesForm(BaseModel):
    """Request model for general filter values"""
    module              : str = Field(..., description="Module name to get filter values for")
    org_id              : Optional[int] = Field(None, description="Organization ID")
    selected_org_ids    : Optional[List[str]] = Field(None, description="Selected organization IDs")
    active_org_id       : Optional[int] = Field(None, description="Active organization ID")
    active_org_type     : Optional[str] = Field(None, description="Active organization type")

    model_config = {
        "json_schema_extra": {
            "example": {
                "module"            : "trial_finder_dashboard",
                "org_id"            : 1,
                "selected_org_ids"  : [],
                "active_org_id"     : 1,
                "active_org_type"   : "kitsa"
            }
        }
    }


class FilterValuesResponse(BaseModel):
    """Response model for filter values"""
    tags: Optional[List[str]] = None
    status: Optional[List[Dict[str, str]]] = None
    list_names: Optional[List[str]] = None
    org_ids: Optional[List[OrgInfo]] = None
    display_races: Optional[List[str]] = None
    display_ethnicities: Optional[List[str]] = None
    nct_ids: Optional[List[str]] = None
    active_version_ids: Optional[List[str]] = None
    study_phases: Optional[List[str]] = None
    study_types: Optional[List[str]] = None
    trial_statuses: Optional[List[str]] = None
    countries: Optional[List[str]] = None
    date_range: Optional[Dict[str, Optional[str]]] = None
    ehrs: Optional[List[str]] = None
    resources: Optional[List[Dict[str, Any]]] = None
    status_values: Optional[List[str]] = None



async def handler(form: GeneralFilterValuesForm, db: DBSession):
    """FastAPI async handler for general filter values"""
    try:
        org_id = form.org_id or form.active_org_id
        module = form.module
        selected_org_ids = form.selected_org_ids
        
        # Initialize output
        output = {}
        

        if module == 'kitsa_iam' and form.active_org_type == 'kitsa':
            org_query = select(Organization.id, Organization.name, Organization.org_type)
            result = await db.execute(org_query)
            org_ids = result.fetchall()
            
            org_list = [
                {'org_id': org.id, 'org_name': org.name, 'org_type': org.org_type} 
                for org in org_ids
            ]
            output = {'org_ids': org_list}


        elif module == 'trial_finder_dashboard':
            # Get unique study phases
            phases_query = select(Studies.phase).distinct().where(Studies.phase.isnot(None))
            phases_result = await db.execute(phases_query)
            unique_study_phases = [phase[0] for phase in phases_result.fetchall()]

            # Get unique study types
            types_query = select(Studies.study_type).distinct().where(Studies.study_type.isnot(None))
            types_result = await db.execute(types_query)
            unique_study_types = [study_type[0] for study_type in types_result.fetchall()]

            # Get unique trial statuses
            statuses_query = select(Studies.overall_status).distinct().where(Studies.overall_status.isnot(None))
            statuses_result = await db.execute(statuses_query)
            unique_trial_statuses = [status[0] for status in statuses_result.fetchall()]

            # Get unique countries
            countries_query = select(Facilities.country).distinct().where(Facilities.country.isnot(None))
            countries_result = await db.execute(countries_query)
            unique_countries = [country[0] for country in countries_result.fetchall()]

            # Get date range
            date_range_query = select(
                func.min(Studies.start_date).label('min_date'),
                func.max(Studies.start_date).label('max_date')
            ).where(Studies.start_date.isnot(None))
            
            date_result = await db.execute(date_range_query)
            date_range = date_result.first()

            output = {
                'study_phases': unique_study_phases,
                'study_types': unique_study_types,
                'trial_statuses': unique_trial_statuses,
                'countries': unique_countries,
                'date_range': {
                    'min': date_range.min_date.isoformat() if date_range.min_date else None,
                    'max': date_range.max_date.isoformat() if date_range.max_date else None
                }
            }


        return StandardResponse(
            status=ResponseStatus.SUCCESS,
            message="Filter values retrieved successfully",
            data=output
        )

    except Exception as e:
        logger.error(f"Error in general filter values handler: {str(e)}")
        return StandardResponse(
            status=ResponseStatus.ERROR,
            message=f"Error retrieving filter values: {str(e)}",
            data=None
        )


if __name__ == "__main__":
    from common.utils.utils_test import test_handler
    
    request = GeneralFilterValuesForm(
        org_id= 1,
        module="kitsa_iam",
        selected_org_ids=[],
        active_org_id=1,
        active_org_type="kitsa"
    )
    
    result = test_handler(handler, request, stage='dev')
    print(result)
