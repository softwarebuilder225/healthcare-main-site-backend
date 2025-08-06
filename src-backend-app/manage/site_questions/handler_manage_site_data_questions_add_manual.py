#!/usr/bin/env python3
# filepath: /Users/rohitbanga/Work/Kitsa/kitsa-main-site-backend/src-backend-app/manage/site_questions/handler_manage_site_data_questions_add_mannual.py
"""
Script to populate SiteDataQuestionGroups and SiteDataQuestionRegistry tables
from the Excel file. This uses the project's database connection patterns.
"""

import os
import pandas as pd
import logging
from pathlib import Path

# Configure logging
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)

# Import database session management from your common modules
from common.db.session import get_sync_session

# Import your models
from common.sqlalchemy_models.sites.site_data import (
    SiteDataQuestionGroups, 
    SiteDataQuestionRegistry
)

def populate_database():
    """Main function to populate the database."""
    
    # Path to your Excel file (assumes it's in the same directory as this script)
    script_dir = Path(__file__).parent
    excel_file_path = script_dir / "site_data_questions.xlsx"
    
    if not excel_file_path.exists():
        logger.error(f"Excel file not found: {excel_file_path}")
        return False
    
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
        
        # Use your project's database session pattern
        with get_sync_session() as session:
            
            # Step 1: Clear existing data
            logger.info("Clearing existing data...")
            session.query(SiteDataQuestionRegistry).delete()
            session.query(SiteDataQuestionGroups).delete()
            session.flush()  # Ensure deletions are committed before inserts
            
            # Step 2: Populate Question Groups
            logger.info("Populating question groups...")
            group_name_to_id = {}
            
            for idx, row in groups_df.iterrows():
                group = SiteDataQuestionGroups(
                    name=row['group_name'],
                    label=row['group_label'],
                    order=idx + 1,
                    is_active=True,
                    is_public=False
                )
                
                session.add(group)
                session.flush()  # Get the ID
                
                group_name_to_id[row['group_name']] = group.id
                logger.info(f"Added group: {row['group_name']} (ID: {group.id})")
            
            # Step 3: Populate Questions
            logger.info("Populating questions...")
            
            for idx, row in questions_df.iterrows():
                group_id = group_name_to_id.get(row['group_name'])
                if not group_id:
                    logger.error(f"No group ID found for: {row['group_name']}")
                    continue
                
                question = SiteDataQuestionRegistry(
                    question_group_id=group_id,
                    name=row['question_name'],
                    label=row['question_label'],
                    order=int(row['question_order']) if row['question_order'] else 0,
                    category=row['category'],
                    subcategory=row.get('subcategory') or None,
                    form_field_type=row['form_field_type'],
                    answer_data_type=row['answer_data_type'],
                    is_required=False,
                    default_value={},
                    allow_multiple=bool(row.get('allow_multiple', False)),
                    allowed_values={},
                    is_active=True
                )
                
                session.add(question)
                logger.info(f"Added question: {row['question_name']}")
            
            # Session will auto-commit due to context manager
            logger.info("Database population completed successfully!")
            return True
            
    except Exception as e:
        logger.error(f"Error during database population: {e}")
        return False


if __name__ == '__main__':
    success = populate_database()
    if success:
        print("✅ Database initialization completed successfully!")
        exit(0)
    else:
        print("❌ Database initialization failed!")
        exit(1)