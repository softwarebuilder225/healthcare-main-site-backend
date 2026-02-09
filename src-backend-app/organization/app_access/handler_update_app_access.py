import logging
from typing import Any, Dict, List, Optional, Set

from pydantic import BaseModel, Field, model_validator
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

	# New multi-org field
	target_org_ids: List[int] = Field(
		...,
		min_length=1,
		description="Organization IDs to update access for (multi-org).",
	)

	# New single-app field (common use-case)
	target_app: AppAccessConfig = Field(
		...,
		description="Single app to add to the target org(s).",
	)

	@model_validator(mode="after")
	def _validate_request(self) -> "UpdateOrgAppAccessForm":
		# basic validation; Pydantic already ensures ints
		if any(org_id <= 0 for org_id in self.target_org_ids):
			raise ValueError("All target_org_ids must be positive integers")
		return self

	model_config = {
		"json_schema_extra": {
			"example": {
				"target_org_ids": [15, 18, 21],
				"target_app": {
					"app_id": 1,
					"is_active": True,
					"access_level": "basic",
					"tags": ["general"],
					"notes": "Enable for recipient orgs",
					"additional_config": {},
					"usage_metrics": {},
				},
			}
		}
	}


class UpdateOrgAppAccessResponse(BaseModel):
	org_id: int = Field(..., description="Organization ID")
	created_apps: List[Dict[str, Any]] = Field(default_factory=list, description="Apps that were newly added")
	existing_app_ids: List[int] = Field(default_factory=list, description="Requested app IDs that already existed")
	invalid_app_ids: List[int] = Field(default_factory=list, description="Requested app IDs that do not exist")


class UpdateOrgAppAccessBatchResponse(BaseModel):
	requested_org_ids: List[int] = Field(..., description="Organization IDs requested")
	processed_org_ids: List[int] = Field(default_factory=list, description="Organization IDs processed")
	not_found_org_ids: List[int] = Field(default_factory=list, description="Organization IDs not found")
	org_results: List[UpdateOrgAppAccessResponse] = Field(default_factory=list, description="Per-org results")


async def handler(form: UpdateOrgAppAccessForm, db: DBSession) -> StandardResponse:
	"""
    Merge incoming apps into an organization's existing app access.
	"""

	try:
		# Normalize org IDs
		org_ids = list(dict.fromkeys(form.target_org_ids))

		# Single requested app
		app_id = form.target_app.app_id
		app_config = form.target_app

		# Basic org existence check (batch)
		org_result = await db.execute(select(Organization.id).where(Organization.id.in_(org_ids)))
		existing_org_ids = set(org_result.scalars().all())
		not_found_org_ids = sorted(list(set(org_ids) - existing_org_ids))
		processed_org_ids = [org_id for org_id in org_ids if org_id in existing_org_ids]

		# Validate app ID (single)
		app_row_result = await db.execute(select(AppList).where(AppList.id == app_id))
		app_row = app_row_result.scalars().first()
		if app_row is None:
			batch = UpdateOrgAppAccessBatchResponse(
				requested_org_ids=org_ids,
				processed_org_ids=processed_org_ids,
				not_found_org_ids=not_found_org_ids,
				org_results=[
					UpdateOrgAppAccessResponse(
						org_id=org_id,
						created_apps=[],
						existing_app_ids=[],
						invalid_app_ids=[app_id],
					)
					for org_id in processed_org_ids
				],
			)
			return StandardResponse(
				status=ResponseStatus.WARNING,
				message="Invalid app_id provided; no changes made",
				data=batch.model_dump(),
			)

		# Fetch existing accesses for all orgs/app IDs in one query
		access_result = await db.execute(
			select(OrgAppAccess).where(
				OrgAppAccess.org_id.in_(processed_org_ids),
				OrgAppAccess.app_id == app_id,
			)
		)
		existing_accesses = access_result.scalars().all()
		existing_org_ids_with_access = {a.org_id for a in existing_accesses}

		new_access_app_ids_by_org: Dict[int, Set[int]] = {org_id: set() for org_id in processed_org_ids}
		new_access_apps_by_org: Dict[int, List[Dict[str, Any]]] = {org_id: [] for org_id in processed_org_ids}

		for org_id in processed_org_ids:
			if org_id in existing_org_ids_with_access:
				continue
			new_access = OrgAppAccess(
				org_id=org_id,
				app_id=app_id,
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
			new_access_app_ids_by_org[org_id].add(app_id)
			new_access_apps_by_org[org_id].append(
				{
					"app_id": app_id,
					"app_name": app_row.name,
				}
			)

		any_new_access = any(len(v) > 0 for v in new_access_app_ids_by_org.values())
		if any_new_access:
			await db.commit()

		# Build per-org results
		org_results: List[UpdateOrgAppAccessResponse] = []
		for org_id in processed_org_ids:
			existing_app_ids = [app_id] if org_id in existing_org_ids_with_access else []
			org_results.append(
				UpdateOrgAppAccessResponse(
					org_id=org_id,
					created_apps=new_access_apps_by_org[org_id],
					existing_app_ids=existing_app_ids,
					invalid_app_ids=[],
				)
			)

		batch = UpdateOrgAppAccessBatchResponse(
			requested_org_ids=org_ids,
			processed_org_ids=processed_org_ids,
			not_found_org_ids=not_found_org_ids,
			org_results=org_results,
		)

		status = ResponseStatus.SUCCESS
		if not_found_org_ids:
			status = ResponseStatus.WARNING

		return StandardResponse(
			status=status,
			message="Organization app access updated",
			data=batch.model_dump(),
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
		target_org_ids=[160, 161],
		target_app=AppAccessConfig(
			app_id=12,
		),
	)

	print("Testing org additive app access update...")
	result = test_handler(handler, request, stage="dev")
	print(result)
