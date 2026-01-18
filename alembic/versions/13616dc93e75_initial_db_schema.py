"""Initial DB & Schema

Revision ID: 13616dc93e75
Revises: 
Create Date: 2025-03-15 16:40:46.490870

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '13616dc93e75'
down_revision: Union[str, None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.execute('CREATE SCHEMA IF NOT EXISTS kitsa')
    op.execute('CREATE SCHEMA IF NOT EXISTS users')
    op.execute('CREATE SCHEMA IF NOT EXISTS ctgov')
    op.execute('CREATE SCHEMA IF NOT EXISTS pipelines')
    op.execute("CREATE SCHEMA IF NOT EXISTS map_layers")
    op.execute('CREATE SCHEMA IF NOT EXISTS sites')

    op.execute('CREATE SCHEMA IF NOT EXISTS social')
    op.execute('CREATE SCHEMA IF NOT EXISTS mlops')

    op.execute('CREATE SCHEMA IF NOT EXISTS smart_match')
    op.execute('CREATE SCHEMA IF NOT EXISTS fhir')  
    op.execute('CREATE SCHEMA IF NOT EXISTS patschema')
    
    op.execute('CREATE EXTENSION IF NOT EXISTS postgis')
    op.execute('CREATE EXTENSION IF NOT EXISTS vector')
    op.execute("CREATE EXTENSION IF NOT EXISTS pg_trgm")

    op.execute('CREATE SCHEMA IF NOT EXISTS my_trials')


def downgrade() -> None:
    pass

