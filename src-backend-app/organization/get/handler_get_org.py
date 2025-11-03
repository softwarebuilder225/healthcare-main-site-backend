import logging
from fastapi import HTTPException, status
from sqlalchemy.future import select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy import and_

from common.db.dependencies import DBSession
from common.models.api_models import StandardResponse, ResponseStatus
from common.sqlalchemy_models.user.org import Organization, OrganizationMember
from common.sqlalchemy_models.user.user import User
from common.sqlalchemy_models.sites.site import KitsaSite, OrganizationSiteAssociation, KitsaSiteNameLocation, SiteMedia, KitsaSiteContact
from common.sqlalchemy_models.sites.metrics import SiteStatistics
from common.sqlalchemy_models.sites.helpers import SiteConditions, SiteSponsors
from common.utils.config_settings import get_settings

# Set up logging
logger = logging.getLogger(__name__)

async def handler(org_id: int, db: DBSession):
    """
    Get organization information including associated sites and apps.
    """
    try:
        settings = get_settings()
        
        # Get organization
        org_query = select(Organization).where(Organization.id == org_id)
        org_result = await db.execute(org_query)
        org = org_result.scalars().first()
        
        if not org:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Organization with ID {org_id} not found"
            )
        
        # Get associated sites via OrganizationSiteAssociation
        sites_query = select(
            KitsaSite.id,
            KitsaSite.kitsa_id,
            KitsaSite.profile_id,
            KitsaSite.organization_type,
            KitsaSite.is_verified,
            KitsaSite.is_active,
            KitsaSite.is_ehr_connected,
            KitsaSite.is_parent,
            KitsaSite.profile_completion,
            KitsaSite.profile_photo_original_url,
            KitsaSite.profile_photo_thumbnail_url,
            KitsaSite.profile_photo_medium_url,
            OrganizationSiteAssociation.tags,
            OrganizationSiteAssociation.notes
        ).join(
            OrganizationSiteAssociation,
            OrganizationSiteAssociation.site_id == KitsaSite.id
        ).where(
            OrganizationSiteAssociation.org_id == org_id
        )
        
        sites_result = await db.execute(sites_query)
        site_rows = sites_result.all()
        sites_data = []
        site_ids = [r.id for r in site_rows]

        # Batch fetch site contact, stats, locations, media, conditions, sponsors
        contact_map = {}
        stats_map = {}
        locations_map = {}
        media_map = {}
        conditions_map = {}
        sponsors_map = {}

        if site_ids:
            contacts_q = select(KitsaSiteContact).where(KitsaSiteContact.site_id.in_(site_ids))
            contacts = (await db.execute(contacts_q)).scalars().all()
            for c in contacts:
                contact_map[c.site_id] = c

            stats_q = select(SiteStatistics).where(SiteStatistics.site_id.in_(site_ids))
            stats = (await db.execute(stats_q)).scalars().all()
            for s in stats:
                stats_map[s.site_id] = s

            loc_q = select(KitsaSiteNameLocation).where(KitsaSiteNameLocation.site_id.in_(site_ids))
            locs = (await db.execute(loc_q)).scalars().all()
            for l in locs:
                locations_map.setdefault(l.site_id, []).append({
                    "name": l.name,
                    "address": l.address,
                    "address2": l.address2,
                    "city": l.city,
                    "state": l.state,
                    "zip": l.zip,
                    "country": l.country,
                    "latitude": float(l.latitude) if l.latitude is not None else None,
                    "longitude": float(l.longitude) if l.longitude is not None else None,
                    "is_primary": l.is_primary,
                })

            media_q = select(SiteMedia).where(SiteMedia.site_id.in_(site_ids)).order_by(
                SiteMedia.is_primary.desc(),
                SiteMedia.media_order.asc()
            )
            medias = (await db.execute(media_q)).scalars().all()
            for m in medias:
                media_map.setdefault(m.site_id, []).append({
                    "photo_id": m.media_order if m.media_order is not None else m.id,
                    "media_type": str(m.media_type),
                    "title": m.title or "Untitled",
                    "description": m.description,
                    "url": settings.s3_key_to_datastore_url(m.url) if m.url else None,
                    "thumbnail_url": settings.s3_key_to_datastore_url(m.thumbnail_url) if m.thumbnail_url else None,
                    "medium_url": settings.s3_key_to_datastore_url(m.medium_url) if m.medium_url else None,
                    "is_primary": m.is_primary or False,
                    "source": m.source,
                    "upload_date": m.source_timestamp.isoformat() if m.source_timestamp else None,
                    "file_metadata": m.file_metadata or {}
                })

            cond_q = select(SiteConditions.condition_name, SiteConditions.trial_count, SiteConditions.site_id).where(SiteConditions.site_id.in_(site_ids))
            conds = (await db.execute(cond_q)).all()
            for condition_name, trial_count, site_id_val in conds:
                conditions_map.setdefault(site_id_val, []).append({
                    "condition_name": condition_name,
                    "trial_count": trial_count,
                })

            sponsor_q = select(SiteSponsors.sponsor_name, SiteSponsors.trial_count, SiteSponsors.site_id).where(SiteSponsors.site_id.in_(site_ids))
            spons = (await db.execute(sponsor_q)).all()
            for sponsor_name, trial_count, site_id_val in spons:
                sponsors_map.setdefault(site_id_val, []).append({
                    "sponsor_name": sponsor_name,
                    "trial_count": trial_count,
                })

        for site_row in site_rows:
            site_contact = contact_map.get(site_row.id)
            site_stats = stats_map.get(site_row.id)
            site_locations = locations_map.get(site_row.id, [])
            site_media = media_map.get(site_row.id, [])
            site_conditions = conditions_map.get(site_row.id, [])
            site_sponsors = sponsors_map.get(site_row.id, [])

            site_dict = {
                "id": site_row.id,
                "kitsa_id": site_row.kitsa_id,
                "profile_id": site_row.profile_id,
                "organization_type": site_row.organization_type.value if site_row.organization_type else None,
                "is_verified": site_row.is_verified,
                "is_active": site_row.is_active,
                "is_ehr_connected": site_row.is_ehr_connected,
                "is_parent": site_row.is_parent,
                "profile_completion": float(site_row.profile_completion) if site_row.profile_completion else 0.0,
                "profile_photo_original_url": (
                    settings.s3_key_to_datastore_url(site_row.profile_photo_original_url)
                    if site_row.profile_photo_original_url else None
                ),
                "profile_photo_thumbnail_url": (
                    settings.s3_key_to_datastore_url(site_row.profile_photo_thumbnail_url)
                    if site_row.profile_photo_thumbnail_url else None
                ),
                "profile_photo_medium_url": (
                    settings.s3_key_to_datastore_url(site_row.profile_photo_medium_url)
                    if site_row.profile_photo_medium_url else None
                ),
                # "tags": site_row.tags or [],
                # "notes": site_row.notes,
                # "contact": {
                #     "website_url": getattr(site_contact, 'website_url', None),
                #     "phone": getattr(site_contact, 'phone', None),
                #     "email": getattr(site_contact, 'email', None),
                #     "primary_contact_info": getattr(site_contact, 'primary_contact_info', None),
                #     "secondary_contact_info": getattr(site_contact, 'secondary_contact_info', None)
                # } if site_contact else None,
                "statistics": ({
                    # "active_trials_count": site_stats.active_trials_count,
                    "recruiting_trials_count": site_stats.recruiting_trials_count,
                    # "completed_trials_count": site_stats.completed_trials_count,
                    "total_trials_count": site_stats.total_trials_count,
                    "unique_sponsors_count": site_stats.unique_sponsors_count,
                    "unique_conditions_count": site_stats.unique_conditions_count,
                    # "total_patients": site_stats.total_patients,
                    # "total_enrolled_patients": site_stats.total_enrolled_patients,
                    # "total_screened_patients": site_stats.total_screened_patients,
                    # "avg_enrollment_rate": float(site_stats.avg_enrollment_rate) if site_stats.avg_enrollment_rate else None,
                    # "avg_screening_failure_rate": float(site_stats.avg_screening_failure_rate) if site_stats.avg_screening_failure_rate else None,
                    # "avg_retention_rate": float(site_stats.avg_retention_rate) if site_stats.avg_retention_rate else None
                } if site_stats else None),
                "locations": site_locations,
                "media": site_media,
                "conditions": site_conditions,
                "sponsors": site_sponsors,
            }
            sites_data.append(site_dict)
        
        # # Get organization members
        # members_query = select(
        #     User.id,
        #     User.name,
        #     User.email,
        #     User.is_email_verified,
        #     User.profile_photo_thumbnail_url,
        #     OrganizationMember.role,
        #     OrganizationMember.is_active,
        #     OrganizationMember.permissions
        # ).join(
        #     OrganizationMember,
        #     OrganizationMember.user_id == User.id
        # ).where(
        #     OrganizationMember.org_id == org_id
        # )
        
        # members_result = await db.execute(members_query)
        # members_data = []
        # for member_row in members_result.all():
        #     member_dict = {
        #         "user_id": member_row.id,
        #         "name": member_row.name,
        #         "email": member_row.email,
        #         "is_email_verified": member_row.is_email_verified,
        #         "profile_photo_thumbnail_url": (
        #             settings.s3_key_to_datastore_url(member_row.profile_photo_thumbnail_url)
        #             if member_row.profile_photo_thumbnail_url else None
        #         ),
        #         "role": member_row.role.value if member_row.role else None,
        #         "is_active": member_row.is_active,
        #         "permissions": member_row.permissions or {}
        #     }
        #     members_data.append(member_dict)
        
        # Build organization response
        org_data = {
            "id": org.id,
            "org_uq_id": org.org_uq_id,
            "name": org.name,
            "org_type": org.org_type.value,
            "description": org.description,
            "website": org.website,
            "phone": org.phone,
            "email": org.email,
            "logo_url": (
                settings.s3_key_to_datastore_url(org.profile_photo_thumbnail_url)
                if org.profile_photo_thumbnail_url else None
            ),
            "address": {
                "address1": org.address1,
                "address2": org.address2,
                "city": org.city,
                "state": org.state,
                "postal_code": org.postal_code,
                "country": org.country
            },
            "sites": sites_data,
            # "members": members_data,
            "sites_count": len(sites_data),
            # "members_count": len(members_data)
        }
        
        return StandardResponse(
            status=ResponseStatus.SUCCESS,
            message="Organization information retrieved successfully",
            data=org_data
        )
        
    except SQLAlchemyError as dbe:
        logger.error(f"Database error getting organization: {str(dbe)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Database error occurred while getting organization information"
        )
    except Exception as e:
        if isinstance(e, HTTPException):
            raise
        logger.error(f"Unexpected error getting organization: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="An error occurred while getting organization information"
        )

if __name__ == "__main__":
    from common.utils.utils_test import test_handler
    org_id = 1
    result = test_handler(handler, org_id, stage='dev')
    print(result)

