import logging 

from typing     import Optional,Any, Dict
from fastapi    import HTTPException, status
from pydantic   import BaseModel, Field
from sqlalchemy import select

from common.db.dependencies                      import DBSession
from common.models.api_models                    import StandardResponse, ResponseStatus
from common.sqlalchemy_models.smart_match        import IESource, IEInterimLocalCode,MyPreScreening
from common.utils.util_user_permissions          import check_kitsa_admin_superadmin

logger = logging.getLogger(__name__)

class IEInterimLocalCodeRequestForm(BaseModel):
    user_id: int                  = Field(..., description="User ID making the request - Added by system")
    org_id : int                  = Field(..., description="Organization ID ")
    trial_id: str                 = Field(..., description="The NCT ID of the trial.")
    query : Dict[str,Any]         = Field(..., description="The IE Interim Global Code query.")
    query_title : str             = Field(..., description="The title of the IE Interim Global Code query.")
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
        
        result = await db.execute(select(IESource).where(
            IESource.id == trial_id,
        ))
        ie_source = result.scalar_one_or_none()

        if ie_source is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"IESource not found for trial {trial_id}"
            )

        query_title     = form.query_title
        query           = form.query
        query_display   = form.query_display

        if query_title is None:
            return StandardResponse(status=ResponseStatus.ERROR, message="Query title is required",data=None)

        if query is None:
            return StandardResponse(status=ResponseStatus.ERROR, message="Query is required",data=None)

        mpc_id = await db.execute(
            select(MyPreScreening.id).where(
                MyPreScreening.trial_id_ie_source==trial_id,
                MyPreScreening.org_id==org_id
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
            await db.delete(item)
            await db.commit()
        new_ie_interim_local_code = IEInterimLocalCode(org_id=org_id,
                                                        trial_id=mpc_id,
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
    form = IEInterimLocalCodeRequestForm(user_id=43,trial_id="NCT06028230",org_id=1, query_title="Sample Query for local", query=sample_query)
    result = test_handler(handler, form, stage = 'dev')
    print(result)
