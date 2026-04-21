import hashlib
import json
import logging
from typing import List, Dict, Any, Optional
from pydantic import BaseModel, Field
from fastapi import Depends

from common.db.dependencies import DBSession
from common.models.api_models import StandardResponse, ResponseStatus, PaginationRequest
from common.utils.pagination import get_pagination_dict
from common.utils.config_settings import get_settings
from common.utils.site_filter_processor import SiteFilterProcessor
from common.cache.redis_config import get_redis_client

from sites.site_list.saved_sites_utils import get_user_saved_sites_by_ids

# Cache TTL for site list (10 hours) — universal cache, not keyed by user
CACHE_TTL = 36000


def _generate_table_cache_key(filters: Optional[Dict], pagination, include_org_association: bool = False) -> str:
    """Generate cache key for site list table — universal (no user_id).
    
    When an org_id filter is present, it is included as a plain prefix component
    (e.g. site_list/table:org_id=1:hash=...) so that per-org cache entries can be
    invalidated by pattern without knowing the full hash.
    """
    key_data = json.dumps(
        {
            "filters": filters,
            "page": pagination.page,
            "limit": pagination.limit,
            "sort_by": pagination.sort_by,
            "sort_dir": pagination.sort_dir,
            "inc_org": include_org_association,
        },
        sort_keys=True,
        default=str,
    )
    key_hash = hashlib.md5(key_data.encode()).hexdigest()[:16]
    org_id = filters.get("org_id") if filters else None
    if org_id is not None:
        return f"site_list/table:org_id={org_id}:hash={key_hash}"
    return f"site_list/table:hash={key_hash}"

logger = logging.getLogger(__name__)
logging.basicConfig(level=logging.INFO)


class SiteListForm(BaseModel):
    """Request model for retrieving a paginated list of sites"""
    user_id: Optional[int] = Field(None, description="User ID for personalized results")
    filters: Optional[Dict[str, Any]] = Field(None, description="Filters to apply to the site list")
    pagination: PaginationRequest = Field(default_factory=PaginationRequest, description="Pagination parameters")
    # Optional bounds parameters for geographic filtering
    bounds: Optional[tuple[float, float, float, float]] = Field(
        None, 
        description="Map bounds as (west, south, east, north) coordinates"
    )
    include_org_association: bool = Field(False, description="Include organization association data (tags, notes)")
    
    model_config = {
        "json_schema_extra": {
            "example": {
                "user_id": 123,
                "filters": {
                    "nlq": "find sites for breast cancer", 
                    "conditions": ["breast cancer"],
                    "sponsors": ["Pfizer"],
                    "recruit_status": "RECRUITING",
                    "state": "CA",
                    "city": "San Francisco",
                    "zip": "94103",
                    "country": ["USA", "Canada"],
                    "facility_name": "Mayo Clinic",
                    "nct_id": "NCT04567890",
                    "site_tags": ["teaching_hospital", "level_1_trauma"],
                    "org_id": 123,
                    "site_id": 456,
                    "kitsa_id": "ks-abc12345",
                    "is_recruiting_any_trial": True,
                    "affiliated_groups": ["test", "test2"]
                },
                "pagination": {
                    "page": 0,
                    "limit": 20,
                    "sort_by": "name",
                    "sort_dir": "asc"
                },
                "bounds": [-122.51, 37.70, -122.35, 37.81]  # San Francisco area
            }
        }
    }

class SiteResponse(BaseModel):
    """Response model for a single site"""
    id                      : int
    profile_id              : str
    kitsa_id                : Optional[str] = None
    name                    : str
    address                 : Optional[str] = None
    city                    : Optional[str] = None
    state                   : Optional[str] = None
    zip                     : Optional[str] = None
    country                 : Optional[str] = None
    latitude                : Optional[float] = None
    longitude               : Optional[float] = None
    primary_photo_url           : Optional[str] = None
    profile_photo_thumbnail_url : Optional[str] = None
    recruiting_trials_count     : Optional[int] = None
    unique_sponsors_count   : Optional[int] = None
    unique_conditions_count : Optional[int] = None
    total_trials_count      : Optional[int] = None
    is_saved                : Optional[bool] = None
    is_verified             : Optional[bool] = None
    is_ehr_connected        : Optional[bool] = None
    all_sponsors            : Optional[List[str]] = None
    all_conditions          : Optional[List[str]] = None


async def handler(form: SiteListForm, db: DBSession):
    try:
        settings = get_settings()

        # ── Universal cache lookup (keyed by filters + pagination, NOT user_id) ──
        cache_key = _generate_table_cache_key(form.filters, form.pagination, form.include_org_association)
        redis = None
        cached_data = None

        try:
            redis = await get_redis_client()
        except Exception as e:
            logger.warning(f"Redis unavailable for site list cache: {e}")

        if redis:
            try:
                raw = await redis.get(cache_key)
                if raw:
                    if isinstance(raw, bytes):
                        raw = raw.decode('utf-8')
                    cached_data = json.loads(raw)
                    logger.info(f"Cache HIT: {cache_key}")
                else:
                    logger.info(f"Cache MISS: {cache_key}")
            except Exception as e:
                logger.warning(f"Redis read error for site list cache: {e}")

        if cached_data is not None:
            site_responses = cached_data["sites"]
            processed_filters = cached_data["filters"]
            pagination = cached_data["pagination"]
        else:
            # ── Cache miss: query DB ──
            filter_processor = SiteFilterProcessor(db)
            processed_filters = await filter_processor.process_filters(form.filters)

            bounds = form.bounds
            if bounds:
                logger.info(f"Using provided bounds: {bounds}")

            page = form.pagination.page
            limit = form.pagination.limit
            sort_by = form.pagination.sort_by
            sort_dir = form.pagination.sort_dir

            # Single query: include_total_count=True embeds count() OVER() so we get
            # both the page of results and the total in one DB round-trip.
            sites = await filter_processor.query_sites(
                processed_filters=processed_filters,
                bounds=bounds,
                user_id=None,
                page=page,
                limit=limit,
                sort_by=sort_by,
                sort_dir=sort_dir,
                include_org_association=form.include_org_association,
                include_total_count=True
            )
            total_sites = sites[0]._total_count if sites else 0

            # Build site_responses with is_saved=False (user enrichment happens below)
            site_responses = []
            for site in sites:
                site_data = {
                    "id"         : site.id,
                    "profile_id" : site.profile_id,
                    "kitsa_id"   : site.kitsa_id,
                    "name"       : site.name,
                    "address"    : site.address,
                    "city"       : site.city,
                    "state"      : site.state,
                    "zip"        : site.zip,
                    "country"    : site.country,
                    "latitude"   : float(site.latitude) if site.latitude else None,
                    "longitude"                  : float(site.longitude) if site.longitude else None,
                    "primary_photo_url"          : (
                        settings.s3_key_to_datastore_url(site.primary_photo_url)
                        if site.primary_photo_url else None
                    ),
                    "profile_photo_thumbnail_url": (
                        settings.s3_key_to_datastore_url(site.profile_photo_thumbnail_url)
                        if site.profile_photo_thumbnail_url else None
                    ),
                    "recruiting_trials_count"  : site.recruiting_trials_count,
                    "unique_sponsors_count"    : site.unique_sponsors_count,
                    "unique_conditions_count"  : site.unique_conditions_count,
                    "total_trials_count"       : site.total_trials_count,
                    "is_saved"                 : False,  # placeholder; enriched below
                    "is_verified"              : site.is_verified,
                    "is_ehr_connected"         : site.is_ehr_connected,
                    "all_sponsors"             : site.all_sponsors,
                    "all_conditions"           : site.all_conditions,
                }

                if form.include_org_association and hasattr(site, 'org_tags'):
                    site_data["organization_association"] = {
                        "tags"     : site.org_tags or [],
                        "notes"    : site.org_notes if hasattr(site, 'org_notes') else None,
                        "is_public": site.org_site_association_public if hasattr(site, 'org_site_association_public') else None,
                    }

                site_responses.append(site_data)

            pagination = get_pagination_dict(
                total_count=total_sites,
                page=page,
                limit=limit
            )

            # Store universal (user-agnostic) result to cache
            if redis:
                try:
                    payload = json.dumps(
                        {"sites": site_responses, "filters": processed_filters, "pagination": pagination},
                        default=str
                    ).encode('utf-8')
                    await redis.setex(cache_key, CACHE_TTL, payload)
                    logger.info(f"Cached site list for {cache_key} (TTL: {CACHE_TTL}s)")
                except Exception as e:
                    logger.warning(f"Redis write error for site list cache: {e}")

        # ── Post-cache: apply user-specific is_saved (never cached) ──
        if form.user_id and site_responses:
            site_ids = [s["id"] for s in site_responses]
            saved_site_ids = await get_user_saved_sites_by_ids(db, form.user_id, site_ids)
            if saved_site_ids:
                for site in site_responses:
                    if site["id"] in saved_site_ids:
                        site["is_saved"] = True

        return StandardResponse(
            status=ResponseStatus.SUCCESS,
            message="Sites retrieved successfully",
            data={
                "sites"      : site_responses,
                "filters"    : processed_filters,
                "pagination" : pagination,
            }
        )

    except Exception as e:
        logger.error(f"Error retrieving site list: {str(e)}")
        return StandardResponse(
            status=ResponseStatus.ERROR,
            message=f"Error retrieving site list: {str(e)}",
            data=None
        )

if __name__ == "__main__":
    from common.utils.utils_test import test_handler
    from common.llm.config import initialize_llm_config
    initialize_llm_config()

    request = SiteListForm(
        user_id=None,
        filters={
            #  "nlq": "Show sites recruiting for breast cancer trials from pfizer",
            # "recruit_status": "RECRUITING",
            # "conditions": ["Tumors"],
            # "sponsors": ["Corcept"],
            # "state": "Illinois",
            # "nct_id": "NCT02762981",
            # "facility_name": "01",
            # "site_tags": ["test tags"],
            # "org_id": 1,
            # "site_id": 456,
            # "kitsa_id": "ks-abc12345"
            # "is_recruiting_any_trial": True,
            "affiliated_groups": ["test", "test2"]
        },
        pagination={
            "page": 0,
            "limit": 1
        }
    )
        
    result = test_handler(handler, request, stage='dev')
    print(result)