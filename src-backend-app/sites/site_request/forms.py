from typing import Optional
from pydantic import BaseModel, Field, EmailStr


class CreateSiteRegistrationForm(BaseModel):
    """Form for creating a new site registration request"""
    
    # Site Information
    site_name: str = Field(..., min_length=2, max_length=255, description="Name of the site/facility")
    site_address: str = Field(..., min_length=5, max_length=255, description="Primary address of the site")
    site_address2: Optional[str] = Field(None, max_length=255, description="Secondary address line")
    site_city: str = Field(..., min_length=2, max_length=255, description="City")
    site_state: str = Field(..., min_length=2, max_length=255, description="State/Province")
    site_zip_code: str = Field(..., min_length=3, max_length=255, description="ZIP/Postal code")
    site_country: str = Field(..., min_length=2, max_length=255, description="Country")
    
    # Optional coordinates
    site_latitude: float = Field(None, ge=-90, le=90, description="Latitude coordinate")
    site_longitude: float = Field(None, ge=-180, le=180, description="Longitude coordinate")
    
    # Contact Information
    contact_name: str = Field(..., min_length=2, max_length=255, description="Contact person name")
    contact_email: EmailStr = Field(..., description="Contact email address")
    contact_phone: Optional[str] = Field(None, max_length=255, description="Contact phone number")
    role: Optional[str] = Field(None, max_length=255, description="Contact person's role at the site")
    
    # Additional Information
    comment: Optional[str] = Field(None, max_length=500, description="Additional comments or notes")

    model_config = {
        "from_attributes": True,
        "json_schema_extra": {
            "example": {
                "site_name": "Memorial Healthcare Research Center",
                "site_address": "123 Medical Drive",
                "site_address2": "Suite 200",
                "site_city": "Boston",
                "site_state": "Massachusetts",
                "site_zip_code": "02101",
                "site_country": "United States",
                "site_latitude": 42.3601,
                "site_longitude": -71.0589,
                "contact_name": "Dr. Jane Smith",
                "contact_email": "jane.smith@memorial.org",
                "contact_phone": "+1-617-555-0123",
                "role": "Research Director",
                "comment": "New research facility focusing on oncology clinical trials"
            }
        }
    }
