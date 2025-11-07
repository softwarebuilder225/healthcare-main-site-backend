# handler_smartmatch_details_update.py

import logging
from fastapi import HTTPException, status
from sqlalchemy.future import select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy import update, and_
from pydantic import BaseModel, Field, field_validator
from typing import Optional, List, Dict, Any
from datetime import datetime

from common.db.dependencies import DBSession
from common.models.api_models import StandardResponse, ResponseStatus
from common.sqlalchemy_models.smart_match.pre_screening import MyPreScreening, PreScreeningEligibilitiesWeight
from common.sqlalchemy_models.smart_match.smart_match import SmartMatch, SmartMatchDetails
from common.sqlalchemy_models.smart_match.ie import KitsaIESplit, IEQueryMapping
from common.sqlalchemy_models.ehr.patschema import MyVolunteers
from common.utils.util_general import get_criteria_weight_category
from common.utils.utils_smart_match import calculate_smart_match_score
from common.utils.prescreen.default_workflows import get_default_workflows


logger = logging.getLogger(__name__)


class CriteriaUpdate(BaseModel):
    """Individual criteria update"""
    criteria_id: int = Field(..., description="Criteria ID")
    verified: Optional[str] = Field(None, description="Verification status")
    notes: Optional[str] = Field(None, description="Notes")
    rating: Optional[int] = Field(None, description="Rating")
    feedback: Optional[str] = Field(None, description="Feedback")


class SmartMatchDetailsUpdateData(BaseModel):
    """Smart match details to update"""
    minimum_age: Optional[Dict[str, Any]] = Field(None, description="Minimum age criteria updates")
    maximum_age: Optional[Dict[str, Any]] = Field(None, description="Maximum age criteria updates")
    gender: Optional[Dict[str, Any]] = Field(None, description="Gender criteria updates")
    inclusion: Optional[List[CriteriaUpdate]] = Field(None, description="Inclusion criteria updates")
    exclusion: Optional[List[CriteriaUpdate]] = Field(None, description="Exclusion criteria updates")


class UpdateSmartMatchDetailsForm(BaseModel):
    """Request parameters for updating smart match details"""
    trial_id:       Optional[int] = Field(..., description="PreScreening ID (trial_id)")
    volunteer_id:   Optional[int] = Field(..., description="Volunteer ID")
    version_id:     int = Field(..., description="Version ID")
    job_id:         int = Field(..., description="Job ID")

    smart_match_details: Optional[SmartMatchDetailsUpdateData] = Field(None, description="Details to update")
    
    user_id: Optional[int] = Field(None, description="User ID making the request")
    org_id: Optional[int] = Field(None, description="Organization ID")
    
    @field_validator('smart_match_details')
    @classmethod
    def validate_verified_values(cls, v):
        """Validate that verified values are in allowed list"""
        if v is None:
            return v
            
        allowed_values = ["met", "unmet", "undetermined", "not-verified"]
        
        # Check basic criteria
        for field in ['minimum_age', 'maximum_age', 'gender']:
            field_value = getattr(v, field, None)
            if field_value and isinstance(field_value, dict):
                verified = field_value.get('verified')
                if verified and verified not in allowed_values:
                    raise ValueError(f"Invalid verified value for {field}: {verified}")
        
        # Check inclusion/exclusion criteria
        for criteria_list in [v.inclusion, v.exclusion]:
            if criteria_list:
                for criteria in criteria_list:
                    if criteria.verified and criteria.verified not in allowed_values:
                        raise ValueError(f"Invalid verified value: {criteria.verified}")
        
        return v
    
    model_config = {
        "json_schema_extra": {
            "example": {
                "user_id": 47,
                "org_id": 1,
                "trial_id": 1,
                "volunteer_id": 1,
                "version_id": 1,
                "job_id": 1,
                "smart_match_details": {
                    "inclusion": [
                        {
                            "criteria_id": 1,
                            "verified": "met",
                            "notes": "Patient meets this criterion",
                            "rating": 5,
                            "feedback": "Good match"
                        }
                    ],
                    "exclusion": [
                        {
                            "criteria_id": 2,
                            "verified": "unmet",
                            "notes": "Patient does not meet exclusion"
                        }
                    ]
                }
            }
        }
    }


async def update_smart_match_details(form: UpdateSmartMatchDetailsForm, db: DBSession):
    """
    Update smart match details and recalculate score if needed.
    Returns comprehensive smart match information.
    """
    
    # Query existing smart match details with criteria weights
    sm_query_detail = select(
        SmartMatchDetails,
        PreScreeningEligibilitiesWeight.criteria_weight
    ).outerjoin(
        PreScreeningEligibilitiesWeight,
        and_(
            SmartMatchDetails.org_id == PreScreeningEligibilitiesWeight.org_id,
            SmartMatchDetails.trial_id == PreScreeningEligibilitiesWeight.trial_id,
            SmartMatchDetails.version_id == PreScreeningEligibilitiesWeight.version_id,
            SmartMatchDetails.criteria_type == PreScreeningEligibilitiesWeight.criteria_type,
            SmartMatchDetails.criteria_id == PreScreeningEligibilitiesWeight.criteria_id
        )
    ).where(
        SmartMatchDetails.org_id == form.org_id,
        SmartMatchDetails.volunteer_id == form.volunteer_id,
        SmartMatchDetails.trial_id == form.trial_id,
        SmartMatchDetails.version_id == form.version_id,
        SmartMatchDetails.job_id == form.job_id
    )
    
    result = await db.execute(sm_query_detail)
    existing_smart_match_details = result.all()
    
    if not existing_smart_match_details:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Smart Match Details not found"
        )
    
    # Update details if provided
    if form.smart_match_details:
        details_dict = form.smart_match_details.model_dump(exclude_none=True)
        
        for criteria_type, criteria_data in details_dict.items():
            for rec, criteria_weight in existing_smart_match_details:
                if rec.criteria_type == criteria_type:
                    if criteria_type in ["minimum_age", "maximum_age", "gender"]:
                        # Update basic criteria
                        if isinstance(criteria_data, dict):
                            if 'verified' in criteria_data:
                                rec.verified = criteria_data['verified']
                            if 'notes' in criteria_data:
                                rec.notes = criteria_data['notes']
                        break
                        
                    elif criteria_type in ["inclusion", "exclusion"]:
                        # Update inclusion/exclusion criteria
                        for criteria_update in criteria_data:
                            if isinstance(criteria_update, dict):
                                criteria_id = criteria_update.get('criteria_id')
                            else:
                                criteria_id = criteria_update.criteria_id
                                
                            if rec.criteria_id == criteria_id:
                                if isinstance(criteria_update, dict):
                                    if 'verified' in criteria_update:
                                        rec.verified = criteria_update['verified']
                                    if 'notes' in criteria_update:
                                        rec.notes = criteria_update['notes']
                                    if 'rating' in criteria_update:
                                        rec.rating = criteria_update['rating']
                                    if 'feedback' in criteria_update:
                                        rec.feedback = criteria_update['feedback']
                                else:
                                    if criteria_update.verified is not None:
                                        rec.verified = criteria_update.verified
                                    if criteria_update.notes is not None:
                                        rec.notes = criteria_update.notes
                                    if criteria_update.rating is not None:
                                        rec.rating = criteria_update.rating
                                    if criteria_update.feedback is not None:
                                        rec.feedback = criteria_update.feedback
                                break
        
        # Check if we need to recalculate smart match score
        verified_updated = False
        details_dict = form.smart_match_details.model_dump(exclude_none=True)
        
        for criteria_type in ["inclusion", "exclusion"]:
            if criteria_type in details_dict:
                for criteria in details_dict[criteria_type]:
                    if isinstance(criteria, dict) and 'verified' in criteria:
                        verified_updated = True
                        break
                    elif hasattr(criteria, 'verified') and criteria.verified is not None:
                        verified_updated = True
                        break
        
        # Recalculate smart match score if verified was updated
        if verified_updated:
            sm_detail = {
                "org_id": form.org_id,
                "volunteer_id": form.volunteer_id,
                "trial_id": form.trial_id,
                "version_id": form.version_id,
                "job_id": form.job_id
            }
            
            for rec, criteria_weight in existing_smart_match_details:
                sm_detail_info = {
                    "criteria_id": rec.criteria_id,
                    "criteria_weight": criteria_weight,  # Now using actual weight from database
                    "match": rec.match,
                    "verified": rec.verified,
                }
                
                if rec.criteria_type in ['inclusion', 'exclusion']:
                    if rec.criteria_type not in sm_detail:
                        sm_detail[rec.criteria_type] = []
                    sm_detail[rec.criteria_type].append(sm_detail_info)
                else:
                    if rec.criteria_type not in sm_detail:
                        sm_detail[rec.criteria_type] = sm_detail_info
            
            # Calculate new score
            sm_score = calculate_smart_match_score(sm_detail)
            
            if sm_score:
                # Update SmartMatch table with new score
                update_stmt = (
                    update(SmartMatch)
                    .where(
                        SmartMatch.org_id == form.org_id,
                        SmartMatch.volunteer_id == form.volunteer_id,
                        SmartMatch.trial_id == form.trial_id,
                        SmartMatch.version_id == form.version_id,
                        SmartMatch.job_id == form.job_id
                    )
                    .values(
                        smart_match_score=sm_score.get('smart_match_score'),
                        smart_match_final_exclusion_met=sm_score.get('smart_match_final_exclusion_met'),
                        status_smart_match_final=sm_score.get('status_smart_match_final')
                    )
                )
                await db.execute(update_stmt)
        
        # Commit all updates
        try:
            await db.commit()
        except SQLAlchemyError as e:
            await db.rollback()
            logger.error(f"Error committing smart match details update: {str(e)}")
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail="Failed to update smart match details"
            )
    
    # Query comprehensive smart match details for response
    # Get volunteer info
    volunteer_query = select(MyVolunteers).where(
        MyVolunteers.org_id == form.org_id,
        MyVolunteers.id == form.volunteer_id
    )
    volunteer_result = await db.execute(volunteer_query)
    volunteer = volunteer_result.scalar_one_or_none()
    
    # Get smart match info
    smart_match_query = select(SmartMatch).where(
        SmartMatch.org_id == form.org_id,
        SmartMatch.volunteer_id == form.volunteer_id,
        SmartMatch.trial_id == form.trial_id,
        SmartMatch.version_id == form.version_id,
        SmartMatch.job_id == form.job_id
    )
    smart_match_result = await db.execute(smart_match_query)
    smart_match = smart_match_result.scalar_one_or_none()
    
    # Re-query smart match details with all joins including weights
    details_with_queries = select(
        SmartMatchDetails,
        PreScreeningEligibilitiesWeight.criteria_weight,
        KitsaIESplit.query_mapping_relation,
        IEQueryMapping.query_id,
        IEQueryMapping.query_heading,
        IEQueryMapping.query_text
    ).outerjoin(
        PreScreeningEligibilitiesWeight,
        and_(
            SmartMatchDetails.org_id == PreScreeningEligibilitiesWeight.org_id,
            SmartMatchDetails.trial_id == PreScreeningEligibilitiesWeight.trial_id,
            SmartMatchDetails.version_id == PreScreeningEligibilitiesWeight.version_id,
            SmartMatchDetails.criteria_type == PreScreeningEligibilitiesWeight.criteria_type,
            SmartMatchDetails.criteria_id == PreScreeningEligibilitiesWeight.criteria_id
        )
    ).outerjoin(
        KitsaIESplit,
        and_(
            SmartMatchDetails.trial_id == KitsaIESplit.trial_id,
            SmartMatchDetails.version_id == KitsaIESplit.version_id,
            SmartMatchDetails.criteria_type == KitsaIESplit.criteria_type,
            SmartMatchDetails.criteria_id == KitsaIESplit.criteria_id
        )
    ).outerjoin(
        IEQueryMapping,
        and_(
            SmartMatchDetails.trial_id == IEQueryMapping.trial_id,
            SmartMatchDetails.version_id == IEQueryMapping.version_id,
            SmartMatchDetails.criteria_type == IEQueryMapping.criteria_type,
            SmartMatchDetails.criteria_id == IEQueryMapping.criteria_id
        )
    ).where(
        SmartMatchDetails.org_id == form.org_id,
        SmartMatchDetails.volunteer_id == form.volunteer_id,
        SmartMatchDetails.trial_id == form.trial_id,
        SmartMatchDetails.version_id == form.version_id,
        SmartMatchDetails.job_id == form.job_id
    ).order_by(SmartMatchDetails.criteria_id)
    
    details_result = await db.execute(details_with_queries)
    all_details = details_result.all()
    
    # Get workflow info
    smart_match_workflow, *_ = get_default_workflows('1')
    
    # Build output
    output = {}
    idx = {}
    query_map = {}
    
    # Get last updated info from first record
    if all_details:
        first_detail = all_details[0][0]
        last_updated_timestamp = first_detail.updated_at.strftime("%Y-%m-%d %H:%M:%S") if first_detail.updated_at else None
        last_updated_user_id = first_detail.updated_by
    else:
        last_updated_timestamp = None
        last_updated_user_id = None
    
    # Set basic info
    if volunteer:
        output['volunteer_id'] = volunteer.id
        output['volunteer_age'] = volunteer.age
        output['volunteer_gender'] = volunteer.gender
        output['display_name'] = volunteer.display_demographic_details.get('display_name') if volunteer.display_demographic_details else None
    
    if smart_match:
        output['smart_match_score'] = smart_match.smart_match_score
        output['stage_status_id'] = smart_match.current_stage_status_id
        
        # Get stage status info from workflow
        if smart_match.current_stage_id and smart_match.current_stage_status_id:
            stage_info = smart_match_workflow.get(smart_match.current_stage_id, {})
            stage_statuses = stage_info.get('stage_status', [])
            status_info = next(
                (s for s in stage_statuses if s.get('stage_status_id') == smart_match.current_stage_status_id),
                None
            )
            if status_info:
                output['stage_status_title'] = status_info.get('stage_status_title')
                output['stage_status_type'] = status_info.get('stage_status_type')
    
    output['smart_match_workflow'] = smart_match_workflow
    output['last_updated_display_date'] = last_updated_timestamp
    output['last_updated_user_id'] = last_updated_user_id
    
    # Process all details
    for detail, criteria_weight, query_map_relation, query_id, query_heading, query_text in all_details:
        criteria_type = detail.criteria_type
        criteria_id = detail.criteria_id
        
        # Track queries for this criteria
        criteria_key = f"{criteria_type}_{criteria_id}"
        
        if criteria_key not in query_map:
            query_map[criteria_key] = {
                "query_map": query_map_relation,
                "queries": []
            }
        
        # Add query if it exists and isn't duplicate
        if query_id and query_heading and query_text:
            query_data = {
                "query_id": query_id,
                "query_heading": query_heading,
                "query_text": query_text
            }
            if not any(q.get('query_id') == query_id for q in query_map[criteria_key]["queries"]):
                query_map[criteria_key]["queries"].append(query_data)
        
        # Process by criteria type
        if criteria_type.lower() in ['gender', 'minimum_age', 'maximum_age']:
            if criteria_type not in output:
                output[criteria_type] = {
                    "criteria_text": detail.criteria_text,
                    "match": detail.match,
                    "match_reference": detail.match_reference,
                    "match_detail": detail.match_detail,
                    "exclusion_met": detail.exclusion_met,
                    "verified": detail.verified,
                    "notes": detail.notes,
                }
        
        elif criteria_type.lower() in ['inclusion', 'exclusion']:
            if criteria_type not in output:
                output[criteria_type] = []
            
            # Check if already added
            existing = next((item for item in output[criteria_type] if item['criteria_id'] == criteria_id), None)
            
            if not existing:
                idx[criteria_type] = idx.get(criteria_type, 0) + 1
                output[criteria_type].append({
                    "criteria_display_id": idx[criteria_type],
                    "criteria_id": criteria_id,
                    "criteria_text": detail.criteria_text,
                    "criteria_weight": get_criteria_weight_category(criteria_weight),  # Now using actual weight
                    "match": detail.match,
                    "match_reference": detail.match_reference,
                    "match_detail": detail.match_detail,
                    "exclusion_met": detail.exclusion_met,
                    "verified": detail.verified,
                    "notes": detail.notes,
                    "rating": detail.rating,
                    "feedback": detail.feedback,
                    "query_map": query_map[criteria_key]["query_map"],
                    "queries": query_map[criteria_key]["queries"]
                })
    
    # Sort and renumber inclusion/exclusion
    for criteria_type in ['inclusion', 'exclusion']:
        if criteria_type in output:
            output[criteria_type].sort(key=lambda x: x['criteria_id'])
            for idx_num, item in enumerate(output[criteria_type], 1):
                item['criteria_display_id'] = idx_num
    
    return StandardResponse(
        status=ResponseStatus.SUCCESS,
        message="Smart match details retrieved successfully" + (" and updated" if form.smart_match_details else ""),
        data=output
    )


async def handler(form: UpdateSmartMatchDetailsForm, db: DBSession):
    """
    Update smart match details (verified, notes, rating, feedback) and return comprehensive information.
    
    - Updates verification status, notes, ratings, and feedback for criteria
    - Recalculates smart match score if verification values changed (using actual criteria weights)
    - Returns complete smart match details with workflow information
    """
    try:
        return await update_smart_match_details(form, db)
            
    except SQLAlchemyError as dbe:
        logger.error(f"Database error updating smart match details: {str(dbe)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Database error occurred while updating smart match details"
        )
    except Exception as e:
        if isinstance(e, HTTPException):
            raise
        logger.error(f"Unexpected error updating smart match details: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="An error occurred updating smart match details"
        )


if __name__ == "__main__":
    from common.utils.utils_test import test_handler

    request = UpdateSmartMatchDetailsForm(
        user_id=47,
        org_id=1,
        trial_id=1,
        volunteer_id=76440,
        version_id=1,
        job_id=47,
        # smart_match_details=SmartMatchDetailsUpdateData(
        #     inclusion=[
        #         CriteriaUpdate(
        #             criteria_id=1,
        #             verified="met",
        #             notes="Patient meets this criterion"
        #         )
        #     ]
        # )
    )

    result = test_handler(handler, request, stage='dev')
    print(result)
