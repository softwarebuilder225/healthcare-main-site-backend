import logging
from typing import List, Dict, Any, Optional
from pydantic import BaseModel, Field
from sqlalchemy import func, select, and_, or_
from fastapi import HTTPException, status

from common.db.dependencies import DBSession
from common.models.api_models import StandardResponse, ResponseStatus

from common.sqlalchemy_models.user        import Organization, Organization, OrganizationMember, OrgType, OrganizationRoleType
from common.sqlalchemy_models.ctgov_clone import Studies, Facilities

logger = logging.getLogger(__name__)


class OrgInfo(BaseModel):
    """Organization information model"""
    org_id: str
    org_name: str
    org_type: Optional[str] = None


class GeneralFilterValuesForm(BaseModel):
    """Request model for general filter values"""
    user_id             : int = Field(..., description="User ID making the request")
    module              : str = Field(..., description="Module name to get filter values for")
    org_uq_id           : Optional[str] = Field(None, description="Specific organization ID to fetch (partial match allowed)")
    selected_org_ids    : Optional[List[str]] = Field(None, description="Selected organization IDs")
    active_org_id       : Optional[int] = Field(None, description="Active organization ID")
    active_org_type     : Optional[str] = Field(None, description="Active organization type")
    kitsa_admin         : bool = Field(False, description="If True, return all organizations (requires Kitsa membership)")

    model_config = {
        "json_schema_extra": {
            "example": {
                "user_id"           : 1,
                "module"            : "trial_finder_dashboard",
                "org_uq_id"         : "kitsa",
                "selected_org_ids"  : [],
                "active_org_id"     : 1,
                "active_org_type"   : "kitsa",
                "kitsa_admin"       : False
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
        module = form.module
        user_id = form.user_id
        kitsa_admin = form.kitsa_admin
        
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
        elif module == 'user_management':
            query = select(Organization)

            # Validate Kitsa admin access if requested
            if kitsa_admin:
                # Get the Kitsa organization
                kitsa_org = await db.execute(select(Organization).where(Organization.org_type == OrgType.KITSA))
                kitsa_org = kitsa_org.scalars().first()
                
                if not kitsa_org:
                    logger.error("Kitsa organization not found in database")
                    raise HTTPException(
                        status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                        detail="Kitsa organization configuration error"
                    )
                
                # Check if user is a member of Kitsa organization
                is_kitsa_member = await db.execute(
                    select(OrganizationMember).where(
                        and_(
                            OrganizationMember.org_id == kitsa_org.id, 
                            OrganizationMember.user_id == user_id
                        )
                    )
                )
                
                if not is_kitsa_member.scalars().first():
                    logger.error(f"User {user_id} attempted admin access without Kitsa membership")
                    raise HTTPException(
                        status_code=status.HTTP_403_FORBIDDEN,
                        detail="User does not have permission to access all organizations"
                    )
    
            else:
                # Standard users: only see organizations where they have admin/superadmin role
                query = query.join(
                    OrganizationMember, 
                    and_(
                        OrganizationMember.org_id == Organization.id,
                        OrganizationMember.user_id == user_id,
                        or_(
                            OrganizationMember.role == OrganizationRoleType.ADMIN,
                            OrganizationMember.role == OrganizationRoleType.SUPERADMIN
                        )
                    )
                )
            
            result = await db.execute(query)
            organizations = result.scalars().all()
            
            orgs_data = []
            for org in organizations:
                org_dict = {
                    "id": org.id,
                    "org_uq_id": org.org_uq_id,
                    "name": org.name,
                    "org_type": org.org_type.value,
                }
                orgs_data.append(org_dict)
            output = {"organizations": orgs_data}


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
        user_id=10,
        org_uq_id="kitsa",
        module="kitsa_iam",
        selected_org_ids=[],
        active_org_id=1,
        active_org_type="kitsa"
    )
    
    result = test_handler(handler, request, stage='dev')
    print(result)
