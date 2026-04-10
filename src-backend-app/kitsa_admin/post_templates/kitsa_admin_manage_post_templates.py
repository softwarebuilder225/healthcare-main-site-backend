"""
Admin router for Post Template management.

All routes require KitsaAdminContext.
Mounted at: /kitsa-admin/post-templates
"""
import logging
from fastapi import APIRouter, Path

from common.db.dependencies import DBSession
from common.auth.dependencies import KitsaAdminContext
from common.cache.redis_config import get_redis_client
from common.cache.route_cache import invalidate_cache_for_entities

from kitsa_admin.post_templates.handler_admin_post_templates import (
    PostTemplateCreateRequest,
    PostTemplateUpdateRequest,
    handler_list_templates,
    handler_get_template,
    handler_create_template,
    handler_update_template,
    handler_delete_template,
)

manage_post_templates_router = APIRouter()
logger = logging.getLogger(__name__)


async def _bust_template_cache():
    """Invalidate the social/post-templates list cache after any mutation."""
    try:
        redis = await get_redis_client()
        if redis:
            await invalidate_cache_for_entities(
                keys=["social/post-templates", "social/post-templates/detail"],
                invalidation_params={},
                redis=redis,
            )
    except Exception as exc:
        logger.warning(f"Template cache invalidation failed: {exc}")


@manage_post_templates_router.get(
    "",
    summary="List all post templates (admin)",
)
async def admin_list_post_templates(
    user_context: KitsaAdminContext,
    db: DBSession,
):
    """
    Returns all non-deleted post templates (active and inactive).
    Requires Kitsa admin or superadmin.
    """
    return await handler_list_templates(db)


@manage_post_templates_router.get(
    "/{id_or_slug}",
    summary="Get a post template by uq_id or slug (admin)",
)
async def admin_get_post_template(
    user_context: KitsaAdminContext,
    db: DBSession,
    id_or_slug: str = Path(..., description="Template unique ID or slug"),
):
    """
    Fetch a single post template by its `template_uq_id` or `slug`.
    Requires Kitsa admin or superadmin.
    """
    return await handler_get_template(id_or_slug, db)


@manage_post_templates_router.post(
    "",
    summary="Create a new post template (admin)",
)
async def admin_create_post_template(
    request: PostTemplateCreateRequest,
    user_context: KitsaAdminContext,
    db: DBSession,
):
    """
    Create a new post template.

    - **name**: Display name (e.g. "Trial Announcement")
    - **slug**: Unique machine-readable key, lowercase letters/numbers/underscores
      (e.g. "trial_announcement")
    - **description**: Short description shown in the admin list
    - **icon**: Lucide icon name (e.g. "FlaskConical")
    - **activeClass**: Tailwind classes for the selected state of the type button
    - **inactiveClass**: Tailwind classes for the unselected state
    - **blocks**: Ordered array of PostBlockDefinition objects
    - **is_active**: Whether the template appears in the post creation modal

    Requires Kitsa admin or superadmin.
    """
    admin_user_id = user_context["user_id"]
    result = await handler_create_template(request, admin_user_id, db)
    await _bust_template_cache()
    return result


@manage_post_templates_router.put(
    "/{id_or_slug}",
    summary="Update an existing post template (admin)",
)
async def admin_update_post_template(
    request: PostTemplateUpdateRequest,
    user_context: KitsaAdminContext,
    db: DBSession,
    id_or_slug: str = Path(..., description="Template unique ID or slug"),
):
    """
    Update an existing post template.  System templates are read-only.

    Only the provided fields are updated (partial update / PATCH semantics).
    Note: updating a template does **not** affect historical posts —
    each post stores a frozen `template_snapshot` in `post_metadata`.

    Requires Kitsa admin or superadmin.
    """
    admin_user_id = user_context["user_id"]
    result = await handler_update_template(id_or_slug, request, admin_user_id, db)
    await _bust_template_cache()
    return result


@manage_post_templates_router.delete(
    "/{id_or_slug}",
    summary="Soft-delete a post template (admin)",
)
async def admin_delete_post_template(
    user_context: KitsaAdminContext,
    db: DBSession,
    id_or_slug: str = Path(..., description="Template unique ID or slug"),
):
    """
    Soft-delete a post template (sets is_deleted=True, is_active=False).
    System templates are protected and cannot be deleted.

    Existing posts that used this template are unaffected — they carry their own
    `template_snapshot` in `post_metadata`.

    Requires Kitsa admin or superadmin.
    """
    admin_user_id = user_context["user_id"]
    result = await handler_delete_template(id_or_slug, admin_user_id, db)
    await _bust_template_cache()
    return result
