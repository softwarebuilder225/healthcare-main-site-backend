import logging
from typing import List, Optional, Dict, Any
from pydantic import BaseModel, Field
from sqlalchemy import select, func, desc, asc, and_, or_
from sqlalchemy.orm import selectinload
from collections import defaultdict

from common.db.dependencies import DBSession
from common.models.api_models import StandardResponse, ResponseStatus, PaginationRequest
from common.utils.pagination import get_pagination_dict
from common.sqlalchemy_models.apps.app import AppList, OrgAppAccess
from common.sqlalchemy_models.user.org import Organization

logger = logging.getLogger(__name__)


class ListOrgAppAccessForm(BaseModel):
    """Form for listing organization app access with filtering and pagination"""
    
    app_id: Optional[int] = Field(None, description="Filter by app ID")
    app_uq_name_id: Optional[str] = Field(None, description="Filter by app unique identifier")
    org_id: Optional[int] = Field(None, description="Filter by organization ID")
    is_active: Optional[bool] = Field(None, description="Filter by active status")
    access_level: Optional[str] = Field(None, description="Filter by access level")
    tags: Optional[List[str]] = Field(None, description="Filter by tags (finds records containing any of these tags)")
    notes: Optional[str] = Field(None, description="Filter by notes (partial match)")
    pagination: PaginationRequest = Field(default_factory=PaginationRequest, description="Pagination parameters")
    
    model_config = {
        "json_schema_extra": {
            "example": {
                "app_id": 1,
                "app_uq_name_id": "mypr",
                "org_id": 5,
                "is_active": True,
                "access_level": "premium",
                "tags": ["important", "priority"],
                "notes": "special access",
                "pagination": {
                    "page": 0,
                    "limit": 20,
                    "sort_by": "org_name",
                    "sort_dir": "asc"
                }
            }
        }
    }


class AccessibleApp(BaseModel):
    """Response model for a single accessible app with its access details"""
    id: int = Field(..., description="App ID")
    app_uq_name_id: str = Field(..., description="App unique identifier")
    app_name: str = Field(..., description="App name")
    is_active: bool = Field(True, description="Whether the app access is active")
    access_level: str = Field("basic", description="Access level for this app")
    subscription_start: Optional[str] = Field(None, description="Subscription start date for this app")
    subscription_end: Optional[str] = Field(None, description="Subscription end date for this app")
    tags: List[str] = Field(default_factory=list, description="Access tags for this app")
    notes: Optional[str] = Field(None, description="Access notes for this app")


class OrganizationWithAppsResponse(BaseModel):
    """Organization information with its accessible apps and their access details"""
    org_id: int = Field(..., description="Organization ID")
    org_uq_id: Optional[str] = Field(None, description="Organization unique ID")
    org_name: Optional[str] = Field(None, description="Organization name")
    org_type: Optional[str] = Field(None, description="Organization type")
    apps: List[AccessibleApp] = Field(default_factory=list, description="Apps accessible to this organization with access details")
    org_app_count: int = Field(0, description="Number of apps accessible to this organization")


class OrgAppAccessListResponse(BaseModel):
    """Complete response model for organization app access list"""
    orgs: List[OrganizationWithAppsResponse] = Field(..., description="List of organizations with their accessible apps")
    pagination: Dict[str, Any] = Field(..., description="Pagination information")
    filters: Optional[Dict[str, Any]] = Field(None, description="Applied filters")


async def handler(form: ListOrgAppAccessForm, db: DBSession) -> StandardResponse:
    """List organization app access with filtering and pagination - organization-centric view"""
    try:
        # Get pagination parameters
        page = form.pagination.page
        limit = form.pagination.limit
        sort_by = form.pagination.sort_by
        sort_dir = form.pagination.sort_dir
        
        # Get filters
        filters = {}
        if form.app_id:
            filters['app_id'] = form.app_id
        if form.app_uq_name_id:
            filters['app_uq_name_id'] = form.app_uq_name_id
        if form.org_id:
            filters['org_id'] = form.org_id
        if form.is_active is not None:
            filters['is_active'] = form.is_active
        if form.access_level:
            filters['access_level'] = form.access_level
        if form.tags:
            filters['tags'] = form.tags
        if form.notes:
            filters['notes'] = form.notes
        
        # Build base query for organizations with app filtering if needed
        base_query = select(
            Organization.id,
            Organization.org_uq_id,
            Organization.name,
            Organization.org_type
        ).select_from(Organization)
        
        # Apply org_id filter if specified
        if filters.get('org_id'):
            base_query = base_query.where(Organization.id == filters['org_id'])
        
        # Check if any app-specific filters are specified
        app_filters_specified = any([
            filters.get('app_id'),
            filters.get('app_uq_name_id'),
            filters.get('is_active') is not None,
            filters.get('access_level'),
            filters.get('tags'),
            filters.get('notes')
        ])
        
        # If any app-specific filters are specified, join with OrgAppAccess
        if app_filters_specified:
            base_query = base_query.join(
                OrgAppAccess, Organization.id == OrgAppAccess.org_id
            ).join(
                AppList, OrgAppAccess.app_id == AppList.id
            )
            
            # Apply app-specific filters
            if filters.get('app_id'):
                base_query = base_query.where(OrgAppAccess.app_id == filters['app_id'])
            if filters.get('app_uq_name_id'):
                base_query = base_query.where(AppList.app_uq_name_id == filters['app_uq_name_id'])
            if filters.get('is_active') is not None:
                base_query = base_query.where(OrgAppAccess.is_active == filters['is_active'])
            if filters.get('access_level'):
                base_query = base_query.where(OrgAppAccess.access_level == filters['access_level'])
            
            # Apply tags filter (finds records containing any of the specified tags)
            if filters.get('tags'):
                for tag in filters['tags']:
                    base_query = base_query.where(OrgAppAccess.tags.contains([tag]))
            
            # Apply notes filter (partial match)
            if filters.get('notes'):
                base_query = base_query.where(OrgAppAccess.notes.ilike(f"%{filters['notes']}%"))
        
        # Make sure we get distinct organizations (in case of multiple app access records)
        base_query = base_query.distinct()
        
        # Count total organizations from the filtered query
        count_query = select(func.count(func.distinct(base_query.subquery().c.id)))
        count_result = await db.execute(count_query)
        total_orgs = count_result.scalar() or 0
        
        # Get pagination metadata
        pagination_dict = get_pagination_dict(
            total_count=total_orgs,
            page=page,
            limit=limit
        )

        # Determine sort column
        if sort_by == "org_name":
            sort_column = Organization.name
        elif sort_by == "org_id":
            sort_column = Organization.id
        else:
            sort_column = Organization.name  # default sort
        
        # Apply sort direction
        if sort_dir.lower() == "desc":
            sort_column = sort_column.desc()

        # Get filtered organization IDs with pagination
        paginated_query = base_query.order_by(sort_column).offset(page * limit).limit(limit)
        paginated_result = await db.execute(paginated_query)
        filtered_org_ids = [row[0] for row in paginated_result.all()]
        
        if not filtered_org_ids:
            return StandardResponse(
                status=ResponseStatus.SUCCESS,
                message="No organizations found matching the filters.",
                data=OrgAppAccessListResponse(
                    orgs=[],
                    pagination=pagination_dict,
                    filters=filters
                ).model_dump()
            )

        # Get all organizations with their app access data
        stmt = select(
            Organization.id,
            Organization.org_uq_id,
            Organization.name,
            Organization.org_type,
            AppList.id.label('app_id'),
            AppList.app_uq_name_id,
            AppList.name.label('app_name'),
            OrgAppAccess.is_active,
            OrgAppAccess.access_level,
            OrgAppAccess.subscription_start,
            OrgAppAccess.subscription_end,
            OrgAppAccess.tags,
            OrgAppAccess.notes
        ).select_from(
            Organization
        ).outerjoin(
            OrgAppAccess, Organization.id == OrgAppAccess.org_id
        ).outerjoin(
            AppList, OrgAppAccess.app_id == AppList.id
        ).where(
            Organization.id.in_(filtered_org_ids)
        )
        
        # No need to reapply filters here since they were already applied in base_query
        # The filtered_org_ids already contain only organizations matching all filters
            
        stmt = stmt.order_by(sort_column, AppList.name)
        
        result = await db.execute(stmt)
        rows = result.all()
        
        # Convert rows to grouped organization data
        orgs_data = []
        for (org_id, org_uq_id, org_name, org_type, app_id, app_uq_name_id, app_name, 
             is_active, access_level, subscription_start, subscription_end, tags, notes) in rows:
            # Create a combined object with app and org info
            app_with_org = type('AppWithOrg', (), {
                'id': app_id,
                'app_uq_name_id': app_uq_name_id,
                'name': app_name,
                'org_id': org_id,
                'org_uq_id': org_uq_id,
                'org_name': org_name,
                'org_type': org_type,
                'is_active': is_active,
                'access_level': access_level,
                'subscription_start': subscription_start,
                'subscription_end': subscription_end,
                'tags': tags,
                'notes': notes,
            })()
            
            orgs_data.append(app_with_org)
        
        # Format the response data grouped by organization
        org_apps_dict = defaultdict(list)
        
        # First pass: group apps by organization
        for row in orgs_data:
            org_apps_dict[row.org_id].append(row)
        
        # Second pass: create OrganizationWithAppsResponse objects
        org_apps: Dict[int, OrganizationWithAppsResponse] = {}
        for org_id, org_app_list in org_apps_dict.items():
            first_row = org_app_list[0]  # Get org info from first row
            
            # Create app list with access details for each app
            apps_in_org: List[AccessibleApp] = []
            for app_row in org_app_list:
                if app_row.id is not None and app_row.name is not None:
                    apps_in_org.append(AccessibleApp(
                        id=app_row.id,
                        app_uq_name_id=app_row.app_uq_name_id,
                        app_name=app_row.name,
                        is_active=app_row.is_active if app_row.is_active is not None else True,
                        access_level=app_row.access_level if app_row.access_level is not None else "basic",
                        subscription_start=app_row.subscription_start.isoformat() if app_row.subscription_start else None,
                        subscription_end=app_row.subscription_end.isoformat() if app_row.subscription_end else None,
                        tags=app_row.tags or [],
                        notes=app_row.notes
                    ))
            
            # Create organization response with only org-level data
            org_apps[org_id] = OrganizationWithAppsResponse(
                org_id=org_id,
                org_uq_id=first_row.org_uq_id,
                org_name=first_row.org_name,
                org_type=first_row.org_type,
                apps=apps_in_org,
                org_app_count=len(apps_in_org)
            )
        
        # Create final response
        response = OrgAppAccessListResponse(
            orgs=list(org_apps.values()),
            pagination=pagination_dict,
            filters=filters
        )

        # Return clean JSON response using model_dump()
        return StandardResponse(
            status=ResponseStatus.SUCCESS,
            message="Organization app access retrieved successfully",
            data=response.model_dump()
        )
        
    except Exception as e:
        logger.error(f"Error retrieving organization app access: {str(e)}")
        return StandardResponse(
            status=ResponseStatus.ERROR,
            message="Failed to retrieve organization app access",
            data=None
        )


# Test handler
if __name__ == "__main__":
    from common.utils.utils_test import test_handler
    
    form = ListOrgAppAccessForm(
        app_uq_name_id= "masi",  # Test with tags filter
        pagination=PaginationRequest(
            page=0,
            limit=5,
            sort_by="org_name",
            sort_dir="asc"
        )
    )
    
    print("Testing org app access list...")
    result = test_handler(handler, form, stage='dev')
    print(result)
