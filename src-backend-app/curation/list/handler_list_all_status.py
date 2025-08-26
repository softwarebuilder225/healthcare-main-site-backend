import logging
from pydantic import BaseModel, Field
from typing import Optional, List
from sqlalchemy import select, func, and_



from common.db.dependencies import DBSession
from common.models.api_models import StandardResponse, ResponseStatus
from common.utils.pagination import get_pagination_dict
from common.sqlalchemy_models.sites.curation import (
    SiteCurationMaster, 
    SiteCurationName, 
    SiteCurationLocation,
    SiteCurationCoordinates,
    SiteCurationVisibility,
    CurationVerificationStatus
)


logger = logging.getLogger(__name__)

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)

class ListAllStatusForm(BaseModel):
    """Request model for listing all status"""
    
    delete: Optional[bool] = Field(False, description="Include delete curations")
    rename: Optional[bool] = Field(False, description="Include rename curations") 
    location: Optional[bool] = Field(False, description="Include location curations")
    coordinates: Optional[bool] = Field(False, description="Include coordinates curations")
    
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
    
class CurationStatusResponse(BaseModel):
    """Response model for a curation status"""
    id: int
    kitsa_id: str
    status: str
    profile_id: str
    ctgov_name: str
    tags: Optional[List[str]] = None
    notes: Optional[str] = None
    change_reason: Optional[str] = None
    


async def handler(form: ListAllStatusForm, db: DBSession):
    """List pending curations based on individual filter flags"""
    
    
    try:
        
        table_mapping = {
            "delete": {"table": SiteCurationVisibility, "enabled": form.delete},
            "rename": {"table": SiteCurationName, "enabled": form.rename},
            "location": {"table": SiteCurationLocation, "enabled": form.location},
            "coordinates": {"table": SiteCurationCoordinates, "enabled": form.coordinates}
        }
        
        # Determine which tables to query based on filter flags
        #if no flags are set, return an error
        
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
    
        grouped_curations = {}
        total_count = 0
        
        for curation_type, config in enabled_tables.items():
            curation_table = config["table"]
            
            # Create a query for this specific table
            query = (
                select(
                    curation_table.id,
                    curation_table.kitsa_id,
                    curation_table.status,
                    curation_table.change_reason,
                    SiteCurationMaster.profile_id,
                    SiteCurationMaster.ctgov_name,
                    SiteCurationMaster.tags,
                    SiteCurationMaster.notes
                )
                .select_from(curation_table)
                .join(SiteCurationMaster, curation_table.kitsa_id == SiteCurationMaster.kitsa_id)
                .where(
                    and_(
                        curation_table.status == CurationVerificationStatus.PENDING,
                        curation_table.is_current == True
                    )
                )
            )
            
            # Apply additional filters to each query
            if form.kitsa_id:
                query = query.where(curation_table.kitsa_id == form.kitsa_id)
                
            if form.profile_id:
                query = query.where(SiteCurationMaster.profile_id == form.profile_id)
            
            
        
        # Create a subquery for counting
            count_query = select(func.count()).select_from(query.subquery())
            table_total = await db.scalar(count_query)
            total_count += table_total
            
            # Apply ordering and pagination for this table
            query = query.order_by(curation_table.id.desc())
            
            #pagination
            query = query.offset(form.page * form.limit).limit(form.limit)
            
            # Execute query for this table
            result = await db.execute(query)
            rows = result.fetchall()
            
            # Format results for this curation type
            curation_items = []
            for row in rows:
                item_data = CurationStatusResponse(
                    id=row.id,
                    kitsa_id=row.kitsa_id,
                    status=row.status.value if hasattr(row.status, 'value') else row.status,
                    profile_id=row.profile_id,
                    ctgov_name=row.ctgov_name,
                    tags=row.tags,
                    notes=row.notes,
                    change_reason=row.change_reason
                )
                curation_items.append(item_data.model_dump())
            
            # Add to grouped response
            grouped_curations[curation_type] = curation_items
            
        pagination = get_pagination_dict(
            total_count=total_count,
            page=form.page,
            limit=form.limit
        )    
        
        # Determine which types were actually queried
        enabled_types = list(enabled_tables.keys())
        
        return StandardResponse(
            status=ResponseStatus.SUCCESS,
            message=f"Pending curations retrieved successfully",
            data={
                **grouped_curations,
                "pagination": pagination,
                "enabled_types": enabled_types,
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
    request = ListAllStatusForm(page=0, limit=5)
    
    # Test with curation type filters
    # request = ListAllStatusForm(delete=True, rename=True, page=0, limit=5)
    
    # Test with additional filters
    # request = ListAllStatusForm(delete=True, rename=True, kitsa_id="KS-BBE207C0", page=0, limit=5)

    print(f"Filters: {request.model_dump()}")
    result = test_handler(handler, request, stage='dev')
    print(result)
