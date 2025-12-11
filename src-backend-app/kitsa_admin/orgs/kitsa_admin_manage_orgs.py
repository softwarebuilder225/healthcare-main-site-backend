from typing import Optional
from fastapi import APIRouter, Query, Form, UploadFile, File

from common.db.dependencies     import DBSession
from common.auth.dependencies   import (
    CurrentUserContext,
    KitsaAdminContext, KitsaViewerContext
)

# Organization handlers
from kitsa_admin.orgs.get.handler_get_organizations                import handler as get_orgs_handler, GetOrganizationsForm
from kitsa_admin.orgs.write.handler_create_organization            import handler as create_org_handler, CreateOrgForm
from kitsa_admin.orgs.write.handler_update_organization            import handler as update_org_handler, UpdateOrgForm
from kitsa_admin.orgs.write.handler_delete_organization            import handler as delete_org_handler, DeleteOrgForm


# Create router for organization management
manage_orgs_router = APIRouter()


# -----------------------------------------
# Organization Management Routes
# -----------------------------------------
@manage_orgs_router.post("/make_org")
async def create_organization(
    user_context: KitsaAdminContext,  # Kitsa admin only
    db: DBSession,
    name: str = Form(...),
    org_type: str = Form(...),
    description: Optional[str] = Form(None),
    website: Optional[str] = Form(None),
    logo_url: Optional[str] = Form(None),
    address1: Optional[str] = Form(None),
    address2: Optional[str] = Form(None),
    city: Optional[str] = Form(None),
    state: Optional[str] = Form(None),
    postal_code: Optional[str] = Form(None),
    country: Optional[str] = Form(None),
    phone: Optional[str] = Form(None),
    email: Optional[str] = Form(None),
    profile_photo: UploadFile | None = File(None),
):
    """Create a new organization - requires Kitsa Admin or higher.

    Accepts multipart/form-data so binary profile photos can be uploaded.
    """
    form = CreateOrgForm(
        user_id=user_context["user_id"],
        name=name,
        org_type=org_type,
        description=description,
        website=website,
        logo_url=logo_url,
        address1=address1,
        address2=address2,
        city=city,
        state=state,
        postal_code=postal_code,
        country=country,
        phone=phone,
        email=email,
        profile_photo=profile_photo,
    )
    return await create_org_handler(form, db)


@manage_orgs_router.get("/get_orgs")
async def get_organizations(
    user_context: KitsaViewerContext,  # ✅ Allow all Kitsa users to view
    db: DBSession,
    org_id: Optional[int] = Query(None, description="Filter by organization ID"),
    name: Optional[str] = Query(None, description="Filter by organization name (partial match)"),
    website: Optional[str] = Query(None, description="Filter by organization Website (partial match)"),
    org_type: Optional[str] = Query(None, description="Filter by organization type (sponsor, site, cro, smo, provider, kitsa)"),
    page: int = Query(0, ge=0, description="Page number (0-based)"),
    limit: int = Query(50, gt=0, le=100, description="Max number of results per page"),
):
    """
    Get organizations with optional filtering - Requires Kitsa organization membership (viewer+)

    - **user_id**: ID of the user making the request
    - **org_id**: Filter by organization unique ID (partial match allowed)
    - **name**: Filter by name (partial match)
    - **org_type**: Filter by organization type (sponsor, site, cro, smo, provider, kitsa)
    - **page**: Page number (0-based)
    - **limit**: Max number of results to return (1-100)

    """
    
    # Create the form object with the request parameters
    form = GetOrganizationsForm(
        user_id     = user_context["user_id"],
        org_id      = org_id,
        name        = name,
        website     = website,
        org_type    = org_type,
        page        = page,
        limit       = limit,
    )
    
    return await get_orgs_handler(form, db)


@manage_orgs_router.put("/update_org/{org_uq_id}")
async def update_organization(
    user_context: KitsaAdminContext,  # Kitsa admin only 
    org_uq_id: str,
    db: DBSession,
    name: Optional[str] = Form(None),
    description: Optional[str] = Form(None),
    website: Optional[str] = Form(None),
    logo_url: Optional[str] = Form(None),
    address1: Optional[str] = Form(None),
    address2: Optional[str] = Form(None),
    city: Optional[str] = Form(None),
    state: Optional[str] = Form(None),
    postal_code: Optional[str] = Form(None),
    country: Optional[str] = Form(None),
    phone: Optional[str] = Form(None),
    email: Optional[str] = Form(None),
    profile_photo: UploadFile | None = File(None),
):
    """Update an organization - REQUIRES KITSA ADMIN PRIVILEGES.

    Accepts multipart/form-data to optionally update the profile photo.
    """
    org_data = UpdateOrgForm(
        user_id=user_context["user_id"],
        org_uq_id=org_uq_id,
        name=name,
        description=description,
        website=website,
        logo_url=logo_url,
        address1=address1,
        address2=address2,
        city=city,
        state=state,
        postal_code=postal_code,
        country=country,
        phone=phone,
        email=email,
        profile_photo=profile_photo,
    )
    return await update_org_handler(org_data, db)


@manage_orgs_router.delete("/delete_org/{org_uq_id}")
async def delete_organization(
    user_context: KitsaAdminContext,  # Kitsa admin only
    org_uq_id: str,
    db: DBSession
):
    """Delete an organization - REQUIRES KITSA ADMIN PRIVILEGES"""
    org_data = DeleteOrgForm(
        user_id=user_context["user_id"],
        org_uq_id=org_uq_id
    )
    return await delete_org_handler(org_data, db)



