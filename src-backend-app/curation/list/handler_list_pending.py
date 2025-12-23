import logging
from pydantic import BaseModel, Field
from typing import Optional, List, Literal, Union
from sqlalchemy import select, func, and_, union_all, text, literal, case, cast
from sqlalchemy.sql import sqltypes

from common.db.dependencies import DBSession
from common.models.api_models import StandardResponse, ResponseStatus
from common.utils.pagination import get_pagination_dict
from common.sqlalchemy_models.sites.site import KitsaSite, KitsaSiteNameLocation
from common.sqlalchemy_models.sites.curation import (
    SiteCurationMaster, 
    SiteCurationName, 
    SiteCurationLocation, 
    SiteCurationCoordinates, 
    SiteCurationVisibility,
    SiteCurationMerge,
    CurationStatus, 
    CurationVerificationStatus
)

logger = logging.getLogger(__name__)

class ListAllStatusForm(BaseModel):
    """Request model for listing all status"""
    
    delete: Optional[bool] = Field(False, description="Include delete curations")
    rename: Optional[bool] = Field(False, description="Include rename curations") 
    location: Optional[bool] = Field(False, description="Include location curations")
    coordinates: Optional[bool] = Field(False, description="Include coordinates curations")
    merge: Optional[bool] = Field(False, description="Include merge curations")
    
    # Optional additional filters
    kitsa_id: Optional[str] = Field(None, description="Filter by kitsa_id")
    profile_id: Optional[str] = Field(None, description="Filter by profile_id")
    
    page: int = Field(0, ge=0, description="Page number (0-indexed)")
    limit: int = Field(20, ge=1, le=100, description="Number of results per page")
    
    model_config = {
        "json_schema_extra": {
            "example": {
                "delete": True,
                "rename": True,
                "location": False,
                "coordinates": False,
                "page": 0,
                "limit": 20
            }
        }
    }
    
class BaseCurationResponse(BaseModel):
    """Base response model with common fields for all curation types"""
    id: int
    kitsa_id: str
    site_id: int = Field(..., description="Site ID from KitsaSite.id")
    status: str
    profile_id: str
    operation_type: str
    tags: Optional[List[str]] = None
    notes: Optional[str] = None
    change_reason: Optional[str] = None
    created_at: Optional[str] = Field(None, description="When the curation was created")
    updated_at: Optional[str] = Field(None, description="When the curation was last updated")
    
    # Current site information from KitsaSiteNameLocation (latest addresses)
    current_name: Optional[str] = Field(None, description="Current site name")
    current_address: Optional[str] = Field(None, description="Current address")
    current_address2: Optional[str] = Field(None, description="Current address2")
    current_city: Optional[str] = Field(None, description="Current city")
    current_state: Optional[str] = Field(None, description="Current state")
    current_zip: Optional[str] = Field(None, description="Current zip")
    current_country: Optional[str] = Field(None, description="Current country")
    current_latitude: Optional[float] = Field(None, description="Current latitude")
    current_longitude: Optional[float] = Field(None, description="Current longitude")
    
    # Additional KitsaSite fields
    is_verified: Optional[bool] = Field(None, description="Site verification status")
    is_parent: Optional[bool] = Field(None, description="Whether site is a parent site")
    is_ehr_connected: Optional[bool] = Field(None, description="Whether site has EHR connection")
    profile_completion: Optional[float] = Field(None, description="Site profile completion percentage")

class DeleteInfo(BaseModel):
    """Information specific to delete operations"""
    is_visible: bool = Field(..., description="Visibility flag from site_curation_visibility")

class RenameInfo(BaseModel):
    """Information specific to rename operations"""
    name: str = Field(..., description="Proposed new name from site_curation_name")

class LocationInfo(BaseModel):
    """Information specific to location operations"""
    address: Optional[str] = Field(None, description="Proposed address")
    address2: Optional[str] = Field(None, description="Proposed address2")
    city: Optional[str] = Field(None, description="Proposed city")
    state: Optional[str] = Field(None, description="Proposed state")
    zip: Optional[str] = Field(None, description="Proposed zip")
    country: Optional[str] = Field(None, description="Proposed country")

class CoordinatesInfo(BaseModel):
    """Nested info for coordinates operations"""
    latitude: Optional[float] = None
    longitude: Optional[float] = None


class MergeInfo(BaseModel):
    """Nested info for merge operations"""
    target_kitsa_id: Optional[str] = None
    target_site_id: Optional[int] = None
    target_profile_id: Optional[str] = None
    target_name: Optional[str] = None
    target_address: Optional[str] = None
    target_address2: Optional[str] = None
    target_city: Optional[str] = None
    target_state: Optional[str] = None
    target_zip: Optional[str] = None
    target_country: Optional[str] = None
    target_latitude: Optional[float] = None
    target_longitude: Optional[float] = None
    target_is_verified: Optional[bool] = None
    target_is_parent: Optional[bool] = None
    target_is_ehr_connected: Optional[bool] = None
    target_profile_completion: Optional[float] = None

class DeleteCurationResponse(BaseCurationResponse):
    """Response model for delete curation operations"""
    operation_type: str = Field("delete", description="Operation type")
    delete_info: DeleteInfo = Field(..., description="Delete operation details")

class RenameCurationResponse(BaseCurationResponse):
    """Response model for rename curation operations"""
    operation_type: str = Field("rename", description="Operation type")
    rename_info: RenameInfo = Field(..., description="Rename operation details")

class LocationCurationResponse(BaseCurationResponse):
    """Response model for location curation operations"""
    operation_type: str = Field("location", description="Operation type")
    location_info: LocationInfo = Field(..., description="Location operation details")

class CoordinatesCurationResponse(BaseCurationResponse):
    """Response model for coordinates curation operations"""
    operation_type: Literal["coordinates"] = "coordinates"
    coordinates_info: CoordinatesInfo


class MergeCurationResponse(BaseCurationResponse):
    """Response model for merge curation operations"""
    operation_type: Literal["merge"] = "merge"
    merge_info: MergeInfo


# Union type for different curation responses
CurationResponse = Union[
    DeleteCurationResponse, 
    RenameCurationResponse, 
    LocationCurationResponse, 
    CoordinatesCurationResponse,
    MergeCurationResponse
]
    


async def handler(form: ListAllStatusForm, db: DBSession):
    """List pending curations in a unified table sorted by update status using optimized UNION query"""
    
    try:
        table_mapping = {
            "delete": {"table": SiteCurationVisibility, "enabled": form.delete},
            "rename": {"table": SiteCurationName, "enabled": form.rename},
            "location": {"table": SiteCurationLocation, "enabled": form.location},
            "coordinates": {"table": SiteCurationCoordinates, "enabled": form.coordinates},
            "merge": {"table": SiteCurationMerge, "enabled": form.merge}
        }
        
        # Determine which tables to query based on filter flags
        any_filter_enabled = any(config["enabled"] for config in table_mapping.values())
        
        if not any_filter_enabled:
            # No specific filters enabled - query all tables
            enabled_tables = {name: config for name, config in table_mapping.items()}
        else:
            # Only query tables with enabled filters
            enabled_tables = {
                name: config for name, config in table_mapping.items() 
                if config["enabled"]
            }
    
        # Build individual queries for each enabled table
        queries = []
        
        for curation_type, config in enabled_tables.items():
            curation_table = config["table"]
            
            # Base fields common to all tables (no more operation-specific NULL fields)
            base_fields = [
                curation_table.id,
                curation_table.kitsa_id,
                KitsaSite.id.label('site_id'),
                KitsaSite.profile_id,  # Get profile_id from sites.sites, not curation_master
                curation_table.status,
                curation_table.change_reason,
                curation_table.created_at,
                curation_table.updated_at,
                SiteCurationMaster.tags,
                SiteCurationMaster.notes,
                literal(curation_type).label('operation_type'),
                
                # Current site information from KitsaSiteNameLocation (latest addresses)
                KitsaSiteNameLocation.name.label('current_name'),
                KitsaSiteNameLocation.address.label('current_address'),
                KitsaSiteNameLocation.address2.label('current_address2'),
                KitsaSiteNameLocation.city.label('current_city'),
                KitsaSiteNameLocation.state.label('current_state'),
                KitsaSiteNameLocation.zip.label('current_zip'),
                KitsaSiteNameLocation.country.label('current_country'),
                KitsaSiteNameLocation.latitude.label('current_latitude'),
                KitsaSiteNameLocation.longitude.label('current_longitude'),
                
                # KitsaSite fields for base site info
                KitsaSite.is_verified,
                KitsaSite.is_parent,
                KitsaSite.is_ehr_connected,
                KitsaSite.profile_completion
            ]
            
            # Create operation-specific JSONB data based on table type
            if curation_type == "rename":
                operation_data = func.json_build_object(
                    'name', curation_table.name
                ).label('operation_data')
            elif curation_type == "location":
                operation_data = func.json_build_object(
                    'address', curation_table.address,
                    'address2', curation_table.address2,
                    'city', curation_table.city,
                    'state', curation_table.state,
                    'zip', curation_table.zip,
                    'country', curation_table.country
                ).label('operation_data')
            elif curation_type == "coordinates":
                operation_data = func.json_build_object(
                    'latitude', curation_table.latitude,
                    'longitude', curation_table.longitude,
                    'coordinate_source', curation_table.coordinate_source
                ).label('operation_data')
            elif curation_type == "delete":
                operation_data = func.json_build_object(
                    'is_visible', curation_table.is_visible,
                    'visibility_action', case(
                        (curation_table.is_visible == False, 'DELETE'),
                        else_='SHOW'
                    )
                ).label('operation_data')
            elif curation_type == "merge":
                # For merge operations, include target site information
                operation_data = func.json_build_object(
                    'target_kitsa_id', curation_table.target_kitsa_id,
                    'target_site_id', func.coalesce(text("target_site.id"), literal(None)),
                    'target_profile_id', func.coalesce(text("target_site.profile_id"), literal(None)),
                    'target_name', func.coalesce(text("target_location.name"), literal(None)),
                    'target_address', func.coalesce(text("target_location.address"), literal(None)),
                    'target_address2', func.coalesce(text("target_location.address2"), literal(None)),
                    'target_city', func.coalesce(text("target_location.city"), literal(None)),
                    'target_state', func.coalesce(text("target_location.state"), literal(None)),
                    'target_zip', func.coalesce(text("target_location.zip"), literal(None)),
                    'target_country', func.coalesce(text("target_location.country"), literal(None)),
                    'target_latitude', func.coalesce(text("target_location.latitude"), literal(None)),
                    'target_longitude', func.coalesce(text("target_location.longitude"), literal(None)),
                    'target_is_verified', func.coalesce(text("target_site.is_verified"), literal(None)),
                    'target_is_parent', func.coalesce(text("target_site.is_parent"), literal(None)),
                    'target_is_ehr_connected', func.coalesce(text("target_site.is_ehr_connected"), literal(None)),
                    'target_profile_completion', func.coalesce(text("target_site.profile_completion"), literal(None))
                ).label('operation_data')
            
            # Combine base fields with operation data
            all_fields = base_fields + [operation_data]
            
            # Create a standardized query for this table
            query = (
                select(*all_fields)
                .select_from(curation_table)
                .join(SiteCurationMaster, curation_table.kitsa_id == SiteCurationMaster.kitsa_id)
                .join(KitsaSite, SiteCurationMaster.kitsa_id == KitsaSite.kitsa_id)
                .outerjoin(KitsaSiteNameLocation, KitsaSite.id == KitsaSiteNameLocation.site_id)
            )
            
            # Add special joins for merge operations to get target site information
            if curation_type == "merge":
                # Create aliases for target site tables to avoid naming conflicts
                target_site = KitsaSite.__table__.alias('target_site')
                target_location = KitsaSiteNameLocation.__table__.alias('target_location')
                
                query = query.outerjoin(
                    target_site, curation_table.target_kitsa_id == target_site.c.kitsa_id
                ).outerjoin(
                    target_location, 
                    target_site.c.id == target_location.c.site_id
                )
            
            query = query.where(
                curation_table.status == CurationVerificationStatus.PENDING
                # Removed is_current == True filter to include all pending curations
            )
            
            # Apply additional filters
            if form.kitsa_id:
                query = query.where(curation_table.kitsa_id == form.kitsa_id)
                
            if form.profile_id:
                # Filter by profile_id from sites.sites (not curation_master)
                query = query.where(KitsaSite.profile_id == form.profile_id)
            
            queries.append(query)
        
        # If no queries (shouldn't happen but safety check)
        if not queries:
            return StandardResponse(
                status=ResponseStatus.SUCCESS,
                message="No curations found with current filters",
                data={
                    "curations": [],
                    "pagination": get_pagination_dict(0, form.page, form.limit),
                    "total_pending": 0
        }
            )
        
        # Combine all queries with UNION ALL
        if len(queries) == 1:
            combined_query = queries[0]
        else:
            combined_query = union_all(*queries)
        
        # Create the final query with ordering and pagination
        final_query = (
            select(text('*'))
            .select_from(combined_query.alias('combined_curations'))
            .order_by(text('updated_at ASC'))  # Oldest first for processing
        )
        
        # Get total count before pagination
        count_query = select(func.count()).select_from(combined_query.alias('combined_curations'))
        total_count = await db.scalar(count_query)
        
        # Apply pagination
        paginated_query = final_query.offset(form.page * form.limit).limit(form.limit)
        
        # Execute the paginated query
        result = await db.execute(paginated_query)
        rows = result.fetchall()
        
        # Format results
        curations = []
        for row in rows:
            # Base data common to all operation types
            base_data = {
                "id": row.id,
                "kitsa_id": row.kitsa_id,
                "site_id": row.site_id,
                "status": row.status.value if hasattr(row.status, 'value') else row.status,
                "profile_id": row.profile_id,
                "operation_type": row.operation_type,
                "tags": row.tags,
                "notes": row.notes,
                "change_reason": row.change_reason,
                "created_at": row.created_at.isoformat() if row.created_at else None,
                "updated_at": row.updated_at.isoformat() if row.updated_at else None,
                
                # Current site information from KitsaSiteNameLocation (latest addresses)
                "current_name": getattr(row, 'current_name', None),
                "current_address": getattr(row, 'current_address', None),
                "current_address2": getattr(row, 'current_address2', None),
                "current_city": getattr(row, 'current_city', None),
                "current_state": getattr(row, 'current_state', None),
                "current_zip": getattr(row, 'current_zip', None),
                "current_country": getattr(row, 'current_country', None),
                "current_latitude": float(getattr(row, 'current_latitude')) if getattr(row, 'current_latitude', None) is not None else None,
                "current_longitude": float(getattr(row, 'current_longitude')) if getattr(row, 'current_longitude', None) is not None else None,
                
                # Additional KitsaSite fields
                "is_verified": getattr(row, 'is_verified', None),
                "is_parent": getattr(row, 'is_parent', None),
                "is_ehr_connected": getattr(row, 'is_ehr_connected', None),
                "profile_completion": float(getattr(row, 'profile_completion')) if getattr(row, 'profile_completion', None) is not None else None,
            }
            
            # Parse operation_data JSONB and create operation-specific response
            operation_data = getattr(row, 'operation_data', {}) or {}
            
            # Create operation-specific response based on operation type
            if row.operation_type == "delete":
                delete_info = DeleteInfo(
                    is_visible=operation_data.get('is_visible', True)
                )
                item_data = DeleteCurationResponse(
                    **base_data,
                    delete_info=delete_info
                )
            elif row.operation_type == "rename":
                rename_info = RenameInfo(
                    name=operation_data.get('name', '')
                )
                item_data = RenameCurationResponse(
                    **base_data,
                    rename_info=rename_info
                )
            elif row.operation_type == "location":
                location_info = LocationInfo(
                    address=operation_data.get('address', None),
                    address2=operation_data.get('address2', None),
                    city=operation_data.get('city', None),
                    state=operation_data.get('state', None),
                    zip=operation_data.get('zip', None),
                    country=operation_data.get('country', None)
                )
                item_data = LocationCurationResponse(
                    **base_data,
                    location_info=location_info
                )
            elif row.operation_type == "coordinates":
                coordinates_info = CoordinatesInfo(
                    latitude=float(operation_data.get('latitude', 0.0)) if operation_data.get('latitude') is not None else 0.0,
                    longitude=float(operation_data.get('longitude', 0.0)) if operation_data.get('longitude') is not None else 0.0,
                    coordinate_source=operation_data.get('coordinate_source', None)
                )
                item_data = CoordinatesCurationResponse(
                    **base_data,
                    coordinates_info=coordinates_info
                )
            elif row.operation_type == "merge":
                # For merge operations, extract target site info from operation_data JSONB
                merge_info = MergeInfo(
                    target_kitsa_id=operation_data.get('target_kitsa_id', None),
                    target_site_id=operation_data.get('target_site_id', None),
                    target_profile_id=operation_data.get('target_profile_id', None),
                    target_name=operation_data.get('target_name', None),
                    target_address=operation_data.get('target_address', None),
                    target_address2=operation_data.get('target_address2', None),
                    target_city=operation_data.get('target_city', None),
                    target_state=operation_data.get('target_state', None),
                    target_zip=operation_data.get('target_zip', None),
                    target_country=operation_data.get('target_country', None),
                    target_latitude=float(operation_data.get('target_latitude')) if operation_data.get('target_latitude') is not None else None,
                    target_longitude=float(operation_data.get('target_longitude')) if operation_data.get('target_longitude') is not None else None,
                    target_is_verified=operation_data.get('target_is_verified', None),
                    target_is_parent=operation_data.get('target_is_parent', None),
                    target_is_ehr_connected=operation_data.get('target_is_ehr_connected', None),
                    target_profile_completion=float(operation_data.get('target_profile_completion')) if operation_data.get('target_profile_completion') is not None else None
                )
                item_data = MergeCurationResponse(
                    **base_data,
                    merge_info=merge_info
                )
            else:
                # This should not happen since we control the operation types
                continue
                
            curations.append(item_data.model_dump())
        
        pagination = get_pagination_dict(
            total_count=total_count,
            page=form.page,
            limit=form.limit
        )    
                
        return StandardResponse(
            status=ResponseStatus.SUCCESS,
            message=f"Pending curations retrieved successfully",
            data={
                "curations": curations,
                "pagination": pagination,
                "total_pending": total_count
            }
        )
        
    except Exception as e:
        logger.error(f"Error listing pending curations: {str(e)}")
        return StandardResponse(
            status=ResponseStatus.ERROR,
            message=f"Error listing pending curations: {str(e)}",
            data=None
        )

if __name__ == "__main__":
    from common.utils.utils_test import test_handler
    
    # Test all curations (no filters)
    request = ListAllStatusForm(page=0, limit=10)
    
    # Test with curation type filters including merge
    # request = ListAllStatusForm(delete=True, rename=True, merge=True, page=0, limit=5)
    
    # Test with additional filters
    # request = ListAllStatusForm(delete=True, rename=True, merge=True, kitsa_id="KS-BBE207C0", page=0, limit=5)
    result = test_handler(handler, request, stage='dev')
    print(result)
