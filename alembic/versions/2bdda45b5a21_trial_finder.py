"""Trial Finder

Revision ID: 2bdda45b5a21
Revises: 711335217df3
Create Date: 2025-07-01 02:13:13.852415

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '2bdda45b5a21'
down_revision: Union[str, None] = '711335217df3'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade():
    op.execute("""
DROP MATERIALIZED VIEW IF EXISTS kitsa.kitsa_trial_finder_dashboard;
CREATE MATERIALIZED VIEW kitsa.kitsa_trial_finder_dashboard AS
SELECT 
    s.nct_id,
    s.brief_title,
    s.study_type,
    s.phase,
    s.overall_status,
    s.start_date,
    e.gender,
    e.adult::boolean,
    e.child::boolean,
    e.older_adult::boolean,
    
    -- Aggregated lead sponsor (single value)
    (SELECT name 
     FROM ctgov.sponsors 
     WHERE nct_id = s.nct_id 
       AND lead_or_collaborator = 'lead' 
     LIMIT 1) AS lead_sponsor,
    
    -- Array aggregations - Using DISTINCT for deduplication
    COALESCE((SELECT array_agg(DISTINCT name) 
              FROM ctgov.conditions 
              WHERE nct_id = s.nct_id), '{}') AS conditions,
    
    COALESCE((SELECT array_agg(DISTINCT CONCAT_WS(', ', city, state, country)) 
              FROM ctgov.facilities 
              WHERE nct_id = s.nct_id), '{}') AS facility_dashboard,
    
    COALESCE((SELECT array_agg(DISTINCT country) 
              FROM ctgov.facilities 
              WHERE nct_id = s.nct_id 
                AND country IS NOT NULL), '{}') AS facility_countries,
    
    COALESCE((SELECT array_agg(DISTINCT name) 
              FROM ctgov.sponsors 
              WHERE nct_id = s.nct_id), '{}') AS sponsors,
    
    COALESCE((SELECT array_agg(DISTINCT CONCAT_WS(', ', name, city, state, country)) 
              FROM ctgov.facilities 
              WHERE nct_id = s.nct_id), '{}') AS facilities,
    
    COALESCE((SELECT array_agg(DISTINCT name) 
              FROM ctgov.interventions 
              WHERE nct_id = s.nct_id), '{}') AS interventions,
    
    COALESCE((SELECT array_agg(DISTINCT name) 
              FROM ctgov.keywords 
              WHERE nct_id = s.nct_id), '{}') AS keywords,
    
    COALESCE((SELECT array_agg(DISTINCT id_value) 
              FROM ctgov.id_information 
              WHERE nct_id = s.nct_id), '{}') AS trial_identifier,
    
    NOW() AS created_at,
    0 AS created_by,
    NOW() AS updated_at,
    0 AS updated_by
FROM ctgov.studies s
LEFT JOIN ctgov.eligibilities e ON s.nct_id = e.nct_id;
    """)


def downgrade():
    op.execute('DROP MATERIALIZED VIEW IF EXISTS kitsa.kitsa_trial_finder_dashboard;')