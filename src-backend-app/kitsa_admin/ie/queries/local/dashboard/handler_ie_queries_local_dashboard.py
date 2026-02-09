import logging 
from typing                                     import Optional,Any, Dict
from sqlalchemy                                 import select
from pydantic                                   import BaseModel, Field
from fastapi                                    import HTTPException, status

from common.db.dependencies                     import DBSession
from common.models.api_models                   import StandardResponse, ResponseStatus
from common.sqlalchemy_models.my_trials.prescreening       import IESource, IEInterimLocalCode, IEInterimGlobalCode,MyPreScreening
from common.utils.util_user_permissions         import check_kitsa_admin_superadmin


logger = logging.getLogger(__name__)


class IEInterimLocalCodeRequestForm(BaseModel):
    user_id: int    = Field(..., description="User ID making the request - Added by system")
    org_id: int     = Field(..., description="Organization ID making the request - Added by system")
    trial_id: int   = Field(..., description="The PK of the prescreening.")


class IEInterimLocalCodeResponse(BaseModel):
    query_title: Optional[str]      = Field(None, description="The title of the IE Interim Global Code query.")
    query: Optional[Dict[str, Any]] = Field(None, description="The IE Interim Global Code query.")


async def handler(form: IEInterimLocalCodeRequestForm, db: DBSession) -> Dict[str, Any]:
    try:
        result = await db.execute(
            select(MyPreScreening).where(
                MyPreScreening.id == form.trial_id,
                MyPreScreening.org_id == form.org_id
            ))
        prescreening = result.scalar_one_or_none()
        if not prescreening:
            return StandardResponse(
                status=ResponseStatus.ERROR,
                message="My Pre Screening entry not found for the given trial and organization."
            )

        result = await db.execute(
            select(IEInterimLocalCode).where(
                IEInterimLocalCode.trial_id == prescreening.id, 
                IEInterimLocalCode.org_id == form.org_id
            ))
        ie_interim_local_code = result.scalars().first()
        output = {}
        if ie_interim_local_code:
            output = {
                'query_title' : ie_interim_local_code.query_title,
                'query'       : ie_interim_local_code.query
            }
        else:
            result = await db.execute(select(IEInterimGlobalCode).where(
                                            IEInterimGlobalCode.ie_source_id==prescreening.trial_id_ie_source))
            ie_interim_global_code = result.scalars().first()
            output = {}
            if ie_interim_global_code:
                output = {
                    'query_title' : ie_interim_global_code.query_title,
                    'query'       : ie_interim_global_code.query
                    }
        return StandardResponse(
            status=ResponseStatus.SUCCESS,
            data=IEInterimLocalCodeResponse(**output).model_dump(),
            message="IE Interim Local Code fetched successfully."
            )
    except Exception as e:
        logger.error(f"Error in fetching IE Interim Local Code: {str(e)}")
        return StandardResponse(
            status=ResponseStatus.ERROR,
            message="An error occurred while fetching IE Interim Local Code."
        )


if __name__ == "__main__":
    from common.utils.utils_test import test_handler

    form = IEInterimLocalCodeRequestForm(user_id=43, trial_id=4, org_id=1)
    result = test_handler(handler, form, stage = 'dev')
    print(result)
