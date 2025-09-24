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


class AccessibleApp(BaseModel):
    """Response model for a single accessible app"""
    id: int = Field(..., description="App ID")
    app_name: str = Field(..., description="App name")


class OrganizationWithAppsResponse(BaseModel):
    """Organization information with its accessible apps"""
    org_id: int = Field(..., description="Organization ID")
    org_uq_id: Optional[str] = Field(None, description="Organization unique ID")
    org_name: Optional[str] = Field(None, description="Organization name")
    org_type: Optional[str] = Field(None, description="Organization type")
    is_active: bool = Field(True, description="Whether the access is active")
    access_level: str = Field("basic", description="Access level")
    subscription_start: Optional[str] = Field(None, description="Subscription start date")
    subscription_end: Optional[str] = Field(None, description="Subscription end date")
    tags: List[str] = Field(default_factory=list, description="Access tags")
    notes: Optional[str] = Field(None, description="Access notes")
    accessible_apps: List[AccessibleApp] = Field(default_factory=list, description="Apps accessible to this organization")
    org_app_count: int = Field(0, description="Number of apps accessible to this organization")


class OrgAppAccessListResponse(BaseModel):
    """Complete response model for organization app access list"""
    orgs: List[OrganizationWithAppsResponse] = Field(..., description="List of organizations with their accessible apps")
    pagination: Dict[str, Any] = Field(..., description="Pagination information")
    filters: Optional[Dict[str, Any]] = Field(None, description="Applied filters")


def _build_filtered_query(filters: Optional[Dict[str, Any]] = None):
    """Build the base filtered query for organizations"""
    
    # Always start with all organizations
    base_query = select(
        Organization.id,
        Organization.org_uq_id,
        Organization.name,
        Organization.org_type
    ).select_from(Organization)
    
    # Apply org_id filter if specified
    if filters and filters.get('org_id'):
        condition = Organization.id == filters['org_id']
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
        apps_in_org: List[AccessibleApp] = [
            AccessibleApp(
                id=app.id,
                app_name=app.name
            ) for app in org_app_list if app.id is not None and app.name is not None
        ]
        
        # Get access details from the first app (they should be the same for all apps in the org)
        access_is_active = first_app.is_active if first_app.is_active is not None else True
        access_level = first_app.access_level if first_app.access_level is not None else "basic"
        subscription_start = first_app.subscription_start.isoformat() if first_app.subscription_start else None
        subscription_end = first_app.subscription_end.isoformat() if first_app.subscription_end else None
        access_tags = first_app.tags or []
        access_notes = first_app.notes
        
        org_apps[org_id] = OrganizationWithAppsResponse(
            org_id=org_id,
            org_uq_id=first_app.org_uq_id,
            org_name=first_app.org_name,
            org_type=first_app.org_type,
            is_active=access_is_active,
            access_level=access_level,
            subscription_start=subscription_start,
            subscription_end=subscription_end,
            tags=access_tags,
            notes=access_notes,
            accessible_apps=apps_in_org,
            org_app_count=len(apps_in_org)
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
        
        # Build the filtered query for organizations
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

        # Get all organizations with their app access data - start from organizations
        stmt = select(
            Organization.id,
            Organization.org_uq_id,
            Organization.name,
            Organization.org_type,
            AppList.id.label('app_id'),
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
        
        # Apply app-specific filters if specified
        if filters.get('app_id'):
            stmt = stmt.where(AppList.id == filters['app_id'])
        if filters.get('is_active') is not None:
            stmt = stmt.where(OrgAppAccess.is_active == filters['is_active'])
        if filters.get('access_level'):
            stmt = stmt.where(OrgAppAccess.access_level == filters['access_level'])
            
        stmt = stmt.order_by(sort_column, AppList.name)
        
        result = await db.execute(stmt)
        rows = result.all()
        
        # Convert rows to the expected format for _format_apps_response
        orgs_data = []
        for (org_id, org_uq_id, org_name, org_type, app_id, app_name, 
             is_active, access_level, subscription_start, subscription_end, tags, notes) in rows:
            # Create a combined object with app and org info
            app_with_org = type('AppWithOrg', (), {
                'id': app_id,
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
