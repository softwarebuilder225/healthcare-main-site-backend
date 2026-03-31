import logging

from typing                                      import Optional,Any, Dict, List
from sqlalchemy                                  import select
from pydantic                                    import BaseModel, Field
from fastapi                                     import HTTPException, status

from common.db.dependencies                      import DBSession
from common.models.api_models                    import StandardResponse, ResponseStatus
from common.sqlalchemy_models.my_trials.prescreening        import IEInterimGlobalCode, IESource
from common.utils.util_user_permissions          import check_kitsa_admin_superadmin


logger = logging.getLogger(__name__)


class IEInterimGlobalQueryDetailsForm(BaseModel):
    user_id:    Optional[int]   = Field(None, description="User ID making the request - Added by system")
    trial_id:   Optional[int]   = Field(None, description="The PK of the trial.")


class IEInterimGlobalCodeResponse(BaseModel):
    trial_id:   str                 = Field(..., description="The Trial ID.")
    query_title: Optional[str]      = Field(None, description="The title of the IE Interim Global Code query.")
    query: Optional[Dict[str, Any]] = Field(None, description="The IE Interim Global Code query.")
    tags: Optional[List[str]]       = Field(None, description="The IE Interim Global Code query.")
    notes: Optional[str]            = Field(None, description="The IE Interim Global Code query.")


async def handler(form: IEInterimGlobalQueryDetailsForm, db: DBSession) -> Dict[str, Any]:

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
        result = await db.execute(select(IESource).where(
            IESource.id == trial_id,
        ))
        ie_source = result.scalar_one_or_none()

        if ie_source is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"IESource not found for trial {trial_id}"
            )

        result = await db.execute(
            select(IEInterimGlobalCode).where(IEInterimGlobalCode.ie_source_id==trial_id))
        ie_interim_global_code = result.scalars().first()

        if ie_interim_global_code:
            output = {
                'trial_id'          : ie_source.trial_id,
                'split_yn'          : ie_source.split_yn,
                'query_mapped_yn'   : ie_source.query_mapped_yn,
                'query_title'       : ie_interim_global_code.query_title,
                'tags'              : ie_source.tags,
                'notes'             : ie_source.notes,
                'query'             : ie_interim_global_code.query,
            }
        else:
            output = {
                'trial_id'          : ie_source.trial_id,
                'split_yn'          : ie_source.split_yn,
                'query_mapped_yn'   : ie_source.query_mapped_yn,
                'query_title'       : "",
                'tags'              : ie_source.tags,
                'notes'             : ie_source.notes,
                'query'             : {
                    'conditions': [],
                    'leftBrackets': [],
                    'rightBrackets': [],
                    'operators': [],
                }
            }

        return StandardResponse(
            status=ResponseStatus.SUCCESS,
            data=IEInterimGlobalCodeResponse(**output).model_dump(),
            message="IE Interim Global Code fetched successfully."
        )
    except Exception as e:
        logger.error(f"Error in fetching IE Interim Global Code: {str(e)}")
        return StandardResponse(
            status=ResponseStatus.ERROR,
            message="An error occurred while fetching IE Interim Global Code."
        )

if __name__ == "__main__":
    from common.utils.utils_test import test_handler
    form = IEInterimGlobalQueryDetailsForm(user_id=43,trial_id="NCT06028230")
    result = test_handler(handler, form, stage = 'dev')
    print(result)
