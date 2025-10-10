import logging
import json
import os
from typing import List, Dict, Any
from pydantic import BaseModel, Field
from sqlalchemy import select, func
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.dialects.postgresql import insert

from common.db.dependencies import DBSession
from common.models.api_models import StandardResponse, ResponseStatus
from common.sqlalchemy_models.apps.app import AppList

logger = logging.getLogger(__name__)


class InitAppsForm(BaseModel):
    """Form for initializing apps from JSON file"""
    
    file_path: str = Field(
        default=None,
        description="Path to JSON file containing app data. If not provided, uses default init_apps.json"
    )


class InitAppsResponse(BaseModel):
    """Response model for app initialization"""
    
    total_processed: int = Field(..., description="Total number of apps processed")
    created: int = Field(..., description="Number of apps created")
    updated: int = Field(..., description="Number of apps updated")
    skipped: int = Field(..., description="Number of apps skipped")
    errors: List[str] = Field(default_factory=list, description="List of errors encountered")
    apps_processed: List[Dict[str, Any]] = Field(default_factory=list, description="Details of processed apps")


def load_apps_data(file_path: str = None) -> List[Dict[str, Any]]:
    """Load apps data from JSON file"""
    if file_path is None:
        # Use default file path relative to this handler
        current_dir = os.path.dirname(os.path.abspath(__file__))
        file_path = os.path.join(current_dir, "init_apps.json")
    
    if not os.path.exists(file_path):
        raise FileNotFoundError(f"Apps data file not found: {file_path}")
    
    try:
        with open(file_path, 'r', encoding='utf-8') as f:
            apps_data = json.load(f)
        
        if not isinstance(apps_data, list):
            raise ValueError("Apps data must be a list of app objects")
        
        return apps_data
    except json.JSONDecodeError as e:
        raise ValueError(f"Invalid JSON in apps data file: {str(e)}")


async def upsert_app(app_data: Dict[str, Any], db: DBSession) -> tuple[str, Dict[str, Any]]:
    """
    Upsert a single app into the database
    
    Returns:
        tuple: (action, app_info) where action is 'created', 'updated', or 'skipped'
    """
    app_uq_name_id = app_data.get('app_uq_name_id')
    if not app_uq_name_id:
        raise ValueError("app_uq_name_id is required for each app")
    
    # Check if app already exists (case-insensitive)
    existing_app_query = select(AppList).where(
        func.lower(AppList.app_uq_name_id) == func.lower(app_uq_name_id)
    )
    existing_app_result = await db.execute(existing_app_query)
    existing_app = existing_app_result.scalar_one_or_none()
    
    app_info = {
        "app_uq_name_id": app_uq_name_id,
        "name": app_data.get('name', ''),
        "id": None
    }
    
    if existing_app:
        # Update existing app with non-null values from JSON
        updated = False
        for key, value in app_data.items():
            if key != 'id' and value is not None and hasattr(existing_app, key):
                setattr(existing_app, key, value)
                updated = True
        
        app_info["id"] = existing_app.id
        return "updated" if updated else "skipped", app_info
    else:
        # Create new app
        app_data_clean = {k: v for k, v in app_data.items() if k != 'id'}
        new_app = AppList(**app_data_clean)
        db.add(new_app)
        await db.flush()  # Flush to get the ID
        
        app_info["id"] = new_app.id
        return "created", app_info


async def handler(form: InitAppsForm, db: DBSession) -> StandardResponse:
    """Initialize apps from JSON file with upsert functionality"""
    try:
        # Load apps data
        try:
            apps_data = load_apps_data(form.file_path)
        except (FileNotFoundError, ValueError) as e:
            return StandardResponse(
                status=ResponseStatus.ERROR,
                message=f"Failed to load apps data: {str(e)}",
                data=None
            )
        
        if not apps_data:
            return StandardResponse(
                status=ResponseStatus.ERROR,
                message="No apps data found in file",
                data=None
            )
        
        # Initialize counters
        total_processed = 0
        created_count = 0
        updated_count = 0
        skipped_count = 0
        errors = []
        apps_processed = []
        
        # Process each app
        for app_data in apps_data:
            try:
                total_processed += 1
                action, app_info = await upsert_app(app_data, db)
                
                if action == "created":
                    created_count += 1
                elif action == "updated":
                    updated_count += 1
                elif action == "skipped":
                    skipped_count += 1
                
                app_info["action"] = action
                apps_processed.append(app_info)
                
                logger.info(f"App {action}: {app_info['app_uq_name_id']} - {app_info['name']}")
                
            except Exception as e:
                error_msg = f"Error processing app {app_data.get('app_uq_name_id', 'unknown')}: {str(e)}"
                errors.append(error_msg)
                logger.error(error_msg)
                continue
        
        # Commit all changes
        await db.commit()
        
        response = InitAppsResponse(
            total_processed=total_processed,
            created=created_count,
            updated=updated_count,
            skipped=skipped_count,
            errors=errors,
            apps_processed=apps_processed
        )
        
        success_msg = f"Apps initialization completed: {created_count} created, {updated_count} updated, {skipped_count} skipped"
        if errors:
            success_msg += f", {len(errors)} errors"
        
        logger.info(success_msg)
        
        return StandardResponse(
            status=ResponseStatus.SUCCESS if not errors else ResponseStatus.PARTIAL_SUCCESS,
            message=success_msg,
            data=response.model_dump()
        )
        
    except SQLAlchemyError as dbe:
        await db.rollback()
        logger.error(f"Database error during apps initialization: {str(dbe)}")
        return StandardResponse(
            status=ResponseStatus.ERROR,
            message="Database error occurred during apps initialization",
            data=None
        )
    except Exception as e:
        await db.rollback()
        logger.error(f"Unexpected error during apps initialization: {str(e)}")
        return StandardResponse(
            status=ResponseStatus.ERROR,
            message="An unexpected error occurred during apps initialization",
            data=None
        )


# Test handler
if __name__ == "__main__":
    import os
    os.environ['STAGE'] = 'prd'
    from common.utils.utils_test import test_handler
    
    form = InitAppsForm()
    print("Testing apps initialization...")
    result = test_handler(handler, form, stage='prd')
    print(result)