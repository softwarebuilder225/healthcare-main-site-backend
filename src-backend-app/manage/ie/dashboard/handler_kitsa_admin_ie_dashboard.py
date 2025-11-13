import json
import logging
import traceback

from typing     import Any, Dict, List, Optional
from pydantic   import BaseModel, Field, field_validator
from sqlalchemy import asc, func, cast, String, select, and_

from common.db.dependencies                 import DBSession
from common.models.api_models               import StandardResponse, ResponseStatus
from common.sqlalchemy_models.smart_match   import IESource
from common.sqlalchemy_models.smart_match   import MyPreScreening
from common.sqlalchemy_models.user.org      import Organization
from common.utils.pagination                import get_pagination_dict


logger = logging.getLogger(__name__)
logging.basicConfig(level=logging.INFO)


class KitsaAdminIEDashboardForm(BaseModel):
    trial_id:           Optional[str]       = Field(None, description="Trial ID search")
    version_name:       Optional[str]       = Field(None, description="Trial ID search")
    split_yn:           Optional[bool]      = Field(False, description="Trial ID search")
    query_mapped_yn:    Optional[bool]      = Field(False, description="Trial ID search")
    tags:               Optional[List[str]] = Field(None, description="Tags filter")
    notes:              Optional[str]       = Field(None, description="Notes search text")

    page:       int = Field(0, ge=0, description="Page number (0-based indexing)")
    limit:      int = Field(25, gt=0, le=100, description="Results per page")

    model_config = {
        "json_schema_extra": {
            "example": {
                "page": 0,
                "limit": 20,
                "trial_id": "NCT01234567",
                'version_name': 'v1.0',
                'split_yn': True,
                'query_mapped_yn': False,
                'notes': 'important note',
                'tags': ['tag1', 'tag2']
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


def _build_filtered_query(filters: Dict[str, Any] = {}):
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
        page = form.page
        limit = form.limit

        filters = {
            "trial_id": form.trial_id,
            'version_name': form.version_name,
            'split_yn': form.split_yn,
            'query_mapped_yn': form.query_mapped_yn,
            'notes': form.notes,
            'tags': form.tags,
        }

        filtered_source_query = _build_filtered_query(filters)

        # Create subquery with required columns for later join and pagination
        filtered_sources = filtered_source_query.subquery('filtered_sources')


        # SQLAlchemy query with JSON aggregation using the filtered subquery
        # FIX: Aggregate MyPreScreening fields instead of including them in GROUP BY
        query = select(
            filtered_sources.c.trial_id,
            filtered_sources.c.version_id,
            filtered_sources.c.version_name,
            filtered_sources.c.split_yn,
            filtered_sources.c.query_mapped_yn,
            filtered_sources.c.query_registered_yn,
            filtered_sources.c.interim_yn,
            filtered_sources.c.source,
            # Aggregate MyPreScreening fields to avoid duplicates when multiple prescreenings reference same IESource
            func.max(MyPreScreening.trial_identifier).label('trial_display_name'),
            func.string_agg(func.distinct(MyPreScreening.notes), ' | ').filter(MyPreScreening.notes.is_not(None)).label('notes'),
            # Collect non-empty tag arrays (filter out NULL and empty arrays to avoid accumulation error)
            func.array_agg(MyPreScreening.tags).filter(
                and_(
                    MyPreScreening.tags.is_not(None),
                    func.array_length(MyPreScreening.tags, 1).is_not(None)
                )
            ).label('tags'),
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
            Organization,
            MyPreScreening.org_id == Organization.id
        )   

        if filters.get('notes'):
            notes = filters['notes']
            query = query.filter(MyPreScreening.notes.ilike(f'%{notes}%'))

        if filters.get('tags'):
            tags = filters['tags']
            if tags != []:
                for tag in tags:
                    query = query.filter(MyPreScreening.tags.any(tag))

        # FIX: Only group by IESource fields, not MyPreScreening fields
        query = query.group_by(
            filtered_sources.c.trial_id,
            filtered_sources.c.version_id,
            filtered_sources.c.version_name,
            filtered_sources.c.split_yn,
            filtered_sources.c.query_mapped_yn,
            filtered_sources.c.query_registered_yn,
            filtered_sources.c.interim_yn,
            filtered_sources.c.source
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
            # Flatten and deduplicate tags (since we collected arrays of arrays from SQL)
            tags = []
            if row.tags and row.tags != [None]:  # Check for None and [None] cases
                tags_set = set()
                for tag_array in row.tags:
                    if tag_array:  # Skip None or empty arrays
                        tags_set.update(tag_array)
                tags = sorted(list(tags_set))  # Sort for consistent output
            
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
                tags=tags,  # Use processed tags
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
            "page": 0,
            "limit": 10,
            # "sort_by": "nct_id",
            # "sort_dir": "asc"
            # "trial_id": "NCT06028230",
            # "version_name" : "1",
            # "split_yn" : False,
            # "query_mapped_yn" : True, 
            # "notes" : "joSp",
            # "tags" : None,
    }
    event = KitsaAdminIEDashboardForm(**data)
    result = test_handler(handler, event)
    print(result)
