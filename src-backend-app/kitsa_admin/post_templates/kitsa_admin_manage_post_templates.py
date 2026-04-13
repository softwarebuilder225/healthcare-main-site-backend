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
    """Invalidate all social/post-templates list and detail cache entries after any mutation.

    The list endpoint uses no invalidation keys so keys are shaped like
    ``social/post-templates:hash=<h>``.  The detail endpoint keys are shaped
    ``social/post-templates/detail:id_or_slug=<v>:hash=<h>``.
    Scanning both prefixes catches every variant without relying on a
    specific entity param.
    """
    try:
        redis = await get_redis_client()
        if not redis:
            return
        patterns = ["social/post-templates:*", "social/post-templates/detail:*"]
        for pattern in patterns:
            keys_to_delete = [k async for k in redis.scan_iter(match=pattern)]
            for key in keys_to_delete:
                try:
                    await redis.delete(key)
                except Exception:
                    pass
            if keys_to_delete:
                logger.info(f"Busted {len(keys_to_delete)} cache key(s) matching '{pattern}'")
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
    Returns all post templates.
    Requires Kitsa admin or superadmin.
    """
    return await handler_list_templates(db)


@manage_post_templates_router.get(
    "/{template_uq_id}",
    summary="Get a post template by uq_id (admin)",
)
async def admin_get_post_template(
    user_context: KitsaAdminContext,
    db: DBSession,
    template_uq_id: str = Path(..., description="Template unique ID"),
):
    """
    Fetch a single post template by its `template_uq_id`.
    Requires Kitsa admin or superadmin.
    """
    return await handler_get_template(template_uq_id, db)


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
    - **description**: Short description shown in the admin list
    - **icon**: Lucide icon name (e.g. "FlaskConical")
    - **blocks**: Ordered array of PostBlockDefinition objects
    - **is_public**: Whether the template is visible in the user post-creation modal

    Requires Kitsa admin or superadmin.
    """
    admin_user_id = user_context["user_id"]
    result = await handler_create_template(request, admin_user_id, db)
    await _bust_template_cache()
    return result


@manage_post_templates_router.put(
    "/{template_uq_id}",
    summary="Update an existing post template (admin)",
)
async def admin_update_post_template(
    request: PostTemplateUpdateRequest,
    user_context: KitsaAdminContext,
    db: DBSession,
    template_uq_id: str = Path(..., description="Template unique ID"),
):
    """
    Update an existing post template.

    Only the provided fields are updated (any field omitted or null is left
    unchanged).  Set `is_public=false` to hide a template from the post-creation
    modal without deleting it.

    Requires Kitsa admin or superadmin.
    """
    admin_user_id = user_context["user_id"]
    result = await handler_update_template(template_uq_id, request, admin_user_id, db)
    await _bust_template_cache()
    return result


@manage_post_templates_router.delete(
    "/{template_uq_id}",
    summary="Delete a post template (admin)",
)
async def admin_delete_post_template(
    user_context: KitsaAdminContext,
    db: DBSession,
    template_uq_id: str = Path(..., description="Template unique ID"),
):
    """
    Permanently delete a post template.

    Existing posts that used this template are unaffected.

    Requires Kitsa admin or superadmin.
    """
    admin_user_id = user_context["user_id"]
    result = await handler_delete_template(template_uq_id, admin_user_id, db)
    await _bust_template_cache()
    return result
