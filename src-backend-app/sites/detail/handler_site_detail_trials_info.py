import logging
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
    overall_status: Optional[str] = Field(None, description="User-friendly overall study status display")
    study_type: Optional[str] = Field(None, description="Type of study")
    phase: Optional[str] = Field(None, description="Study phase")
    conditions: Optional[List[str]] = Field(None, description="List of conditions")
    central_contacts: Optional[List[CentralContactResponse]] = Field(None, description="Central contacts for the trial")
    investigators: Optional[List[FacilityInvestigatorResponse]] = Field(None, description="Facility investigators")
    facility_contacts: Optional[List[FacilityContactResponse]] = Field(None, description="Facility contacts")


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
        # Step 1: Get the total count for pagination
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
                SiteDataCtGovTrials.site_id == site_id
            )
        ).where(
            and_(
                # Apply nct_id filter if provided
                Studies.nct_id == form.nct_id if form.nct_id else True,
                or_(
                    # Auto-mapped trials from ctgov (only show if show_visible is None or True, never for False)
                    and_(
                        KitsaCtGovSiteMapping.site_id == site_id,
                        or_(
                            # No user override exists (only for show_visible=None or True)
                            and_(
                                SiteDataCtGovTrials.trial_id.is_(None),
                                or_(
                                    form.show_visible is None,
                                    form.show_visible == True
                                )
                            ),
                            # User override exists and is visible (for show_visible=True or None)
                            and_(
                                SiteDataCtGovTrials.site_id == site_id,
                                or_(
                                    # If show_visible is True, only show visible overrides
                                    and_(
                                        form.show_visible == True,
                                        or_(
                                            SiteDataCtGovTrials.is_visible == True,
                                            SiteDataCtGovTrials.is_visible.is_(None)
                                        )
                                    ),
                                    # If show_visible is None, show all overrides
                                    form.show_visible is None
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
                                form.show_visible == True,
                                or_(
                                    SiteDataCtGovTrials.is_visible == True,
                                    SiteDataCtGovTrials.is_visible.is_(None)
                                )
                            ),
                            # If show_visible is False, show only hidden trials
                            and_(
                                form.show_visible == False,
                                SiteDataCtGovTrials.is_visible == False
                            ),
                            # If show_visible is None, show all trials
                            form.show_visible is None
                        )
                    )
                )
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
        order_by_column = Studies.start_date  # Default
        if sort_by == "title":
            order_by_column = Studies.official_title
        elif sort_by == "recruitment_status":
            order_by_column = Studies.overall_status
        elif sort_by == "start_date":
            order_by_column = Studies.start_date
        elif sort_by == "completion_date":
            order_by_column = Studies.completion_date
        elif sort_by == "phase":
            order_by_column = Studies.phase
        
        if sort_dir.lower() == "desc":
            order_by_column = desc(order_by_column)
        
        trials_query = select(
            Studies.nct_id,
            func.array_agg(func.distinct(IdInformation.id_value)).label('trial_identifier'),
            func.array_agg(func.distinct(Sponsors.name)).label('sponsors'),
            Studies.official_title.label('title'),
            Studies.brief_title.label('brief_title'),
            Studies.start_date.label('start_date'),
            Studies.completion_date.label('completion_date'),
            Studies.overall_status.label('overall_status'),
            Studies.study_type.label('study_type'),
            Studies.phase.label('phase'),
            func.array_agg(func.distinct(KitsaCtGovSiteMapping.ctgov_facility_id)).label('facility_ids')
        ).select_from(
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
                SiteDataCtGovTrials.site_id == site_id
            )
        ).outerjoin(
            IdInformation, Studies.nct_id == IdInformation.nct_id
        ).outerjoin(
            Sponsors, Studies.nct_id == Sponsors.nct_id
        ).where(
            and_(
                # Apply nct_id filter if provided
                Studies.nct_id == form.nct_id if form.nct_id else True,
                or_(
                    # Auto-mapped trials from ctgov (only show if show_visible is None or True, never for False)
                    and_(
                        KitsaCtGovSiteMapping.site_id == site_id,
                        or_(
                            # No user override exists (only for show_visible=None or True)
                            and_(
                                SiteDataCtGovTrials.trial_id.is_(None),
                                or_(
                                    form.show_visible is None,
                                    form.show_visible == True
                                )
                            ),
                            # User override exists and is visible (for show_visible=True or None)
                            and_(
                                SiteDataCtGovTrials.site_id == site_id,
                                or_(
                                    # If show_visible is True, only show visible overrides
                                    and_(
                                        form.show_visible == True,
                                        or_(
                                            SiteDataCtGovTrials.is_visible == True,
                                            SiteDataCtGovTrials.is_visible.is_(None)
                                        )
                                    ),
                                    # If show_visible is None, show all overrides
                                    form.show_visible is None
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
                                form.show_visible == True,
                                or_(
                                    SiteDataCtGovTrials.is_visible == True,
                                    SiteDataCtGovTrials.is_visible.is_(None)
                                )
                            ),
                            # If show_visible is False, show only hidden trials
                            and_(
                                form.show_visible == False,
                                SiteDataCtGovTrials.is_visible == False
                            ),
                            # If show_visible is None, show all trials
                            form.show_visible is None
                        )
                    )
                )
            )
        ).group_by(
            Studies.nct_id,
            Studies.official_title,
            Studies.brief_title,
            Studies.start_date,
            Studies.completion_date,
            Studies.overall_status,
            Studies.study_type,
            Studies.phase
        ).order_by(order_by_column).offset(page * limit).limit(limit)
        
        trials_result = await db.execute(trials_query)
        trials = trials_result.mappings().all()
        
        # Get all trial IDs and facility IDs for the additional queries
        all_trial_ids = [trial.nct_id for trial in trials]
        
        # Extract all facility IDs from the trials (removing None values)
        ctgov_facility_ids = set()
        for trial in trials:
            if trial.facility_ids:
                for fid in trial.facility_ids:
                    if fid is not None:
                        ctgov_facility_ids.add(fid)
        ctgov_facility_ids = list(ctgov_facility_ids)
        
        # Step 3: Get override data from SiteDataCtGovTrials
        override_query = select(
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
        override_result = await db.execute(override_query)
        overrides = {row.trial_id: row for row in override_result.mappings().all()}
        
        # Step 4: Get conditions for all trials
        conditions_query = select(
            Conditions.nct_id,
            func.array_agg(Conditions.name).label('conditions')
        ).where(
            Conditions.nct_id.in_(all_trial_ids)
        ).group_by(Conditions.nct_id)
        conditions_result = await db.execute(conditions_query)
        conditions_dict = {row.nct_id: row.conditions for row in conditions_result.mappings().all()}
        
        # Step 5: Get central contacts for all trials
        central_contacts_query = select(CentralContacts).where(
            CentralContacts.nct_id.in_(all_trial_ids)
        )
        central_contacts_result = await db.execute(central_contacts_query)
        central_contacts_dict = {}
        for contact in central_contacts_result.scalars().all():
            if contact.nct_id not in central_contacts_dict:
                central_contacts_dict[contact.nct_id] = []
            central_contacts_dict[contact.nct_id].append(CentralContactResponse(
                contact_type=contact.contact_type,
                name=contact.name,
                phone=contact.phone,
                email=contact.email,
                role=contact.role
            ))
        
        # Step 6: Get facility investigators for all trials
        investigators_query = select(FacilityInvestigators).where(
            and_(
                FacilityInvestigators.nct_id.in_(all_trial_ids),
                FacilityInvestigators.facility_id.in_(ctgov_facility_ids) if ctgov_facility_ids else False
            )
        )
        investigators_result = await db.execute(investigators_query)
        investigators_dict = {}
        for investigator in investigators_result.scalars().all():
            if investigator.nct_id not in investigators_dict:
                investigators_dict[investigator.nct_id] = []
            investigators_dict[investigator.nct_id].append(FacilityInvestigatorResponse(
                role=investigator.role,
                name=investigator.name
            ))
        
        # Step 7: Get facility contacts for all trials
        facility_contacts_query = select(FacilityContacts).where(
            and_(
                FacilityContacts.nct_id.in_(all_trial_ids),
                FacilityContacts.facility_id.in_(ctgov_facility_ids) if ctgov_facility_ids else False
            )
        )
        facility_contacts_result = await db.execute(facility_contacts_query)
        facility_contacts_dict = {}
        for contact in facility_contacts_result.scalars().all():
            if contact.nct_id not in facility_contacts_dict:
                facility_contacts_dict[contact.nct_id] = []
            facility_contacts_dict[contact.nct_id].append(FacilityContactResponse(
                contact_type=contact.contact_type,
                name=contact.name,
                email=contact.email,
                phone=contact.phone,
                phone_extension=contact.phone_extension
            ))
        
        # Step 8: Merge data with override logic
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
                "trial_identifier": trial.trial_identifier or [],
                "sponsors": trial.sponsors or [],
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
                "central_contacts": central_contacts_dict.get(nct_id, []),
                "investigators": investigators_dict.get(nct_id, []),
                "facility_contacts": facility_contacts_dict.get(nct_id, [])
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
        profile_id="175-retina-vitr-edmond-oklahoma-02b79c",
        pagination={"page": 0, "limit": 2}
    )
    result = test_handler(handler, request, stage='dev')
    print(result)