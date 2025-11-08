"""
Step 1: Analysis Script for Radiopharma Site Tagging
This script analyzes the current state and proposed changes without making any modifications.

Usage:
    python radiopharma_tagging_analysis.py
"""
import logging
from sqlalchemy import select, func, and_, or_
from sqlalchemy.orm import selectinload
from typing import Set, Dict, List, Tuple
from datetime import datetime
import pandas as pd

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


async def get_site_details_with_keywords(db, kitsa_ids: List[str]) -> Dict[str, Dict]:
    """
    Get detailed information about sites including matched keywords.
    """
    if not kitsa_ids:
        return {}
    
    from common.sqlalchemy_models.ctgov_clone import Facilities
    
    # Get site basic information
    query = (
        select(KitsaSite)
        .where(KitsaSite.kitsa_id.in_(kitsa_ids))
        .options(selectinload(KitsaSite.locations))
    )
    
    result = await db.execute(query)
    sites = result.scalars().all()
    
    site_details = {}
    radiopharma_keywords = get_radiopharma_keywords()
    
    for site in sites:
        primary_location = next((loc for loc in site.locations if loc.is_primary), None)
        if not primary_location and site.locations:
            primary_location = site.locations[0]
        
        # Get matched keywords for this site
        # Use exact match (case-insensitive) instead of partial match
        keyword_query = (
            select(Keywords.name, Keywords.nct_id)
            .distinct()
            .join(Facilities, Keywords.nct_id == Facilities.nct_id)
            .join(KitsaCtGovSiteMapping, Facilities.id == KitsaCtGovSiteMapping.ctgov_facility_id)
            .join(KitsaSite, KitsaCtGovSiteMapping.site_id == KitsaSite.id)
            .where(
                and_(
                    KitsaSite.kitsa_id == site.kitsa_id,
                    or_(*[func.lower(Keywords.downcase_name) == keyword for keyword in radiopharma_keywords])
                )
            )
        )
        
        keyword_result = await db.execute(keyword_query)
        matched_keywords = keyword_result.fetchall()
        
        # Organize keywords and trials
        keyword_set = set()
        nct_ids = set()
        for keyword_name, nct_id in matched_keywords:
            keyword_set.add(keyword_name)
            nct_ids.add(nct_id)
        
        site_details[site.kitsa_id] = {
            'kitsa_id': site.kitsa_id,
            'name': primary_location.name if primary_location else 'N/A',
            'city': primary_location.city if primary_location else 'N/A',
            'state': primary_location.state if primary_location else 'N/A',
            'country': primary_location.country if primary_location else 'N/A',
            'current_tags': site.site_tags or [],
            'matched_keywords': sorted(keyword_set),
            'matched_keyword_count': len(keyword_set),
            'trial_count': len(nct_ids),
            'trial_nct_ids': sorted(nct_ids)
        }
    
    return site_details


async def get_site_details(db, kitsa_ids: List[str]) -> Dict[str, Dict]:
    """
    Get basic site information for reporting (without keyword matching).
    """
    if not kitsa_ids:
        return {}
    
    query = (
        select(KitsaSite)
        .where(KitsaSite.kitsa_id.in_(kitsa_ids))
        .options(selectinload(KitsaSite.locations))
    )
    
    result = await db.execute(query)
    sites = result.scalars().all()
    
    site_details = {}
    for site in sites:
        primary_location = next((loc for loc in site.locations if loc.is_primary), None)
        if not primary_location and site.locations:
            primary_location = site.locations[0]
        
        site_details[site.kitsa_id] = {
            'kitsa_id': site.kitsa_id,
            'name': primary_location.name if primary_location else 'N/A',
            'city': primary_location.city if primary_location else 'N/A',
            'state': primary_location.state if primary_location else 'N/A',
            'current_tags': site.site_tags or []
        }
    
    return site_details


async def analyze_radiopharma_tagging(request, db: DBSession):
    """
    Main analysis function that compares current state with proposed changes.
    """
    logger.info("=" * 80)
    logger.info("RADIOPHARMA SITE TAGGING ANALYSIS")
    logger.info("=" * 80)
    
    # Step 1: Find sites that should have radiopharma tag (based on keywords)
    sites_with_keywords = await find_sites_with_radiopharma_keywords(db)
    
    # Step 2: Find sites currently tagged with radiopharma
    currently_tagged = await get_currently_tagged_sites(db)
    
    # Step 3: Calculate differences
    sites_to_add = sites_with_keywords - currently_tagged
    sites_to_remove = currently_tagged - sites_with_keywords
    sites_to_keep = sites_with_keywords & currently_tagged
    
    # Step 4: Get detailed information (basic info for console)
    all_affected_sites = list(sites_to_add | sites_to_remove | sites_to_keep)
    site_details = await get_site_details(db, all_affected_sites)
    
    # Step 5: Get detailed information with keywords for Excel export
    sites_to_export = list(sites_to_add | sites_to_remove)
    if sites_to_export:
        logger.info("Fetching detailed keyword matches for Excel export...")
        detailed_site_info = await get_site_details_with_keywords(db, sites_to_export)
    
    # Step 5: Generate report
    print("\n")
    print("=" * 80)
    print("SUMMARY")
    print("=" * 80)
    print(f"Total sites with radiopharma keywords: {len(sites_with_keywords)}")
    print(f"Currently tagged sites: {len(currently_tagged)}")
    print(f"Sites to ADD tag: {len(sites_to_add)}")
    print(f"Sites to REMOVE tag: {len(sites_to_remove)}")
    print(f"Sites to KEEP tag: {len(sites_to_keep)}")
    print()
    
    # Report sites to add
    if sites_to_add:
        print("=" * 80)
        print(f"SITES TO ADD 'radiopharma' TAG ({len(sites_to_add)} sites)")
        print("=" * 80)
        for kitsa_id in sorted(sites_to_add):
            details = site_details.get(kitsa_id, {})
            kid = details.get('kitsa_id', kitsa_id) or kitsa_id
            name = details.get('name') or 'N/A'
            city = details.get('city') or 'N/A'
            state = details.get('state') or 'N/A'
            print(f"  {kid:<15} | {name:<40} | {city:<20} | {state:<5}")
        print()
    
    # Report sites to remove
    if sites_to_remove:
        print("=" * 80)
        print(f"SITES TO REMOVE 'radiopharma' TAG ({len(sites_to_remove)} sites)")
        print("=" * 80)
        for kitsa_id in sorted(sites_to_remove):
            details = site_details.get(kitsa_id, {})
            kid = details.get('kitsa_id', kitsa_id) or kitsa_id
            name = details.get('name') or 'N/A'
            city = details.get('city') or 'N/A'
            state = details.get('state') or 'N/A'
            print(f"  {kid:<15} | {name:<40} | {city:<20} | {state:<5}")
        print()
    
    # Report sites to keep
    if sites_to_keep:
        print("=" * 80)
        print(f"SITES TO KEEP 'radiopharma' TAG ({len(sites_to_keep)} sites)")
        print("=" * 80)
        print(f"These {len(sites_to_keep)} sites are correctly tagged and will not be modified.")
        print()
    
    # Final summary
    print("=" * 80)
    print("NEXT STEPS")
    print("=" * 80)
    print("Review the changes above. If everything looks correct:")
    print("1. Run: python radiopharma_tagging_update.py")
    print("   This will apply the changes to the database.")
    print()
    print("If you need to modify the keywords:")
    print("1. Edit: radiopharma_keywords.py")
    print("2. Run this analysis script again")
    print("=" * 80)
    
    # Step 6: Export to Excel
    if sites_to_export:
        print("\n")
        print("=" * 80)
        print("EXPORTING DETAILED RESULTS TO EXCEL")
        print("=" * 80)
        
        # Prepare data for Excel
        excel_data = []
        for kitsa_id in sorted(sites_to_export):
            details = detailed_site_info.get(kitsa_id, {})
            
            # Determine action
            if kitsa_id in sites_to_add:
                action = "ADD"
            elif kitsa_id in sites_to_remove:
                action = "REMOVE"
            else:
                action = "UNKNOWN"
            
            excel_data.append({
                'Action': action,
                'Kitsa ID': details.get('kitsa_id', kitsa_id),
                'Site Name': details.get('name', 'N/A'),
                'City': details.get('city', 'N/A'),
                'State': details.get('state', 'N/A'),
                'Country': details.get('country', 'N/A'),
                'Current Tags': ', '.join(details.get('current_tags', [])),
                'Matched Keyword Count': details.get('matched_keyword_count', 0),
                'Trial Count': details.get('trial_count', 0),
                'Matched Keywords': '; '.join(details.get('matched_keywords', [])),
                'Trial NCT IDs': '; '.join(details.get('trial_nct_ids', []))
            })
        
        # Create DataFrame
        df = pd.DataFrame(excel_data)
        
        # Generate filename with timestamp
        timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
        filename = f"radiopharma_tagging_analysis_{timestamp}.xlsx"
        
        # Export to Excel
        df.to_excel(filename, index=False, sheet_name='Radiopharma Sites')
        
        print(f"✓ Exported {len(excel_data)} sites to: {filename}")
        print()
        print("Excel columns:")
        print("  - Action: ADD or REMOVE")
        print("  - Kitsa ID, Site Name, City, State, Country")
        print("  - Current Tags: Existing tags on the site")
        print("  - Matched Keyword Count: Number of unique radiopharma keywords found")
        print("  - Trial Count: Number of trials with radiopharma keywords")
        print("  - Matched Keywords: List of all keywords that matched")
        print("  - Trial NCT IDs: List of trial IDs with radiopharma keywords")
        print("=" * 80)
    
    return {
        'sites_with_keywords': sites_with_keywords,
        'currently_tagged': currently_tagged,
        'sites_to_add': sites_to_add,
        'sites_to_remove': sites_to_remove,
        'sites_to_keep': sites_to_keep,
        'excel_exported': len(sites_to_export) > 0 if sites_to_export else False
    }


if __name__ == "__main__":
    from common.utils.utils_test import test_handler
    
    # Dummy request - this handler doesn't need a request object
    class DummyRequest:
        pass
    
    request = DummyRequest()
    
    print("\n")
    print("=" * 80)
    print("Running Radiopharma Site Tagging Analysis")
    print("=" * 80)
    print("This will analyze sites without making any changes to the database.")
    print()
    
    result = test_handler(analyze_radiopharma_tagging, request, stage='prd')
    print("\n✓ Analysis complete!")
