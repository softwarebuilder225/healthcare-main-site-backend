import json
import logging
import traceback

from typing     import Any, Dict, List, Optional
from pydantic   import BaseModel, Field, field_validator
from sqlalchemy import asc, func, cast, String, select

from common.db.dependencies                 import DBSession
from common.utils.pagination                import get_pagination_dict
from common.models.api_models               import StandardResponse, ResponseStatus

from common.sqlalchemy_models.user.org                  import Organization
from common.sqlalchemy_models.my_trials.prescreening.ie            import IESource, IESourceTrialInfo
from common.sqlalchemy_models.my_trials.prescreening.pre_screening import MyPreScreening


logger = logging.getLogger(__name__)


class KitsaAdminIEDashboardForm(BaseModel):
    trial_id:           Optional[str]       = Field(None, description="Trial ID search")
    version_name:       Optional[str]       = Field(None, description="Version name search")
    split_yn:           Optional[bool]      = Field(None, description="Split status filter")
    query_mapped_yn:    Optional[bool]      = Field(None, description="Query mapped status filter")
    tags:               Optional[List[str]] = Field(None, description="Tags filter (IESource tags)")
    notes:              Optional[str]       = Field(None, description="Notes search text (IESource notes)")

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
    id: int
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
    trial_info: Optional[Dict[str, Any]]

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
    """Build the base filtered query for IESource with filters applied"""
    
    base_query = select(IESource)

    if filters.get('trial_id'):
        base_query = base_query.where(IESource.trial_id == filters['trial_id'])

    if filters.get('version_name'):
        version_name = filters['version_name']
        base_query = base_query.filter(IESource.version_name.ilike(f"%{version_name}%"))

    if filters.get('split_yn') is not None:
        base_query = base_query.filter(IESource.split_yn == filters['split_yn'])

    if filters.get('query_mapped_yn') is not None:
        base_query = base_query.filter(IESource.query_mapped_yn == filters['query_mapped_yn'])

    if filters.get('tags'):
        tags = filters['tags']
        if tags:
            base_query = base_query.filter(IESource.tags.op('&&')(tags))

    if filters.get('notes'):
        notes = filters['notes']
        base_query = base_query.filter(IESource.notes.ilike(f'%{notes}%'))
    
    return base_query


async def handler(form: KitsaAdminIEDashboardForm, db: DBSession) -> Dict[str, Any]:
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
        query = select(
            filtered_sources.c.id,
            filtered_sources.c.trial_id,
            filtered_sources.c.version_id,
            filtered_sources.c.version_name,
            filtered_sources.c.split_yn,
            filtered_sources.c.query_mapped_yn,
            filtered_sources.c.query_registered_yn,
            filtered_sources.c.interim_yn,
            filtered_sources.c.source,
            filtered_sources.c.notes,
            filtered_sources.c.tags,
            # Get trial info fields including trial_display_name
            func.max(IESourceTrialInfo.trial_display_name).label('trial_display_name'),
            func.max(IESourceTrialInfo.trial_title).label('trial_title'),
            func.max(IESourceTrialInfo.conditions).label('conditions'),
            func.max(IESourceTrialInfo.trial_info).label('trial_info_text'),
            func.max(IESourceTrialInfo.sponsors).label('sponsors'),
            # Aggregate organization IDs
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
            IESourceTrialInfo,
            filtered_sources.c.id == IESourceTrialInfo.ie_source_id
        ).outerjoin(
            MyPreScreening,
            filtered_sources.c.id == MyPreScreening.trial_id_ie_source
        ).outerjoin(
            Organization,
            MyPreScreening.org_id == Organization.id
        )

        # Group by IESource fields (including notes and tags from filtered_sources)
        query = query.group_by(
            filtered_sources.c.id,
            filtered_sources.c.trial_id,
            filtered_sources.c.version_id,
            filtered_sources.c.version_name,
            filtered_sources.c.split_yn,
            filtered_sources.c.query_mapped_yn,
            filtered_sources.c.query_registered_yn,
            filtered_sources.c.interim_yn,
            filtered_sources.c.source,
            filtered_sources.c.notes,
            filtered_sources.c.tags
        )
        
        # Apply ordering and pagination
        query = query.order_by(asc(filtered_sources.c.trial_id)).limit(limit).offset(page * limit)
        
        # Get total count before pagination
        count_query = select(func.count()).select_from(filtered_source_query.subquery())
        count_result = await db.execute(count_query)
        total_count = count_result.scalar() or 0
        
        # Execute query
        results = await db.execute(query)
        results = results.all()
        
        # Convert SQLAlchemy Row objects to dictionaries
        data = []
        for row in results:
            # Build trial_info dict if we have data
            trial_info_data = None
            if row.trial_title or row.conditions or row.trial_info_text or row.sponsors:
                trial_info_data = {
                    "trial_title": row.trial_title,
                    "conditions": row.conditions or [],
                    "trial_info": row.trial_info_text,
                    "sponsors": row.sponsors or [],
                }
            
            row_dict = IEDashboardItem(
                id=row.id,
                trial_id=row.trial_id,
                version_id=row.version_id,
                version_name=row.version_name,
                split_yn=row.split_yn,
                query_mapped_yn=row.query_mapped_yn,
                query_registered_yn=row.query_registered_yn,
                interim_yn=row.interim_yn,
                source=row.source,
                notes=row.notes,
                tags=row.tags if row.tags else [],
                trial_display_name=row.trial_display_name,
                org_ids=row.org_ids if row.org_ids and row.org_ids != [None] else [],
                trial_info=trial_info_data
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
            # "trial_id": "NCT06028230",
            # "version_name" : "1",
            # "split_yn" : True,
            # "query_mapped_yn" : False, 
            # "notes" : "important",
            # "tags" : ["tag1"],
    }
    event = KitsaAdminIEDashboardForm(**data)
    result = test_handler(handler, event)
    print(result)
