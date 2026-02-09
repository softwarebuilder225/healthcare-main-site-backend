import logging 

from typing     import Optional,Any, Dict
from fastapi    import HTTPException, status
from pydantic   import BaseModel, Field
from sqlalchemy import select

from common.db.dependencies                      import DBSession
from common.models.api_models                    import StandardResponse, ResponseStatus
from common.sqlalchemy_models.my_trials.prescreening        import IESource, IEInterimLocalCode,MyPreScreening
from common.utils.util_user_permissions          import check_kitsa_admin_superadmin

logger = logging.getLogger(__name__)

class SaveLocalQueryUpdateForm(BaseModel):
    user_id: Optional[int]        = Field(None, description="User ID making the request - Added by system")
    org_id : Optional[int]        = Field(None, description="Organization ID ")
    trial_id: Optional[int]       = Field(None, description="The PK of the prescreening.")

    query:          Dict[str,Any] = Field(..., description="The IE Interim Global Code query.")
    query_title:    Optional[str] = Field(None, description="The title of the IE Interim Global Code query.")
    query_display:  Optional[str] = Field(None, description="The display version of the IE Interim Global Code query.")


async def handler(form: SaveLocalQueryUpdateForm, db: DBSession) -> Dict[str, Any]:
    try:
        mpc_id = await db.execute(
            select(MyPreScreening.id).where(
                MyPreScreening.id == form.trial_id,
                MyPreScreening.org_id == form.org_id
            ))

        mpc_id = mpc_id.scalars().first()
        if not mpc_id:
            return StandardResponse(
                status=ResponseStatus.ERROR,
                message="My Pre Screening entry not found for the given trial and organization."
            )

        item = await db.execute(select(IEInterimLocalCode).where(IEInterimLocalCode.trial_id==mpc_id))
        item = item.scalars().first()   
        if item:
            if form.query_title is not None:
                item.query_title = form.query_title

            if form.query is not None:
                item.query = form.query

            if form.query_display is not None:
                item.query_display = form.query_display
        else:
            if form.query_title is None or form.query is None:
                return StandardResponse(
                    status=ResponseStatus.ERROR,
                    message="query_title and query are required when creating a new local query."
                )

            new_ie_interim_local_code = IEInterimLocalCode(
                org_id=form.org_id,
                trial_id=mpc_id,
                query_title=form.query_title,
                query=form.query,
                query_display=form.query_display
            )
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
    from common.utils.utils_test import test_handler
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
        "operators": [
            "AND","AND", "OR", "AND"
                       ],
        "left_brackets": [
            1, 3
            ],
        "right_brackets": [
            2, 4
            ]
    }
    form = SaveLocalQueryUpdateForm(user_id=43,trial_id="NCT06028230",org_id=1, query_title="Sample Query for local", query=sample_query)
    result = test_handler(handler, form, stage = 'dev')
    print(result)
