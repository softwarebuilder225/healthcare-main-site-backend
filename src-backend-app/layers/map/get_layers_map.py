from typing import List, Dict, Any
import logging
from sqlalchemy import select
import time
from common.sqlalchemy_models.operations.map_layers import USCountyDiseaseClaimICD10Layer, USCountyDemographicsLayer


logger = logging.getLogger(__name__)
logging.basicConfig(level=logging.INFO)



async def fetch_disease_claims_data(session, year: int, icd_code: str) -> List[Dict[str, Any]]:

    stmt = select(USCountyDiseaseClaimICD10Layer.icd10_code,USCountyDiseaseClaimICD10Layer.icd_claim_category,USCountyDiseaseClaimICD10Layer.geometry).where(
        USCountyDiseaseClaimICD10Layer.claim_year == year,
        USCountyDiseaseClaimICD10Layer.icd10_code == icd_code
    )
    start = time.time()
    result = await session.execute(stmt)
    rows = result.mappings().all()
    logger.info(f"Fetched {len(rows)} records for ICD code {icd_code} in year {year} in time {time.time() - start:.2f} seconds")
    return [dict(row) for row in rows]


async def fetch_demographics_data(session, year: int = 5 , agegrp:int=0) -> List[Dict[str, Any]]:

    stmt = select(USCountyDemographicsLayer).where(
        USCountyDemographicsLayer.year == year,
        USCountyDemographicsLayer.agegrp == agegrp
    )
    start = time.time()
    result = await session.execute(stmt)
    rows = result.mappings().all()
    logger.info(f"Fetched {len(rows)} records for year {year} and age group {agegrp} in time {time.time() - start:.2f} seconds")
    return [dict(row) for row in rows]
