"""
Standalone EXPLAIN ANALYZE comparison: current vs proposed site list query.
Run directly:
  KITSA_PERF_DATABASE_URL='postgresql://USER:PASSWORD@127.0.0.1:25633/kitsadb' \
  python tests/sites/run_explain_analysis.py
"""
import sys
import os
import asyncio
import textwrap

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '../../_common'))
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '../../src-backend-app'))

import psycopg2
from sqlalchemy import and_, func, select
from sqlalchemy.dialects import postgresql

from common.sqlalchemy_models.sites.enums import MediaType
from common.sqlalchemy_models.sites.metrics import SiteStatistics
from common.sqlalchemy_models.sites.site import (
    KitsaSite, KitsaSiteNameLocation, OrganizationSiteAssociation, SiteMedia,
)
from common.sqlalchemy_models.sites.site_data import SiteDataCtGovTrials
from common.utils.site_filter_processor import SiteFilterProcessor


class _NoDb:
    pass


def _sql(query) -> str:
    return str(query.compile(
        dialect=postgresql.dialect(),
        compile_kwargs={"literal_binds": True},
    ))


# ── Current query ─────────────────────────────────────────────────────────────

async def _current_query(filters=None, page=0, limit=20, sort_by="name", sort_dir="asc"):
    processor = SiteFilterProcessor(_NoDb())
    query = await processor.build_base_query(user_id=None, for_saved_sites=False)
    if filters:
        query = await processor.apply_filters(query, filters)
    query = await processor.apply_sorting(query, sort_by, sort_dir)
    query = query.add_columns(func.count().over().label("_total_count"))
    query = await processor.apply_pagination(query, page, limit)
    return query


# ── Proposed queries ──────────────────────────────────────────────────────────

async def _skinny_ids_query(filters=None, sort_by="name", sort_dir="asc"):
    """Minimal query: only joins needed for filtering + sorting."""
    processor = SiteFilterProcessor(_NoDb())

    sort_fields = {
        "name": KitsaSiteNameLocation.name,
        "city": KitsaSiteNameLocation.city,
        "state": KitsaSiteNameLocation.state,
        "zip": KitsaSiteNameLocation.zip,
        "country": KitsaSiteNameLocation.country,
        "recruiting_trials_count": SiteStatistics.recruiting_trials_count,
        "total_trials_count": SiteStatistics.total_trials_count,
        "unique_sponsors_count": SiteStatistics.unique_sponsors_count,
        "unique_conditions_count": SiteStatistics.unique_conditions_count,
        "is_parent": KitsaSite.is_parent,
        "updated_at": KitsaSite.updated_at,
    }
    sort_field = sort_fields.get(sort_by, KitsaSiteNameLocation.name)
    sort_expr = sort_field.desc() if sort_dir.lower() == "desc" else sort_field.asc()

    query = (
        select(KitsaSite.id.label("site_id"), sort_field.label("sort_value"))
        .select_from(KitsaSite)
        .join(KitsaSiteNameLocation, KitsaSite.id == KitsaSiteNameLocation.site_id)
    )

    needs_stats = (
        (filters and filters.get("is_recruiting_any_trial"))
        or sort_by in {"recruiting_trials_count", "total_trials_count",
                       "unique_sponsors_count", "unique_conditions_count"}
    )
    if needs_stats:
        query = query.join(SiteStatistics, KitsaSite.id == SiteStatistics.site_id)

    if filters:
        query = await processor.apply_filters(query, filters)

    return query.order_by(sort_expr, KitsaSite.id.asc())


async def _proposed_count_query(filters=None, sort_by="name", sort_dir="asc"):
    skinny = await _skinny_ids_query(filters, sort_by, sort_dir)
    return select(func.count()).select_from(skinny.order_by(None).subquery("f"))


async def _proposed_page_query(filters=None, page=0, limit=20, sort_by="name", sort_dir="asc",
                                include_org_association=False):
    skinny = await _skinny_ids_query(filters, sort_by, sort_dir)
    page_cte = skinny.limit(limit).offset(page * limit).cte("page_sites")

    # Single GROUP BY for user-added trials — only for the page rows
    user_trial_counts = (
        select(
            SiteDataCtGovTrials.site_id,
            func.count(SiteDataCtGovTrials.id).label("user_added_trial_count"),
        )
        .where(and_(
            SiteDataCtGovTrials.site_id.in_(select(page_cte.c.site_id)),
            SiteDataCtGovTrials.is_visible == True,
            SiteDataCtGovTrials.from_user == True,
        ))
        .group_by(SiteDataCtGovTrials.site_id)
        .cte("user_trial_counts")
    )

    fields = [
        KitsaSite.id,
        KitsaSite.profile_id,
        KitsaSite.kitsa_id,
        KitsaSite.is_verified,
        KitsaSite.is_ehr_connected,
        KitsaSite.is_parent,
        KitsaSite.profile_photo_thumbnail_url,
        KitsaSite.updated_at,
        KitsaSiteNameLocation.name,
        KitsaSiteNameLocation.address,
        KitsaSiteNameLocation.city,
        KitsaSiteNameLocation.state,
        KitsaSiteNameLocation.zip,
        KitsaSiteNameLocation.country,
        KitsaSiteNameLocation.latitude,
        KitsaSiteNameLocation.longitude,
        SiteStatistics.recruiting_trials_count,
        SiteStatistics.unique_sponsors_count,
        SiteStatistics.unique_conditions_count,
        SiteStatistics.all_conditions,
        SiteStatistics.all_sponsors,
        SiteMedia.url.label("primary_photo_url"),
        func.coalesce(user_trial_counts.c.user_added_trial_count, 0).label("user_added_trial_count"),
        (func.coalesce(SiteStatistics.total_trials_count, 0)
         + func.coalesce(user_trial_counts.c.user_added_trial_count, 0)).label("total_trials_count"),
    ]

    if include_org_association and filters and filters.get("org_id"):
        fields.extend([
            OrganizationSiteAssociation.tags.label("org_tags"),
            OrganizationSiteAssociation.notes.label("org_notes"),
            OrganizationSiteAssociation.is_public.label("org_site_association_public"),
        ])

    query = (
        select(*fields)
        .select_from(page_cte)
        .join(KitsaSite, KitsaSite.id == page_cte.c.site_id)
        .join(KitsaSiteNameLocation, KitsaSite.id == KitsaSiteNameLocation.site_id)
        .outerjoin(SiteStatistics, KitsaSite.id == SiteStatistics.site_id)
        .outerjoin(SiteMedia, and_(
            SiteMedia.site_id == KitsaSite.id,
            SiteMedia.is_primary == True,
            SiteMedia.media_type == MediaType.PHOTO,
        ))
        .outerjoin(user_trial_counts, user_trial_counts.c.site_id == KitsaSite.id)
        .order_by(page_cte.c.sort_value, KitsaSite.id.asc())
    )

    if include_org_association and filters and filters.get("org_id"):
        query = query.join(
            OrganizationSiteAssociation,
            and_(
                OrganizationSiteAssociation.site_id == KitsaSite.id,
                OrganizationSiteAssociation.org_id == filters["org_id"],
            ),
        )

    return query


# ── EXPLAIN runner ────────────────────────────────────────────────────────────

def run_explain(conn, label: str, sql: str, analyze: bool = True):
    prefix = "EXPLAIN (ANALYZE, BUFFERS, FORMAT TEXT)" if analyze else "EXPLAIN (FORMAT TEXT)"
    cur = conn.cursor()
    # Strip ESCAPE '...' clauses — they only guard against user wildcard injection;
    # removing them doesn't change the query plan or timing.
    import re
    safe_sql = re.sub(r"\s+ESCAPE\s+'[^']*'", "", sql)
    cur.execute(f"{prefix}\n{safe_sql}")
    rows = cur.fetchall()
    plan = "\n".join(r[0] for r in rows)
    print(f"\n{'='*70}")
    print(f"  {label}")
    print('='*70)
    # Print just the top part of the plan (planning + execution time is at the end)
    lines = plan.splitlines()
    # Print first 40 lines (structure) + last 5 (timing)
    shown = lines[:40] + (["  ..."] if len(lines) > 45 else []) + lines[-5:] if len(lines) > 45 else lines
    print("\n".join(shown))
    cur.close()
    return plan


def extract_timing(plan: str):
    """Extract planning and execution time from EXPLAIN ANALYZE output."""
    timing = {}
    for line in plan.splitlines():
        if "Planning Time:" in line:
            timing["planning_ms"] = float(line.split(":")[1].strip().split()[0])
        if "Execution Time:" in line:
            timing["execution_ms"] = float(line.split(":")[1].strip().split()[0])
    return timing


async def main():
    DB_URL = os.environ["KITSA_PERF_DATABASE_URL"]
    conn = psycopg2.connect(DB_URL)
    conn.set_session(readonly=True, autocommit=True)

    scenarios = [
        ("no filters",               None),
        ("conditions=[breast cancer]", {"conditions": ["breast cancer"]}),
        ("state=CA",                  {"state": "CA"}),
        ("recruit_status=RECRUITING", {"recruit_status": "RECRUITING"}),
    ]

    summary = []

    for label, filters in scenarios:
        print(f"\n\n{'#'*70}")
        print(f"  SCENARIO: {label}")
        print(f"{'#'*70}")

        # ── Current single query ──
        cur_sql  = _sql(await _current_query(filters))
        cur_plan = run_explain(conn, f"[CURRENT]  {label}", cur_sql, analyze=True)
        cur_timing = extract_timing(cur_plan)

        # ── Proposed: count query ──
        cnt_sql  = _sql(await _proposed_count_query(filters))
        cnt_plan = run_explain(conn, f"[PROPOSED count]  {label}", cnt_sql, analyze=True)
        cnt_timing = extract_timing(cnt_plan)

        # ── Proposed: page detail query ──
        pag_sql  = _sql(await _proposed_page_query(filters))
        pag_plan = run_explain(conn, f"[PROPOSED page]   {label}", pag_sql, analyze=True)
        pag_timing = extract_timing(pag_plan)

        proposed_total = cnt_timing.get("execution_ms", 0) + pag_timing.get("execution_ms", 0)
        current_total  = cur_timing.get("execution_ms", 0)

        summary.append({
            "scenario": label,
            "current_ms": current_total,
            "proposed_count_ms": cnt_timing.get("execution_ms", 0),
            "proposed_page_ms": pag_timing.get("execution_ms", 0),
            "proposed_total_ms": proposed_total,
            "speedup": current_total / proposed_total if proposed_total > 0 else float("inf"),
        })

    print(f"\n\n{'='*70}")
    print("  SUMMARY")
    print('='*70)
    print(f"{'Scenario':<35} {'Current':>10} {'Prop.Count':>12} {'Prop.Page':>11} {'Prop.Total':>12} {'Speedup':>9}")
    print("-"*90)
    for r in summary:
        print(f"{r['scenario']:<35} {r['current_ms']:>9.0f}ms {r['proposed_count_ms']:>10.0f}ms "
              f"{r['proposed_page_ms']:>10.0f}ms {r['proposed_total_ms']:>10.0f}ms {r['speedup']:>8.1f}x")

    conn.close()


if __name__ == "__main__":
    asyncio.run(main())
