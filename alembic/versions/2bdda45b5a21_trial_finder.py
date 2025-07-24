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
    a.nct_id,
    a.brief_title,
    a.study_type,
    a.phase,
    a.overall_status,
    a.start_date,
    b.lead_sponsor,
    c.conditions,
    d.facility_dashboard,
    e.sponsors,
    f.facilities,
    g.interventions,
    h.keywords,
    i.gender,
    i.adult,
    i.child,
    i.older_adult,
    j.trial_identifier,
	NOW() AS created_at,
	0 as created_by,
	NOW() AS updated_at,
	0 as updated_by		
FROM ctgov.studies a
LEFT JOIN (
    -- Get lead sponsors
    SELECT DISTINCT 
        nct_id, 
        string_agg(name, ', ') AS lead_sponsor
    FROM ctgov.sponsors
    WHERE lead_or_collaborator = 'lead'
    GROUP BY nct_id
) b ON a.nct_id = b.nct_id
LEFT JOIN (
    -- Get conditions as array
    SELECT 
        nct_id, 
        array_agg(DISTINCT name) AS conditions
    FROM ctgov.conditions
    GROUP BY nct_id
) c ON a.nct_id = c.nct_id
LEFT JOIN (
    -- Get facility locations for dashboard display
    SELECT 
        nct_id, 
        array_agg(DISTINCT CONCAT_WS(', ', city, state, country)) AS facility_dashboard
    FROM ctgov.facilities 
    GROUP BY nct_id
) d ON a.nct_id = d.nct_id
LEFT JOIN (
    -- Get all sponsors as array
    SELECT 
        nct_id, 
        array_agg(DISTINCT name) AS sponsors
    FROM ctgov.sponsors
    GROUP BY nct_id
) e ON a.nct_id = e.nct_id
LEFT JOIN (
    -- Get facilities with full details
    SELECT 
        nct_id, 
        array_agg(DISTINCT CONCAT_WS(', ', name, city, state, country)) AS facilities
    FROM ctgov.facilities
    GROUP BY nct_id
) f ON a.nct_id = f.nct_id
LEFT JOIN (
    -- Get interventions
    SELECT 
        nct_id, 
        array_agg(DISTINCT name) AS interventions
    FROM ctgov.interventions
    GROUP BY nct_id
) g ON a.nct_id = g.nct_id
LEFT JOIN (
    -- Get keywords
    SELECT 
        nct_id, 
        array_agg(DISTINCT name) AS keywords
    FROM ctgov.keywords
    GROUP BY nct_id
) h ON a.nct_id = h.nct_id
LEFT JOIN (
    -- Get eligibility criteria
    SELECT DISTINCT 
        nct_id, 
        gender, 
        adult::boolean, 
        child::boolean, 
        older_adult::boolean
    FROM ctgov.eligibilities
) i ON a.nct_id = i.nct_id
LEFT JOIN (
    -- Get trial identifiers from id_information
    SELECT 
        nct_id, 
        array_agg(DISTINCT id_value) AS trial_identifier
    FROM ctgov.id_information
    GROUP BY nct_id
) j ON a.nct_id = j.nct_id;
    """)


def downgrade():
    op.execute('DROP MATERIALIZED VIEW IF EXISTS kitsa.kitsa_trial_finder_dashboard;')