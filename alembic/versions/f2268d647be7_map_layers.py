"""Map Layers

Revision ID: f2268d647be7
Revises: 2bdda45b5a21
Create Date: 2025-07-04 17:29:16.054724

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql
from geoalchemy2 import Geometry
from common.utils.utils_alembic import create_table_safely


# revision identifiers, used by Alembic.
revision: str = 'f2268d647be7'
down_revision: Union[str, None] = '2bdda45b5a21'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    
    ##############################################################################
    # Layer Metadata Data Model
    ##############################################################################
    
    create_table_safely('_layer_group_list',
    [
        sa.Column('id', sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column('layer_group_name', sa.String(100), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('created_by', sa.BigInteger(), nullable=True),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    ],
    [
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('layer_group_name', name='uq_layer_group_list'),
    ],
        schema='map_layers'
    )
    
    # Create _layer_list table
    create_table_safely(
        '_layer_list',
        [
            sa.Column('id'              , sa.Integer(), primary_key=True, autoincrement=True),
            sa.Column('layer_table_name', sa.String(100), nullable=False),
            sa.Column('layer_group_id'  , sa.Integer(), nullable=False),
            sa.Column('name'            , sa.String(100), nullable=False),
            sa.Column('map_properties'  , postgresql.JSONB(astext_type=sa.Text()), nullable=False, server_default='{}'),
            sa.Column('is_active'       , sa.Boolean(), nullable=False, server_default='true'),
            sa.Column('is_public'       , sa.Boolean(), nullable=False, server_default='false'),
            sa.Column('l1_id'           , sa.String(100), nullable=True),
            sa.Column('l1_name'         , sa.String(100), nullable=True),
            sa.Column('l1_v_value'      , sa.String(255), nullable=True),
            sa.Column('l1_v_label'      , sa.String(255), nullable=True),
            sa.Column('l2_id'           , sa.String(100), nullable=True),
            sa.Column('l2_name'         , sa.String(100), nullable=True),
            sa.Column('l2_v_value'      , sa.String(255), nullable=True),
            sa.Column('l2_v_label'      , sa.String(255), nullable=True),
            sa.Column('l3_id'           , sa.String(100), nullable=True),
            sa.Column('l3_name'         , sa.String(100), nullable=True),
            sa.Column('l3_v_value'      , sa.String(255), nullable=True),
            sa.Column('l3_v_label'      , sa.String(255), nullable=True),
            sa.Column('created_at'      , sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
            sa.Column('created_by'      , sa.BigInteger(), nullable=True),
            sa.Column('updated_at'      , sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
            sa.Column('updated_by'      , sa.BigInteger(), nullable=True),
        ],
        [
            sa.PrimaryKeyConstraint('id'),
            sa.ForeignKeyConstraint(['layer_group_id'], ['map_layers._layer_group_list.id'], name='fk_layer_list_layer_group_id', ondelete='CASCADE'),
            sa.UniqueConstraint('name', 'l1_v_value', 'l2_v_value', 'l3_v_value', name='uq_layer_list'),
        ],
        schema='map_layers'
    )
    
    
    # Create _layer_org_access table
    # Create _group_org_access table
    create_table_safely(
        '_group_org_access',
        [
            sa.Column('id', sa.Integer(), primary_key=True, autoincrement=True),
            sa.Column('org_id', sa.Integer(), nullable=False),
            sa.Column('layer_group_id', sa.Integer(), nullable=False),
            sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
            sa.Column('created_by', sa.BigInteger(), nullable=True),
            sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        ],
        [
            sa.PrimaryKeyConstraint('id'),
            sa.ForeignKeyConstraint(['org_id'], ['users.organizations.id'], name='fk_group_org_access_org_id', ondelete='CASCADE'),
            sa.ForeignKeyConstraint(['layer_group_id'], ['map_layers._layer_group_list.id'], name='fk_group_org_access_layer_group_id', ondelete='CASCADE'),
            sa.UniqueConstraint('org_id', 'layer_group_id', name='uq_group_org_access'),
        ],
        schema='map_layers'
    )
        
    ##############################################################################
    # Reference Metadata Tables
    ##############################################################################
    
    # Create _ref_metadata_column table
    create_table_safely('_ref_metadata_column',
    [
        sa.Column('id', sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column('table_name', sa.String(255), nullable=False),
        sa.Column('col_name', sa.String(255), nullable=False),
        sa.Column('display_name', sa.String(255), nullable=False),
        sa.Column('description', sa.String(512), nullable=True),

        sa.Column('created_at'  , sa.DateTime(timezone=True)    , server_default=sa.text('now()'), nullable=False),
        sa.Column('created_by'  , sa.BigInteger()               , nullable=True),
        sa.Column('updated_at'  , sa.DateTime(timezone=True)    , server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_by'  , sa.BigInteger()               , nullable=True),
    ],
    [
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('table_name', 'col_name', name='uq_ref_metadata_column'),
    ],
        schema='map_layers'
    )
    
    # Create _ref_metadata_value table
    create_table_safely('_ref_metadata_value',
    [
        sa.Column('id', sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column('table_name', sa.String(255), nullable=False),
        sa.Column('col_name', sa.String(255), nullable=False),
        sa.Column('col_code', sa.Integer(), nullable=False),
        sa.Column('col_decode', sa.String(512), nullable=False),
        sa.Column('description', sa.String(512), nullable=True),

        sa.Column('created_at'  , sa.DateTime(timezone=True)    , server_default=sa.text('now()'), nullable=False),
        sa.Column('created_by'  , sa.BigInteger()               , nullable=True),
        sa.Column('updated_at'  , sa.DateTime(timezone=True)    , server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_by'  , sa.BigInteger()               , nullable=True),
    ],
    [
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('table_name', 'col_name', 'col_code', name='uq_ref_metadata_value'),
    ],
        schema='map_layers'
    )
    
    # Create _ref_us_counties table
    create_table_safely('_ref_us_counties',
    [
        sa.Column('id', sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column('year', sa.Integer(), nullable=False),
        sa.Column('fips_id', sa.String(20), nullable=False),
        sa.Column('state_fips', sa.String(20), nullable=True),
        sa.Column('county_fips', sa.String(20), nullable=True),
        sa.Column('county_gnis_id', sa.String(20), nullable=True),
        sa.Column('geoid_full', sa.String(20), nullable=True),
        sa.Column('county_name_short', sa.String(100), nullable=True),
        sa.Column('county_name_full', sa.String(255), nullable=True),
        sa.Column('legal_stat_area_code', sa.String(20), nullable=True),
        sa.Column('fips_class_code', sa.String(20), nullable=True),
        sa.Column('feature_class_code', sa.String(20), nullable=True),
        sa.Column('csa_code', sa.String(20), nullable=True),
        sa.Column('cbsa_code', sa.String(20), nullable=True),
        sa.Column('metro_division_code', sa.String(20), nullable=True),
        sa.Column('function_status', sa.String(20), nullable=True),
        sa.Column('land_area_sqm', sa.BigInteger(), nullable=True),
        sa.Column('water_area_sqm', sa.BigInteger(), nullable=True),
        sa.Column('centroid_latitude', sa.Float(), nullable=True),
        sa.Column('centroid_longitude', sa.Float(), nullable=True),
        sa.Column('state_abbr', sa.String(20), nullable=True),
        sa.Column('state_name', sa.String(100), nullable=True),
        sa.Column('geometry', Geometry(geometry_type='MULTIPOLYGON', srid=4326), nullable=True),

        sa.Column('created_at'  , sa.DateTime(timezone=True)    , server_default=sa.text('now()'), nullable=False),
        sa.Column('created_by'  , sa.BigInteger()               , nullable=True),
        sa.Column('updated_at'  , sa.DateTime(timezone=True)    , server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_by'  , sa.BigInteger()               , nullable=True),
    ],
    [
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('year', 'fips_id', name='uq_ref_us_counties'),
    ],
        schema='map_layers'
    )
    
    ##############################################################################
    # Disease Claims Data Model
    ##############################################################################
    
    # Create us_county_disease_claims_icd10 table
    create_table_safely('us_county_disease_claims_icd10',
    [
        sa.Column('id', sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column('claim_year', sa.Integer(), nullable=True),
        sa.Column('hq_county', sa.String(255), nullable=True),
        sa.Column('state_abbr', sa.String(20), nullable=True),
        sa.Column('county_name_short', sa.String(255), nullable=True),
        sa.Column('cancer_type', sa.String(255), nullable=True),
        sa.Column('icd10_code', sa.String(20), nullable=True),
        sa.Column('icd10_description', sa.String(512), nullable=True),
        sa.Column('claims', sa.Integer(), nullable=True),
        sa.Column('patients', sa.Integer(), nullable=True),
        sa.Column('icd_claim_category', sa.Integer(), nullable=True),

        sa.Column('created_at'  , sa.DateTime(timezone=True)    , server_default=sa.text('now()'), nullable=False),
        sa.Column('created_by'  , sa.BigInteger()               , nullable=True),
        sa.Column('updated_at'  , sa.DateTime(timezone=True)    , server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_by'  , sa.BigInteger()               , nullable=True),
    ],
    [
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('claim_year', 'hq_county', 'icd10_code', name='uq_us_county_disease_claims_icd10'),
    ],
        schema='map_layers'
    )
    
    # Create us_county_disease_claims_icd10_layer table
    create_table_safely('us_county_disease_claims_icd10_layer',
    [
        sa.Column('id', sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column('claim_year', sa.Integer(), nullable=True),
        sa.Column('fips_id', sa.String(20), nullable=True),
        sa.Column('state_abbr', sa.String(20), nullable=True),
        sa.Column('county_name_short', sa.String(255), nullable=True),
        sa.Column('cancer_type', sa.String(255), nullable=True),
        sa.Column('icd10_code', sa.String(20), nullable=True),
        sa.Column('icd10_description', sa.String(512), nullable=True),
        sa.Column('claims', sa.Integer(), nullable=True),
        sa.Column('patients', sa.Integer(), nullable=True),
        sa.Column('icd_claim_category', sa.Integer(), nullable=True),
        sa.Column('geometry', Geometry(geometry_type='MULTIPOLYGON', srid=4326), nullable=True),
        sa.UniqueConstraint('claim_year', 'fips_id','icd10_code', name='uq_us_county_disease_claims_icd10_layer'),

        sa.Column('created_at'  , sa.DateTime(timezone=True)    , server_default=sa.text('now()'), nullable=False),
        sa.Column('created_by'  , sa.BigInteger()               , nullable=True),
        sa.Column('updated_at'  , sa.DateTime(timezone=True)    , server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_by'  , sa.BigInteger()               , nullable=True),
    ],
    [
        sa.PrimaryKeyConstraint('id'),
    ],
        schema='map_layers'
    )
    
    ##############################################################################
    # US County Demographics Data Model
    ##############################################################################
    
    # Create us_county_demographics table
    create_table_safely('us_county_demographics_layer',
    [
        sa.Column('id', sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column('year', sa.Integer(), nullable=False),
        sa.Column('fips_id', sa.String(20), nullable=False),
        sa.Column('state', sa.BigInteger(), nullable=False),
        sa.Column('county', sa.BigInteger(), nullable=False),
        sa.Column('stname', sa.String(255), nullable=False),
        sa.Column('ctyname', sa.String(255), nullable=False),
        sa.Column('agegrp', sa.Integer(), nullable=False),
        sa.Column('tot_pop', sa.Integer(), nullable=True),
        sa.Column('tot_male', sa.Integer(), nullable=True),
        sa.Column('tot_female', sa.Integer(), nullable=True),
        sa.Column('wa_male', sa.Integer(), nullable=True),
        sa.Column('wa_female', sa.Integer(), nullable=True),
        sa.Column('ba_male', sa.Integer(), nullable=True),
        sa.Column('ba_female', sa.Integer(), nullable=True),
        sa.Column('ia_male', sa.Integer(), nullable=True),
        sa.Column('ia_female', sa.Integer(), nullable=True),
        sa.Column('aa_male', sa.Integer(), nullable=True),
        sa.Column('aa_female', sa.Integer(), nullable=True),
        sa.Column('h_male', sa.Integer(), nullable=True),
        sa.Column('h_female', sa.Integer(), nullable=True),
        sa.Column('hwa_male', sa.Integer(), nullable=True),
        sa.Column('hwa_female', sa.Integer(), nullable=True),
        sa.Column('hba_male', sa.Integer(), nullable=True),
        sa.Column('hba_female', sa.Integer(), nullable=True),
        sa.Column('hia_male', sa.Integer(), nullable=True),
        sa.Column('hia_female', sa.Integer(), nullable=True),
        sa.Column('geometry', Geometry(geometry_type='MULTIPOLYGON', srid=4326), nullable=True),

        sa.Column('created_at'  , sa.DateTime(timezone=True)    , server_default=sa.text('now()'), nullable=False),
        sa.Column('created_by'  , sa.BigInteger()               , nullable=True),
        sa.Column('updated_at'  , sa.DateTime(timezone=True)    , server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_by'  , sa.BigInteger()               , nullable=True),
    ],
    [
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('year', 'fips_id', 'agegrp', name='uq_us_county_demographics_layer'),
    ],
        schema='map_layers'
    )
    

def downgrade() -> None:
    """Downgrade schema."""
    
    # Drop tables in reverse order
    op.drop_table('us_county_demographics_layer', schema='map_layers')
    op.drop_table('us_county_disease_claims_icd10_layer', schema='map_layers')
    op.drop_table('us_county_disease_claims_icd10', schema='map_layers')
    op.drop_table('_ref_us_counties', schema='map_layers')
    op.drop_table('_ref_metadata_value', schema='map_layers')
    op.drop_table('_ref_metadata_column', schema='map_layers')
    op.drop_table('_group_org_access', schema='map_layers')
    op.drop_table('_layer_list', schema='map_layers')
    op.drop_table('_layer_group_list', schema='map_layers')