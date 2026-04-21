from fastapi import APIRouter, Path, Query
from typing import Optional, List
import logging

from common.db.dependencies import DBSession
from common.db.multi_db_dependencies import WebsiteDB, PortalDB
from common.auth.dependencies import CurrentUserContext
from common.cache.route_cache import with_cache_invalidation, invalidate_cache_for_entities
from common.cache.redis_config import get_redis_client

logger = logging.getLogger(__name__)


# Create router with prefix and tag
curation_router = APIRouter()


# Import handlers

#-------------------------------------------
# Site Operations Handlers - List / Update
#-------------------------------------------
from curation.list.handler_list_all_sites                                   import handler as handler_list_all_sites, ListAllSitesForm
from curation.list.handler_list_pending                                     import handler as handler_list_pending, ListAllStatusForm
from curation.list.handler_reject_pending                                   import handler as handler_reject_pending, RejectCurationForm
from curation.update.handler_curation_update_badges                         import handler as handler_curation_update_badges, SiteIsVerifiedAndEHRConnectedRequest
from curation.update.handler_curation_update_org_site_association           import handler as handler_curation_update_org_site_association, UpdateOrganisationSiteAssociationForm
from curation.update.handler_curation_bulk_add_org_to_sites                 import handler as handler_curation_bulk_add_org_to_sites, BulkAddOrgToSitesForm
from curation.update.handler_curation_bulk_remove_org_from_sites            import handler as handler_curation_bulk_remove_org_from_sites, BulkRemoveOrgFromSitesForm
from curation.update.handler_curation_update_tag_notes                      import handler as handler_curation_update_tag_notes, SiteTagsNotesRequest
from curation.update.handler_curation_update_site_tags                      import handler as handler_curation_update_site_tags, SiteTagsUpdateRequest
from curation.update.handler_curation_update_team_members                   import handler as handler_curation_update_team_members, TeamMemberUpdateRequest
from curation.update.handler_curation_bulk_add_tags                         import handler as handler_curation_bulk_add_tags, BulkAddTagsForm
from curation.update.handler_curation_bulk_remove_tags                      import handler as handler_curation_bulk_remove_tags, BulkRemoveTagsForm
from curation.update.handler_curation_bulk_add_team_members                 import handler as handler_curation_bulk_add_team_members, BulkAddTeamMembersForm
from curation.update.handler_curation_bulk_remove_team_members              import handler as handler_curation_bulk_remove_team_members, BulkRemoveTeamMembersForm
from curation.update.handler_site_bulk_add_site_tags                        import handler as handler_site_bulk_add_site_tags, BulkAddSiteTagsForm
from curation.update.handler_site_bulk_remove_site_tags                     import handler as handler_site_bulk_remove_site_tags, BulkRemoveSiteTagsForm
from curation.update.handler_curation_update_affiliated_groups               import handler as handler_curation_update_affiliated_groups, AffiliatedGroupsUpdateRequest
from curation.update.handler_site_bulk_add_affiliated_groups                 import handler as handler_site_bulk_add_affiliated_groups, BulkAddAffiliatedGroupsForm
from curation.update.handler_site_bulk_remove_affiliated_groups              import handler as handler_site_bulk_remove_affiliated_groups, BulkRemoveAffiliatedGroupsForm


#--------------------------
# Site Deletion handlers
#--------------------------
from curation.delete.handler_submit_delete_sites    import handler as handler_submit_delete_sites, SubmitDeleteSitesForm
from curation.delete.handler_approve_delete_sites   import handler as handler_approve_delete_sites, ApproveDeleteSitesForm
from curation.delete.handler_no_approve_delete_sites import handler as handler_no_approve_delete_sites, NoApproveDeleteSitesForm

#--------------------------
# Site Rename handlers
#--------------------------
from curation.rename.handler_submit_rename_sites    import handler as handler_submit_rename_sites, SubmitRenameSitesForm
from curation.rename.handler_approve_rename_sites   import handler as handler_approve_rename_sites, ApproveRenameSitesForm
from curation.rename.handler_no_approve_rename_sites import handler as handler_no_approve_rename_sites, NoApproveRenameSitesForm

#--------------------------
# Site Location handlers
#--------------------------
from curation.location.handler_submit_location_sites    import handler as handler_submit_location_sites, SubmitLocationSitesForm
from curation.location.handler_approve_location_sites   import handler as handler_approve_location_sites, ApproveLocationSitesForm
from curation.location.handler_no_approve_location_sites import handler as handler_no_approve_location_sites, NoApproveLocationSitesForm

#--------------------------
# Site Coordinates handlers
#--------------------------
from curation.coordinates.handler_submit_coordinates_sites    import handler as handler_submit_coordinates_sites, SubmitCoordinatesSitesForm
from curation.coordinates.handler_approve_coordinates_sites   import handler as handler_approve_coordinates_sites, ApproveCoordinatesSitesForm
from curation.coordinates.handler_no_approve_coordinates_sites import handler as handler_no_approve_coordinates_sites, NoApproveCoordinatesSitesForm

#--------------------------
# Site Merge handlers
#--------------------------
from curation.merge.handler_submit_merge_sites    import handler as handler_submit_merge_sites, SubmitMergeSitesForm
from curation.merge.handler_approve_merge_sites   import handler as handler_approve_merge_sites, ApproveMergeSitesForm
from curation.merge.handler_no_approve_merge_sites import handler as handler_no_approve_merge_sites, NoApproveMergeSitesForm


curation_router = APIRouter()


#=========================
# MAIN ROUTES
#=========================

@curation_router.get("/list", summary="List All Sites")
async def list_master_sites(
    db: DBSession,
    action_type: Optional[List[str]] = Query(None, description="Filter by action types (list of exact action type values)", alias="action_type[]"),
    
    # Site Curation Master filters
    tags: Optional[List[str]] = Query(None, description="Filter by tags (finds records containing any of these tags)", alias="tags[]"),
    tags_not_flag: bool = Query(False, description="If True, search for records where specified tags are NOT present"),
    notes: Optional[str] = Query(None, description="Filter by notes (ilike)"),
    
    # Date filters for last updated
    last_updated_datetime_start: Optional[str] = Query(None, description="Filter records updated after this datetime (inclusive). Format: YYYY-MM-DDTHH:MM:SS or YYYY-MM-DDTHH:MM:SSZ"),
    last_updated_datetime_end: Optional[str] = Query(None, description="Filter records updated before this datetime (inclusive). Format: YYYY-MM-DDTHH:MM:SS or YYYY-MM-DDTHH:MM:SSZ"),
    
    # Site-specific filters
    site_name: Optional[str] = Query(None, description="Filter by site name (ilike)"),
    state: Optional[List[str]] = Query(None, description="Filter by states (list of exact state values)", alias="state[]"),
    city: Optional[List[str]] = Query(None, description="Filter by cities (list of exact city values)", alias="city[]"),
    zip: Optional[List[str]] = Query(None, description="Filter by zip codes (list of exact zip code values)", alias="zip[]"),
    country: Optional[List[str]] = Query(None, description="Filter by countries (list of exact country values)", alias="country[]"),
    conditions: Optional[List[str]] = Query(None, description="Filter by conditions (finds sites with any of these conditions)", alias="conditions[]"),
    org_id: Optional[int] = Query(None, description="Filter by organization ID"),
    site_id: Optional[int] = Query(None, description="Filter by specific site ID"),
    kitsa_id: Optional[str] = Query(None, description="Filter by specific Kitsa ID"),
    profile_id: Optional[str] = Query(None, description="Filter by specific profile ID"),
    is_verified: Optional[bool] = Query(None, description="Filter by verification status"),
    is_ehr_connected: Optional[bool] = Query(None, description="Filter by EHR connection status"),
    is_parent: Optional[bool] = Query(None, description="Filter by parent site status"),
    site_tags: Optional[List[str]] = Query(None, description="Filter by site tags (finds sites containing any of these tags in sites.sites.site_tags)", alias="site_tags[]"),
    affiliated_groups: Optional[List[str]] = Query(None, description="Filter by affiliated groups (finds sites containing any of these groups in sites.sites.affiliated_groups)", alias="affiliated_groups[]"),
    team_member_user_ids: Optional[List[int]] = Query(None, description="Filter by team member user IDs (finds sites with any of these users as team members)", alias="team_member_user_ids[]"),
    
    # Add download option
    download_results: bool = Query(False, description="If True, returns Excel file instead of JSON"),
    
    # Pagination
    page: int = Query(0, ge=0, description="Page number (0-indexed)"),
    limit: int = Query(20, ge=1, le=100, description="Number of results per page")
):
    """
    Get a paginated list of curation master records with comprehensive filtering options.
    
    **Curation Master Filters:**
    - **action_type**: Filter by action types (list of exact action type values: CREATED, UPDATED, DELETED, MERGED)
    - **tags**: Filter by tags (finds records containing any of these tags)
    - **tags_not_flag**: If True, search for records where specified tags are NOT present (Default: False)
    - **notes**: Filter by notes (partial match, case-insensitive)
    
    **Date Filters:**
    - **last_updated_datetime_start**: Filter records updated after this datetime (inclusive). Format: YYYY-MM-DDTHH:MM:SS or YYYY-MM-DDTHH:MM:SSZ
    - **last_updated_datetime_end**: Filter records updated before this datetime (inclusive). Format: YYYY-MM-DDTHH:MM:SS or YYYY-MM-DDTHH:MM:SSZ
    
    **Site-specific Filters:**
    - **site_name**: Filter by site name (partial match, case-insensitive)
    - **state**: Filter by states (list of exact state values)
    - **city**: Filter by cities (list of exact city values)
    - **zip**: Filter by zip codes (list of exact zip code values)
    - **country**: Filter by countries (list of exact country values)
    - **conditions**: Filter by conditions (finds sites with any of these conditions)
    - **org_id**: Filter by organization ID
    - **site_id**: Filter by specific site ID
    - **kitsa_id**: Filter by specific Kitsa ID
    - **profile_id**: Filter by specific profile ID
    - **is_verified**: Filter by verification status
    - **is_ehr_connected**: Filter by EHR connection status
    - **is_parent**: Filter by parent site status
    - **site_tags**: Filter by site tags (finds sites containing any of these tags in sites.sites.site_tags)
    - **affiliated_groups**: Filter by affiliated groups (finds sites containing any of these groups in sites.sites.affiliated_groups)
    - **team_member_user_ids**: Filter by team member user IDs (finds sites with any of these users as team members)
    
    **Download Options:**
    - **download_results**: If True, returns Excel file instead of JSON (Default: False)
    
    **Pagination:**
    - **page**: Page number (0-indexed) - Default: 0
    - **limit**: Number of results per page (1-100) - Default: 20
    
    Example requests:
    ```
    GET /curation/list?action_type=CREATED&action_type=UPDATED&site_name=Mayo&page=0&limit=20
    GET /curation/list?tags=cardiology&tags=oncology&tags_not_flag=false&state=CA&is_verified=true
    GET /curation/list?tags=standalone&tags_not_flag=true&last_updated_datetime_start=2025-09-11T12:07:28Z
    GET /curation/list?conditions=breast%20cancer&conditions=diabetes&state=NY&state=CA
    GET /curation/list?city=New%20York&city=Los%20Angeles&zip=10001&zip=90210
    GET /curation/list?kitsa_id=KS-12345678
    GET /curation/list?last_updated_datetime_start=2024-01-01T00:00:00Z&last_updated_datetime_end=2024-12-31T23:59:59Z
    GET /curation/list?site_tags=teaching_hospital&site_tags=level_1_trauma
    GET /curation/list?team_member_user_ids=123&team_member_user_ids=456
    GET /curation/list?download_results=true&org_id=1  # Download Excel file
    ```
    """
    # Create the form object with the request parameters
    form = ListAllSitesForm(
        action_type=action_type,
        tags=tags,
        tags_not_flag=tags_not_flag,
        notes=notes,
        last_updated_datetime_start=last_updated_datetime_start,
        last_updated_datetime_end=last_updated_datetime_end,
        site_name=site_name,
        state=state,
        city=city,
        zip=zip,
        country=country,
        conditions=conditions,
        org_id=org_id,
        site_id=site_id,
        kitsa_id=kitsa_id,
        profile_id=profile_id,
        is_verified=is_verified,
        is_ehr_connected=is_ehr_connected,
        is_parent=is_parent,
        site_tags=site_tags,
        affiliated_groups=affiliated_groups,
        team_member_user_ids=team_member_user_ids,
        download_results=download_results,
        page=page,
        limit=limit
    )
    
    return await handler_list_all_sites(form, db)


@curation_router.get("/list_pending", summary="Get Pending Curation Items")
async def get_pending_curation_items(
    db: DBSession,
    
    delete: Optional[bool] = Query(None, description="Filter by delete curations"),
    rename: Optional[bool] = Query(None, description="Filter by rename curations"),
    location: Optional[bool] = Query(None, description="Filter by location curations"),
    coordinates: Optional[bool] = Query(None, description="Filter by coordinates curations"),
    merge: Optional[bool] = Query(None, description="Filter by merge curations"),
    kitsa_id: Optional[str] = Query(None, description="Filter by specific Kitsa ID"),
    profile_id: Optional[str] = Query(None, description="Filter by specific profile ID"),
    
    # Pagination
    page: int = Query(0, ge=0, description="Page number (0-indexed)"),
    limit: int = Query(20, ge=1, le=100, description="Number of results per page")
):
    """
    Get all pending curation items that need approval.
    
    - **delete**: Optional filter for delete curations
    - **rename**: Optional filter for rename curations
    - **location**: Optional filter for location curations
    - **coordinates**: Optional filter for coordinates curations
    - **kitsa_id**: Optional filter for specific kitsa_id
    - **profile_id**: Optional filter for specific profile_id
    - **page**: Optional filter for specific page
    - **limit**: Optional filter for specific limit
    
    
    ## Response Structure
    ```json
    {
        "status": "SUCCESS",
        "message": "Pending curations retrieved successfully",
        "data": {
            "delete": [
                {
                    "id": 1,
                    "kitsa_id": "KS-129AA34F", 
                    "status": "PENDING",
                    "profile_id": "001-chicago-illinois-3996f5",
                    "ctgov_name": "001",
                    "tags": ["oncology", "clinical_trial"],
                    "notes": "Updated notes only",
                    "change_reason": "Test deletion submission"
                }
            ],
            "rename": [...],
            "location": [...], 
            "coordinates": [...],
            "pagination": {
                "total_items": 8,
                "total_pages": 2,
                "current_page": 0,
                "page_size": 5,
                "has_next": true,
                "has_previous": false
            },
            "enabled_types": ["delete", "rename", "location", "coordinates"],
            "total_pending": 8
        }
    }
    ```
    """
    form_data = ListAllStatusForm(
        kitsa_id=kitsa_id,
        profile_id=profile_id,
        delete=delete,
        rename=rename,
        location=location,
        coordinates=coordinates,
        merge=merge,
        page=page,
        limit=limit
    )

    return await handler_list_pending(form_data, db)

@curation_router.post("/reject_pending", summary="Reject Curation Operations")
async def reject_curation_operations(
    form_data: RejectCurationForm,
    user_context: CurrentUserContext,
    db: DBSession
):
    """
    Reject one or more pending curation operations by marking them as REJECTED.
    
    This endpoint allows rejecting any type of pending curation operation:
    - **delete**: Reject a site deletion request
    - **rename**: Reject a site rename request  
    - **location**: Reject a site location update request
    - **coordinates**: Reject a site coordinates update request
    - **merge**: Reject a site merge request
    
    **Parameters:**
    - **rejections**: List of rejection items (kitsa_id + operation_type)
    - **rejection_reason**: Optional global reason for all rejections
    
    **Response includes:**
    - **total_processed**: Total number of rejection requests processed
    - **successful_rejections**: Number of rejections that succeeded
    - **failed_rejections**: Number of rejections that failed
    - **total_records_updated**: Total database records updated
    - **results**: Detailed results for each individual rejection
        
    Example request for rejections:
    ```json
    {
        "rejections": [
            {
                "kitsa_id": "KS-99CBF696",
                "operation_type": "coordinates"
            },
            {
                "kitsa_id": "KS-BBE207C0", 
                "operation_type": "rename"
            },
            {
                "kitsa_id": "KS-A7A50E3C",
                "operation_type": "location"
            }
        ],
        "rejection_reason": "Data quality issues identified during review"
    }
    ```
    """
    form_data.user_id = user_context["user_id"]
    return await handler_reject_pending(form_data, db)


#=========================
# SITE UPDATION ROUTES
#=========================

@curation_router.post("/update/badges", summary="Update Site Is Verified / Is EHR Connected Badge")
@with_cache_invalidation(keys=["profile/site/info", "profile/site/simplified"], invalidation_keys=["profile_id"])
async def update_site_verified_ehr_status(
    form_data: SiteIsVerifiedAndEHRConnectedRequest,
    db: DBSession
):
    """
    Update the verification and EHR connection badge for a site.
    """
    return await handler_curation_update_badges(form_data, db)



@curation_router.post("/update/tags_notes", summary="Sites Tags and Notes Update")
async def update_site_tags_notes(
    form_data: SiteTagsNotesRequest,
    db: DBSession
):
    """
    Update tags and/or notes for a site in a single operation.
    
    **Flexible Updates:**
    - Update only tags by providing just the `tags` field
    - Update only notes by providing just the `notes` field  
    - Update both by providing both fields


    **Example Requests:**
    
    Update both tags and notes:
    ```json
    {
        "kitsa_id": "KS-129AA34F",
        "tags": ["cardiology", "oncology", "research"],
        "notes": "Updated based on latest site verification"
    }
    ```
    
    Update only tags:
    ```json
    {
        "kitsa_id": "KS-129AA34F", 
        "tags": ["emergency_medicine", "trauma"]
    }
    ```
    
    Update only notes:
    ```json
    {
        "kitsa_id": "KS-129AA34F",
        "notes": "Site verified and approved for clinical trials"
    }
    ```
    """
    
    return await handler_curation_update_tag_notes(form_data, db)



@curation_router.post("/update/org_association", summary="Update Organisation-Site Associations")
async def update_organisation_site_associations(
    form_data: UpdateOrganisationSiteAssociationForm,
    db: DBSession
):
    """
    Update organization-site associations for a specific site.
    
    Only the organizations specified in org_ids will remain associated with the site.
    Any existing associations not in the list will be removed.
    
    **Parameters:**
    - **site_id**: ID of the site to manage associations for
    - **org_ids**: List of organization IDs that should be associated with the site
    - **user_id**: ID of the user performing the operation (automatically added)
    
    **Response includes:**
    - **created_org_ids**: Organizations that were newly associated
    - **existing_org_ids**: Organizations that were already associated
    - **deleted_org_ids**: Organizations that were disassociated
    - **invalid_org_ids**: Organization IDs that don't exist
    
    Example request:
    ```json
    {
        "site_id": 123,
        "org_ids": [1, 2, 3]
    }
    ```
    """
    result = await handler_curation_update_org_site_association(form_data, db)

    result_status = getattr(result, "status", None)
    status_value = result_status.value if hasattr(result_status, "value") else str(result_status) if result_status is not None else None
    if status_value != "success":
        return result

    # Invalidate cache for all affected organizations (added, existing, and deleted)
    all_affected_org_ids = list(set(
        (result.created_org_ids if hasattr(result, "created_org_ids") else []) +
        (result.existing_org_ids if hasattr(result, "existing_org_ids") else []) +
        (result.deleted_org_ids if hasattr(result, "deleted_org_ids") else [])
    ))

    if all_affected_org_ids:
        try:
            from sqlalchemy import select
            from common.sqlalchemy_models.user.org import Organization
            from common.sqlalchemy_models.sites.site import KitsaSite

            redis = await get_redis_client()
            stmt = select(Organization.profile_id).where(Organization.id.in_(all_affected_org_ids))
            result_rows = await db.execute(stmt)
            profile_ids = [row[0] for row in result_rows.fetchall()]

            if profile_ids:
                await invalidate_cache_for_entities(
                    keys=["profile/org/sites"],
                    invalidation_params={"profile_id": profile_ids},
                    redis=redis
                )
            await invalidate_cache_for_entities(
                keys=["site_list/table"],
                invalidation_params={"org_id": all_affected_org_ids},
                redis=redis
            )

            site_stmt = select(KitsaSite.profile_id).where(KitsaSite.id == form_data.site_id)
            site_result = await db.execute(site_stmt)
            site_profile_id = site_result.scalar_one_or_none()
            if site_profile_id:
                await invalidate_cache_for_entities(
                    keys=["profile/site/managing_orgs", "profile/site/info"],
                    invalidation_params={"profile_id": site_profile_id},
                    redis=redis
                )
        except Exception as e:
            logger.error(f"Cache invalidation failed for org-site associations: {e}")

    return result


@curation_router.post("/update/bulk_add_org_to_sites", summary="Bulk Add Organization to Multiple Sites")
async def bulk_add_organization_to_sites(
    form_data: BulkAddOrgToSitesForm,
    db: DBSession
):
    """
    Associate a single organization with multiple sites at once.
    
    This endpoint allows you to efficiently associate many sites with one organization,
    which is useful for bulk operations like adding a new sponsor organization to 
    multiple trial sites.
    
    **Parameters:**
    - **site_ids**: List of site IDs to associate with the organization
    - **org_id**: Organization ID to associate with all specified sites
    
    **Response includes:**
    - **org_id**: The organization ID that was associated
    - **org_name**: The organization name
    - **total_sites_requested**: Total number of sites in the request
    - **created_associations**: Site IDs where new associations were created
    - **existing_associations**: Site IDs that were already associated
    - **invalid_site_ids**: Site IDs that don't exist
    
    **Features:**
    - Validates that the organization exists before processing
    - Identifies invalid site IDs and reports them
    - Skips sites that are already associated (idempotent)
    - Creates associations only for valid, unassociated sites
    - Provides detailed feedback on all operations
    
    Example request:
    ```json
    {
        "site_ids": [123, 456, 789, 101, 102],
        "org_id": 1
    }
    ```
    
    Example response:
    ```json
    {
        "org_id": 1,
        "org_name": "Kitsa",
        "total_sites_requested": 5,
        "created_associations": [123, 789, 102],
        "existing_associations": [456],
        "invalid_site_ids": [101],
        "status": "SUCCESS",
        "message": "Created associations for 3 sites. Found 1 existing associations. Ignored 1 invalid site IDs."
    }
    ```
    """
    result = await handler_curation_bulk_add_org_to_sites(form_data, db)

    result_status = getattr(result, "status", None)
    status_value = result_status.value if hasattr(result_status, "value") else str(result_status) if result_status is not None else None
    if status_value != "success":
        return result

    if form_data.org_id:
        try:
            from sqlalchemy import select
            from common.sqlalchemy_models.user.org import Organization
            from common.sqlalchemy_models.sites.site import KitsaSite

            redis = await get_redis_client()
            stmt = select(Organization.profile_id).where(Organization.id == form_data.org_id)
            result_row = await db.execute(stmt)
            profile_id = result_row.scalar_one_or_none()

            if profile_id:
                await invalidate_cache_for_entities(
                    keys=["profile/org/sites"],
                    invalidation_params={"profile_id": profile_id},
                    redis=redis
                )
            await invalidate_cache_for_entities(
                keys=["site_list/table"],
                invalidation_params={"org_id": form_data.org_id},
                redis=redis
            )

            if form_data.site_ids:
                site_stmt = select(KitsaSite.profile_id).where(KitsaSite.id.in_(form_data.site_ids))
                site_result = await db.execute(site_stmt)
                site_profile_ids = [row[0] for row in site_result.fetchall()]
                if site_profile_ids:
                    await invalidate_cache_for_entities(
                        keys=["profile/site/managing_orgs", "profile/site/info"],
                        invalidation_params={"profile_id": site_profile_ids},
                        redis=redis
                    )
        except Exception as e:
            logger.error(f"Cache invalidation failed for bulk_add_org_to_sites: {e}")

    return result


@curation_router.post("/update/bulk_remove_org_from_sites", summary="Bulk Remove Organization from Multiple Sites")
async def bulk_remove_organization_from_sites(
    form_data: BulkRemoveOrgFromSitesForm,
    db: DBSession
):
    """
    Remove a single organization from multiple sites at once.
    
    This endpoint allows you to efficiently disassociate many sites from one organization,
    which is useful for bulk operations like removing a sponsor organization from 
    multiple trial sites when a contract ends.
    
    **Parameters:**
    - **site_ids**: List of site IDs to disassociate from the organization
    - **org_id**: Organization ID to remove from all specified sites
    
    **Response includes:**
    - **org_id**: The organization ID that was disassociated
    - **org_name**: The organization name
    - **total_sites_requested**: Total number of sites in the request
    - **removed_associations**: Site IDs where associations were removed
    - **non_associated_sites**: Site IDs that were not associated
    - **invalid_site_ids**: Site IDs that don't exist
    
    **Features:**
    - Validates that the organization exists before processing
    - Identifies invalid site IDs and reports them
    - Skips sites that are not associated (idempotent)
    - Removes associations only for valid, associated sites
    - Provides detailed feedback on all operations
    
    Example request:
    ```json
    {
        "site_ids": [123, 456, 789, 101, 102],
        "org_id": 1
    }
    ```
    
    Example response:
    ```json
    {
        "org_id": 1,
        "org_name": "Kitsa",
        "total_sites_requested": 5,
        "removed_associations": [123, 456],
        "non_associated_sites": [789, 102],
        "invalid_site_ids": [101],
        "status": "SUCCESS",
        "message": "Removed associations for 2 sites. Found 2 sites that were not associated. Ignored 1 invalid site IDs."
    }
    ```
    """
    result = await handler_curation_bulk_remove_org_from_sites(form_data, db)

    result_status = getattr(result, "status", None)
    status_value = result_status.value if hasattr(result_status, "value") else str(result_status) if result_status is not None else None
    if status_value != "success":
        return result

    if form_data.org_id:
        try:
            from sqlalchemy import select
            from common.sqlalchemy_models.user.org import Organization
            from common.sqlalchemy_models.sites.site import KitsaSite

            redis = await get_redis_client()
            stmt = select(Organization.profile_id).where(Organization.id == form_data.org_id)
            result_row = await db.execute(stmt)
            profile_id = result_row.scalar_one_or_none()

            if profile_id:
                await invalidate_cache_for_entities(
                    keys=["profile/org/sites"],
                    invalidation_params={"profile_id": profile_id},
                    redis=redis
                )
            await invalidate_cache_for_entities(
                keys=["site_list/table"],
                invalidation_params={"org_id": form_data.org_id},
                redis=redis
            )

            if form_data.site_ids:
                site_stmt = select(KitsaSite.profile_id).where(KitsaSite.id.in_(form_data.site_ids))
                site_result = await db.execute(site_stmt)
                site_profile_ids = [row[0] for row in site_result.fetchall()]
                if site_profile_ids:
                    await invalidate_cache_for_entities(
                        keys=["profile/site/managing_orgs", "profile/site/info"],
                        invalidation_params={"profile_id": site_profile_ids},
                        redis=redis
                    )
        except Exception as e:
            logger.error(f"Cache invalidation failed for bulk_remove_org_from_sites: {e}")

    return result


@curation_router.post("/update/site_tags", summary="Update Site Tags in KitsaSite Table")
async def update_site_tags(
    form_data: SiteTagsUpdateRequest,
    db: DBSession
):
    """
    Update the site_tags column in the KitsaSite table for a specific site.
    
    This endpoint allows you to update tags stored directly in the sites.sites table,
    which is different from the tags in the site_curation_master table.
    
    **Parameters:**
    - **kitsa_id**: The Kitsa ID of the site to update
    - **site_tags**: List of tags to set for the site (replaces existing tags)
    
    **Response includes:**
    - **kitsa_id**: The Kitsa ID that was updated
    - **site_tags**: The new tags that were set
    - **status**: Success or error status
    - **message**: Detailed message about the operation
    
    Example request:
    ```json
    {
        "kitsa_id": "KS-129AA34F",
        "site_tags": ["teaching_hospital", "level_1_trauma", "research_center"]
    }
    ```
    """
    return await handler_curation_update_site_tags(form_data, db)


@curation_router.post("/update/team_members", summary="Update Site Curation Team Members")
async def update_team_members(
    form_data: TeamMemberUpdateRequest,
    db: DBSession
):
    """
    Update the team members associated with a site in the curation system.
    
    This endpoint allows you to manage the curation team for a site by specifying
    which users should have access and what roles they should have.
    
    **Parameters:**
    - **kitsa_id**: The Kitsa ID of the site to update team members for
    - **team_members**: List of team member objects with user_id and role
    
    **Roles:**
    - **KITSA_SITE_OWNER**: Primary owner with full access
    - **CURATION_TEAM_MEMBER**: Team member with curation access
    
    **Response includes:**
    - **kitsa_id**: The Kitsa ID that was updated
    - **added_members**: Team members that were added
    - **removed_members**: Team members that were removed
    - **status**: Success or error status
    - **message**: Detailed message about the operation
    
    **Notes:**
    - The same user can have multiple roles for the same site
    - Only the team members specified will remain; others will be removed
    
    Example request:
    ```json
    {
        "kitsa_id": "KS-129AA34F",
        "team_members": [
            {"user_id": "user123", "role": "KITSA_SITE_OWNER"},
            {"user_id": "user456", "role": "CURATION_TEAM_MEMBER"},
            {"user_id": "user456", "role": "KITSA_SITE_OWNER"}
        ]
    }
    ```
    """
    return await handler_curation_update_team_members(form_data, db)


@curation_router.post("/update/bulk_add_tags", summary="Bulk Add Tags to Site Curation Master")
async def bulk_add_tags(
    form_data: BulkAddTagsForm,
    db: DBSession
):
    """
    Add tags to multiple sites at once in the site_curation_master table.
    
    This endpoint allows you to efficiently add tags to many sites simultaneously,
    which is useful for bulk categorization or tagging operations.
    
    **Parameters:**
    - **kitsa_ids**: List of Kitsa IDs to add tags to
    - **tags**: Tags to add to all specified sites
    
    **Response includes:**
    - **total_sites_requested**: Total number of sites in the request
    - **updated_sites**: Kitsa IDs that were updated
    - **invalid_kitsa_ids**: Kitsa IDs that don't exist
    - **tags_added**: Tags that were added
    - **status**: Success or error status
    - **message**: Detailed message about the operation
    
    **Features:**
    - Tags are appended to existing tags (not replaced)
    - Duplicate tags are automatically prevented
    - Invalid Kitsa IDs are identified and reported
    - Provides detailed feedback on all operations
    
    Example request:
    ```json
    {
        "kitsa_ids": ["KS-129AA34F", "KS-991D687B", "KS-ABC12345"],
        "tags": ["cardiology", "research", "phase3"]
    }
    ```
    """
    return await handler_curation_bulk_add_tags(form_data, db)


@curation_router.post("/update/bulk_remove_tags", summary="Bulk Remove Tags from Site Curation Master")
async def bulk_remove_tags(
    form_data: BulkRemoveTagsForm,
    db: DBSession
):
    """
    Remove tags from multiple sites at once in the site_curation_master table.
    
    This endpoint allows you to efficiently remove tags from many sites simultaneously,
    which is useful for bulk cleanup or recategorization operations.
    
    **Parameters:**
    - **kitsa_ids**: List of Kitsa IDs to remove tags from
    - **tags**: Tags to remove from all specified sites
    
    **Response includes:**
    - **total_sites_requested**: Total number of sites in the request
    - **updated_sites**: Kitsa IDs that were updated
    - **invalid_kitsa_ids**: Kitsa IDs that don't exist
    - **tags_removed**: Tags that were removed
    - **status**: Success or error status
    - **message**: Detailed message about the operation
    
    **Features:**
    - Only removes specified tags; other tags remain
    - Invalid Kitsa IDs are identified and reported
    - Provides detailed feedback on all operations
    
    Example request:
    ```json
    {
        "kitsa_ids": ["KS-129AA34F", "KS-991D687B", "KS-ABC12345"],
        "tags": ["oncology", "phase2"]
    }
    ```
    """
    return await handler_curation_bulk_remove_tags(form_data, db)


@curation_router.post("/update/bulk_add_team_members", summary="Bulk Add Team Members to Sites")
async def bulk_add_team_members(
    form_data: BulkAddTeamMembersForm,
    db: DBSession
):
    """
    Add a team member with a specific role to multiple sites at once.
    
    This endpoint allows you to efficiently assign a user to many sites simultaneously,
    which is useful for onboarding new team members or assigning curation responsibilities.
    
    **Parameters:**
    - **kitsa_ids**: List of Kitsa IDs to add the team member to
    - **user_id**: User ID to add to all specified sites
    - **role**: Role to assign (KITSA_SITE_OWNER or CURATION_TEAM_MEMBER)
    
    **Roles:**
    - **KITSA_SITE_OWNER**: Primary owner with full access
    - **CURATION_TEAM_MEMBER**: Team member with curation access
    
    **Response includes:**
    - **total_sites_requested**: Total number of sites in the request
    - **added_to_sites**: Kitsa IDs where the member was added
    - **already_member_of_sites**: Kitsa IDs where the member already had this role
    - **invalid_kitsa_ids**: Kitsa IDs that don't exist
    - **user_id**: The user ID that was added
    - **role**: The role that was assigned
    - **status**: Success or error status
    - **message**: Detailed message about the operation
    
    **Features:**
    - Idempotent - won't create duplicates if already exists
    - Same user can have multiple roles for the same site
    - Invalid Kitsa IDs are identified and reported
    - Provides detailed feedback on all operations
    
    Example request:
    ```json
    {
        "kitsa_ids": ["KS-129AA34F", "KS-991D687B", "KS-ABC12345"],
        "user_id": "user123",
        "role": "CURATION_TEAM_MEMBER"
    }
    ```
    """
    return await handler_curation_bulk_add_team_members(form_data, db)


@curation_router.post("/update/bulk_remove_team_members", summary="Bulk Remove Team Members from Sites")
async def bulk_remove_team_members(
    form_data: BulkRemoveTeamMembersForm,
    db: DBSession
):
    """
    Remove a team member with a specific role from multiple sites at once.
    
    This endpoint allows you to efficiently remove a user from many sites simultaneously,
    which is useful for offboarding team members or removing curation responsibilities.
    
    **Parameters:**
    - **kitsa_ids**: List of Kitsa IDs to remove the team member from
    - **user_id**: User ID to remove from all specified sites
    - **role**: Role to remove (KITSA_SITE_OWNER or CURATION_TEAM_MEMBER)
    
    **Roles:**
    - **KITSA_SITE_OWNER**: Primary owner with full access
    - **CURATION_TEAM_MEMBER**: Team member with curation access
    
    **Response includes:**
    - **total_sites_requested**: Total number of sites in the request
    - **removed_from_sites**: Kitsa IDs where the member was removed
    - **not_member_of_sites**: Kitsa IDs where the member didn't have this role
    - **invalid_kitsa_ids**: Kitsa IDs that don't exist
    - **user_id**: The user ID that was removed
    - **role**: The role that was removed
    - **status**: Success or error status
    - **message**: Detailed message about the operation
    
    **Features:**
    - Only removes the specific user+role combination
    - If user has multiple roles, only the specified role is removed
    - Invalid Kitsa IDs are identified and reported
    - Provides detailed feedback on all operations
    
    Example request:
    ```json
    {
        "kitsa_ids": ["KS-129AA34F", "KS-991D687B", "KS-ABC12345"],
        "user_id": "user123",
        "role": "CURATION_TEAM_MEMBER"
    }
    ```
    """
    return await handler_curation_bulk_remove_team_members(form_data, db)


@curation_router.post("/update/bulk_add_site_tags", summary="Bulk Add Site Tags to KitsaSite Table")
async def bulk_add_site_tags(
    form_data: BulkAddSiteTagsForm,
    db: DBSession
):
    """
    Add site_tags to multiple sites at once in the KitsaSite table (sites.sites).
    
    This endpoint allows you to efficiently add site_tags to many sites simultaneously,
    which is useful for bulk categorization operations on the main sites table.
    
    **Table:** sites.sites (KitsaSite)  
    **Column:** site_tags
    
    **Parameters:**
    - **kitsa_ids**: List of Kitsa IDs to add site_tags to
    - **site_tags**: Site tags to add to all specified sites
    
    **Response includes:**
    - **total_sites_requested**: Total number of sites in the request
    - **updated_sites**: Kitsa IDs that were updated
    - **invalid_kitsa_ids**: Kitsa IDs that don't exist
    - **site_tags_added**: Site tags that were added
    - **status**: Success or error status
    - **message**: Detailed message about the operation
    
    **Features:**
    - Site tags are appended to existing tags (not replaced)
    - Duplicate tags are automatically prevented
    - Invalid Kitsa IDs are identified and reported
    - Provides detailed feedback on all operations
    
    **Difference from /update/bulk_add_tags:**
    - `/update/bulk_add_tags`: Updates `tags` column in `site_curation_master` table
    - `/update/bulk_add_site_tags`: Updates `site_tags` column in `sites.sites` table
    
    Example request:
    ```json
    {
        "kitsa_ids": ["KS-129AA34F", "KS-991D687B", "KS-ABC12345"],
        "site_tags": ["teaching_hospital", "level_1_trauma", "research_center"]
    }
    ```
    """
    return await handler_site_bulk_add_site_tags(form_data, db)


@curation_router.post("/update/bulk_remove_site_tags", summary="Bulk Remove Site Tags from KitsaSite Table")
async def bulk_remove_site_tags(
    form_data: BulkRemoveSiteTagsForm,
    db: DBSession
):
    """
    Remove site_tags from multiple sites at once in the KitsaSite table (sites.sites).
    
    This endpoint allows you to efficiently remove site_tags from many sites simultaneously,
    which is useful for bulk cleanup or recategorization operations on the main sites table.
    
    **Table:** sites.sites (KitsaSite)  
    **Column:** site_tags
    
    **Parameters:**
    - **kitsa_ids**: List of Kitsa IDs to remove site_tags from
    - **site_tags**: Site tags to remove from all specified sites
    
    **Response includes:**
    - **total_sites_requested**: Total number of sites in the request
    - **updated_sites**: Kitsa IDs that were updated
    - **invalid_kitsa_ids**: Kitsa IDs that don't exist
    - **site_tags_removed**: Site tags that were removed
    - **status**: Success or error status
    - **message**: Detailed message about the operation
    
    **Features:**
    - Only removes specified tags; other tags remain
    - Invalid Kitsa IDs are identified and reported
    - Provides detailed feedback on all operations
    
    **Difference from /update/bulk_remove_tags:**
    - `/update/bulk_remove_tags`: Updates `tags` column in `site_curation_master` table
    - `/update/bulk_remove_site_tags`: Updates `site_tags` column in `sites.sites` table
    
    Example request:
    ```json
    {
        "kitsa_ids": ["KS-129AA34F", "KS-991D687B", "KS-ABC12345"],
        "site_tags": ["level_1_trauma", "research_center"]
    }
    ```
    """
    return await handler_site_bulk_remove_site_tags(form_data, db)


@curation_router.post("/update/affiliated_groups", summary="Update Affiliated Groups in KitsaSite Table")
async def update_affiliated_groups(
    form_data: AffiliatedGroupsUpdateRequest,
    db: DBSession
):
    """
    Update the affiliated_groups column in the KitsaSite table for a specific site.

    **Parameters:**
    - **kitsa_id**: The Kitsa ID of the site to update
    - **affiliated_groups**: List of groups to set for the site (replaces existing groups)

    Example request:
    ```json
    {
        "kitsa_id": "KS-129AA34F",
        "affiliated_groups": ["Group A", "Group B"]
    }
    ```
    """
    return await handler_curation_update_affiliated_groups(form_data, db)


@curation_router.post("/update/bulk_add_affiliated_groups", summary="Bulk Add Affiliated Groups to KitsaSite Table")
async def bulk_add_affiliated_groups(
    form_data: BulkAddAffiliatedGroupsForm,
    db: DBSession
):
    """
    Add affiliated_groups to multiple sites at once in the KitsaSite table (sites.sites).

    **Table:** sites.sites (KitsaSite)
    **Column:** affiliated_groups

    **Parameters:**
    - **kitsa_ids**: List of Kitsa IDs to add affiliated groups to
    - **affiliated_groups**: Groups to add to all specified sites (appended, no duplicates)

    Example request:
    ```json
    {
        "kitsa_ids": ["KS-129AA34F", "KS-991D687B"],
        "affiliated_groups": ["Group A", "Group B"]
    }
    ```
    """
    return await handler_site_bulk_add_affiliated_groups(form_data, db)


@curation_router.post("/update/bulk_remove_affiliated_groups", summary="Bulk Remove Affiliated Groups from KitsaSite Table")
async def bulk_remove_affiliated_groups(
    form_data: BulkRemoveAffiliatedGroupsForm,
    db: DBSession
):
    """
    Remove affiliated_groups from multiple sites at once in the KitsaSite table (sites.sites).

    **Table:** sites.sites (KitsaSite)
    **Column:** affiliated_groups

    **Parameters:**
    - **kitsa_ids**: List of Kitsa IDs to remove affiliated groups from
    - **affiliated_groups**: Groups to remove from all specified sites

    Example request:
    ```json
    {
        "kitsa_ids": ["KS-129AA34F", "KS-991D687B"],
        "affiliated_groups": ["Group A"]
    }
    ```
    """
    return await handler_site_bulk_remove_affiliated_groups(form_data, db)


#=========================
# DELETION ROUTES
#=========================

@curation_router.post("/submit-delete", summary="Submit Sites for Deletion Review")
async def submit_sites_for_deletion(
    form_data: SubmitDeleteSitesForm,
    user_context: CurrentUserContext,
    db: DBSession
):
    """
    Submit multiple sites for deletion review. This creates pending deletion records
    that need to be approved before the sites are actually deleted.
    
    - **site_ids**: List of site IDs to be deleted
    - **reason**: Explanation for why the sites should be deleted
    
    Example request:
    ```json
    {
        "site_ids": [1001, 1002, 1003],
        "reason": "Duplicate entries found in database"
    }
    ```
    """
    form_data.user_id = user_context["user_id"]
    return await handler_submit_delete_sites(form_data, db)


@curation_router.post("/approve-delete", summary="Approve Site Deletions")
async def approve_site_deletions(
    form_data: ApproveDeleteSitesForm,
    user_context: CurrentUserContext,
    db: DBSession
):
    """
    Approve pending site deletions. This will actually delete the sites
    that were previously submitted for deletion.
    
    - **kitsa_ids**: List of Kitsa IDs to approve for deletion
    
    Example request:
    ```json
    {
        "kitsa_ids": ["KS-12345678", "KS-87654321"]
    }
    ```
    """
    form_data.user_id = user_context["user_id"]
    return await handler_approve_delete_sites(form_data, db)


@curation_router.post("/delete-immediate", summary="Delete Sites Immediately (No Approval)")
async def delete_sites_immediate(
    form_data: NoApproveDeleteSitesForm,
    user_context: CurrentUserContext,
    db: DBSession
):
    """
    Delete multiple sites immediately without approval workflow.
    ⚠️ **ADMIN ONLY** - This bypasses the approval process and deletes sites immediately.
    
    - **site_ids**: List of site IDs to delete immediately
    - **reason**: Explanation for immediate deletion
    
    Example request:
    ```json
    {
        "site_ids": [1001, 1002, 1003],
        "reason": "Admin deletion - duplicate entries"
    }
    ```
    """
    form_data.user_id = user_context["user_id"]
    return await handler_no_approve_delete_sites(form_data, db)


#=========================
# RENAME ROUTES
#=========================

@curation_router.post("/submit-rename", summary="Submit Sites for Rename Review")
async def submit_sites_for_rename(
    form_data: SubmitRenameSitesForm,
    user_context: CurrentUserContext,
    db: DBSession
):
    """
    Submit multiple sites for rename review. This creates pending rename records
    that need to be approved before the sites are actually renamed.
    
    - **site_renames**: List of objects with site_id and new_name for each site
    - **reason**: Explanation for why the sites should be renamed
    
    Example request:
    ```json
    {
        "site_renames": [
            {"site_id": 1001, "new_name": "Mayo Clinic Rochester"},
            {"site_id": 1002, "new_name": "Cleveland Clinic Main Campus"}
        ],
        "reason": "Official name changes from facility registrations"
    }
    ```
    """
    form_data.user_id = user_context["user_id"]
    return await handler_submit_rename_sites(form_data, db)


@curation_router.post("/approve-rename", summary="Approve Site Renames")
async def approve_site_renames(
    form_data: ApproveRenameSitesForm,
    user_context: CurrentUserContext,
    db: DBSession
):
    """
    Approve pending site renames. This will actually rename the sites
    that were previously submitted for rename.
    
    - **kitsa_ids**: List of Kitsa IDs to approve for rename
    
    Example request:
    ```json
    {
        "kitsa_ids": ["KS-12345678", "KS-87654321"]
    }
    ```
    """
    form_data.user_id = user_context["user_id"]
    result = await handler_approve_rename_sites(form_data, db)
    
    # Invalidate cache for all sites that were renamed
    if form_data.kitsa_ids:
        try:
            # Query to get profile_ids for all kitsa_ids
            from sqlalchemy import select
            from common.sqlalchemy_models.sites.site import KitsaSite
            
            stmt = select(KitsaSite.profile_id).where(KitsaSite.kitsa_id.in_(form_data.kitsa_ids))
            result_rows = await db.execute(stmt)
            profile_ids = [row[0] for row in result_rows.fetchall()]
            
            if profile_ids:
                redis = await get_redis_client()
                await invalidate_cache_for_entities(
                    keys=["profile/site/info", "profile/site/simplified"],
                    invalidation_params={"profile_id": profile_ids},
                    redis=redis
                )
        except Exception as e:
            logger.error(f"Cache invalidation failed for approve-rename: {e}")
    
    return result


@curation_router.post("/rename-immediate", summary="Rename Sites Immediately (No Approval)")
async def rename_sites_immediate(
    form_data: NoApproveRenameSitesForm,
    user_context: CurrentUserContext,
    db: DBSession
):
    """
    Rename multiple sites immediately without approval workflow.
    ⚠️ **ADMIN ONLY** - This bypasses the approval process and renames sites immediately.
    
    - **site_renames**: List of objects with site_id and new_name for each site
    - **reason**: Explanation for why the sites are being renamed
    
    Example request:
    ```json
    {
        "site_renames": [
            {"site_id": 1001, "new_name": "Mayo Clinic Rochester"},
            {"site_id": 1002, "new_name": "Cleveland Clinic Main Campus"}
        ],
        "reason": "Admin rename - official name changes"
    }
    ```
    """
    form_data.user_id = user_context["user_id"]
    result = await handler_no_approve_rename_sites(form_data, db)
    
    # Invalidate cache for all sites that were renamed
    if form_data.site_renames:
        try:
            # Extract site_ids from form_data
            site_ids = [item.site_id for item in form_data.site_renames]
            
            # Query to get profile_ids for all site_ids
            from sqlalchemy import select
            from common.sqlalchemy_models.sites.site import KitsaSite
            
            stmt = select(KitsaSite.profile_id).where(KitsaSite.id.in_(site_ids))
            result_rows = await db.execute(stmt)
            profile_ids = [row[0] for row in result_rows.fetchall()]
            
            if profile_ids:
                redis = await get_redis_client()
                await invalidate_cache_for_entities(
                    keys=["profile/site/info", "profile/site/simplified"],
                    invalidation_params={"profile_id": profile_ids},
                    redis=redis
                )
        except Exception as e:
            logger.error(f"Cache invalidation failed for rename-immediate: {e}")
    
    return result


#=========================
# LOCATION ROUTES
#=========================

@curation_router.post("/submit-location", summary="Submit Sites for Location and Coordinates Update Review")
async def submit_sites_for_location_update(
    form_data: SubmitLocationSitesForm,
    user_context: CurrentUserContext,
    db: DBSession
):
    """
    Submit multiple sites for location and coordinates update review. This creates pending location and coordinates records
    that need to be approved before the sites are actually updated.
    
    - **site_locations**: List of objects with site_id, location data, and optionally coordinate data for each site
    - **reason**: Explanation for why the locations/coordinates should be updated
    
    Example request:
    ```json
    {
        "site_locations": [
            {
                "site_id": 1001,
                "address": "123 Medical Center Drive",
                "address2": "Suite 100",
                "city": "New York",
                "state": "NY",
                "zip": "10001",
                "country": "USA",
                "latitude": 40.7128,
                "longitude": -74.0060,
                "coordinate_source": "geocoded"
            },
            {
                "site_id": 1002,
                "address": "456 Hospital Ave",
                "city": "Boston",
                "state": "MA",
                "zip": "02101",
                "country": "USA",
                "latitude": 42.3601,
                "longitude": -71.0589,
                "coordinate_source": "geocoded"
            }
        ],
        "reason": "Address and coordinate corrections from official records"
    }
    ```
    """
    form_data.user_id = user_context["user_id"]
    return await handler_submit_location_sites(form_data, db)


@curation_router.post("/approve-location", summary="Approve Site Location and Coordinates Updates")
async def approve_site_location_updates(
    form_data: ApproveLocationSitesForm,
    user_context: CurrentUserContext,
    db: DBSession
):
    """
    Approve pending site location and coordinates updates. This will actually update the site locations
    and coordinates that were previously submitted for update.
    
    - **kitsa_ids**: List of Kitsa IDs to approve for location and coordinates update
    
    Example request:
    ```json
    {
        "kitsa_ids": ["KS-12345678", "KS-87654321"]
    }
    ```
    """
    form_data.user_id = user_context["user_id"]
    result = await handler_approve_location_sites(form_data, db)
    
    # Invalidate cache for all sites that had location updates
    if form_data.kitsa_ids:
        try:
            # Query to get profile_ids for all kitsa_ids
            from sqlalchemy import select
            from common.sqlalchemy_models.sites.site import KitsaSite
            
            stmt = select(KitsaSite.profile_id).where(KitsaSite.kitsa_id.in_(form_data.kitsa_ids))
            result_rows = await db.execute(stmt)
            profile_ids = [row[0] for row in result_rows.fetchall()]
            
            if profile_ids:
                redis = await get_redis_client()
                await invalidate_cache_for_entities(
                    keys=["profile/site/info", "profile/site/simplified"],
                    invalidation_params={"profile_id": profile_ids},
                    redis=redis
                )
        except Exception as e:
            logger.error(f"Cache invalidation failed for approve-location: {e}")
    
    return result


@curation_router.post("/location-immediate", summary="Update Site Locations and Coordinates Immediately (No Approval)")
async def update_site_locations_immediate(
    form_data: NoApproveLocationSitesForm,
    user_context: CurrentUserContext,
    db: DBSession
):
    """
    Update multiple site locations and coordinates immediately without approval workflow.
    ⚠️ **ADMIN ONLY** - This bypasses the approval process and updates locations and coordinates immediately.
    
    - **site_locations**: List of objects with site_id, location data, and optionally coordinate data for each site
    - **reason**: Explanation for why the locations/coordinates are being updated
    
    Example request:
    ```json
    {
        "site_locations": [
            {
                "site_id": 1001,
                "address": "123 Medical Center Drive",
                "address2": "Suite 100",
                "city": "New York",
                "state": "NY",
                "zip": "10001",
                "country": "USA",
                "latitude": 40.7128,
                "longitude": -74.0060,
                "coordinate_source": "geocoded"
            }
        ],
        "reason": "Admin location and coordinates update - address corrections"
    }
    ```
    """
    form_data.user_id = user_context["user_id"]
    result = await handler_no_approve_location_sites(form_data, db)
    
    # Invalidate cache for all sites that had location updates
    if form_data.site_locations:
        try:
            # Extract site_ids from form_data
            site_ids = [item.site_id for item in form_data.site_locations]
            
            # Query to get profile_ids for all site_ids
            from sqlalchemy import select
            from common.sqlalchemy_models.sites.site import KitsaSite
            
            stmt = select(KitsaSite.profile_id).where(KitsaSite.id.in_(site_ids))
            result_rows = await db.execute(stmt)
            profile_ids = [row[0] for row in result_rows.fetchall()]
            
            if profile_ids:
                redis = await get_redis_client()
                await invalidate_cache_for_entities(
                    keys=["profile/site/info", "profile/site/simplified"],
                    invalidation_params={"profile_id": profile_ids},
                    redis=redis
                )
        except Exception as e:
            logger.error(f"Cache invalidation failed for location-immediate: {e}")
    
    return result


#=========================
# COORDINATES ROUTES
#=========================

@curation_router.post("/submit-coordinates", summary="Submit Sites for Coordinates Update Review")
async def submit_sites_for_coordinates_update(
    form_data: SubmitCoordinatesSitesForm,
    user_context: CurrentUserContext,
    db: DBSession
):
    """
    Submit multiple sites for coordinates update review. This creates pending coordinates records
    that need to be approved before the sites are actually updated.
    
    - **site_coordinates**: List of objects with site_id and coordinate data for each site
    - **reason**: Explanation for why the coordinates should be updated
    
    Example request:
    ```json
    {
        "site_coordinates": [
            {
                "site_id": 1001,
                "latitude": 40.7128,
                "longitude": -74.0060,
                "coordinate_source": "geocoded"
            },
            {
                "site_id": 1002,
                "latitude": 42.3601,
                "longitude": -71.0589,
                "coordinate_source": "manual"
            }
        ],
        "reason": "Coordinates correction from geocoding service"
    }
    ```
    """
    form_data.user_id = user_context["user_id"]
    return await handler_submit_coordinates_sites(form_data, db)


@curation_router.post("/approve-coordinates", summary="Approve Site Coordinates Updates")
async def approve_site_coordinates_updates(
    form_data: ApproveCoordinatesSitesForm,
    user_context: CurrentUserContext,
    db: DBSession
):
    """
    Approve pending site coordinates updates. This will actually update the site coordinates
    that were previously submitted for update.
    
    - **kitsa_ids**: List of Kitsa IDs to approve for coordinates update
    
    Example request:
    ```json
    {
        "kitsa_ids": ["KS-12345678", "KS-87654321"]
    }
    ```
    """
    form_data.user_id = user_context["user_id"]
    result = await handler_approve_coordinates_sites(form_data, db)
    
    # Invalidate cache for all sites that had coordinates updates
    if form_data.kitsa_ids:
        try:
            # Query to get profile_ids for all kitsa_ids
            from sqlalchemy import select
            from common.sqlalchemy_models.sites.site import KitsaSite
            
            stmt = select(KitsaSite.profile_id).where(KitsaSite.kitsa_id.in_(form_data.kitsa_ids))
            result_rows = await db.execute(stmt)
            profile_ids = [row[0] for row in result_rows.fetchall()]
            
            if profile_ids:
                redis = await get_redis_client()
                await invalidate_cache_for_entities(
                    keys=["profile/site/info", "profile/site/simplified"],
                    invalidation_params={"profile_id": profile_ids},
                    redis=redis
                )
        except Exception as e:
            logger.error(f"Cache invalidation failed for approve-coordinates: {e}")
    
    return result


@curation_router.post("/coordinates-immediate", summary="Update Site Coordinates Immediately (No Approval)")
async def update_site_coordinates_immediate(
    form_data: NoApproveCoordinatesSitesForm,
    user_context: CurrentUserContext,
    db: DBSession
):
    """
    Update multiple site coordinates immediately without approval workflow.
    ⚠️ **ADMIN ONLY** - This bypasses the approval process and updates coordinates immediately.
    
    - **site_coordinates**: List of objects with site_id and coordinate data for each site
    - **reason**: Explanation for why the coordinates are being updated
    
    Example request:
    ```json
    {
        "site_coordinates": [
            {
                "site_id": 1001,
                "latitude": 40.7128,
                "longitude": -74.0060,
                "coordinate_source": "geocoded"
            }
        ],
        "reason": "Admin coordinates update - geocoding corrections"
    }
    ```
    """
    form_data.user_id = user_context["user_id"]
    result = await handler_no_approve_coordinates_sites(form_data, db)
    
    # Invalidate cache for all sites that had coordinates updates
    if form_data.site_coordinates:
        try:
            # Extract site_ids from form_data
            site_ids = [item.site_id for item in form_data.site_coordinates]
            
            # Query to get profile_ids for all site_ids
            from sqlalchemy import select
            from common.sqlalchemy_models.sites.site import KitsaSite
            
            stmt = select(KitsaSite.profile_id).where(KitsaSite.id.in_(site_ids))
            result_rows = await db.execute(stmt)
            profile_ids = [row[0] for row in result_rows.fetchall()]
            
            if profile_ids:
                redis = await get_redis_client()
                await invalidate_cache_for_entities(
                    keys=["profile/site/info", "profile/site/simplified"],
                    invalidation_params={"profile_id": profile_ids},
                    redis=redis
                )
        except Exception as e:
            logger.error(f"Cache invalidation failed for coordinates-immediate: {e}")
    
    return result


#=========================
# MERGE ROUTES
#=========================

@curation_router.post("/submit-merge", summary="Submit Sites for Merge Review")
async def submit_sites_for_merge(
    form_data: SubmitMergeSitesForm,
    user_context: CurrentUserContext,
    db: DBSession
):
    """
    Submit multiple child sites to be merged into a single parent site. This creates pending merge records
    that need to be approved before the sites are actually merged.
    
    - **parent_site_id**: The site ID that will become the parent (merge target)
    - **child_site_ids**: List of site IDs to be merged into the parent site
    - **reason**: Explanation for why the sites should be merged
    
    Example request:
    ```json
    {
        "parent_site_id": 1001,
        "child_site_ids": [1002, 1003, 1004],
        "reason": "Duplicate facilities identified - merging into primary location"
    }
    ```
    """
    form_data.user_id = user_context["user_id"]
    return await handler_submit_merge_sites(form_data, db)


@curation_router.post("/approve-merge", summary="Approve Site Merges")
async def approve_site_merges(
    form_data: ApproveMergeSitesForm,
    user_context: CurrentUserContext,
    db_m: WebsiteDB,
    db_t: PortalDB
):
    """
    Approve pending site merges. This will actually merge the child sites into the parent site
    that were previously submitted for merge.
    
    - **kitsa_ids**: List of Kitsa IDs to approve for merge (these should be the child sites)
    
    Example request:
    ```json
    {
        "kitsa_ids": ["KS-12345678", "KS-87654321", "KS-11223344"]
    }
    ```
    """
    form_data.user_id = user_context["user_id"]
    return await handler_approve_merge_sites(form_data, db_t, db_m)


@curation_router.post("/merge-immediate", summary="Merge Sites Immediately (No Approval)")
async def merge_sites_immediate(
    form_data: NoApproveMergeSitesForm,
    user_context: CurrentUserContext,
    db_m: WebsiteDB,
    db_t: PortalDB
):
    """
    Merge multiple child sites into a parent site immediately without approval workflow.
    ⚠️ **ADMIN ONLY** - This bypasses the approval process and merges sites immediately.
    
    - **parent_site_id**: The site ID that will become the parent (merge target)
    - **child_site_ids**: List of site IDs to be merged into the parent site
    - **reason**: Explanation for why the sites are being merged
    
    Example request:
    ```json
    {
        "parent_site_id": 1001,
        "child_site_ids": [1002, 1003, 1004],
        "reason": "Admin merge - duplicate facilities identified"
    }
    ```
    """
    form_data.user_id = user_context["user_id"]
    return await handler_no_approve_merge_sites(form_data, db_t, db_m)