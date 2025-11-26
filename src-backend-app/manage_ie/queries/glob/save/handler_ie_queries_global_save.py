import logging 
from typing                                      import Optional,Any, Dict

from sqlalchemy                                  import select
from fastapi                                     import HTTPException, status
from pydantic                                    import BaseModel, Field
from common.db.dependencies                      import DBSession
from common.models.api_models                    import StandardResponse, ResponseStatus
from common.sqlalchemy_models.smart_match        import IEInterimGlobalCode
from common.utils.util_user_permissions          import check_kitsa_admin_superadmin


logger = logging.getLogger(__name__)


class IEInterimGlobalQueryUpdateForm(BaseModel):
    user_id:        Optional[int]   = Field(None, description="User ID making the request - Added by system")
    trial_id:       Optional[int]   = Field(None, description="The PK of the trial.")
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
                message="You don't have permission to fetch layers. Kitsa admin or superadmin role required."
            )
        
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
    sample_query = {
        "conditions": [
            # {
            #     "table": "patschema.my_volunteers",
            #     "column": "gender",
            #     "comparator": "=",
            #     "value": "male"
            # },
            # {"table": "patschema.my_volunteers_observation_vs",
            #     "column": "vs_name",
            #     "comparator": "LIKE",
            #     "value": "weight"
            # },
            # {"table": "patschema.my_volunteers_observation_vs",
            #     "column": "vs_result_value",
            #     "comparator": ">",
            #     "value": "200"
            # },
            # {"table": "patschema.my_volunteers_observation_vs",
            #     "column": "vs_name",
            #     "comparator": "LIKE",
            #     "value": "hba1c"
            # },
            # {"table": "patschema.my_volunteers_observation_vs",
            #     "column": "vs_result_value",
            #     "comparator": ">",
            #     "value": "6.5"
            # },
        ],
        "operators": [
            # "AND", "AND", "OR", "AND"
                      ],
        "left_brackets": [
            # 1, 3
        ],
        "right_brackets": [
            # 2, 4
        ]
    }

    form = IEInterimGlobalQueryUpdateForm(
        user_id=43,
        trial_id=12,
        query_title="Sample Query",
        query=sample_query
    )
    result = test_handler(handler, form, stage = 'dev')
    print(result)
