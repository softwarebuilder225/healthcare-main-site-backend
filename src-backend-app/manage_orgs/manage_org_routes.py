from fastapi import APIRouter, Depends, Query, Request
from typing import Optional

from common.db.dependencies import DBSession
from common.auth.dependencies import CurrentUserContext

# Import UPDATE handlers - Contact, Location, Q&A, Profile, Info
from manage_orgs.update_info.handler_update_org_data_contact        import handler as handler_update_org_contact, UpdateOrgContactForm
from manage_orgs.update_info.handler_update_org_data_info           import handler as handler_update_org_info, UpdateOrgInfoForm
from manage_orgs.update_info.handler_update_org_profile_id          import handler as handler_update_org_profile_id, UpdateOrgProfileForm
from manage_orgs.update_location.handler_update_org_data_location   import handler as handler_update_org_location, UpdateOrgLocationForm
from manage_orgs.update_qa.handler_update_org_data_qa_def           import handler as handler_get_org_qa_definitions, QuestionDefinitionsRequest
from manage_orgs.update_qa.handler_update_org_data_update_qa        import handler as handler_update_org_qa, UpdateOrgQAForm

# Import PHOTO handlers - Upload, List, Delete
from manage_orgs.update_photos.handler_update_org_data_photos_upload    import handler as handler_upload_org_photo, OrgPhotoUploadForm, parse_org_photo_upload_form
from manage_orgs.update_photos.handler_update_org_data_photo_list       import handler as handler_list_org_photos, OrgPhotosListRequest
from manage_orgs.update_photos.handler_update_org_data_photos_delete    import handler as handler_delete_org_photo, delete_all_org_photos_handler, OrgPhotoDeleteRequest, OrgPhotosDeleteAllRequest

from manage_orgs.update_profile_photo.handler_update_org_profile_photo_list import handler as handler_list_org_profile_photos, OrgProfilePhotosListRequest
from manage_orgs.update_profile_photo.handler_update_org_profile_photo_upload   import handler as handler_update_org_profile_photo_upload, OrgProfileUploadForm, parse_org_profile_photo_upload_form
from manage_orgs.update_profile_photo.handler_update_org_profile_photo_delete   import handler as handler_delete_org_profile_photo, OrgProfilePhotosDeleteRequest

# Create router
manage_org_router = APIRouter()


# -----------------------------------------
# Organization Profile ID
# -----------------------------------------
@manage_org_router.put("/profile/{org_id}", summary="Update organization profile_id")
async def update_organization_profile(
    user_context: CurrentUserContext,
    org_id: int,
    profile_data: UpdateOrgProfileForm,
    db: DBSession
):
    """
    Update profile_id (URL slug) for the organization.
    
    **Permissions Required:**
    - Must be an admin or superadmin of the organization
    
    **Parameters:**
    - **org_id**: Organization ID (path parameter)
    - **profile_data**: New profile_id value
    
    **Profile ID:**
    - **profile_id**: URL-friendly identifier/slug (required, must be unique)
    
    **Returns:**
    Confirmation with old and new profile_id values
    
    **Notes:**
    - profile_id must be unique across all organizations
    - Duplicate profile_id will be rejected with an error
    """
    user_id = user_context["user_id"]
    
    profile_data.user_id = user_id
    profile_data.org_id = org_id
    return await handler_update_org_profile_id(profile_data, db)


# -----------------------------------------
# Organization Basic Information
# -----------------------------------------
@manage_org_router.put("/info/{org_id}", summary="Update organization basic information")
async def update_organization_info(
    user_context: CurrentUserContext,
    org_id: int,
    info_data: UpdateOrgInfoForm,
    db: DBSession
):
    """
    Update basic organization information (name, description, logo, visibility).
    
    **Permissions Required:**
    - Must be an admin or superadmin of the organization
    
    **Parameters:**
    - **org_id**: Organization ID (path parameter)
    
    **Fields (all optional):**
    - **name**: Organization name
    - **description**: Organization description
    - **logo_url**: Logo URL
    - **is_profile_visible**: Whether the organization profile is visible
    
    **Returns:**
    Updated organization basic information
    """
    user_id = user_context["user_id"]
    
    info_data.user_id = user_id
    info_data.org_id = org_id
    return await handler_update_org_info(info_data, db)


# -----------------------------------------
# Organization Contact Information
# -----------------------------------------
@manage_org_router.put("/contact/{org_id}", summary="Update organization contact information")
async def update_organization_contact(
    user_context: CurrentUserContext,
    org_id: int,
    contact_data: UpdateOrgContactForm,
    db: DBSession
):
    """
    Update contact information for the organization.
    
    **Permissions Required:**
    - Must be an admin or superadmin of the organization
    
    **Parameters:**
    - **org_id**: Organization ID (path parameter)
    
    **Contact Fields (all optional, can be set to null):**
    - **website_url**: Organization website URL
    - **phone**: Contact phone number
    - **email**: Contact email address
    - **primary_contact_info**: Primary contact details (JSON object)
    - **secondary_contact_info**: Secondary contact details (JSON object)
    
    **Returns:**
    Updated contact information for the organization
    
    **Notes:**
    - Uses UPSERT operation - creates contact record if none exists, updates if it does
    - All fields can be explicitly set to null by omitting them from the request
    """
    user_id = user_context["user_id"]
    
    contact_data.user_id = user_id
    contact_data.org_id = org_id
    return await handler_update_org_contact(contact_data, db)


# -----------------------------------------
# Organization Location Management
# -----------------------------------------
@manage_org_router.put("/location/{org_id}", summary="Update organization location")
async def update_organization_location(
    user_context: CurrentUserContext,
    org_id: int,
    location_data: UpdateOrgLocationForm,
    db: DBSession
):
    """
    Update organization location and coordinates.
    
    **Permissions Required:**
    - Must be an admin or superadmin of the organization
    
    **Parameters:**
    - **org_id**: Organization ID (path parameter)
    
    **Location Fields (all optional):**
    - **address1**: Street address line 1
    - **address2**: Street address line 2 (optional)
    - **city**: City name
    - **state**: State/province
    - **postal_code**: ZIP/postal code
    - **country**: Country name
    - **latitude**: Latitude coordinate (decimal degrees)
    - **longitude**: Longitude coordinate (decimal degrees)
    
    **Returns:**
    Updated location information
    """
    user_id = user_context["user_id"]
    
    location_data.user_id = user_id
    location_data.org_id = org_id
    return await handler_update_org_location(location_data, db)


# -----------------------------------------
# Organization Q&A Management
# -----------------------------------------
@manage_org_router.get("/qa/definitions/{org_id}", summary="Get question definitions for organization Q&A form")
async def get_org_qa_definitions(
    user_context: CurrentUserContext,
    org_id: int,
    db: DBSession,
    include_inactive: bool = Query(False, description="Include inactive questions")
):
    """
    Get all question definitions for populating the organization Q&A edit form.
    
    **Parameters:**
    - **org_id**: Organization ID (path parameter)
    
    **Returns:**
    Question definitions organized by groups with their configuration:
    - Question labels and IDs
    - Form field types (text, textarea, multiselect, etc.)
    - Data types (string, integer, array, etc.)
    - Allowed values/options for select fields
    - Required field indicators
    
    **Use Case:**
    Use this endpoint to dynamically generate the organization Q&A form on the frontend.
    """
    request = QuestionDefinitionsRequest(include_inactive=include_inactive)
    return await handler_get_org_qa_definitions(request, db)


@manage_org_router.put("/qa/{org_id}", summary="Update organization Q&A information")
async def update_organization_qa(
    user_context: CurrentUserContext,
    org_id: int,
    qa_data: UpdateOrgQAForm,
    db: DBSession
):
    """
    Update Q&A information for the organization.
    
    **Permissions Required:**
    - Must be an admin or superadmin of the organization
    
    **Parameters:**
    - **org_id**: Organization ID (path parameter)
    
    **Request Format:**
    ```json
    {
        "answers": {
            "year_established": 1995,
            "org_overview": "Leading research organization",
            "total_team": 47,
            "languages_spoken": {
                "standard": ["english", "spanish"],
                "custom": ["American Sign Language"]
            },
            "therapeutic_areas_primary": ["oncology", "cardiology"],
            "total_clients": 234
        }
    }
    ```
    
    **Data Types Supported:**
    - **string/text**: Plain text values
    - **integer/float**: Numeric values
    - **boolean**: true/false values
    - **array**: List of values (for multiselect)
    - **multiselect_with_other**: Object with "standard" and "custom" arrays
    
    **Validation:**
    - Values are validated against question definitions
    - Standard values must match allowed options
    - Data types are strictly enforced
    - Invalid values are rejected with warnings
    
    **Returns:**
    Confirmation of updated questions with validation warnings if any
    """
    user_id = user_context["user_id"]
    
    qa_data.user_id = user_id
    qa_data.org_id = org_id
    return await handler_update_org_qa(qa_data, db)


# -----------------------------------------
# Organization Photo Management
# -----------------------------------------
@manage_org_router.post("/photos/upload/{org_id}", summary="Upload organization photos")
async def upload_organization_photos(
    user_context: CurrentUserContext,
    org_id: int,
    request: Request,
    db: DBSession
):
    """
    Upload multiple photos for the organization.
    
    **Permissions Required:**
    - Must be an admin or superadmin of the organization
    
    **Parameters:**
    - **org_id**: Organization ID (path parameter)
    
    **Request:**
    - Multipart form data with photo files
    - Supports multiple photos in a single request
    
    **Returns:**
    List of uploaded photos with their URLs and metadata
    """
    user_id = user_context["user_id"]
    
    # Parse the multipart form data
    photo_data = await parse_org_photo_upload_form(request)
    photo_data.org_id = org_id
    
    return await handler_upload_org_photo(photo_data, db)


@manage_org_router.get("/photos/{org_id}/{profile_id}", summary="List organization photos")
async def list_organization_photos(
    org_id: int,
    profile_id: str,
    db: DBSession
):
    """
    List all photos for an organization by profile_id.
    
    **Parameters:**
    - **org_id**: Organization ID (path parameter)
    - **profile_id**: Organization profile_id (URL slug)
    
    **Returns:**
    List of all organization photos with URLs and metadata
    """
    list_request = OrgPhotosListRequest(profile_id=profile_id)
    return await handler_list_org_photos(list_request, db)


@manage_org_router.delete("/photos/{org_id}/{photo_id}", summary="Delete organization photo")
async def delete_organization_photo(
    user_context: CurrentUserContext,
    org_id: int,
    photo_id: int,
    db: DBSession
):
    """
    Delete a specific organization photo.
    
    **Permissions Required:**
    - Must be an admin or superadmin of the organization
    
    **Parameters:**
    - **org_id**: Organization ID (path parameter)
    - **photo_id**: ID of the photo to delete
    
    **Returns:**
    Confirmation of deletion
    """
    delete_request = OrgPhotoDeleteRequest(
        org_id=org_id,
        photo_id=photo_id
    )
    return await handler_delete_org_photo(delete_request, db)


@manage_org_router.delete("/photos/{org_id}", summary="Delete all organization photos")
async def delete_all_organization_photos(
    user_context: CurrentUserContext,
    org_id: int,
    db: DBSession
):
    """
    Delete all organization photos.
    
    **Permissions Required:**
    - Must be an admin or superadmin of the organization
    
    **Parameters:**
    - **org_id**: Organization ID (path parameter)
    
    **Warning:**
    This will delete ALL photos for the organization. This action cannot be undone.
    
    **Returns:**
    Confirmation of deletion with count of deleted photos
    """
    delete_all_request = OrgPhotosDeleteAllRequest(org_id=org_id)
    return await delete_all_org_photos_handler(delete_all_request, db)

@manage_org_router.get("/profile-photos/{org_id}/{profile_id}", summary="List organization profile photos")
async def list_organization_profile_photos(
    org_id: int,
    profile_id: str,
    db: DBSession
):
    """
    List profile photo information for an organization by profile_id.
    
    **Parameters:**
    - **org_id**: Organization ID (path parameter)
    - **profile_id**: Organization profile_id (URL slug)
    
    **Returns:**
    Profile photo information including URLs and presence flag
    """
    list_request = OrgProfilePhotosListRequest(profile_id=profile_id)
    return await handler_list_org_profile_photos(list_request, db)

@manage_org_router.put("/photos/profile_photo/upload/{org_id}", summary="Update organization profile photo")
async def update_organization_profile_photo(
    user_context: CurrentUserContext,
    org_id: int,
    request: Request,
    db: DBSession
):
    """
    Update the profile photo for the organization.
    
    **Permissions Required:**
    - Must be an admin or superadmin of the organization
    
    **Parameters:**
    - **org_id**: Organization ID (path parameter)
    - **profile_photo**: New profile photo file (image)
    
    **Returns:**
    Confirmation with the new profile photo URL and metadata
    """
    user_id = user_context["user_id"]
    
    # Parse the multipart form data
    profile_photo_data = await parse_org_profile_photo_upload_form(request)
    profile_photo_data.user_id = user_id
    profile_photo_data.org_id = org_id
    
    return await handler_update_org_profile_photo_upload(profile_photo_data, db)

@manage_org_router.delete("/photos/profile_photo/delete/{org_id}", summary="Delete organization profile photo")
async def delete_organization_profile_photo(
    user_context: CurrentUserContext,
    org_id: int,
    db: DBSession
):
    """
    Delete the profile photo for the organization.
    
    **Permissions Required:**
    - Must be an admin or superadmin of the organization
    
    **Parameters:**
    - **org_id**: Organization ID (path parameter)
    
    **Returns:**
    Confirmation of deletion
    """
    user_id = user_context["user_id"]
    
    delete_request = OrgProfilePhotosDeleteRequest(
        org_id=org_id,
        user_id=user_id
    )
    return await handler_delete_org_profile_photo(delete_request, db)