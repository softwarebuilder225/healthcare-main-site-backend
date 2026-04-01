import logging
from typing                                 import Any, Dict, Optional, List
from sqlalchemy                             import desc, select
from pydantic                               import BaseModel, Field
from common.db.dependencies                 import DBSession
from common.models.api_models               import StandardResponse, ResponseStatus
from common.utils.prescreen.smart_match     import get_criteria_weight_category
from common.utils.util_user_permissions     import check_kitsa_admin_superadmin

from common.sqlalchemy_models.my_trials.prescreening.ie            import IESource, KitsaIESplit


logger = logging.getLogger(__name__)

class KitsaAdminIESplitDetailForm(BaseModel):
    user_id:    int = Field(..., description="User ID making the request - Added by system")
    trial_id:   int = Field(..., description="PK")
    
    model_config = {
        "json_schema_extra": {
            "example": {
                "user_id": 1,
                "trial_id":123
            }
        }
    }


class IEsource_data(BaseModel):
    trial_id:        str
    gender:          Optional[str]
    minimum_age:     Optional[int]
    maximum_age:     Optional[int]
    criteria:        Optional[str]
    split_yn:        Optional[bool]
    query_mapped_yn: Optional[bool]
    tags:            Optional[List[str]]
    notes:           Optional[str]


class IEsplit_data(BaseModel):
    criteria_id:     int
    criteria_type:   str
    criteria_text:   Optional[str]
    criteria_weight: Optional[str]

class KitsaAdminIESplitDetailResponse(BaseModel):
    ie_source: IEsource_data     = Field(..., description="IE Source details")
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

        result = await db.execute(select(IESource, KitsaIESplit).outerjoin(
            KitsaIESplit, IESource.id == KitsaIESplit.ie_source_id
        ).where(IESource.id==trial_id))

        rows = result.all()
        if not rows:
            return StandardResponse(
                status=ResponseStatus.ERROR,
                message="IE Source Not Found",
                data=None
            )
        
        ie_source = rows[0][0]
        ie_splits = [row[1] for row in rows if row[1] is not None]

        ie_source_data = IEsource_data(
            trial_id=ie_source.trial_id,
            gender=ie_source.gender,
            minimum_age=ie_source.minimum_age,
            maximum_age=ie_source.maximum_age,
            criteria=ie_source.criteria,
            split_yn=ie_source.split_yn,
            query_mapped_yn=ie_source.query_mapped_yn,
            tags=ie_source.tags,
            notes=ie_source.notes,
        )
        ie_split_data = [IEsplit_data(
            criteria_id=rec.criteria_id,
            criteria_type=rec.criteria_type,
            criteria_text=rec.criteria_text,
            criteria_weight=get_criteria_weight_category(rec.criteria_weight)
        ) for rec in ie_splits]

        output_data = KitsaAdminIESplitDetailResponse(
            ie_source=ie_source_data,
            ie_split=ie_split_data
        )

        return StandardResponse(
            status=ResponseStatus.SUCCESS,
            message="Successfully retrieved IE Split Detail",
            data=output_data.model_dump()
        )

    except Exception as e:
        logger.error(f"Error : {str(e)}")
        
        return StandardResponse(
            status=ResponseStatus.ERROR,
            message="Failed to retrieve IE Split Detail",
            data=None
        )

if __name__ == "__main__":
    from common.utils.utils_test import test_handler
    request = KitsaAdminIESplitDetailForm(
        user_id = 43,
        trial_id = 123
    )
    result = test_handler(handler, request, stage = 'dev')
    print(result)
