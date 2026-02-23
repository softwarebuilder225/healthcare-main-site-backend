#!/usr/bin/env python3
"""
Handler for updating organization Q&A data using the hybrid approach.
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
from common.utils.config_settings import get_settings
from common.sqlalchemy_models.user.org import Organization
from common.sqlalchemy_models.user.org_data import OrgDataAnswerRegistry, OrgDataQuestionRegistry
from common.utils.util_user_permissions import check_org_admin_superadmin, check_kitsa_admin_superadmin

logger = logging.getLogger(__name__)

class UpdateOrgQAForm(BaseModel):
    """Organization Q&A update request model"""
    answers: Dict[str, Any] = Field(..., description="Dictionary of question_name: answer_value pairs")
    
    # System fields - will be set by the route handler
    user_id         : Optional[int] = Field(None, description="User ID making the request - Added by system")
    profile_id      : Optional[str] = Field(None, description="Profile ID - Added by system")
    active_org_id   : Optional[int] = Field(None, description="Active organization ID - Added by system")
    
    model_config = {
        "from_attributes": True,
        "json_schema_extra": {
            "example": {
                "user_id": 1,
                "org_id": 1,
                "answers": {
                    "site_overview": 1995,
                }
            }
        }
    }


def validate_answer_value(question: OrgDataQuestionRegistry, answer_value: Any) -> Dict[str, Any]:
    """
    Basic validation and formatting of answer value.
    Returns properly formatted value for storage in value_override.
    """
    if answer_value is None or answer_value == "" or answer_value == {}:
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
        # Guard against PostgreSQL B-tree index row size limit (~2704 bytes).
        # Byte length is checked (not character count) since UTF-8 chars can be 1-4 bytes.
        max_bytes = get_settings().PG_JSONB_INDEXED_VALUE_MAX_BYTES
        byte_length = len(answer_value.encode("utf-8"))
        if byte_length > max_bytes:
            logger.error(f"String answer for '{question.id}' exceeds {max_bytes} byte limit. Byte length: {byte_length}")
            raise ValueError(f"Answer for '{question.id}' is too long ({byte_length} bytes). Maximum allowed is {max_bytes} bytes.")
        
        return {"value": answer_value}
    
    # Default: wrap value (for json and other types)
    return {"value": answer_value}


async def handler(qa_data: UpdateOrgQAForm, db: DBSession):
    """
    Update/create Q&A information for an organization.
    Validates data based on question configuration.
    """
    try:
        user_id = qa_data.user_id
        active_org_id = qa_data.active_org_id
        profile_id = qa_data.profile_id

        # 1. Check if organization exists
        org_query = select(Organization).where(Organization.profile_id == profile_id)
        org_result = await db.execute(org_query)
        organization = org_result.scalars().first()

        if not organization:
            return StandardResponse(
                status=ResponseStatus.ERROR,
                message=f"Profile with ID {profile_id} not found",
                data=None
            )

        # 2. Check permissions (Kitsa admin or org admin)
        is_kitsa_admin_superadmin = await check_kitsa_admin_superadmin(user_id, db)
        
        if not is_kitsa_admin_superadmin:
            # Check if the user's active org matches the target organization
            if active_org_id != organization.id:
                return StandardResponse(
                    status=ResponseStatus.ERROR,
                    message=f"Organization does not have access to Organization profile with ID {profile_id}",
                    data=None
                )

            # Check user permissions - must be admin/superadmin of the organization
            has_permission = await check_org_admin_superadmin(user_id, active_org_id, db)
            
            if not has_permission:
                return StandardResponse(
                    status=ResponseStatus.ERROR,
                    message="You don't have permission to update organization Q&A information. Organization admin or superadmin role required.",
                    data=None
                )

        # 3. Get question details for validation
        question_names = list(qa_data.answers.keys())
        if not question_names:
            return StandardResponse(
                status=ResponseStatus.SUCCESS,
                message="No answers provided to update",
                data={"Org ID": organization.id, "updated_question_count": 0}
            )
        
        # Get full question details for validation
        questions_query = select(OrgDataQuestionRegistry).where(
            and_(
                OrgDataQuestionRegistry.id.in_(question_names),
                OrgDataQuestionRegistry.is_active == True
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
        validation_warnings = []
        
        for question_name, answer_value in qa_data.answers.items():
            question = questions[question_name]
            
            # Validate and format the answer
            try:
                formatted_value = validate_answer_value(question, answer_value)
            except ValueError as ve:
                return StandardResponse(
                    status=ResponseStatus.ERROR,
                    message=str(ve),
                    data={"question": question_name}
                )
            
            if formatted_value is None:
                validation_warnings.append(f"Skipped invalid value for {question_name}")
                continue
            
            # Use PostgreSQL UPSERT
            upsert_stmt = insert(OrgDataAnswerRegistry).values(
                org_id=organization.id,
                question_id=question.id,
                value_override=formatted_value,
                is_active=True
            )
            
            # On conflict, update only value_override
            upsert_stmt = upsert_stmt.on_conflict_do_update(
                index_elements=['org_id', 'question_id'],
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
            message="Organization Q&A information updated successfully",
            data={
                "org_id": organization.id,
                "profile_id": organization.profile_id,
                "updated_question_count": len(updated_answers),
                "updated_questions": updated_answers,
                "validation_warnings": validation_warnings if validation_warnings else None
            }
        )
        
    except SQLAlchemyError as dbe:
        await db.rollback()
        logger.error(f"Database error updating organization Q&A: {str(dbe)}")
        return StandardResponse(
            status=ResponseStatus.ERROR,
            message="Database error occurred while updating organization Q&A information",
            data=None
        )
    except Exception as e:
        await db.rollback()
        logger.error(f"Unexpected error updating organization Q&A: {str(e)}")
        return StandardResponse(
            status=ResponseStatus.ERROR,
            message=f"An error occurred while updating organization Q&A information: {str(e)}",
            data=None
        )


if __name__ == "__main__":
    from common.utils.utils_test import test_handler

    # Test with all question types from the schema
    request = UpdateOrgQAForm(
        user_id=43,
        profile_id="example-org",
        active_org_id=1,
        answers={
            "site_overview": "A leading clinical research site established in 1995.",
        }
    )
    
    result = test_handler(handler, request, stage='dev')
    print(result)