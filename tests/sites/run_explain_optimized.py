"""
EXPLAIN ANALYZE for the new parent_updated sort (MATERIALIZED CTE).
Compares the current window-function query vs the new optimized method.

Run: KITSA_PERF_DATABASE_URL='postgresql://USER:PASSWORD@127.0.0.1:25633/kitsadb' \
     python tests/sites/run_explain_optimized.py
"""
import sys, os, asyncio, re
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '../../_common'))
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '../../src-backend-app'))

import psycopg2
from sqlalchemy import func, select
from sqlalchemy.dialects import postgresql

from common.utils.site_filter_processor import SiteFilterProcessor


def _sql(query) -> str:
    return str(query.compile(
        dialect=postgresql.dialect(),
        compile_kwargs={"literal_binds": True},
    ))


# ── Capture queries from production methods without a real DB ─────────────────

class _FakeResult:
    def all(self): return []
    def scalar(self): return 0

class _MockDB:
    def __init__(self): self.captured = []
    async def execute(self, q):
        self.captured.append(q)
        return _FakeResult()


async def _get_optimized_sql(filters=None, sort_by="parent_updated"):
    db = _MockDB()
    p = SiteFilterProcessor(db)
    await p.query_sites_table_optimized(processed_filters=filters, sort_by=sort_by)
    return _sql(db.captured[0])


async def _get_current_sql(filters=None):
    db = _MockDB()
    p = SiteFilterProcessor(db)
    query = await p.build_base_query(user_id=None, for_saved_sites=False)
    query = await p.apply_filters(query, filters or {})
    query = await p.apply_sorting(query, None, "asc")
    query = query.add_columns(func.count().over().label("_total_count"))
    query = await p.apply_pagination(query, 0, 20)
    return _sql(query)


# ── EXPLAIN runner ────────────────────────────────────────────────────────────

def run_explain(conn, label: str, sql: str, analyze: bool = True) -> str:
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


def extract_timing(plan: str) -> dict:
    t = {}
    for line in plan.splitlines():
        if "Planning Time:" in line:
            t["planning_ms"] = float(line.split(":")[1].strip().split()[0])
        if "Execution Time:" in line:
            t["execution_ms"] = float(line.split(":")[1].strip().split()[0])
        if "Buffers: shared hit=" in line and "buffers" not in t:
            try:
                t["buffers"] = int(line.split("hit=")[1].split()[0].rstrip(","))
            except Exception:
                pass
    return t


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
        print(f"  {label}")
        print(f"{'#'*70}")

        # Current (window-function) query
        cur_sql = await _get_current_sql(filters)
        cur_plan = run_explain(conn, f"[CURRENT]    {label}", cur_sql)
        cur_t = extract_timing(cur_plan)

        # New optimized query (parent_updated sort)
        opt_sql = await _get_optimized_sql(filters)
        opt_plan = run_explain(conn, f"[OPTIMIZED]  {label}", opt_sql)
        opt_t = extract_timing(opt_plan)

        summary.append({
            "scenario":   label,
            "current_ms": cur_t.get("execution_ms", 0),
            "current_buf": cur_t.get("buffers", 0),
            "opt_ms":     opt_t.get("execution_ms", 0),
            "opt_buf":    opt_t.get("buffers", 0),
        })

    print(f"\n\n{'='*70}")
    print("  SUMMARY (parent_updated sort vs current window-function)")
    print('='*70)
    print(f"{'Scenario':<35} {'Current':>10} {'Optimized':>11} {'Speedup':>9} {'Buf(cur)':>10} {'Buf(opt)':>10}")
    print("-"*85)
    for r in summary:
        sp = f"{r['current_ms']/r['opt_ms']:.1f}x" if r['opt_ms'] > 0 else "-"
        print(
            f"{r['scenario']:<35} "
            f"{r['current_ms']:>9.0f}ms "
            f"{r['opt_ms']:>10.0f}ms "
            f"{sp:>9} "
            f"{r['current_buf']:>10,} "
            f"{r['opt_buf']:>10,}"
        )

    conn.close()


if __name__ == "__main__":
    asyncio.run(main())
