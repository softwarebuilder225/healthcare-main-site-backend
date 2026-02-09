"""
Handler for assigning organizations to an IESource.
This creates/updates MyPreScreening records for each organization assigned to an IESource.
"""

import logging
from fastapi import HTTPException, status
from sqlalchemy.future import select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy import and_, delete
from sqlalchemy.dialects.postgresql import insert
from pydantic import BaseModel, Field
from typing import List, Optional

from common.db.dependencies import DBSession
from common.models.api_models import StandardResponse, ResponseStatus
from common.sqlalchemy_models.my_trials.prescreening.ie import IESource, KitsaIESplit, IESourceTrialInfo
from common.sqlalchemy_models.my_trials.prescreening.pre_screening import (
    MyPreScreening,
    PreScreeningTrialInfo,
    PreScreeningStatus,
    PreScreeningEligibilitiesWeight,
)

logger = logging.getLogger(__name__)


class UpdateOrganizationsForm(BaseModel):
    """
    Request parameters for updating organization assignments to an IESource.
    
    This form syncs the desired state: compares input org_ids with current assignments
    and automatically adds new orgs, removes unassigned orgs, and reactivates archived ones.
    """
    user_id:    Optional[int]   = Field(None, description="User ID making the request")
    trial_id:   Optional[int]   = Field(None, description="Trial PK")
    org_ids:    List[int]       = Field(..., description="List of organization IDs that should be assigned (empty list removes all)")

    permanently_delete: Optional[bool] = Field(False, description="If True, permanently delete removed orgs. If False, archive them.")

    model_config = {
        "json_schema_extra": {
            "example": {
                "user_id": 47,
                "trial_id": 123,
                "org_ids": [881, 882, 883],
                "permanently_delete": False
            }
        }
    }


async def get_ie_source(trial_id: int, db: DBSession) -> tuple[IESource, Optional[IESourceTrialInfo]]:
    """Get IESource and its associated IESourceTrialInfo"""
    query = (
        select(IESource, IESourceTrialInfo)
        .outerjoin(IESourceTrialInfo, IESource.id == IESourceTrialInfo.ie_source_id)
        .where(IESource.id == trial_id)
    )
    result = await db.execute(query)
    row = result.first()
    
    if not row:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"IESource not found for id={trial_id}"
        )
    
    ie_source, trial_info = row
    return ie_source, trial_info


async def get_existing_prescreenings(ie_source_id: int, db: DBSession) -> dict:
    """Get existing MyPreScreening records for an IESource, organized by org_id"""
    query = select(MyPreScreening).where(
        MyPreScreening.trial_id_ie_source == ie_source_id
    )
    result = await db.execute(query)
    prescreenings = result.scalars().all()

    # Return as dict keyed by org_id for easy lookup
    return {ps.org_id: ps for ps in prescreenings}


async def get_ie_splits(ie_source_id: int, db: DBSession) -> List[KitsaIESplit]:
    """Get all KitsaIESplit records for an IESource"""
    query = select(KitsaIESplit).where(
        KitsaIESplit.ie_source_id == ie_source_id
    ).order_by(KitsaIESplit.criteria_id)
    
    result = await db.execute(query)
    return result.scalars().all()


async def populate_eligibility_weights(
    prescreening: MyPreScreening,
    ie_splits: List[KitsaIESplit],
    db: DBSession,
    user_id: int,
):
    """
    Populate PreScreeningEligibilitiesWeight records for a new prescreening
    using default weights from KitsaIESplit
    """
    if not ie_splits:
        logger.warning(f"No IE splits found for prescreening {prescreening.id}")
        return
    
    # Prepare records to insert
    records_to_insert = []
    for ie_split in ie_splits:
        records_to_insert.append({
            'org_id': prescreening.org_id,
            'trial_id': prescreening.id,
            'criteria_type': ie_split.criteria_type,
            'criteria_id': ie_split.criteria_id,
            'criteria_text': ie_split.criteria_text,
            'criteria_weight': ie_split.criteria_weight,
            'created_by': user_id,
            'updated_by': user_id,
        })
    
    if records_to_insert:
        logger.info(f"Inserting {len(records_to_insert)} eligibility weights for org {prescreening.org_id}")
        
        # Use bulk insert
        stmt = insert(PreScreeningEligibilitiesWeight).values(records_to_insert)
        stmt = stmt.on_conflict_do_nothing(
            constraint='uq_my_pre_screening_eligibilities_weight'
        )
        await db.execute(stmt)


async def create_prescreening_for_org(
    org_id: int,
    ie_source: IESource,
    ie_source_trial_info: Optional[IESourceTrialInfo],
    ie_splits: List[KitsaIESplit],
    db: DBSession,
    user_id: int,
) -> MyPreScreening:
    """Create a new MyPreScreening record for an organization and populate weights"""
    
    # Create MyPreScreening record
    new_prescreening = MyPreScreening(
        pre_screening_uq_id=MyPreScreening.generate_pre_screening_id(),
        org_id=org_id,
        trial_identifier=ie_source_trial_info.trial_display_name if ie_source_trial_info else ie_source.trial_id,
        trial_id_ie_source=ie_source.id,
        protocol_version_name=ie_source.version_name or f"v{ie_source.version_id}",
        status=PreScreeningStatus.DRAFT,
        tags=[],
        notes=None,
        created_by=user_id,
        updated_by=user_id,
    )
    
    db.add(new_prescreening)
    await db.flush()  # Get the ID without committing
    
    # Create PreScreeningTrialInfo, populate from IESourceTrialInfo if available
    trial_info = PreScreeningTrialInfo(
        trial_id=new_prescreening.id,
        trial_title=ie_source_trial_info.trial_title if ie_source_trial_info else None,
        conditions=ie_source_trial_info.conditions if ie_source_trial_info else [],
        trial_info=ie_source_trial_info.trial_info if ie_source_trial_info else None,
        sponsors=ie_source_trial_info.sponsors if ie_source_trial_info else [],
        created_by=user_id,
        updated_by=user_id,
    )
    
    db.add(trial_info)
    await db.flush()
    
    # Populate eligibility weights from IE splits
    await populate_eligibility_weights(new_prescreening, ie_splits, db, user_id)
    
    return new_prescreening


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
    - Adds new organizations (creates MyPreScreening records and populates weights)
    - Removes unassigned organizations (archives or deletes based on permanently_delete flag)
    - Reactivates archived organizations if they're in the input
    - Keeps existing active assignments unchanged
    """
    # 1. Get the IESource with its trial info
    ie_source, ie_source_trial_info = await get_ie_source(form.trial_id, db)
    
    # 2. Get IE splits for this IESource
    ie_splits = await get_ie_splits(ie_source.id, db)
    if not ie_splits:
        logger.warning(f"No IE splits found for IESource {ie_source.id}")
    
    # 3. Get existing prescreenings for this IESource
    existing_prescreenings = await get_existing_prescreenings(ie_source.id, db)
    
    # 4. Determine what to add, remove, and keep
    input_org_ids = set(form.org_ids)
    existing_org_ids = set(existing_prescreenings.keys())
    
    orgs_to_add = input_org_ids - existing_org_ids
    orgs_to_remove = existing_org_ids - input_org_ids
    orgs_to_keep = input_org_ids & existing_org_ids
    
    # 5. Track what we're doing
    created = []
    reactivated = []
    unchanged = []
    archived = []
    deleted = []
    
    # 6. Process organizations to add (new assignments)
    for org_id in orgs_to_add:
        new_prescreening = await create_prescreening_for_org(
            org_id, ie_source, ie_source_trial_info, ie_splits, db, form.user_id
        )

        created.append({
            "org_id": org_id,
            "pre_screening_uq_id": new_prescreening.pre_screening_uq_id,
            "id": new_prescreening.id,
        })
    
    # 7. Process organizations to keep (check if any need reactivation)
    for org_id in orgs_to_keep:
        prescreening = existing_prescreenings[org_id]

        # Check if weights exist, if not, populate them
        weight_check = await db.execute(
            select(PreScreeningEligibilitiesWeight).where(
                and_(
                    PreScreeningEligibilitiesWeight.org_id == org_id,
                    PreScreeningEligibilitiesWeight.trial_id == prescreening.id
                )
            ).limit(1)
        )
        if not weight_check.scalar_one_or_none():
            logger.info(f"Populating missing weights for reactivated org {org_id}")
            await populate_eligibility_weights(prescreening, ie_splits, db, form.user_id)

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
    
    # 8. Process organizations to remove (no longer in input)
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
    
    # 9. Commit all changes
    try:
        await db.commit()
    except SQLAlchemyError as e:
        await db.rollback()
        logger.error(f"Error updating organization assignments: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to update organization assignments"
        )
    
    # 10. Build response message
    message_parts = []
    if created:
        message_parts.append(f"Added {len(created)} new organization(s) with default weights")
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
                "weights_populated": len(created) > 0,
                "action": "permanent_deletion" if form.permanently_delete else "archiving"
            }
        }
    )


async def handler(form: UpdateOrganizationsForm, db: DBSession):
    """
    Handler for updating organization assignments to an IESource.
    
    This handler syncs the desired state by comparing input org_ids with current assignments.
    It automatically:
    - Adds new organizations (creates MyPreScreening records and populates default weights)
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
        trial_id=1,
        org_ids=[1, 105],
        permanently_delete=False
    )
    result = test_handler(handler, request, stage='prd')
    print(result)
    
    # # Test 2: Add more organizations (keeps existing, adds new)
    # print("\n" + "=" * 60)
    # print("Test 2: Add more organizations")
    # print("=" * 60)
    # request = UpdateOrganizationsForm(
    #     user_id=47,
    #     trial_id=123,
    #     org_ids=[881, 882, 883, 884, 885],  # Added 884, 885
    #     permanently_delete=False
    # )
    # result = test_handler(handler, request, stage='dev')
    # print(result)
    
    # # Test 3: Remove some organizations (archives 884, 885)
    # print("\n" + "=" * 60)
    # print("Test 3: Remove some organizations (archive)")
    # print("=" * 60)
    # request = UpdateOrganizationsForm(
    #     user_id=47,
    #     trial_id=123,
    #     org_ids=[881, 882, 883],  # Removed 884, 885
    #     permanently_delete=False
    # )
    # result = test_handler(handler, request, stage='dev')
    # print(result)
    
    # # Test 4: Reactivate archived organization
    # print("\n" + "=" * 60)
    # print("Test 4: Reactivate archived organization")
    # print("=" * 60)
    # request = UpdateOrganizationsForm(
    #     user_id=47,
    #     trial_id=123,
    #     org_ids=[881, 882, 883, 884],  # Bring back 884
    #     permanently_delete=False
    # )
    # result = test_handler(handler, request, stage='dev')
    # print(result)
    
    # # Test 5: Remove all organizations
    # print("\n" + "=" * 60)
    # print("Test 5: Remove all organizations (archive)")
    # print("=" * 60)
    # request = UpdateOrganizationsForm(
    #     user_id=47,
    #     trial_id=123,
    #     org_ids=[],  # Empty list removes all
    #     permanently_delete=False
    # )
    # result = test_handler(handler, request, stage='dev')
    # print(result)
