import logging
from typing import List, Dict, Any, Optional
from pydantic import BaseModel, Field
from fastapi import Depends
from sqlalchemy import select, join, func, desc, and_, or_
from sqlalchemy.orm import joinedload

from common.db.dependencies import DBSession
from common.models.api_models import StandardResponse, ResponseStatus

# Import the necessary models
from common.sqlalchemy_models.sites.site import KitsaSite, KitsaSiteNameLocation, KitsaCtGovSiteMapping, SiteMedia, KitsaSiteContact
from common.sqlalchemy_models.sites.site_data import SiteDataAnswerRegistry, SiteDataQuestionRegistry, SiteDataCtGovTrials
from common.sqlalchemy_models.ctgov_clone import (
    Studies, Facilities, FacilityContacts, FacilityInvestigators,
    Conditions, Sponsors, CentralContacts
)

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
    latitude: Optional[float] = None
    longitude: Optional[float] = None
    is_primary: Optional[bool] = None


class SiteMediaResponse(BaseModel):
    """Response model for site media"""
    media_type: str
    title: Optional[str] = None
    description: Optional[str] = None
    url: str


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
    facility_contacts: Optional[List[SiteContactResponse]] = None


class SiteDetailResponse(BaseModel):
    """Response model for the site detail endpoint"""
    # Site Details
    site_id: int
    profile_id: str
    is_verified: bool = False
    is_active: bool = True
    is_ehr_connected: bool = False
    profile_completion: float = 0.0
    website_url: Optional[str] = None
    phone: Optional[str] = None
    email: Optional[str] = None
    site_contacts: List[SiteContactResponse] = None
    
    # Related Information
    locations: List[SiteLocationResponse] = []
    media: List[SiteMediaResponse] = []
    site_data: Optional[Dict[str, Any]] = None  # All site data from answer registry
    
    # Clinical Trials
    clinical_trials: List[ClinicalTrialResponse] = []
    clinical_trials_total: int = 0
    clinical_trials_page: int = 0
    clinical_trials_pages: int = 0


def get_final_value(answer_data: SiteDataAnswerRegistry) -> Any:
    """
    Determine the final value based on priority: override > ctgov > google > public
    """
    if answer_data.value_override:
        return answer_data.value_override
    elif answer_data.value_ctgov:
        return answer_data.value_ctgov
    elif answer_data.value_google:
        return answer_data.value_google
    elif answer_data.value_public:
        return answer_data.value_public
    return None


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
            is_verified=site.is_verified,
            is_active=site.is_active,
            is_ehr_connected=site.is_ehr_connected,
            profile_completion=site.profile_completion,
            website_url=None,  # Will be populated from contact table
            phone=None,        # Will be populated from contact table
            email=None,        # Will be populated from contact table
            site_contacts=[],
            locations=[],
            media=[],
            site_data={},
            clinical_trials=[],
        )
        
        # Get contact information from KitsaSiteContact table
        contact_query = select(KitsaSiteContact).where(KitsaSiteContact.site_id == site.id)
        contact_result = await db.execute(contact_query)
        contact = contact_result.scalars().first()
        
        if contact:
            response.website_url = contact.website_url
            response.phone = contact.phone
            response.email = contact.email
        
        # 1. Get all site data from SiteDataAnswerRegistry
        site_data_query = (
            select(SiteDataAnswerRegistry, SiteDataQuestionRegistry)
            .join(SiteDataQuestionRegistry, SiteDataAnswerRegistry.question_id == SiteDataQuestionRegistry.id)
            .where(SiteDataAnswerRegistry.site_id == site.id)
            .where(SiteDataAnswerRegistry.is_active == True)
            .where(SiteDataQuestionRegistry.is_active == True)
        )
        site_data_result = await db.execute(site_data_query)
        site_data_rows = site_data_result.all()
        
        # Organize site data by categories and questions
        site_data = {}
        for answer_data, question in site_data_rows:
            category = question.category
            subcategory = question.subcategory or "general"
            question_name = question.name
            question_label = question.label
            
            if category not in site_data:
                site_data[category] = {}
            if subcategory not in site_data[category]:
                site_data[category][subcategory] = {}
            
            final_value = get_final_value(answer_data)
            if final_value is not None:  # Only include if value is not None
                site_data[category][subcategory][question_name] = {
                    "label": question_label,
                    "value": final_value,
                    "data_type": question.answer_data_type.value if question.answer_data_type else None
                }
        
        response.site_data = site_data
        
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
                latitude=location.latitude,
                longitude=location.longitude,
                is_primary=location.is_primary
            ))
        
        # 3. Site Media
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
        
        # 4. Clinical Trials from SiteDataCtGovTrials - with pagination
        trials_page = request.trials_page
        trials_limit = request.trials_limit
        trials_sort_by = request.trials_sort_by
        trials_sort_dir = request.trials_sort_dir

        # Get trial IDs from SiteDataCtGovTrials
        ctgov_trials_query = (
            select(SiteDataCtGovTrials.trial_id)
            .where(SiteDataCtGovTrials.site_id == site.id)
            .distinct()
        )
        ctgov_trials_result = await db.execute(ctgov_trials_query)
        nct_ids = [row[0] for row in ctgov_trials_result.all()]
        
        if nct_ids:
            # First, get total count for pagination
            count_query = (
                select(func.count(Studies.nct_id.distinct()))
                .where(Studies.nct_id.in_(nct_ids))
            )
            total_trials_result = await db.execute(count_query)
            total_trials = total_trials_result.scalar() or 0
            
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
            
            # For each study, get related data
            for study in studies:
                # Get conditions
                conditions_query = select(Conditions.name).where(Conditions.nct_id == study.nct_id)
                conditions_result = await db.execute(conditions_query)
                conditions = [row[0] for row in conditions_result.all()]
                
                # Get sponsors
                sponsors_query = select(Sponsors.name).where(Sponsors.nct_id == study.nct_id)
                sponsors_result = await db.execute(sponsors_query)
                sponsors = [row[0] for row in sponsors_result.all()]
                
                # Get central contacts
                central_contacts_query = select(CentralContacts).where(CentralContacts.nct_id == study.nct_id)
                central_contacts_result = await db.execute(central_contacts_query)
                central_contacts = central_contacts_result.scalars().all()
                
                central_contacts_data = []
                for contact in central_contacts:
                    central_contacts_data.append(CentralContactResponse(
                        contact_type=contact.contact_type,
                        name=contact.name,
                        phone=contact.phone,
                        email=contact.email,
                        role=contact.role
                    ))
                
                # Get facility investigators (we need to join through facilities)
                # First get facility IDs for this site and trial
                facility_ids_query = (
                    select(Facilities.id)
                    .join(KitsaCtGovSiteMapping, Facilities.id == KitsaCtGovSiteMapping.ctgov_facility_id)
                    .where(KitsaCtGovSiteMapping.site_id == site.id)
                    .where(Facilities.nct_id == study.nct_id)
                )
                facility_ids_result = await db.execute(facility_ids_query)
                facility_ids = [row[0] for row in facility_ids_result.all()]
                
                investigators_data = []
                facility_contacts_data = []
                
                if facility_ids:
                    # Get investigators
                    investigators_query = (
                        select(FacilityInvestigators)
                        .where(FacilityInvestigators.facility_id.in_(facility_ids))
                    )
                    investigators_result = await db.execute(investigators_query)
                    investigators = investigators_result.scalars().all()
                    
                    for investigator in investigators:
                        investigators_data.append(FacilityInvestigatorResponse(
                            role=investigator.role,
                            name=investigator.name
                        ))
                    
                    # Get facility contacts
                    facility_contacts_query = (
                        select(FacilityContacts)
                        .where(FacilityContacts.facility_id.in_(facility_ids))
                    )
                    facility_contacts_result = await db.execute(facility_contacts_query)
                    facility_contacts = facility_contacts_result.scalars().all()
                    
                    for contact in facility_contacts:
                        facility_contacts_data.append(SiteContactResponse(
                            contact_type=contact.contact_type,
                            name=contact.name,
                            email=contact.email,
                            phone=contact.phone,
                            phone_extension=contact.phone_extension
                        ))
                
                response.clinical_trials.append(ClinicalTrialResponse(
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
                    central_contacts=central_contacts_data,
                    investigators=investigators_data,
                    facility_contacts=facility_contacts_data
                ))
            
            response.clinical_trials_total = total_trials
            response.clinical_trials_page = trials_page
            response.clinical_trials_pages = total_pages
        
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
        profile_id="910-medical-minneapoli-minnesota-92674d",
        trials_page=0,
        trials_limit=2,
        trials_sort_by="start_date",
        trials_sort_dir="desc"
    )
    
    result = test_handler(handler, request, stage='dev')
    print(result)