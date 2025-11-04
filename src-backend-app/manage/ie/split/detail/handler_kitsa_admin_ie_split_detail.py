from typing                         import Any, Dict, Optional
import logging
from sqlalchemy                     import desc, select
from pydantic import BaseModel, Field
from common.db.dependencies import DBSession
from common.models.api_models import StandardResponse, ResponseStatus, PaginationRequest
from common.utils.util_general                 import get_criteria_weight_category
from common.sqlalchemy_models.smart_match          import IESource, KitsaIESplit
from common.utils.util_user_permissions import check_kitsa_admin_superadmin


logger = logging.getLogger(__name__)
logging.basicConfig(level=logging.INFO)

class KitsaAdminIESplitDetailForm(BaseModel):
    user_id: int = Field(..., description="User ID making the request - Added by system")
    trial_id: int = Field(..., description="Trial ID of the trial")
    version_id: int = Field(..., description="Version ID of the trial")
    
    model_config = {
        "json_schema_extra": {
            "example": {
                "user_id": 1,
                "trial_id": "NCT01234567",
                "version_id": 0
            }
        }
    }
class IEsource_data(BaseModel):
    gender: Optional[str]
    minimum_age: Optional[int]
    maximum_age: Optional[int]
    criteria: Optional[str]
    split_yn:  Optional[bool]
    query_mapped_yn: Optional[bool]

class IEsplit_data(BaseModel):
    criteria_id: int
    criteria_type: str
    criteria_text: Optional[str]
    criteria_weight: Optional[str]

class KitsaAdminIESplitDetailResponse(BaseModel):
    ie_source: IEsource_data = Field(..., description="IE Source details")
    ie_split: list[IEsplit_data] = Field(..., description="List of IE Split details")



async def handler(form: KitsaAdminIESplitDetailForm, db:DBSession) -> Dict[str, Any]:
    try:
        admin_user_id = form.user_id

        # Check if admin has appropriate permissions using standardized function
        is_kitsa_admin_superadmin = await check_kitsa_admin_superadmin(admin_user_id, db)
    
        if not is_kitsa_admin_superadmin:
            return StandardResponse(
                status=ResponseStatus.ERROR,
                message="Unauthorized: Insufficient permissions",
                data=None
            )

        trial_id      = form.trial_id
        version_id  = form.version_id

        result = await db.execute(select(IESource).where(IESource.trial_id==trial_id, IESource.version_id==version_id))
        ie_source = result.scalar_one_or_none()
        result = await db.execute(select(KitsaIESplit).where(KitsaIESplit.trial_id==trial_id, KitsaIESplit.version_id==version_id).order_by(desc(KitsaIESplit.criteria_type), KitsaIESplit.criteria_id))
        ie_split = result.scalars()
        if ie_source is None:
            return StandardResponse(
                status=ResponseStatus.ERROR,
                message="IE Source Not Found",
                data=None
            )
        ie_source_data = IEsource_data(
            gender=ie_source.gender,
            minimum_age=ie_source.minimum_age,
            maximum_age=ie_source.maximum_age,
            criteria=ie_source.criteria,
            split_yn=ie_source.split_yn,
            query_mapped_yn=ie_source.query_mapped_yn
        )
        ie_split_data = [IEsplit_data(
            criteria_id=rec.criteria_id,
            criteria_type=rec.criteria_type,
            criteria_text=rec.criteria_text,
            criteria_weight=get_criteria_weight_category(rec.criteria_weight)
        ) for rec in ie_split]

        output_data = KitsaAdminIESplitDetailResponse(
            ie_source=ie_source_data,
            ie_split=ie_split_data
        )
        # output = {
        #         "ie_source" : {
        #             'gender'            : ie_source.gender,
        #             'minimum_age'       : ie_source.minimum_age,
        #             'maximum_age'       : ie_source.maximum_age,
        #             'criteria'          : ie_source.criteria,
        #             'split_yn'          : ie_source.split_yn,
        #             'query_mapped_yn'   : ie_source.query_mapped_yn
        #             },
        #         "ie_split":[{
        #                     'criteria_id'       : rec.criteria_id,
        #                     'criteria_type'     : rec.criteria_type,
        #                     'criteria_text'     : rec.criteria_text,
        #                     'criteria_weight'   : get_criteria_weight_category(rec.criteria_weight),
        #                     } for rec in ie_split
        #         ]
        # }

        return output_data.model_dump()

    except Exception as e:
        logger.error(f"Error : {str(e)}")
        
        return StandardResponse(
            status=ResponseStatus.ERROR,
            message="Failed to retrieve IE Split Detail",
            data=None
        )

if __name__ == "__main__":
    from common.utils.utils_test import test_handler
    event = {
        "user_id": 43,
        "trial_id": 1,
        "version_id": 1
    }
    data = KitsaAdminIESplitDetailForm(**event)
    result = test_handler(handler, data)
    print(result)
