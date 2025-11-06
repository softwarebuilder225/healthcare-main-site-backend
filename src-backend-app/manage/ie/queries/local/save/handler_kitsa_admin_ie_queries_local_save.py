from typing                     import Optional,Any, Dict
from sqlalchemy                 import select
from pydantic                   import BaseModel, Field
import logging 
from _common.common.utils.utils_test import test_handler
from common.db.dependencies     import DBSession
from common.models.api_models   import StandardResponse, ResponseStatus, PaginationRequest
from common.sqlalchemy_models.smart_match        import IEInterimGlobalCode,IEInterimLocalCode
from common.utils.util_user_permissions import check_kitsa_admin_superadmin

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

class IEInterimLocalCodeRequestForm(BaseModel):
    user_id: int = Field(..., description="User ID making the request - Added by system")
    org_id : int = Field(..., description="Organization ID ")
    trial_id: int = Field(..., description="The NCT ID of the trial.")
    version_id: int = Field(..., description="The version ID of the trial.")
    query : Dict[str,Any] = Field(..., description="The IE Interim Global Code query.")
    query_title : str = Field(..., description="The title of the IE Interim Global Code query.")
    query_display : Optional[str] = Field(None, description="The display version of the IE Interim Global Code query.")

async def handler(form: IEInterimLocalCodeRequestForm, db: DBSession) -> Dict[str, Any]:
    try:
        admin_user_id = form.user_id

        # Check if admin has appropriate permissions using standardized function
        is_kitsa_admin_superadmin = await check_kitsa_admin_superadmin(admin_user_id, db)
    
        if not is_kitsa_admin_superadmin:
            return StandardResponse(
                status=ResponseStatus.ERROR,
                message="You don't have permission to fetch layers. Kitsa admin or superadmin role required."
            )   
        
        org_id          = form.org_id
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
                                                    IEInterimGlobalCode.version_id==version_id,
                                                    IEInterimGlobalCode.org_id==org_id))
        item = item.scalars().first()   
        if item:
            await db.delete(item)
            await db.commit()

        new_ie_interim_local_code = IEInterimLocalCode(org_id=org_id,
                                                        trial_id=trial_id,
                                                        version_id=version_id,
                                                        query_title=query_title,
                                                        query=query,
                                                        query_display=query_display)
        db.add(new_ie_interim_local_code)
        await db.commit()

        return StandardResponse(
            status=ResponseStatus.SUCCESS,
            message="IE Interim Local Code query saved successfully",
        )
    except Exception as e:
        logger.error(f"Error in saving IE Interim Local Code: {str(e)}")
        return StandardResponse(
            status=ResponseStatus.ERROR,
            message="An error occurred while saving IE Interim Local Code."
        )

if __name__ == "__main__":
    import os
    os.environ["STAGE"] = "dev"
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
    #         "_rds_conn_": "local",
    #         "org_id" : "kitsa",
    #         "nct_id" : "NCT06383390",
    #         "version_id" : 1,
    #         "query_title" : "Sample Query",
    #         "query" : sample_query
    #     }
    form = IEInterimGlobalCodeRequestForm(user_id=43,trial_id=4, version_id=1,org_id=1, query_title="Sample Query", query=sample_query)
    result = test_handler(handler, form)
    print(result)
