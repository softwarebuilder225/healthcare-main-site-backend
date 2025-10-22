from common.db.dependencies import DBSession
from common.models.api_models import StandardResponse, ResponseStatus


async def handler(db: DBSession, user_id: int):
    return StandardResponse(
        status=ResponseStatus.SUCCESS,
        message="Volunteer details retrieved successfully",
        data=[]
    )
