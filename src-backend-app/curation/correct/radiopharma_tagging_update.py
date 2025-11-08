"""
Step 2: Update Script for Radiopharma Site Tagging
This script applies the changes identified in the analysis step.

Usage:
    python radiopharma_tagging_update.py
"""
import logging
from sqlalchemy import select, func, and_, or_, update
from typing import Set

from common.db.dependencies import DBSession
from common.sqlalchemy_models.sites.site import KitsaSite, KitsaCtGovSiteMapping
from common.sqlalchemy_models.ctgov_clone import Keywords
from radiopharma_keywords import get_radiopharma_keywords

logger = logging.getLogger(__name__)


async def find_sites_with_radiopharma_keywords(db) -> Set[str]:
    """
    Find all Kitsa sites that have conducted trials matching radiopharma keywords.
    Returns a set of kitsa_ids.
    
    Relationship chain:
    KitsaSite -> KitsaCtGovSiteMapping -> Facilities (via ctgov_facility_id) 
              -> Keywords (via nct_id from Facilities)
    """
    keywords = get_radiopharma_keywords()
    
    logger.info(f"Searching for sites with {len(keywords)} radiopharma keywords...")
    
    # Import Facilities model
    from common.sqlalchemy_models.ctgov_clone import Facilities
    
    # Query to find sites with matching keywords through the chain:
    # KitsaSite -> KitsaCtGovSiteMapping -> Facilities -> Keywords (via nct_id)
    # Use exact match (case-insensitive) instead of partial match
    query = (
        select(KitsaSite.kitsa_id)
        .distinct()
        .join(KitsaCtGovSiteMapping, KitsaSite.id == KitsaCtGovSiteMapping.site_id)
        .join(Facilities, KitsaCtGovSiteMapping.ctgov_facility_id == Facilities.id)
        .join(
            Keywords,
            and_(
                Facilities.nct_id == Keywords.nct_id,
                or_(*[func.lower(Keywords.downcase_name) == keyword for keyword in keywords])
            )
        )
    )
    
    result = await db.execute(query)
    site_ids = set(row[0] for row in result.fetchall())
    
    logger.info(f"Found {len(site_ids)} sites with radiopharma keywords")
    return site_ids


async def get_currently_tagged_sites(db) -> Set[str]:
    """
    Find all sites currently tagged with 'radiopharma'.
    Returns a set of kitsa_ids.
    """
    query = select(KitsaSite.kitsa_id).where(
        func.array_position(KitsaSite.site_tags, 'radiopharma') != None
    )
    
    result = await db.execute(query)
    site_ids = set(row[0] for row in result.fetchall())
    
    logger.info(f"Found {len(site_ids)} sites currently tagged with 'radiopharma'")
    return site_ids


async def add_radiopharma_tag(db, kitsa_ids: Set[str]) -> int:
    """
    Add 'radiopharma' tag to sites that don't have it.
    Uses array_append to add the tag.
    """
    if not kitsa_ids:
        logger.info("No sites to add tag to")
        return 0
    
    # Use PostgreSQL array_append function to add the tag
    stmt = (
        update(KitsaSite)
        .where(KitsaSite.kitsa_id.in_(kitsa_ids))
        .values(site_tags=func.array_append(KitsaSite.site_tags, 'radiopharma'))
    )
    
    result = await db.execute(stmt)
    count = result.rowcount
    
    logger.info(f"Added 'radiopharma' tag to {count} sites")
    return count


async def remove_radiopharma_tag(db, kitsa_ids: Set[str]) -> int:
    """
    Remove 'radiopharma' tag from sites.
    Uses array_remove to remove the tag.
    """
    if not kitsa_ids:
        logger.info("No sites to remove tag from")
        return 0
    
    # Use PostgreSQL array_remove function to remove the tag
    stmt = (
        update(KitsaSite)
        .where(KitsaSite.kitsa_id.in_(kitsa_ids))
        .values(site_tags=func.array_remove(KitsaSite.site_tags, 'radiopharma'))
    )
    
    result = await db.execute(stmt)
    count = result.rowcount
    
    logger.info(f"Removed 'radiopharma' tag from {count} sites")
    return count


async def update_radiopharma_tagging(request, db: DBSession):
    """
    Main update function that applies the tagging changes.
    """
    logger.info("=" * 80)
    logger.info("RADIOPHARMA SITE TAGGING UPDATE")
    logger.info("=" * 80)
    
    try:
        # Step 1: Find sites that should have radiopharma tag (based on keywords)
        sites_with_keywords = await find_sites_with_radiopharma_keywords(db)
        
        # Step 2: Find sites currently tagged with radiopharma
        currently_tagged = await get_currently_tagged_sites(db)
        
        # Step 3: Calculate differences
        sites_to_add = sites_with_keywords - currently_tagged
        sites_to_remove = currently_tagged - sites_with_keywords
        sites_to_keep = sites_with_keywords & currently_tagged
        
        print("\n")
        print("=" * 80)
        print("UPDATE SUMMARY")
        print("=" * 80)
        print(f"Sites with radiopharma keywords: {len(sites_with_keywords)}")
        print(f"Currently tagged sites: {len(currently_tagged)}")
        print(f"Sites to ADD tag: {len(sites_to_add)}")
        print(f"Sites to REMOVE tag: {len(sites_to_remove)}")
        print(f"Sites to KEEP tag: {len(sites_to_keep)}")
        print()
        
        # Confirm before proceeding
        response = input("Do you want to proceed with these changes? (yes/no): ")
        if response.lower() not in ['yes', 'y']:
            print("Update cancelled.")
            return
        
        # Step 4: Apply changes
        print("\nApplying changes...")
        
        added_count = await add_radiopharma_tag(db, sites_to_add)
        removed_count = await remove_radiopharma_tag(db, sites_to_remove)
        
        # Commit the transaction
        await db.commit()
        
        print("\n")
        print("=" * 80)
        print("UPDATE COMPLETED SUCCESSFULLY")
        print("=" * 80)
        print(f"Added 'radiopharma' tag to: {added_count} sites")
        print(f"Removed 'radiopharma' tag from: {removed_count} sites")
        print(f"Kept 'radiopharma' tag on: {len(sites_to_keep)} sites")
        print()
        
        # Verify the changes
        print("Verifying changes...")
        new_tagged = await get_currently_tagged_sites(db)
        print(f"Total sites now tagged with 'radiopharma': {len(new_tagged)}")
        
        if new_tagged == sites_with_keywords:
            print("✓ Verification successful! All sites are correctly tagged.")
        else:
            print("⚠ Warning: Verification mismatch. Please review the results.")
            print(f"  Expected: {len(sites_with_keywords)}")
            print(f"  Actual: {len(new_tagged)}")
        
        print("=" * 80)
        
    except Exception as e:
        await db.rollback()
        logger.error(f"Error during update: {str(e)}")
        print(f"\n❌ Update failed: {str(e)}")
        print("All changes have been rolled back.")
        raise


if __name__ == "__main__":
    from common.utils.utils_test import test_handler
    
    # Dummy request - this handler doesn't need a request object
    class DummyRequest:
        pass
    
    request = DummyRequest()
    
    print("\n")
    print("=" * 80)
    print("Running Radiopharma Site Tagging Update")
    print("=" * 80)
    print("⚠️  WARNING: This will modify the database!")
    print()
    
    result = test_handler(update_radiopharma_tagging, request, stage='prd')
    print("\n✓ Update complete!")
