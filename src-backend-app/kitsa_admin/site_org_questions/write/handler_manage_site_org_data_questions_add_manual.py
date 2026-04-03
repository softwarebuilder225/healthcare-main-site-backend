#!/usr/bin/env python3
"""
Updated handler for the hybrid approach to site and org data questions.
Includes support for different tiers and enhanced data validation.
"""

from pydantic import BaseModel, Field, validator
import pandas as pd
import logging
import json
from pathlib import Path
from sqlalchemy.future import select
from typing import Optional, Dict, Any, List
from enum import Enum

# Configure logging
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)

# Import database session management from your common modules
from common.db.dependencies import DBSession
from common.models.api_models import StandardResponse, ResponseStatus

# Import your models for Site Data
from common.sqlalchemy_models.sites.site_data import (
    SiteDataQuestionGroups, 
    SiteDataQuestionRegistry
)
from common.sqlalchemy_models.sites.enums import QuestionFormFieldType, QuestionDataType

# Import your models for Org Data
from common.sqlalchemy_models.user.org_data import (
    OrgDataQuestionGroups,
    OrgDataQuestionRegistry
)

from common.sqlalchemy_models.user.user_data import UserDataQuestionGroups, UserDataQuestionRegistry


class UpsertSiteOrgDataForm(BaseModel):
    """Request model for upserting site and org data questions from Excel file"""
    excel_file_path: str = Field(..., description="Path to the Excel file containing site and org data questions")
    validate_tiers: bool = Field(default=True, description="Whether to validate tier assignments")
    
    model_config = {
        "json_schema_extra": {
            "example": {
                "excel_file_path": "/path/to/site_org_data_questions.xlsx",
                "validate_tiers": True
            }
        }
    }


def parse_json_field(value: Any) -> Dict:
    """
    Parse a JSON field from Excel, handling various input formats.
    """
    if pd.isna(value) or value == '':
        return {}
    
    if isinstance(value, dict):
        return value
    
    if isinstance(value, str):
        try:
            # Try to parse as JSON
            return json.loads(value)
        except json.JSONDecodeError:
            # If it's not valid JSON, return as a simple dict
            logger.warning(f"Could not parse JSON: {value}")
            return {"value": value}
    
    return {}


async def _process_data(
    db: DBSession,
    groups_df: pd.DataFrame,
    questions_df: pd.DataFrame,
    group_model,
    question_model,
    data_type: str
) -> Dict[str, Any]:
    """
    Helper function to process groups and questions for either site or org data.
    
    Args:
        db: Database session
        groups_df: DataFrame containing group data
        questions_df: DataFrame containing questions data
        group_model: SQLAlchemy model for groups (SiteDataQuestionGroups or OrgDataQuestionGroups)
        question_model: SQLAlchemy model for questions (SiteDataQuestionRegistry or OrgDataQuestionRegistry)
        data_type: String identifier ("site", "org" or "user") for logging purposes
    
    Returns:
        Dictionary with summary statistics
    """
    # Step 1: Fetch all existing groups and questions
    logger.info(f"Fetching existing {data_type} data...")
    groups_result = await db.execute(select(group_model))
    existing_groups = {group.name: group for group in groups_result.scalars().all()}
    
    questions_result = await db.execute(select(question_model))
    existing_questions = {question.id: question for question in questions_result.scalars().all()}
    logger.info(f"Found {len(existing_groups)} existing {data_type} groups and {len(existing_questions)} existing {data_type} questions")
    
    # Step 2: Upsert Question Groups
    logger.info(f"Upserting {data_type} question groups...")
    group_name_to_id = {}
    groups_to_add = []
    groups_updated = 0
    
    for idx, row in groups_df.iterrows():
        group_name = row['group_name']
        
        if group_name in existing_groups:
            # Update existing group
            existing_group = existing_groups[group_name]
            existing_group.label = row['group_label']
            group_name_to_id[group_name] = existing_group.id
            groups_updated += 1
            logger.debug(f"Updated existing {data_type} group: {group_name}")
        else:
            # Prepare new group for batch insert
            group = group_model(
                name=group_name,
                label=row['group_label'],
                order=idx + 1,
                is_active=True,
                is_public=True
            )
            groups_to_add.append(group)
            logger.debug(f"Prepared new {data_type} group: {group_name}")
    
    # Batch insert new groups
    if groups_to_add:
        for group in groups_to_add:
            db.add(group)
        await db.flush()  # Get the IDs
        for group in groups_to_add:
            group_name_to_id[group.name] = group.id
            logger.info(f"Added new {data_type} group: {group.name} (ID: {group.id})")
    
    # Update group_name_to_id with existing groups
    for group_name, group in existing_groups.items():
        if group_name not in group_name_to_id:
            group_name_to_id[group_name] = group.id
    
    # Step 3: Upsert Questions with enhanced metadata
    logger.info(f"Upserting {data_type} questions with hybrid approach metadata...")
    questions_to_add = []
    questions_updated = 0
    
    for idx, row in questions_df.iterrows():
        group_id = group_name_to_id.get(row['group_name'])
        if not group_id:
            logger.error(f"No group ID found for: {row['group_name']}")
            continue
        
        question_id = row['question_id']
        
        # Parse complex fields
        allowed_values = parse_json_field(row.get('allowed_values', ''))
        default_value = parse_json_field(row.get('default_value', ''))
        
        # Handle boolean fields properly
        is_required = row.get('is_required')
        if pd.isna(is_required) or is_required == '':
            is_required = False
        else:
            is_required = bool(is_required)
        
        allow_multiple = row.get('allow_multiple')
        if pd.isna(allow_multiple) or allow_multiple == '':
            allow_multiple = None
        elif isinstance(allow_multiple, str):
            # Handle string values like '1.0', 'true', 'false'
            if allow_multiple.lower() in ['true', 'x', '1', '1.0', 'yes']:
                allow_multiple = True
            elif allow_multiple.lower() in ['false', 'no', '0', '0.0']:
                allow_multiple = False
            else:
                allow_multiple = None
        
        is_active = row.get('is_active')
        if pd.isna(is_active) or is_active == '':
            is_active = True
        else:
            is_active = bool(is_active)
        
        # Handle form field type enum
        form_field_type = row.get('form_field_type')
        if form_field_type and not pd.isna(form_field_type) and form_field_type != '':
            try:
                # Validate enum value
                if hasattr(QuestionFormFieldType, form_field_type):
                    form_field_type = QuestionFormFieldType[form_field_type]
                else:
                    logger.warning(f"Invalid form_field_type '{form_field_type}' for {question_id}")
                    form_field_type = None
            except:
                form_field_type = None
        else:
            form_field_type = None
        
        # Handle answer data type enum
        answer_data_type = row.get('answer_data_type')
        if answer_data_type and not pd.isna(answer_data_type) and answer_data_type != '':
            try:
                if hasattr(QuestionDataType, answer_data_type):
                    answer_data_type = QuestionDataType[answer_data_type]
                else:
                    logger.warning(f"Invalid answer_data_type '{answer_data_type}' for {question_id}")
                    answer_data_type = None
            except:
                answer_data_type = None
        else:
            answer_data_type = None
        
        if question_id in existing_questions:
            # Update existing question
            existing_question = existing_questions[question_id]
            existing_question.question_group_id = group_id
            existing_question.label = row['question_label']
            existing_question.order = int(row.get('question_order', 0))
            existing_question.category = row['category']
            existing_question.subcategory = row.get('subcategory') or None
            existing_question.form_field_type = form_field_type
            existing_question.answer_data_type = answer_data_type
            existing_question.is_required = is_required
            existing_question.default_value = default_value
            existing_question.allow_multiple = allow_multiple
            existing_question.allowed_values = allowed_values
            existing_question.is_active = is_active
            
            questions_updated += 1
            logger.debug(f"Updated existing {data_type} question: {question_id}")
        else:
            # Create new question
            question = question_model(
                question_group_id=group_id,
                id=question_id,
                label=row['question_label'],
                order=int(row.get('question_order', 0)),
                category=row['category'],
                subcategory=row.get('subcategory') or None,
                form_field_type=form_field_type,
                answer_data_type=answer_data_type,
                is_required=is_required,
                default_value=default_value,
                allow_multiple=allow_multiple,
                allowed_values=allowed_values,
                is_active=is_active
            )
            questions_to_add.append(question)
            logger.debug(f"Prepared new {data_type} question: {question_id}")
    
    # Batch insert new questions
    if questions_to_add:
        for question in questions_to_add:
            db.add(question)
        logger.info(f"Added {len(questions_to_add)} new {data_type} questions")
    
    # Return summary statistics
    return {
        "groups": {
            "total_processed": len(groups_df),
            "new_added": len(groups_to_add),
            "updated": groups_updated
        },
        "questions": {
            "total_processed": len(questions_df),
            "new_added": len(questions_to_add),
            "updated": questions_updated,
        }
    }


async def handler(form: UpsertSiteOrgDataForm, db: DBSession):
    """Main handler function to upsert site and org data into the database with hybrid approach support."""
    
    excel_file_path = Path(form.excel_file_path)
    
    if not excel_file_path.exists():
        logger.error(f"Excel file not found: {excel_file_path}")
        return StandardResponse(
            status=ResponseStatus.ERROR,
            message=f"Excel file not found: {excel_file_path}",
            data=None
        )
    
    try:
        # Read Excel file with all sheets
        logger.info(f"Reading Excel file: {excel_file_path}")
        site_groups_df = pd.read_excel(excel_file_path, sheet_name='site_groups')
        site_questions_df = pd.read_excel(excel_file_path, sheet_name='site_questions')
        org_groups_df = pd.read_excel(excel_file_path, sheet_name='org_groups')
        org_questions_df = pd.read_excel(excel_file_path, sheet_name='org_questions')
        user_groups_df = pd.read_excel(excel_file_path, sheet_name='user_groups')
        user_questions_df = pd.read_excel(excel_file_path, sheet_name='user_questions')
        
        # Clean data for all dataframes
        for df in [site_groups_df, site_questions_df, org_groups_df, org_questions_df]:
            # Fill NaN values only for object (string) columns
            for col in df.select_dtypes(include=['object']).columns:
                df[col] = df[col].fillna('')
                # Strip whitespace
                df[col] = df[col].astype(str).str.strip()
        
        logger.info(f"Loaded {len(site_groups_df)} site groups, {len(site_questions_df)} site questions, "
                   f"{len(org_groups_df)} org groups, and {len(org_questions_df)} org questions")
        
        # Process Site Data
        site_summary = await _process_data(
            db=db,
            groups_df=site_groups_df,
            questions_df=site_questions_df,
            group_model=SiteDataQuestionGroups,
            question_model=SiteDataQuestionRegistry,
            data_type="site"
        )
        
        # Process Org Data
        org_summary = await _process_data(
            db=db,
            groups_df=org_groups_df,
            questions_df=org_questions_df,
            group_model=OrgDataQuestionGroups,
            question_model=OrgDataQuestionRegistry,
            data_type="org"
        )

        # Process User Data
        user_summary = await _process_data(
            db=db,
            groups_df=user_groups_df,
            questions_df=user_questions_df,
            group_model=UserDataQuestionGroups,
            question_model=UserDataQuestionRegistry,
            data_type="user"
        )
        
        # Commit the transaction
        await db.commit()
        logger.info("Database upsert completed successfully!")
        
        # Prepare summary statistics
        summary_data = {
            "site_data": site_summary,
            "org_data": org_summary,
            "user_data": user_summary,
        }
        
        return StandardResponse(
            status=ResponseStatus.SUCCESS,
            message="Site and Org data questions upserted successfully with hybrid approach",
            data=summary_data
        )
        
    except Exception as e:
        logger.error(f"Error during database upsert: {e}", exc_info=True)
        await db.rollback()
        return StandardResponse(
            status=ResponseStatus.ERROR,
            message=f"Error during database upsert: {str(e)}",
            data=None
        )


if __name__ == '__main__':
    import os
    os.environ["STAGE"] = "dev"


    from common.utils.utils_test import test_handler
    from pathlib import Path
    
    # Path to your Excel file
    script_dir = Path(__file__).parent
    excel_file_path = script_dir / "site_org_data_questions.xlsx"
    
    request = UpsertSiteOrgDataForm(
        excel_file_path=str(excel_file_path),
        validate_tiers=True
    )
    
    result = test_handler(handler, request, stage='dev', db='m')
    
    # Convert the StandardResponse to a dictionary for JSON serialization
    if hasattr(result, 'model_dump'):
        print(json.dumps(result.model_dump(), indent=2))
    else:
        print(result)
