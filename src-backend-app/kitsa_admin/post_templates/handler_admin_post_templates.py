"""Admin handlers for Post Template CRUD.

Endpoints (all require KitsaAdminContext):
  GET    /admin/post-templates                    -- list all templates
  GET    /admin/post-templates/{template_uq_id}   -- get one template
  POST   /admin/post-templates                    -- create template
  PUT    /admin/post-templates/{template_uq_id}   -- update template
  DELETE /admin/post-templates/{template_uq_id}   -- delete template
"""
import logging
import time
import random
from typing import Any, Dict, List, Optional

from fastapi import HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError, IntegrityError

from common.db.dependencies import DBSession
from common.models.api_models import StandardResponse, ResponseStatus
from common.sqlalchemy_models.social.social_media import PostTemplate

logger = logging.getLogger(__name__)


# ─────────────────────────────────────────────────────────────────────────────
# Helpers
# ─────────────────────────────────────────────────────────────────────────────

def _generate_template_uq_id() -> str:
    """Generate a short unique ID for templates."""
    ts = int(time.time() * 1000)
    rnd = random.randint(0, 999999)
    return f"tmpl_{ts}{rnd:06d}"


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


async def _get_template(template_uq_id: str, db: DBSession) -> PostTemplate:
    """Fetch a template by template_uq_id. Raises 404 if not found."""
    stmt = select(PostTemplate).where(PostTemplate.template_uq_id == template_uq_id)
    result = await db.execute(stmt)
    tmpl = result.scalars().first()
    if not tmpl:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Post template '{template_uq_id}' not found",
        )
    return tmpl


# ─────────────────────────────────────────────────────────────────────────────
# Pydantic schemas
# ─────────────────────────────────────────────────────────────────────────────

class PostTemplateCreateRequest(BaseModel):
    template_uq_id: Optional[str] = Field(None, max_length=100)  # if None, auto-generated
    name: str = Field(..., min_length=1, max_length=255)
    description: Optional[str] = Field(None, max_length=1000)
    icon: Optional[str] = Field(None, max_length=512)
    blocks: List[Dict[str, Any]] = Field(default_factory=list)
    is_public: bool = Field(True)


class PostTemplateUpdateRequest(BaseModel):
    name: Optional[str] = Field(None, min_length=1, max_length=255)
    description: Optional[str] = Field(None, max_length=1000)
    icon: Optional[str] = Field(None, max_length=512)
    blocks: Optional[List[Dict[str, Any]]] = None
    is_public: Optional[bool] = None


# ─────────────────────────────────────────────────────────────────────────────
# Handlers
# ─────────────────────────────────────────────────────────────────────────────

async def handler_list_templates(db: DBSession) -> StandardResponse:
    """Return all templates ordered by name (admin sees all regardless of is_public)."""
    try:
        stmt = select(PostTemplate).order_by(PostTemplate.name)
        result = await db.execute(stmt)
        templates = result.scalars().all()
        return StandardResponse(
            status=ResponseStatus.SUCCESS,
            message=f"Retrieved {len(templates)} template(s)",
            data=[_serialize(t) for t in templates],
        )
    except SQLAlchemyError as e:
        logger.error(f"DB error listing templates: {e}")
        raise HTTPException(status_code=500, detail="Failed to list templates")


async def handler_get_template(template_uq_id: str, db: DBSession) -> StandardResponse:
    """Fetch a single template by template_uq_id."""
    tmpl = await _get_template(template_uq_id, db)
    return StandardResponse(
        status=ResponseStatus.SUCCESS,
        message="Template retrieved",
        data=_serialize(tmpl),
    )


async def handler_create_template(
    request: PostTemplateCreateRequest,
    admin_user_id: int,
    db: DBSession,
) -> StandardResponse:
    """Create a new post template."""
    try:
        tmpl = PostTemplate(
            template_uq_id=request.template_uq_id or _generate_template_uq_id(),
            name=request.name,
            description=request.description,
            icon=request.icon,
            blocks=request.blocks,
            is_public=request.is_public,
            created_by=admin_user_id,
            updated_by=admin_user_id,
        )
        db.add(tmpl)
        await db.commit()
        await db.refresh(tmpl)

        logger.info(f"Admin {admin_user_id} created template '{tmpl.template_uq_id}'")
        return StandardResponse(
            status=ResponseStatus.SUCCESS,
            message="Template created successfully",
            data=_serialize(tmpl),
        )
    except HTTPException:
        raise
    except IntegrityError:
        await db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"A template with id '{tmpl.template_uq_id}' already exists",
        )
    except SQLAlchemyError as e:
        await db.rollback()
        logger.error(f"DB error creating template: {e}")
        raise HTTPException(status_code=500, detail="Failed to create template")


async def handler_update_template(
    template_uq_id: str,
    request: PostTemplateUpdateRequest,
    admin_user_id: int,
    db: DBSession,
) -> StandardResponse:
    """Update an existing template."""
    tmpl = await _get_template(template_uq_id, db)

    try:
        if request.name is not None:
            tmpl.name = request.name
        if request.description is not None:
            tmpl.description = request.description
        if request.icon is not None:
            tmpl.icon = request.icon
        if request.blocks is not None:
            tmpl.blocks = request.blocks
        if request.is_public is not None:
            tmpl.is_public = request.is_public
        tmpl.updated_by = admin_user_id

        await db.commit()
        await db.refresh(tmpl)

        logger.info(f"Admin {admin_user_id} updated template '{tmpl.template_uq_id}'")
        return StandardResponse(
            status=ResponseStatus.SUCCESS,
            message="Template updated successfully",
            data=_serialize(tmpl),
        )
    except HTTPException:
        raise
    except SQLAlchemyError as e:
        await db.rollback()
        logger.error(f"DB error updating template: {e}")
        raise HTTPException(status_code=500, detail="Failed to update template")


async def handler_delete_template(
    template_uq_id: str,
    admin_user_id: int,
    db: DBSession,
) -> StandardResponse:
    """Permanently delete a template."""
    tmpl = await _get_template(template_uq_id, db)

    try:
        await db.delete(tmpl)
        await db.commit()

        logger.info(f"Admin {admin_user_id} deleted template '{tmpl.template_uq_id}'")
        return StandardResponse(
            status=ResponseStatus.SUCCESS,
            message="Template deleted successfully",
            data={"template_uq_id": tmpl.template_uq_id},
        )
    except SQLAlchemyError as e:
        await db.rollback()
        logger.error(f"DB error deleting template: {e}")
        raise HTTPException(status_code=500, detail="Failed to delete template")


if __name__ == "__main__":
    # Run the dedicated seeding script instead:
    #   python src-backend-app/kitsa_admin/post_templates/seed_post_templates.py
    raise SystemExit("Use seed_post_templates.py to seed system templates.")

