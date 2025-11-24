import logging
import asyncio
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


def _build_trials_filter(site_id: int, nct_id: Optional[str], show_visible: Optional[bool]):
    """Build the WHERE clause filter for trials queries.
    
    This is extracted to avoid duplication between count and main query.
    """
    return and_(
        # Apply nct_id filter if provided
        Studies.nct_id == nct_id if nct_id else True,
        or_(
            # Auto-mapped trials from ctgov (only show if show_visible is None or True, never for False)
            and_(
                KitsaCtGovSiteMapping.site_id == site_id,
                or_(
                    # No user override exists (only for show_visible=None or True)
                    and_(
                        SiteDataCtGovTrials.trial_id.is_(None),
                        or_(
                            show_visible is None,
                            show_visible == True
                        )
                    ),
                    # User override exists and is visible (for show_visible=True or None)
                    and_(
                        SiteDataCtGovTrials.site_id == site_id,
                        or_(
                            # If show_visible is True, only show visible overrides
                            and_(
                                show_visible == True,
                                or_(
                                    SiteDataCtGovTrials.is_visible == True,
                                    SiteDataCtGovTrials.is_visible.is_(None)
                                )
                            ),
                            # If show_visible is None, show all overrides
                            show_visible is None
                        )
                    )
                )
            ),
            # User-added trials (filter by show_visible)
            and_(
                SiteDataCtGovTrials.site_id == site_id,
                # Apply visibility filter based on show_visible parameter
                or_(
                    # If show_visible is True, show only visible trials
                    and_(
                        show_visible == True,
                        or_(
                            SiteDataCtGovTrials.is_visible == True,
                            SiteDataCtGovTrials.is_visible.is_(None)
                        )
                    ),
                    # If show_visible is False, show only hidden trials
                    and_(
                        show_visible == False,
                        SiteDataCtGovTrials.is_visible == False
                    ),
                    # If show_visible is None, show all trials
                    show_visible is None
                )
            )
        )
    )


async def handler(form: SiteDetailTrialsRequest, db: DBSession):
    """Get detailed trials for a site from both SiteDataCtGovTrials and ctgov sources.
    
    Logic:
    1. Show ALL trials from KitsaCtGovSiteMapping (auto-mapped from ctgov)
    2. PLUS trials from SiteDataCtGovTrials based on show_visible parameter:
       - show_visible=True: only visible trials (is_visible=True or NULL)
       - show_visible=False: only hidden trials (is_visible=False)
       - show_visible=None: all trials (regardless of is_visible status)
    3. Optional nct_id filter to show only specific trial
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
        # Build the base query structure for reuse
        trials_filter = _build_trials_filter(site_id, form.nct_id, form.show_visible)
        
        # PERFORMANCE OPTIMIZATION: Start from site mapping instead of all trials
        # This dramatically reduces the join size from 4M facilities to ~100-1000 facilities per site
        # OLD: Studies (400K) → Facilities (4M) → Mapping → Filter by site_id
        # NEW: Mapping (site_id) → Facilities (~1K) → Studies (~100)
        
        # Step 1: Get the total count for pagination (optimized - start from site)
        count_query = select(func.count(func.distinct(Studies.nct_id))).select_from(
            KitsaCtGovSiteMapping
        ).where(
            KitsaCtGovSiteMapping.site_id == site_id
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
        ).where(trials_filter)
        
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
        
        # Step 2: Get paginated trial details - OPTIMIZED query structure
        # Get basic trial info first without expensive aggregations
        # Default sort: completion_date DESC, start_date DESC, then recruitment_status
        order_by_columns = []
        
        if sort_by == "title":
            order_by_columns = [Studies.official_title if sort_dir.lower() == "asc" else desc(Studies.official_title)]
        elif sort_by == "recruitment_status":
            order_by_columns = [Studies.overall_status if sort_dir.lower() == "asc" else desc(Studies.overall_status)]
        elif sort_by == "start_date":
            order_by_columns = [Studies.start_date if sort_dir.lower() == "asc" else desc(Studies.start_date)]
        elif sort_by == "completion_date":
            order_by_columns = [Studies.completion_date if sort_dir.lower() == "asc" else desc(Studies.completion_date)]
        elif sort_by == "phase":
            order_by_columns = [Studies.phase if sort_dir.lower() == "asc" else desc(Studies.phase)]
        else:
            # Default: sort by completion_date DESC, then start_date DESC, then recruitment_status
            order_by_columns = [
                desc(Studies.start_date),
                desc(Studies.completion_date)
            ]
        
        # First get the basic trial data sorted and paginated
        # PERFORMANCE: Start from site mapping to minimize join size
        base_trials_query = select(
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
        ).where(
            KitsaCtGovSiteMapping.site_id == site_id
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
        ).where(trials_filter).group_by(
            Studies.nct_id,
            Studies.official_title,
            Studies.brief_title,
            Studies.start_date,
            Studies.completion_date,
            Studies.overall_status,
            Studies.study_type,
            Studies.phase
        ).order_by(*order_by_columns).offset(page * limit).limit(limit)
        
        base_trials_result = await db.execute(base_trials_query)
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
        
        # Now fetch aggregated data IN PARALLEL for just these trial IDs
        # This is a major performance optimization - all these queries are independent
        
        async def get_trial_identifiers():
            query = select(
                IdInformation.nct_id,
                func.array_agg(func.distinct(IdInformation.id_value)).label('trial_identifier')
            ).where(
                IdInformation.nct_id.in_(all_trial_ids)
            ).group_by(IdInformation.nct_id)
            result = await db.execute(query)
            return {row.nct_id: row.trial_identifier for row in result.mappings().all()}
        
        async def get_sponsors():
            query = select(
                Sponsors.nct_id,
                func.array_agg(func.distinct(Sponsors.name)).label('sponsors')
            ).where(
                Sponsors.nct_id.in_(all_trial_ids)
            ).group_by(Sponsors.nct_id)
            result = await db.execute(query)
            return {row.nct_id: row.sponsors for row in result.mappings().all()}
        
        async def get_facility_info():
            query = select(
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
            result = await db.execute(query)
            return {row.nct_id: row for row in result.mappings().all()}
        
        async def get_overrides():
            query = select(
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
            result = await db.execute(query)
            return {row.trial_id: row for row in result.mappings().all()}
        
        async def get_conditions():
            query = select(
                Conditions.nct_id,
                func.array_agg(Conditions.name).label('conditions')
            ).where(
                Conditions.nct_id.in_(all_trial_ids)
            ).group_by(Conditions.nct_id)
            result = await db.execute(query)
            return {row.nct_id: row.conditions for row in result.mappings().all()}
        
        async def get_central_contacts():
            query = select(
                CentralContacts.nct_id,
                CentralContacts.contact_type,
                CentralContacts.name,
                CentralContacts.phone,
                CentralContacts.email,
                CentralContacts.role
            ).where(
                CentralContacts.nct_id.in_(all_trial_ids)
            )
            result = await db.execute(query)
            contacts_dict = defaultdict(list)
            for row in result.mappings().all():
                contacts_dict[row.nct_id].append(CentralContactResponse(
                    contact_type=row.contact_type,
                    name=row.name,
                    phone=row.phone,
                    email=row.email,
                    role=row.role
                ))
            return contacts_dict
        
        # Execute all queries in parallel - MAJOR PERFORMANCE BOOST
        (
            trial_ids_dict,
            sponsors_dict,
            facility_info_dict,
            overrides,
            conditions_dict,
            central_contacts_dict
        ) = await asyncio.gather(
            get_trial_identifiers(),
            get_sponsors(),
            get_facility_info(),
            get_overrides(),
            get_conditions(),
            get_central_contacts()
        )
        
        # Extract all unique facility IDs efficiently
        ctgov_facility_ids = list({
            fid for row in facility_info_dict.values()
            if row.facility_ids
            for fid in row.facility_ids
            if fid is not None
        })
        
        # Fetch facility-specific data in parallel (only if we have facility IDs)
        investigators_dict = defaultdict(list)
        facility_contacts_dict = defaultdict(list)
        
        if ctgov_facility_ids:
            async def get_investigators():
                query = select(
                    FacilityInvestigators.nct_id,
                    FacilityInvestigators.role,
                    FacilityInvestigators.name
                ).where(
                    and_(
                        FacilityInvestigators.nct_id.in_(all_trial_ids),
                        FacilityInvestigators.facility_id.in_(ctgov_facility_ids)
                    )
                )
                result = await db.execute(query)
                inv_dict = defaultdict(list)
                for row in result.mappings().all():
                    inv_dict[row.nct_id].append(FacilityInvestigatorResponse(
                        role=row.role,
                        name=row.name
                    ))
                return inv_dict
            
            async def get_facility_contacts():
                query = select(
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
                result = await db.execute(query)
                contacts_dict = defaultdict(list)
                for row in result.mappings().all():
                    contacts_dict[row.nct_id].append(FacilityContactResponse(
                        contact_type=row.contact_type,
                        name=row.name,
                        email=row.email,
                        phone=row.phone,
                        phone_extension=row.phone_extension
                    ))
                return contacts_dict
            
            # Execute facility queries in parallel
            investigators_dict, facility_contacts_dict = await asyncio.gather(
                get_investigators(),
                get_facility_contacts()
            )
        
        # Merge all data with override logic (all data already fetched in parallel)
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
                "central_contacts": list(central_contacts_dict.get(nct_id, [])),
                "investigators": list(investigators_dict.get(nct_id, [])),
                "facility_contacts": list(facility_contacts_dict.get(nct_id, []))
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
        profile_id="care-united-res-forney-texas-d26c7d",
        pagination={"page": 0, "limit": 2}
    )
    result = test_handler(handler, request, stage='dev')
    print(result)
