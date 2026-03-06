import logging
from enum   import Enum
from typing import List, Optional

from pydantic       import BaseModel, Field
from sqlalchemy     import delete, func, select, update
from sqlalchemy.orm import selectinload

from common.db.dependencies                 import DBSession
from common.models.api_models               import StandardResponse, ResponseStatus
from common.utils.prescreen.smart_match     import get_criteria_weight_mapping
from common.utils.util_user_permissions     import check_kitsa_admin_superadmin
from common.sqlalchemy_models.my_trials.prescreening   import KitsaIESplit, IEQueryMapping, IESource, QueryRegistry, IEQueryRegistryEmbeddings


logger = logging.getLogger(__name__)


class CriteriaWeight(str, Enum):
    LOWEST  = "lowest"
    LOW     = "low"
    MEDIUM  = "medium"
    HIGH    = "high"
    HIGHEST = "highest"

class CriteriaOperationType(str, Enum):
    DELETE          = "delete"
    ADD             = "add"
    UPDATE_TEXT     = "update_text"
    UPDATE_WEIGHT   = "update_weight"

class CriteriaTypeEnum(str, Enum):
    INCLUSION   = "inclusion"
    EXCLUSION   = "exclusion"

class CriteriaItemModel(BaseModel):
    criteria_type   : CriteriaTypeEnum
    criteria_id     : Optional[int] = None
    operation       : CriteriaOperationType
    criteria_text   : Optional[str] = None
    criteria_weight : Optional[CriteriaWeight] = None


class CriteriaSplitEditForm(BaseModel):
    user_id     : int = Field(None, description='User ID performing the operation')
    trial_id    : int = Field(None, description='PK')
    criteria    : List[CriteriaItemModel] = Field(..., min_items=1)

    model_config = {
        "json_schema_extra": {
            "example": {
                "user_id": 1,
                "trial_id": "NCT06028230",
                "criteria": [
                    {
                        "criteria_type": "inclusion",
                        "criteria_id": 2,
                        "operation": "delete"
                    },
                    {
                        "criteria_type": "inclusion",
                        "criteria_id": 34,
                        "criteria_text": "Updated criteria text",
                        "operation": "update_text"
                    },
                    {
                        "criteria_type": "inclusion",
                        "criteria_id": 1,
                        "criteria_weight": "medium",
                        "operation": "update_weight"
                    },
                    {
                        "criteria_type": "exclusion",
                        "criteria_text": "New exclusion criteria text",
                        "criteria_weight": "medium",
                        "operation": "add"
                    }
                ]
            }
        }
    }

async def handler(form:CriteriaSplitEditForm,db:DBSession) -> StandardResponse:    
    try:
        admin_user_id = form.user_id
        trial_id      = form.trial_id

        # Check if admin has appropriate permissions using standardized function
        is_kitsa_admin_superadmin = await check_kitsa_admin_superadmin(admin_user_id, db)
    
        if not is_kitsa_admin_superadmin:
            return StandardResponse(
                status=ResponseStatus.ERROR,
                message="Unauthorized: Insufficient permissions",
                data=None
            )

        if form.criteria is None or len(form.criteria) == 0:
            return StandardResponse(
                status=ResponseStatus.ERROR,
                message="Criteria list cannot be empty",
                data=None
            )
        
        result = await db.execute(select(IESource).where(IESource.id==trial_id))

        ie_source = result.scalar_one_or_none()

        if ie_source is None:
            return StandardResponse(
                status=ResponseStatus.ERROR,
                message="IE Source Not Found",
                data=None
            )    

        for item in form.criteria:

            operation       = item.operation
            criteria_type   = item.criteria_type
            criteria_id     = item.criteria_id
            criteria_text   = item.criteria_text
            criteria_weight = item.criteria_weight

            if operation not in ["update_text", "update_weight", "add", "delete"]:
                return StandardResponse(
                    status=ResponseStatus.ERROR,
                    message=f"Invalid operation: {operation}",
                    data=None
                )
            
            if operation == "delete":
                if  criteria_id is None or criteria_type is None:
                    return StandardResponse(
                        status=ResponseStatus.ERROR,
                        message="Criteria Type and ID are required for delete operation",
                        data=None
                    )
                data = await db.execute(
                    select(KitsaIESplit).where(
                        KitsaIESplit.ie_source_id==ie_source.id,
                        KitsaIESplit.criteria_id==criteria_id,
                        KitsaIESplit.criteria_type==criteria_type
                    ))
                data = data.scalars().first()

                if data:
                    await db.delete(data)

                # Fetch all query mappings for this criteria before deleting them
                mappings_result = await db.execute(
                    select(IEQueryMapping).where(
                        IEQueryMapping.ie_source_id==ie_source.id,
                        IEQueryMapping.criteria_id==criteria_id,
                        IEQueryMapping.criteria_type==criteria_type
                    ))
                mappings = mappings_result.scalars().all()

                if mappings:
                    affected_query_ids = list({m.query_id for m in mappings})
                    logger.info(f"Deleting IEQueryRegistryEmbeddings and QueryRegistry for query_ids: {affected_query_ids}")
                    await db.execute(delete(IEQueryRegistryEmbeddings).where(IEQueryRegistryEmbeddings.query_id.in_(affected_query_ids)))
                    await db.execute(delete(QueryRegistry).where(QueryRegistry.query_id.in_(affected_query_ids)))
                    for mapping in mappings:
                        await db.delete(mapping)

                ie_source.query_mapped_yn       = False
                ie_source.query_registered_yn   = False

            if operation == "add":
                if criteria_text is None or criteria_weight is None:
                    return StandardResponse(
                        status=ResponseStatus.ERROR,
                        message="Criteria Text and Weight are required for add operation",
                        data=None
                    )

                max_id = await db.execute(select(func.max(KitsaIESplit.criteria_id)).where(KitsaIESplit.ie_source_id==ie_source.id))
                max_id = max_id.scalar() 
                if max_id is None:
                    max_id = 0

                ie_split = KitsaIESplit(
                        ie_source_id    = ie_source.id,
                        criteria_type   = criteria_type,
                        criteria_id     = max_id + 1,
                        criteria_text   = criteria_text,
                        criteria_weight = get_criteria_weight_mapping(criteria_weight)
                    )
                db.add(ie_split)

                ie_source.query_mapped_yn       = False
                ie_source.query_registered_yn   = False

            if operation == "update_text":
                if criteria_id is None or criteria_type is None or criteria_text is None:
                    return StandardResponse(
                        status=ResponseStatus.ERROR,
                        message="Criteria Type, ID and Text are required for update_text operation",
                        data=None
                    )

                await db.execute(
                    update(KitsaIESplit).where(
                        KitsaIESplit.ie_source_id==ie_source.id,
                        KitsaIESplit.criteria_id==criteria_id,
                        KitsaIESplit.criteria_type==criteria_type
                    ).values({'criteria_text': criteria_text}))

                await db.execute(
                    update(IEQueryMapping).where(
                        IEQueryMapping.ie_source_id==ie_source.id,
                        IEQueryMapping.criteria_id==criteria_id,
                        IEQueryMapping.criteria_type==criteria_type
                    ).values({'criteria_text': criteria_text}))

                # Criteria text changed — existing registry entries are stale, clean them up
                stale_mappings_result = await db.execute(
                    select(IEQueryMapping.query_id).where(
                        IEQueryMapping.ie_source_id==ie_source.id,
                        IEQueryMapping.criteria_id==criteria_id,
                        IEQueryMapping.criteria_type==criteria_type
                    ))
                stale_query_ids = [row.query_id for row in stale_mappings_result.all()]

                if stale_query_ids:
                    logger.info(f"Clearing IEQueryRegistryEmbeddings and QueryRegistry for stale query_ids: {stale_query_ids}")
                    await db.execute(delete(IEQueryRegistryEmbeddings).where(IEQueryRegistryEmbeddings.query_id.in_(stale_query_ids)))
                    await db.execute(delete(QueryRegistry).where(QueryRegistry.query_id.in_(stale_query_ids)))

                ie_source.query_registered_yn = False

            if operation == "update_weight":
                if criteria_id is None or criteria_type is None or criteria_weight is None:
                    return StandardResponse(
                        status=ResponseStatus.ERROR,
                        message="Criteria Type, ID and Weight are required for update_weight operation",
                        data=None
                    )

                await db.execute(
                    update(KitsaIESplit).where(
                        KitsaIESplit.ie_source_id==ie_source.id,
                        KitsaIESplit.criteria_id==criteria_id,
                        KitsaIESplit.criteria_type==criteria_type
                    ).values({'criteria_weight': get_criteria_weight_mapping(criteria_weight)}))

        await db.commit()
        return StandardResponse(
            status=ResponseStatus.SUCCESS,
            message="IE Split criteria updated successfully",
            data=None
        )
    except Exception as e:
        logger.error(f"Error in IE Split criteria edit handler: {str(e)}")
        return StandardResponse(
            status=ResponseStatus.ERROR,
            message=f"An error occurred: {str(e)}",
            data=None
        )


if __name__ == "__main__":
    from common.utils.utils_test import test_handler
    request = CriteriaSplitEditForm(
        user_id = 43,
        trial_id = 123,
        criteria = [
            # {
            #         "criteria_type": "exclusion",
            #         "criteria_id": 1,
            #         "operation": "delete"
            #     },
                # {
                #     "criteria_type": "exclusion",
                #     "criteria_id": 1,
                #     "criteria_text": "xxxxxxxxxxxxxxxxxxxxxxxx",
                #     "operation": "update_text"
                # },
                # {
                #     "criteria_type": "exclusion",
                #     "criteria_id": 9,
                #     "criteria_weight": "lowest",
                #     "operation": "update_weight"
                # },
                {
                    "criteria_type": "exclusion",
                    "criteria_text": "yo",
                    "criteria_weight": "medium",
                    "operation": "add"
                }
        ]
    )
    result = test_handler(handler, request, stage = 'dev')
    print(result)