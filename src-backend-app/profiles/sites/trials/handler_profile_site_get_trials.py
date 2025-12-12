import logging
from collections import defaultdict
from sqlalchemy import select, func, or_, desc, and_
from pydantic import BaseModel, Field
from typing import Optional, List

from common.db.dependencies import DBSession
from common.models.api_models import StandardResponse, ResponseStatus, PaginationRequest
from common.sqlalchemy_models.sites.site_data import SiteDataCtGovTrials
from common.sqlalchemy_models.sites.site import KitsaCtGovSiteMapping, KitsaSite
from common.sqlalchemy_models.ctgov_clone import (
    IdInformation, Sponsors, Studies, Facilities, 
    FacilityContacts, FacilityInvestigators, Conditions, CentralContacts
)
from common.utils.pagination import get_pagination_dict
from common.models.site_models import StatusDisplayManager

logger = logging.getLogger(__name__)
logging.basicConfig(level=logging.INFO)


class SiteDetailTrialsRequest(BaseModel):
    profile_id: str = Field(..., description="The Profile ID of the site to retrieve trials for")
    pagination: PaginationRequest = Field(default_factory=PaginationRequest, description="Pagination parameters")
    nct_id: Optional[str] = Field(None, description="Filter trials by specific NCT ID")
    show_visible: Optional[bool] = Field(None, description="Filter by visibility: True=show only visible trials, False=show only hidden trials, None=show all trials")


class FacilityInvestigatorResponse(BaseModel):
    """Response model for a facility investigator"""
    role: Optional[str] = None
    name: Optional[str] = None


class FacilityContactResponse(BaseModel):
    """Response model for a facility contact"""
    contact_type: Optional[str] = None
    name: Optional[str] = None
    email: Optional[str] = None
    phone: Optional[str] = None
    phone_extension: Optional[str] = None


class CentralContactResponse(BaseModel):
    """Response model for a central contact"""
    contact_type: Optional[str] = None
    name: Optional[str] = None
    phone: Optional[str] = None
    email: Optional[str] = None
    role: Optional[str] = None


class DetailedTrialResponse(BaseModel):
    nct_id: str = Field(..., description="NCT ID of the trial")
    trial_identifier: list[str] = Field(..., description="List of trial identifiers")
    sponsors: list[str] = Field(..., description="List of sponsors")
    title: str = Field(..., description="Title of the trial")
    brief_title: Optional[str] = Field(None, description="Brief title of the trial")
    recruitment_status: Optional[str] = Field(None, description="User-friendly recruitment status display")
    from_user: Optional[bool] = Field(None, description="Whether trial was added by user")
    is_visible: Optional[bool] = Field(None, description="Visibility setting from SiteDataCtGovTrials")
    start_date: Optional[str] = Field(None, description="Study start date")
    completion_date: Optional[str] = Field(None, description="Study completion date")
    overall_status: Optional[str] = Field(None, description="User-friendly overall status display")
    study_type: Optional[str] = Field(None, description="Type of study")
    phase: Optional[str] = Field(None, description="Study phase")
    conditions: Optional[List[str]] = Field(None, description="List of conditions")
    central_contacts: Optional[List[CentralContactResponse]] = Field(None, description="Central contacts for the trial")
    investigators: Optional[List[FacilityInvestigatorResponse]] = Field(None, description="Facility investigators")
    facility_contacts: Optional[List[FacilityContactResponse]] = Field(None, description="Facility contacts")


def _build_auto_mapped_filter(site_id: int, nct_id: Optional[str], show_visible: Optional[bool]):
    """Build WHERE clause filter for auto-mapped trials from KitsaCtGovSiteMapping.
    
    Logic for auto-mapped trials:
    - If no override exists in SiteDataCtGovTrials: visible by default
    - If override exists: use the is_visible value from the override
    """
    base_filter = and_(
        Studies.nct_id == nct_id if nct_id else True,
        KitsaCtGovSiteMapping.site_id == site_id
    )
    
    if show_visible is None:
        # Show all auto-mapped trials regardless of override
        return base_filter
    elif show_visible == True:
        # Show visible trials: no override OR override is_visible is True/NULL
        return and_(
            base_filter,
            or_(
                SiteDataCtGovTrials.trial_id.is_(None),  # No override = visible
                SiteDataCtGovTrials.is_visible == True,
                SiteDataCtGovTrials.is_visible.is_(None)
            )
        )
    else:  # show_visible == False
        # Show only hidden trials: override exists and is_visible is False
        return and_(
            base_filter,
            SiteDataCtGovTrials.site_id == site_id,
            SiteDataCtGovTrials.is_visible == False
        )


def _build_user_added_filter(site_id: int, nct_id: Optional[str], show_visible: Optional[bool]):
    """Build WHERE clause filter for user-added trials from SiteDataCtGovTrials.
    
    These are trials that exist in SiteDataCtGovTrials but may not be in KitsaCtGovSiteMapping.
    User-added trials can have is_visible set to True/False/NULL.
    """
    base_filter = and_(
        Studies.nct_id == nct_id if nct_id else True,
        SiteDataCtGovTrials.site_id == site_id,
        SiteDataCtGovTrials.from_user == True  # Only user-added trials
    )
    
    if show_visible is None:
        # Show all user-added trials
        return base_filter
    elif show_visible == True:
        # Show only visible trials
        return and_(
            base_filter,
            or_(
                SiteDataCtGovTrials.is_visible == True,
                SiteDataCtGovTrials.is_visible.is_(None)
            )
        )
    else:  # show_visible == False
        # Show only hidden trials
        return and_(
            base_filter,
            SiteDataCtGovTrials.is_visible == False
        )


async def handler(form: SiteDetailTrialsRequest, db: DBSession):
    """Get detailed trials for a site from both SiteDataCtGovTrials and ctgov sources.
    
    This is a READ-ONLY handler - it does not modify or delete any data.
    
    Logic:
    1. Auto-mapped trials (from KitsaCtGovSiteMapping):
       - Always exist (cannot be deleted from mapping)
       - Can be hidden via is_visible=False in SiteDataCtGovTrials (override)
       - Can have recruitment_status overridden in SiteDataCtGovTrials
    
    2. User-added trials (from SiteDataCtGovTrials with from_user=True):
       - Manually added by sites
       - Can have is_visible set to True/False/NULL
       - Deleted via separate delete API (not by setting is_visible=False)
    
    3. show_visible parameter:
       - True: show visible trials (both auto-mapped and user-added with is_visible=True/NULL)
       - False: show hidden trials (both auto-mapped and user-added with is_visible=False)
       - None: show all trials (auto-mapped + user-added, regardless of visibility)
    
    4. Optional nct_id filter to show only specific trial
    """
    
    # First, get the site by profile_id
    site_query = select(KitsaSite).where(KitsaSite.profile_id == form.profile_id)
    site_result = await db.execute(site_query)
    site = site_result.scalars().first()
    
    if not site:
        return StandardResponse(
            status=ResponseStatus.ERROR,
            message=f"Site with profile_id {form.profile_id} not found",
            data=None
        )
    
    site_id = site.id
    
    # Get pagination parameters
    page = form.pagination.page
    limit = form.pagination.limit
    sort_by = form.pagination.sort_by
    sort_dir = form.pagination.sort_dir
    
    try:
        # Build the filters for both sources
        auto_mapped_filter = _build_auto_mapped_filter(site_id, form.nct_id, form.show_visible)
        user_added_filter = _build_user_added_filter(site_id, form.nct_id, form.show_visible)
        
        # PERFORMANCE OPTIMIZATION: Start from site mapping instead of all trials
        # This dramatically reduces the join size from 4M facilities to ~100-1000 facilities per site
        # OLD: Studies (400K) → Facilities (4M) → Mapping → Filter by site_id
        # NEW: Mapping (site_id) → Facilities (~1K) → Studies (~100)
        
        # Step 1: Get the total count for pagination using UNION to avoid duplicates
        union_count_query = select(func.count()).select_from(
            select(Studies.nct_id).select_from(
                KitsaCtGovSiteMapping
            ).join(
                Facilities, 
                KitsaCtGovSiteMapping.ctgov_facility_id == Facilities.id
            ).join(
                Studies, 
                Facilities.nct_id == Studies.nct_id
            ).outerjoin(
                SiteDataCtGovTrials,
                and_(
                    Studies.nct_id == SiteDataCtGovTrials.trial_id,
                    SiteDataCtGovTrials.site_id == site_id
                )
            ).where(auto_mapped_filter)
            .union(
                select(Studies.nct_id).select_from(
                    SiteDataCtGovTrials
                ).join(
                    Studies,
                    SiteDataCtGovTrials.trial_id == Studies.nct_id
                ).where(user_added_filter)
            ).subquery()
        )
        
        count_result = await db.execute(union_count_query)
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
        
        # Step 2: Get paginated trial details using UNION
        # We need to combine trials from both sources and then paginate
        
        # Auto-mapped trials subquery
        auto_mapped_trials = select(
            Studies.nct_id,
            Studies.official_title.label('title'),
            Studies.brief_title.label('brief_title'),
            Studies.start_date.label('start_date'),
            Studies.completion_date.label('completion_date'),
            Studies.overall_status.label('overall_status'),
            Studies.study_type.label('study_type'),
            Studies.phase.label('phase')
        ).select_from(
            KitsaCtGovSiteMapping
        ).join(
            Facilities, 
            KitsaCtGovSiteMapping.ctgov_facility_id == Facilities.id
        ).join(
            Studies,
            Facilities.nct_id == Studies.nct_id
        ).outerjoin(
            SiteDataCtGovTrials,
            and_(
                Studies.nct_id == SiteDataCtGovTrials.trial_id,
                SiteDataCtGovTrials.site_id == site_id
            )
        ).where(auto_mapped_filter).group_by(
            Studies.nct_id,
            Studies.official_title,
            Studies.brief_title,
            Studies.start_date,
            Studies.completion_date,
            Studies.overall_status,
            Studies.study_type,
            Studies.phase
        )
        
        # User-added trials subquery
        user_added_trials = select(
            Studies.nct_id,
            Studies.official_title.label('title'),
            Studies.brief_title.label('brief_title'),
            Studies.start_date.label('start_date'),
            Studies.completion_date.label('completion_date'),
            Studies.overall_status.label('overall_status'),
            Studies.study_type.label('study_type'),
            Studies.phase.label('phase')
        ).select_from(
            SiteDataCtGovTrials
        ).join(
            Studies,
            SiteDataCtGovTrials.trial_id == Studies.nct_id
        ).where(user_added_filter).group_by(
            Studies.nct_id,
            Studies.official_title,
            Studies.brief_title,
            Studies.start_date,
            Studies.completion_date,
            Studies.overall_status,
            Studies.study_type,
            Studies.phase
        )
        
        # Combine with UNION and apply sorting/pagination
        combined_query = auto_mapped_trials.union(user_added_trials).subquery()
        
        # Build order_by columns based on subquery columns
        order_by_columns = []
        if sort_by == "title":
            order_by_columns = [combined_query.c.title if sort_dir.lower() == "asc" else desc(combined_query.c.title)]
        elif sort_by == "recruitment_status":
            order_by_columns = [combined_query.c.overall_status if sort_dir.lower() == "asc" else desc(combined_query.c.overall_status)]
        elif sort_by == "start_date":
            order_by_columns = [combined_query.c.start_date if sort_dir.lower() == "asc" else desc(combined_query.c.start_date)]
        elif sort_by == "completion_date":
            order_by_columns = [combined_query.c.completion_date if sort_dir.lower() == "asc" else desc(combined_query.c.completion_date)]
        elif sort_by == "phase":
            order_by_columns = [combined_query.c.phase if sort_dir.lower() == "asc" else desc(combined_query.c.phase)]
        else:
            # Default: sort by start_date DESC, then completion_date DESC
            order_by_columns = [
                desc(combined_query.c.start_date),
                desc(combined_query.c.completion_date)
            ]
        
        # Now select from the combined results with sorting and pagination
        final_query = select(
            combined_query.c.nct_id,
            combined_query.c.title,
            combined_query.c.brief_title,
            combined_query.c.start_date,
            combined_query.c.completion_date,
            combined_query.c.overall_status,
            combined_query.c.study_type,
            combined_query.c.phase
        ).order_by(*order_by_columns).offset(page * limit).limit(limit)
        
        base_trials_result = await db.execute(final_query)
        trials = base_trials_result.mappings().all()
        
        # Get all trial IDs for the additional queries
        all_trial_ids = [trial.nct_id for trial in trials]
        
        if not all_trial_ids:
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
        
        # Now fetch aggregated data sequentially for just these trial IDs
        
        # Get trial identifiers
        trial_ids_query = select(
            IdInformation.nct_id,
            func.array_agg(func.distinct(IdInformation.id_value)).label('trial_identifier')
        ).where(
            IdInformation.nct_id.in_(all_trial_ids)
        ).group_by(IdInformation.nct_id)
        trial_ids_result = await db.execute(trial_ids_query)
        trial_ids_dict = {row.nct_id: row.trial_identifier for row in trial_ids_result.mappings().all()}
        
        # Get sponsors
        sponsors_query = select(
            Sponsors.nct_id,
            func.array_agg(func.distinct(Sponsors.name)).label('sponsors')
        ).where(
            Sponsors.nct_id.in_(all_trial_ids)
        ).group_by(Sponsors.nct_id)
        sponsors_result = await db.execute(sponsors_query)
        sponsors_dict = {row.nct_id: row.sponsors for row in sponsors_result.mappings().all()}
        
        # Get facility info
        facility_query = select(
            Facilities.nct_id,
            func.array_agg(func.distinct(KitsaCtGovSiteMapping.ctgov_facility_id)).label('facility_ids'),
            func.array_agg(func.distinct(Facilities.status)).label('facility_statuses')
        ).select_from(
            Facilities
        ).join(
            KitsaCtGovSiteMapping,
            Facilities.id == KitsaCtGovSiteMapping.ctgov_facility_id
        ).where(
            and_(
                Facilities.nct_id.in_(all_trial_ids),
                KitsaCtGovSiteMapping.site_id == site_id
            )
        ).group_by(Facilities.nct_id)
        facility_result = await db.execute(facility_query)
        facility_info_dict = {row.nct_id: row for row in facility_result.mappings().all()}
        
        # Get overrides
        overrides_query = select(
            SiteDataCtGovTrials.trial_id,
            SiteDataCtGovTrials.recruitment_status,
            SiteDataCtGovTrials.from_user,
            SiteDataCtGovTrials.is_visible
        ).where(
            and_(
                SiteDataCtGovTrials.site_id == site_id,
                SiteDataCtGovTrials.trial_id.in_(all_trial_ids)
            )
        )
        overrides_result = await db.execute(overrides_query)
        overrides = {row.trial_id: row for row in overrides_result.mappings().all()}
        
        # Get conditions
        conditions_query = select(
            Conditions.nct_id,
            func.array_agg(Conditions.name).label('conditions')
        ).where(
            Conditions.nct_id.in_(all_trial_ids)
        ).group_by(Conditions.nct_id)
        conditions_result = await db.execute(conditions_query)
        conditions_dict = {row.nct_id: row.conditions for row in conditions_result.mappings().all()}
        
        # Get central contacts
        central_contacts_query = select(
            CentralContacts.nct_id,
            CentralContacts.contact_type,
            CentralContacts.name,
            CentralContacts.phone,
            CentralContacts.email,
            CentralContacts.role
        ).where(
            CentralContacts.nct_id.in_(all_trial_ids)
        )
        central_contacts_result = await db.execute(central_contacts_query)
        central_contacts_dict = defaultdict(list)
        for row in central_contacts_result.mappings().all():
            central_contacts_dict[row.nct_id].append(CentralContactResponse(
                contact_type=row.contact_type,
                name=row.name,
                phone=row.phone,
                email=row.email,
                role=row.role
            ))
        
        # Extract all unique facility IDs efficiently
        ctgov_facility_ids = list({
            fid for row in facility_info_dict.values()
            if row.facility_ids
            for fid in row.facility_ids
            if fid is not None
        })
        
        # Fetch facility-specific data sequentially (only if we have facility IDs)
        investigators_dict = defaultdict(list)
        facility_contacts_dict = defaultdict(list)
        
        if ctgov_facility_ids:
            # Get investigators
            investigators_query = select(
                FacilityInvestigators.nct_id,
                FacilityInvestigators.role,
                FacilityInvestigators.name
            ).where(
                and_(
                    FacilityInvestigators.nct_id.in_(all_trial_ids),
                    FacilityInvestigators.facility_id.in_(ctgov_facility_ids)
                )
            )
            investigators_result = await db.execute(investigators_query)
            for row in investigators_result.mappings().all():
                investigators_dict[row.nct_id].append(FacilityInvestigatorResponse(
                    role=row.role,
                    name=row.name
                ))
            
            # Get facility contacts
            facility_contacts_query = select(
                FacilityContacts.nct_id,
                FacilityContacts.contact_type,
                FacilityContacts.name,
                FacilityContacts.email,
                FacilityContacts.phone,
                FacilityContacts.phone_extension
            ).where(
                and_(
                    FacilityContacts.nct_id.in_(all_trial_ids),
                    FacilityContacts.facility_id.in_(ctgov_facility_ids)
                )
            )
            facility_contacts_result = await db.execute(facility_contacts_query)
            for row in facility_contacts_result.mappings().all():
                facility_contacts_dict[row.nct_id].append(FacilityContactResponse(
                    contact_type=row.contact_type,
                    name=row.name,
                    email=row.email,
                    phone=row.phone,
                    phone_extension=row.phone_extension
                ))
        
        # Merge all data with override logic (all data already fetched sequentially)
        data = []
        for trial in trials:
            nct_id = trial.nct_id
            override_data = overrides.get(nct_id)
            facility_info = facility_info_dict.get(nct_id)
            
            # Apply override logic
            # Default recruitment_status from facility status (site-specific), fallback to overall_status
            # Get first non-None facility status from the array
            facility_status = None
            if facility_info and facility_info.facility_statuses:
                facility_status = next((s for s in facility_info.facility_statuses if s is not None), None)
            recruitment_status = facility_status or trial.overall_status
            from_user = False  # Default
            is_visible = None  # Default (None means no override)
            
            if override_data:
                # Override recruitment status if available
                if override_data.recruitment_status:
                    recruitment_status = override_data.recruitment_status.value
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
                "trial_identifier": trial_ids_dict.get(nct_id, []),
                "sponsors": sponsors_dict.get(nct_id, []),
                "title": trial.title or "",
                "brief_title": trial.brief_title,
                "recruitment_status": recruitment_status_display,
                "from_user": from_user,
                "is_visible": is_visible,
                "start_date": trial.start_date.isoformat() if trial.start_date else None,
                "completion_date": trial.completion_date.isoformat() if trial.completion_date else None,
                "overall_status": overall_status_display,
                "study_type": trial.study_type,
                "phase": trial.phase,
                "conditions": conditions_dict.get(nct_id, []),
                "central_contacts": [c.model_dump() for c in central_contacts_dict.get(nct_id, [])],
                "investigators": [i.model_dump() for i in investigators_dict.get(nct_id, [])],
                "facility_contacts": [f.model_dump() for f in facility_contacts_dict.get(nct_id, [])]
            })
        
        pagination_dict = get_pagination_dict(
            total_count=total_count,
            page=page,
            limit=limit
        )
        
        return StandardResponse(
            status=ResponseStatus.SUCCESS,
            message="Site trials retrieved successfully",
            data={
                "trials": data,
                "pagination": pagination_dict
            }
        )
        
    except Exception as e:
        logger.error(f"Error retrieving site trials: {str(e)}")
        return StandardResponse(
            status=ResponseStatus.ERROR,
            message=f"Error retrieving site trials: {str(e)}",
            data=None
        )


if __name__ == "__main__":
    from common.utils.utils_test import test_handler

    request = SiteDetailTrialsRequest(
        profile_id="zydus-worldwide-sugarloaf-pennsylvania-a5f47e",
        pagination={"page": 0, "limit": 5}
    )
    result = test_handler(handler, request, stage='dev')
    print(result)
