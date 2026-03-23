import logging
from pydantic import BaseModel, Field, field_validator
from typing import Optional, List, Dict, Any
from datetime import datetime, timezone
import json
from sqlalchemy import select, func, or_, and_, Text
from sqlalchemy.orm import selectinload

from common.db.dependencies import DBSession
from common.models.api_models import StandardResponse, ResponseStatus
from common.utils.pagination import get_pagination_dict
from common.sqlalchemy_models.sites.curation import (
    SiteCurationMaster, SiteCurationName, CurationStatus, CurationVerificationStatus,
    SiteCurationTeamMember
)
from common.sqlalchemy_models.sites.site import (
    KitsaSite, KitsaSiteNameLocation, OrganizationSiteAssociation
)
from common.sqlalchemy_models.sites.helpers import SiteConditions
from common.sqlalchemy_models.user.org import Organization
from common.sqlalchemy_models.user.user import User

# Import the Excel utility
from curation.list.excel_utils import create_sites_excel_response

logger = logging.getLogger(__name__)
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)

class ListAllSitesForm(BaseModel):
    """Request model for listing all sites"""
    action_type: Optional[List[str]] = Field(None, description="Filter by action types (list of exact action type values)")
    
    # Site Curation Master filters
    tags: Optional[List[str]] = Field(None, description="Filter by tags (finds records containing any of these tags)")
    tags_not_flag: bool = Field(False, description="If True, search for records where specified tags are NOT present")
    notes: Optional[str] = Field(None, description="Filter by notes (ilike)")
    
    # Date filters for last updated - Accept strings, convert to datetime
    last_updated_datetime_start: Optional[str] = Field(None, description="Filter records updated after this datetime (inclusive). Format: YYYY-MM-DDTHH:MM:SS or YYYY-MM-DDTHH:MM:SSZ")
    last_updated_datetime_end: Optional[str] = Field(None, description="Filter records updated before this datetime (inclusive). Format: YYYY-MM-DDTHH:MM:SS or YYYY-MM-DDTHH:MM:SSZ")
    
    # Site-specific filters
    site_name: Optional[str] = Field(None, description="Filter by site name (ilike)")
    state: Optional[List[str]] = Field(None, description="Filter by states (list of exact state values)")
    city: Optional[List[str]] = Field(None, description="Filter by cities (list of exact city values)")
    zip: Optional[List[str]] = Field(None, description="Filter by zip codes (list of exact zip code values)")
    country: Optional[List[str]] = Field(None, description="Filter by countries (list of exact country values)")
    conditions: Optional[List[str]] = Field(None, description="Filter by conditions (finds sites with any of these conditions)")
    org_id: Optional[int] = Field(None, description="Filter by organization ID")
    site_id: Optional[int] = Field(None, description="Filter by specific site ID")
    kitsa_id: Optional[str] = Field(None, description="Filter by specific Kitsa ID")
    profile_id: Optional[str] = Field(None, description="Filter by specific profile ID")
    is_verified: Optional[bool] = Field(None, description="Filter by verification status")
    is_ehr_connected: Optional[bool] = Field(None, description="Filter by EHR connection status")
    is_parent: Optional[bool] = Field(None, description="Filter by parent site status")
    site_tags: Optional[List[str]] = Field(None, description="Filter by site tags (finds sites containing any of these tags in sites.sites.site_tags)")
    affiliated_groups: Optional[List[str]] = Field(None, description="Filter by affiliated groups (finds sites containing any of these groups in sites.sites.affiliated_groups)")
    team_member_user_ids: Optional[List[int]] = Field(None, description="Filter by team member user IDs (finds sites with any of these users as team members)")
    
    # Add download option
    download_results: bool = Field(False, description="If True, returns Excel file instead of JSON")
    
    page: int = Field(0, ge=0, description="Page number (0-indexed)")
    limit: int = Field(20, ge=1, le=100, description="Number of results per page")
    
    @field_validator('last_updated_datetime_start', 'last_updated_datetime_end')
    @classmethod
    def validate_datetime_strings(cls, v):
        if v is None:
            return None
        
        try:
            # Handle Z suffix (UTC) first
            if v.endswith('Z'):
                return datetime.fromisoformat(v.replace('Z', '+00:00'))
            
            # Try to parse as-is (handles timezone-aware strings)
            dt = datetime.fromisoformat(v)
            
            # If the datetime is naive (no timezone), assume UTC
            if dt.tzinfo is None:
                dt = dt.replace(tzinfo=timezone.utc)
                
            return dt
        except ValueError:
            raise ValueError(f"Invalid datetime format. Use YYYY-MM-DDTHH:MM:SS or YYYY-MM-DDTHH:MM:SSZ")

    model_config = {
        "json_schema_extra": {
            "example": {
                "action_type": ["CREATED", "UPDATED"],
                "tags": ["cardiology", "primary-care"],
                "tags_not_flag": False,
                "notes": "primary site",
                "last_updated_datetime_start": "2024-01-01T00:00:00Z",
                "last_updated_datetime_end": "2024-12-31T23:59:59Z",
                "site_name": "Mayo Clinic",
                "state": ["MN", "CA"],
                "city": ["Rochester", "New York"],
                "conditions": ["breast cancer", "diabetes"],
                "site_tags": ["teaching_hospital", "level_1_trauma"],
                "affiliated_groups": ["Group A", "Group B"],
                "team_member_user_ids": [123, 456],
                "download_results": False,
                "page": 0,
                "limit": 20
            }
        }
    }


class CurationMasterResponse(BaseModel):
    """Response model for a curation master"""
    # Curation Master fields
    id: int
    kitsa_id: str
    ctgov_name: str
    ctgov_city: Optional[str]
    ctgov_state: Optional[str]
    ctgov_zip: Optional[str]
    ctgov_country: Optional[str]
    current_name: str
    action_type: str
    tags: Optional[List[str]] = None
    notes: Optional[str] = None
    created_at: str
    updated_at: str
    
    # KitsaSite fields
    site_id: Optional[int] = None
    profile_id: Optional[str] = None
    organization_type: Optional[str] = None
    is_verified: Optional[bool] = None
    is_active: Optional[bool] = None
    is_ehr_connected: Optional[bool] = None
    is_parent: Optional[bool] = None
    profile_completion: Optional[float] = None
    site_tags: Optional[List[str]] = None
    affiliated_groups: Optional[List[str]] = None

    # KitsaSiteNameLocation fields
    site_name: Optional[str] = None
    alternate_name: Optional[str] = None
    address: Optional[str] = None
    address2: Optional[str] = None
    city: Optional[str] = None
    state: Optional[str] = None
    zip: Optional[str] = None
    country: Optional[str] = None
    latitude: Optional[float] = None
    longitude: Optional[float] = None
    google_place_id: Optional[str] = None
    
    # Organization associations
    organizations: Optional[List[Dict[str, Any]]] = []
    
    # Team members
    team_members: Optional[List[Dict[str, Any]]] = []
    
    model_config = {"from_attributes": True}


async def handler(form: ListAllSitesForm, db: DBSession):
    try:
        base_query = (
            select(
                SiteCurationMaster,
                KitsaSite.id.label('site_id'),
                KitsaSite.profile_id,
                KitsaSite.organization_type,
                KitsaSite.is_verified,
                KitsaSite.is_active,
                KitsaSite.is_ehr_connected,
                KitsaSite.is_parent,
                KitsaSite.profile_completion,
                KitsaSite.site_tags,
                KitsaSite.affiliated_groups,
                KitsaSiteNameLocation.name.label('site_name'),
                KitsaSiteNameLocation.alternate_name,
                KitsaSiteNameLocation.address,
                KitsaSiteNameLocation.address2,
                KitsaSiteNameLocation.city,
                KitsaSiteNameLocation.state,
                KitsaSiteNameLocation.zip,
                KitsaSiteNameLocation.country,
                KitsaSiteNameLocation.latitude,
                KitsaSiteNameLocation.longitude,
                KitsaSiteNameLocation.google_place_id,
            )
            .select_from(SiteCurationMaster)
            .outerjoin(KitsaSite, SiteCurationMaster.kitsa_id == KitsaSite.kitsa_id)
            .outerjoin(KitsaSiteNameLocation, KitsaSite.id == KitsaSiteNameLocation.site_id)
        )
        
        # ============================================================
        # Determine which joins are needed for filtering
        # ============================================================
        needs_site_join = any([
            form.site_id, form.profile_id, form.is_verified,
            form.is_ehr_connected, form.is_parent, form.site_tags, form.affiliated_groups,
            form.org_id, form.conditions  # These use EXISTS but reference KitsaSite.id
        ])
        needs_location_join = any([form.site_name, form.state, form.city, form.zip, form.country])
        
        # ============================================================
        # Build optimized count query with minimal joins
        # ============================================================
        count_query = select(func.count(SiteCurationMaster.id)).select_from(SiteCurationMaster)
        
        # Add joins only if needed for filtering
        if needs_site_join or needs_location_join:
            count_query = count_query.outerjoin(
                KitsaSite, SiteCurationMaster.kitsa_id == KitsaSite.kitsa_id
            )
        
        if needs_location_join:
            count_query = count_query.outerjoin(
                KitsaSiteNameLocation, KitsaSite.id == KitsaSiteNameLocation.site_id
            )
        
        # ============================================================
        # Apply all filters to BOTH queries
        # ============================================================
        
        # ============================================================
        # Apply all filters to BOTH queries
        # ============================================================
        
        # Action type filter
        if form.action_type:
            if isinstance(form.action_type, list) and form.action_type:
                try:
                    action_enums = [CurationStatus(action) for action in form.action_type]
                    base_query = base_query.where(SiteCurationMaster.action_type.in_(action_enums))
                    count_query = count_query.where(SiteCurationMaster.action_type.in_(action_enums))
                except ValueError as e:
                    return StandardResponse(
                        status=ResponseStatus.ERROR,
                        message=f"Invalid action type in list: {str(e)}",
                        data=None
                    )
        
        # Date filters
        if form.last_updated_datetime_start:
            base_query = base_query.where(SiteCurationMaster.updated_at >= form.last_updated_datetime_start)
            count_query = count_query.where(SiteCurationMaster.updated_at >= form.last_updated_datetime_start)
        
        if form.last_updated_datetime_end:
            base_query = base_query.where(SiteCurationMaster.updated_at <= form.last_updated_datetime_end)
            count_query = count_query.where(SiteCurationMaster.updated_at <= form.last_updated_datetime_end)
        
        # Tags filter with NOT flag support - optimized to use GIN index
        if form.tags:
            if isinstance(form.tags, list) and form.tags:
                if form.tags_not_flag:
                    # NOT flag: tags should NOT contain any of the specified values
                    # Use NOT (array && array) for GIN index optimization
                    base_query = base_query.where(
                        ~SiteCurationMaster.tags.overlap(form.tags)
                    )
                    count_query = count_query.where(
                        ~SiteCurationMaster.tags.overlap(form.tags)
                    )
                else:
                    # Default: tags should contain any of the specified values
                    # Use array && array for GIN index optimization
                    base_query = base_query.where(
                        SiteCurationMaster.tags.overlap(form.tags)
                    )
                    count_query = count_query.where(
                        SiteCurationMaster.tags.overlap(form.tags)
                    )
            
        if form.notes:
            notes_term = f"%{form.notes.lower()}%"
            base_query = base_query.where(func.lower(SiteCurationMaster.notes).like(notes_term))
            count_query = count_query.where(func.lower(SiteCurationMaster.notes).like(notes_term))
        
        if form.kitsa_id:
            base_query = base_query.where(SiteCurationMaster.kitsa_id == form.kitsa_id)
            count_query = count_query.where(SiteCurationMaster.kitsa_id == form.kitsa_id)
        
        # Site-specific filters
        if form.site_name:
            site_name_term = f"%{form.site_name.lower()}%"
            base_query = base_query.where(func.lower(KitsaSiteNameLocation.name).like(site_name_term))
            count_query = count_query.where(func.lower(KitsaSiteNameLocation.name).like(site_name_term))
            
        if form.state:
            if isinstance(form.state, list):
                # Use functional index on LOWER(state) for optimal performance
                state_values = [state.lower() for state in form.state]
                base_query = base_query.where(func.lower(KitsaSiteNameLocation.state).in_(state_values))
                count_query = count_query.where(func.lower(KitsaSiteNameLocation.state).in_(state_values))
            
        if form.city:
            if isinstance(form.city, list):
                # Use functional index on LOWER(city) for optimal performance
                city_values = [city.lower() for city in form.city]
                base_query = base_query.where(func.lower(KitsaSiteNameLocation.city).in_(city_values))
                count_query = count_query.where(func.lower(KitsaSiteNameLocation.city).in_(city_values))
            
        if form.zip:
            if isinstance(form.zip, list):
                # Use functional index on LOWER(zip) for optimal performance
                zip_values = [zip_code.lower() for zip_code in form.zip]
                base_query = base_query.where(func.lower(KitsaSiteNameLocation.zip).in_(zip_values))
                count_query = count_query.where(func.lower(KitsaSiteNameLocation.zip).in_(zip_values))
            
        if form.country:
            if isinstance(form.country, list):
                # Use functional index on LOWER(country) for optimal performance
                country_values = [country.lower() for country in form.country]
                base_query = base_query.where(func.lower(KitsaSiteNameLocation.country).in_(country_values))
                count_query = count_query.where(func.lower(KitsaSiteNameLocation.country).in_(country_values))
            
        if form.site_id:
            base_query = base_query.where(KitsaSite.id == form.site_id)
            count_query = count_query.where(KitsaSite.id == form.site_id)
            
        if form.profile_id:
            # Query KitsaSite.profile_id (sites.sites is the authoritative source for profile_id)
            base_query = base_query.where(KitsaSite.profile_id == form.profile_id)
            count_query = count_query.where(KitsaSite.profile_id == form.profile_id)
            
        if form.is_verified is not None:
            base_query = base_query.where(KitsaSite.is_verified == form.is_verified)
            count_query = count_query.where(KitsaSite.is_verified == form.is_verified)
            
        if form.is_ehr_connected is not None:
            base_query = base_query.where(KitsaSite.is_ehr_connected == form.is_ehr_connected)
            count_query = count_query.where(KitsaSite.is_ehr_connected == form.is_ehr_connected)
            
        if form.is_parent is not None:
            base_query = base_query.where(KitsaSite.is_parent == form.is_parent)
            count_query = count_query.where(KitsaSite.is_parent == form.is_parent)
        
        # Site tags filter - optimized to use GIN index
        if form.site_tags:
            if isinstance(form.site_tags, list) and form.site_tags:
                base_query = base_query.where(KitsaSite.site_tags.overlap(form.site_tags))
                count_query = count_query.where(KitsaSite.site_tags.overlap(form.site_tags))

        # Affiliated groups filter
        if form.affiliated_groups:
            if isinstance(form.affiliated_groups, list) and form.affiliated_groups:
                affiliated_groups_lower = [g.lower() for g in form.affiliated_groups]
                base_query = base_query.where(KitsaSite.affiliated_groups.overlap(affiliated_groups_lower))
                count_query = count_query.where(KitsaSite.affiliated_groups.overlap(affiliated_groups_lower))

        # EXISTS subqueries - apply to both queries
        if form.org_id:
            org_exists = select(1).where(
                and_(
                    OrganizationSiteAssociation.site_id == KitsaSite.id,
                    OrganizationSiteAssociation.org_id == form.org_id
                )
            ).exists()
            base_query = base_query.where(org_exists)
            count_query = count_query.where(org_exists)
        
        # Conditions filter - optimized with EXISTS using trigram index
        # Uses single EXISTS with OR for better performance than multiple subqueries
        if form.conditions:
            conditions_exists = select(1).where(
                and_(
                    SiteConditions.site_id == KitsaSite.id,
                    or_(*[
                        SiteConditions.normalized_name.ilike(f"%{condition.lower()}%")
                        for condition in form.conditions
                    ])
                )
            ).exists()
            base_query = base_query.where(conditions_exists)
            count_query = count_query.where(conditions_exists)
        
        # Team member filter - optimized with EXISTS for better index usage
        if form.team_member_user_ids:
            if isinstance(form.team_member_user_ids, list) and form.team_member_user_ids:
                # Use EXISTS with composite index (user_id, kitsa_id)
                team_exists = select(1).where(
                    and_(
                        SiteCurationTeamMember.kitsa_id == SiteCurationMaster.kitsa_id,
                        SiteCurationTeamMember.user_id.in_(form.team_member_user_ids),
                        SiteCurationTeamMember.role == 'CURATION_TEAM_MEMBER'
                    )
                ).exists()
                base_query = base_query.where(team_exists)
                count_query = count_query.where(team_exists)
        
        # ============================================================
        # Execute count and paginated queries
        # ============================================================
        # ============================================================
        # Execute count and paginated queries
        # ============================================================
        if not form.download_results:
            # Execute optimized count query with minimal joins
            total = await db.scalar(count_query)
            
            # Apply pagination
            base_query = base_query.order_by(SiteCurationMaster.updated_at.desc())
            base_query = base_query.offset(form.page * form.limit).limit(form.limit)
        else:
            # For downloads, get all results
            base_query = base_query.order_by(SiteCurationMaster.updated_at.desc())
        
        # Execute main query
        result = await db.execute(base_query)
        rows = result.fetchall()
        
        # ============================================================
        # OPTIMIZATION 3: Fetch organizations and team members separately
        # This is MUCH faster than using array_agg with DISTINCT on JSON cast to Text
        # ============================================================
        
        # Extract kitsa_ids and site_ids from results
        kitsa_ids = [row[0].kitsa_id for row in rows if row[0]]
        site_ids = [row.site_id for row in rows if row.site_id]
        
        # Fetch organizations for all sites in one query
        orgs_dict = {}
        if site_ids:
            orgs_query = (
                select(
                    OrganizationSiteAssociation.site_id,
                    OrganizationSiteAssociation.org_id,
                    Organization.name
                )
                .join(Organization, OrganizationSiteAssociation.org_id == Organization.id)
                .where(OrganizationSiteAssociation.site_id.in_(site_ids))
            )
            orgs_result = await db.execute(orgs_query)
            for site_id, org_id, org_name in orgs_result:
                if site_id not in orgs_dict:
                    orgs_dict[site_id] = []
                orgs_dict[site_id].append({'org_id': org_id, 'org_name': org_name})
        
        # Fetch team members for all sites in one query
        team_dict = {}
        if kitsa_ids:
            team_query = (
                select(
                    SiteCurationTeamMember.kitsa_id,
                    SiteCurationTeamMember.user_id,
                    User.name,
                    User.email,
                    SiteCurationTeamMember.role
                )
                .join(User, SiteCurationTeamMember.user_id == User.id)
                .where(
                    and_(
                        SiteCurationTeamMember.kitsa_id.in_(kitsa_ids),
                        SiteCurationTeamMember.role == 'CURATION_TEAM_MEMBER'
                    )
                )
            )
            team_result = await db.execute(team_query)
            for kitsa_id, user_id, user_name, user_email, role in team_result:
                if kitsa_id not in team_dict:
                    team_dict[kitsa_id] = []
                team_dict[kitsa_id].append({
                    'user_id': user_id,
                    'user_name': user_name,
                    'user_email': user_email,
                    'role': role
                })
        
        # Format response data
        masters_data = []
        for row in rows:
            master = row[0]  # SiteCurationMaster object
            
            # Use the actual site name from KitsaSiteNameLocation, fallback to ctgov_name
            current_name = row.site_name if row.site_name else master.ctgov_name
            
            # Get organizations and team members from our separate queries
            organizations = orgs_dict.get(row.site_id, [])
            team_members = team_dict.get(master.kitsa_id, [])
            
            master_data = CurationMasterResponse(
                # Curation Master fields
                id=master.id,
                kitsa_id=master.kitsa_id,
                ctgov_name=master.ctgov_name,
                ctgov_city=master.ctgov_city,
                ctgov_state=master.ctgov_state,
                ctgov_zip=master.ctgov_zip,
                ctgov_country=master.ctgov_country,
                current_name=current_name,
                action_type=master.action_type.value,
                tags=master.tags,
                notes=master.notes,
                created_at=master.created_at.isoformat(),
                updated_at=master.updated_at.isoformat(),
                
                # KitsaSite fields
                site_id=row.site_id,
                profile_id=row.profile_id,
                organization_type=row.organization_type.value if row.organization_type else None,
                is_verified=row.is_verified,
                is_active=row.is_active,
                is_ehr_connected=row.is_ehr_connected,
                is_parent=row.is_parent,
                profile_completion=row.profile_completion,
                site_tags=row.site_tags,
                affiliated_groups=row.affiliated_groups,

                # KitsaSiteNameLocation fields
                site_name=row.site_name,
                alternate_name=row.alternate_name,
                address=row.address,
                address2=row.address2,
                city=row.city,
                state=row.state,
                zip=row.zip,
                country=row.country,
                latitude=float(row.latitude) if row.latitude else None,
                longitude=float(row.longitude) if row.longitude else None,
                google_place_id=row.google_place_id,
                
                # Organization associations
                organizations=organizations,
                
                # Team members
                team_members=team_members
            )
            masters_data.append(master_data.model_dump())
        
        # Handle different response types
        if form.download_results:
            return create_sites_excel_response(masters_data, "site_curation_data")
        else:
            pagination = get_pagination_dict(
                total_count=total,
                page=form.page,
                limit=form.limit
            )
            
            return StandardResponse(
                status=ResponseStatus.SUCCESS,
                message="Masters retrieved successfully",
                data={
                    "masters": masters_data,
                    "pagination": pagination
                }
            )
        
    except Exception as e:
        logger.error(f"Error listing masters: {str(e)}")
        return StandardResponse(
            status=ResponseStatus.ERROR,
            message=f"Error listing masters: {str(e)}",
            data=None
        )


if __name__ == "__main__":
    from common.utils.utils_test import test_handler    
    
    # Test: Simulate what frontend sends (URL-encoded ä which gets decoded by FastAPI)
    json_request = ListAllSitesForm(
        # profile_id = 'universitatskli-ea41f6ba',  # Frontend sends this after URL decoding
        affiliated_groups = ["test", "test2"],  # Test filtering by affiliated groups
        page=0,
        limit=5,
        download_results=False
    )
    
    json_result = test_handler(handler, json_request, stage='dev')
    print(json_result)
