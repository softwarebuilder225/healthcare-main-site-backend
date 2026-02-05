import logging
from typing import Any, Dict, List, Optional, Set

from pydantic import BaseModel, Field
from sqlalchemy import select
from datetime import datetime

from common.db.dependencies import DBSession
from common.models.api_models import ResponseStatus, StandardResponse
from common.sqlalchemy_models.apps.app import AppList, OrgAppAccess
from common.sqlalchemy_models.user.org import Organization

logger = logging.getLogger(__name__)


class AppAccessConfig(BaseModel):
	"""Configuration for a single app access."""

	app_id: int = Field(..., description="App ID")
	is_active: bool = Field(True, description="Whether the app access is active")
	access_level: str = Field("basic", description="Access level for this app")
	subscription_start: Optional[datetime] = Field(None, description="Subscription start date")
	subscription_end: Optional[datetime] = Field(None, description="Subscription end date")
	tags: List[str] = Field(default_factory=list, description="Access tags for this app")
	notes: Optional[str] = Field(None, description="Access notes for this app")
	additional_config: Dict[str, Any] = Field(default_factory=dict, description="Additional configuration for this app")
	usage_metrics: Dict[str, Any] = Field(default_factory=dict, description="Usage metrics for this app")


class UpdateOrgAppAccessForm(BaseModel):
	"""Org-facing app access update request.

	This endpoint is *merge/additive*:
	- If an app is already accessible to the org, it is left unchanged.
	- If an app is not yet accessible, it is created using provided config.

	It does NOT delete any existing org app accesses.
	"""

	user_id: Optional[int] = Field(None, description="User ID making the request - Added by system")
	target_org_id: int = Field(..., description="Organization ID to update access for - Added by system")
	target_apps: List[AppAccessConfig] = Field(default_factory=list, description="Apps to add to this org")

	model_config = {
		"json_schema_extra": {
			"example": {
				"target_org_id": 15,
				"target_apps": [
					{
						"app_id": 1,
						"is_active": True,
						"access_level": "basic",
						"tags": ["general"],
						"notes": "Enable for our org",
						"additional_config": {},
						"usage_metrics": {},
					}
				],
			}
		}
	}


class UpdateOrgAppAccessResponse(BaseModel):
	org_id: int = Field(..., description="Organization ID")
	created_apps: List[Dict[str, Any]] = Field(default_factory=list, description="Apps that were newly added")
	existing_app_ids: List[int] = Field(default_factory=list, description="Requested app IDs that already existed")
	invalid_app_ids: List[int] = Field(default_factory=list, description="Requested app IDs that do not exist")


async def handler(form: UpdateOrgAppAccessForm, db: DBSession) -> StandardResponse:
	"""
    Merge incoming apps into an organization's existing app access.
	"""

	try:
		org_id = form.target_org_id
		requested_apps = form.target_apps or []
		requested_app_ids = {a.app_id for a in requested_apps}

		# Basic org existence check
		org_result = await db.execute(select(Organization.id).where(Organization.id == org_id))
		if org_result.scalar_one_or_none() is None:
			return StandardResponse(
				status=ResponseStatus.ERROR,
				message=f"Organization with ID {org_id} not found",
				data=None,
			)

		if not requested_app_ids:
			response = UpdateOrgAppAccessResponse(
				org_id=org_id,
				created_apps=[],
				existing_app_ids=[],
				invalid_app_ids=[],
			)
			return StandardResponse(
				status=ResponseStatus.SUCCESS,
				message="No apps provided; no changes made",
				data=response.model_dump(),
			)

		# Validate app IDs
		apps_result = await db.execute(select(AppList).where(AppList.id.in_(requested_app_ids)))
		existing_apps = apps_result.scalars().all()
		apps_id_map = {app.id: app for app in existing_apps}
		valid_app_ids = set(apps_id_map.keys())
		invalid_app_ids = sorted(list(requested_app_ids - valid_app_ids))

		# Fetch existing accesses for the org for these app IDs only
		access_result = await db.execute(
			select(OrgAppAccess).where(
				OrgAppAccess.org_id == org_id,
				OrgAppAccess.app_id.in_(valid_app_ids),
			)
		)
		existing_accesses = access_result.scalars().all()
		existing_access_app_ids = {a.app_id for a in existing_accesses}

		# Create accesses for missing app IDs
		created_apps: List[Dict[str, Any]] = []
		created_app_ids: Set[int] = set()
		for app_config in requested_apps:
			if app_config.app_id not in valid_app_ids:
				continue
			if app_config.app_id in existing_access_app_ids:
				continue

			new_access = OrgAppAccess(
				org_id=org_id,
				app_id=app_config.app_id,
				is_active=app_config.is_active,
				access_level=app_config.access_level,
				subscription_start=app_config.subscription_start,
				subscription_end=app_config.subscription_end,
				tags=app_config.tags,
				notes=app_config.notes,
				additional_config=app_config.additional_config,
				usage_metrics=app_config.usage_metrics,
			)
			db.add(new_access)
			created_app_ids.add(app_config.app_id)
			created_apps.append(
				{
					"app_id": app_config.app_id,
					"app_name": apps_id_map[app_config.app_id].name,
				}
			)

		if created_apps:
			await db.commit()

		existing_app_ids = sorted(list((requested_app_ids & valid_app_ids) - created_app_ids))

		response = UpdateOrgAppAccessResponse(
			org_id=org_id,
			created_apps=created_apps,
			existing_app_ids=existing_app_ids,
			invalid_app_ids=invalid_app_ids,
		)

		return StandardResponse(
			status=ResponseStatus.SUCCESS,
			message="Organization app access updated",
			data=response.model_dump(),
		)

	except Exception as e:
		logger.exception("Error updating organization app access")
		try:
			await db.rollback()
		except Exception:
			pass
		return StandardResponse(
			status=ResponseStatus.ERROR,
			message=f"Error updating organization app access: {str(e)}",
			data=None,
		)


# Test handler
if __name__ == "__main__":

	from common.utils.utils_test import test_handler

	request = UpdateOrgAppAccessForm(
		user_id=1,
		target_org_id=160,
		target_apps=[
			AppAccessConfig(
				app_id=12,
			),
		],
	)

	print("Testing org additive app access update...")
	result = test_handler(handler, request, stage="dev")
	print(result)
