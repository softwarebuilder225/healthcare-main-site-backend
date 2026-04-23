"""
Test the MATERIALIZED CTE single-pass approach: filter runs once, count + enrichment
both read from the cached CTE.

Run:
  KITSA_PERF_DATABASE_URL='postgresql://USER:PASSWORD@127.0.0.1:25633/kitsadb' \
  python tests/sites/run_explain_cte_approach.py
"""
import sys, os, asyncio, re
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '../../_common'))
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '../../src-backend-app'))

import psycopg2
from sqlalchemy import and_, func, select, literal_column
from sqlalchemy.dialects import postgresql
from sqlalchemy.sql import text as satext

from common.sqlalchemy_models.sites.enums import MediaType
from common.sqlalchemy_models.sites.metrics import SiteStatistics
from common.sqlalchemy_models.sites.site import (
    KitsaSite, KitsaSiteNameLocation, SiteMedia,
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


async def _skinny_ids_query(filters=None, sort_by="name", sort_dir="asc"):
    """Minimal query: only joins needed for filtering + sorting. NO LIMIT."""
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

    return query


def build_single_pass_cte_sql(skinny_sql: str, page: int = 0, limit: int = 20) -> str:
    """
    Build the MATERIALIZED CTE single-pass query as raw SQL.

    Structure:
      WITH MATERIALIZED filtered AS (<skinny_sql>),   -- filter runs ONCE
      page_ids AS (SELECT ... FROM filtered ORDER BY sort_value LIMIT N OFFSET X),
      user_trial_counts AS (SELECT site_id, COUNT(*) FROM site_data_ctgov_trials
                            WHERE site_id IN (SELECT site_id FROM page_ids) AND ...
                            GROUP BY site_id)
      SELECT <full enrichment>,
             (SELECT COUNT(*) FROM filtered) AS _total_count
      FROM page_ids
      JOIN sites.sites           ON sites.id = page_ids.site_id
      JOIN sites.site_locations  ON site_locations.site_id = sites.id
      LEFT JOIN sites.site_statistics ON ...
      LEFT JOIN sites.site_media      ON ...
      LEFT JOIN user_trial_counts     ON ...
      ORDER BY page_ids.sort_value, sites.id
    """
    offset = page * limit
    return f"""
WITH filtered AS MATERIALIZED (
  {skinny_sql}
),
page_ids AS (
  SELECT site_id, sort_value
  FROM   filtered
  ORDER BY sort_value NULLS LAST, site_id
  LIMIT  {limit} OFFSET {offset}
),
user_trial_counts AS (
  SELECT   sdct.site_id,
           COUNT(sdct.id) AS user_added_trial_count
  FROM     sites.site_data_ctgov_trials sdct
  WHERE    sdct.site_id IN (SELECT site_id FROM page_ids)
    AND    sdct.is_visible = TRUE
    AND    sdct.from_user  = TRUE
  GROUP BY sdct.site_id
)
SELECT
  s.id,
  s.profile_id,
  s.kitsa_id,
  s.is_verified,
  s.is_ehr_connected,
  s.is_parent,
  s.profile_photo_thumbnail_url,
  s.updated_at,
  sl.name,
  sl.address,
  sl.city,
  sl.state,
  sl.zip,
  sl.country,
  sl.latitude,
  sl.longitude,
  ss.recruiting_trials_count,
  ss.unique_sponsors_count,
  ss.unique_conditions_count,
  ss.all_conditions,
  ss.all_sponsors,
  sm.url                                                  AS primary_photo_url,
  COALESCE(utc.user_added_trial_count, 0)                AS user_added_trial_count,
  COALESCE(ss.total_trials_count, 0)
    + COALESCE(utc.user_added_trial_count, 0)            AS total_trials_count,
  (SELECT COUNT(*) FROM filtered)                        AS _total_count
FROM   page_ids
JOIN   sites.sites          s   ON s.id   = page_ids.site_id
JOIN   sites.site_locations sl  ON sl.site_id = s.id
LEFT JOIN sites.site_statistics ss ON ss.site_id = s.id
LEFT JOIN sites.site_media      sm ON sm.site_id  = s.id
                                   AND sm.is_primary  = TRUE
                                   AND sm.media_type  = 'photo'
LEFT JOIN user_trial_counts   utc ON utc.site_id = s.id
ORDER BY page_ids.sort_value NULLS LAST, s.id
"""


def run_explain(conn, label, sql, analyze=True):
    prefix = "EXPLAIN (ANALYZE, BUFFERS, FORMAT TEXT)" if analyze else "EXPLAIN (FORMAT TEXT)"
    cur = conn.cursor()
    safe_sql = re.sub(r"\s+ESCAPE\s+'[^']*'", "", sql)
    cur.execute(f"{prefix}\n{safe_sql}")
    rows = cur.fetchall()
    plan = "\n".join(r[0] for r in rows)
    print(f"\n{'='*70}")
    print(f"  {label}")
    print('='*70)
    lines = plan.splitlines()
    shown = lines[:50] + (["  ..."] if len(lines) > 55 else []) + lines[-5:]
    print("\n".join(shown))
    cur.close()
    return plan


def extract_timing(plan):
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
        ("no filters",                None),
        ("conditions=[breast cancer]", {"conditions": ["breast cancer"]}),
        ("state=CA",                   {"state": "CA"}),
        ("recruit_status=RECRUITING",  {"recruit_status": "RECRUITING"}),
        ("state=CA + recruiting",      {"state": "CA", "is_recruiting_any_trial": True}),
    ]

    summary = []

    for label, filters in scenarios:
        print(f"\n\n{'#'*70}")
        print(f"  SINGLE-PASS CTE: {label}")
        print(f"{'#'*70}")

        skinny_q  = await _skinny_ids_query(filters)
        skinny_sql = _sql(skinny_q)
        cte_sql   = build_single_pass_cte_sql(skinny_sql)

        plan = run_explain(conn, f"[SINGLE-PASS CTE] {label}", cte_sql, analyze=True)
        timing = extract_timing(plan)

        summary.append({"scenario": label, "single_pass_ms": timing.get("execution_ms", 0)})

    # Known current-query times from previous run
    known_current = {
        "no filters": 7111,
        "conditions=[breast cancer]": 1407,
        "state=CA": 2,
        "recruit_status=RECRUITING": 4417,
        "state=CA + recruiting": None,
    }
    known_two_pass = {
        "no filters": 820,
        "conditions=[breast cancer]": 2341,
        "state=CA": 0.3,
        "recruit_status=RECRUITING": 5807,
        "state=CA + recruiting": None,
    }

    print(f"\n\n{'='*70}")
    print("  COMPARISON SUMMARY (all times in ms)")
    print('='*70)
    print(f"{'Scenario':<35} {'Current':>10} {'Two-Pass':>10} {'Single-CTE':>12} {'vs Current':>12}")
    print("-"*80)
    for r in summary:
        cur = known_current.get(r["scenario"])
        tp  = known_two_pass.get(r["scenario"])
        sp  = r["single_pass_ms"]
        cur_s  = f"{cur:.0f}ms" if cur else "n/a"
        tp_s   = f"{tp:.0f}ms"  if tp  else "n/a"
        sp_s   = f"{sp:.0f}ms"
        ratio  = f"{cur/sp:.1f}x faster" if cur and sp > 0 else "-"
        print(f"{r['scenario']:<35} {cur_s:>10} {tp_s:>10} {sp_s:>12} {ratio:>12}")

    conn.close()


if __name__ == "__main__":
    asyncio.run(main())
