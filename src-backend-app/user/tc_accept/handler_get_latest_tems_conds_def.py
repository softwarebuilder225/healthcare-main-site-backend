from typing import Optional

from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from fastapi import HTTPException

from common.sqlalchemy_models.terms_and_cond import TermsConditionsDef, TermsConditionsUser


class GetLatestTermsConditionsDefForm(BaseModel):
    active_only: bool = Field(default=True, description="If True, returns the latest active version only")
    user_id: Optional[int] = Field(default=None, description="Current authenticated user ID (optional for tc_accept lookup)")
    org_id: Optional[int] = Field(default=None, description="Current active organization ID (optional for tc_accept lookup)")


async def handler(form: GetLatestTermsConditionsDefForm, db: AsyncSession):
    query = select(TermsConditionsDef)
    if form.active_only:
        query = query.where(TermsConditionsDef.active == True)  # noqa: E712
    query = query.order_by(TermsConditionsDef.created_at.desc())

    result = await db.execute(query)
    latest = result.scalars().first()

    if not latest:
        raise HTTPException(status_code=404, detail="No terms & conditions definition found")

    tc_accept_value: Optional[bool] = None
    # Attempt acceptance lookup only if both identifiers provided
    if form.user_id is not None and form.org_id is not None:
        try:
            accept_q = select(TermsConditionsUser).where(
                TermsConditionsUser.tc_id == latest.id,
                TermsConditionsUser.user_id == form.user_id,
                TermsConditionsUser.org_id == form.org_id,
            )
            accept_res = await db.execute(accept_q)
            accept_row = accept_res.scalars().first()
            if accept_row:
                tc_accept_value = accept_row.tc_accept
        except Exception as e:
            print('************************', e)
            # Silently ignore lookup errors; keep tc_accept_value as None
            tc_accept_value = None

    return {
        "id": latest.id,
        "version": latest.version,
        "description": latest.description,
        "active": latest.active,
        "content": latest.content,
        "created_at": latest.created_at,
        "updated_at": latest.updated_at,
        "tc_accept": tc_accept_value,
    }


if __name__ == "__main__":
    from common.utils.utils_test import test_handler

    sample_with_user = GetLatestTermsConditionsDefForm(
        active_only=True,
        user_id=41,
        org_id=1,
    )

    result = test_handler(handler, sample_with_user, stage='dev')
    print(result)
