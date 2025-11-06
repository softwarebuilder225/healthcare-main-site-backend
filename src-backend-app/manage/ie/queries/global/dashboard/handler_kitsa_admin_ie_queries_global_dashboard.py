from typing                     import Optional,Any, Dict
from sqlalchemy                 import select
from pydantic                   import BaseModel, Field
import logging 
from common.db.dependencies     import DBSession
from common.models.api_models   import StandardResponse, ResponseStatus, PaginationRequest
from common.sqlalchemy_models.smart_match        import IEInterimGlobalCode
from common.sqlalchemy_models.smart_match.pre_screening import MyPreScreening, PreScreeningStudies
from common.utils.pagination    import get_pagination_dict
from common.utils.util_user_permissions import check_kitsa_admin_superadmin



logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

class IEInterimGlobalCodeRequestForm(BaseModel):
    user_id: int = Field(..., description="User ID making the request - Added by system")
    trial_id: int = Field(..., description="The NCT ID of the trial.")
    version_id: int = Field(..., description="The version ID of the trial.")

class IEInterimGlobalCodeResponse(BaseModel):
    query_title: Optional[str] = Field(None, description="The title of the IE Interim Global Code query.")
    query: Optional[Dict[str, Any]] = Field(None, description="The IE Interim Global Code query.")

async def handler(form: IEInterimGlobalCodeRequestForm, db: DBSession) -> Dict[str, Any]:

    try:
        admin_user_id = form.user_id

        # Check if admin has appropriate permissions using standardized function
        is_kitsa_admin_superadmin = await check_kitsa_admin_superadmin(admin_user_id, db)
    
        if not is_kitsa_admin_superadmin:
            return StandardResponse(
                status=ResponseStatus.ERROR,
                message="You don't have permission to fetch layers. Kitsa admin or superadmin role required."
            )   
        trial_id = form.trial_id
        version_id  = form.version_id

        result = await db.execute(select(IEInterimGlobalCode.query_title, 
                                        IEInterimGlobalCode.query).where(
                                                    IEInterimGlobalCode.trial_id==trial_id, 
                                                    IEInterimGlobalCode.version_id==version_id))
        ie_interim_global_code = result.first()
        output = {}
        if ie_interim_global_code:
            output = {
                'query_title' : ie_interim_global_code.query_title,
                'query'       : ie_interim_global_code.query
            }

        return StandardResponse(
            status=ResponseStatus.SUCCESS,
            data=IEInterimGlobalCodeResponse(**output),
            message="IE Interim Global Code fetched successfully."
        )
    except Exception as e:
        logger.error(f"Error in fetching IE Interim Global Code: {str(e)}")
        return StandardResponse(
            status=ResponseStatus.ERROR,
            message="An error occurred while fetching IE Interim Global Code."
        )

if __name__ == "__main__":
    import os
    from common.utils.utils_test import test_handler
    os.environ['STAGE'] = 'dev'
    form = IEInterimGlobalCodeRequestForm(user_id=43,trial_id=1, version_id=1)
    result = test_handler(handler, form)
    print(result)
