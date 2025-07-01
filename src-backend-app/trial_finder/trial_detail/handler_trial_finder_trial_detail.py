import logging
from typing import List, Dict, Any, Optional
from pydantic import BaseModel, Field
from sqlalchemy import func, or_, cast, select
from sqlalchemy.inspection import inspect
from datetime import datetime
import asyncio

from common.db.dependencies import DBSession
from common.models.api_models import StandardResponse, ResponseStatus
from common.sqlalchemy_models.ctgov_clone import (
    Studies, Eligibilities, BriefSummaries, Sponsors, Conditions, 
    Facilities, FacilityInvestigators, FacilityContacts, Designs, 
    DesignOutcomes, DesignGroups, DesignGroupInterventions, 
    BrowseConditions, Interventions, BrowseInterventions, 
    Keywords, CentralContacts
)

logger = logging.getLogger(__name__)
logging.basicConfig(level=logging.INFO)


class TrialFinderDetailRequest(BaseModel):
    """Request model for retrieving trial details"""
    nct_id: str = Field(..., description="NCT ID of the trial")
    user_id: Optional[int] = Field(None, description="User ID for personalized results")
    
    model_config = {
        "json_schema_extra": {
            "example": {
                "nct_id": "NCT00382070",
                "user_id": 123
            }
        }
    }


async def handler(request: TrialFinderDetailRequest, db: DBSession):
    try:
        nct_id = request.nct_id
        
        # First, check if trial exists (this must be sequential)
        studies_result = await db.execute(select(Studies).filter(Studies.nct_id == nct_id))
        studies = studies_result.scalars().all()
        
        if not studies:
            return StandardResponse(
                status=ResponseStatus.ERROR,
                message=f"Trial {nct_id} not found",
                data=None
            )
        
        # BATCH 1: Core trial information queries (all independent)
        eligibilities_query = select(Eligibilities).filter(Eligibilities.nct_id == nct_id)
        brief_summary_query = select(BriefSummaries.description).filter(BriefSummaries.nct_id == nct_id)
        sponsors_query = select(Sponsors).filter(Sponsors.nct_id == nct_id)
        conditions_query = select(Conditions.name).filter(Conditions.nct_id == nct_id)
        facilities_query = select(Facilities).filter(Facilities.nct_id == nct_id)
        designs_query = select(Designs).filter(Designs.nct_id == nct_id)
        design_outcomes_query = select(DesignOutcomes).filter(DesignOutcomes.nct_id == nct_id)
        interventions_query = select(Interventions).filter(Interventions.nct_id == nct_id)
        central_contacts_query = select(CentralContacts).filter(CentralContacts.nct_id == nct_id)
        
        # Execute first batch in parallel
        (eligibilities_result, brief_summary_result, sponsors_result, conditions_result, 
         facilities_result, designs_result, design_outcomes_result, interventions_result, 
         central_contacts_result) = await asyncio.gather(
            db.execute(eligibilities_query),
            db.execute(brief_summary_query),
            db.execute(sponsors_query),
            db.execute(conditions_query),
            db.execute(facilities_query),
            db.execute(designs_query),
            db.execute(design_outcomes_query),
            db.execute(interventions_query),
            db.execute(central_contacts_query)
        )
        
        # Extract results from first batch
        eligibilities = eligibilities_result.scalars().all()
        brief_summary_data = brief_summary_result.first()
        brief_summaries = brief_summary_data[0] if brief_summary_data else None
        sponsors = sponsors_result.scalars().all()
        conditions = conditions_result.all()
        facilities = facilities_result.scalars().all()
        designs = designs_result.scalars().all()
        design_outcomes = design_outcomes_result.scalars().all()
        interventions = interventions_result.scalars().all()
        central_contacts = central_contacts_result.scalars().all()
        
        # BATCH 2: Queries that depend on facilities + independent lookup queries
        if facilities:
            facility_ids = [facility.id for facility in facilities]
            facility_investigators_query = select(FacilityInvestigators).filter(
                FacilityInvestigators.facility_id.in_(facility_ids)
            )
            facility_contacts_query = select(FacilityContacts).filter(
                FacilityContacts.facility_id.in_(facility_ids)
            )
        else:
            # Create dummy queries that return empty results
            facility_investigators_query = select(FacilityInvestigators).filter(FacilityInvestigators.id == -1)
            facility_contacts_query = select(FacilityContacts).filter(FacilityContacts.id == -1)
        
        # Independent lookup queries
        keywords_query = select(Keywords.name).filter(Keywords.nct_id == nct_id)
        browse_interventions_query = select(BrowseInterventions.mesh_term).filter(BrowseInterventions.nct_id == nct_id)
        browse_conditions_query = select(BrowseConditions.mesh_term).filter(BrowseConditions.nct_id == nct_id)
        
        # Execute second batch in parallel
        (facility_investigators_result, facility_contacts_result, keywords_result, 
         browse_interventions_result, browse_conditions_result) = await asyncio.gather(
            db.execute(facility_investigators_query),
            db.execute(facility_contacts_query),
            db.execute(keywords_query),
            db.execute(browse_interventions_query),
            db.execute(browse_conditions_query)
        )
        
        # Extract results from second batch
        all_investigators = facility_investigators_result.scalars().all()
        all_contacts = facility_contacts_result.scalars().all()
        keywords = keywords_result.all()
        browse_interventions_data = browse_interventions_result.all()
        browse_conditions_data = browse_conditions_result.all()
        
        additional_interventions = [item[0] for item in browse_interventions_data]
        additional_conditions = [item[0] for item in browse_conditions_data]
        
        # Build output dictionary
        output = {}
        
        # Studies data
        studies_columns = [column.name for column in inspect(Studies).columns]
        studies_dict = {column: getattr(studies[0], column) for column in studies_columns}
        
        # Format date columns
        date_cols = ['study_first_submitted_date', 'start_date', 'completion_date']
        for col in studies_dict.keys():
            if col in date_cols and studies_dict[col] is not None:
                studies_dict[col] = studies_dict[col].strftime("%d %B %Y")
        
        output.update(studies_dict)
        
        # Eligibilities
        eligibilities_columns = [column.name for column in inspect(Eligibilities).columns]
        output['eligibilities'] = [{column: getattr(eligibility, column) for column in eligibilities_columns} 
                                 for eligibility in eligibilities]
        
        # Brief Summaries
        output['brief_summaries'] = brief_summaries
        
        # Sponsors
        sponsors_columns = [column.name for column in inspect(Sponsors).columns]
        output['sponsors'] = [{column: getattr(sponsor, column) for column in sponsors_columns} 
                            for sponsor in sponsors]
        
        # Conditions
        output['conditions'] = [condition[0] for condition in conditions]
        
        # Facilities with investigators and contacts
        output['facilities'] = []
        
        if not facilities:
            output['facilities'].append({
                'facility_info': [],
                'facility_investigators': [],
                'facility_contacts': []
            })
        else:
            # Group by facility_id
            investigators_by_facility = {}
            for investigator in all_investigators:
                facility_id = investigator.facility_id
                if facility_id not in investigators_by_facility:
                    investigators_by_facility[facility_id] = []
                investigators_by_facility[facility_id].append(investigator)
            
            contacts_by_facility = {}
            for contact in all_contacts:
                facility_id = contact.facility_id
                if facility_id not in contacts_by_facility:
                    contacts_by_facility[facility_id] = []
                contacts_by_facility[facility_id].append(contact)
            
            # Build facility data
            for facility in facilities:
                facility_id = facility.id
                output['facilities'].append({
                    'facility_info': [facility.as_dict()],
                    'facility_investigators': [
                        inv.as_dict() for inv in investigators_by_facility.get(facility_id, [])
                    ],
                    'facility_contacts': [
                        contact.as_dict() for contact in contacts_by_facility.get(facility_id, [])
                    ]
                })
        
        # Designs with outcomes
        designs_columns = [column.name for column in inspect(Designs).columns]
        design_outcomes_columns = [column.name for column in inspect(DesignOutcomes).columns]
        output['designs'] = [
            {
                'design_details': [{column: getattr(design, column) for column in designs_columns} 
                                 for design in designs],
                'arms_interventions': [],  # This wasn't implemented in original
                'outcomes': [{column: getattr(design_outcome, column) for column in design_outcomes_columns} 
                           for design_outcome in design_outcomes]
            }
        ]
        
        # Keywords
        output['keywords'] = [keyword[0] for keyword in keywords]
        
        # Additional Interventions
        output['additional_interventions'] = additional_interventions
        
        # Additional Conditions
        output['additional_conditions'] = additional_conditions
        
        # Central Contacts
        central_contacts_columns = [column.name for column in inspect(CentralContacts).columns]
        output['central_contacts'] = [{column: getattr(central_contact, column) for column in central_contacts_columns} 
                                    for central_contact in central_contacts]
        
        # Interventions
        interventions_columns = [column.name for column in inspect(Interventions).columns]
        output['interventions'] = [{column: getattr(intervention, column) for column in interventions_columns} 
                                 for intervention in interventions]
        
        # All Keywords (empty as in original)
        output['all_keywords'] = []
        
        # Lead Sponsor
        lead_sponsors = [sponsor.name for sponsor in sponsors if sponsor.lead_or_collaborator == 'lead']
        output['lead_sponsor'] = ", ".join(lead_sponsors)
        
        # Facility Dashboard
        facility_dashboard = []
        for facility in facilities:
            location_parts = [facility.city, facility.state, facility.country]
            location_str = ", ".join(filter(None, location_parts))
            if location_str:
                facility_dashboard.append(location_str)
        output['facility_dashboard'] = facility_dashboard
        
        # Last Updated Info
        output['last_updated_info'] = datetime.utcnow().isoformat()
        
        return StandardResponse(
            status=ResponseStatus.SUCCESS,
            message="Trial details retrieved successfully",
            data=output
        )
        
    except Exception as e:
        logger.error(f"Error retrieving trial details: {str(e)}")
        return StandardResponse(
            status=ResponseStatus.ERROR,
            message=f"Error retrieving trial details: {str(e)}",
            data=None
        )


if __name__ == "__main__":
    from common.utils.utils_test import test_handler
    
    request = TrialFinderDetailRequest(
        nct_id="NCT00382070",
        user_id=None
    )
    
    result = test_handler(handler, request, stage='dev')
    print(result)