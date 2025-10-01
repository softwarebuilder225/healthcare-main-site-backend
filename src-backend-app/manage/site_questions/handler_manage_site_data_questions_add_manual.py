#!/usr/bin/env python3
# filepath: /Users/rohitbanga/Work/Kitsa/kitsa-main-site-backend/src-backend-app/manage/site_questions/handler_manage_site_data_questions_add_mannual.py
"""
Script to populate SiteDataQuestionGroups and SiteDataQuestionRegistry tables
from the Excel file. This uses the project's database connection patterns.
"""

from pydantic import BaseModel, Field
import pandas as pd
import logging
from pathlib import Path
from sqlalchemy.future import select

# Configure logging
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)

# Import database session management from your common modules
from common.db.dependencies import DBSession
from common.models.api_models import StandardResponse, ResponseStatus

# Import your models
from common.sqlalchemy_models.sites.site_data import (
    SiteDataQuestionGroups, 
    SiteDataQuestionRegistry
)

class UpsertSiteDataForm(BaseModel):
    """Request model for upserting site data questions from Excel file"""
    excel_file_path: str = Field(..., description="Path to the Excel file containing site data questions")
    
    model_config = {
        "json_schema_extra": {
            "example": {
                "excel_file_path": "/path/to/site_data_questions.xlsx"
            }
        }
    }

async def handler(form: UpsertSiteDataForm, db: DBSession):
    """Main handler function to upsert data into the database."""
    
    excel_file_path = Path(form.excel_file_path)
    
    if not excel_file_path.exists():
        logger.error(f"Excel file not found: {excel_file_path}")
        return StandardResponse(
            status=ResponseStatus.ERROR,
            message=f"Excel file not found: {excel_file_path}",
            data=None
        )
    
    try:
        # Read Excel file
        logger.info(f"Reading Excel file: {excel_file_path}")
        groups_df = pd.read_excel(excel_file_path, sheet_name='groups')
        questions_df = pd.read_excel(excel_file_path, sheet_name='questions')
        
        # Clean data
        groups_df = groups_df.fillna('')
        questions_df = questions_df.fillna('')
        
        # Strip whitespace
        for col in groups_df.select_dtypes(include=['object']).columns:
            groups_df[col] = groups_df[col].astype(str).str.strip()
        
        for col in questions_df.select_dtypes(include=['object']).columns:
            questions_df[col] = questions_df[col].astype(str).str.strip()
        
        logger.info(f"Loaded {len(groups_df)} groups and {len(questions_df)} questions")
        
        # Step 1: Fetch all existing groups and questions in one go
        logger.info("Fetching existing data...")
        groups_result = await db.execute(select(SiteDataQuestionGroups))
        existing_groups = {group.name: group for group in groups_result.scalars().all()}
        
        questions_result = await db.execute(select(SiteDataQuestionRegistry))
        existing_questions = {question.name: question for question in questions_result.scalars().all()}
        logger.info(f"Found {len(existing_groups)} existing groups and {len(existing_questions)} existing questions")
        
        # Step 2: Upsert Question Groups
        logger.info("Upserting question groups...")
        group_name_to_id = {}
        groups_to_add = []
        
        for idx, row in groups_df.iterrows():
            group_name = row['group_name']
            
            if group_name in existing_groups:
                # Update existing group
                existing_group = existing_groups[group_name]
                existing_group.label = row['group_label']
                existing_group.order = idx + 1
                existing_group.is_active = True
                existing_group.is_public = True
                group_name_to_id[group_name] = existing_group.id
                logger.info(f"Updated existing group: {group_name} (ID: {existing_group.id})")
            else:
                # Prepare new group for batch insert
                group = SiteDataQuestionGroups(
                    name=group_name,
                    label=row['group_label'],
                    order=idx + 1,
                    is_active=True,
                    is_public=True
                )
                groups_to_add.append(group)
                logger.info(f"Prepared new group for insertion: {group_name}")
        
        # Batch insert new groups
        if groups_to_add:
            for group in groups_to_add:
                db.add(group)
            await db.flush()  # Get the IDs
            for group in groups_to_add:
                group_name_to_id[group.name] = group.id
                logger.info(f"Added new group: {group.name} (ID: {group.id})")
        
        # Update group_name_to_id with existing groups
        for group_name, group in existing_groups.items():
            if group_name not in group_name_to_id:
                group_name_to_id[group_name] = group.id
        
        # Step 3: Upsert Questions
        logger.info("Upserting questions...")
        questions_to_add = []
        
        for idx, row in questions_df.iterrows():
            group_id = group_name_to_id.get(row['group_name'])
            if not group_id:
                logger.error(f"No group ID found for: {row['group_name']}")
                continue
            
            question_name = row['question_name']
            
            # Get field values from Excel
            form_field_type = row.get('form_field_type')
            answer_data_type = row.get('answer_data_type')
            is_required = row.get('is_required')
            default_value = row.get('default_value')
            allow_multiple = row.get('allow_multiple')
            allowed_values = row.get('allowed_values')
            is_active = row.get('is_active')
            
            if question_name in existing_questions:
                # Update existing question
                existing_question = existing_questions[question_name]
                existing_question.question_group_id = group_id
                existing_question.label = row['question_label']
                existing_question.order = int(row['question_order']) if row['question_order'] else 0
                existing_question.category = row['category']
                existing_question.subcategory = row.get('subcategory') or None
                
                # Only update these fields if they are provided in Excel
                if form_field_type:
                    existing_question.form_field_type = form_field_type
                if answer_data_type:
                    existing_question.answer_data_type = answer_data_type
                if is_required is not None:
                    existing_question.is_required = bool(is_required)
                if default_value is not None:
                    existing_question.default_value = default_value if isinstance(default_value, dict) else {}
                if allow_multiple is not None:
                    existing_question.allow_multiple = bool(allow_multiple)
                if allowed_values is not None:
                    existing_question.allowed_values = allowed_values if isinstance(allowed_values, dict) else {}
                if is_active is not None:
                    existing_question.is_active = bool(is_active)
                    
                logger.info(f"Updated existing question: {question_name}")
            else:
                # For new questions, provide defaults if not provided
                if not form_field_type:
                    form_field_type = 'text'
                if not answer_data_type:
                    answer_data_type = 'string'
                if is_required is None:
                    is_required = False
                if default_value is None:
                    default_value = {}
                if allow_multiple is None:
                    allow_multiple = False
                if allowed_values is None:
                    allowed_values = {}
                if is_active is None:
                    is_active = True
                
                # Prepare new question for batch insert
                question = SiteDataQuestionRegistry(
                    question_group_id=group_id,
                    name=question_name,
                    label=row['question_label'],
                    order=int(row['question_order']) if row['question_order'] else 0,
                    category=row['category'],
                    subcategory=row.get('subcategory') or None,
                    form_field_type=form_field_type,
                    answer_data_type=answer_data_type,
                    is_required=bool(is_required),
                    default_value=default_value if isinstance(default_value, dict) else {},
                    allow_multiple=bool(allow_multiple),
                    allowed_values=allowed_values if isinstance(allowed_values, dict) else {},
                    is_active=bool(is_active)
                )
                questions_to_add.append(question)
                logger.info(f"Prepared new question for insertion: {question_name}")
        
        # Batch insert new questions
        if questions_to_add:
            for question in questions_to_add:
                db.add(question)
            logger.info(f"Added {len(questions_to_add)} new questions")
        
        # Commit the transaction
        await db.commit()
        logger.info("Database upsert completed successfully!")
        
        return StandardResponse(
            status=ResponseStatus.SUCCESS,
            message="Site data questions upserted successfully",
            data={
                "groups_processed": len(groups_df),
                "questions_processed": len(questions_df),
                "new_groups_added": len(groups_to_add),
                "new_questions_added": len(questions_to_add)
            }
        )
        
    except Exception as e:
        logger.error(f"Error during database upsert: {e}")
        await db.rollback()
        return StandardResponse(
            status=ResponseStatus.ERROR,
            message=f"Error during database upsert: {str(e)}",
            data=None
        )


if __name__ == '__main__':
    from common.utils.utils_test import test_handler
    from pathlib import Path
    
    # Path to your Excel file (assumes it's in the same directory as this script)
    script_dir = Path(__file__).parent
    excel_file_path = script_dir / "site_data_questions.xlsx"
    
    request = UpsertSiteDataForm(
        excel_file_path=str(excel_file_path)
    )
    
    result = test_handler(handler, request, stage='dev')
    print(result)