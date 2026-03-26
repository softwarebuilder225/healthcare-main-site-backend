#!/usr/bin/env python3
"""
Handler for updating site Q&A data using the hybrid approach.
Handles structured, semi-structured, and flexible data appropriately.
"""

import logging
from pydantic import BaseModel, Field
from typing import Optional, Dict, Any, List
from sqlalchemy.future import select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy import and_
from sqlalchemy.dialects.postgresql import insert

from common.db.dependencies import DBSession
from common.models.api_models import StandardResponse, ResponseStatus
from common.sqlalchemy_models.sites.site import KitsaSite, OrganizationSiteAssociation
from common.sqlalchemy_models.sites.site_data import SiteDataAnswerRegistry, SiteDataQuestionRegistry
from common.utils.util_user_permissions import check_org_admin_superadmin, check_kitsa_admin_superadmin

logger = logging.getLogger(__name__)

class UpdateSiteQAForm(BaseModel):
    """Site Q&A update request model"""
    answers: Dict[str, Any] = Field(..., description="Dictionary of question_name: answer_value pairs")
    
    # System fields - will be set by the route handler
    user_id: Optional[int] = Field(None, description="User ID making the request - Added by system")
    site_id: Optional[int] = Field(None, description="Site ID to update Q&A for - Added by system")
    active_org_id: Optional[int] = Field(None, description="Active organization ID - Added by system")
    profile_id: Optional[str] = Field(None, description="Profile ID of the site to update Q&A for - Added by system")
    
    model_config = {
        "from_attributes": True,
        "json_schema_extra": {
            "example": {
                "answers": {
                    "year_established": 1995,
                    "site_overview": "Leading research center",
                    "total_team": 24,
                    "total_pi": 9,
                    "total_crc": 15,
                    "languages_spoken": {
                        "standard": ["English", "Spanish"],
                        "custom": ["American Sign Language"]
                    },
                    "therapeutic_areas_primary": ["oncology", "cardiology"],
                    "phase_capabilities": ["phase_1", "phase_2"],
                    "phase_1_unit": True,
                    "total_beds": 234,
                    "exam_rooms": 12
                }
            }
        }
    }


# Sentinel object to signal that a field's value_override should be cleared
_CLEAR_VALUE = object()


def validate_answer_value(question: SiteDataQuestionRegistry, answer_value: Any) -> Dict[str, Any]:
    """
    Basic validation and formatting of answer value.
    Returns properly formatted value for storage in value_override.
    Returns _CLEAR_VALUE sentinel when the field should be cleared (None or "").
    Returns None when the value is invalid and should be skipped.
    """
    # None or empty string = explicit request to clear the override value
    if answer_value is None or answer_value == "":
        return _CLEAR_VALUE

    # Empty dict = no meaningful value provided, skip
    if answer_value == {}:
        return None
    
    # For multiselect_with_other format (JSON with standard/custom)
    if question.form_field_type and question.form_field_type.value == "multiselect_with_other":
        if isinstance(answer_value, dict):
            # Validate that only 'standard' and 'custom' keys are present
            allowed_keys = {"standard", "custom"}
            provided_keys = set(answer_value.keys())
            invalid_keys = provided_keys - allowed_keys
            
            if invalid_keys:
                logger.warning(f"Invalid keys {invalid_keys} in multiselect_with_other for {question.id}. Only 'standard' and 'custom' are allowed.")
                return None
            
            # Ensure standard and custom are lists if present
            if "standard" in answer_value and not isinstance(answer_value["standard"], list):
                logger.warning(f"'standard' must be a list for {question.id}")
                return None
            
            if "custom" in answer_value and not isinstance(answer_value["custom"], list):
                logger.warning(f"'custom' must be a list for {question.id}")
                return None
            
            # Validate standard values against allowed options
            if "standard" in answer_value and question.allowed_values and "options" in question.allowed_values:
                options = question.allowed_values["options"]
                if options and isinstance(options[0], dict):
                    valid_values = [opt["value"] for opt in options]
                else:
                    valid_values = options
                
                invalid_standard_values = [v for v in answer_value["standard"] if v not in valid_values]
                if invalid_standard_values:
                    logger.warning(f"Invalid standard values {invalid_standard_values} for {question.id}. Allowed values: {valid_values}")
                    return None
            
            return {"value": answer_value}
        else:
            logger.warning(f"multiselect_with_other expects dict with 'standard' and 'custom' keys for {question.id}, got {type(answer_value)}")
            return None
    
    # For array types (regular multiselect) - must be a list
    if question.answer_data_type and question.answer_data_type.value == "array":
        if not isinstance(answer_value, list):
            logger.warning(f"Array type expected for {question.id}, got {type(answer_value)}")
            return None
        
        # Validate against allowed values for regular multiselect
        if question.allowed_values and "options" in question.allowed_values:
            options = question.allowed_values["options"]
            
            # Extract valid values based on option format
            if options and isinstance(options[0], dict):
                valid_values = [opt["value"] for opt in options]
            else:
                valid_values = options
            
            # Check if all values are valid
            invalid_values = [v for v in answer_value if v not in valid_values]
            if invalid_values:
                logger.warning(f"Invalid values {invalid_values} for {question.id}. Allowed values: {valid_values}")
                return None
        
        return {"value": answer_value}
    
    # For boolean type
    if question.answer_data_type and question.answer_data_type.value == "boolean":
        if isinstance(answer_value, bool):
            return {"value": answer_value}
        # Convert string to boolean
        if isinstance(answer_value, str):
            return {"value": answer_value.lower() in ["true", "yes", "1"]}
        # Reject other types
        logger.warning(f"Boolean type expected for {question.id}, got {type(answer_value)}")
        return None
    
    # For integer/number types
    if question.answer_data_type and question.answer_data_type.value in ["integer", "float"]:
        # Check if it's already the correct numeric type
        if question.answer_data_type.value == "integer":
            if isinstance(answer_value, bool):
                # Reject boolean as integer
                logger.warning(f"Integer type expected for {question.id}, got boolean")
                return None
            if isinstance(answer_value, int):
                return {"value": answer_value}
        else:  # float
            if isinstance(answer_value, (int, float)) and not isinstance(answer_value, bool):
                return {"value": float(answer_value)}
        
        # Try to convert from string
        try:
            if question.answer_data_type.value == "integer":
                return {"value": int(answer_value)}
            else:
                return {"value": float(answer_value)}
        except (ValueError, TypeError):
            logger.warning(f"Invalid number format for {question.id}: {answer_value}")
            return None
    
    # For string/text types
    if question.answer_data_type and question.answer_data_type.value == "string":
        if not isinstance(answer_value, str):
            logger.warning(f"String type expected for {question.id}, got {type(answer_value)}")
            # Try to convert to string
            try:
                return {"value": str(answer_value)}
            except:
                return None
        return {"value": answer_value}
    
    # Default: wrap value (for json and other types)
    return {"value": answer_value}


async def handler(qa_data: UpdateSiteQAForm, db: DBSession):
    """
    Update/create Q&A information for a site.
    Validates data based on question configuration.
    """
    try:
        user_id = qa_data.user_id
        profile_id = qa_data.profile_id
        active_org_id = qa_data.active_org_id

        # 1. Check if site exists
        site_query = select(KitsaSite).where(KitsaSite.profile_id == profile_id)
        site_result = await db.execute(site_query)
        site = site_result.scalars().first()
        
        if not site:
            return StandardResponse(
                status=ResponseStatus.ERROR,
                message=f"Site with profile ID {profile_id} not found",
                data=None
            )

        # 2. Check permissions (Kitsa admin or org admin)
        is_kitsa_admin_superadmin = await check_kitsa_admin_superadmin(user_id, db)
        
        if not is_kitsa_admin_superadmin:
            # Check organization-site association and permissions
            org_site_query = select(OrganizationSiteAssociation).where(
                and_(
                    OrganizationSiteAssociation.org_id == active_org_id,
                    OrganizationSiteAssociation.site_id == site.id
                )
            )
            org_site_result = await db.execute(org_site_query)
            org_site_association = org_site_result.scalars().first()
            
            if not org_site_association:
                return StandardResponse(
                    status=ResponseStatus.ERROR,
                    message=f"Organization does not have access to site with ID {site.id}",
                    data=None
                )

            has_permission = await check_org_admin_superadmin(user_id, active_org_id, db)
            
            if not has_permission:
                return StandardResponse(
                    status=ResponseStatus.ERROR,
                    message="You don't have permission to update site Q&A information. Organization admin or superadmin role required.",
                    data=None
                )

        # 3. Get question details for validation
        question_names = list(qa_data.answers.keys())
        if not question_names:
            return StandardResponse(
                status=ResponseStatus.SUCCESS,
                message="No answers provided to update",
                data={"site_id": site.id, "updated_question_count": 0}
            )
        
        # Get full question details for validation
        questions_query = select(SiteDataQuestionRegistry).where(
            and_(
                SiteDataQuestionRegistry.id.in_(question_names),
                SiteDataQuestionRegistry.is_active == True
            )
        )
        questions_result = await db.execute(questions_query)
        questions = {q.id: q for q in questions_result.scalars().all()}
        
        # Check for invalid question names
        invalid_question_names = set(question_names) - set(questions.keys())
        if invalid_question_names:
            return StandardResponse(
                status=ResponseStatus.ERROR,
                message=f"Invalid question names: {list(invalid_question_names)}",
                data={"invalid_questions": list(invalid_question_names)}
            )

        # 4. Process and validate each answer
        updated_answers = []
        cleared_answers = []
        validation_warnings = []
        
        for question_name, answer_value in qa_data.answers.items():
            question = questions[question_name]
            
            # Validate and format the answer
            formatted_value = validate_answer_value(question, answer_value)
            
            if formatted_value is _CLEAR_VALUE:
                # Clear value_override by resetting it to empty JSONB
                clear_stmt = insert(SiteDataAnswerRegistry).values(
                    site_id=site.id,
                    question_id=question.id,
                    value_override={},
                    is_active=True
                )
                clear_stmt = clear_stmt.on_conflict_do_update(
                    index_elements=['site_id', 'question_id'],
                    set_={'value_override': {}}
                )
                await db.execute(clear_stmt)
                cleared_answers.append({
                    "question_name": question_name,
                    "question_id": question.id
                })
                continue

            if formatted_value is None:
                validation_warnings.append(f"Skipped invalid value for {question_name}")
                continue
            
            # Use PostgreSQL UPSERT
            upsert_stmt = insert(SiteDataAnswerRegistry).values(
                site_id=site.id,
                question_id=question.id,
                value_override=formatted_value,
                is_active=True
            )
            
            # On conflict, update only value_override
            upsert_stmt = upsert_stmt.on_conflict_do_update(
                index_elements=['site_id', 'question_id'],
                set_={'value_override': formatted_value}
            )
            
            await db.execute(upsert_stmt)
            updated_answers.append({
                "question_name": question_name,
                "question_id": question.id
            })

        await db.commit()

        # 5. Return success response with summary
        return StandardResponse(
            status=ResponseStatus.SUCCESS,
            message="Site Q&A information updated successfully",
            data={
                "site_id": site.id,
                "profile_id": site.profile_id,
                "updated_question_count": len(updated_answers),
                "updated_questions": updated_answers,
                "cleared_question_count": len(cleared_answers),
                "cleared_questions": cleared_answers if cleared_answers else None,
                "validation_warnings": validation_warnings if validation_warnings else None
            }
        )
        
    except SQLAlchemyError as dbe:
        await db.rollback()
        logger.error(f"Database error updating site Q&A: {str(dbe)}")
        return StandardResponse(
            status=ResponseStatus.ERROR,
            message="Database error occurred while updating site Q&A information",
            data=None
        )
    except Exception as e:
        await db.rollback()
        logger.error(f"Unexpected error updating site Q&A: {str(e)}")
        return StandardResponse(
            status=ResponseStatus.ERROR,
            message=f"An error occurred while updating site Q&A information: {str(e)}",
            data=None
        )


if __name__ == "__main__":
    from common.utils.utils_test import test_handler

    # Test with all question types from the schema
    request = UpdateSiteQAForm(
        user_id=55,
        site_id=1700,
        active_org_id=1,
        answers={
            # Basic Information Group
            "year_established": 1995,
            "site_overview": "Leading academic medical center with over 25 years of clinical research excellence",
            
            # Team & Expertise Group
            "total_team": 10,
            "total_pi": 10,
            "total_crc": 12,
            "languages_spoken": {
                "standard": ["english", "mandarin"],
                "custom": ["American Sign Language", "Haitian Creole"]
            },
            
            # Therapeutic Experience Group
            "therapeutic_areas_primary": ["oncology", "cardiology", "neurology"],
            "therapeutic_areas_additional": "Specialized in neuro-oncology with focus on glioblastoma and brain metastases. Also conducting research in pediatric oncology.",
            "patient_populations_served": ["pediatric", "adult", "geriatric"],
            
            # Phase Capabilities Group
            "phase_capabilities": ["phase_1", "phase_2", "phase_3", 'phase_4'],
            "phase_1_unit": True,
            
            # Additional Capabilities Group
            "additional_capabilities": {
                "standard": ["24_7_emergency_support", "multi_language_support", "biomarker_laboratory"],
                "custom": ["Dedicated patient navigation program", "AI-powered trial matching system"]
            },
            
            # Essential Capabilities Group
            "essential_capabilities": {
                "standard": ["gcp_certified_staff", "dedicated_research_space", "onsite_pharmacy"],
                "custom": ["24/7 research pharmacy with compounding capabilities"]
            },
            
            # Infrastructure Group
            "total_beds": 234,
            "research_space_sqft": 22000,
            "exam_rooms": 12,
            "infusion_chairs": 22,
            
            # Imaging Equipment Group
            "imaging_equipment_standard": {
                "standard": ["mri", "ct_scan", "pet_ct", "ultrasound"],
                "custom": ["3T MRI - Siemens Prisma", "256-slice CT - GE Revolution"]
            },
            
            # Laboratory Capabilities Group
            "lab_capabilities": {
                "standard": ["flow_cytometry", "pcr", "elisa", "cell_culture"],
                "custom": ["Single-cell RNA sequencing", "CRISPR screening"]
            },
            "lab_certifications": ["cap", "clia"],
            "onsite_lab": True,
            "parking_options": {
                "standard": ["paid_parking_garage", "on_site_parking"]
            },
            "amenities_available": {
                "standard": ["restroom", "gender_neutral_restroom", "nursing_room"]
            },
            "accessibility_features": {
                "standard": ["wheelchair_accessible_entrance", "wheelchair_accessible_parking_lot", "wheelchair_accessible_restroom"]
            },
            "facebook_page_url": "https://www.facebook.com/YourSitePage"
        }
    )
    
    result = test_handler(handler, request, stage='dev')
    print(result)