from fastapi import APIRouter, Depends, Query
from typing import Optional, Annotated, List

from common.db.dependencies     import DBSession
from common.auth.dependencies   import get_optional_user_id, get_optional_user_active_org_id, get_optional_user_active_org_role, get_optional_user_active_org_type

from manage_sites.list.handler_manage_sites_list import handler as handler_manage_sites_list, GetOrgSitesForm


# Create router with prefix and tag
manage_sites_router = APIRouter()

UserID = Annotated[int, Depends(get_optional_user_id)]
ActiveOrgId     = Annotated[Optional[int], Depends(get_optional_user_active_org_id)]
UserRole        = Annotated[Optional[str], Depends(get_optional_user_active_org_role)]
ActiveOrgType   = Annotated[Optional[str], Depends(get_optional_user_active_org_type)]


@manage_sites_router.get("/list", summary="Get Sites managed by the active organization")
async def get_managed_sites(
    user_id             : UserID,
    active_org_id       : ActiveOrgId,
    db                  : DBSession,
    page                : int = Query(0, ge=0, description="Page number (0-based indexing)"),
    limit               : int = Query(20, ge=1, le=100, description="Number of items per page"),
    
    # Organization site specific filters
    search              : Optional[str] = Query(None, description="Search in site name, address, or organization notes"),
    tags                : Optional[List[str]] = Query(None, description="Filter by organization tags (finds records containing any of these tags)"),
    
    # Location filters
    city                : Optional[str] = Query(None, description="Filter by city"),
    state               : Optional[str] = Query(None, description="Filter by state"),
    zip                 : Optional[str] = Query(None, description="Filter by ZIP code"),
    country             : Optional[str] = Query(None, description="Filter by country"),
    
    # Trial-centric filters (same as saved sites)
    nlq                 : Optional[str] = Query(None, description="Natural language query for filtering sites"),
    conditions          : Optional[List[str]] = Query(None, description="List of medical conditions to filter by"),
    sponsors            : Optional[List[str]] = Query(None, description="List of sponsors to filter by"),
    recruit_status      : Optional[str] = Query(None, description="Trial recruitment status to filter by"),
    facility_name       : Optional[str] = Query(None, description="Filter by facility name (partial match)"),
    nct_id              : Optional[str] = Query(None, description="Filter by NCT ID (partial match)"),
):
    """
    Get a paginated list of sites managed by the active organization with comprehensive filtering options.
    
    **Pagination:**
    - **page**: Page number (0-based indexing)
    - **limit**: Number of items per page (max 100)
    
    **Organization Filters:**
    - **search**: Search in site name, address, or organization notes
    - **tags**: List of organization tags to filter by (finds records containing any of these tags)
    
    **Location Filters:**
    - **city/state/zip/country**: Location-based filters
    
    **Trial-Centric Filters:**
    - **nlq**: Natural language query (e.g., "breast cancer trials from Pfizer")
    - **conditions**: List of specific medical conditions
    - **sponsors**: List of trial sponsors
    - **recruit_status**: Recruitment status of the trial
    - **facility_name**: Filter by facility name (partial match)
    - **nct_id**: Filter by NCT ID (partial match)
    """
    # Create the form object with all the filters
    filters = GetOrgSitesForm(
        org_id=active_org_id,
        user_id=user_id,
        page=page,
        limit=limit,
        search=search,
        tags=tags,
        city=city,
        state=state,
        zip=zip,
        country=country,
        nlq=nlq,
        conditions=conditions,
        sponsors=sponsors,
        recruit_status=recruit_status,
        facility_name=facility_name,
        nct_id=nct_id,
    )
    
    return await handler_manage_sites_list(filters, db)
