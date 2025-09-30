import logging
from typing import List, Optional, Dict, Any
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import select, func
from sqlalchemy.exc import SQLAlchemyError

from common.db.dependencies import DBSession
from common.models.api_models import StandardResponse, ResponseStatus
from common.sqlalchemy_models.apps.app import AppList

logger = logging.getLogger(__name__)


class AddAppForm(BaseModel):
    """Form for creating a new app"""
    
    app_uq_name_id: str = Field(..., min_length=1, max_length=50, description="Unique app identifier")
    name: str = Field(..., min_length=1, max_length=255, description="App name")
    description: Optional[str] = Field(None, description="App description")
    category: List[str] = Field(default_factory=list, description="App categories")
    type: List[str] = Field(default_factory=list, description="App types")
    vendor: Optional[str] = Field(None, max_length=255, description="Vendor name")
    vendor_website: Optional[str] = Field(None, max_length=512, description="Vendor website")
    documentation_url: Optional[str] = Field(None, max_length=512, description="Documentation URL")
    support_email: Optional[str] = Field(None, max_length=255, description="Support email")
    support_phone: Optional[str] = Field(None, max_length=50, description="Support phone")
    version: Optional[str] = Field(None, max_length=50, description="App version")
    is_featured: bool = Field(False, description="Whether the app is featured")
    is_active: bool = Field(True, description="Whether the app is active")
    is_verified: bool = Field(False, description="Whether the app is verified")
    pricing_model: Dict[str, Any] = Field(default_factory=dict, description="Pricing model information")
    app_info: Dict[str, Any] = Field(default_factory=dict, description="App information")
    app_config: Dict[str, Any] = Field(default_factory=dict, description="App configuration")

    @field_validator('app_uq_name_id')
    @classmethod
    def validate_app_uq_name_id(cls, v: str) -> str:
        """Convert app_uq_name_id to lowercase"""
        return v.lower().strip() if v else v

    model_config = {
        "json_schema_extra": {
            "example": {
                "app_uq_name_id": "epic_mychart",
                "name": "Epic MyChart",
                "description": "Patient portal for accessing medical records and communicating with healthcare providers",
                "category": ["EHR", "Patient Portal", "Clinical"],
                "type": ["Software", "Web Application"],
                "vendor": "Epic Systems",
                "vendor_website": "https://www.epic.com",
                "documentation_url": "https://www.epic.com/mychart",
                "support_email": "support@epic.com",
                "support_phone": "1-800-EPIC-123",
                "version": "2023.1",
                "is_featured": True,
                "is_active": True,
                "is_verified": True,
                "pricing_model": {
                    "model": "subscription",
                    "tier": "enterprise"
                },
                "app_info": {
                    "features": ["Patient Records", "Appointment Scheduling", "Prescription Management"],
                    "integrations": ["Epic EHR", "Cerner", "Allscripts"]
                },
                "app_config": {
                    "api_endpoints": ["/api/v1/patients", "/api/v1/appointments"],
                    "authentication": "OAuth2",
                    "rate_limits": "1000/hour"
                }
            }
        }
    }


class AppResponse(BaseModel):
    """Response model for a created app"""
    
    id: int = Field(..., description="App ID")
    app_uq_name_id: str = Field(..., description="Unique app name ID")
    name: str = Field(..., description="App name")
    description: Optional[str] = Field(None, description="App description")
    category: List[str] = Field(default_factory=list, description="App categories")
    type: List[str] = Field(default_factory=list, description="App types")
    vendor: Optional[str] = Field(None, description="Vendor name")
    vendor_website: Optional[str] = Field(None, description="Vendor website")
    documentation_url: Optional[str] = Field(None, description="Documentation URL")
    support_email: Optional[str] = Field(None, description="Support email")
    support_phone: Optional[str] = Field(None, description="Support phone")
    version: Optional[str] = Field(None, description="App version")
    is_featured: bool = Field(False, description="Whether the app is featured")
    is_active: bool = Field(True, description="Whether the app is active")
    is_verified: bool = Field(False, description="Whether the app is verified")
    pricing_model: Dict[str, Any] = Field(default_factory=dict, description="Pricing model information")
    app_info: Dict[str, Any] = Field(default_factory=dict, description="App information")
    app_config: Dict[str, Any] = Field(default_factory=dict, description="App configuration")

    model_config = {
        "json_schema_extra": {
            "example": {
                "id": 1,
                "app_uq_name_id": "epic_mychart_a1b2c3d4",
                "name": "Epic MyChart",
                "description": "Patient portal for accessing medical records",
                "category": ["EHR", "Patient Portal"],
                "type": ["Software"],
                "vendor": "Epic Systems",
                "vendor_website": "https://www.epic.com",
                "documentation_url": "https://www.epic.com/mychart",
                "support_email": "support@epic.com",
                "support_phone": "1-800-EPIC-123",
                "version": "2023.1",
                "is_featured": True,
                "is_active": True,
                "is_verified": True,
                "pricing_model": {"model": "subscription"},
                "app_info": {"features": ["Patient Records"]},
                "app_config": {"api_endpoints": ["/api/v1/patients"]}
            }
        }
    }


async def handler(form: AddAppForm, db: DBSession) -> StandardResponse:
    """Add a new app"""
    try:
        # Check if app with same name already exists
        existing_app_query = select(AppList).where(
            AppList.name == form.name
        )
        existing_app_result = await db.execute(existing_app_query)
        existing_app = existing_app_result.scalar_one_or_none()
        
        if existing_app:
            return StandardResponse(
                status=ResponseStatus.ERROR,
                message=f"App with name '{form.name}' already exists",
                data=None
            )
        
        # Check if app with same app_uq_name_id already exists (case-insensitive)
        existing_id_query = select(AppList).where(
            func.lower(AppList.app_uq_name_id) == func.lower(form.app_uq_name_id)
        )
        existing_id_result = await db.execute(existing_id_query)
        existing_id = existing_id_result.scalar_one_or_none()
        
        if existing_id:
            return StandardResponse(
                status=ResponseStatus.ERROR,
                message=f"App with unique ID '{form.app_uq_name_id}' already exists",
                data=None
            )
        
        # Create new app
        new_app = AppList(
            app_uq_name_id=form.app_uq_name_id,
            name=form.name,
            description=form.description,
            category=form.category,
            type=form.type,
            vendor=form.vendor,
            vendor_website=form.vendor_website,
            documentation_url=form.documentation_url,
            support_email=form.support_email,
            support_phone=form.support_phone,
            version=form.version,
            is_featured=form.is_featured,
            is_active=form.is_active,
            is_verified=form.is_verified,
            pricing_model=form.pricing_model,
            app_info=form.app_info,
            app_config=form.app_config
        )
        
        db.add(new_app)
        await db.commit()
        
        response = AppResponse(
            id=new_app.id,
            app_uq_name_id=new_app.app_uq_name_id,
            name=new_app.name,
            description=new_app.description,
            category=new_app.category or [],
            type=new_app.type or [],
            vendor=new_app.vendor,
            vendor_website=new_app.vendor_website,
            documentation_url=new_app.documentation_url,
            support_email=new_app.support_email,
            support_phone=new_app.support_phone,
            version=new_app.version,
            is_featured=new_app.is_featured,
            is_active=new_app.is_active,
            is_verified=new_app.is_verified,
            pricing_model=new_app.pricing_model or {},
            app_info=new_app.app_info or {},
            app_config=new_app.app_config or {}
        )
        
        logger.info(f"App created successfully: ID {new_app.id}, name '{new_app.name}'")
        
        return StandardResponse(
            status=ResponseStatus.SUCCESS,
            message="App created successfully",
            data=response.model_dump()
        )
        
    except SQLAlchemyError as dbe:
        await db.rollback()
        logger.error(f"Database error creating app: {str(dbe)}")
        return StandardResponse(
            status=ResponseStatus.ERROR,
            message="Database error occurred while creating app",
            data=None
        )
    except Exception as e:
        await db.rollback()
        logger.error(f"Unexpected error creating app: {str(e)}")
        return StandardResponse(
            status=ResponseStatus.ERROR,
            message="An unexpected error occurred while creating app",
            data=None
        )


# Test handler
if __name__ == "__main__":
    from common.utils.utils_test import test_handler
    
    form = AddAppForm(
        app_uq_name_id="Test_Uppercase_ID",  # Different case but should conflict
        name="Test App Different Case",
        description="A test application with different case ID",
        category=["Test", "Demo"],
        type=["Software"],
        vendor="Test Vendor",
        vendor_website="https://testvendor.com",
        documentation_url="https://testvendor.com/docs",
        support_email="support@testvendor.com",
        support_phone="1-800-TEST-123",
        version="1.0.0",
        is_featured=False,
        is_active=True,
        is_verified=False,
        pricing_model={"model": "free"},
        app_info={"features": ["Test Feature"]},
        app_config={"api_endpoints": ["/api/test"]}
    )
    
    print("Testing app creation with case-insensitive validation...")
    print(f"Input app_uq_name_id: Test_Uppercase_ID")
    print(f"Converted app_uq_name_id: {form.app_uq_name_id}")
    result = test_handler(handler, form, stage='dev')
    print(result)
