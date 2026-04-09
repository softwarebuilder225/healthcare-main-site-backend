import logging
from typing import List, Dict, Any, Optional
from pydantic import BaseModel, Field
from sqlalchemy import func, select, and_, or_, union_all, literal_column, distinct
from fastapi import HTTPException, status
from fastapi.responses import JSONResponse

from common.db.dependencies import DBSession
from common.models.api_models import StandardResponse, ResponseStatus

from common.sqlalchemy_models.user import Organization, Organization, OrganizationMember, OrgType, OrganizationRoleType
from common.sqlalchemy_models.ctgov_clone import Studies, Facilities
from common.sqlalchemy_models.sites.site import KitsaSiteNameLocation, KitsaSite
from common.sqlalchemy_models.sites.curation import SiteCurationMaster, SiteCurationTeamMember
from common.sqlalchemy_models.user.user import User
from common.sqlalchemy_models.operations.map_layers import LayerGroupList
from common.sqlalchemy_models.ehr.patschema import MyVolunteers
from common.sqlalchemy_models.my_trials.prescreening.ie import IESource
from common.sqlalchemy_models.my_trials.prescreening.smart_match import SmartMatchStatus, SmartMatchTrialVolunteerDetails
from common.sqlalchemy_models.my_trials.prescreening.pre_screening import MyPreScreening, PreScreeningStatus
from common.sqlalchemy_models.apps.app import AppList
from common.sqlalchemy_models.manage.claim_register_site import RequestSiteStatus, ClaimSiteRequest, RegisterSiteRequest
from common.sqlalchemy_models.social.social_media import Post
from common.sqlalchemy_models.social.enums import PostType
from common.pipelines.templates import get_pipeline_templates
from common.utils.ehr.volunteer_query import VolunteerQueryBuilder
from common.utils.prescreen.default_workflows import get_default_workflows
from common.models.site_models import RecruitmentStatus, StatusDisplayManager, SiteStatusManager


logger = logging.getLogger(__name__)
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)


class OrgInfo(BaseModel):
    """Organization information model"""
    org_id: str
    org_name: str
    org_type: Optional[str] = None


class GeneralFilterValuesForm(BaseModel):
    """Request model for general filter values"""
    user_id             : Optional[int] = Field(None, description="User ID making the request")
    module              : str = Field(..., description="Module name to get filter values for")
    selected_org_ids    : Optional[List[str]] = Field(None, description="Selected organization IDs")
    active_org_id       : Optional[int] = Field(None, description="Active organization ID")
    active_org_type     : Optional[str] = Field(None, description="Active organization type")
    kitsa_admin         : bool = Field(False, description="If True, return all organizations (requires Kitsa membership)")
    text_filter         : Optional[str] = Field(None, description="Text filter for searching (minimum 3 characters)")
    trial_id            : Optional[int] = Field(None, description="Selected Trial(MyPreScreening) ID")

    model_config = {
        "json_schema_extra": {
            "example": {
                "user_id"           : 1,
                "module"            : "trial_finder_dashboard",
                "selected_org_ids"  : [],
                "active_org_id"     : 1,
                "active_org_type"   : "kitsa",
                "kitsa_admin"       : False,
                "text_filter"       : None
            }
        }
    }


async def handler(form: GeneralFilterValuesForm, db: DBSession):
    """FastAPI async handler for general filter values"""
    try:
        module = form.module
        user_id = form.user_id
        kitsa_admin = form.kitsa_admin
        text_filter = form.text_filter

        # Initialize output
        output = {}

        if module == 'trial_finder_dashboard':
            # Get unique study phases
            phases_query = select(Studies.phase).distinct().where(Studies.phase.isnot(None))
            phases_result = await db.execute(phases_query)
            unique_study_phases = [phase[0] for phase in phases_result.fetchall()]

            # Get unique study types
            types_query = select(Studies.study_type).distinct().where(Studies.study_type.isnot(None))
            types_result = await db.execute(types_query)
            unique_study_types = [study_type[0] for study_type in types_result.fetchall()]

            # Get unique trial statuses
            statuses_query = select(Studies.overall_status).distinct().where(Studies.overall_status.isnot(None))
            statuses_result = await db.execute(statuses_query)
            unique_trial_statuses = [status[0] for status in statuses_result.fetchall()]

            # Get unique countries
            countries_query = select(Facilities.country).distinct().where(Facilities.country.isnot(None))
            countries_result = await db.execute(countries_query)
            unique_countries = [country[0] for country in countries_result.fetchall()]

            # Get date range
            date_range_query = select(
                func.min(Studies.start_date).label('min_date'),
                func.max(Studies.start_date).label('max_date')
            ).where(Studies.start_date.isnot(None))

            date_result = await db.execute(date_range_query)
            date_range = date_result.first()

            output = {
                'study_phases': unique_study_phases,
                'study_types': unique_study_types,
                'trial_statuses': unique_trial_statuses,
                'countries': unique_countries,
                'date_range': {
                    'min': date_range.min_date.isoformat() if date_range.min_date else None,
                    'max': date_range.max_date.isoformat() if date_range.max_date else None
                }
            }

        elif module == 'user_management':
            if kitsa_admin:
                # Check if user is a part of Kitsa Org and get all organizations in one query
                query = select(Organization).where(
                    # Ensure user is a Kitsa member by checking existence
                    select(OrganizationMember.id)
                    .join(Organization, OrganizationMember.org_id == Organization.id)
                    .where(
                        and_(
                            Organization.org_type == OrgType.KITSA,
                            OrganizationMember.user_id == user_id
                        )
                    ).exists()
                )
            else:
                # Standard users: only see organizations where they have admin/superadmin role
                query = select(Organization).join(
                    OrganizationMember,
                    and_(
                        OrganizationMember.org_id == Organization.id,
                        OrganizationMember.user_id == user_id,
                        or_(
                            OrganizationMember.role == OrganizationRoleType.ADMIN,
                            OrganizationMember.role == OrganizationRoleType.SUPERADMIN
                        )
                    )
                )

            result = await db.execute(query)
            organizations = result.scalars().all()

            # If kitsa_admin was requested but user is not a Kitsa member, organizations will be empty
            if kitsa_admin and not organizations:
                logger.error(f"User {user_id} is not a member of Kitsa organization")
                return JSONResponse("User does not have permission to access all organizations", status_code=status.HTTP_403_FORBIDDEN)

            orgs_data = []
            for org in organizations:
                org_dict = {
                    "id": org.id,
                    "org_uq_id": org.org_uq_id,
                    "name": org.name,
                    "org_type": org.org_type.value,
                }
                orgs_data.append(org_dict)
            output = {"organizations": orgs_data}

        elif module == 'all_org_list':
            query = select(Organization)

            if text_filter and len(text_filter.strip()) >= 2:
                search_text = f"%{text_filter.strip()}%"
                query = query.where(
                    or_(
                        Organization.name.ilike(search_text),
                        Organization.org_uq_id.ilike(search_text)
                    )
                )
            query = query.order_by(Organization.name)
            result = await db.execute(query)
            organizations = result.scalars().all()

            orgs_data = []
            for org in organizations:
                org_dict = {
                    "org_id": org.id,
                    "name": org.name,
                    "org_uq_id": org.org_uq_id,
                    "org_type": org.org_type.value,
                }
                orgs_data.append(org_dict)

            output = {
                "organizations": orgs_data,
                "total_found": len(orgs_data),
                "search_term": text_filter.strip() if text_filter else None
            }

        elif module == 'all_layer_group_list':
            query = select(LayerGroupList)

            if text_filter and len(text_filter.strip()) >= 2:
                search_text = f"%{text_filter.strip()}%"
                query = query.where(
                    LayerGroupList.layer_group_name.ilike(search_text)
                )

            query = query.order_by(LayerGroupList.layer_group_name)
            result = await db.execute(query)
            layer_groups = result.scalars().all()

            groups_data = []
            for group in layer_groups:
                group_dict = {
                    "group_id": group.id,
                    "name": group.layer_group_name,
                }
                groups_data.append(group_dict)

            output = {
                "groups": groups_data,
                "total_found": len(groups_data),
                "search_term": text_filter.strip() if text_filter else None
            }

        elif module == 'all_app_list':
            query = select(AppList)

            if text_filter and len(text_filter.strip()) >= 2:
                search_text = f"%{text_filter.strip()}%"
                query = query.where(
                    AppList.name.ilike(search_text)
                )

            query = query.order_by(AppList.name)
            result = await db.execute(query)
            apps = result.scalars().all()

            apps_data = []
            for app in apps:
                app_dict = {
                    "id": app.id,
                    "app_name": app.name,
                    "app_uq_name_id": app.app_uq_name_id,
                }
                apps_data.append(app_dict)

            output = {
                "apps": apps_data,
                "total_found": len(apps_data),
                "search_term": text_filter.strip() if text_filter else None
            }

        elif module == 'site_locations':
            # Validate text filter
            if not text_filter or len(text_filter.strip()) < 2:
                return StandardResponse(
                    status=ResponseStatus.ERROR,
                    message="Search term must be at least 2 characters long",
                    data={"sites": [], "total_found": 0, "search_term": ""}
                )

            search_text = f"%{text_filter.strip()}%"

            try:
                query = (
                    select(
                        KitsaSite.profile_id,
                        KitsaSiteNameLocation.site_id,
                        KitsaSiteNameLocation.name,
                        KitsaSiteNameLocation.city,
                        KitsaSiteNameLocation.state,
                        KitsaSiteNameLocation.zip,
                        KitsaSiteNameLocation.country
                    ).join(KitsaSite, KitsaSite.id == KitsaSiteNameLocation.site_id)
                    .where(KitsaSiteNameLocation.name.ilike(search_text))
                    .order_by(KitsaSiteNameLocation.name)
                    .limit(100)
                )

                result = await db.execute(query)
                sites_data = []

                for row in result.fetchall():
                    location_parts = []
                    if row.city:
                        location_parts.append(row.city)
                    if row.state:
                        location_parts.append(row.state)
                    if row.zip:
                        location_parts.append(row.zip)
                    if row.country:
                        location_parts.append(row.country)

                    # Join all parts with appropriate separators
                    formatted_address = ", ".join(location_parts) if location_parts else None

                    site_dict = {
                        "site_id": row.site_id,
                        "profile_id": row.profile_id,
                        "name": row.name,
                        "formatted_address": formatted_address
                    }
                    sites_data.append(site_dict)

                output = {
                    "sites": sites_data,
                    "total_found": len(sites_data),
                    "search_term": text_filter.strip()
                }

            except Exception as e:
                logger.error(f"Error querying site locations: {str(e)}")
                output = {
                    "sites": [],
                    "total_found": 0,
                    "search_term": text_filter.strip(),
                    "error": "Database query failed"
                }

        elif module == 'site_requests':
            # Provide available status and tag options for claim_site and register_site
            status_options = [s.value for s in RequestSiteStatus]

            # Distinct tags from ClaimSiteRequest
            claim_tags_query = select(
                func.lower(func.unnest(ClaimSiteRequest.tags)).label('value')
            ).where(
                ClaimSiteRequest.tags.isnot(None)
            ).distinct().order_by('value')

            # Distinct tags from RegisterSiteRequest
            register_tags_query = select(
                func.lower(func.unnest(RegisterSiteRequest.tags)).label('value')
            ).where(
                RegisterSiteRequest.tags.isnot(None)
            ).distinct().order_by('value')

            claim_tags_result = await db.execute(claim_tags_query)
            register_tags_result = await db.execute(register_tags_query)

            claim_tag_options = [row.value for row in claim_tags_result.fetchall() if row.value]
            register_tag_options = [row.value for row in register_tags_result.fetchall() if row.value]

            output = {
                "claim_site": {
                    "status_options": status_options,
                    "tag_options": claim_tag_options,
                },
                "register_site": {
                    "status_options": status_options,
                    "tag_options": register_tag_options,
                },
                "search_term": text_filter.strip() if text_filter else None,
            }

        elif module == 'search_trials':
            # Validate text filter
            if not text_filter or len(text_filter.strip()) < 2:
                return StandardResponse(
                    status=ResponseStatus.ERROR,
                    message="Search term must be at least 3 characters long",
                    data={"nct_ids": [], "total_found": 0, "search_term": ""}
                )

            search_text = f"%{text_filter.strip()}%"

            try:
                # Search for NCT IDs in studies table with case-insensitive matching
                query = select(Studies.nct_id).where(
                    Studies.nct_id.ilike(search_text)
                ).order_by(Studies.nct_id).limit(100)

                result = await db.execute(query)
                nct_ids = [row[0] for row in result.fetchall()]

                output = {
                    "nct_ids": nct_ids,
                    "total_found": len(nct_ids),
                    "search_term": text_filter.strip()
                }

            except Exception as e:
                logger.error(f"Error querying trials: {str(e)}")
                output = {
                    "nct_ids": [],
                    "total_found": 0,
                    "search_term": text_filter.strip(),
                    "error": "Database query failed"
                }

        elif module == 'site_curation_dashboard':
            # Get unique tags from SiteCurationMaster
            tags_query = select(
                func.unnest(func.string_to_array(
                    func.array_to_string(SiteCurationMaster.tags, ','),
                    ','
                ))
            )

            tags_result = await db.execute(tags_query)
            all_tags = [tag[0] for tag in tags_result.fetchall() if tag[0] and tag[0].strip()]
            
            # Remove duplicates and convert to lowercase in Python
            unique_tags = list(set(tag.lower().strip() for tag in all_tags if tag and tag.strip()))
            unique_tags.sort()  # Sort alphabetically for consistent ordering

            # MOST EFFICIENT: Parallel queries leveraging your existing lowercase indexes
            import asyncio
            
            async def get_unique_location_values():
                # These queries will use your existing indexes:
                # idx_site_locations_zip, idx_site_locations_state, etc.
                queries = await asyncio.gather(
                    # ZIP codes - uses idx_site_locations_zip index
                    db.execute(
                        select(func.lower(KitsaSiteNameLocation.zip).label('value'))
                        .where(
                            and_(
                                KitsaSiteNameLocation.zip.isnot(None), 
                                KitsaSiteNameLocation.zip != ''
                            )
                        )
                        .distinct()
                        .order_by('value')
                    ),
                    
                    # States - uses idx_site_locations_state index  
                    db.execute(
                        select(func.lower(KitsaSiteNameLocation.state).label('value'))
                        .where(
                            and_(
                                KitsaSiteNameLocation.state.isnot(None),
                                KitsaSiteNameLocation.state != ''
                            )
                        )
                        .distinct()
                        .order_by('value')
                    ),
                    
                    # Countries - uses idx_site_locations_country index
                    db.execute(
                        select(func.lower(KitsaSiteNameLocation.country).label('value'))
                        .where(
                            and_(
                                KitsaSiteNameLocation.country.isnot(None),
                                KitsaSiteNameLocation.country != ''
                            )
                        )
                        .distinct()
                        .order_by('value')
                    ),
                    
                    # Cities - uses idx_site_locations_city index
                    db.execute(
                        select(func.lower(KitsaSiteNameLocation.city).label('value'))
                        .where(
                            and_(
                                KitsaSiteNameLocation.city.isnot(None),
                                KitsaSiteNameLocation.city != ''
                            )
                        )
                        .distinct()
                        .order_by('value')
                    )
                )
                
                return {
                    'zips': [row.value for row in queries[0].fetchall()],
                    'states': [row.value for row in queries[1].fetchall()],
                    'countries': [row.value for row in queries[2].fetchall()],
                    'cities': [row.value for row in queries[3].fetchall()]
                }
            
            # Prepare additional queries: organizations, site_tags, affiliated_groups distinct from KitsaSite, and team members
            orgs_query = select(Organization).where(Organization.is_profile_visible == True).order_by(Organization.name)

            site_tags_query = select(
                func.lower(func.unnest(KitsaSite.site_tags)).label('value')
            ).distinct().order_by('value')

            affiliated_groups_query = select(
                func.lower(func.unnest(KitsaSite.affiliated_groups)).label('value')
            ).distinct().order_by('value')

            team_members_query = select(
                User.id.label('id'),
                func.coalesce(User.name, User.email).label('name')
            ).join(
                SiteCurationTeamMember, SiteCurationTeamMember.user_id == User.id
            ).distinct().order_by('name')

            # Execute location, site_tags, affiliated_groups, team_members and orgs in parallel
            location_values, site_tags_result, affiliated_groups_result, team_members_result, orgs_result = await asyncio.gather(
                get_unique_location_values(),
                db.execute(site_tags_query),
                db.execute(affiliated_groups_query),
                db.execute(team_members_query),
                db.execute(orgs_query)
            )

            site_tags_values = [row.value for row in site_tags_result.fetchall()]
            affiliated_groups_values = [row.value for row in affiliated_groups_result.fetchall()]
            orgs_data = [
                {
                    "id": org.id,
                    "org_uq_id": org.org_uq_id,
                    "name": org.name,
                    "org_type": org.org_type.value,
                }
                for org in orgs_result.scalars().all()
            ]
            team_members = [
                {"id": row.id, "name": row.name}
                for row in team_members_result.fetchall()
            ]

            # Return lowercase values (most efficient, uses your indexes perfectly)
            output = {
                'tags': unique_tags,
                'zips': [zip_code.title() for zip_code in location_values['zips']],
                'states': [state.title() for state in location_values['states']],
                'countries': [country.title() for country in location_values['countries']],
                'cities': [city.title() for city in location_values['cities']],
                'site_tags': site_tags_values,
                'affiliated_groups': affiliated_groups_values,
                'team_members': team_members,
                'organizations': orgs_data
            }

        elif module == 'site_finder':
            # NOTE: Queries are intentionally run sequentially rather than via
            # asyncio.gather because SQLAlchemy async sessions are not safe for
            # concurrent use on a single connection — gather causes an
            # IllegalStateChangeError when close() races with _connection_for_bind().

            # Organizations (all_org_list) - only show publicly visible organizations
            orgs_result = await db.execute(
                select(Organization)
                .where(Organization.is_profile_visible == True)
                .order_by(Organization.name)
            )
            organizations = orgs_result.scalars().all()
            orgs_data = [
                {
                    "org_id": org.id,
                    "name": org.name,
                    "org_uq_id": org.org_uq_id,
                    "org_type": org.org_type.value,
                }
                for org in organizations
            ]

            # Site tags
            site_tags_result = await db.execute(
                select(func.lower(func.unnest(KitsaSite.site_tags)).label('value'))
                .distinct()
                .order_by('value')
            )
            site_tags_values = [row.value for row in site_tags_result.fetchall()]

            # Affiliated groups
            affiliated_groups_result = await db.execute(
                select(func.lower(func.unnest(KitsaSite.affiliated_groups)).label('value'))
                .distinct()
                .order_by('value')
            )
            affiliated_groups_values = [row.value for row in affiliated_groups_result.fetchall()]

            # Countries
            countries_result = await db.execute(
                select(func.lower(KitsaSiteNameLocation.country).label('value'))
                .where(and_(KitsaSiteNameLocation.country.isnot(None), KitsaSiteNameLocation.country != ''))
                .distinct()
                .order_by('value')
            )
            countries = [row.value.title() for row in countries_result.fetchall()]

            # Recruitment statuses — derived from model constants, no DB query needed.
            # Ordered by priority: Recruiting first, Terminated last.
            # Use .value to guarantee a plain str rather than a RecruitmentStatus enum member,
            # which can serialize as "RecruitmentStatus.RECRUITING" on Python <= 3.10.
            recruitment_statuses = [
                {"value": status.value, "label": StatusDisplayManager.get_display_text(status.value)}
                for status in SiteStatusManager.STATUS_PRIORITY
            ]

            output = {
                "organizations": orgs_data,
                "site_tags": site_tags_values,
                "affiliated_groups": affiliated_groups_values,
                "countries": countries,
                "recruitment_statuses": recruitment_statuses,
            }

        elif module == 'kitsa_admin_manage_pipelines':
            output = {
                'pipelines': get_pipeline_templates()
            }

        elif module == 'volunteers_dashboard':
            query_builder = VolunteerQueryBuilder()
            tags_query = select(
                func.unnest(MyVolunteers.tags).label('tag')
            ).where(
                MyVolunteers.org_id == form.active_org_id,
                MyVolunteers.tags.isnot(None)
            ).distinct()
            
            tags_result = await db.execute(tags_query)
            tags = [row[0] for row in tags_result.all() if row[0]]  # Filter out None/empty values
            
            # Query to get unique races from display_demographic_details JSONB field
            races_query = select(
                distinct(
                    func.jsonb_extract_path_text(
                        MyVolunteers.display_demographic_details,
                        'display_race'
                    )
                ).label('race')
            ).where(
                MyVolunteers.org_id == form.active_org_id,
                func.jsonb_extract_path_text(
                    MyVolunteers.display_demographic_details,
                    'display_race'
                ).isnot(None),
                func.jsonb_extract_path_text(
                    MyVolunteers.display_demographic_details,
                    'display_race'
                ) != ''
            )
            
            races_result = await db.execute(races_query)
            races = [row[0] for row in races_result.all() if row[0]]
            
            # Query to get unique ethnicities from display_demographic_details JSONB field
            ethnicities_query = select(
                distinct(
                    func.jsonb_extract_path_text(
                        MyVolunteers.display_demographic_details,
                        'display_ethnicity'
                    )
                ).label('ethnicity')
            ).where(
                MyVolunteers.org_id == form.active_org_id,
                func.jsonb_extract_path_text(
                    MyVolunteers.display_demographic_details,
                    'display_ethnicity'
                ).isnot(None),
                func.jsonb_extract_path_text(
                    MyVolunteers.display_demographic_details,
                    'display_ethnicity'
                ) != ''
            )
            
            ethnicities_result = await db.execute(ethnicities_query)
            ethnicities = [row[0] for row in ethnicities_result.all() if row[0]]
            
            # Sort all lists alphabetically for better UX
            output = {
                'tags': sorted(tags),
                'races': sorted(races),
                'ethnicities': sorted(ethnicities),
                'tables': query_builder.table_structure,
            }

        elif module == 'my_prescreenings_dashboard':
            if kitsa_admin:
                tags_query = select(
                    func.unnest(IESource.tags).label('tag')
                ).where(
                    IESource.tags.isnot(None)
                ).distinct()
            else:
                tags_query = select(
                    func.unnest(MyPreScreening.tags).label('tag')
                ).where(
                    MyPreScreening.org_id == form.active_org_id,
                    MyPreScreening.tags.isnot(None)
                ).distinct()

            tags_result = await db.execute(tags_query)
            tags = [row[0] for row in tags_result.all() if row[0]]  # Filter out None/empty values

            output = {
                'tags': tags,
                'status': [
                    {'value': status.value, 'label': status.value.replace('_', ' ').title()}
                    for status in PreScreeningStatus
                ]
            }

        elif module == 'trial_watch':
            # Tags: unnest the JSONB array at post_metadata -> 'data' -> 'tags'
            # only for trial_announcement posts that are not deleted.
            tags_query = (
                select(
                    func.jsonb_array_elements_text(
                        Post.post_metadata['data']['tags']
                    ).label('tag')
                )
                .where(
                    and_(
                        Post.post_type == PostType.TRIAL_ANNOUNCEMENT,
                        Post.is_deleted == False,
                        Post.post_metadata['data']['tags'].isnot(None)
                    )
                )
                .distinct()
            )

            # Categories: extract the scalar string at post_metadata -> 'data' -> 'category'
            # only for kitsa_announcement posts that are not deleted.
            categories_query = (
                select(
                    func.jsonb_extract_path_text(
                        Post.post_metadata, 'data', 'category'
                    ).label('category')
                )
                .where(
                    and_(
                        Post.post_type == PostType.KITSA_ANNOUNCEMENT,
                        Post.is_deleted == False,
                        func.jsonb_extract_path_text(
                            Post.post_metadata, 'data', 'category'
                        ).isnot(None),
                        func.jsonb_extract_path_text(
                            Post.post_metadata, 'data', 'category'
                        ) != ''
                    )
                )
                .distinct()
            )

            tags_result = await db.execute(tags_query)
            categories_result = await db.execute(categories_query)

            tags = sorted([row.tag for row in tags_result.fetchall() if row.tag])
            categories = sorted([row.category for row in categories_result.fetchall() if row.category])

            output = {
                'tags': tags,
                'categories': categories,
            }

        elif module == 'my_prescreening_volunteers':
            smartmatch_workflow, *_ = get_default_workflows()

            races_query = select(
                distinct(
                    func.jsonb_extract_path_text(
                        MyVolunteers.display_demographic_details,
                        'display_race'
                    )
                ).label('race')
            ).where(
                MyVolunteers.org_id == form.active_org_id,
                func.jsonb_extract_path_text(
                    MyVolunteers.display_demographic_details,
                    'display_race'
                ).isnot(None),
                func.jsonb_extract_path_text(
                    MyVolunteers.display_demographic_details,
                    'display_race'
                ) != ''
            )
            
            races_result = await db.execute(races_query)
            races = [row[0] for row in races_result.all() if row[0]]
            
            # Query to get unique ethnicities from display_demographic_details JSONB field
            ethnicities_query = select(
                distinct(
                    func.jsonb_extract_path_text(
                        MyVolunteers.display_demographic_details,
                        'display_ethnicity'
                    )
                ).label('ethnicity')
            ).where(
                MyVolunteers.org_id == form.active_org_id,
                func.jsonb_extract_path_text(
                    MyVolunteers.display_demographic_details,
                    'display_ethnicity'
                ).isnot(None),
                func.jsonb_extract_path_text(
                    MyVolunteers.display_demographic_details,
                    'display_ethnicity'
                ) != ''
            )
            
            ethnicities_result = await db.execute(ethnicities_query)
            ethnicities = [row[0] for row in ethnicities_result.all() if row[0]]

            tags_query = select(
                func.unnest(SmartMatchTrialVolunteerDetails.tags).label('tag')
            ).where(
                SmartMatchTrialVolunteerDetails.tags.isnot(None),
                SmartMatchTrialVolunteerDetails.org_id == form.active_org_id,
            ).distinct()

            if form.trial_id is not None:
                tags_query = tags_query.where(
                    SmartMatchTrialVolunteerDetails.trial_id == form.trial_id
                )

            tags_result = await db.execute(tags_query)
            tags = [row[0] for row in tags_result.all() if row[0]]

            output = {
                'smart_match_workflow': smartmatch_workflow['smart_match'],
                'tags': sorted(tags),
                'races': sorted(races),
                'ethnicities': sorted(ethnicities),
                'status': [{
                    'value': 'null', 'label': 'None',
                }] +
                [
                    {'value': status.value, 'label': status.value.replace('_', ' ').title()}
                    for status in SmartMatchStatus
                ]
            }

        return StandardResponse(
            status=ResponseStatus.SUCCESS,
            message="Filter values retrieved successfully",
            data=output
        )

    except HTTPException as he:
        # Re-raise HTTP exceptions (like validation errors)
        raise he
    except Exception as e:
        logger.error(f"Error in general filter values handler: {str(e)}")
        return StandardResponse(
            status=ResponseStatus.ERROR,
            message=f"Error retrieving filter values: {str(e)}",
            data=None
        )


if __name__ == "__main__":
    from common.utils.utils_test import test_handler

    request = GeneralFilterValuesForm(
        module="site_finder",
        kitsa_admin=False
    )

    result = test_handler(handler, request, stage='dev')
    print(result)
