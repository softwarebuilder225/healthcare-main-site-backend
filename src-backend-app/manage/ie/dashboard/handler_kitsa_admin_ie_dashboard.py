import json
from typing                         import Any, Dict
from sqlalchemy                     import asc, text, func, distinct, case, cast, String
from sqlalchemy.sql                 import select
from sqlalchemy.dialects.postgresql import JSONB, array
import logging
import uuid
from typing import Optional
from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError
from datetime import datetime, timezone
from pydantic import BaseModel, Field, field_validator
import traceback
from common.db.dependencies import DBSession
from common.models.api_models import StandardResponse, ResponseStatus, PaginationRequest
from common.sqlalchemy_models.smart_match        import IESource
from common.sqlalchemy_models.smart_match import MyPreScreening, PreScreeningStudies
from common.sqlalchemy_models.user.org        import Organization
from common.utils.util_user_permissions import check_kitsa_admin_superadmin
from common.utils.pagination import get_pagination_dict
import traceback
logger = logging.getLogger(__name__)
logging.basicConfig(level=logging.INFO)


class KitsaAdminIEDashboardForm(BaseModel):
    user_id: int = Field(..., description="User ID making the request - Added by system")
    pagination: PaginationRequest = Field(default_factory=PaginationRequest, description="Pagination parameters")
    filters: Optional[Dict[str, Any]] = Field(None, description="Filters to apply to the group list")
    model_config = {
        "json_schema_extra": {
            "example": {
                "user_id": 1,
                "pagination": {
                    "page": 0,
                    "limit": 20,
                    "sort_by": "name",
                    "sort_dir": "asc"
                },
                "filters": {
                    "trial_id": "NCT01234567",
                    'version_name': 'v1.0',
                    'split_yn': True,
                    'query_mapped_yn': False,
                    'notes': 'important note',
                    'tags': ['tag1', 'tag2']
                }
            }
        }
    }

class IEDashboardItem(BaseModel):
    trial_id: str
    version_id: int
    version_name: Optional[str]
    split_yn: Optional[bool]
    query_mapped_yn: Optional[bool]
    query_registered_yn: Optional[bool]
    interim_yn: Optional[bool]
    source: Optional[str]
    notes: Optional[str]
    tags: Optional[list]
    trial_display_name: Optional[str]
    org_ids: Optional[list[Dict[str, Any]]]


    @field_validator('org_ids', mode='before')
    def parse_org_ids(cls, v):
        if isinstance(v, list):
            return [json.loads(x) if isinstance(x, str) else x for x in v]
        return v

class IEDashboardResponse(BaseModel):
    total: int
    data: list[IEDashboardItem]
    pagination: Dict[str, Any]
    filters: Optional[Dict[str, Any]] = None

def _build_filtered_query(filters: Optional[Dict[str, Any]] = None):
    """Build the base filtered query for groups"""
    
    base_query = select(IESource)
    
    if filters.get('trial_id'):
        condition = IESource.trial_id == filters['trial_id']
        base_query = base_query.where(condition)
        
        
    if filters.get('version_name'):
        version_name = filters['version_name']
        base_query = base_query.filter(IESource.version_name.ilike(f"%{version_name}%"))

    if filters.get('split_yn'):
        split_yn = filters['split_yn']
        base_query = base_query.filter(IESource.split_yn == split_yn)

    if filters.get('query_mapped_yn'):
        query_mapped_yn = filters['query_mapped_yn']
        base_query = base_query.filter(IESource.query_mapped_yn == query_mapped_yn)
    
    return base_query

    
async def handler(form: KitsaAdminIEDashboardForm , db:DBSession) -> Dict[str, Any]:
    try:
        admin_user_id = form.user_id

        # Check if admin has appropriate permissions using standardized function
        is_kitsa_admin_superadmin = await check_kitsa_admin_superadmin(admin_user_id, db)
    
        if not is_kitsa_admin_superadmin:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="You don't have permission to fetch layers. Kitsa admin or superadmin role required."
            )

        # Get pagination parameters
        page = form.pagination.page
        limit = form.pagination.limit
        sort_by = form.pagination.sort_by
        sort_dir = form.pagination.sort_dir
        
        # Get filters
        filters = form.filters or {}
        
        filtered_source_query = _build_filtered_query(filters)

        # Create subquery with required columns for later join and pagination
        filtered_sources = filtered_source_query.subquery('filtered_sources')


        # SQLAlchemy query with JSON aggregation using the filtered subquery
        query = select(
            filtered_sources.c.trial_id,
            filtered_sources.c.version_id,
            filtered_sources.c.version_name,
            filtered_sources.c.split_yn,
            filtered_sources.c.query_mapped_yn,
            filtered_sources.c.query_registered_yn,
            filtered_sources.c.interim_yn,
            filtered_sources.c.source,
            PreScreeningStudies.trial_display_name,   
            PreScreeningStudies.notes,
            PreScreeningStudies.tags,
            # Replace the array_agg section in the query with:
            func.array_agg(
                func.distinct(
                    cast(
                        func.json_build_object(
                            'id', Organization.id,
                            'name', Organization.name
                        ),
                        String
                    )
                )
            ).filter(Organization.id.is_not(None)).label('org_ids')
        ).select_from(
            filtered_sources
        ).outerjoin(
            MyPreScreening,
            (filtered_sources.c.id == MyPreScreening.trial_id_ie_source) 
        ).outerjoin(
            PreScreeningStudies,
            (MyPreScreening.trial_id_ie_source == PreScreeningStudies.trial_id) & 
            (filtered_sources.c.version_id == PreScreeningStudies.version_id)

        ).outerjoin(
            Organization,
            MyPreScreening.org_id == Organization.id
        )   

        if filters.get('notes'):
            notes = filters['notes']
            query = query.filter(PreScreeningStudies.notes.ilike(f'%{notes}%'))

        if filters.get('tags'):
            tags = filters['tags']
            if tags != []:
                for tag in tags:
                    query = query.filter(PreScreeningStudies.tags.any(tag))

        query = query.group_by(
            filtered_sources.c.trial_id,
            filtered_sources.c.version_id,
            filtered_sources.c.version_name,
            filtered_sources.c.split_yn,
            filtered_sources.c.query_mapped_yn,
            filtered_sources.c.query_registered_yn,
            filtered_sources.c.interim_yn,
            filtered_sources.c.source,
            PreScreeningStudies.trial_display_name,
            PreScreeningStudies.notes,
            PreScreeningStudies.tags
        )
        
        # Apply ordering and pagination
        query = query.order_by(asc(filtered_sources.c.trial_id)).limit(limit).offset(page * limit)
        # Get total count before pagination
        count_query = select(func.count(func.distinct(query.subquery().c.trial_id)))
        result = await db.execute(count_query)
        total_count = result.scalar() if result else 0
        
        # Execute query
        results = await db.execute(query)
        results = results.all()
        
        # Convert SQLAlchemy Row objects to dictionaries
        data = []
        for row in results:
            row_dict = IEDashboardItem(
                trial_id=row.trial_id,
                version_id=row.version_id,
                version_name=row.version_name,
                split_yn=row.split_yn,
                query_mapped_yn=row.query_mapped_yn,
                query_registered_yn=row.query_registered_yn,
                interim_yn=row.interim_yn,
                source=row.source,
                notes=row.notes,
                tags=row.tags,
                trial_display_name=row.trial_display_name,
                org_ids=row.org_ids
            )
            
            data.append(row_dict)
        pagination_dict = get_pagination_dict(total_count, page, limit)
        output = IEDashboardResponse(
            total=total_count,
            data=data,
            pagination=pagination_dict,
            filters=filters
        )

        return StandardResponse(
            status=ResponseStatus.SUCCESS,
            message="Kitsa IE dashboard data fetched successfully",
            data=output.model_dump()
        )
        
    except Exception as e:
        logger.error(f"Error fetching Kitsa IE dashboard data: {str(e)}")
        logger.error(traceback.format_exc())
        return StandardResponse(
            status=ResponseStatus.ERROR,
            message="Failed to fetch Kitsa IE dashboard data",
            data=None
        )



if __name__ == "__main__":
    from common.utils.utils_test import test_handler
    import os 
    os.environ['TYPE'] = "website"
    data = {
            "user_id": 43,
            "pagination": {
                "page": 0,
                "limit": 10,
                # "sort_by": "nct_id",
                # "sort_dir": "asc"
            },
            "filters": {
            # "trial_id": "NCT05814627",
            # "version_name" : "1",
            # "split_yn" : False,
            # "query_mapped_yn" : True, 
            "notes" : "jop",
            # "tags" : None,
            }
    }
    event = KitsaAdminIEDashboardForm(**data)
    result = test_handler(handler, event)
    print(result)