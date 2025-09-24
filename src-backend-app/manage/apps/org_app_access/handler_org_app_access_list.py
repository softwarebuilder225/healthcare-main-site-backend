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
    org_id: Optional[int] = Field(None, description="Filter by organization ID")
    is_active: Optional[bool] = Field(None, description="Filter by active status")
    access_level: Optional[str] = Field(None, description="Filter by access level")
    pagination: PaginationRequest = Field(default_factory=PaginationRequest, description="Pagination parameters")
    
    model_config = {
        "json_schema_extra": {
            "example": {
                "app_id": 1,
                "org_id": 5,
                "is_active": True,
                "access_level": "premium",
                "pagination": {
                    "page": 0,
                    "limit": 20,
                    "sort_by": "org_name",
                    "sort_dir": "asc"
                }
            }
        }
    }


class AppInfo(BaseModel):
    """Response model for a single app with its access details"""
    id: int = Field(..., description="App ID")
    app_uq_name_id: str = Field(..., description="Unique app name ID")
    name: str = Field(..., description="App name")
    description: Optional[str] = Field(None, description="App description")
    category: List[str] = Field(default_factory=list, description="App categories")
    type: List[str] = Field(default_factory=list, description="App types")
    vendor: Optional[str] = Field(None, description="Vendor name")
    is_featured: bool = Field(False, description="Whether the app is featured")
    is_active: bool = Field(True, description="Whether the app is active")
    is_verified: bool = Field(False, description="Whether the app is verified")
    access_level: str = Field("basic", description="Access level for this organization")
    subscription_start: Optional[str] = Field(None, description="Subscription start date")
    subscription_end: Optional[str] = Field(None, description="Subscription end date")
    tags: List[str] = Field(default_factory=list, description="Access tags")
    notes: Optional[str] = Field(None, description="Access notes")
    additional_config: Dict[str, Any] = Field(default_factory=dict, description="Additional configuration")
    usage_metrics: Dict[str, Any] = Field(default_factory=dict, description="Usage metrics")


class OrganizationWithAppsResponse(BaseModel):
    """Organization information with its accessible apps"""
    org_id: int = Field(..., description="Organization ID")
    org_uq_id: Optional[str] = Field(None, description="Organization unique ID")
    org_name: Optional[str] = Field(None, description="Organization name")
    org_type: Optional[str] = Field(None, description="Organization type")
    apps: List[AppInfo] = Field(default_factory=list, description="Apps accessible to this organization")
    app_count: int = Field(0, description="Number of apps accessible to this organization")


class OrgAppAccessListResponse(BaseModel):
    """Complete response model for organization app access list"""
    orgs: List[OrganizationWithAppsResponse] = Field(..., description="List of organizations with their accessible apps")
    pagination: Dict[str, Any] = Field(..., description="Pagination information")
    filters: Optional[Dict[str, Any]] = Field(None, description="Applied filters")


def _build_filtered_query(filters: Optional[Dict[str, Any]] = None):
    """Build the base filtered query for organizations with app access"""
    
    # Always join with access tables to only get organizations that have app access
    base_query = select(
        Organization.id,
        Organization.org_uq_id,
        Organization.name,
        Organization.org_type
    ).select_from(
        Organization
    ).join(
        OrgAppAccess, Organization.id == OrgAppAccess.org_id
    ).join(
        AppList, OrgAppAccess.app_id == AppList.id
    )
    
    # Apply filters if any
    if filters:
        if filters.get('app_id'):
            condition = OrgAppAccess.app_id == filters['app_id']
            base_query = base_query.where(condition)
            
        if filters.get('org_id'):
            condition = Organization.id == filters['org_id']
            base_query = base_query.where(condition)
            
        if filters.get('is_active') is not None:
            condition = OrgAppAccess.is_active == filters['is_active']
            base_query = base_query.where(condition)
            
        if filters.get('access_level'):
            condition = OrgAppAccess.access_level == filters['access_level']
            base_query = base_query.where(condition)

    return base_query


async def _format_apps_response(orgs_data, pagination_dict, filters) -> OrgAppAccessListResponse:
    """Format the response data grouped by organization"""
    
    # Group organizations by org_id using defaultdict
    org_apps_dict = defaultdict(list)
    
    # First pass: group apps by organization
    for row in orgs_data:
        org_apps_dict[row.org_id].append(row)
    
    # Second pass: create OrganizationWithAppsResponse objects
    org_apps: Dict[int, OrganizationWithAppsResponse] = {}
    for org_id, org_app_list in org_apps_dict.items():
        first_app = org_app_list[0]  # Get org info from first app
        apps_in_org: List[AppInfo] = [
            AppInfo(
                id=app.id,
                app_uq_name_id=app.app_uq_name_id,
                name=app.name,
                description=app.description,
                category=app.category or [],
                type=app.type or [],
                vendor=app.vendor,
                is_featured=app.is_featured,
                is_active=app.is_active,
                is_verified=app.is_verified,
                access_level=app.access_level,
                subscription_start=app.subscription_start.isoformat() if app.subscription_start else None,
                subscription_end=app.subscription_end.isoformat() if app.subscription_end else None,
                tags=app.tags or [],
                notes=app.notes,
                additional_config=app.additional_config or {},
                usage_metrics=app.usage_metrics or {}
            ) for app in org_app_list
        ]
        
        org_apps[org_id] = OrganizationWithAppsResponse(
            org_id=org_id,
            org_uq_id=first_app.org_uq_id,
            org_name=first_app.org_name,
            org_type=first_app.org_type,
            apps=apps_in_org,
            app_count=len(apps_in_org)
        )
    
    return OrgAppAccessListResponse(
        orgs=list(org_apps.values()),
        pagination=pagination_dict,
        filters=filters
    )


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
        if form.org_id:
            filters['org_id'] = form.org_id
        if form.is_active is not None:
            filters['is_active'] = form.is_active
        if form.access_level:
            filters['access_level'] = form.access_level
        
        # Build the filtered query (this contains all filter logic in one place)
        filtered_query = _build_filtered_query(filters)
        
        # Count total organizations from the filtered query
        count_query = select(func.count(func.distinct(filtered_query.subquery().c.id)))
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
        paginated_query = filtered_query.order_by(sort_column).offset(page * limit).limit(limit)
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

        # Now get all app access data for these specific organizations
        # Apply the same filters to ensure we only get the requested data
        stmt = select(
            AppList,
            OrgAppAccess.org_id,
            OrgAppAccess.is_active,
            OrgAppAccess.access_level,
            OrgAppAccess.subscription_start,
            OrgAppAccess.subscription_end,
            OrgAppAccess.tags,
            OrgAppAccess.notes,
            OrgAppAccess.additional_config,
            OrgAppAccess.usage_metrics,
            Organization.org_uq_id,
            Organization.name.label('org_name'),
            Organization.org_type
        ).select_from(
            AppList
        ).join(
            OrgAppAccess, AppList.id == OrgAppAccess.app_id
        ).join(
            Organization, OrgAppAccess.org_id == Organization.id
        ).where(
            Organization.id.in_(filtered_org_ids)
        )
        
        # Apply the same filters to this query if specified
        if filters.get('app_id'):
            stmt = stmt.where(OrgAppAccess.app_id == filters['app_id'])
        if filters.get('is_active') is not None:
            stmt = stmt.where(OrgAppAccess.is_active == filters['is_active'])
        if filters.get('access_level'):
            stmt = stmt.where(OrgAppAccess.access_level == filters['access_level'])
            
        stmt = stmt.order_by(sort_column)
        
        result = await db.execute(stmt)
        rows = result.all()
        
        # Convert rows to the expected format for _format_apps_response
        orgs_data = []
        for (app, org_id, is_active, access_level, sub_start, sub_end, tags, notes, 
             add_config, usage_metrics, org_uq_id, org_name, org_type) in rows:
            
            # Create a combined object with all the app attributes plus org info and access details
            app_with_org = type('AppWithOrg', (), {
                'id': app.id,
                'app_uq_name_id': app.app_uq_name_id,
                'name': app.name,
                'description': app.description,
                'category': app.category,
                'type': app.type,
                'vendor': app.vendor,
                'is_featured': app.is_featured,
                'is_active': app.is_active,
                'is_verified': app.is_verified,
                'org_id': org_id,
                'org_uq_id': org_uq_id,
                'org_name': org_name,
                'org_type': org_type,
                'access_level': access_level,
                'subscription_start': sub_start,
                'subscription_end': sub_end,
                'tags': tags,
                'notes': notes,
                'additional_config': add_config,
                'usage_metrics': usage_metrics,
            })()
            
            orgs_data.append(app_with_org)
        
        # Format the response
        response = await _format_apps_response(orgs_data, pagination_dict, filters)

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
        is_active=True,
        pagination=PaginationRequest(
            page=0,
            limit=10,
            sort_by="org_name",
            sort_dir="asc"
        )
    )
    
    print("Testing org app access list...")
    result = test_handler(handler, form, stage='dev')
    print(result)
