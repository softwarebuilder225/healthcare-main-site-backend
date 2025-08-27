import logging
from pydantic import BaseModel, Field
from typing import List, Optional
from sqlalchemy import select, and_

from common.db.dependencies import DBSession
from common.models.api_models import StandardResponse, ResponseStatus
from common.sqlalchemy_models.sites.site import KitsaSite
from common.sqlalchemy_models.sites.curation import (
    SiteCurationMerge, CurationVerificationStatus
)

logger = logging.getLogger(__name__)


class SubmitMergeSitesForm(BaseModel):
    """Request model for submitting sites for merge"""
    parent_site_id: int = Field(..., description="Parent site ID to merge all children into")
    child_site_ids: List[int] = Field(..., description="List of child site IDs to merge into parent")
    reason: str = Field(..., description="Reason for merge")
    user_id: Optional[int] = Field(None, description="ID of the user submitting the merge")

    model_config = {
        "json_schema_extra": {
            "example": {
                "parent_site_id": 1001,
                "child_site_ids": [1002, 1003, 1004],
                "reason": "Duplicate sites found - merging into primary location",
                "user_id": 123
            }
        }
    }


async def handler(form: SubmitMergeSitesForm, db: DBSession):
    """Submit sites for merge review"""
    try:
        # Validate that child_site_ids is not empty
        if not form.child_site_ids:
            return StandardResponse(
                status=ResponseStatus.ERROR,
                message="No child site IDs provided",
                data=None
            )
        
        # Validate that parent is not in children list
        if form.parent_site_id in form.child_site_ids:
            return StandardResponse(
                status=ResponseStatus.ERROR,
                message="Parent site ID cannot be in child site IDs list",
                data=None
            )
        
        successful_submissions = []
        failed_submissions = []
        
        # Get all sites (parent + children) in a single query for efficiency
        all_site_ids = [form.parent_site_id] + form.child_site_ids
        all_sites_query = select(KitsaSite).where(KitsaSite.id.in_(all_site_ids))
        all_sites_result = await db.execute(all_sites_query)
        all_sites = all_sites_result.scalars().all()
        
        # Separate parent and child sites
        sites_by_id = {site.id: site for site in all_sites}
        parent_site = sites_by_id.get(form.parent_site_id)
        
        # Validate parent site exists
        if not parent_site:
            return StandardResponse(
                status=ResponseStatus.ERROR,
                message=f"Parent site with ID {form.parent_site_id} not found",
                data=None
            )
        
        parent_kitsa_id = parent_site.kitsa_id
        
        # Get all child sites that exist and their kitsa_ids
        child_sites = []
        missing_child_ids = []
        for child_id in form.child_site_ids:
            child_site = sites_by_id.get(child_id)
            if child_site:
                child_sites.append(child_site)
            else:
                missing_child_ids.append(child_id)
        
        # Add missing child sites to failed submissions
        for missing_id in missing_child_ids:
            failed_submissions.append({
                "child_site_id": missing_id,
                "parent_site_id": form.parent_site_id,
                "error": f"Child site with ID {missing_id} not found"
            })
        
        # STRICT VALIDATION - If ANY child sites are missing, abort entire operation
        if missing_child_ids:
            return StandardResponse(
                status=ResponseStatus.ERROR,
                message=f"Missing child sites detected - aborting entire batch operation: {missing_child_ids}",
                data={
                    "validation_errors": [f"Child sites not found: {missing_child_ids}"],
                    "total_requested": len(form.child_site_ids),
                    "total_successful": 0,
                    "total_failed": len(form.child_site_ids)
                }
            )
        
        # Get all child kitsa_ids for bulk queries
        child_kitsa_ids = [site.kitsa_id for site in child_sites]
        
        # Check for existing merge records (both PENDING and APPROVED) for ALL children in one query
        existing_merges_query = select(SiteCurationMerge).where(
            and_(
                SiteCurationMerge.kitsa_id.in_(child_kitsa_ids),
                SiteCurationMerge.status.in_([CurationVerificationStatus.PENDING, CurationVerificationStatus.APPROVED])
            )
        )
        existing_merges_result = await db.execute(existing_merges_query)
        existing_merges = existing_merges_result.scalars().all()
        
        # Separate PENDING and APPROVED merges in Python
        pending_kitsa_ids = {merge.kitsa_id for merge in existing_merges if merge.status == CurationVerificationStatus.PENDING}
        approved_merges_by_kitsa = {merge.kitsa_id: merge for merge in existing_merges if merge.status == CurationVerificationStatus.APPROVED}
        
        # Process each child site with bulk validation results - ALL OR NOTHING approach
        new_merge_records = []
        validation_errors = []
        
        for child_site in child_sites:
            child_kitsa_id = child_site.kitsa_id
            child_site_id = child_site.id
            
            # Check if child has pending merge
            if child_kitsa_id in pending_kitsa_ids:
                validation_errors.append(f"Child site {child_kitsa_id} already has pending merge curation changes")
                break  # Stop on first error
            
            # Check if child is already merged
            if child_kitsa_id in approved_merges_by_kitsa:
                existing_merge = approved_merges_by_kitsa[child_kitsa_id]
                validation_errors.append(f"Child site {child_kitsa_id} is already merged into {existing_merge.target_kitsa_id}")
                break  # Stop on first error
        
        # If ANY validation failed, abort the entire operation
        if validation_errors:
            return StandardResponse(
                status=ResponseStatus.ERROR,
                message=f"Validation failed - aborting entire batch operation: {'; '.join(validation_errors)}",
                data={
                    "validation_errors": validation_errors,
                    "total_requested": len(form.child_site_ids),
                    "total_successful": 0,
                    "total_failed": len(form.child_site_ids)
                }
            )
        
        # All validations passed - create merge records for ALL children
        for child_site in child_sites:
            child_kitsa_id = child_site.kitsa_id
            child_site_id = child_site.id
            
            # Create new merge record for bulk insertion
            new_merge_record = SiteCurationMerge(
                kitsa_id=child_kitsa_id,
                target_kitsa_id=parent_kitsa_id,
                is_current=False,
                change_reason=form.reason,
                status=CurationVerificationStatus.PENDING
            )
            new_merge_records.append(new_merge_record)
            
            successful_submissions.append({
                "child_site_id": child_site_id,
                "parent_site_id": form.parent_site_id,
                "child_kitsa_id": child_kitsa_id,
                "parent_kitsa_id": parent_kitsa_id,
                "child_profile_id": child_site.profile_id,
                "parent_profile_id": parent_site.profile_id
            })
            
            logger.info(f"Successfully submitted merge of site {child_site_id} (kitsa_id: {child_kitsa_id}) into site {form.parent_site_id} (kitsa_id: {parent_kitsa_id}) by user {form.user_id}")
        
        # Bulk insert all new merge records
        if new_merge_records:
            db.add_all(new_merge_records)
        
        # Commit all successful changes
        await db.commit()
        
        return StandardResponse(
            status=ResponseStatus.SUCCESS,
            message=f"Successfully submitted all {len(successful_submissions)} child sites for merge into parent {form.parent_site_id}",
            data={
                "successful_submissions": successful_submissions,
                "failed_submissions": [],
                "parent_site_id": form.parent_site_id,
                "total_requested": len(form.child_site_ids),
                "total_successful": len(successful_submissions),
                "total_failed": 0
            }
        )
        
    except Exception as e:
        await db.rollback()
        logger.error(f"Error submitting sites for merge: {str(e)}")
        return StandardResponse(
            status=ResponseStatus.ERROR,
            message=f"Error submitting sites for merge: {str(e)}",
            data=None
        )


if __name__ == "__main__":
    from common.utils.utils_test import test_handler
    
    request = SubmitMergeSitesForm(
        parent_site_id=150124,
        child_site_ids=[152182, 151008],
        reason="Test merge submission",
        user_id=1
    )
    
    result = test_handler(handler, request, stage='dev')
    print(result)