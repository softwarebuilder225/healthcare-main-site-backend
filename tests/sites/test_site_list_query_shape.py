import os

import pytest
from sqlalchemy import and_, func, select, true
from sqlalchemy.dialects import postgresql
from sqlalchemy.ext.asyncio import create_async_engine

from common.sqlalchemy_models.sites.enums import MediaType
from common.sqlalchemy_models.sites.metrics import SiteStatistics
from common.sqlalchemy_models.sites.site import (
    KitsaSite,
    KitsaSiteNameLocation,
    OrganizationSiteAssociation,
    SiteMedia,
)
from common.sqlalchemy_models.sites.site_data import SiteDataCtGovTrials
from common.utils.site_filter_processor import SiteFilterProcessor


class _NoDb:
    pass


def _sql(query) -> str:
    return str(
        query.compile(
            dialect=postgresql.dialect(),
            compile_kwargs={"literal_binds": True},
        )
    )


async def _current_site_list_query(
    filters=None,
    *,
    include_org_association=False,
    page=0,
    limit=20,
    sort_by="name",
    sort_dir="asc",
):
    """Build the same query shape handler_site_list.py runs on a cache miss."""
    processor = SiteFilterProcessor(_NoDb())
    query = await processor.build_base_query(user_id=None, for_saved_sites=False)

    if include_org_association and filters and filters.get("org_id"):
        query = query.add_columns(
            OrganizationSiteAssociation.tags.label("org_tags"),
            OrganizationSiteAssociation.notes.label("org_notes"),
            OrganizationSiteAssociation.is_public.label("org_site_association_public"),
        )

    query = await processor.apply_filters(query, filters or {})
    query = await processor.apply_sorting(query, sort_by, sort_dir)
    query = query.add_columns(func.count().over().label("_total_count"))
    query = await processor.apply_pagination(query, page, limit)
    return query


async def _filtered_site_ids_query(filters=None, *, sort_by="name", sort_dir="asc"):
    """Skinny rowset: only joins tables required for filtering and sorting."""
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

    needs_statistics = bool(filters and filters.get("is_recruiting_any_trial")) or sort_by in {
        "recruiting_trials_count",
        "total_trials_count",
        "unique_sponsors_count",
        "unique_conditions_count",
    }
    if needs_statistics:
        query = query.join(SiteStatistics, KitsaSite.id == SiteStatistics.site_id)

    query = await processor.apply_filters(query, filters or {})
    return query.order_by(sort_expr, KitsaSite.id.asc())


async def _proposed_count_query(filters=None, *, sort_by="name", sort_dir="asc"):
    filtered = await _filtered_site_ids_query(filters, sort_by=sort_by, sort_dir=sort_dir)
    return select(func.count()).select_from(filtered.order_by(None).subquery("filtered_site_ids"))


async def _proposed_page_details_query(
    filters=None,
    *,
    include_org_association=False,
    page=0,
    limit=20,
    sort_by="name",
    sort_dir="asc",
):
    filtered = await _filtered_site_ids_query(filters, sort_by=sort_by, sort_dir=sort_dir)
    page_sites = (
        filtered.limit(limit)
        .offset(page * limit)
        .cte("page_sites")
    )

    user_trial_counts = (
        select(
            SiteDataCtGovTrials.site_id,
            func.count(SiteDataCtGovTrials.id).label("user_added_trial_count"),
        )
        .where(
            and_(
                SiteDataCtGovTrials.site_id.in_(select(page_sites.c.site_id)),
                SiteDataCtGovTrials.is_visible == True,
                SiteDataCtGovTrials.from_user == True,
            )
        )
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
        KitsaSiteNameLocation.id.label("location_id"),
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
        SiteStatistics.total_trials_count.label("ctgov_trials_count"),
        SiteStatistics.all_conditions,
        SiteStatistics.all_sponsors,
        SiteMedia.url.label("primary_photo_url"),
        func.coalesce(user_trial_counts.c.user_added_trial_count, 0).label("user_added_trial_count"),
        (
            func.coalesce(SiteStatistics.total_trials_count, 0)
            + func.coalesce(user_trial_counts.c.user_added_trial_count, 0)
        ).label("total_trials_count"),
    ]

    if include_org_association and filters and filters.get("org_id"):
        fields.extend(
            [
                OrganizationSiteAssociation.tags.label("org_tags"),
                OrganizationSiteAssociation.notes.label("org_notes"),
                OrganizationSiteAssociation.is_public.label("org_site_association_public"),
            ]
        )

    query = (
        select(*fields)
        .select_from(page_sites)
        .join(KitsaSite, KitsaSite.id == page_sites.c.site_id)
        .join(KitsaSiteNameLocation, KitsaSite.id == KitsaSiteNameLocation.site_id)
        .outerjoin(SiteStatistics, KitsaSite.id == SiteStatistics.site_id)
        .outerjoin(
            SiteMedia,
            and_(
                SiteMedia.site_id == KitsaSite.id,
                SiteMedia.is_primary == True,
                SiteMedia.media_type == MediaType.PHOTO,
            ),
        )
        .outerjoin(user_trial_counts, user_trial_counts.c.site_id == KitsaSite.id)
        .order_by(page_sites.c.sort_value, KitsaSite.id.asc())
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


async def _proposed_onepass_skinny_cte_query(
    filters=None,
    *,
    include_org_association=False,
    page=0,
    limit=20,
    sort_by="name",
    sort_dir="asc",
):
    """Compute filtered IDs once, count/page that skinny set, then enrich the page."""
    filtered = await _filtered_site_ids_query(filters, sort_by=sort_by, sort_dir=sort_dir)
    filtered_sites = filtered.order_by(None).cte("filtered_site_ids").prefix_with("MATERIALIZED")

    total_count = (
        select(func.count().label("_total_count"))
        .select_from(filtered_sites)
        .cte("total_count")
    )
    page_sites = (
        select(filtered_sites.c.site_id, filtered_sites.c.sort_value)
        .select_from(filtered_sites)
        .order_by(filtered_sites.c.sort_value.asc(), filtered_sites.c.site_id.asc())
        .limit(limit)
        .offset(page * limit)
        .cte("page_sites")
    )
    user_trial_counts = (
        select(
            SiteDataCtGovTrials.site_id,
            func.count(SiteDataCtGovTrials.id).label("user_added_trial_count"),
        )
        .where(
            and_(
                SiteDataCtGovTrials.site_id.in_(select(page_sites.c.site_id)),
                SiteDataCtGovTrials.is_visible == True,
                SiteDataCtGovTrials.from_user == True,
            )
        )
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
        KitsaSiteNameLocation.id.label("location_id"),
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
        SiteStatistics.total_trials_count.label("ctgov_trials_count"),
        SiteStatistics.all_conditions,
        SiteStatistics.all_sponsors,
        SiteMedia.url.label("primary_photo_url"),
        func.coalesce(user_trial_counts.c.user_added_trial_count, 0).label("user_added_trial_count"),
        (
            func.coalesce(SiteStatistics.total_trials_count, 0)
            + func.coalesce(user_trial_counts.c.user_added_trial_count, 0)
        ).label("total_trials_count"),
        total_count.c._total_count,
    ]

    if include_org_association and filters and filters.get("org_id"):
        fields.extend(
            [
                OrganizationSiteAssociation.tags.label("org_tags"),
                OrganizationSiteAssociation.notes.label("org_notes"),
                OrganizationSiteAssociation.is_public.label("org_site_association_public"),
            ]
        )

    query = (
        select(*fields)
        .select_from(page_sites)
        .join(total_count, true())
        .join(KitsaSite, KitsaSite.id == page_sites.c.site_id)
        .join(KitsaSiteNameLocation, KitsaSite.id == KitsaSiteNameLocation.site_id)
        .outerjoin(SiteStatistics, KitsaSite.id == SiteStatistics.site_id)
        .outerjoin(
            SiteMedia,
            and_(
                SiteMedia.site_id == KitsaSite.id,
                SiteMedia.is_primary == True,
                SiteMedia.media_type == MediaType.PHOTO,
            ),
        )
        .outerjoin(user_trial_counts, user_trial_counts.c.site_id == KitsaSite.id)
        .order_by(page_sites.c.sort_value.asc(), KitsaSite.id.asc())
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


@pytest.mark.asyncio
async def test_current_site_list_query_matches_handler_cache_miss_shape():
    sql = _sql(await _current_site_list_query())

    assert "count(*) OVER () AS _total_count" in sql
    assert "LEFT OUTER JOIN sites.site_statistics" in sql
    assert "LEFT OUTER JOIN sites.site_media" in sql
    assert "FROM sites.site_data_ctgov_trials" in sql
    assert sql.count("FROM sites.site_data_ctgov_trials") == 2
    assert "ORDER BY sites.site_locations.name" in sql
    assert "LIMIT 20 OFFSET 0" in sql


@pytest.mark.asyncio
async def test_proposed_default_queries_count_skinny_then_enrich_page_only():
    count_sql = _sql(await _proposed_count_query())
    details_sql = _sql(await _proposed_page_details_query())

    assert "count(*) OVER" not in count_sql
    assert "sites.site_media" not in count_sql
    assert "sites.site_data_ctgov_trials" not in count_sql
    assert "sites.site_statistics" not in count_sql
    assert "JOIN sites.site_locations" in count_sql

    assert "count(*) OVER" not in details_sql
    assert "WITH page_sites AS" in details_sql
    assert "LIMIT 20 OFFSET 0" in details_sql
    assert details_sql.find("LIMIT 20 OFFSET 0") < details_sql.find("LEFT OUTER JOIN sites.site_media")
    assert "user_trial_counts AS" in details_sql
    assert details_sql.count("FROM sites.site_data_ctgov_trials") == 1


@pytest.mark.asyncio
async def test_proposed_org_queries_push_org_filter_into_skinny_rowset():
    filters = {"org_id": 123}
    count_sql = _sql(await _proposed_count_query(filters))
    details_sql = _sql(
        await _proposed_page_details_query(filters, include_org_association=True)
    )

    assert "JOIN sites.organization_site_association" in count_sql
    assert "sites.organization_site_association.org_id = 123" in count_sql
    assert "sites.site_media" not in count_sql
    assert "count(*) OVER" not in count_sql

    assert "WITH page_sites AS" in details_sql
    assert "org_tags" in details_sql
    assert details_sql.find("LIMIT 20 OFFSET 0") < details_sql.find("LEFT OUTER JOIN sites.site_media")


@pytest.mark.asyncio
async def test_proposed_onepass_skinny_cte_counts_and_enriches_without_wide_window():
    sql = _sql(await _proposed_onepass_skinny_cte_query({"conditions": ["breast cancer"]}))

    assert "count(*) OVER" not in sql
    assert "filtered_site_ids AS MATERIALIZED" in sql
    assert "total_count AS" in sql
    assert "page_sites AS" in sql
    assert "user_trial_counts AS" in sql
    assert sql.find("LIMIT 20 OFFSET 0") < sql.find("LEFT OUTER JOIN sites.site_media")
    assert sql.count("FROM sites.site_data_ctgov_trials") == 1


@pytest.mark.asyncio
async def test_query_sites_table_optimized_sql_shape():
    """Production SiteFilterProcessor.query_sites_table_optimized generates the single-pass MATERIALIZED CTE shape."""
    captured = []

    class _FakeResult:
        def all(self):
            return []

        def scalar(self):
            return 0

    class _MockDB:
        async def execute(self, query):
            captured.append(query)
            return _FakeResult()

    processor = SiteFilterProcessor(_MockDB())
    await processor.query_sites_table_optimized(
        processed_filters={"conditions": ["breast cancer"]},
    )

    assert captured, "No queries were executed"
    sql = _sql(captured[0])

    assert "count(*) OVER" not in sql
    assert "filtered_site_ids AS MATERIALIZED" in sql
    assert "page_sites AS" in sql
    assert "user_trial_counts AS" in sql
    assert sql.count("FROM sites.site_data_ctgov_trials") == 1
    # Default parent_updated mode: multi-column sort columns appear in the CTE
    assert "sort_is_parent" in sql
    assert "sort_updated_at" in sql
    # site_locations is NOT in the skinny CTE for a conditions-only filter (no location needed)
    skinny_portion = sql[: sql.index("page_sites AS")]
    assert "site_locations" not in skinny_portion


@pytest.mark.asyncio
async def test_query_sites_map_optimized_sql_shape_preserves_final_order():
    captured = []

    class _FakeResult:
        def all(self):
            return []

    class _MockDB:
        async def execute(self, query):
            captured.append(query)
            return _FakeResult()

    processor = SiteFilterProcessor(_MockDB())
    await processor.query_sites_map_optimized(
        processed_filters={},
        bounds=(-125, 24, -66, 50),
        limit=500,
    )

    assert captured, "No queries were executed"
    sql = _sql(captured[0])

    assert "count(*) OVER" not in sql
    assert "filtered_site_ids AS MATERIALIZED" in sql
    assert "page_sites AS" in sql
    assert "user_trial_counts AS" in sql
    assert sql.count("FROM sites.site_data_ctgov_trials") == 1
    assert "sort_is_parent" in sql
    assert "sort_updated_at" in sql
    assert "ORDER BY page_sites.sort_is_parent DESC NULLS LAST, page_sites.sort_updated_at DESC NULLS LAST, sites.sites.id ASC" in sql


@pytest.mark.skipif(
    not os.getenv("KITSA_PERF_DATABASE_URL"),
    reason="Set KITSA_PERF_DATABASE_URL to run PostgreSQL EXPLAIN for site-list queries.",
)
@pytest.mark.asyncio
async def test_live_explain_current_vs_proposed_queries():
    """Optional live plan harness. Use KITSA_PERF_ANALYZE=1 only on a safe perf DB."""
    analyze = os.getenv("KITSA_PERF_ANALYZE") == "1"
    explain_options = "ANALYZE, BUFFERS, FORMAT JSON" if analyze else "FORMAT JSON"

    engine = create_async_engine(os.environ["KITSA_PERF_DATABASE_URL"])
    current = _sql(await _current_site_list_query({"conditions": ["breast cancer"]}))
    proposed = _sql(await _proposed_onepass_skinny_cte_query({"conditions": ["breast cancer"]}))

    async with engine.connect() as conn:
        for query_sql in [current, proposed]:
            await conn.exec_driver_sql(f"EXPLAIN ({explain_options}) {query_sql}")

    await engine.dispose()
