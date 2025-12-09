"""
Smart Match Demo Data Loader - Async Version

Loads demo smart match data from Excel files into the new database schema.
Assigns volunteers to trials ensuring no duplicates on unique constraints.

Usage:
    from add_demo_smartmatch_data import load_smartmatch_demo_data
    
    stats = await load_smartmatch_demo_data(
        session=db_session,
        org_id=1,
        num_volunteers=10,
        sm_file='demo_smart_match.xlsx',
        smd_file='demo_smart_match_detail.xlsx'
    )
"""

import os
import asyncio
import logging
from typing import Dict, Any, Optional
import pandas as pd
from sqlalchemy import select, delete
from sqlalchemy.ext.asyncio import AsyncSession

from common.db.direct_async_db_connect import direct_async_db_connect, get_db_session
from common.sqlalchemy_models.smart_match.pre_screening import (
    MyPreScreening, PreScreeningTrialInfo, PreScreeningStatus
)
from common.sqlalchemy_models.smart_match.ie import IESource
from common.sqlalchemy_models.smart_match.smart_match import (
    SmartMatch, SmartMatchDetails, SmartMatchStatus,
    SmartMatchFacility, SmartMatchTrialVolunteerDetails
)
from common.sqlalchemy_models.ehr.patschema import MyVolunteers, MyVolunteersAddress

logger = logging.getLogger(__name__)


async def load_smartmatch_demo_data(
    session: AsyncSession,
    org_id: int = 1,
    num_volunteers: Optional[int] = None,
    sm_file: str = 'demo_smart_match.xlsx',
    smd_file: str = 'demo_smart_match_detail.xlsx',
    clean_existing: bool = True
) -> Dict[str, Any]:
    """
    Load demo smart match data from Excel files.
    
    Args:
        session: AsyncSession database session
        org_id: Organization ID to load data for
        num_volunteers: Number of volunteers to use (None = all volunteers in org)
        sm_file: Path to smart match Excel file
        smd_file: Path to smart match details Excel file
        clean_existing: Whether to delete existing data before loading
        
    Returns:
        Dictionary with statistics about loaded data
    """
    logger.info(f"Loading smart match demo data for org_id={org_id}")
    
    # Load Excel data
    df_sm = pd.read_excel(sm_file).fillna('')
    df_smd = pd.read_excel(smd_file).fillna('')
    logger.info(f"Loaded {len(df_sm)} smart match records, {len(df_smd)} detail records")
    
    # Get volunteers from the organization
    query = select(MyVolunteers.id).where(MyVolunteers.org_id == org_id)
    if num_volunteers:
        query = query.limit(num_volunteers)
    
    result = await session.execute(query)
    volunteer_ids = [row[0] for row in result.all()]
    
    if not volunteer_ids:
        raise ValueError(f"No volunteers found for org_id {org_id}")
    
    logger.info(f"Found {len(volunteer_ids)} volunteers")
    
    # Clean existing data if requested
    if clean_existing:
        logger.info("Cleaning existing smart match data...")
        
        await session.execute(
            delete(SmartMatchDetails).where(
                SmartMatchDetails.org_id == org_id,
                SmartMatchDetails.volunteer_id.in_(volunteer_ids)
            )
        )
        
        await session.execute(
            delete(SmartMatchStatus).where(
                SmartMatchStatus.org_id == org_id,
                SmartMatchStatus.volunteer_id.in_(volunteer_ids)
            )
        )
        
        await session.execute(
            delete(SmartMatchFacility).where(
                SmartMatchFacility.org_id == org_id,
                SmartMatchFacility.volunteer_id.in_(volunteer_ids)
            )
        )
        
        await session.execute(
            delete(SmartMatchTrialVolunteerDetails).where(
                SmartMatchTrialVolunteerDetails.org_id == org_id,
                SmartMatchTrialVolunteerDetails.volunteer_id.in_(volunteer_ids)
            )
        )
        
        await session.execute(
            delete(SmartMatch).where(
                SmartMatch.org_id == org_id,
                SmartMatch.volunteer_id.in_(volunteer_ids)
            )
        )
        
        logger.info("Existing data cleaned")
    
    # Create prescreenings for each unique trial
    prescreening_map = {}  # nct_id -> prescreening_id
    unique_trials = df_sm[['nct_id', 'eligibility_version_id']].drop_duplicates()
    
    for _, trial_row in unique_trials.iterrows():
        nct_id = trial_row['nct_id']

        if not nct_id:
            continue

        try:
            version_id = int(trial_row['eligibility_version_id'])
        except Exception as e:
            logger.error(f"Error parsing version_id for {nct_id}: {e}")
            continue

        # Check if prescreening exists
        query = select(MyPreScreening).where(
            MyPreScreening.org_id == org_id,
            MyPreScreening.trial_identifier == nct_id
        )
        result = await session.execute(query)
        existing = result.scalar_one_or_none()
        
        if existing:
            prescreening_map[nct_id] = existing.id
        else:
            # Create IE Source first
            ie_source = IESource(
                trial_id=nct_id,
                version_id=version_id,
                version_name=f"v{version_id}",
                source="Demo Source",
                split_yn=True,
                query_mapped_yn=True,
                query_registered_yn=True,
                query_dnf_yn=True,
                criteria_final_yn=True,
                interim_yn=True,
                status={},
                criteria="",
            )
            session.add(ie_source)
            await session.flush()
            
            # Create new prescreening
            prescreening = MyPreScreening(
                pre_screening_uq_id=MyPreScreening.generate_pre_screening_id(),
                org_id=org_id,
                trial_identifier=nct_id,
                trial_id_ie_source=ie_source.id,
                protocol_version_name=f"v{version_id}",
                status=PreScreeningStatus.IN_PROGRESS
            )
            session.add(prescreening)
            await session.flush()

            # Create trial info
            trial_info = PreScreeningTrialInfo(
                trial_id=prescreening.id,
                trial_title=f"Demo Trial {nct_id}",
                conditions=["Demo Condition"],
                sponsors=["Demo Sponsor"]
            )
            session.add(trial_info)
            prescreening_map[nct_id] = prescreening.id
    
    await session.flush()
    logger.info(f"Created/found {len(prescreening_map)} prescreenings")
    
    # Create consistent mapping from old volunteer IDs to new volunteer IDs per trial
    # This ensures all records for the same old volunteer map to the same new volunteer
    # Key: (trial_id, old_volunteer_id), Value: new_volunteer_id
    volunteer_mapping = {}
    
    # Group by trial and get unique old volunteer IDs per trial
    for nct_id in df_sm['nct_id'].unique():
        trial_id = prescreening_map.get(nct_id)
        if not trial_id:
            continue
        
        # Get unique old volunteer IDs for this trial (handle mixed types)
        trial_records = df_sm[df_sm['nct_id'] == nct_id]
        old_volunteer_ids = []
        
        for old_vid in trial_records['volunteer_id'].dropna().unique():
            try:
                # Try to convert to int or keep as string
                if isinstance(old_vid, (int, float)):
                    old_volunteer_ids.append(int(old_vid))
                else:
                    old_volunteer_ids.append(str(old_vid))
            except:
                old_volunteer_ids.append(str(old_vid))
        
        # Sort for consistent mapping
        old_volunteer_ids = sorted(old_volunteer_ids, key=lambda x: str(x))
        
        # Map each old volunteer ID to a new volunteer ID (cycling through available volunteers)
        for i, old_vid in enumerate(old_volunteer_ids):
            new_vid = volunteer_ids[i % len(volunteer_ids)]
            volunteer_mapping[(trial_id, old_vid)] = new_vid
    
    logger.info(f"Created {len(volunteer_mapping)} volunteer mappings across trials")
    
    # Add smart match records - use consistent mapping
    sm_count = 0
    processed_combinations = set()  # Track (org_id, volunteer_id, trial_id)
    
    for _, row in df_sm.iterrows():
        nct_id = row['nct_id']
        trial_id = prescreening_map.get(nct_id)
        
        if not trial_id or pd.isna(row['volunteer_id']):
            continue
        
        # Get old volunteer ID (handle mixed types)
        try:
            if isinstance(row['volunteer_id'], (int, float)):
                old_vid = int(row['volunteer_id'])
            else:
                old_vid = str(row['volunteer_id'])
        except:
            old_vid = str(row['volunteer_id'])
        
        # Get mapped volunteer ID
        volunteer_id = volunteer_mapping.get((trial_id, old_vid))
        if not volunteer_id:
            continue
        
        # Check if this combination already processed
        combination_key = (org_id, volunteer_id, trial_id)
        if combination_key in processed_combinations:
            continue
        
        processed_combinations.add(combination_key)
        
        # Check if this combination already exists in DB
        query = select(SmartMatch).where(
            SmartMatch.org_id == org_id,
            SmartMatch.volunteer_id == volunteer_id,
            SmartMatch.trial_id == trial_id,
        )
        result = await session.execute(query)
        if result.scalar_one_or_none():
            continue
        
        # Parse booleans
        basic_exclusion_met = None
        if row['smart_match_basic_exclusion_met'] == 'Y':
            basic_exclusion_met = True
        elif row['smart_match_basic_exclusion_met'] == 'N':
            basic_exclusion_met = False
        
        final_exclusion_met = False if row['status_smart_match_final'] == 'met' else True
        
        smart_match = SmartMatch(
            org_id=org_id,
            volunteer_id=volunteer_id,
            trial_id=trial_id,
            closest_facility=row.get('closest_facility', ''),
            smart_match_score=int(row['smart_match_score']) if pd.notna(row['smart_match_score']) and row['smart_match_score'] else None,
            smart_match_basic_exclusion_met=basic_exclusion_met,
            smart_match_final_exclusion_met=final_exclusion_met,
            status_smart_match_basic={"status": str(row.get('status_smart_match_basic', ''))},
            status_smart_match_final={"status": str(row.get('status_smart_match_final', ''))},
            current_stage_id='smart_match',
            current_stage_status_id='smart_match_success',
            workflow_initiated=True
        )
        session.add(smart_match)
        sm_count += 1
        
        # Add status record
        status = SmartMatchStatus(
            org_id=org_id,
            volunteer_id=volunteer_id,
            trial_id=trial_id,
            stage_id='smart_match',
            stage_status_id='smart_match_success',
            stage_order=1,
            stage_title='Smart Match',
            stage_status_order=2,
            stage_status_title='Success',
            stage_status_type='success',
            init_stage_status=False,
            exit_stage_status=True,
            current_stage=True
        )
        session.add(status)
        
        # Add trial volunteer details
        details = SmartMatchTrialVolunteerDetails(
            org_id=org_id,
            volunteer_id=volunteer_id,
            trial_id=trial_id,
            current_stage_id='smart_match',
            current_stage_status_id='smart_match_success',
            workflow_initiated=True
        )
        session.add(details)
    
    await session.flush()
    logger.info(f"Added {sm_count} smart match records")
    
    # Add smart match details - use the same consistent mapping
    smd_count = 0
    processed_detail_combinations = set()  # Track (org_id, volunteer_id, trial_id, criteria_type, criteria_id)
    
    for _, row in df_smd.iterrows():
        nct_id = row['nct_id']
        trial_id = prescreening_map.get(nct_id)
        
        if not trial_id or pd.isna(row['volunteer_id']):
            continue
        
        # Get old volunteer ID (handle mixed types)
        try:
            if isinstance(row['volunteer_id'], (int, float)):
                old_vid = int(row['volunteer_id'])
            else:
                old_vid = str(row['volunteer_id'])
        except:
            old_vid = str(row['volunteer_id'])
        
        # Get mapped volunteer ID - must use same mapping as SmartMatch
        volunteer_id = volunteer_mapping.get((trial_id, old_vid))
        if not volunteer_id:
            continue
        
        criteria_type = str(row['criteria_type'])
        criteria_id = int(row['criteria_id'])
        
        # Check if this combination already processed
        detail_combination_key = (org_id, volunteer_id, trial_id, criteria_type, criteria_id)
        if detail_combination_key in processed_detail_combinations:
            continue
        
        processed_detail_combinations.add(detail_combination_key)
        
        # Parse data
        exclusion_met = None
        if row['exclusion_met'] == 'Y':
            exclusion_met = True
        elif row['exclusion_met'] == 'N':
            exclusion_met = False
        
        match_detail = []
        if pd.notna(row['match_detail']) and row['match_detail']:
            match_detail = str(row['match_detail']).split('$$$')
        
        detail = SmartMatchDetails(
            org_id=org_id,
            volunteer_id=volunteer_id,
            trial_id=trial_id,
            criteria_type=criteria_type,
            criteria_id=criteria_id,
            criteria_text=str(row.get('criteria_text', '')),
            match=str(row.get('match', '')),
            match_reference=str(row.get('match_reference', '')),
            match_detail=match_detail,
            exclusion_met=exclusion_met
        )
        session.add(detail)
        smd_count += 1
    
    await session.flush()
    logger.info(f"Added {smd_count} smart match detail records")
    
    # Commit all changes
    await session.commit()
    logger.info("All data committed successfully")
    
    return {
        'volunteers_processed': len(volunteer_ids),
        'prescreenings_created': len(prescreening_map),
        'smart_match_records': sm_count,
        'smart_match_details': smd_count
    }


@direct_async_db_connect
async def async_handler(event: Dict[str, Any], context: Any) -> Dict[str, Any]:
    async with get_db_session() as db_session:
        stats = await load_smartmatch_demo_data(
            session=db_session,
            org_id=1,
            num_volunteers=10,
            sm_file='/home/ming/workspace/kitsa-main-site-backend/.storage/demo_smart_match.xlsx',
            smd_file='/home/ming/workspace/kitsa-main-site-backend/.storage/demo_smart_match_detail.xlsx'
        )
        print(stats)


def main():
    event = {
        'project_name'  : 'kitsa',
        'stage'         : 'dev',
        'is_local'      : os.getenv('IS_LOCAL', '').lower() == 'true'
    }

    if os.name == 'nt':  # Windows
        asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())

    asyncio.run(async_handler(event, ""))


if __name__ == '__main__':
    main()
