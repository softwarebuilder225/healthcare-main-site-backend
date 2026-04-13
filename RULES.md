# Kitsa Backend — Business Rules & Access Control Audit

> **Generated from codebase audit** — This document captures the authorization, visibility, caching, and data-governance rules enforced across the FastAPI backend.

---

## 1. Authentication & Role Hierarchy

### 1.1 Token Sources
- **Primary**: `kitsa_access_token` cookie
- **Fallback**: `Authorization: Bearer <token>` header

### 1.2 Organization Roles (highest → lowest)
| Role | Level |
|------|-------|
| `superadmin` | Full org control |
| `admin` | Can manage users, update org/site data |
| `member` | Standard access |
| `viewer` | Read-only org access |

### 1.3 Kitsa Organization
- Users belonging to an org with `org_type == "kitsa"` are **Kitsa platform users**.
- Kitsa roles follow the same hierarchy (`superadmin` > `admin` > `member` > `viewer`).

### 1.4 Role-Bypass Rule
> **Kitsa admins & superadmins bypass nearly all org-level role checks** when `allow_kitsa_admins=True` (which is the default for all org-scoped dependencies).

---

## 2. Profile Visibility Rules

### 2.1 User Profiles
| Field | Model | Default |
|-------|-------|---------|
| `is_profile_visible` | `UserProfile` | `True` |

**Who can view a user profile?**
- ✅ **Owner** — always sees their own profile
- ✅ **Public** — if `is_profile_visible == True`, anyone (even unauthenticated) can view
- ✅ **Kitsa admin/superadmin** — can view any profile, public or private
- ❌ **Everyone else** — private profiles return `"User not found"` (existence is hidden)

**Who can edit a user profile?**
- ✅ **Owner**
- ✅ **Kitsa admin/superadmin**
- ❌ Everyone else

### 2.2 Organization Profiles
| Field | Model | Default |
|-------|-------|---------|
| `is_profile_visible` | `Organization` | `True` |

**Who can view an org profile?**
- ✅ **Public** — if `is_profile_visible == True`
- ✅ **Org members** — can view their own org even if private
- ✅ **Kitsa admin/superadmin**
- ❌ **Everyone else** — private orgs return `"not found"`

**Who can edit an org profile?**
- ✅ **Org admin / superadmin**
- ✅ **Kitsa admin/superadmin**
- ❌ Everyone else

### 2.3 Site Profiles
- Sites have **no explicit `is_profile_visible` flag**.
- Site detail, simplified detail, photos, Q&A, and trials endpoints are **publicly accessible** by default.
- Access to **modify** a site is restricted to the org(s) that manage the site (via `OrganizationSiteAssociation`) and Kitsa admins.

---

## 3. Organization ↔ Site Association Visibility

### 3.1 The `is_public` Flag
- Table: `OrganizationSiteAssociation.is_public`
- Controls whether an org-site link appears on **public profiles**.

### 3.2 Public View Rules
| Endpoint | Filter Applied |
|----------|----------------|
| `GET /profile/org/{profile_id}/sites` | `is_public_only=True` (public org profiles only show public associations) |
| `GET /profile/sites/{profile_id}/detail/info` | associated orgs filtered by `is_public == True` |
| `GET /profile/sites/{profile_id}/managing_orgs` | `public_only=True` by default; org admins can see all |

### 3.3 Who Can Toggle `is_public`?
- ✅ **Org admin/superadmin** of the **org** side
- ✅ **Org admin/superadmin** of the **site** side (site management perspective)
- ✅ **Kitsa admin/superadmin**

---

## 4. Trial Visibility on Sites

### 4.1 Auto-Mapped Trials (from ClinicalTrials.gov)
- Stored via `KitsaCtGovSiteMapping`.
- Visibility override lives in `SiteDataCtGovTrials.is_visible`.
- `NULL` or `True` → **visible**
- `False` → **hidden**

### 4.2 User-Added Trials
- Also use `SiteDataCtGovTrials.is_visible`.
- `NULL` or `True` → **visible**
- `False` → **hidden**
- Physical deletion happens via a separate delete API.

### 4.3 Public vs Admin Endpoints
| Endpoint | `show_visible` filter |
|----------|----------------------|
| `GET /profile/sites/{profile_id}/trials` | `True` only (public view) |
| `GET /profile/sites/{profile_id}/trials/manage` | `None` (all), `True`, or `False` (org admin+) |

### 4.4 Who Can Add/Delete/Hide Trials?
- ✅ **Org admin/superadmin** of a managing org
- ✅ **Kitsa admin/superadmin**

---

## 5. Who Can Edit What — Detailed Matrix

### 5.1 User Profile Endpoints (`/profile/user/*`)
| Operation | Required Permission |
|-----------|---------------------|
| Get own info | Authenticated |
| Get public user info | Optional auth (private = 404) |
| Update user info | Owner **or** Kitsa admin |
| Update user location | Owner **or** Kitsa admin |
| Update profile_id (slug) | Owner **or** Kitsa admin |
| Upload/delete profile photo | Authenticated (always own photo) |
| Get own Q&A | Authenticated |
| Get another user’s Q&A | Optional auth (private = 404) |
| Update own Q&A | Authenticated |

### 5.2 Org Profile Endpoints (`/profile/org/*`)
| Operation | Required Permission |
|-----------|---------------------|
| Get org info | Public (private blocks non-members) |
| Update org contact | `OrgAdminContext` |
| Update org info | `OrgAdminContext` |
| Update org location | `OrgAdminContext` |
| Update org profile_id | `OrgAdminContext` |
| Upload/delete org photos | `OrgAdminContext` |
| Upload/delete org profile photo | `OrgAdminContext` |
| Get org Q&A | Public |
| Update org Q&A | `OrgAdminContext` |
| Get managed sites | `OrgViewerContext` (uses active org) |
| Toggle association `is_public` | `OrgAdminContext` |

### 5.3 Site Profile Endpoints (`/profile/sites/*`)
| Operation | Required Permission |
|-----------|---------------------|
| Get site info / simplified | Public |
| Update site profile_id | `OrgAdminContext` (must manage site) |
| Update site contact | `OrgAdminContext` (must manage site) |
| Upload/delete/reorder site photos | `OrgAdminContext` (must manage site) |
| Update site Q&A | `OrgAdminContext` (must manage site) |
| Get site team members | `CurrentUserContext` (any authenticated user) |
| Create/update/delete team members | `OrgAdminContext` (must manage site) |
| List public trials | Public |
| Manage trials (list all / add / delete) | `OrgAdminContext` or `OrgViewerContext` for list |
| Get managing orgs | Public (`public_only=True` default) |
| Toggle association `is_public` | `OrgAdminContext` |

---

## 6. Kitsa Admin Powers (`/manage/*`)

> Kitsa admins (`org_type == "kitsa"` + role `admin` or `superadmin`) have elevated platform-level access.

### 6.1 Kitsa Viewer (`KitsaViewerContext`)
Can **read** across:
- Organizations (`/manage/get_orgs`)
- Users across orgs (`/manage/get_org_users`)
- Claim sites list (`/manage/claim-site/list`)
- Register sites list (`/manage/register-site/list`)
- Layers, IE, pipelines, prescreening definitions

### 6.2 Kitsa Admin (`KitsaAdminContext`)
Can **write** across:
- **Organizations**: create, update, delete (`/manage/make_org`, `/manage/update_org`, `/manage/delete_org`)
- **Users**: add to org, update role, remove from org, get any profile, update any profile, delete any user
- **Layers**: manage layer groups, grant/revoke org layer access
- **IE (Inclusion/Exclusion)**: criteria query maps, splits, local/global queries
- **Pipelines**: create/update/delete definitions, recurring runs
- **Prescreening**: Kitsa-level prescreening management
- **Site/Org Questions**: create, update, delete question groups; set `is_public`
- **Claim/Register Requests**: update status, delete requests
- **Curation**: update verification/EHR badges, org associations, tags, team members, affiliated groups, bulk ops

### 6.3 Important Security Notes
- Only **Kitsa superadmins** can update their own profile via admin endpoints.
- **Kitsa superadmins can only remove themselves** (cannot be removed by other admins).

---

## 7. Organization-Level User Management (`/organization/*`)

| Operation | Required Permission |
|-----------|---------------------|
| Get org info | `OrgMemberContext` |
| Add user to org | `OrgAdminContext` |
| Update user role | `OrgAdminContext` |
| Remove user from org | `OrgAdminContext` |
| Get org users | `OrgViewerContext` |
| Get user profile (in org) | `OrgMemberContext` |
| Admin update user profile (in org) | `OrgAdminContext` |
| Update org app access | `OrgAdminContext` |

> All org-scoped routes require an **active organization** in the JWT context.

---

## 8. Social Platform Rules (`/social/*`)

### 8.1 Post Visibility Levels
Posts can be created with visibility:
- `public` — visible to everyone
- `network` — followers + own network
- `organization` — org members
- `private` — only author

*(Note: The feed endpoint currently only surfaces `public` posts.)*

### 8.2 Post Permissions
| Action | Who Can Do It |
|--------|---------------|
| Create post | Any authenticated user (posts as active org if set) |
| Edit post | Post creator **or** org admin/superadmin of the posting org |
| Delete post | Post creator **or** org admin/superadmin **or** Kitsa admin/superadmin |
| Like/Unlike/View/Repost | Any authenticated user |
| Comment | Any authenticated user |
| Delete comment | Comment author **or** Kitsa admin/superadmin |
| Bookmark | Any authenticated user |

---

## 9. Caching Rules

### 9.1 Route Cache Decorator (`@with_cache`)
- **Default TTL**: `86400` seconds (24 hours)
- Only caches responses with `status == "success"`
- Cache key format: `{key}:{inv_key1=val1}:hash={param_hash}`
- Excluded from key hashing: `db`, `redis`, `user_context`, `request`, `response`

### 9.2 Common Cache Keys & TTLs
| Resource | Cache Key | TTL |
|----------|-----------|-----|
| User profile info | `profile/user/info` | 24h |
| User Q&A | `profile/user/qa` | 24h |
| Org profile info | `profile/org/info` | 24h |
| Org simplified | `profile/org/simplified` | 24h |
| Org sites | `profile/org/sites` | 1h |
| Org managed sites | `profile/org/managed_sites` | 30m |
| Org photos | `profile/org/photos` | 24h |
| Org Q&A | `profile/org/qa` | 24h |
| Site info | `profile/site/info` | 24h |
| Site simplified | `profile/site/simplified` | 24h |
| Site photos | `profile/site/photos` | 24h |
| Site Q&A | `profile/site/qa` | 24h |
| Site trials (public) | `profile/site/trials` | 24h |
| Site trials (manage) | `profile/site/trials/manage` | 24h |
| Site team members | `profile/site/team_members` | 24h |
| Site managing orgs | `profile/site/managing_orgs` | 1h |
| QR redirects | `profile/*/qr_redirect` | 5 days |
| Social feed | `social/feed` | 3 minutes |
| Social comments | `social/posts/comments` | 1 minute |
| Social follow lists | `social/follow/list` | 5 minutes |

### 9.3 Cache Invalidation (`@with_cache_invalidation`)
- Runs **after** the handler succeeds.
- Uses Redis `SCAN` + `DELETE` to remove keys matching patterns.
- Supports invalidating multiple cache types at once.

### 9.4 Permission Cache (`PermissionChecker`)
- **Cache TTL**: `604800` seconds (7 days)
- **Keys**:
  - Hierarchical trial access: `access:user:{user_id}:{org_id}:trial:{trial_id}`
  - Stage access: `access:user:{user_id}:{org_id}:trial:{trial_id}:stages:{section_id}`
  - Trial list per module: `access:user:{user_id}:{org_id}:trials:{module_uq_id}`

**Invalidation triggers**:
- User permission changes → `invalidate_user_cache(user_id, org_id, trial_id=None)`
- Stage changes → `invalidate_stage_cache(user_id, org_id, trial_id, section_id=None)`
- Team changes → `invalidate_team_cache(team_id, trial_id=None)`
- Org changes → `invalidate_org_cache(org_id)`

### 9.5 Social Feed Invalidation
- Creating/editing/deleting a post invalidates `social/feed` and `social/posts/list` for the poster.
- Liking/unliking a post invalidates the user’s feed.
- Creating/deleting a comment invalidates `social/posts/comments` for the post + the user’s feed.
- Follow/unfollow invalidates both follower and following lists.

### 9.6 Site/Org Association Invalidation
- Toggling `is_public` on an org-site association invalidates:
  - `profile/site/managing_orgs` (by site `profile_id`)
  - `profile/org/sites` (by org `profile_id`)
  - `profile/org/managed_sites` (by `active_org_id`)

---

## 10. Permission Checker — Trial Access Rules

### 10.1 Hierarchical Permission Model
Access is checked at 5 levels (most specific wins):
1. **Trial** → `trial:{trial_id}`
2. **Module** → `module:{module_id}`
3. **Deliverable** → `deliv:{deliverable_id}`
4. **Section** → `section:{section_id}`
5. **Stage** → separate workflow cache

### 10.2 Resolution Rules
- **DENY cascades**: A `DENY` at any level blocks everything below it — **even for owners**.
- **Owner bypass**: Owners get `ADMIN` at trial/module/deliverable/section levels **unless** a DENY exists.
- **Stages require explicit assignment**: Even owners and Kitsa admins must be explicitly assigned to a stage to access it.
- **Stage VIEW rule**: Any user assigned to **at least one stage in a section** can VIEW all stages in that section.

### 10.3 Access Levels
- `NONE` (0)
- `VIEW` (1)
- `MEMBER` (2)
- `ADMIN` (3)
- `DENY` (4) — highest priority

---

## 11. Map Layers Access (`/layers/*`)

### 11.1 Layer Listing (`/layers/map/list`)
- **Unauthenticated / no active org** → sees only `is_public == True` active layers
- **Authenticated with active org** → sees public active layers **plus** layers granted via `GroupOrgAccess`

### 11.2 Layer Data (`/layers/map/{layer_id}.geojson`)
- No auth check in the route itself; access control is expected to be enforced in the handler or via layer configuration.

### 11.3 Layer Administration
- Kitsa admins can manage layer groups and grant/revoke org access to private layers.

---

## 12. Prescreening Rules (`/prescreening/*`)

- **All prescreening endpoints require `CurrentUserContext`** (authenticated user).
- All operations are **scoped to the user’s `active_org_id`**.
- Users can:
  - List prescreenings
  - View prescreening details
  - Update status, notes, tags
  - Delete/archive prescreenings
  - Request smart-match
  - View matched volunteers with extensive filters
  - Update volunteer trial details & stage status
  - List/update IE criteria and local queries

---

## 13. Claim / Register Site Requests (`/manage/*` claim/register)

### 13.1 Public Submission
- **Anyone** (even unauthenticated) can submit a `claim-site` or `register-site` request.
- If authenticated, the request is linked to the user.

### 13.2 Management
- **List requests**: `KitsaViewerContext`
- **Update / Delete / Approve / Reject**: `KitsaAdminContext` or `CurrentUserContext` for approve/reject

---

## 14. Curation Rules (`/curation/*`)

### 14.1 Authentication
- Most curation list/read endpoints do **not** enforce auth dependencies in the router layer.
- Write endpoints (reject pending, bulk updates, badges, tags, team members) inject `user_context` from `CurrentUserContext`.

### 14.2 Key Capabilities
- Submit / approve / reject site deletions, renames, location changes, coordinate changes, merges
- Update site badges (`is_verified`, `is_ehr_connected`)
- Bulk add/remove orgs from sites
- Bulk add/remove tags, site tags, team members, affiliated groups
- Update org-site associations

### 14.3 Cache Invalidation
- Updating badges invalidates `profile/site/info` and `profile/site/simplified`.
- Updating org associations invalidates `profile/org/sites` and `profile/org/managed_sites` for all affected orgs.

---

## 15. General / Utility Rules

### 15.1 Filter Values (`/general/filter_values`)
- When returning organization lists for public consumption, only organizations with `is_profile_visible == True` are included.

### 15.2 Site List / Map (`/site/*`)
- `site_list_table` and map tile endpoints are **public** (`OptionalUserContext`).
- Unauthenticated users receive the same filtering capabilities but with no user-specific saved-site context.

### 15.3 Saved Sites (`/user/saved-sites`)
- Authenticated users only.
- Personal to the user; no org-scoping.

### 15.4 Terms & Conditions (`/user/tc/*`)
- Accepting T&C requires authentication.
- Reading the latest definition can be done with authentication (uses `user_id` if available).

---

## 16. Security & Rate Limiting Patterns

- Brute-force protected endpoints:
  - `login`: 10 attempts / 5 min
  - `pre-register`: 3 / hour
  - `change-password`: 5 / 5 min
  - `forgot-password`: 3 / hour
  - OAuth flows: 10 / min
- Bot detection middleware runs in strict mode for `dev`, `prd`, `stg`.
- Security headers middleware runs in all environments.
- CORS max-age: 24h in dev, 2h in staging/prod.

---

## 17. Summary Cheatsheet

| Question | Answer |
|----------|--------|
| **Who sees a private user profile?** | Owner + Kitsa admin only |
| **Who sees a private org profile?** | Org members + Kitsa admin only |
| **Who can edit any user profile?** | Kitsa admin/superadmin |
| **Who can edit any org profile?** | Org admin/superadmin + Kitsa admin |
| **Who can hide/show an org-site link?** | Org admin/superadmin (either side) |
| **What happens to cache when a post is created?** | Poster’s `social/feed` is invalidated |
| **What is the default cache TTL?** | 24 hours (`86400s`) |
| **How long are permission caches kept?** | 7 days (`604800s`) |
| **Does DENY override ownership?** | **Yes** — DENY wins over everything |
| **Can a Kitsa viewer read all orgs?** | **Yes** — via `/manage/get_orgs` |
| **Can a Kitsa viewer write anything?** | **No** — write requires Kitsa admin+ |
| **Are site details public?** | **Yes** — unless modification is attempted |
| **Are public trial lists filtered?** | **Yes** — only `is_visible != False` trials shown |
