import logging
from typing import List, Optional, Dict, Any
from pydantic import BaseModel, Field
from sqlalchemy import select, func, desc, asc, and_, or_
from sqlalchemy.orm import selectinload

from common.db.dependencies import DBSession
from common.models.api_models import StandardResponse, ResponseStatus, PaginationRequest
from common.utils.pagination import get_pagination_dict
from common.sqlalchemy_models.apps.app import AppList

logger = logging.getLogger(__name__)


class ListAppsForm(BaseModel):
    """Form for listing apps with filtering and pagination"""
    
    name: Optional[str] = Field(None, description="Filter by name (partial match)")
    description: Optional[str] = Field(None, description="Filter by description (partial match)")
    category: Optional[List[str]] = Field(None, description="Filter by categories (finds records containing any of these categories)", alias="category[]")
    type: Optional[List[str]] = Field(None, description="Filter by types (finds records containing any of these types)", alias="type[]")
    vendor: Optional[str] = Field(None, description="Filter by vendor (partial match)")
    is_featured: Optional[bool] = Field(None, description="Filter by featured status")
    is_active: Optional[bool] = Field(None, description="Filter by active status")
    is_verified: Optional[bool] = Field(None, description="Filter by verified status")
    pagination: PaginationRequest = Field(default_factory=PaginationRequest, description="Pagination parameters")
    
    model_config = {
        "json_schema_extra": {
            "example": {
                "name": "EHR",
                "description": "Electronic Health Record",
                "category": ["EHR", "Clinical"],
                "type": ["Software"],
                "vendor": "Epic",
                "is_featured": True,
                "is_active": True,
                "is_verified": True,
                "pagination": {
                    "page": 0,
                    "limit": 20,
                    "sort_by": "name",
                    "sort_dir": "asc"
                }
            }
        }
    }


class AppListItem(BaseModel):
    """Response model for app list item"""
    
    id: int = Field(..., description="App ID")
    app_uq_name_id: str = Field(..., description="Unique app name ID")
    name: str = Field(..., description="App name")
    description: Optional[str] = Field(None, description="App description")
    category: List[str] = Field(default_factory=list, description="App categories")
    type: List[str] = Field(default_factory=list, description="App types")
    vendor: Optional[str] = Field(None, description="Vendor name")
    vendor_website: Optional[str] = Field(None, description="Vendor website")
    documentation_url: Optional[str] = Field(None, description="Documentation URL")
    support_email: Optional[str] = Field(None, description="Support email")
    support_phone: Optional[str] = Field(None, description="Support phone")
    version: Optional[str] = Field(None, description="App version")
    is_featured: bool = Field(False, description="Whether the app is featured")
    is_active: bool = Field(True, description="Whether the app is active")
    is_verified: bool = Field(False, description="Whether the app is verified")
    pricing_model: Dict[str, Any] = Field(default_factory=dict, description="Pricing model information")
    app_info: Dict[str, Any] = Field(default_factory=dict, description="App information")
    app_config: Dict[str, Any] = Field(default_factory=dict, description="App configuration")

    model_config = {"from_attributes": True}


async def handler(form: ListAppsForm, db: DBSession) -> StandardResponse:
    """List apps with filtering and pagination"""
    try:
        # Build base query
        query = select(AppList)
        count_query = select(func.count(AppList.id))
        
        # Build filters
        filters = []
        
        if form.name:
            filters.append(AppList.name.ilike(f"%{form.name}%"))
        
        if form.description:
            filters.append(AppList.description.ilike(f"%{form.description}%"))
            
        if form.vendor:
            filters.append(AppList.vendor.ilike(f"%{form.vendor}%"))
            
        if form.is_featured is not None:
            filters.append(AppList.is_featured == form.is_featured)
            
        if form.is_active is not None:
            filters.append(AppList.is_active == form.is_active)
            
        if form.is_verified is not None:
            filters.append(AppList.is_verified == form.is_verified)
        
        # Handle array filters for category and type
        if form.category:
            if isinstance(form.category, list) and form.category:
                # Create category conditions for each category using array-to-string conversion
                category_conditions = []
                for category in form.category:
                    # Convert array to delimited string and check for exact matches
                    # Use a unique delimiter to avoid partial matches
                    category_conditions.append(
                        func.array_to_string(AppList.category, '§§§').ilike(f'%{category}%')
                    )
                filters.append(or_(*category_conditions))
        
        if form.type:
            if isinstance(form.type, list) and form.type:
                # Create type conditions for each type using array-to-string conversion
                type_conditions = []
                for type_item in form.type:
                    # Convert array to delimited string and check for exact matches
                    # Use a unique delimiter to avoid partial matches
                    type_conditions.append(
                        func.array_to_string(AppList.type, '§§§').ilike(f'%{type_item}%')
                    )
                filters.append(or_(*type_conditions))
        
        # Apply filters
        if filters:
            query = query.where(and_(*filters))
            count_query = count_query.where(and_(*filters))
        
        # Get total count
        total_result = await db.execute(count_query)
        total_apps = total_result.scalar() or 0
        
        # Apply pagination and sorting
        offset = form.pagination.page * form.pagination.limit
        
        # Apply sorting
        sort_column = getattr(AppList, form.pagination.sort_by, AppList.name)
        if form.pagination.sort_dir.lower() == "desc":
            query = query.order_by(desc(sort_column))
        else:
            query = query.order_by(asc(sort_column))
        
        # Apply limit and offset
        query = query.limit(form.pagination.limit).offset(offset)
        
        # Execute query
        result = await db.execute(query)
        apps = result.scalars().all()
        
        # Prepare response items
        items = []
        for app in apps:
            item = AppListItem(
                id=app.id,
                app_uq_name_id=app.app_uq_name_id,
                name=app.name,
                description=app.description,
                category=app.category or [],
                type=app.type or [],
                vendor=app.vendor,
                vendor_website=app.vendor_website,
                documentation_url=app.documentation_url,
                support_email=app.support_email,
                support_phone=app.support_phone,
                version=app.version,
                is_featured=app.is_featured,
                is_active=app.is_active,
                is_verified=app.is_verified,
                pricing_model=app.pricing_model or {},
                app_info=app.app_info or {},
                app_config=app.app_config or {}
            )
            items.append(item.model_dump())
        
        # Get pagination info
        pagination_info = get_pagination_dict(
            total_count=total_apps,
            page=form.pagination.page,
            limit=form.pagination.limit
        )
        
        return StandardResponse(
            status=ResponseStatus.SUCCESS,
            message="Apps retrieved successfully",
            data={
                "items": items,
                "pagination": pagination_info
            }
        )
        
    except Exception as e:
        logger.error(f"Error retrieving apps: {str(e)}")
        return StandardResponse(
            status=ResponseStatus.ERROR,
            message="Failed to retrieve apps",
            data=None
        )


# Test handler
if __name__ == "__main__":
    from common.utils.utils_test import test_handler
    
    form = ListAppsForm(
        is_active=True,
        pagination=PaginationRequest(
            page=0,
            limit=10,
            sort_by="name",
            sort_dir="asc"
        )
    )
    
    print("Testing apps list...")
    result = test_handler(handler, form, stage='dev')
    print(result)
