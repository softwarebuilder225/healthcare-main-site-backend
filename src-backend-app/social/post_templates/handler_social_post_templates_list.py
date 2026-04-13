"""Public handler for listing and fetching post templates.

These endpoints are called by the frontend at post-creation time to populate the
TemplateTypeSelector.  Only public templates (is_public=True) are returned.

Endpoints:
  GET /social/post-templates                    -- list public templates
  GET /social/post-templates/{template_uq_id}   -- get one template
"""
import logging
from typing import Any, Dict

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError

from common.db.dependencies import DBSession
from common.models.api_models import StandardResponse, ResponseStatus
from common.sqlalchemy_models.social.social_media import PostTemplate

logger = logging.getLogger(__name__)


# ─────────────────────────────────────────────────────────────────────────────
# Helpers
# ─────────────────────────────────────────────────────────────────────────────

def _serialize(tmpl: PostTemplate) -> Dict[str, Any]:
    return {
        "template_uq_id": tmpl.template_uq_id,
        "name": tmpl.name,
        "description": tmpl.description,
        "icon": tmpl.icon,
        "blocks": tmpl.blocks or [],
        "is_public": tmpl.is_public,
        "created_at": tmpl.created_at.isoformat() if tmpl.created_at else None,
        "updated_at": tmpl.updated_at.isoformat() if tmpl.updated_at else None,
    }


# ─────────────────────────────────────────────────────────────────────────────
# Handlers
# ─────────────────────────────────────────────────────────────────────────────

async def handler_list_active_templates(
    db: DBSession,
) -> StandardResponse:
    """
    Return all public templates (is_public=True), ordered by name.
    """
    try:
        stmt = (
            select(PostTemplate)
            .where(PostTemplate.is_public == True)  # noqa: E712
            .order_by(PostTemplate.name)
        )

        result = await db.execute(stmt)
        templates = result.scalars().all()

        return StandardResponse(
            status=ResponseStatus.SUCCESS,
            message=f"Retrieved {len(templates)} template(s)",
            data=[_serialize(t) for t in templates],
        )
    except SQLAlchemyError as e:
        logger.error(f"DB error listing social templates: {e}")
        raise HTTPException(status_code=500, detail="Failed to list post templates")


async def handler_get_active_template(
    template_uq_id: str,
    db: DBSession,
) -> StandardResponse:
    """
    Fetch a single public template by template_uq_id.
    Returns 404 if not found or not public.
    """
    try:
        stmt = select(PostTemplate).where(
            PostTemplate.is_public == True,  # noqa: E712
            PostTemplate.template_uq_id == template_uq_id,
        )
        result = await db.execute(stmt)
        tmpl = result.scalars().first()

        if not tmpl:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Post template '{template_uq_id}' not found",
            )

        return StandardResponse(
            status=ResponseStatus.SUCCESS,
            message="Template retrieved",
            data=_serialize(tmpl),
        )
    except HTTPException:
        raise
    except SQLAlchemyError as e:
        logger.error(f"DB error fetching template '{template_uq_id}': {e}")
        raise HTTPException(status_code=500, detail="Failed to fetch post template")
