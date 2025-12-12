from typing import Optional

from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from fastapi import HTTPException

from common.sqlalchemy_models.terms_and_cond import (
	TermsConditionsDef,
	TermsConditionsUser,
)


class TermsConditionsAcceptForm(BaseModel):
	org_id: int = Field(..., description="Target Organization ID")
	user_id: int = Field(..., description="User ID making the request - Added by system")
	tc_accept: Optional[bool] = Field(None, description="Tri-state acceptance: null, true, false")


async def handler(form: TermsConditionsAcceptForm, db: AsyncSession):
	latest_def_result = await db.execute(
		select(TermsConditionsDef).order_by(TermsConditionsDef.created_at.desc())
	)
	latest_def = latest_def_result.scalars().first()

	if not latest_def:
		raise HTTPException(status_code=404, detail="No terms & conditions definition found")

	# Check for existing acceptance
	existing_accept_result = await db.execute(
		select(TermsConditionsUser).where(
			TermsConditionsUser.tc_id == latest_def.id,
			TermsConditionsUser.org_id == form.org_id,
			TermsConditionsUser.user_id == form.user_id,
		)
	)
	existing_accept = existing_accept_result.scalars().first()

	if existing_accept:
		# Update existing record with the new tri-state acceptance value
		existing_accept.tc_accept = form.tc_accept
		await db.commit()
		await db.refresh(existing_accept)

		return {
			"tc_id": existing_accept.tc_id,
			"org_id": existing_accept.org_id,
			"user_id": existing_accept.user_id,
			"tc_accept": existing_accept.tc_accept,
			"version": latest_def.version,
			"definition_active": latest_def.active,
			"created_at": existing_accept.created_at,
		}

	acceptance = TermsConditionsUser(
		tc_id=latest_def.id,
		org_id=form.org_id,
		user_id=form.user_id,
		tc_accept=form.tc_accept,
	)
	db.add(acceptance)
	await db.commit()
	await db.refresh(acceptance)

	return {
		"tc_id": acceptance.tc_id,
		"org_id": acceptance.org_id,
		"user_id": acceptance.user_id,
		"tc_accept": acceptance.tc_accept,
		"version": latest_def.version,
		"definition_active": latest_def.active,
		"created_at": acceptance.created_at,
	}


if __name__ == "__main__":
	from common.utils.utils_test import test_handler

	form = TermsConditionsAcceptForm(
		org_id=1,
		user_id=41,
		tc_accept=False,
	)
	result = test_handler(handler, form, stage='dev')
	print(result)
