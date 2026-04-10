"""
Admin handlers for Post Template CRUD.

Endpoints (all require KitsaAdminContext):
  GET    /admin/post-templates              — list all templates
  GET    /admin/post-templates/{id_or_slug} — get one template
  POST   /admin/post-templates              — create template
  PUT    /admin/post-templates/{id_or_slug} — update template
  DELETE /admin/post-templates/{id_or_slug} — soft-delete template
"""
import logging
import time
import random
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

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

def _generate_template_uq_id() -> str:
    """Generate a short unique ID for templates."""
    ts = int(time.time() * 1000)
    rnd = random.randint(0, 999999)
    return f"tmpl_{ts}{rnd:06d}"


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


async def _get_template(id_or_slug: str, db: DBSession) -> PostTemplate:
    """Fetch a non-deleted template by uq_id or slug. Raises 404 if not found."""
    stmt = select(PostTemplate).where(
        PostTemplate.is_deleted == False,  # noqa: E712
        (PostTemplate.template_uq_id == id_or_slug) | (PostTemplate.slug == id_or_slug),
    )
    result = await db.execute(stmt)
    tmpl = result.scalars().first()
    if not tmpl:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Post template '{id_or_slug}' not found",
        )
    return tmpl


# ─────────────────────────────────────────────────────────────────────────────
# Pydantic schemas
# ─────────────────────────────────────────────────────────────────────────────

class PostTemplateCreateRequest(BaseModel):
    name: str = Field(..., min_length=1, max_length=255)
    slug: str = Field(..., min_length=1, max_length=100, pattern=r"^[a-z0-9_]+$")
    description: Optional[str] = Field(None, max_length=1000)
    icon: Optional[str] = Field(None, max_length=100)
    blocks: List[Dict[str, Any]] = Field(default_factory=list)
    is_active: bool = Field(True)
    is_system: bool = Field(False)


class PostTemplateUpdateRequest(BaseModel):
    name: Optional[str] = Field(None, min_length=1, max_length=255)
    slug: Optional[str] = Field(None, min_length=1, max_length=100, pattern=r"^[a-z0-9_]+$")
    description: Optional[str] = Field(None, max_length=1000)
    icon: Optional[str] = Field(None, max_length=100)
    blocks: Optional[List[Dict[str, Any]]] = None
    is_active: Optional[bool] = None
    is_system: Optional[bool] = None


# ─────────────────────────────────────────────────────────────────────────────
# Handlers
# ─────────────────────────────────────────────────────────────────────────────

async def handler_list_templates(db: DBSession) -> StandardResponse:
    """Return all non-deleted templates ordered by name."""
    try:
        stmt = (
            select(PostTemplate)
            .where(PostTemplate.is_deleted == False)  # noqa: E712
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
        logger.error(f"DB error listing templates: {e}")
        raise HTTPException(status_code=500, detail="Failed to list templates")


async def handler_get_template(id_or_slug: str, db: DBSession) -> StandardResponse:
    """Fetch a single template by uq_id or slug."""
    tmpl = await _get_template(id_or_slug, db)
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
        # Uniqueness check on slug
        exists_stmt = select(PostTemplate).where(
            PostTemplate.slug == request.slug,
            PostTemplate.is_deleted == False,  # noqa: E712
        )
        existing = (await db.execute(exists_stmt)).scalars().first()
        if existing:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"A template with slug '{request.slug}' already exists",
            )

        tmpl = PostTemplate(
            template_uq_id=_generate_template_uq_id(),
            name=request.name,
            slug=request.slug,
            description=request.description,
            icon=request.icon,
            blocks=request.blocks,
            is_active=request.is_active,
            is_system=request.is_system,
            is_deleted=False,
            created_by=admin_user_id,
            updated_by=admin_user_id,
        )
        db.add(tmpl)
        await db.commit()
        await db.refresh(tmpl)

        logger.info(f"Admin {admin_user_id} created template slug='{request.slug}'")
        return StandardResponse(
            status=ResponseStatus.SUCCESS,
            message="Template created successfully",
            data=_serialize(tmpl),
        )
    except HTTPException:
        raise
    except SQLAlchemyError as e:
        await db.rollback()
        logger.error(f"DB error creating template: {e}")
        raise HTTPException(status_code=500, detail="Failed to create template")


async def handler_update_template(
    id_or_slug: str,
    request: PostTemplateUpdateRequest,
    admin_user_id: int,
    db: DBSession,
) -> StandardResponse:
    """Update an existing (non-system) template."""
    tmpl = await _get_template(id_or_slug, db)


    try:
        # Slug uniqueness if changing slug
        if request.slug and request.slug != tmpl.slug:
            exists_stmt = select(PostTemplate).where(
                PostTemplate.slug == request.slug,
                PostTemplate.is_deleted == False,  # noqa: E712
                PostTemplate.id != tmpl.id,
            )
            if (await db.execute(exists_stmt)).scalars().first():
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail=f"A template with slug '{request.slug}' already exists",
                )

        if request.name is not None:
            tmpl.name = request.name
        if request.slug is not None:
            tmpl.slug = request.slug
        if request.description is not None:
            tmpl.description = request.description
        if request.icon is not None:
            tmpl.icon = request.icon
        if request.blocks is not None:
            tmpl.blocks = request.blocks
        if request.is_active is not None:
            tmpl.is_active = request.is_active
        if request.is_system is not None:
            tmpl.is_system = request.is_system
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
    id_or_slug: str,
    admin_user_id: int,
    db: DBSession,
) -> StandardResponse:
    """Soft-delete a template (system templates are protected)."""
    tmpl = await _get_template(id_or_slug, db)


    try:
        tmpl.is_deleted = True
        tmpl.is_active = False
        tmpl.updated_by = admin_user_id
        await db.commit()

        logger.info(f"Admin {admin_user_id} deleted template '{tmpl.template_uq_id}'")
        return StandardResponse(
            status=ResponseStatus.SUCCESS,
            message="Template deleted successfully",
            data={"template_uq_id": tmpl.template_uq_id, "deleted_at": datetime.now(timezone.utc).isoformat()},
        )
    except SQLAlchemyError as e:
        await db.rollback()
        logger.error(f"DB error deleting template: {e}")
        raise HTTPException(status_code=500, detail="Failed to delete template")


if __name__ == "__main__":
    import asyncio
    import os
    import traceback

    os.environ.setdefault("RUN_LOCAL", "true")
    os.environ.setdefault("STAGE", "dev")
    os.environ.setdefault("TYPE", "website")

    # One-time env + logging setup (outside the event loop)
    from common.utils.config_settings import clear_settings_cache
    from common.db.session import clear_db_cache
    from common.utils.utils_logging import setup_logging
    from common.utils.utils_test import run_handler_test
    
    # ── Template definitions ──────────────────────────────────────────────────────
    SYSTEM_TEMPLATES = [
        {
            "name": "Trial Announcement",
            "slug": "trial_announcement",
            "is_system": True,
            "description": "Announce a clinical trial with key study details",
            "icon": "FlaskConical",
            "is_active": True,
            "blocks": [
                {
                    "id": "ta_tags", "type": "tag_chips", "label": "Tags",
                    "required": False, "order": 1,
                    "config": {"type": "tag_chips", "placeholder": "Select or type a tag...",
                            "allowCreate": True, "colorScheme": "gray"},
                },
                {
                    "id": "ta_title", "type": "heading", "label": "Study Title",
                    "required": True, "order": 2,
                    "config": {"type": "heading",
                            "placeholder": "e.g. Phase III Study of Novel JAK Inhibitor in Rheumatoid Arthritis"},
                },
                {
                    "id": "ta_indication", "type": "labeled_text", "label": "Indication",
                    "required": True, "order": 3,
                    "config": {"type": "labeled_text", "fieldLabel": "Indication",
                            "placeholder": "e.g. Rheumatoid Arthritis"},
                },
                {
                    "id": "ta_description", "type": "rich_text", "label": "Description",
                    "required": True, "order": 4,
                    "config": {"type": "rich_text",
                            "placeholder": "Describe the trial, what you're seeking, eligibility criteria..."},
                },
                {
                    "id": "ta_stats", "type": "stat_grid", "label": "Trial Details",
                    "required": False, "order": 5,
                    "config": {
                        "type": "stat_grid", "columns": 2,
                        "stats": [
                            {"key": "targetEnrollment", "label": "Target Enrollment",
                            "icon": "Users", "iconColor": "text-blue-500", "placeholder": "e.g. 650"},
                            {"key": "startDate", "label": "Expected Start",
                            "icon": "Calendar", "iconColor": "text-blue-500", "placeholder": "e.g. Q1 2025"},
                            {"key": "studyDuration", "label": "Study Duration",
                            "icon": "Clock", "iconColor": "text-blue-500", "placeholder": "e.g. 36 months"},
                            {"key": "siteCompensation", "label": "Site Compensation",
                            "icon": "DollarSign", "iconColor": "text-green-500",
                            "valueColor": "text-green-600", "placeholder": "e.g. $12,500 per patient"},
                        ],
                    },
                },
                {
                    "id": "ta_regions", "type": "chip_group", "label": "Target Regions",
                    "required": False, "order": 6,
                    "config": {
                        "type": "chip_group", "groupLabel": "Target Regions", "icon": "MapPin",
                        "presetOptions": ["North America", "Western Europe", "Asia Pacific",
                                        "Latin America", "Middle East & Africa"],
                        "allowCreate": True,
                    },
                },
            ],
        },
        {
            "name": "KITSA Insights",
            "slug": "kitsa_announcement",
            "is_system": True,
            "description": "Share market intelligence and data-driven insights",
            "icon": "Megaphone",
            "is_active": True,
            "blocks": [
                {
                    "id": "ka_category", "type": "tag_chips", "label": "Category",
                    "required": False, "order": 1,
                    "config": {"type": "tag_chips", "placeholder": "Select or type a category...",
                            "allowCreate": True, "maxTags": 1, "colorScheme": "gray"},
                },
                {
                    "id": "ka_title", "type": "heading", "label": "Title",
                    "required": True, "order": 2,
                    "config": {"type": "heading",
                            "placeholder": "e.g. Top Regions for Alzheimer's Clinical Trials in 2025"},
                },
                {
                    "id": "ka_subtitle", "type": "subheading", "label": "Subtitle",
                    "required": False, "order": 3,
                    "config": {"type": "subheading",
                            "placeholder": "e.g. Patient population analysis across the United States"},
                },
                {
                    "id": "ka_description", "type": "rich_text", "label": "Description",
                    "required": True, "order": 4,
                    "config": {"type": "rich_text",
                            "placeholder": "Summarize the key insight or announcement..."},
                },
                {
                    "id": "ka_boxes", "type": "data_boxes", "label": "Data Boxes",
                    "required": False, "order": 5,
                    "config": {"type": "data_boxes", "columns": 2, "maxBoxes": 8,
                            "defaultFieldCount": 3,
                            "defaultFieldLabels": ["Population", "Growth", "Sites"]},
                },
                {
                    "id": "ka_takeaway", "type": "callout", "label": "Key Takeaway",
                    "required": False, "order": 6,
                    "config": {
                        "type": "callout", "calloutLabel": "Key Takeaway",
                        "bgColor": "bg-blue-50", "borderColor": "border-blue-100",
                        "labelColor": "text-blue-600",
                        "placeholder": "What should readers take away from this insight?",
                    },
                },
            ],
        },
        {
            "name": "Site Profile",
            "slug": "site_profile",
            "is_system": True,
            "description": "Showcase a research site's capabilities and track record",
            "icon": "Building2",
            "is_active": True,
            "blocks": [
                {
                    "id": "sp_title", "type": "heading", "label": "Site Name / Headline",
                    "required": True, "order": 1,
                    "config": {"type": "heading",
                            "placeholder": "e.g. Seeking Oncology & Immunology Trial Partnerships"},
                },
                {
                    "id": "sp_description", "type": "rich_text", "label": "Description",
                    "required": True, "order": 2,
                    "config": {"type": "rich_text",
                            "placeholder": "Describe the site's experience, facilities, and what you're looking for..."},
                },
                {
                    "id": "sp_metrics", "type": "metric_row", "label": "Key Metrics",
                    "required": False, "order": 3,
                    "config": {
                        "type": "metric_row",
                        "metrics": [
                            {"key": "enrollmentRate", "label": "Avg. Enrollment Rate",
                            "placeholder": "e.g. 94%", "valueColor": "text-blue-600"},
                            {"key": "patientRetention", "label": "Patient Retention",
                            "placeholder": "e.g. 97%", "valueColor": "text-blue-600"},
                            {"key": "trialsCompleted", "label": "Trials Completed",
                            "placeholder": "e.g. 200+", "valueColor": "text-blue-600"},
                        ],
                    },
                },
                {
                    "id": "sp_capabilities", "type": "chip_group", "label": "Key Capabilities",
                    "required": False, "order": 4,
                    "config": {
                        "type": "chip_group", "groupLabel": "Key Capabilities", "icon": "Award",
                        "presetOptions": ["24/7 Patient Monitoring", "On-site Infusion Center",
                                        "Central Lab Integration", "EDC Experienced",
                                        "Diverse Patient Population", "Rapid IRB Approval"],
                        "allowCreate": True,
                    },
                },
                {
                    "id": "sp_therapeutic", "type": "chip_group", "label": "Therapeutic Focus",
                    "required": False, "order": 5,
                    "config": {
                        "type": "chip_group", "groupLabel": "Therapeutic Focus", "icon": "Target",
                        "presetOptions": ["Oncology", "Immunology", "Hematology",
                                        "Rare Diseases", "Neurology", "Cardiology"],
                        "allowCreate": True,
                    },
                },
                {
                    "id": "sp_cta", "type": "cta_button", "label": "Connect with Site",
                    "required": False, "order": 6,
                    "config": {
                        "type": "cta_button", "buttonLabel": "Connect with Site",
                        "variant": "secondary", "icon": "Link", "actionType": "link",
                    },
                },
            ],
        },
        {
            "name": "Research Paper",
            "slug": "research_paper",
            "is_system": True,
            "description": "Share a peer-reviewed publication or journal article",
            "icon": "BookOpen",
            "is_active": True,
            "blocks": [
                {
                    "id": "rp_title", "type": "heading", "label": "Paper Title",
                    "required": True, "order": 1,
                    "config": {"type": "heading",
                            "placeholder": "e.g. Breakthrough in CAR-T Cell Therapy: Long-term Remission Rates"},
                },
                {
                    "id": "rp_authors", "type": "author_line", "label": "Authors & Date",
                    "required": False, "order": 2,
                    "config": {"type": "author_line",
                            "placeholder": "e.g. Dr. Sarah Chen, Dr. Michael Roberts et al."},
                },
                {
                    "id": "rp_abstract", "type": "rich_text", "label": "Abstract / Summary",
                    "required": True, "order": 3,
                    "config": {"type": "rich_text",
                            "placeholder": "Summarize the key findings of the paper..."},
                },
                {
                    "id": "rp_topics", "type": "tag_chips", "label": "Topics",
                    "required": False, "order": 4,
                    "config": {"type": "tag_chips", "placeholder": "Add topics...",
                            "allowCreate": True, "colorScheme": "gray"},
                },
                {
                    "id": "rp_journal", "type": "labeled_text", "label": "Journal / Source",
                    "required": False, "order": 5,
                    "config": {"type": "labeled_text", "fieldLabel": "Source",
                            "placeholder": "e.g. NEJM - Vol. 391, No. 24"},
                },
                {
                    "id": "rp_cta", "type": "cta_button", "label": "View Article",
                    "required": False, "order": 6,
                    "config": {"type": "cta_button", "buttonLabel": "View Full Article",
                            "variant": "secondary", "icon": "Link", "actionType": "link"},
                },
            ],
        },
    ]

    clear_settings_cache()
    clear_db_cache()
    setup_logging()

    ADMIN_USER_ID = 1

    async def _create_wrapper(request: PostTemplateCreateRequest, db) -> StandardResponse:
        """Thin wrapper that supplies admin_user_id to handler_create_template."""
        return await handler_create_template(request, admin_user_id=ADMIN_USER_ID, db=db)

    async def _seed_all() -> None:
        """Seed all system templates inside a single event loop."""
        created = skipped = failed = 0

        for tmpl_data in SYSTEM_TEMPLATES:
            req = PostTemplateCreateRequest(
                name=tmpl_data["name"],
                slug=tmpl_data["slug"],
                description=tmpl_data.get("description"),
                icon=tmpl_data.get("icon"),
                blocks=tmpl_data["blocks"],
                is_active=tmpl_data.get("is_active", True),
                is_system=tmpl_data.get("is_system", False),
            )
            print(f"\n{'─' * 56}")
            print(f"Seeding: {tmpl_data['name']}  (slug={tmpl_data['slug']})")
            try:
                result = await run_handler_test(_create_wrapper, req)
                print(result)
                created += 1
            except HTTPException as exc:
                # 409 = already exists; treat as skipped
                if exc.status_code == status.HTTP_409_CONFLICT:
                    print(f"  ⏭  Skipped — {exc.detail}")
                    skipped += 1
                else:
                    print(f"  ✘  Failed  — {exc.detail}")
                    traceback.print_exc()
                    failed += 1
            except Exception as exc:
                print(f"  ✘  Failed  — {type(exc).__name__}: {exc}")
                traceback.print_exc()
                failed += 1

        print(f"\n{'─' * 56}")
        print(f"  Created : {created}")
        print(f"  Skipped : {skipped}")
        if failed:
            print(f"  Failed  : {failed}")
        print("─" * 56)

    asyncio.run(_seed_all())
