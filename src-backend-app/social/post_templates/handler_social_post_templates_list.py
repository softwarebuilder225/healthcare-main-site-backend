"""
Public handler for listing and fetching post templates.

These endpoints are called by the frontend at post-creation time to populate the
TemplateTypeSelector.  Only active (non-deleted) templates are returned.

Endpoints:
  GET /social/post-templates               — list active templates
  GET /social/post-templates/{id_or_slug}  — get one template
"""
import logging
from typing import Any, Dict

from fastapi import HTTPException, status
from pydantic import BaseModel, Field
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
        "slug": tmpl.slug,
        "description": tmpl.description,
        "icon": tmpl.icon,
        "blocks": tmpl.blocks or [],
        "is_system": tmpl.is_system,
        "is_active": tmpl.is_active,
        "created_at": tmpl.created_at.isoformat() if tmpl.created_at else None,
        "updated_at": tmpl.updated_at.isoformat() if tmpl.updated_at else None,
    }


# ─────────────────────────────────────────────────────────────────────────────
# Request schemas
# ─────────────────────────────────────────────────────────────────────────────

class TemplateListRequest(BaseModel):
    """Query parameters for listing templates."""
    include_inactive: bool = Field(False, description="When True also return inactive templates")


# ─────────────────────────────────────────────────────────────────────────────
# Handlers
# ─────────────────────────────────────────────────────────────────────────────

async def handler_list_active_templates(
    db: DBSession,
    include_inactive: bool = False,
) -> StandardResponse:
    """
    Return all non-deleted templates.
    By default only active ones are returned (include_inactive=False).
    Ordered by name for a stable, predictable list in the UI.
    """
    try:
        stmt = select(PostTemplate).where(PostTemplate.is_deleted == False)  # noqa: E712
        if not include_inactive:
            stmt = stmt.where(PostTemplate.is_active == True)  # noqa: E712
        stmt = stmt.order_by(PostTemplate.name)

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
    id_or_slug: str,
    db: DBSession,
) -> StandardResponse:
    """
    Fetch a single active template by uq_id or slug.
    Returns 404 if the template does not exist, is deleted, or is inactive.
    """
    try:
        stmt = select(PostTemplate).where(
            PostTemplate.is_deleted == False,  # noqa: E712
            PostTemplate.is_active == True,    # noqa: E712
            (PostTemplate.template_uq_id == id_or_slug) | (PostTemplate.slug == id_or_slug),
        )
        result = await db.execute(stmt)
        tmpl = result.scalars().first()

        if not tmpl:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Post template '{id_or_slug}' not found",
            )

        return StandardResponse(
            status=ResponseStatus.SUCCESS,
            message="Template retrieved",
            data=_serialize(tmpl),
        )
    except HTTPException:
        raise
    except SQLAlchemyError as e:
        logger.error(f"DB error fetching template '{id_or_slug}': {e}")
        raise HTTPException(status_code=500, detail="Failed to fetch post template")
