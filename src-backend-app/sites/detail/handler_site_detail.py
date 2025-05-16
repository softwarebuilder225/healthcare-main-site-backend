import logging
from typing import List, Dict, Any, Optional
from pydantic import BaseModel, Field
from fastapi import Depends
from sqlalchemy import select, join, func, desc, and_, or_
from sqlalchemy.orm import joinedload

from common.db.dependencies import DBSession
from common.models.api_models import StandardResponse, ResponseStatus

# Import the necessary models
from common.sqlalchemy_models.sites.site import (
    KitsaSite, KitsaSiteNameLocation, SiteCapability, SiteStaffMember, KitsaCtGovSiteMapping,
    SiteMedia, SiteTherapeuticArea, TherapeuticArea, SiteOperationalInfo
)
from common.sqlalchemy_models.sites.metrics import SiteStatistics
from common.sqlalchemy_models.ctgov_clone import (
    Studies, Facilities, FacilityContacts, FacilityInvestigators,
    Conditions, Sponsors, CentralContacts
)
from common.sqlalchemy_models.sites.helpers import SiteConditions, SiteSponsors

logger = logging.getLogger(__name__)
logging.basicConfig(level=logging.INFO)


class SiteDetailRequest(BaseModel):
    """Request model for retrieving a site detail"""
    profile_id: str = Field(..., description="The Profile ID of the site to retrieve")
    trials_page: int = Field(0, description="Page number for clinical trials (0-indexed)")
    trials_limit: int = Field(10, description="Number of trials per page")
    trials_sort_by: str = Field("start_date", description="Field to sort trials by")
    trials_sort_dir: str = Field("desc", description="Sort direction (asc or desc)")
    
    model_config = {
        "json_schema_extra": {
            "example": {
                "profile_id": "84009-meridian-lincoln-nebraska-707545",
                "trials_page": 0,
                "trials_limit": 10,
                "trials_sort_by": "start_date",
                "trials_sort_dir": "desc"
            }
        }
    }


class SiteLocationResponse(BaseModel):
    """Response model for a site location"""
    name: str
    address: Optional[str] = None
    address2: Optional[str] = None
    city: Optional[str] = None
    state: Optional[str] = None
    zip: Optional[str] = None
    country: Optional[str] = None
    hours_of_operation: Optional[Dict[str, str]] = None
    is_primary: Optional[bool] = None


class SiteCapabilityResponse(BaseModel):
    """Response model for a site capability"""
    category: str
    name: str
    description: Optional[str] = None
    details: Optional[Dict[str, Any]] = None


class SiteStaffMemberResponse(BaseModel):
    """Response model for a site staff member"""
    name: str
    title: Optional[str] = None
    credentials: Optional[List[str]] = None
    specialties: Optional[List[str]] = None


class SiteMediaResponse(BaseModel):
    """Response model for site media"""
    media_type: str
    title: Optional[str] = None
    description: Optional[str] = None
    url: str


class TherapeuticAreaResponse(BaseModel):
    """Response model for a site therapeutic area"""
    name: str
    expertise_level: Optional[str] = None
    years_experience: Optional[int] = None
    trial_count: Optional[int] = None


class SiteContactResponse(BaseModel):
    """Response model for a site contact"""
    contact_type: Optional[str] = None
    name: Optional[str] = None
    email: Optional[str] = None
    phone: Optional[str] = None
    phone_extension: Optional[str] = None


class FacilityInvestigatorResponse(BaseModel):
    """Response model for a facility investigator"""
    role: Optional[str] = None
    name: Optional[str] = None


class CentralContactResponse(BaseModel):
    """Response model for a central contact"""
    contact_type: Optional[str] = None
    name: Optional[str] = None
    phone: Optional[str] = None
    email: Optional[str] = None
    role: Optional[str] = None


class ClinicalTrialResponse(BaseModel):
    """Response model for a clinical trial"""
    nct_id: str
    start_date: Optional[str] = None
    completion_date: Optional[str] = None
    study_type: Optional[str] = None
    brief_title: Optional[str] = None
    official_title: Optional[str] = None
    overall_status: Optional[str] = None
    phase: Optional[str] = None
    conditions: Optional[List[str]] = None
    sponsors: Optional[List[str]] = None
    central_contacts: Optional[List[CentralContactResponse]] = None
    investigators: Optional[List[FacilityInvestigatorResponse]] = None
    facility_contacts: Optional[List[SiteContactResponse]] = None  # Add facility contacts here


class SiteDetailResponse(BaseModel):
    """Response model for the site detail endpoint"""
    # Site Details
    site_id: int
    profile_id: str
    website_url: Optional[str] = None
    phone: Optional[str] = None
    email: Optional[str] = None
    site_contacts: List[SiteContactResponse] = None
    
    # Related Information
    locations: List[SiteLocationResponse] = []
    capabilities: List[SiteCapabilityResponse] = []
    staff_members: List[SiteStaffMemberResponse] = []
    media: List[SiteMediaResponse] = []
    therapeutic_areas: List[TherapeuticAreaResponse] = []
    all_conditions: Optional[List[Dict[str, Any]]] = None
    all_sponsors: Optional[List[Dict[str, Any]]] = None
    
    # Operational Info
    operational_info: Optional[Dict[str, Any]] = None
    
    # Statistics
    statistics: Optional[Dict[str, Any]] = None
    
    # Clinical Trials
    clinical_trials: List[ClinicalTrialResponse] = []
    clinical_trials_total: int = 0
    clinical_trials_page: int = 0
    clinical_trials_pages: int = 0
    


async def handler(request: SiteDetailRequest, db: DBSession):
    try:
        # Query the site by profile_id
        query = select(KitsaSite).where(KitsaSite.profile_id == request.profile_id)
        result = await db.execute(query)
        site = result.scalars().first()
        
        if not site:
            return StandardResponse(
                status=ResponseStatus.ERROR,
                message=f"Site with profile_id {request.profile_id} not found",
                data=None
            )
        
        # Initialize the response with basic site details
        response = SiteDetailResponse(
            site_id=site.id,
            profile_id=site.profile_id,
            website_url=site.website_url,
            phone=site.phone,
            email=site.email,
            site_contacts=[],
            locations=[],
            capabilities=[],
            staff_members=[],
            media=[],
            therapeutic_areas=[],
            all_conditions=[],
            all_sponsors=[],
            clinical_trials=[],
        )
        
        # 2. Site Locations
        location_query = select(KitsaSiteNameLocation).where(KitsaSiteNameLocation.site_id == site.id)
        location_result = await db.execute(location_query)
        locations = location_result.scalars().all()
        
        for location in locations:
            response.locations.append(SiteLocationResponse(
                name=location.name,
                address=location.address,
                address2=location.address2,
                city=location.city,
                state=location.state,
                zip=location.zip,
                country=location.country,
                hours_of_operation=location.hours_of_operation,
                is_primary=location.is_primary
            ))
        
        # 3. Site Capabilities
        capability_query = select(SiteCapability).where(SiteCapability.site_id == site.id)
        capability_result = await db.execute(capability_query)
        capabilities = capability_result.scalars().all()
        
        for capability in capabilities:
            response.capabilities.append(SiteCapabilityResponse(
                category=capability.category,
                name=capability.name,
                description=capability.description,
                details=capability.details
            ))
        
        # 4. Site Staff Members
        staff_query = select(SiteStaffMember).where(SiteStaffMember.site_id == site.id)
        staff_result = await db.execute(staff_query)
        staff_members = staff_result.scalars().all()
        
        for staff in staff_members:
            response.staff_members.append(SiteStaffMemberResponse(
                name=staff.name,
                title=staff.title,
                credentials=staff.credentials,
                specialties=staff.specialties
            ))
        
        # 5. Site Media
        media_query = select(SiteMedia).where(SiteMedia.site_id == site.id)
        media_result = await db.execute(media_query)
        media_items = media_result.scalars().all()
        
        for media in media_items:
            response.media.append(SiteMediaResponse(
                media_type=str(media.media_type),
                title=media.title,
                description=media.description,
                url=media.url
            ))
        
        # 6. Site Therapeutic Areas
        therapeutic_query = (
            select(SiteTherapeuticArea, TherapeuticArea)
            .join(TherapeuticArea, SiteTherapeuticArea.therapeutic_area_id == TherapeuticArea.id)
            .where(SiteTherapeuticArea.site_id == site.id)
        )
        therapeutic_result = await db.execute(therapeutic_query)
        therapeutic_areas = therapeutic_result.all()
        
        for site_ta, ta in therapeutic_areas:
            response.therapeutic_areas.append(TherapeuticAreaResponse(
                name=ta.name,
                expertise_level=site_ta.expertise_level,
                years_experience=site_ta.years_experience,
                trial_count=site_ta.trial_count
            ))

        #7 Conditions and Sponsors
        all_conditions_query = (
            select(SiteConditions.condition_name, SiteConditions.trial_count)
            .where(SiteConditions.site_id == site.id)
        )
        all_conditions_result = await db.execute(all_conditions_query)
        all_conditions = all_conditions_result.all()
        response.all_conditions = [{"condition_name": condition_name, "trial_count": trial_count} for condition_name, trial_count in all_conditions]

        all_sponsors_query = (
            select(SiteSponsors.sponsor_name, SiteSponsors.trial_count)
            .where(SiteSponsors.site_id == site.id)
        )
        all_sponsors_result = await db.execute(all_sponsors_query)
        all_sponsors = all_sponsors_result.all()
        response.all_sponsors = [{"sponser_name": sponser_name, "trial_count": trial_count} for sponser_name, trial_count in all_sponsors]
        
        # 7. Site Operational Info
        operational_query = select(SiteOperationalInfo).where(SiteOperationalInfo.site_id == site.id)
        operational_result = await db.execute(operational_query)
        operational_info = operational_result.scalars().first()
        
        if operational_info:
            response.operational_info = {
                "status": str(operational_info.status),
                "status_reason": operational_info.status_reason,
                "staff_count": operational_info.staff_count,
                "max_concurrent_trials": operational_info.max_concurrent_trials,
                "current_trial_count": operational_info.current_trial_count,
                "available_capacity": operational_info.available_capacity,
                "total_beds": operational_info.total_beds,
                "total_exam_rooms": operational_info.total_exam_rooms,
                "square_footage": operational_info.square_footage,
                "has_pharmacy": operational_info.has_pharmacy,
                "has_lab": operational_info.has_lab,
                "has_imaging": operational_info.has_imaging
            }
        
        # 8. Site Statistics
        statistics_query = select(SiteStatistics).where(SiteStatistics.site_id == site.id)
        statistics_result = await db.execute(statistics_query)
        statistics = statistics_result.scalars().first()
        
        if statistics:
            response.statistics = {
                "active_trials_count": statistics.active_trials_count,
                "recruiting_trials_count": statistics.recruiting_trials_count,
                "completed_trials_count": statistics.completed_trials_count,
                "total_trials_count": statistics.total_trials_count,
                "unique_sponsors_count": statistics.unique_sponsors_count,
                "unique_conditions_count": statistics.unique_conditions_count,
                "total_patients": statistics.total_patients,
                "total_enrolled_patients": statistics.total_enrolled_patients,
                "total_screened_patients": statistics.total_screened_patients,
                "avg_enrollment_rate": float(statistics.avg_enrollment_rate) if statistics.avg_enrollment_rate else None,
                "avg_screening_failure_rate": float(statistics.avg_screening_failure_rate) if statistics.avg_screening_failure_rate else None,
                "avg_retention_rate": float(statistics.avg_retention_rate) if statistics.avg_retention_rate else None
            }
        
        # 9. Clinical Trials Gov information - with pagination
        trials_page = request.trials_page
        trials_limit = request.trials_limit
        trials_sort_by = request.trials_sort_by
        trials_sort_dir = request.trials_sort_dir

        # First, get the ctgov facility IDs for this site
        mapping_query = (
            select(KitsaCtGovSiteMapping.ctgov_facility_id)
            .where(KitsaCtGovSiteMapping.site_id == site.id)
        )
        mapping_result = await db.execute(mapping_query)
        ctgov_facility_ids = [row[0] for row in mapping_result.all()]

        # If we have mappings, get the trials
        if ctgov_facility_ids:
            # Get all facilities and their associated trials (nct_ids)
            facilities_query = (
                select(Facilities.nct_id)
                .where(Facilities.id.in_(ctgov_facility_ids))
                .distinct()
            )
            facilities_result = await db.execute(facilities_query)
            nct_ids = [row[0] for row in facilities_result.all()]
            
            if nct_ids:
                # First, get total count for pagination
                count_query = (
                    select(func.count(Studies.nct_id.distinct()))
                    .where(Studies.nct_id.in_(nct_ids))
                )
                total_trials = await db.execute(count_query)
                total_trials = total_trials.scalar() or 0
                
                # Calculate total pages
                total_pages = (total_trials + trials_limit - 1) // trials_limit
                
                # Determine sort column
                if trials_sort_by == "start_date":
                    sort_column = Studies.start_date
                elif trials_sort_by == "completion_date":
                    sort_column = Studies.completion_date
                elif trials_sort_by == "phase":
                    sort_column = Studies.phase
                elif trials_sort_by == "overall_status":
                    sort_column = Studies.overall_status
                else:
                    sort_column = Studies.start_date
                
                # Apply sort direction
                if trials_sort_dir.lower() == "desc":
                    sort_column = desc(sort_column)
                    
                # Build the paginated query for studies
                studies_query = (
                    select(Studies)
                    .where(Studies.nct_id.in_(nct_ids))
                    .order_by(sort_column)
                    .offset(trials_page * trials_limit)
                    .limit(trials_limit)
                )
                
                studies_result = await db.execute(studies_query)
                studies = studies_result.scalars().all()
                
                # Update response with pagination info
                response.clinical_trials_total = total_trials
                response.clinical_trials_page = trials_page
                response.clinical_trials_pages = total_pages
                
                # Process each study in the current page
                for study in studies:
                    # Get conditions and sponsors in one query each using IN
                    conditions_query = (
                        select(Conditions.name)
                        .where(Conditions.nct_id == study.nct_id)
                    )
                    conditions_result = await db.execute(conditions_query)
                    conditions = [row[0] for row in conditions_result.all()]
                    
                    sponsors_query = (
                        select(Sponsors.name)
                        .where(Sponsors.nct_id == study.nct_id)
                    )
                    sponsors_result = await db.execute(sponsors_query)
                    sponsors = [row[0] for row in sponsors_result.all()]
                    
                    # For central contacts, get only up to 3 per trial
                    contacts_query = (
                        select(CentralContacts)
                        .where(CentralContacts.nct_id == study.nct_id)
                    )
                    contacts_result = await db.execute(contacts_query)
                    central_contacts = contacts_result.scalars().all()
                    
                    central_contacts_list = []
                    for contact in central_contacts:
                        central_contacts_list.append(CentralContactResponse(
                            contact_type=contact.contact_type,
                            name=contact.name,
                            phone=contact.phone,
                            email=contact.email,
                            role=contact.role
                        ))
                    
                    # For investigators, get limited set using one combined query
                    investigators_query = (
                        select(FacilityInvestigators)
                        .where(
                            FacilityInvestigators.nct_id == study.nct_id,
                            FacilityInvestigators.facility_id.in_(ctgov_facility_ids)
                        )  # Limit to 5 investigators per trial
                    )
                    investigators_result = await db.execute(investigators_query)
                    investigators = investigators_result.scalars().all()
                    
                    investigators_list = [
                        FacilityInvestigatorResponse(
                            role=investigator.role,
                            name=investigator.name
                        )
                        for investigator in investigators
                    ]
                    
                    # Similarly for contacts, get limited set using one combined query
                    contacts_query = (
                        select(FacilityContacts)
                        .where(
                            FacilityContacts.nct_id == study.nct_id,
                            FacilityContacts.facility_id.in_(ctgov_facility_ids)
                        )
                    )
                    contacts_result = await db.execute(contacts_query)
                    contacts = contacts_result.scalars().all()
                    
                    facility_contacts_list = [
                        SiteContactResponse(
                            contact_type=contact.contact_type,
                            name=contact.name,
                            email=contact.email,
                            phone=contact.phone,
                            phone_extension=contact.phone_extension
                        )
                        for contact in contacts
                    ]
                    
                    # Create the clinical trial response
                    trial_response = ClinicalTrialResponse(
                        nct_id=study.nct_id,
                        start_date=str(study.start_date) if study.start_date else None,
                        completion_date=str(study.completion_date) if study.completion_date else None,
                        study_type=study.study_type,
                        brief_title=study.brief_title,
                        official_title=study.official_title,
                        overall_status=study.overall_status,
                        phase=study.phase,
                        conditions=conditions,
                        sponsors=sponsors,
                        central_contacts=central_contacts_list,
                        investigators=investigators_list,
                        facility_contacts=facility_contacts_list
                    )
                    
                    response.clinical_trials.append(trial_response)
        
        return StandardResponse(
            status=ResponseStatus.SUCCESS,
            message="Site details retrieved successfully",
            data=response.model_dump()
        )
        
    except Exception as e:
        logger.error(f"Error retrieving site detail: {str(e)}")
        return StandardResponse(
            status=ResponseStatus.ERROR,
            message=f"Error retrieving site detail: {str(e)}",
            data=None
        )


if __name__ == "__main__":
    from common.utils.utils_test import test_handler
    
    request = SiteDetailRequest(
        profile_id="abiodun-akinwun-kansas-cit-kansas-66c6a1",
        trials_page=0,
        trials_limit=10,
        trials_sort_by="start_date",
        trials_sort_dir="desc"
    )
    
    result = test_handler(handler, request, stage='dev')
    print(result)