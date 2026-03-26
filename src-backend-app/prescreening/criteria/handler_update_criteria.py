import logging
from typing                         import Any, Dict, List, Tuple, Optional
from collections                    import defaultdict
from concurrent.futures             import ThreadPoolExecutor, as_completed

from pydantic                       import BaseModel, Field
from sqlalchemy                     import and_, select, update
from sqlalchemy.dialects.postgresql import insert

from common.db.dependencies                 import DBSession  
from common.sqlalchemy_models.my_trials.prescreening   import KitsaIESplit,MyPreScreening, IESource,SmartMatchDetails, SmartMatch,PreScreeningEligibilitiesWeight
from common.models.api_models               import StandardResponse, ResponseStatus
from common.utils.prescreen.smart_match     import calculate_smart_match_score, get_criteria_weight_mapping


logger = logging.getLogger(__name__)


class CriteriaUpdateForm(BaseModel):
    user_id   : Optional[int] = Field(None, description="User ID making the request - Added by system")
    org_id    : Optional[int] = Field(None, description="Organization ID")
    trial_id  : Optional[int] = Field(None, description="Trial ID of the trial")

    criteria_weights:   Dict[str, List[Dict[str, Any]]] = Field(..., description="Criteria weights to be updated")
    batch_size:         Optional[int] = Field(500, description="Batch size for bulk upsert operations")
    active_org_type:    Optional[str] = Field(None, description="Active organization type - Used when org_id is not provided")

    model_config = {
        "json_schema_extra": {
            "org_id":4,
            "trial_id":123,
            "batch_size": 1000,
            "criteria_weights":{
                "inclusion":[
                    {
                        "criteria_id":1,
                        "criteria_weight_category":"highest"
                    },
                    {
                        "criteria_id":2,
                        "criteria_weight_category":"highest"
                    },
                    {
                        "criteria_id":3,
                        "criteria_weight_category":"lowest"
                    }
                ],
                "exclusion":[
                    {
                        "criteria_id":15,
                        "criteria_weight_category":"highest"
                    },
                    {
                        "criteria_id":16,
                        "criteria_weight_category":"high"
                    },
                    {
                        "criteria_id":17,
                        "criteria_weight_category":"medium"
                    }
                ]
            }
        }
    }


def calculate_volunteer_score(volunteer_data: Tuple[str, List], org_id: str, trial_id: str ) -> Tuple[str, dict, dict]:
    """
    Calculate smart match score for a single volunteer
    
    Args:
        volunteer_data: Tuple containing volunteer_id and list of detail records
        org_id: Organization ID
        nct_id: NCT ID
        version_id: Version ID
        job_id: Job ID
        last_updated_user_id: Last updated user ID
        
    Returns:
        Tuple containing volunteer_id, smart match score, and update dict
    """
    volunteer_id, detail_records = volunteer_data
    
    # Prepare data structure for calculate_smart_match_score function
    sm_detail = {
        "org_id": org_id, 
        "volunteer_id": volunteer_id, 
        "trial_id": trial_id, 
    }
    
    for rec, criteria_weight in detail_records:
        sm_detail_info = {
            "criteria_id": rec.criteria_id,
            "criteria_weight": criteria_weight,
            "match": rec.match,
            "verified": rec.verified,
        }
        
        if rec.criteria_type in ['inclusion', 'exclusion']:
            if rec.criteria_type not in sm_detail:
                sm_detail[rec.criteria_type] = []
            sm_detail[rec.criteria_type].append(sm_detail_info)
        else:
            if rec.criteria_type not in sm_detail:
                sm_detail[rec.criteria_type] = sm_detail_info
    
    # Calculate new smart match score
    sm_score = calculate_smart_match_score(sm_detail)
    
    if sm_score:
        update_dict = {
            "org_id": org_id,
            "volunteer_id": volunteer_id,
            "trial_id": trial_id,
            "smart_match_score": sm_score['smart_match_score'],
            "smart_match_final_exclusion_met": sm_score['smart_match_final_exclusion_met'],
            "status_smart_match_final": sm_score['status_smart_match_final'],
        }
        return (volunteer_id, sm_score, update_dict)
    
    return (volunteer_id, None, None)


####################################################################################
# Bulk Upserts for Tables
####################################################################################
async def bulk_upsert_smart_match(session, smart_match_dicts, batch_size=500):
    """
    Bulk upsert records to the SmartMatch table without parallel processing.

    Before upserting:
    - Validates that all records share the same org_id and trial_id, raising an exception if not.
    - Sets smart_match_score = NULL for any existing SmartMatch rows with the same org_id/trial_id
      whose volunteer_id is NOT present in smart_match_dicts (full score refresh).

    Args:
        session: Database session.
        smart_match_dicts: List of dictionaries containing records to upsert.
        batch_size: Size of each batch (default: 500).
    """
    if not smart_match_dicts:
        logger.info("No records to upsert in Smart Match Table")
        return

    # ------------------------------------------------------------------
    # 1. Validate all records share the same org_id and trial_id
    # ------------------------------------------------------------------
    org_ids   = {d['org_id']   for d in smart_match_dicts}
    trial_ids = {d['trial_id'] for d in smart_match_dicts}

    if len(org_ids) != 1:
        raise ValueError(
            f"bulk_upsert_smart_match requires all records to have the same org_id, "
            f"but found multiple: {org_ids}"
        )

    if len(trial_ids) != 1:
        raise ValueError(
            f"bulk_upsert_smart_match requires all records to have the same trial_id, "
            f"but found multiple: {trial_ids}"
        )

    org_id   = org_ids.pop()
    trial_id = trial_ids.pop()

    # ------------------------------------------------------------------
    # 2. Null out smart_match_score for volunteers NOT in the upsert list
    # ------------------------------------------------------------------
    upsert_volunteer_ids = [d['volunteer_id'] for d in smart_match_dicts]

    null_stmt = (
        update(SmartMatch)
        .where(
            SmartMatch.org_id   == org_id,
            SmartMatch.trial_id == trial_id,
            SmartMatch.volunteer_id.not_in(upsert_volunteer_ids),
            SmartMatch.smart_match_score != None,
        )
        .values(smart_match_score=None)
    )
    null_response = await session.execute(null_stmt)
    logger.info(
        f"Nulled {null_response.rowcount} records' smart_match_score for volunteers not in the upsert list "
        f"(org_id={org_id}, trial_id={trial_id})"
    )

    # ------------------------------------------------------------------
    # 3. Upsert the provided records
    # ------------------------------------------------------------------
    logger.info(f"Upserting {len(smart_match_dicts)} records in Smart Match Table")

    stmt = insert(SmartMatch).values(smart_match_dicts)
    stmt = stmt.on_conflict_do_update(
        index_elements=[SmartMatch.org_id, SmartMatch.volunteer_id, SmartMatch.trial_id],
        set_={col: stmt.excluded[col] for col in smart_match_dicts[0].keys()}
    )
    await session.execute(stmt)

async def handler(form: CriteriaUpdateForm, db: DBSession) -> Dict[str, Any]:
    try:
        org_id = form.org_id
        user_id = form.user_id
        trial_id = form.trial_id
        criteria_weights = form.criteria_weights
        batch_size = form.batch_size or 500

        result = await db.execute(
            select(IESource)
            .join(MyPreScreening, IESource.id == MyPreScreening.trial_id_ie_source)
            .where(MyPreScreening.id == trial_id)
        )
        eligibilities_query = result.scalar_one_or_none()
        if eligibilities_query is None:
            return StandardResponse(
                status=ResponseStatus.ERROR,
                message=f"No eligibilities found for trial_id: {trial_id}",
                data=None
            )

        if criteria_weights:
            logger.info(f"Updating criteria weights for trial_id: {trial_id} and org_id: {org_id}")
            ie_sentences_query = await db.execute(select(KitsaIESplit,  PreScreeningEligibilitiesWeight
                            ).join(IESource, IESource.id == KitsaIESplit.ie_source_id)
                            .join(MyPreScreening,and_(IESource.id == MyPreScreening.trial_id_ie_source,
                                                      MyPreScreening.org_id == org_id,
                                                      MyPreScreening.id == trial_id
                                                      )
                            ).outerjoin(PreScreeningEligibilitiesWeight,
                                and_(
                                    KitsaIESplit.criteria_type  == PreScreeningEligibilitiesWeight.criteria_type,
                                    KitsaIESplit.criteria_id    == PreScreeningEligibilitiesWeight.criteria_id,
                                    PreScreeningEligibilitiesWeight.trial_id == MyPreScreening.id,
                                )
                            ).order_by(KitsaIESplit.criteria_id
                            ))
            ie_sentences_query = ie_sentences_query.all()
            logger.info(f"Fetched {len(ie_sentences_query)} records for updating criteria weights.")
            records_to_upsert = []
            for global_rec, trial_rec in ie_sentences_query:
                current_weight = trial_rec.criteria_weight if trial_rec else global_rec.criteria_weight
                for criteria_type in ['inclusion', 'exclusion']:
                    if global_rec.criteria_type == criteria_type:
                        for criteria_weight in criteria_weights.get(criteria_type,[]):
                            if global_rec.criteria_id == criteria_weight['criteria_id']:
                                # Check if weight category is provided
                                if 'criteria_weight_category' in criteria_weight:
                                    category        = criteria_weight['criteria_weight_category'].lower()
                                    current_weight  = get_criteria_weight_mapping(category)
                                # If direct weight is provided
                                elif 'criteria_weight' in criteria_weight:
                                    current_weight  = criteria_weight['criteria_weight']
                                break

                records_to_upsert.append({
                    'org_id': org_id,
                    'trial_id': trial_id,
                    'criteria_type': global_rec.criteria_type,
                    'criteria_id': global_rec.criteria_id,
                    'criteria_text': global_rec.criteria_text,
                    'criteria_weight': current_weight
                })

            # Update values in PreScreeningEligibilitiesWeight     
            if records_to_upsert:
                logger.info(f"Upserting {len(records_to_upsert)} records to PreScreeningEligibilitiesWeight")
                stmt = insert(PreScreeningEligibilitiesWeight).values(records_to_upsert)
                stmt = stmt.on_conflict_do_update(
                    constraint='uq_my_pre_screening_eligibilities_weight',
                    set_={
                        'criteria_weight': stmt.excluded.criteria_weight,
                        'criteria_text': stmt.excluded.criteria_text,
                    }
                )
                await db.execute(stmt)
                await db.commit()

            #################################################################################################
            # Call Smart match Score Calculator to recalculate the score for all eligible volunteers
            #################################################################################################
            if records_to_upsert:
                logger.info("Recalculating smart match scores for eligible volunteers")
                # fetch eligible volunteer ids
                eligible_volunteers = (
                select(SmartMatch.volunteer_id).select_from(
                    SmartMatch
                )
                .distinct()
                .filter(
                    SmartMatch.org_id               == org_id,
                    SmartMatch.trial_id             == trial_id,
                ).alias('eligible_volunteers')
                )

                sm_query_detail = select(
                    SmartMatchDetails, 
                    PreScreeningEligibilitiesWeight.criteria_weight
                ).outerjoin(
                    PreScreeningEligibilitiesWeight,
                    and_(
                        SmartMatchDetails.org_id        == PreScreeningEligibilitiesWeight.org_id,
                        SmartMatchDetails.trial_id        == PreScreeningEligibilitiesWeight.trial_id,
                        SmartMatchDetails.criteria_type == PreScreeningEligibilitiesWeight.criteria_type,
                        SmartMatchDetails.criteria_id   == PreScreeningEligibilitiesWeight.criteria_id
                    )
                ).filter(
                    SmartMatchDetails.org_id        == org_id,
                    SmartMatchDetails.trial_id        == trial_id,
                    SmartMatchDetails.volunteer_id.in_(
                        select(eligible_volunteers.c.volunteer_id)
                ))

                existing_smart_match_details = (await db.execute(sm_query_detail)).all()

                if len(existing_smart_match_details) == 0:
                    logger.info("NOTE: Smart Match Details not found for volunteers for updating smart match scores for org_id: {}".format(org_id))
                else:
                    # Group SmartMatchDetails by volunteer_id
                    volunteer_details = defaultdict(list)
                    for record in existing_smart_match_details:
                        detail, weight = record
                        volunteer_details[detail.volunteer_id].append((detail, weight))

                    logger.info("Number of volunteers for sm update: {} for org_id:{}".format(len(volunteer_details), org_id))

                    # Process volunteers in parallel batches
                    all_updates = []

                    with ThreadPoolExecutor(max_workers=min(10, len(volunteer_details))) as executor:
                        futures = []
                        
                        # Submit all calculation tasks to thread pool
                        for volunteer_id, detail_records in volunteer_details.items():
                            future = executor.submit(
                                calculate_volunteer_score,
                                (volunteer_id, detail_records),
                                org_id,
                                trial_id,
                            )
                            futures.append(future)
                        
                        # Collect results as they complete
                        success_count = 0
                        for future in as_completed(futures):
                            try:
                                volunteer_id, sm_score, update_dict = future.result()
                                if sm_score and update_dict:
                                    all_updates.append(update_dict)
                                    success_count += 1
                            except Exception as calc_error:
                                logger.warning(f"Error calculating score for volunteer {volunteer_id}: {str(calc_error)} for org_id: {org_id}")
                    
                    # Perform single bulk upsert operation with all updates
                    if all_updates:                        
                        logger.info(f"Performing bulk upsert for {len(all_updates)} volunteers")
                        await bulk_upsert_smart_match(db, all_updates, batch_size=batch_size)

                        await db.commit()
                        return StandardResponse(
                            status=ResponseStatus.SUCCESS,
                            message=f"Updated smart match scores for {success_count} volunteers",
                            data = None
                        )
                    else:
                        return StandardResponse(
                            status=ResponseStatus.SUCCESS,
                            message="No smart match scores to update",
                            data = None
                        )

        return StandardResponse(
            status=ResponseStatus.SUCCESS,
            message="No criteria weights to update",
            data = None
        )

    except Exception as e:
        return StandardResponse(status=ResponseStatus.ERROR, message=f"Error updating criteria weights for trial {form.trial_id} and org {form.org_id}: {str(e)}", data=None)    
if __name__ == "__main__":
    from common.utils.utils_test import test_handler
    request = CriteriaUpdateForm(
        user_id=43,
        org_id=105,
        trial_id=1,
        criteria_weights={
            "inclusion": [
                {
                    "criteria_id": 1,
                    "criteria_weight_category": "highest"
                },
                # {
                #     "criteria_id": 2,
                #     "criteria_weight_category": "high"
                # },
                # {
                #     "criteria_id": 3,
                #     "criteria_weight_category": "medium"
                # },
                # {
                #     "criteria_id": 4,
                #     "criteria_weight_category": "low"
                # },
                # {
                #     "criteria_id": 5,
                #     "criteria_weight_category": "lowest"
                # },
                # {
                #     "criteria_id": 6,
                #     "criteria_weight_category": "highest"
                # },
                # {
                #     "criteria_id": 7,
                #     "criteria_weight_category": "high"
                # },
                # {
                #     "criteria_id": 8,
                #     "criteria_weight_category": "medium"
                # },
                # {
                #     "criteria_id": 9,
                #     "criteria_weight_category": "low"
                # },
                # {
                #     "criteria_id": 10,
                #     "criteria_weight_category": "lowest"
                # }
            ],
            "exclusion": [
                {
                    "criteria_id": 11,
                    "criteria_weight_category": "highest"
                },
                # {
                #     "criteria_id": 12,
                #     "criteria_weight_category": "high"
                # },
                # {
                #     "criteria_id": 13,
                #     "criteria_weight_category": "medium"
                # },
                # {
                #     "criteria_id": 14,
                #     "criteria_weight_category": "low"
                # },
                # {
                #     "criteria_id": 15,
                #     "criteria_weight_category": "lowest"
                # },
                # {
                #     "criteria_id": 16,
                #     "criteria_weight_category": "highest"
                # },
                # {
                #     "criteria_id": 17,
                #     "criteria_weight_category": "high"
                # },
                # {
                #     "criteria_id": 18,
                #     "criteria_weight_category": "medium"
                # },
                # {
                #     "criteria_id": 19,
                #     "criteria_weight_category": "low"
                # },
                # {
                #     "criteria_id": 20,
                #     "criteria_weight_category": "lowest"
                # }
            ]
        }
    )
    response = test_handler(handler, request, stage="dev", db="m")
    print(response)
