import logging
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field
from sqlalchemy import select, func

from common.db.dependencies import DBSession
from common.models.api_models import StandardResponse, ResponseStatus

from common.sqlalchemy_models.sites.site import KitsaSite
from common.sqlalchemy_models.user.org import Organization


logger = logging.getLogger(__name__)


class VerifiedSitesOrgsResponse(BaseModel):
	"""Response payload for verified sites + organizations sync."""

	verified_sites: List[Dict[str, Any]] = Field(default_factory=list)
	organizations: List[Dict[str, Any]] = Field(default_factory=list)


class VerifiedSitesRequest(BaseModel):
	"""Request model for the verified orgs/sites endpoint.

	This endpoint currently takes no parameters, but `test_handler` expects a request object.
	"""

	model_config = {
		"json_schema_extra": {
			"example": {}
		}
	}


async def handler(request: VerifiedSitesRequest, db: DBSession):
	"""Return verified sites' profile_ids and orgs' profile_id + last update timestamp.

	Contract:
	- Verified sites are defined as `sites.sites.is_verified = true`.
	- Organization timestamp is `updated_at` when present, otherwise `created_at`.
	"""
	try:
		# Verified sites (profile_id + last_modified)
		site_last_modified = func.coalesce(KitsaSite.updated_at, KitsaSite.created_at).label(
			"last_modified_at"
		)
		site_query = (
			select(KitsaSite.profile_id, site_last_modified)
			.where(KitsaSite.is_verified.is_(True))
			.where(KitsaSite.profile_id.isnot(None))
			.order_by(site_last_modified.desc(), KitsaSite.profile_id.asc())
		)
		site_result = await db.execute(site_query)
		site_rows = site_result.fetchall()
		verified_sites = []
		for profile_id, last_modified_at in site_rows:
			verified_sites.append(
				{
					"profile_id": profile_id,
					"last_modified_at": last_modified_at.isoformat() if last_modified_at else None,
				}
			)

		# Organizations (profile_id + last_modified)
		# Use COALESCE(updated_at, created_at), though updated_at is non-null by default.
		org_last_modified = func.coalesce(Organization.updated_at, Organization.created_at).label(
			"last_modified_at"
		)
		org_query = (
			select(Organization.profile_id, org_last_modified)
			.where(Organization.profile_id.isnot(None))
			.order_by(org_last_modified.desc(), Organization.profile_id.asc())
		)
		org_result = await db.execute(org_query)
		org_rows = org_result.fetchall()
		organizations = []
		for profile_id, last_modified_at in org_rows:
			organizations.append(
				{
					"profile_id": profile_id,
					"last_modified_at": last_modified_at.isoformat() if last_modified_at else None,
				}
			)

		payload = VerifiedSitesOrgsResponse(
			verified_sites=verified_sites,
			organizations=organizations,
		)

		return StandardResponse(
			status=ResponseStatus.SUCCESS,
			message="Verified sites and organizations retrieved successfully",
			data=payload.model_dump(),
		)
	except Exception as e:
		logger.exception("Error retrieving verified orgs/sites")
		return StandardResponse(
			status=ResponseStatus.ERROR,
			message=f"Error retrieving verified orgs/sites: {str(e)}",
			data=None,
		)


if __name__ == "__main__":
	from common.utils.utils_test import test_handler

	request = VerifiedSitesRequest()
	result = test_handler(handler, request, stage="dev")
	print(result)
