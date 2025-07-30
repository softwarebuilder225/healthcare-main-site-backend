from typing import List, Optional
from pydantic import BaseModel, Field, EmailStr
from datetime import datetime
from enum import Enum


class RequestSiteStatusFilter(str, Enum):
    """Status filter options for site registration requests"""
    NEW_REQUEST = "new_request"
    IN_REVIEW = "in_review"
    APPROVED = "approved"
    REJECTED = "rejected"
    ALL = "all"


class SiteRegistrationApproveForm(BaseModel):
    """Form for approving a site registration request"""
    
    org_id: int = Field(..., description="ID of the organization to associate with the site")

    model_config = {
        "from_attributes": True,
        "json_schema_extra": {
            "example": {
                "org_id": 123,
            }
        }
    }


class SiteRegistrationListFiltersForm(BaseModel):
    """Form for filtering site registration requests list"""
    
    # Pagination
    page: int = Field(default=1, ge=1, description="Page number")
    page_size: int = Field(default=20, ge=1, le=100, description="Items per page")
    
    # Filters
    status: Optional[RequestSiteStatusFilter] = Field(default=None, description="Filter by request status")
    contact_email: Optional[str] = Field(default=None, description="Filter by contact email")
    site_name: Optional[str] = Field(default=None, description="Search in site name")
    site_city: Optional[str] = Field(default=None, description="Filter by site city")
    site_state: Optional[str] = Field(default=None, description="Filter by site state")
    site_country: Optional[str] = Field(default=None, description="Filter by site country")
    
    # Date filters
    created_after: Optional[datetime] = Field(default=None, description="Filter requests created after this date")
    created_before: Optional[datetime] = Field(default=None, description="Filter requests created before this date")
    
    # Search
    search_query: Optional[str] = Field(default=None, min_length=3, description="Search across site name, contact name, and email")
    
    # Sorting
    sort_by: Optional[str] = Field(default="created_at", description="Field to sort by")
    sort_order: Optional[str] = Field(default="desc", pattern="^(asc|desc)$", description="Sort order")

    model_config = {
        "from_attributes": True,
        "json_schema_extra": {
            "example": {
                "page": 1,
                "page_size": 20,
                "status": "new_request",
                "site_city": "Boston",
                "site_state": "Massachusetts",
                "created_after": "2025-07-01T00:00:00Z",
                "search_query": "memorial",
                "sort_by": "created_at",
                "sort_order": "desc"
            }
        }
    }


class OrganizationCreationForm(BaseModel):
    """Form for creating a new organization during site approval"""
    
    organization_name: str = Field(..., min_length=2, max_length=255, description="Name of the organization")
    admin_email: EmailStr = Field(..., description="Email of the organization admin")
    organization_type: Optional[str] = Field(default="site", max_length=100, description="Type of organization (sponsor, site, cro, smo, provider, kitsa)")
    description: Optional[str] = Field(None, max_length=1000, description="Organization description")
    website: Optional[str] = Field(None, max_length=255, description="Organization website")
    
    # Address information (can be same as site or different)
    address: Optional[str] = Field(None, max_length=255, description="Organization address")
    city: Optional[str] = Field(None, max_length=255, description="City")
    state: Optional[str] = Field(None, max_length=255, description="State/Province")
    zip_code: Optional[str] = Field(None, max_length=255, description="ZIP/Postal code")
    country: Optional[str] = Field(None, max_length=255, description="Country")

    model_config = {
        "from_attributes": True,
        "json_schema_extra": {
            "example": {
                "organization_name": "Memorial Healthcare System",
                "admin_email": "jane.smith@memorial.org",
                "organization_type": "healthcare_system",
                "description": "Leading healthcare system specializing in clinical research",
                "website": "https://www.memorial.org",
                "address": "123 Medical Drive",
                "city": "Boston",
                "state": "Massachusetts",
                "zip_code": "02101",
                "country": "United States"
            }
        }
    }


class ApproveSiteRegistrationForm(BaseModel):
    """Form for approving a site registration request"""
    
    # Organization details
    organization_info: OrganizationCreationForm = Field(..., description="Organization information")
    
    # Site approval details
    approval_notes: Optional[str] = Field(None, max_length=1000, description="Notes about the approval")
    site_profile_id: Optional[str] = Field(None, max_length=255, description="Custom profile ID for the site (if not provided, will be auto-generated)")
    
    # Additional site metadata
    site_tags: Optional[List[str]] = Field(default_factory=list, description="Tags to associate with the site")
    is_visible: bool = Field(default=True, description="Whether the site should be visible in searches")
    
    # Coordinates validation/override
    override_coordinates: bool = Field(default=False, description="Whether to override provided coordinates with geocoded ones")

    model_config = {
        "from_attributes": True,
        "json_schema_extra": {
            "example": {
                "organization_info": {
                    "organization_name": "Memorial Healthcare System",
                    "admin_email": "jane.smith@memorial.org",
                    "organization_type": "healthcare_system",
                    "description": "Leading healthcare system specializing in clinical research"
                },
                "approval_notes": "Site approved after verification of credentials and facility inspection",
                "site_profile_id": "memorial-healthcare-boston",
                "site_tags": ["oncology", "cardiology", "clinical_trials"],
                "is_visible": True,
                "override_coordinates": False
            }
        }
    }


class RejectSiteRegistrationForm(BaseModel):
    """Form for rejecting a site registration request"""
    
    rejection_reason: str = Field(..., min_length=10, max_length=1000, description="Reason for rejection")
    internal_notes: Optional[str] = Field(None, max_length=1000, description="Internal notes (not visible to requester)")

    model_config = {
        "from_attributes": True,
        "json_schema_extra": {
            "example": {
                "rejection_reason": "Insufficient documentation provided. Please submit facility license and research credentials.",
                "internal_notes": "Follow up required on compliance documentation"
            }
        }
    }


class UserOrganizationManagementForm(BaseModel):
    """Form for managing user-organization relationships"""
    
    user_id: int = Field(..., description="User ID")
    organization_id: int = Field(..., description="Organization ID")
    role: str = Field(default="admin", max_length=50, description="User role in the organization")
    permissions: dict = Field(default_factory=dict, description="User permissions")
    is_active: bool = Field(default=True, description="Whether the relationship is active")

    model_config = {
        "from_attributes": True,
        "json_schema_extra": {
            "example": {
                "user_id": 123,
                "organization_id": 456,
                "role": "admin",
                "permissions": {
                    "can_manage_sites": True,
                    "can_manage_users": False,
                    "can_view_analytics": True
                },
                "is_active": True
            }
        }
    }
