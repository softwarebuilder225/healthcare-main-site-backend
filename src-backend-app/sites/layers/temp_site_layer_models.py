from sqlalchemy import Column, Integer, String, BigInteger, DateTime, text, Text
from sqlalchemy.ext.declarative import declarative_base
from geoalchemy2 import Geometry

Base = declarative_base()

class DiseaseClaimsData(Base):
    __tablename__ = 'disease_claim_layer'
    __table_args__ = {'schema': 'map_layers'}
    
    id = Column(Integer, primary_key=True, autoincrement=True)
    claim_year = Column(Integer, nullable=True)
    state_abbr = Column(Text, nullable=True)
    county_name_short = Column(Text, nullable=True)
    cancer_type = Column(Text, nullable=True)
    icd10_code = Column(Text, nullable=True)
    icd10_description = Column(Text, nullable=True)
    claims = Column(Integer, nullable=True)
    patients = Column(Integer, nullable=True)
    icd_claim_category = Column(Integer, nullable=True)
    fips_id = Column(Text, nullable=True)
    geometry = Column(Geometry('POLYGON', srid=4326), nullable=True)



class DemographicsData(Base):
    __tablename__ = 'us_county_demographics_layer'
    __table_args__ = {'schema': 'map_layers'}
    
    id = Column(BigInteger, primary_key=True, autoincrement=True)
    fips_code = Column(String, nullable=False)
    state = Column(BigInteger, nullable=False)
    county = Column(BigInteger, nullable=False)
    stname = Column(String, nullable=False)
    ctyname = Column(String, nullable=False)
    year = Column(Integer, nullable=False)
    agegrp = Column(Integer, nullable=False)
    tot_pop = Column(BigInteger, nullable=True)
    tot_male = Column(BigInteger, nullable=True)
    tot_female = Column(BigInteger, nullable=True)
    wa_male = Column(BigInteger, nullable=True)
    wa_female = Column(BigInteger, nullable=True)
    ba_male = Column(BigInteger, nullable=True)
    ba_female = Column(BigInteger, nullable=True)
    ia_male = Column(BigInteger, nullable=True)
    ia_female = Column(BigInteger, nullable=True)
    aa_male = Column(BigInteger, nullable=True)
    aa_female = Column(BigInteger, nullable=True)
    h_male = Column(BigInteger, nullable=True)
    h_female = Column(BigInteger, nullable=True)
    hwa_male = Column(BigInteger, nullable=True)
    hwa_female = Column(BigInteger, nullable=True)
    hba_male = Column(BigInteger, nullable=True)
    hba_female = Column(BigInteger, nullable=True)
    hia_male = Column(BigInteger, nullable=True)
    hia_female = Column(BigInteger, nullable=True)
    fips_id = Column(Text, nullable=True)
    geometry = Column(Geometry('POLYGON', srid=4326), nullable=True)