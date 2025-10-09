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
    site_tags: Optional[List[str]] = None
    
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
    
    # Team members
    team_members: Optional[List[Dict[str, Any]]] = []
    
    model_config = {"from_attributes": True}


async def handler(form: ListAllSitesForm, db: DBSession):
    """List curation master records with filtering - returns JSON or Excel file"""
    try:
        # Build base query with left joins and aggregations
        # Since site_id is unique in KitsaSiteNameLocation, there's only one location per site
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
                KitsaSite.site_tags,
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
                    func.distinct(
                        func.cast(
                            func.json_build_object(
                                'org_id', OrganizationSiteAssociation.org_id,
                                'org_name', Organization.name
                            ),
                            Text
                        )
                    )
                ).filter(OrganizationSiteAssociation.org_id.isnot(None)).label('organizations'),
                func.array_agg(
                    func.distinct(
                        func.cast(
                            func.json_build_object(
                                'user_id', SiteCurationTeamMember.user_id,
                                'user_name', User.name,
                                'user_email', User.email,
                                'role', SiteCurationTeamMember.role
                            ),
                            Text
                        )
                    )
                ).filter(SiteCurationTeamMember.user_id.isnot(None)).label('team_members')
            )
            .select_from(SiteCurationMaster)
            .outerjoin(KitsaSite, SiteCurationMaster.kitsa_id == KitsaSite.kitsa_id)
            .outerjoin(KitsaSiteNameLocation, KitsaSite.id == KitsaSiteNameLocation.site_id)
            .outerjoin(OrganizationSiteAssociation, KitsaSite.id == OrganizationSiteAssociation.site_id)
            .outerjoin(Organization, OrganizationSiteAssociation.org_id == Organization.id)
            .outerjoin(
                SiteCurationTeamMember,
                and_(
                    SiteCurationMaster.kitsa_id == SiteCurationTeamMember.kitsa_id,
                    SiteCurationTeamMember.role == 'CURATION_TEAM_MEMBER'
                )
            )
            .outerjoin(User, SiteCurationTeamMember.user_id == User.id)
        )
        
        # Apply org_id filter using IN subquery for better performance
        if form.org_id:
            # Use IN subquery - more efficient than EXISTS for filtering
            org_sites_subquery = select(OrganizationSiteAssociation.site_id).where(
                OrganizationSiteAssociation.org_id == form.org_id
            ).distinct()
            query = query.where(KitsaSite.id.in_(org_sites_subquery))
        
        # Group by all non-aggregated columns
        query = query.group_by(
            SiteCurationMaster.id,
            KitsaSite.id,
            KitsaSite.profile_id,
            KitsaSite.organization_type,
            KitsaSite.is_verified,
            KitsaSite.is_active,
            KitsaSite.is_ehr_connected,
            KitsaSite.is_parent,
            KitsaSite.profile_completion,
            KitsaSite.site_tags,
            KitsaSiteNameLocation.id,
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
                        # Use NOT OR to find records that don't have ANY of the specified tags
                        query = query.where(~or_(*tag_conditions))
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
            if isinstance(form.state, list):
                state_values = [state.lower() for state in form.state]
                query = query.where(func.lower(KitsaSiteNameLocation.state).in_(state_values))
            
        if form.city:
            if isinstance(form.city, list):
                city_values = [city.lower() for city in form.city]
                query = query.where(func.lower(KitsaSiteNameLocation.city).in_(city_values))
            
        if form.zip:
            if isinstance(form.zip, list):
                zip_values = [zip_code.lower() for zip_code in form.zip]
                query = query.where(func.lower(KitsaSiteNameLocation.zip).in_(zip_values))
            
        if form.country:
            if isinstance(form.country, list):
                country_values = [country.lower() for country in form.country]
                query = query.where(func.lower(KitsaSiteNameLocation.country).in_(country_values))
            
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
        
        # Apply site_tags filter (positive match only; tags_not_flag does NOT apply here)
        if form.site_tags:
            if isinstance(form.site_tags, list) and form.site_tags:
                site_tag_conditions = []
                for tag in form.site_tags:
                    site_tag_conditions.append(
                        func.array_to_string(KitsaSite.site_tags, '§§§').ilike(f'%{tag}%')
                    )
                if site_tag_conditions:
                    query = query.where(or_(*site_tag_conditions))
        
        # Apply team_member_user_ids filter using IN subquery
        if form.team_member_user_ids:
            if isinstance(form.team_member_user_ids, list) and form.team_member_user_ids:
                # Use IN subquery to find sites with any of these team members
                team_sites_subquery = select(SiteCurationTeamMember.kitsa_id).where(
                    SiteCurationTeamMember.user_id.in_(form.team_member_user_ids)
                ).distinct()
                query = query.where(SiteCurationMaster.kitsa_id.in_(team_sites_subquery))
        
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
            
            # Get organization associations and team members from aggregated data
            # Parse text strings back to dictionaries (they were cast to Text for DISTINCT)
            organizations = row.organizations if row.organizations else []
            if organizations:
                organizations = [json.loads(org) if isinstance(org, str) else org for org in organizations]
            
            team_members = row.team_members if row.team_members else []
            if team_members:
                team_members = [json.loads(member) if isinstance(member, str) else member for member in team_members]
            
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
                site_tags=row.site_tags,
                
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
                organizations=organizations,
                
                # Team members
                team_members=team_members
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
    
    # Test 1: JSON response first (to get the data)
    print("=== Testing JSON response first ===")
    json_request = ListAllSitesForm(
        # site_tags=["academics"],
        team_member_user_ids = [1, 2],
        tags_not_flag=True,
        # last_updated_datetime_start="2025-09-11T12:07:27",
        page=0,
        limit=5,
        download_results=False  # Get JSON first
    )
    
    json_result = test_handler(handler, json_request, stage='dev')
    print(json_result)
    
    # # Check if we got data
    # if json_result.status == ResponseStatus.SUCCESS and json_result.data['masters']:
    #     masters_data = json_result.data["masters"]
    #     print(f"Found {len(masters_data)} records")
    #     print("Sample record keys:", list(masters_data[0].keys()))
        
    #     # Test 2: Show Excel data processing (same as what Excel file will contain)
    #     print("\n=== Simulating Excel Data Processing ===")
        
    #     # Import the Excel utilities to use the same processing logic
    #     from curation.list.excel_utils import _format_cell_value
        
    #     # Define the same headers as in excel_utils.py
    #     headers = [
    #         ("merge", "merge"),           
    #         ("group", "group"),           
    #         ("parent", "parent"),         
    #         ("child", "child"),           
    #         ("updated_at", "updated_at"),
    #         ("kitsa_id", "kitsa_id"), 
    #         ("action_type", "action_type"),
    #         ("site_name", "site_name"),
    #         ("address", "address"),
    #         ("address2", "address2"),
    #         ("city", "city"),
    #         ("state", "state"),
    #         ("zip", "zip"),
    #         ("country", "country"),
    #         ("is_verified", "is_verified"),
    #         ("is_parent", "is_parent"),
    #         ("tags", "tags"),
    #         ("notes", "notes"),
    #         ("site_id", "site_id"),        
    #         ("profile_id", "profile_id"),
    #         ("is_ehr_connected", "is_ehr_connected"),
    #         ("latitude", "latitude"),
    #         ("longitude", "longitude"),
    #         ("organizations", "organizations"),
    #         ("CTGov Name", "ctgov_name"),
    #         ("CTGov City", "ctgov_city"),
    #         ("CTGov State", "ctgov_state"),
    #         ("CTGov ZIP", "ctgov_zip"),
    #         ("CTGov Country", "ctgov_country"),
    #     ]
        
    #     print("\nProcessed Excel Data (first 3 records):")
    #     print("=" * 100)
        
    #     for record_idx, master in enumerate(masters_data[:3], 1):
    #         print(f"\n--- Record {record_idx} ---")
            
    #         for header_name, field_key in headers:
    #             # Handle the merge operation columns (they should be empty for user input)
    #             if field_key in ["merge", "group", "parent", "child"]:
    #                 value = ""  # Leave empty for user to fill in
    #             else:
    #                 # Get value from data
    #                 value = master.get(field_key, "")
                
    #             # Format the value using the same logic as Excel (without coalescing)
    #             formatted_value = _format_cell_value(field_key, value)
                
    #             # Show the value
    #             if field_key in ["merge", "group", "parent", "child"]:
    #                 print(f"  {header_name:20}: '{formatted_value}' ← EMPTY FOR USER INPUT")
    #             else:
    #                 print(f"  {header_name:20}: '{formatted_value}'")
        
    #     # Create Excel file
    #     print("\n=== Creating Excel file ===")
    #     try:
    #         from curation.list.excel_utils import _create_excel_file
            
    #         # Use the actual data from JSON response
    #         excel_data = _create_excel_file(masters_data)
            
    #         # Save to test file
    #         test_file_path = "/Users/rohitbanga/Downloads/test_site_export.xlsx"
    #         with open(test_file_path, 'wb') as f:
    #             f.write(excel_data)
            
    #         print(f"Excel file created successfully: {test_file_path}")
            
    #         # Verify the file by reading it back
    #         from openpyxl import load_workbook
    #         wb = load_workbook(test_file_path)
    #         ws = wb.active
            
    #         print(f"Excel file has {ws.max_row} rows and {ws.max_column} columns")
            
    #         # Print headers
    #         excel_headers = []
    #         for col in range(1, ws.max_column + 1):
    #             header_value = ws.cell(row=1, column=col).value
    #             excel_headers.append(header_value)
            
    #         print("\nExcel Headers:")
    #         for i, header in enumerate(excel_headers, 1):
    #             merge_indicator = " ⭐ [MERGE COLUMN]" if header in ["merge", "group", "parent", "child"] else ""
    #             print(f"  {i:2d}. {header}{merge_indicator}")
            
            
    #         print(f"\n✅ Excel generation completed successfully!")
            
    #     except Exception as e:
    #         print(f"❌ Excel creation failed: {e}")
    #         import traceback
    #         traceback.print_exc()
         
            
    # else:
    #     print(f"JSON test failed - Status: {json_result.status}, Message: {json_result.message}")
