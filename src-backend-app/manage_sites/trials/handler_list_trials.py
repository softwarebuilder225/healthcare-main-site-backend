import logging
from sqlalchemy import select, func, or_, case, desc, and_, String
from pydantic import BaseModel, Field
from typing import Optional

from common.db.dependencies import DBSession
from common.models.api_models import StandardResponse, ResponseStatus, PaginationRequest
from common.sqlalchemy_models.sites.site_data import SiteDataCtGovTrials
from common.sqlalchemy_models.sites.site import KitsaCtGovSiteMapping
from common.sqlalchemy_models.ctgov_clone import IdInformation, Sponsors, Studies, Facilities
from common.utils.pagination import get_pagination_dict
from common.models.site_models import StatusDisplayManager

logger = logging.getLogger(__name__)
logging.basicConfig(level=logging.INFO)


class ListTrialsFrom(BaseModel):
    site_id: int = Field(..., description="ID of the site to which the trial will be added")
    pagination: PaginationRequest = Field(default_factory=PaginationRequest, description="Pagination parameters")
    sort_by: str = Field("start_date", description="Field to sort trials by (start_date, recruitment_status, title)")
    sort_dir: str = Field("desc", description="Sort direction (asc or desc)")

class ListTrialsResponse(BaseModel):
    nct_id: str = Field(..., description="NCT ID of the added trial")
    trial_identifier: list[str] = Field(..., description="List of trial identifiers")
    sponsors: list[str] = Field(..., description="List of sponsors")
    title: str = Field(..., description="Title of the trial")
    recruitment_status: Optional[str] = Field(None, description="User-friendly recruitment status display")
    from_user: Optional[bool] = Field(None, description="Whether trial was added by user (None if not in SiteDataCtGovTrials)")
    is_visible: Optional[bool] = Field(None, description="Visibility setting from SiteDataCtGovTrials (None if not set)")
    start_date: Optional[str] = Field(None, description="Study start date")
    overall_status: Optional[str] = Field(None, description="User-friendly overall study status display")

async def handler(form: ListTrialsFrom, db: DBSession):
    """List trials for a site from both SiteDataCtGovTrials and ctgov sources."""
    
    # Get pagination parameters
    page = form.pagination.page
    limit = form.pagination.limit
    sort_by = form.sort_by
    sort_dir = form.sort_dir
    
    try:
        # Step 1: First get the total count for pagination
        count_query = select(func.count(func.distinct(Studies.nct_id))).select_from(
            Studies
        ).outerjoin(
            Facilities, Studies.nct_id == Facilities.nct_id
        ).outerjoin(
            KitsaCtGovSiteMapping, 
            Facilities.id == KitsaCtGovSiteMapping.ctgov_facility_id
        ).outerjoin(
            SiteDataCtGovTrials,
            and_(
                Studies.nct_id == SiteDataCtGovTrials.trial_id,
                SiteDataCtGovTrials.site_id == form.site_id
            )
        ).where(
            or_(
                KitsaCtGovSiteMapping.site_id == form.site_id,
                SiteDataCtGovTrials.site_id == form.site_id
            )
        )
        
        count_result = await db.execute(count_query)
        total_count = count_result.scalar() or 0
        
        if total_count == 0:
            return StandardResponse(
                status=ResponseStatus.SUCCESS,
                message="No trials found for this site",
                data={
                    "trials": [],
                    "pagination": get_pagination_dict(
                        total_count=0,
                        page=page,
                        limit=limit
                    )
                }
            )
        
        # Step 2: Get paginated trial details with proper joins and sorting
        # Apply sorting at the database level
        order_by_column = Studies.start_date  # Default
        if sort_by == "title":
            order_by_column = Studies.official_title
        elif sort_by == "recruitment_status":
            order_by_column = Studies.overall_status  # Will be overridden later if needed
        
        if sort_dir.lower() == "desc":
            order_by_column = desc(order_by_column)
        
        trials_query = select(
            Studies.nct_id,
            func.array_agg(func.distinct(IdInformation.id_value)).label('trial_identifier'),
            func.array_agg(func.distinct(Sponsors.name)).label('sponsors'),
            Studies.official_title.label('title'),
            Studies.start_date.label('start_date'),
            Studies.overall_status.label('overall_status')
        ).select_from(
            Studies
        ).outerjoin(
            # Join with facilities and site mappings for ctgov trials
            Facilities, Studies.nct_id == Facilities.nct_id
        ).outerjoin(
            KitsaCtGovSiteMapping, 
            Facilities.id == KitsaCtGovSiteMapping.ctgov_facility_id
        ).outerjoin(
            # Join with SiteDataCtGovTrials for user-managed trials
            SiteDataCtGovTrials,
            and_(
                Studies.nct_id == SiteDataCtGovTrials.trial_id,
                SiteDataCtGovTrials.site_id == form.site_id
            )
        ).outerjoin(
            IdInformation, Studies.nct_id == IdInformation.nct_id
        ).outerjoin(
            Sponsors, Studies.nct_id == Sponsors.nct_id
        ).where(
            # Include trials that are either in ctgov mappings OR in SiteDataCtGovTrials
            or_(
                KitsaCtGovSiteMapping.site_id == form.site_id,
                SiteDataCtGovTrials.site_id == form.site_id
            )
        ).group_by(
            Studies.nct_id,
            Studies.official_title,
            Studies.start_date,
            Studies.overall_status
        ).order_by(order_by_column).offset(page * limit).limit(limit)
        
        trials_result = await db.execute(trials_query)
        trials = trials_result.mappings().all()
        
        # Get all trial IDs for the override query
        all_trial_ids = [trial.nct_id for trial in trials]
        
        # Step 3: Get override data from SiteDataCtGovTrials
        override_query = select(
            SiteDataCtGovTrials.trial_id,
            SiteDataCtGovTrials.recruitment_status,
            SiteDataCtGovTrials.from_user,
            SiteDataCtGovTrials.is_visible
        ).where(
            and_(
                SiteDataCtGovTrials.site_id == form.site_id,
                SiteDataCtGovTrials.trial_id.in_(all_trial_ids)
            )
        )
        override_result = await db.execute(override_query)
        overrides = {row.trial_id: row for row in override_result.mappings().all()}
        
        # Step 4: Merge data with override logic (no sorting/pagination needed here)
        data = []
        for trial in trials:
            nct_id = trial.nct_id
            override_data = overrides.get(nct_id)
            
            # Apply override logic
            recruitment_status = trial.overall_status  # Default from ctgov
            from_user = False  # Default
            is_visible = None  # Default (None means no override)
            
            if override_data:
                # Override recruitment status if available
                if override_data.recruitment_status:
                    recruitment_status = str(override_data.recruitment_status)
                from_user = override_data.from_user or False
                is_visible = override_data.is_visible
            
            # Convert statuses to display format
            recruitment_status_display = None
            if recruitment_status:
                recruitment_status_display = StatusDisplayManager.get_display_text(recruitment_status)
            
            overall_status_display = None
            if trial.overall_status:
                overall_status_display = StatusDisplayManager.get_display_text(trial.overall_status)
            
            data.append({
                "nct_id": nct_id,
                "trial_identifier": trial.trial_identifier or [],
                "sponsors": trial.sponsors or [],
                "title": trial.title or "",
                "recruitment_status": recruitment_status_display,
                "from_user": from_user,
                "is_visible": is_visible,
                "start_date": trial.start_date.isoformat() if trial.start_date else None,
                "overall_status": overall_status_display
            })
        
        pagination_dict = get_pagination_dict(
            total_count=total_count,
            page=page,
            limit=limit
        )
        
        return StandardResponse(
            status=ResponseStatus.SUCCESS,
            message="Trials retrieved successfully",
            data={
                "trials": data,
                "pagination": pagination_dict
            }
        )
        
    except Exception as e:
        logger.error(f"Error retrieving trials: {str(e)}")
        return StandardResponse(
            status=ResponseStatus.ERROR,
            message=f"Error retrieving trials: {str(e)}",
            data=None
        )

if __name__ == "__main__":
    from common.utils.utils_test import test_handler

    request = ListTrialsFrom(
        site_id=5,
        pagination={"page": 0, "limit": 2},
        sort_by="start_date",
        sort_dir="desc"
    )
    result = test_handler(handler, request, stage='dev')
    print(result)
