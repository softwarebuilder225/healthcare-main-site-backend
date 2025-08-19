import logging
from sqlalchemy import select,func
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.exc import SQLAlchemyError
from pydantic import BaseModel, Field

from common.db.dependencies import DBSession
from common.models.api_models import StandardResponse, ResponseStatus,PaginationRequest
from common.sqlalchemy_models.sites.site_data import SiteDataCtGovTrials
from common.utils.pagination import get_pagination_dict
from common.sqlalchemy_models.ctgov_clone import IdInformation,Sponsors,Studies

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


class ListTrialsFrom(BaseModel):
    site_id: int = Field(..., description="ID of the site to which the trial will be added")
    pagination: PaginationRequest = Field(default_factory=PaginationRequest, description="Pagination parameters")

class ListTrialsResponse(BaseModel):
    nct_id: str = Field(..., description="NCT ID of the added trial")
    trial_identifier: list[str] = Field(..., description="List of trial identifiers")
    sponsors: list[str] = Field(..., description="List of sponsors")
    title: str = Field(..., description="Title of the trial")

async def handler(form: ListTrialsFrom, db: DBSession) -> StandardResponse:
    """List trials for a site."""
    
    # Get pagination parameters
    page = form.pagination.page
    limit = form.pagination.limit
    
    try:

        stmt = select(
            Studies.nct_id,
            func.array_agg(func.distinct(IdInformation.id_value)).label('trial_identifier'),
            func.array_agg(func.distinct(Sponsors.name)).label('sponsors'),
            Studies.official_title.label('title'),
        ).select_from(
            SiteDataCtGovTrials
        ).join(
            Studies, SiteDataCtGovTrials.trial_id == Studies.nct_id
        ).outerjoin(
            IdInformation, Studies.nct_id == IdInformation.nct_id
        ).outerjoin(
            Sponsors, Studies.nct_id == Sponsors.nct_id
        ).where(
            SiteDataCtGovTrials.site_id == form.site_id
        ).group_by(
            Studies.nct_id,
            Studies.official_title
        )
        paginated_query = stmt.offset(page * limit).limit(limit)
        study_result = await db.execute(paginated_query)
        studies = study_result.mappings().all()
        data = [ListTrialsResponse(**study_result).model_dump(mode="json") for study_result in studies]
        pagination_dict = get_pagination_dict(
            total_count=len(data),
            page=page,
            limit=limit
        )
        if data:
            return StandardResponse(
                status=ResponseStatus.SUCCESS,
                message="Trials retrieved successfully",
                data={
                    "trials": data,
                    "pagination": pagination_dict
                }
            )
        else:
            return StandardResponse(
                status=ResponseStatus.SUCCESS,
                message="No trials found",
                data={
                    "trials": [],
                    "pagination": pagination_dict
                }
            )
    except SQLAlchemyError as e:
        logger.error(f"Database error occurred: {e}")
        return StandardResponse(
            status=ResponseStatus.ERROR,
            message="Database error occurred",
            data=None
        ).model_dump(mode="json")
    except Exception as e:
        logger.error(f"Unexpected error occurred: {e}")
        return StandardResponse(
            status=ResponseStatus.ERROR,
            message="Unexpected error occurred",
            data=None
        ).model_dump(mode="json")

if __name__ == "__main__":
    from common.utils.utils_test import test_handler

    request = ListTrialsFrom(
        site_id=5,
        pagination = {"page":0, "limit":2}
    )
    result = test_handler(handler, request, stage='dev')
    print(result)
