import logging 
from typing                                      import Optional,Any, Dict

from sqlalchemy                                  import select
from pydantic                                    import BaseModel, Field
from common.db.dependencies                      import DBSession
from common.models.api_models                    import StandardResponse, ResponseStatus
from common.sqlalchemy_models.my_trials.prescreening        import IEInterimGlobalCode, IESource
from common.utils.util_user_permissions          import check_kitsa_admin_superadmin


logger = logging.getLogger(__name__)


class IEInterimGlobalQueryUpdateForm(BaseModel):
    user_id:        Optional[int]   = Field(None, description="User ID making the request - Added by system")
    trial_id:       Optional[int]   = Field(None, description="The PK of the trial (ie_source_id).")
    query:          Dict[str,Any]   = Field(..., description="The IE Interim Global Code query.")
    query_title:    str             = Field(..., description="The title of the IE Interim Global Code query.")
    query_display:  str             = Field(..., description="The display version of the IE Interim Global Code query.")


async def handler(form: IEInterimGlobalQueryUpdateForm, db: DBSession) -> Dict[str, Any]:
    try:
        admin_user_id = form.user_id

        # Check if admin has appropriate permissions using standardized function
        is_kitsa_admin_superadmin = await check_kitsa_admin_superadmin(admin_user_id, db)
    
        if not is_kitsa_admin_superadmin:
            return StandardResponse(
                status=ResponseStatus.ERROR,
                message="You don't have permission to update IE Interim Global Code. Kitsa admin or superadmin role required."
            )
        
        # Check if IESource exists
        ie_source_result = await db.execute(select(IESource).where(
            IESource.id == form.trial_id
        ))
        ie_source = ie_source_result.scalar_one_or_none()
        
        if ie_source is None:
            return StandardResponse(
                status=ResponseStatus.ERROR,
                message=f"IESource with id {form.trial_id} not found."
            )
        
        # Get or create IEInterimGlobalCode record
        result = await db.execute(select(IEInterimGlobalCode).where(
            IEInterimGlobalCode.ie_source_id == form.trial_id,
        ))
        query_record = result.scalar_one_or_none()

        if query_record is None:
            query_record = IEInterimGlobalCode(
                ie_source_id=form.trial_id,
                query_title=form.query_title,
                query=form.query,
                query_display=form.query_display
            )
            db.add(query_record)
        else:            
            query_record.query_title   = form.query_title
            query_record.query         = form.query
            query_record.query_display = form.query_display

        # Update interim_yn in IESource
        ie_source.interim_yn = True

        await db.commit()

        return StandardResponse(
            status=ResponseStatus.SUCCESS,
            message="IE Interim Global Code saved successfully and interim_yn flag updated."
        )
        
    except Exception as e:
        await db.rollback()
        logger.error(f"Error in saving IE Interim Global Code: {str(e)}")
        return StandardResponse(
            status=ResponseStatus.ERROR,
            message="An error occurred while saving IE Interim Global Code."
        )


if __name__ == "__main__":
    from common.utils.utils_test import test_handler
    sample_query = {
        "conditions": [],
        "operators": [],
        "left_brackets": [],
        "right_brackets": []
    }

    form = IEInterimGlobalQueryUpdateForm(
        user_id=43,
        trial_id=12,
        query_title="Sample Query",
        query=sample_query,
        query_display="Sample display query"
    )
    result = test_handler(handler, form, stage='dev')
    print(result)
