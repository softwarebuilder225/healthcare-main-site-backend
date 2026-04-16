"""
One-time script: seed system post templates into the database.

Usage (from repo root):
    python src-backend-app/kitsa_admin/post_templates/seed_post_templates.py
"""
import asyncio
import os
import traceback

os.environ.setdefault("RUN_LOCAL", "true")
os.environ.setdefault("STAGE", "dev")
os.environ.setdefault("TYPE", "website")

from fastapi import HTTPException, status  # noqa: E402 — after env setup

from common.utils.config_settings import clear_settings_cache  # noqa: E402
from common.db.session import clear_db_cache  # noqa: E402
from common.utils.utils_logging import setup_logging  # noqa: E402
from common.utils.utils_test import run_handler_test  # noqa: E402
from common.models.api_models import StandardResponse  # noqa: E402

from sqlalchemy import select  # noqa: E402

from common.sqlalchemy_models.social.social_media import PostTemplate  # noqa: E402
from kitsa_admin.post_templates.handler_admin_post_templates import (  # noqa: E402
    PostTemplateCreateRequest,
    handler_create_template,
)

ADMIN_USER_ID = 1

SYSTEM_TEMPLATES = [
    # ── Trial Announcement ───────────────────────────────────────────────────
    {
        "template_uq_id": "tmpl-trial-announcement",
        "name": "Trial Announcement",
        "description": "Announce a clinical trial with key study details",
        "icon": "FlaskConical",
        "blocks": [
            {
                "id": "ta_tags", "type": "tag_chips", "label": "Tags",
                "required": False, "order": 1,
                "config": {
                    "type": "tag_chips",
                    "placeholder": "Select or type a tag...",
                    "allowCreate": True,
                    "colorScheme": "gray",
                },
            },
            {
                "id": "ta_title", "type": "heading", "label": "Study Title",
                "required": True, "order": 2,
                "config": {
                    "type": "heading",
                    "placeholder": "e.g. Phase III Study of Novel JAK Inhibitor in Rheumatoid Arthritis",
                },
            },
            {
                "id": "ta_indication", "type": "labeled_text", "label": "Indication",
                "required": True, "order": 3,
                "config": {
                    "type": "labeled_text",
                    "fieldLabel": "Indication",
                    "placeholder": "e.g. Rheumatoid Arthritis",
                },
            },
            {
                "id": "ta_description", "type": "rich_text", "label": "Description",
                "required": True, "order": 4,
                "config": {
                    "type": "rich_text",
                    "placeholder": "Describe the trial, what you're seeking, eligibility criteria...",
                },
            },
            {
                "id": "ta_stats", "type": "stat_grid", "label": "Trial Details",
                "required": False, "order": 5,
                "config": {
                    "type": "stat_grid",
                    "columns": 2,
                    "stats": [
                        {
                            "key": "targetEnrollment", "label": "Target Enrollment",
                            "icon": "Users", "iconColor": "text-blue-500",
                            "placeholder": "e.g. 650",
                        },
                        {
                            "key": "startDate", "label": "Expected Start",
                            "icon": "Calendar", "iconColor": "text-blue-500",
                            "placeholder": "e.g. Q1 2025",
                        },
                        {
                            "key": "studyDuration", "label": "Study Duration",
                            "icon": "Clock", "iconColor": "text-blue-500",
                            "placeholder": "e.g. 36 months",
                        },
                        {
                            "key": "siteCompensation", "label": "Site Compensation",
                            "icon": "DollarSign", "iconColor": "text-green-500",
                            "valueColor": "text-green-600",
                            "placeholder": "e.g. $12,500 per patient",
                        },
                    ],
                },
            },
            {
                "id": "ta_regions", "type": "chip_group", "label": "Target Regions",
                "required": False, "order": 6,
                "config": {
                    "type": "chip_group",
                    "groupLabel": "Target Regions",
                    "icon": "MapPin",
                    "presetOptions": [
                        {"label": "North America"},
                        {"label": "Western Europe"},
                        {"label": "Asia Pacific"},
                        {"label": "Latin America"},
                        {"label": "Middle East & Africa"},
                    ],
                    "allowCreate": True,
                },
            },
        ],
    },

    # ── KITSA Insights ───────────────────────────────────────────────────────
    {
        "template_uq_id": "tmpl-kitsa-insights",
        "name": "KITSA Insights",
        "description": "Share market intelligence and data-driven insights",
        "icon": "Megaphone",
        "blocks": [
            {
                "id": "ka_category", "type": "tag_chips", "label": "Category",
                "required": False, "order": 1,
                "config": {
                    "type": "tag_chips",
                    "placeholder": "Select or type a category...",
                    "allowCreate": True,
                    "maxTags": 1,
                    "colorScheme": "gray",
                },
            },
            {
                "id": "ka_title", "type": "heading", "label": "Title",
                "required": True, "order": 2,
                "config": {
                    "type": "heading",
                    "placeholder": "e.g. Top Regions for Alzheimer's Clinical Trials in 2025",
                },
            },
            {
                "id": "ka_subtitle", "type": "subheading", "label": "Subtitle",
                "required": False, "order": 3,
                "config": {
                    "type": "subheading",
                    "placeholder": "e.g. Patient population analysis across the United States",
                },
            },
            {
                "id": "ka_description", "type": "rich_text", "label": "Description",
                "required": True, "order": 4,
                "config": {
                    "type": "rich_text",
                    "placeholder": "Summarize the key insight or announcement...",
                },
            },
            {
                "id": "ka_boxes", "type": "data_boxes", "label": "Data Boxes",
                "required": False, "order": 5,
                "config": {
                    "type": "data_boxes",
                    "columns": 2,
                    "maxBoxes": 8,
                    "defaultFieldCount": 3,
                    "defaultFieldLabels": [
                        {"label": "Population", "icon": "Users", "color": "blue"},
                        {"label": "Growth", "icon": "TrendingUp", "color": "green"},
                        {"label": "Sites", "icon": "Building2", "color": "orange"},
                    ],
                    "boxIcon": "BarChart2",
                    "boxIconColor": "blue",
                    "bgColor": "blue",
                },
            },
            {
                "id": "ka_takeaway", "type": "callout", "label": "Key Takeaway",
                "required": False, "order": 6,
                "config": {
                    "type": "callout",
                    "calloutLabel": "Key Takeaway",
                    "bgColor": "bg-blue-50",
                    "borderColor": "border-blue-100",
                    "labelColor": "text-blue-600",
                    "placeholder": "What should readers take away from this insight?",
                },
            },
        ],
    },

    # ── Site Profile ─────────────────────────────────────────────────────────
    {
        "template_uq_id": "tmpl-site-profile",
        "name": "Site Profile",
        "description": "Showcase a research site's capabilities and track record",
        "icon": "Building2",
        "blocks": [
            {
                "id": "sp_title", "type": "heading", "label": "Site Name / Headline",
                "required": True, "order": 1,
                "config": {
                    "type": "heading",
                    "placeholder": "e.g. Seeking Oncology & Immunology Trial Partnerships",
                },
            },
            {
                "id": "sp_description", "type": "rich_text", "label": "Description",
                "required": True, "order": 2,
                "config": {
                    "type": "rich_text",
                    "placeholder": "Describe the site's experience, facilities, and what you're looking for...",
                },
            },
            {
                "id": "sp_metrics", "type": "metric_row", "label": "Key Metrics",
                "required": False, "order": 3,
                "config": {
                    "type": "metric_row",
                    "metrics": [
                        {
                            "key": "enrollmentRate", "label": "Avg. Enrollment Rate",
                            "placeholder": "e.g. 94%", "valueColor": "text-blue-600",
                        },
                        {
                            "key": "patientRetention", "label": "Patient Retention",
                            "placeholder": "e.g. 97%", "valueColor": "text-blue-600",
                        },
                        {
                            "key": "trialsCompleted", "label": "Trials Completed",
                            "placeholder": "e.g. 200+", "valueColor": "text-blue-600",
                        },
                    ],
                },
            },
            {
                "id": "sp_capabilities", "type": "chip_group", "label": "Key Capabilities",
                "required": False, "order": 4,
                "config": {
                    "type": "chip_group",
                    "groupLabel": "Key Capabilities",
                    "icon": "Award",
                    "presetOptions": [
                        {"label": "24/7 Patient Monitoring"},
                        {"label": "On-site Infusion Center"},
                        {"label": "Central Lab Integration"},
                        {"label": "EDC Experienced"},
                        {"label": "Diverse Patient Population"},
                        {"label": "Rapid IRB Approval"},
                    ],
                    "allowCreate": True,
                },
            },
            {
                "id": "sp_therapeutic", "type": "chip_group", "label": "Therapeutic Focus",
                "required": False, "order": 5,
                "config": {
                    "type": "chip_group",
                    "groupLabel": "Therapeutic Focus",
                    "icon": "Target",
                    "presetOptions": [
                        {"label": "Oncology"},
                        {"label": "Immunology"},
                        {"label": "Hematology"},
                        {"label": "Rare Diseases"},
                        {"label": "Neurology"},
                        {"label": "Cardiology"},
                    ],
                    "allowCreate": True,
                },
            },
            {
                "id": "sp_cta", "type": "cta_button", "label": "Connect with Site",
                "required": False, "order": 6,
                "config": {
                    "type": "cta_button",
                    "buttonLabel": "Connect with Site",
                    "variant": "secondary",
                    "icon": "Link",
                    "actionType": "link",
                },
            },
        ],
    },

    # ── Research Paper ───────────────────────────────────────────────────────
    {
        "template_uq_id": "tmpl-research-paper",
        "name": "Research Paper",
        "description": "Share a peer-reviewed publication or journal article",
        "icon": "BookOpen",
        "blocks": [
            {
                "id": "rp_title", "type": "heading", "label": "Paper Title",
                "required": True, "order": 1,
                "config": {
                    "type": "heading",
                    "placeholder": "e.g. Breakthrough in CAR-T Cell Therapy: Long-term Remission Rates",
                },
            },
            {
                "id": "rp_authors", "type": "author_line", "label": "Authors & Date",
                "required": False, "order": 2,
                "config": {
                    "type": "author_line",
                    "placeholder": "e.g. Dr. Sarah Chen, Dr. Michael Roberts et al.",
                },
            },
            {
                "id": "rp_abstract", "type": "rich_text", "label": "Abstract / Summary",
                "required": True, "order": 3,
                "config": {
                    "type": "rich_text",
                    "placeholder": "Summarize the key findings of the paper...",
                },
            },
            {
                "id": "rp_topics", "type": "tag_chips", "label": "Topics",
                "required": False, "order": 4,
                "config": {
                    "type": "tag_chips",
                    "placeholder": "Add topics...",
                    "allowCreate": True,
                    "colorScheme": "gray",
                },
            },
            {
                "id": "rp_journal", "type": "labeled_text", "label": "Journal / Source",
                "required": False, "order": 5,
                "config": {
                    "type": "labeled_text",
                    "fieldLabel": "Source",
                    "placeholder": "e.g. NEJM - Vol. 391, No. 24",
                },
            },
            {
                "id": "rp_cta", "type": "cta_button", "label": "View Article",
                "required": False, "order": 6,
                "config": {
                    "type": "cta_button",
                    "buttonLabel": "View Full Article",
                    "variant": "secondary",
                    "icon": "Link",
                    "actionType": "link",
                },
            },
        ],
    },
]


async def _template_exists(template_uq_id: str, db) -> bool:
    result = await db.execute(
        select(PostTemplate).where(PostTemplate.template_uq_id == template_uq_id)
    )
    return result.scalars().first() is not None


async def _seed_all() -> None:
    created = skipped = failed = 0

    async def _create_wrapper(request: PostTemplateCreateRequest, db) -> StandardResponse:
        if await _template_exists(request.template_uq_id, db):
            return None  # signal: already exists
        return await handler_create_template(request, admin_user_id=ADMIN_USER_ID, db=db)

    for tmpl_data in SYSTEM_TEMPLATES:
        req = PostTemplateCreateRequest(
            name=tmpl_data["name"],
            description=tmpl_data.get("description"),
            icon=tmpl_data.get("icon"),
            blocks=tmpl_data["blocks"],
            is_public=True,
        )
        req.template_uq_id = tmpl_data["template_uq_id"]  # inject stable ID
        print(f"\n{'─' * 56}")
        print(f"Seeding: {tmpl_data['name']} ({tmpl_data['template_uq_id']})")
        try:
            result = await run_handler_test(_create_wrapper, req)
            if result is None:
                print("  ↷  Already exists — skipped")
                skipped += 1
            else:
                print(result)
                created += 1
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


if __name__ == "__main__":
    clear_settings_cache()
    clear_db_cache()
    setup_logging()
    asyncio.run(_seed_all())
