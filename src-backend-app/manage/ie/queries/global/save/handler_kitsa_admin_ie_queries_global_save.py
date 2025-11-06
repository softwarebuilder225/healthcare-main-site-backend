from typing                     import Optional,Any, Dict
from sqlalchemy                 import select
from pydantic                   import BaseModel, Field
import logging 
from common.db.dependencies     import DBSession
from common.models.api_models   import StandardResponse, ResponseStatus, PaginationRequest
from common.sqlalchemy_models.smart_match        import IEInterimGlobalCode,IESource
from common.sqlalchemy_models.smart_match.pre_screening import MyPreScreening, PreScreeningStudies
from common.utils.pagination    import get_pagination_dict
from common.utils.util_user_permissions import check_kitsa_admin_superadmin

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

class IEInterimGlobalCodeRequestForm(BaseModel):
    user_id: int = Field(..., description="User ID making the request - Added by system")
    trial_id: int = Field(..., description="The NCT ID of the trial.")
    version_id: int = Field(..., description="The version ID of the trial.")
    query : Dict[str,Any] = Field(..., description="The IE Interim Global Code query.")
    query_title : str = Field(..., description="The title of the IE Interim Global Code query.")
    query_display : Optional[str] = Field(None, description="The display version of the IE Interim Global Code query.")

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
        
        trial_id        = form.trial_id
        version_id      = form.version_id
        query_title     = form.query_title
        query           = form.query
        query_display   = form.query_display

        if query_title is None:
            return StandardResponse(status=ResponseStatus.ERROR, message="Query title is required",data=None)
        
        if query is None:
            return StandardResponse(status=ResponseStatus.ERROR, message="Query is required",data=None)

        item = await db.execute(select(IEInterimGlobalCode).where(IEInterimGlobalCode.trial_id==trial_id,
                                                    IEInterimGlobalCode.version_id==version_id))
        item = item.scalars().first()   
        if item:
            await db.delete(item)
            await db.commit()

        new_ie_interim_global_code = IEInterimGlobalCode(trial_id=trial_id,
                                                            version_id=version_id,
                                                            query_title=query_title,
                                                            query=query,
                                                            query_display=query_display)
        db.add(new_ie_interim_global_code)

        ie_source = await db.execute(select(IESource).filter(IESource.trial_id==trial_id, IESource.version_id==version_id))
        ie_source = ie_source.scalars().first()
        if ie_source:
            ie_source.interim_yn = True

        await db.commit()
        return StandardResponse(
            status=ResponseStatus.SUCCESS,
            message="IE Interim Global Code saved successfully."
        )
    except Exception as e:
        logger.error(f"Error in saving IE Interim Global Code: {str(e)}")
        return StandardResponse(
            status=ResponseStatus.ERROR,
            message="An error occurred while saving IE Interim Global Code."
        )
   

if __name__ == "__main__":
    from common.utils.utils_test import test_handler
    import os
    os.environ['STAGE'] = 'dev'
    sample_query = {
        "conditions": [
            {
                "table": "patschema.my_volunteers",
                "column": "gender",
                "comparator": "=",
                "value": "male"
            },
            {"table": "patschema.my_volunteers_observation_vs",
                "column": "vs_name",
                "comparator": "LIKE",
                "value": "weight"
            },
            {"table": "patschema.my_volunteers_observation_vs",
                "column": "vs_result_value",
                "comparator": ">",
                "value": "200"
            },
            {"table": "patschema.my_volunteers_observation_vs",
                "column": "vs_name",
                "comparator": "LIKE",
                "value": "hba1c"
            },
            {"table": "patschema.my_volunteers_observation_vs",
                "column": "vs_result_value",
                "comparator": ">",
                "value": "6.5"
            },
        ],
        "operators": ["AND", "AND", "OR", "AND"],
        "left_brackets": [1, 3],
        "right_brackets": [2, 4]
    }

    # event = {

    #         "nct_id" : "NCT06383390",
    #         "version_id" : 1,
    #         "query_title" : "Sample Query",
    #         "query" : sample_query
    #     }
    form = IEInterimGlobalCodeRequestForm(user_id=43,trial_id=4, version_id=1, query_title="Sample Query", query=sample_query)
    result = test_handler(handler, form)
    print(result)
