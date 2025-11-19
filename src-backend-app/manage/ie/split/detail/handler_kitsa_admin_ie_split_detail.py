import logging
from typing                                 import Any, Dict, Optional
from sqlalchemy                             import desc, select
from sqlalchemy.orm                         import selectinload
from pydantic                               import BaseModel, Field
from common.db.dependencies                 import DBSession
from common.models.api_models               import StandardResponse, ResponseStatus
from common.utils.util_general              import get_criteria_weight_category
from common.utils.util_user_permissions     import check_kitsa_admin_superadmin

from common.sqlalchemy_models.smart_match.ie            import IESource, KitsaIESplit
from common.sqlalchemy_models.smart_match.pre_screening import MyPreScreening


logger = logging.getLogger(__name__)

class KitsaAdminIESplitDetailForm(BaseModel):
    user_id:    int = Field(..., description="User ID making the request - Added by system")
    trial_id:   str = Field(..., description="Trial ID of the trial")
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
    gender:          Optional[str]
    minimum_age:     Optional[int]
    maximum_age:     Optional[int]
    criteria:        Optional[str]
    split_yn:        Optional[bool]
    query_mapped_yn: Optional[bool]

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
        version_id  = form.version_id

        result = await db.execute(select(IESource).options(selectinload(IESource.ie_splits)).where(IESource.trial_id==trial_id, IESource.version_id==version_id))
        ie_source = result.scalar_one_or_none()
        
        if ie_source is None:
            return StandardResponse(
                status=ResponseStatus.ERROR,
                message="IE Source Not Found",
                data=None
            )

        if ie_source is None:
            return StandardResponse(
                status=ResponseStatus.ERROR,
                message="Trial Not Found",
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
        ) for rec in ie_source.ie_splits]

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
        trial_id = 1,
        version_id = 1
    )
    result = test_handler(handler, request, stage = 'dev')
    print(result)
