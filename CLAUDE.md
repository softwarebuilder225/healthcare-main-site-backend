# CLAUDE.md

Working guide for Claude Code in this repository.

---

## Environment Setup

Before running any Python commands (tests, scripts, migrations), activate the virtualenv and set PYTHONPATH:

```bash
source .venv/bin/activate
PYTHONPATH="../_common:_common:../src-backend-app:src-backend-app:$PYTHONPATH"
export PYTHONPATH
```

Run tests:
```bash
python -m pytest tests/ -v
```

---

## Project Layout

- `src-backend-app/` — FastAPI app; routers and handlers by domain (`auth`, `user`, `sites`, `organization`, `profiles`, `kitsa_admin`, `social`, `prescreening`, `trial_finder`, `volunteers`, `_websocket`)
- `_common/common/` — shared submodule used by this repo **and** a separate agentic backend repo; models, auth, DB, cache, utils live here
- `alembic/versions/` — manual migrations only; `target_metadata = None`, no autogenerate
- `_common/common/utils/utils_alembic.py` — migration helpers (`create_table_safely`, `create_enum_if_not_exists`, `create_index_if_not_exists`, etc.)

DB schemas: `users` · `sites` · `kitsa` · `social` · `pipelines` · `ctgov` · `patschema` · `fhir` · `smart_match` · `my_trials` · `map_layers` · `mlops`

---

## Alembic Hard Rules

1. **Never create new migration files.** Update the existing domain migration instead. Only exception: user explicitly overrides.
2. **New columns go inside the existing `create_table_safely` block** alongside the other columns — never as `op.add_column` below it.
3. **FK and unique constraints belong in the same `create_table_safely` constraint list** — not as separate `op.create_foreign_key` / `op.create_unique_constraint` calls.
4. **Python enum classes go in a separate `enums.py`** alongside domain models, not inline. DB enum type creation goes in `50ff38718df8_schema_and_enums.py`.
5. **Indexes go in the index files**, not in table-definition migrations.
6. **Single definition principle:** Every element (column, constraint, enum, index) has exactly one definition in one alembic file. No overrides, no duplicates across files. Each alembic file is a standalone, complete definition of its domain — never patching or overriding another file's tables.
7. **Model–alembic–DB reconciliation rule:** Model and alembic are the source of truth. If DB drifts from model+alembic (via manual SQL), provide manual SQL to bring DB back in line. If model and alembic disagree, fix the wrong one in-place (never create a new file). Never let model, alembic, and DB get out of sync.

### Which file to edit

| Domain | Migration file |
|---|---|
| User auth / tokens | `6328c8d9b523_user_tables.py` |
| User profile / contact | `21293fff54de_user_profile.py` |
| User question data | `bff9976a6741_user_data.py` |
| Org / members | `798536bef4a6_org.py` |
| Org data / media | `31ca1aaf726f_org_data.py` |
| Sites / locations | `340af55317dc_sites.py` |
| Site metrics | `887bacbb266e_site_metrics.py` |
| Site helper tables | `ce0a95fb8a06_site_helper_tables.py` |
| Site data / forms | `ace5643f4e00_site_data.py` |
| User saved sites | `dd49a787896e_user_saved_sites.py` |
| Queries | `4e46e3d94715_queries.py` |
| Curation | `6498f2a6dbff_curation.py` |
| Pipelines | `711335217df3_pipelines.py` |
| App store | `df7f510f5272_app_store.py` |
| Social media | `e5f6bbcef989_social_media.py` |
| MLOps | `57e1c8002ca5_mlops.py` |
| Patschema / EHR | `d8458d969a7a_patschema.py` |
| FHIR | `cc806bb48ae4_fhir.py` |
| Smart match | `57574e5a2b9b_smart_match.py` |
| Terms & conditions | `e9f4c6b1d2a3_terms_conditions.py` |
| All enums / types | `50ff38718df8_schema_and_enums.py` |
| Core indexes | `d8685ff50b29_indexes.py` |
| EHR indexes | `ccdaa2247de1_ehr_indexes.py` |
| Smart match indexes | `a77d4ee746cb_smart_match_indexes.py` |
| Concurrent / manual indexes | `alembic/create_concurrent_indexes.py` |

### Schema/model change workflow

1. Update model in `_common/common/sqlalchemy_models/<domain>/`
2. If enum: update/create `<domain>/enums.py`, import from model, add `create_enum_if_not_exists(...)` to `50ff38718df8`
3. Edit the domain migration file — add column inside the existing `create_table_safely` block
4. Add indexes to the appropriate index file using helpers
5. Keep names, constraints, and defaults aligned between model and migration

---

## Alembic — Concrete Patterns

---

## Alembic — Concrete Patterns

Rules are in CODEX.md. Examples of what they look like in code:

**New column goes inside the existing `create_table_safely` block:**
```python
# CORRECT
create_table_safely('users',
[
    sa.Column('id'          , sa.BigInteger()            , autoincrement=True, nullable=False),
    sa.Column('email'       , sa.String(255)             , nullable=False),
    sa.Column('new_column'  , sa.String(255)             , nullable=True),    # add here
    sa.Column('created_at'  , sa.DateTime(timezone=True) , server_default=sa.text('now()'), nullable=False),
    sa.Column('created_by'  , sa.BigInteger()            , nullable=True),
    sa.Column('updated_at'  , sa.DateTime(timezone=True) , server_default=sa.text('now()'), nullable=False),
    sa.Column('updated_by'  , sa.BigInteger()            , nullable=True),
],
[
    sa.PrimaryKeyConstraint('id'),
    sa.ForeignKeyConstraint(['org_id'], ['users.organizations.id'], ondelete='CASCADE'),
    sa.UniqueConstraint('email', name='uq_users_users'),
],
    schema='users'
)

# WRONG — never scatter op.add_column below the table definition
op.add_column('users', sa.Column('new_column', sa.String(255)), schema='users')
```

**Constraint naming:** `uq_<schema>_<table>` / `uq_<schema>_<table>_<cols>`. Default `ondelete='CASCADE'`; use `'RESTRICT'` only when explicitly needed.

**Enum in a table** — always `create_type=False` (type already exists in `50ff38718df8`):
```python
from sqlalchemy.dialects.postgresql import ENUM
visibility = ENUM('public', 'network', 'organization', 'private',
                  name='visibilitytype', schema='social', create_type=False)
```

**Index helpers** (from `common.utils.utils_alembic` — prefer over raw DDL):
```python
create_index_if_not_exists('idx_users_accounts_user_id', 'accounts', ['user_id'], 'users')
create_lower_index_if_not_exists('idx_users_email_lower', 'users', 'email', 'users')
create_indexes_for_unique_constraints(get_unique_constraints_and_indexes(), 'accounts', 'users')
```

**Audit columns** — every table ends with these four:
```python
sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
sa.Column('created_by', sa.BigInteger(), nullable=True),
sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
sa.Column('updated_by', sa.BigInteger(), nullable=True),
```

**Common column types:** `sa.BigInteger()` for IDs/FKs · `sa.String(255)` short strings · `sa.String(512)` URLs · `sa.Text()` unbounded · `sa.Boolean()` · `sa.DateTime(timezone=True)` · `sa.Numeric(10, 6)` coordinates · `postgresql.JSONB()` with `server_default='{}'` · `postgresql.ARRAY(sa.String())` with `server_default='{}'`

---

## Handler Pattern

Every operation is a standalone file. Structure is always:

```
imports → logger → Pydantic form → handler() → if __name__ == "__main__"
```

```python
import logging
from typing import Optional
from pydantic import BaseModel, Field
from fastapi import HTTPException, status
from sqlalchemy.future import select
from sqlalchemy.exc import SQLAlchemyError

from common.db.dependencies import DBSession
from common.models.api_models import StandardResponse, ResponseStatus

logger = logging.getLogger(__name__)


class MyOperationForm(BaseModel):
    user_id: int                    = Field(..., description="...")
    optional_field: Optional[str]   = Field(None, description="...")

    model_config = {
        "json_schema_extra": {"example": {"user_id": 1, "optional_field": "val"}}
    }


async def handler(form: MyOperationForm, db: DBSession):
    """One-line description."""
    try:
        # business logic
        return StandardResponse(status=ResponseStatus.SUCCESS, message="Done", data={...})

    except SQLAlchemyError as dbe:
        logger.error(f"Database error: {str(dbe)}")
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail="Database error")
    except Exception as e:
        if isinstance(e, HTTPException):
            raise
        logger.error(f"Unexpected error: {str(e)}")
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail="An error occurred")


if __name__ == "__main__":
    from common.utils.utils_test import test_handler
    result = test_handler(handler, MyOperationForm(user_id=1), stage='dev')
    print(result)
```

**Key rules:**
- Form is always Pydantic v2 `BaseModel` with `model_config` / `json_schema_extra`
- Fields populated by the route (JWT, path params) are `Optional` with `None` default
- Default return is `StandardResponse`; auth handlers that set cookies return `JSONResponse`
- Never return bare dicts
- Catch `SQLAlchemyError` separately; always re-raise `HTTPException` explicitly
- `StandardResponse(status=ResponseStatus.ERROR, ...)` for soft/recoverable errors (HTTP 200); `HTTPException` for hard failures (400, 401, 404, 500)

**`test_handler` db parameter:**
```python
test_handler(handler, request, stage='dev')           # website DB (default)
test_handler(handler, request, stage='dev', db='t')   # portal/trials DB
test_handler(handler, request, stage='dev', db='mt')  # both: handler(request, db_t, db_m)
```

**Dual-DB handler:** `async def handler(form, db_t: DBSession, db_m: DBSession)` — `db_t` = portal, `db_m` = website.

**`_common` rule:** Any logic reusable by the agentic backend repo lives in `_common/common/` (auth, DB sessions, models, cache, shared utils). Handler-specific helpers sit alongside the handler file.

---

## Naming

| Thing | Convention | Example |
|---|---|---|
| Handler file | `handler_<domain>_<action>.py` | `handler_auth_login.py` |
| Route file | `<domain>_routes.py` | `auth_routes.py` |
| Router variable | `<domain>_router` | `org_router`, `social_router` |
| Utility file | `<noun>_utils.py` / `utils_<noun>.py` | `saved_sites_utils.py` |
| Form class | `<EntityAction>Form` / `<EntityAction>Request` | `GetUserOrgsForm`, `LoginRequest` |

Handler imports in route files — alias consistently:
```python
from auth.login.handler_auth_login import handler as login_handler, LoginRequest
```

---

## Route File Pattern

Routes are thin — parameter assembly only, no business logic.

```python
from common.db.dependencies import DBSession
from common.auth.dependencies import OrgAdminContext, OrgMemberContext, CurrentUserContext, OptionalUserContext
from common.security import with_rate_limit

<domain>_router = APIRouter()

@with_rate_limit(requests=60, window=60)
@<domain>_router.post("/endpoint_name")
async def endpoint_name(user_context: OrgMemberContext, form: FormClass, db: DBSession):
    form.user_id      = user_context["user_id"]       # inject from JWT
    form.org_id       = user_context["active_org_id"] # inject from JWT
    return await action_handler(form, db)
```

- Always `@with_rate_limit` — lower limits for writes/auth, higher for reads
- Handler never reads JWT directly; the route injects identity fields into the form

| Auth dependency | Use when |
|---|---|
| `CurrentUserContext` | Any authenticated user |
| `OrgViewerContext` | Any org member |
| `OrgMemberContext` | Active org member |
| `OrgAdminContext` | Admin or higher in active org |
| `OptionalUserContext` | Works for both authenticated and anonymous |

---

## Caching

No single mandatory pattern — use whichever fits. All Redis calls must be wrapped in `try/except`; failure must never crash a request.

**Pattern 1 — `@with_cache` on the route** (simplest; for `StandardResponse` reads):
```python
from common.cache.route_cache import with_cache

@with_rate_limit(requests=100, window=60)
@router.get("/sites/detail/trials")
@with_cache(key="site_detail/trials", invalidation_keys=["profile_id"], ttl=86400)
async def get_site_trials(db: DBSession, profile_id: str, page: int = 0):
    return await handler_get_site_trials(...)
```
Key format: `{key}:{inv_key=val}:hash={12-char-md5}`. Only caches `ResponseStatus.SUCCESS`. Handler **must** return `StandardResponse` or decorator raises `TypeError`.

**Pattern 2 — `@with_cache_invalidation` on mutation routes:**
```python
from common.cache.route_cache import with_cache_invalidation

@router.post("/sites/trials/add")
@with_cache_invalidation(keys=["site_detail/trials", "site_detail/info"], invalidation_keys=["profile_id"])
async def add_trial(db: DBSession, profile_id: str, form: AddSiteTrialForm):
    return await handler_trial_addition(...)
```
Scans `{key}:{inv_key=val}:*` and deletes all matching keys. Runs synchronously before return.

**Pattern 3 — `@with_redirect_cache`** (for `RedirectResponse` endpoints like QR codes):
```python
from common.cache.route_cache import with_redirect_cache

@with_redirect_cache(key="profile/site/qr_redirect", invalidation_keys=["kitsa_id"], ttl=432000)
async def redirect_qr(kitsa_id: str, db: DBSession): ...
```

**Pattern 4 — Manual cache inside the handler** (universal cache + per-user enrichment, gzip, custom TTLs):
```python
from common.cache.redis_config import get_redis_client

CACHE_TTL = 36000  # module-level

def _generate_cache_key(filters, pagination) -> str:
    key_data = json.dumps({"filters": filters, "page": pagination.page}, sort_keys=True, default=str)
    return f"site_list/table:hash={hashlib.md5(key_data.encode()).hexdigest()[:16]}"

async def handler(form: SiteListForm, db: DBSession):
    cache_key = _generate_cache_key(form.filters, form.pagination)
    redis = None
    try:
        redis = await get_redis_client()
    except Exception as e:
        logger.warning(f"Redis unavailable: {e}")

    cached_data = None
    if redis:
        try:
            raw = await redis.get(cache_key)
            cached_data = json.loads(raw.decode() if isinstance(raw, bytes) else raw) if raw else None
            logger.info(f"Cache {'HIT' if cached_data else 'MISS'}: {cache_key}")
        except Exception as e:
            logger.warning(f"Redis read error: {e}")

    if cached_data is None:
        cached_data = await _fetch_from_db(db, form)
        if redis:
            try:
                await redis.setex(cache_key, CACHE_TTL, json.dumps(cached_data, default=str))
            except Exception as e:
                logger.warning(f"Redis write error: {e}")

    # Inject user-specific fields after cache read — never bake them into the cached blob
    if form.user_id:
        cached_data = await _enrich_with_user_data(cached_data, form.user_id, db)
    ...
```

**Pattern 5 — `RedisSession` as handler param** (gzip, per-call timeouts, complex cache-aside):
```python
from common.cache.redis_dependencies import RedisSession

async def handler(request: LayerMapRequest, db: DBSession, redis: RedisSession):
    cached = await asyncio.wait_for(redis.get(cache_key), timeout=30)
    ...
    await asyncio.wait_for(redis.setex(cache_key, CACHE_TTL, gzip.compress(json.dumps(data).encode())), timeout=30)
```
Route must pass `redis` explicitly: `return await handler_layers_map(request, db, redis)`.

**Pattern 6 — Programmatic invalidation** (bulk/multi-entity writes):
```python
from common.cache.route_cache import invalidate_cache_for_entities

await invalidate_cache_for_entities(
    keys=["site_list/table", "profile/org/managed_sites"],
    invalidation_params={"org_id": [1, 2, 3]},  # list = one pattern per value
    redis=redis
)
```

**Invariants (all patterns):** Never cache mutations · Never store user-specific fields in a shared cache blob · Only cache `SUCCESS` responses.
