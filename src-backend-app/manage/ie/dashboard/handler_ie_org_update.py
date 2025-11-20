"""
Handler for assigning organizations to an IESource.
This creates/updates MyPreScreening records for each organization assigned to an IESource.
"""

import logging
from fastapi import HTTPException, status
from sqlalchemy.future import select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy import and_, delete
from pydantic import BaseModel, Field
from typing import List, Optional

from common.db.dependencies import DBSession
from common.models.api_models import StandardResponse, ResponseStatus
from common.sqlalchemy_models.smart_match.ie import IESource, KitsaIESplit
from common.sqlalchemy_models.smart_match.pre_screening import (
    MyPreScreening,
    PreScreeningTrialInfo,
    PreScreeningStatus
)

logger = logging.getLogger(__name__)


class UpdateOrganizationsForm(BaseModel):
    """
    Request parameters for updating organization assignments to an IESource.
    
    This form syncs the desired state: compares input org_ids with current assignments
    and automatically adds new orgs, removes unassigned orgs, and reactivates archived ones.
    """
    user_id:    Optional[int]   = Field(None, description="User ID making the request")
    trial_id:   Optional[str]   = Field(None, description="Trial identifier (NCT ID)")
    version_id: Optional[int]   = Field(None, description="Version ID of the IESource")
    org_ids:    List[int]       = Field(..., description="List of organization IDs that should be assigned (empty list removes all)")

    permanently_delete: Optional[bool] = Field(False, description="If True, permanently delete removed orgs. If False, archive them.")

    model_config = {
        "json_schema_extra": {
            "example": {
                "user_id": 47,
                "trial_id": "NCT05966480",
                "version_id": 1,
                "org_ids": [881, 882, 883],
                "permanently_delete": False
            }
        }
    }


async def get_ie_source(trial_id: str, version_id: int, db: DBSession) -> IESource:
    """Get IESource by trial_id and version_id"""
    query = select(IESource).where(
        and_(
            IESource.trial_id == trial_id,
            IESource.version_id == version_id
        )
    )
    result = await db.execute(query)
    ie_source = result.scalar_one_or_none()
    
    if not ie_source:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"IESource not found for trial_id={trial_id}, version_id={version_id}"
        )
    
    return ie_source


async def get_existing_prescreenings(ie_source_id: int, db: DBSession) -> dict:
    """Get existing MyPreScreening records for an IESource, organized by org_id"""
    query = select(MyPreScreening).where(
        MyPreScreening.trial_id_ie_source == ie_source_id
    )
    result = await db.execute(query)
    prescreenings = result.scalars().all()

    # Return as dict keyed by org_id for easy lookup
    return {ps.org_id: ps for ps in prescreenings}


async def create_prescreening_for_org(
    org_id: int,
    ie_source: IESource,
    db: DBSession
) -> MyPreScreening:
    """Create a new MyPreScreening record for an organization"""
    
    # Create MyPreScreening record
    new_prescreening = MyPreScreening(
        pre_screening_uq_id=MyPreScreening.generate_pre_screening_id(),
        org_id=org_id,
        trial_identifier=ie_source.trial_id,
        trial_id_ie_source=ie_source.id,
        protocol_version_name=ie_source.version_name or f"v{ie_source.version_id}",
        status=PreScreeningStatus.DRAFT,
        tags=[],
        notes=None
    )
    
    db.add(new_prescreening)
    await db.flush()  # Get the ID without committing
    
    # Create PreScreeningTrialInfo
    trial_info = PreScreeningTrialInfo(
        trial_id=new_prescreening.id,
        trial_title=None,  # To be populated from external source
        conditions=[],
        trial_info=None,
        sponsors=[]
    )
    
    db.add(trial_info)
    
    return new_prescreening


async def copy_ie_splits_to_prescreening(
    source_prescreening: MyPreScreening,
    target_prescreening: MyPreScreening,
    db: DBSession
) -> int:
    """
    Copy KitsaIESplit records from one prescreening to another.
    Returns the number of records copied.
    """
    # Get IESplit records from a reference prescreening (if any exists)
    query = select(KitsaIESplit).where(
        KitsaIESplit.trial_id == source_prescreening.id
    )
    result = await db.execute(query)
    ie_splits = result.scalars().all()

    copied_count = 0
    for split in ie_splits:
        new_split = KitsaIESplit(
            trial_id=target_prescreening.id,
            criteria_type=split.criteria_type,
            criteria_id=split.criteria_id,
            criteria_text=split.criteria_text,
            criteria_weight=split.criteria_weight,
            query_mapping_relation=split.query_mapping_relation,
            query_mapping_description=split.query_mapping_description,
            criteria_info=split.criteria_info,
            criteria_run_mechanism=split.criteria_run_mechanism
        )
        db.add(new_split)
        copied_count += 1
    
    return copied_count


async def archive_prescreening(prescreening: MyPreScreening, db: DBSession):
    """Archive a prescreening by setting status to ARCHIVED"""
    prescreening.status = PreScreeningStatus.ARCHIVED
    # Note: SQLAlchemy will track this change, no need to add to session


async def delete_prescreening(prescreening: MyPreScreening, db: DBSession):
    """Permanently delete a prescreening and all related records"""
    # Due to cascade="all, delete-orphan" in relationships, 
    # deleting MyPreScreening will cascade to related tables
    await db.delete(prescreening)


async def update_organizations(form: UpdateOrganizationsForm, db: DBSession):
    """
    Update organization assignments for an IESource by syncing desired state.
    
    Compares the input org_ids with existing assignments and:
    - Adds new organizations (creates MyPreScreening records)
    - Removes unassigned organizations (archives or deletes based on permanently_delete flag)
    - Reactivates archived organizations if they're in the input
    - Keeps existing active assignments unchanged
    """
    # 1. Get the IESource
    ie_source = await get_ie_source(form.trial_id, form.version_id, db)
    
    # 2. Get existing prescreenings for this IESource
    existing_prescreenings = await get_existing_prescreenings(ie_source.id, db)
    
    # 3. Determine what to add, remove, and keep
    input_org_ids = set(form.org_ids)
    existing_org_ids = set(existing_prescreenings.keys())
    
    orgs_to_add = input_org_ids - existing_org_ids
    orgs_to_remove = existing_org_ids - input_org_ids
    orgs_to_keep = input_org_ids & existing_org_ids
    
    # 4. Track what we're doing
    created = []
    reactivated = []
    unchanged = []
    archived = []
    deleted = []
    
    # Find a reference prescreening for copying IESplits (use the first active one)
    reference_prescreening = None
    for ps in existing_prescreenings.values():
        if ps.status != PreScreeningStatus.ARCHIVED:
            reference_prescreening = ps
            break
    if not reference_prescreening and existing_prescreenings:
        # If all are archived, use any one
        reference_prescreening = next(iter(existing_prescreenings.values()))
    
    # 5. Process organizations to add (new assignments)
    for org_id in orgs_to_add:
        new_prescreening = await create_prescreening_for_org(org_id, ie_source, db)
        
        # Copy IE splits from reference prescreening if available
        copied_splits = 0
        if reference_prescreening:
            copied_splits = await copy_ie_splits_to_prescreening(
                reference_prescreening,
                new_prescreening,
                db
            )
        
        created.append({
            "org_id": org_id,
            "pre_screening_uq_id": new_prescreening.pre_screening_uq_id,
            "id": new_prescreening.id,
            "copied_ie_splits": copied_splits
        })
    
    # 6. Process organizations to keep (check if any need reactivation)
    for org_id in orgs_to_keep:
        prescreening = existing_prescreenings[org_id]
        
        if prescreening.status == PreScreeningStatus.ARCHIVED:
            # Reactivate archived prescreening
            prescreening.status = PreScreeningStatus.DRAFT
            reactivated.append({
                "org_id": org_id,
                "pre_screening_uq_id": prescreening.pre_screening_uq_id,
                "id": prescreening.id,
                "previous_status": "archived"
            })
        else:
            # Already active, keep unchanged
            unchanged.append({
                "org_id": org_id,
                "pre_screening_uq_id": prescreening.pre_screening_uq_id,
                "id": prescreening.id,
                "status": prescreening.status.value
            })
    
    # 7. Process organizations to remove (no longer in input)
    for org_id in orgs_to_remove:
        prescreening = existing_prescreenings[org_id]
        
        if form.permanently_delete:
            # Permanently delete
            await delete_prescreening(prescreening, db)
            deleted.append({
                "org_id": org_id,
                "pre_screening_uq_id": prescreening.pre_screening_uq_id,
                "id": prescreening.id
            })
        else:
            # Archive only if not already archived
            if prescreening.status != PreScreeningStatus.ARCHIVED:
                await archive_prescreening(prescreening, db)
                archived.append({
                    "org_id": org_id,
                    "pre_screening_uq_id": prescreening.pre_screening_uq_id,
                    "id": prescreening.id
                })
            else:
                # Already archived, just note it
                archived.append({
                    "org_id": org_id,
                    "pre_screening_uq_id": prescreening.pre_screening_uq_id,
                    "id": prescreening.id,
                    "note": "already_archived"
                })
    
    # 8. Commit all changes
    try:
        await db.commit()
    except SQLAlchemyError as e:
        await db.rollback()
        logger.error(f"Error updating organization assignments: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to update organization assignments"
        )
    
    # 9. Build response message
    message_parts = []
    if created:
        message_parts.append(f"Added {len(created)} new organization(s)")
    if reactivated:
        message_parts.append(f"Reactivated {len(reactivated)} archived organization(s)")
    if archived:
        message_parts.append(f"Archived {len(archived)} organization(s)")
    if deleted:
        message_parts.append(f"Permanently deleted {len(deleted)} organization(s)")
    if unchanged:
        message_parts.append(f"{len(unchanged)} organization(s) unchanged")
    
    if not message_parts:
        message = "No changes made"
    else:
        message = ". ".join(message_parts) + "."
    
    return StandardResponse(
        status=ResponseStatus.SUCCESS,
        message=message,
        data={
            "ie_source": {
                "id": ie_source.id,
                "trial_id": ie_source.trial_id,
                "version_id": ie_source.version_id,
                "version_name": ie_source.version_name
            },
            "created": created,
            "reactivated": reactivated,
            "unchanged": unchanged,
            "archived": archived,
            "deleted": deleted,
            "summary": {
                "input_org_count": len(form.org_ids),
                "added": len(created),
                "reactivated": len(reactivated),
                "unchanged": len(unchanged),
                "archived": len(archived),
                "deleted": len(deleted),
                "action": "permanent_deletion" if form.permanently_delete else "archiving"
            }
        }
    )


async def handler(form: UpdateOrganizationsForm, db: DBSession):
    """
    Handler for updating organization assignments to an IESource.
    
    This handler syncs the desired state by comparing input org_ids with current assignments.
    It automatically:
    - Adds new organizations (creates MyPreScreening records)
    - Removes unassigned organizations (archives or deletes)
    - Reactivates archived organizations if they're in the input
    - Keeps existing active assignments unchanged
    """
    try:
        return await update_organizations(form, db)
    except SQLAlchemyError as dbe:
        logger.error(f"Database error updating organization assignments: {str(dbe)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Database error occurred while updating organization assignments"
        )
    except Exception as e:
        if isinstance(e, HTTPException):
            raise
        logger.error(f"Unexpected error updating organization assignments: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="An error occurred updating organization assignments"
        )


if __name__ == "__main__":
    from common.utils.utils_test import test_handler

    # Test 1: Assign initial organizations
    print("=" * 60)
    print("Test 1: Assign initial organizations")
    print("=" * 60)
    request = UpdateOrganizationsForm(
        user_id=47,
        trial_id="NCT05966480",
        version_id=1,
        org_ids=[881, 882, 883],
        permanently_delete=False
    )
    result = test_handler(handler, request, stage='dev')
    print(result)
    
    # Test 2: Add more organizations (keeps existing, adds new)
    print("\n" + "=" * 60)
    print("Test 2: Add more organizations")
    print("=" * 60)
    request = UpdateOrganizationsForm(
        user_id=47,
        trial_id="NCT05966480",
        version_id=1,
        org_ids=[881, 882, 883, 884, 885],  # Added 884, 885
        permanently_delete=False
    )
    result = test_handler(handler, request, stage='dev')
    print(result)
    
    # Test 3: Remove some organizations (archives 884, 885)
    print("\n" + "=" * 60)
    print("Test 3: Remove some organizations (archive)")
    print("=" * 60)
    request = UpdateOrganizationsForm(
        user_id=47,
        trial_id="NCT05966480",
        version_id=1,
        org_ids=[881, 882, 883],  # Removed 884, 885
        permanently_delete=False
    )
    result = test_handler(handler, request, stage='dev')
    print(result)
    
    # Test 4: Reactivate archived organization
    print("\n" + "=" * 60)
    print("Test 4: Reactivate archived organization")
    print("=" * 60)
    request = UpdateOrganizationsForm(
        user_id=47,
        trial_id="NCT05966480",
        version_id=1,
        org_ids=[881, 882, 883, 884],  # Bring back 884
        permanently_delete=False
    )
    result = test_handler(handler, request, stage='dev')
    print(result)
    
    # Test 5: Remove all organizations
    print("\n" + "=" * 60)
    print("Test 5: Remove all organizations (archive)")
    print("=" * 60)
    request = UpdateOrganizationsForm(
        user_id=47,
        trial_id="NCT05966480",
        version_id=1,
        org_ids=[],  # Empty list removes all
        permanently_delete=False
    )
    result = test_handler(handler, request, stage='dev')
    print(result)
