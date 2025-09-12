import logging
from pydantic import BaseModel, Field, field_validator
from typing import Optional, List, Dict, Any
from datetime import datetime, timezone
from sqlalchemy import select, func, or_, and_
from sqlalchemy.orm import selectinload

from common.db.dependencies import DBSession
from common.models.api_models import StandardResponse, ResponseStatus
from common.utils.pagination import get_pagination_dict
from common.sqlalchemy_models.sites.curation import (
    SiteCurationMaster, SiteCurationName, CurationStatus, CurationVerificationStatus
)
from common.sqlalchemy_models.sites.site import (
    KitsaSite, KitsaSiteNameLocation, OrganizationSiteAssociation
)
from common.sqlalchemy_models.sites.helpers import SiteConditions
from common.sqlalchemy_models.user.org import Organization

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
    state: Optional[str] = Field(None, description="Filter by state")
    city: Optional[str] = Field(None, description="Filter by city")
    zip: Optional[str] = Field(None, description="Filter by zip code")
    country: Optional[str] = Field(None, description="Filter by country")
    conditions: Optional[List[str]] = Field(None, description="Filter by conditions (finds sites with any of these conditions)")
    org_id: Optional[int] = Field(None, description="Filter by organization ID")
    site_id: Optional[int] = Field(None, description="Filter by specific site ID")
    kitsa_id: Optional[str] = Field(None, description="Filter by specific Kitsa ID")
    profile_id: Optional[str] = Field(None, description="Filter by specific profile ID")
    is_verified: Optional[bool] = Field(None, description="Filter by verification status")
    is_ehr_connected: Optional[bool] = Field(None, description="Filter by EHR connection status")
    is_parent: Optional[bool] = Field(None, description="Filter by parent site status")
    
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
                "state": "MN",
                "city": "Rochester",
                "conditions": ["breast cancer", "diabetes"],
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
    profile_id: str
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
    site_profile_id: Optional[str] = None
    organization_type: Optional[str] = None
    is_verified: Optional[bool] = None
    is_active: Optional[bool] = None
    is_ehr_connected: Optional[bool] = None
    is_parent: Optional[bool] = None
    profile_completion: Optional[float] = None
    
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
    is_primary: Optional[bool] = None
    google_place_id: Optional[str] = None
    
    # Organization associations
    organizations: Optional[List[Dict[str, Any]]] = []
    
    model_config = {"from_attributes": True}


async def handler(form: ListAllSitesForm, db: DBSession):
    """List curation master records with filtering - returns JSON or Excel file"""
    try:
        # Build base query with left joins and organization aggregation
        query = (
            select(
                SiteCurationMaster,
                KitsaSite.id.label('site_id'),
                KitsaSite.profile_id.label('site_profile_id'),
                KitsaSite.organization_type,
                KitsaSite.is_verified,
                KitsaSite.is_active,
                KitsaSite.is_ehr_connected,
                KitsaSite.is_parent,
                KitsaSite.profile_completion,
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
                KitsaSiteNameLocation.is_primary,
                KitsaSiteNameLocation.google_place_id,
                func.array_agg(
                    func.json_build_object(
                        'org_id', OrganizationSiteAssociation.org_id,
                        'org_name', Organization.name
                    )
                ).filter(OrganizationSiteAssociation.org_id.isnot(None)).label('organizations')
            )
            .select_from(SiteCurationMaster)
            .outerjoin(KitsaSite, SiteCurationMaster.kitsa_id == KitsaSite.kitsa_id)
            .outerjoin(KitsaSiteNameLocation, KitsaSite.id == KitsaSiteNameLocation.site_id)
            .outerjoin(OrganizationSiteAssociation, KitsaSite.id == OrganizationSiteAssociation.site_id)
            .outerjoin(Organization, OrganizationSiteAssociation.org_id == Organization.id)
        )
        
        # Apply org_id filter using IN subquery for better performance
        if form.org_id:
            # Use IN subquery - more efficient than EXISTS for filtering
            org_sites_subquery = select(OrganizationSiteAssociation.site_id).where(
                OrganizationSiteAssociation.org_id == form.org_id
            ).distinct()
            query = query.where(KitsaSite.id.in_(org_sites_subquery))
        
        query = (query
            .group_by(
                SiteCurationMaster.id,
                KitsaSite.id,
                KitsaSite.profile_id,
                KitsaSite.organization_type,
                KitsaSite.is_verified,
                KitsaSite.is_active,
                KitsaSite.is_ehr_connected,
                KitsaSite.is_parent,
                KitsaSite.profile_completion,
                KitsaSiteNameLocation.name,
                KitsaSiteNameLocation.alternate_name,
                KitsaSiteNameLocation.address,
                KitsaSiteNameLocation.address2,
                KitsaSiteNameLocation.city,
                KitsaSiteNameLocation.state,
                KitsaSiteNameLocation.zip,
                KitsaSiteNameLocation.country,
                KitsaSiteNameLocation.latitude,
                KitsaSiteNameLocation.longitude,
                KitsaSiteNameLocation.is_primary,
                KitsaSiteNameLocation.google_place_id
            )
        )
        
        # Apply filters
        if form.action_type:
            if isinstance(form.action_type, list) and form.action_type:
                try:
                    # Convert all action types to enums
                    action_enums = [CurationStatus(action) for action in form.action_type]
                    query = query.where(SiteCurationMaster.action_type.in_(action_enums))
                except ValueError as e:
                    return StandardResponse(
                        status=ResponseStatus.ERROR,
                        message=f"Invalid action type in list: {str(e)}",
                        data=None
                    )
            else:
                return StandardResponse(
                    status=ResponseStatus.ERROR,
                    message="action_type must be a non-empty list",
                    data=None
                )
        
        # Date filter for last updated
        if form.last_updated_datetime_start:
            query = query.where(SiteCurationMaster.updated_at >= form.last_updated_datetime_start)
        
        if form.last_updated_datetime_end:
            query = query.where(SiteCurationMaster.updated_at <= form.last_updated_datetime_end)
        
        # Site Curation Master filters - Tags with NOT flag support
        if form.tags:
            if isinstance(form.tags, list) and form.tags:
                # Create tag conditions for each tag using array-to-string conversion
                tag_conditions = []
                for tag in form.tags:
                    # Convert array to delimited string and check for exact matches
                    # Use a unique delimiter to avoid partial matches
                    tag_conditions.append(
                        func.array_to_string(SiteCurationMaster.tags, '§§§').ilike(f'%{tag}%')
                    )
                
                if tag_conditions:
                    if form.tags_not_flag:
                        # Use NOT AND to find records that don't have ANY of the specified tags
                        query = query.where(~and_(*tag_conditions))
                    else:
                        # Use OR to find records that match any of the specified tags (existing behavior)
                        query = query.where(or_(*tag_conditions))
            
        if form.notes:
            notes_term = f"%{form.notes.lower()}%"
            query = query.where(func.lower(SiteCurationMaster.notes).like(notes_term))
        
        # Site-specific filters
        if form.site_name:
            site_name_term = f"%{form.site_name.lower()}%"
            query = query.where(func.lower(KitsaSiteNameLocation.name).like(site_name_term))
            
        if form.state:
            query = query.where(KitsaSiteNameLocation.state == form.state)
            
        if form.city:
            query = query.where(KitsaSiteNameLocation.city == form.city)
            
        if form.zip:
            query = query.where(KitsaSiteNameLocation.zip == form.zip)
            
        if form.country:
            query = query.where(KitsaSiteNameLocation.country == form.country)
            
        # Apply conditions filter using IN subquery with SiteConditions helper table
        if form.conditions:
            # Use IN subquery - often more efficient than EXISTS for filtering
            conditions_subquery = select(SiteConditions.site_id).where(
                or_(*[
                    SiteConditions.normalized_name.ilike(f"%{condition.lower()}%")
                    for condition in form.conditions
                ])
            ).distinct()
            query = query.where(KitsaSite.id.in_(conditions_subquery))
            
        if form.site_id:
            query = query.where(KitsaSite.id == form.site_id)
            
        if form.kitsa_id:
            query = query.where(SiteCurationMaster.kitsa_id == form.kitsa_id)
            
        if form.profile_id:
            query = query.where(SiteCurationMaster.profile_id == form.profile_id)
            
        if form.is_verified is not None:
            query = query.where(KitsaSite.is_verified == form.is_verified)
            
        if form.is_ehr_connected is not None:
            query = query.where(KitsaSite.is_ehr_connected == form.is_ehr_connected)
            
        if form.is_parent is not None:
            query = query.where(KitsaSite.is_parent == form.is_parent)
        
        # For downloads, we don't want pagination - get ALL results
        if form.download_results:
            # Apply ordering but no pagination for downloads
            query = query.order_by(SiteCurationMaster.updated_at.desc())
        else:
            # Get total count for pagination
            count_query = select(func.count()).select_from(query.subquery())
            total = await db.scalar(count_query)
            
            # Apply pagination for JSON response
            query = query.order_by(SiteCurationMaster.updated_at.desc())
            query = query.offset(form.page * form.limit).limit(form.limit)
        
        # Execute query
        result = await db.execute(query)
        rows = result.fetchall()
        
        # Format response data
        masters_data = []
        for row in rows:
            master = row[0]  # SiteCurationMaster object
            
            # Use the actual site name from KitsaSiteNameLocation, fallback to ctgov_name
            current_name = row.site_name if row.site_name else master.ctgov_name
            
            # Get organization associations from aggregated data
            organizations = row.organizations if row.organizations else []
            
            master_data = CurationMasterResponse(
                # Curation Master fields
                id=master.id,
                kitsa_id=master.kitsa_id,
                profile_id=master.profile_id,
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
                site_profile_id=row.site_profile_id,
                organization_type=row.organization_type.value if row.organization_type else None,
                is_verified=row.is_verified,
                is_active=row.is_active,
                is_ehr_connected=row.is_ehr_connected,
                is_parent=row.is_parent,
                profile_completion=row.profile_completion,
                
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
                is_primary=row.is_primary,
                google_place_id=row.google_place_id,
                
                # Organization associations
                organizations=organizations
            )
            masters_data.append(master_data.model_dump())
        
        # Handle different response types
        if form.download_results:
            # Return Excel file using the utility function
            return create_sites_excel_response(masters_data, "site_curation_data")
        
        else:
            # Return JSON response as before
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
    
    request = ListAllSitesForm(
        tags=["standalone"],
        tags_not_flag=True,
        last_updated_datetime_start="2025-09-11T12:07:27",  # Add Z for UTC
        page=0,
        limit=5,
        download_results=True
    )
    
    print("Testing JSON response...")
    result = test_handler(handler, request, stage='dev')
    print(f"Result status: {result.status}")
    print(f"Result message: {result.message}")
    
    # Fix the comparison - use the enum value instead of string
    if result.status == ResponseStatus.SUCCESS:
        print(f"Found {len(result.data['masters'])} records")
        print("Sample record keys:", list(result.data['masters'][0].keys()) if result.data['masters'] else "No records")
        
        print("\nTesting Excel creation...")
        try:
            from openpyxl import Workbook                        
            print("\nTesting full Excel creation with real data...")
            masters_data = result.data["masters"]
            
            wb = Workbook()
            ws = wb.active
            ws.title = "Site Curation Data"
            
            # Add a few key columns for testing
            headers = ["ID", "Kitsa ID", "Site Name", "Action Type", "Is Verified"]
            fields = ["id", "kitsa_id", "site_name", "action_type", "is_verified"]
            
            # Add headers
            for col_idx, header in enumerate(headers, 1):
                ws.cell(row=1, column=col_idx, value=header)
            
            # Add data
            for row_idx, master in enumerate(masters_data, 2):
                for col_idx, field in enumerate(fields, 1):
                    value = master.get(field, "")
                    ws.cell(row=row_idx, column=col_idx, value=str(value))
            
            full_file_path = "/Users/rohitbanga/Downloads/full_test_export.xlsx"
            wb.save(full_file_path)
            print(f"Full Excel test successful! File saved to: {full_file_path}")
            
        except Exception as e:
            print(f"Excel creation failed: {e}")
            import traceback
            traceback.print_exc()
        
    else:
        print(f"JSON test failed - Status: {result.status}, Message: {result.message}")