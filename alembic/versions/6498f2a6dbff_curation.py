"""Curation

Revision ID: 6498f2a6dbff
Revises: 4e46e3d94715
Create Date: 2025-06-04 21:19:42.783291

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

from typing import Sequence, Union
import enum

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql
from common.utils.utils_alembic import create_table_safely

from sqlalchemy.dialects.postgresql import ENUM


# revision identifiers, used by Alembic.
revision: str = '6498f2a6dbff'
down_revision: Union[str, None] = '4e46e3d94715'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None



def upgrade() -> None:


    # Create enum types
    curation_status = ENUM(
        'CREATED', 'DELETED', 'MERGED', 'UPDATED',
        name='curationstatus',
        schema='kitsa',
        create_type=False
    )
    
    curation_verification_status = ENUM(
        'PENDING', 'APPROVED', 'REJECTED',
        name='curationverificationstatus',
        schema='kitsa',
        create_type=False
    )
    
    site_curation_team_role = ENUM(
        'KITSA_SITE_OWNER', 'CURATION_TEAM_MEMBER',
        name='sitecurationteamrole',
        schema='kitsa',
        create_type=False
    )
    
    
    # Create site_curation_master table
    create_table_safely('site_curation_master',
    [
        sa.Column('id', sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column('kitsa_id', sa.String(16), nullable=False),
        sa.Column('ctgov_name', sa.String(255), nullable=False),
        sa.Column('ctgov_city', sa.String(100), nullable=True),
        sa.Column('ctgov_state', sa.String(100), nullable=True),
        sa.Column('ctgov_zip', sa.String(100), nullable=True),
        sa.Column('ctgov_country', sa.String(100), nullable=True),
        sa.Column('ctgov_latitude', sa.Numeric(10, 6), nullable=True),
        sa.Column('ctgov_longitude', sa.Numeric(10, 6), nullable=True),
        sa.Column('action_type', curation_status, nullable=False, server_default='CREATED'),
        sa.Column('tags', postgresql.ARRAY(sa.String()), nullable=False, server_default='{}'),
        sa.Column('notes', sa.String(), nullable=True),
        sa.Column('profile_id', sa.String(255), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('created_by', sa.BigInteger(), nullable=True),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_by', sa.BigInteger(), nullable=True),
    ],
    [
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('ctgov_name', 'ctgov_city', 'ctgov_state', 'ctgov_zip', 'ctgov_country', 'ctgov_latitude', 'ctgov_longitude',
                           name='uq_site_curation_master_ctgov'),
        sa.UniqueConstraint('kitsa_id', name='uq_site_curation_master_kitsa_id'),
    ],
        schema='kitsa'
    )
    
    
    # Create site_curation_name table
    create_table_safely('site_curation_name',
    [
        sa.Column('id', sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column('kitsa_id', sa.String(16), nullable=False),
        sa.Column('name', sa.String(255), nullable=False),
        sa.Column('is_current', sa.Boolean(), nullable=False, server_default='true'),
        sa.Column('change_reason', sa.Text(), nullable=True),
        sa.Column('status', curation_verification_status, nullable=False, server_default='PENDING'),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('created_by', sa.BigInteger(), nullable=True),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_by', sa.BigInteger(), nullable=True),
    ],
    [
        sa.PrimaryKeyConstraint('id'),
        sa.ForeignKeyConstraint(['kitsa_id'], ['kitsa.site_curation_master.kitsa_id']),
    ],
        schema='kitsa'
    )
    
    
    # Create site_curation_merge table
    create_table_safely('site_curation_merge',
    [
        sa.Column('id', sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column('kitsa_id', sa.String(16), nullable=False),
        sa.Column('target_kitsa_id', sa.String(16), nullable=False),
        sa.Column('is_current', sa.Boolean(), nullable=False, server_default='true'),
        sa.Column('change_reason', sa.Text(), nullable=True),
        sa.Column('status', curation_verification_status, nullable=False, server_default='PENDING'),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('created_by', sa.BigInteger(), nullable=True),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_by', sa.BigInteger(), nullable=True),
    ],
    [
        sa.PrimaryKeyConstraint('id'),
        sa.ForeignKeyConstraint(['kitsa_id'], ['kitsa.site_curation_master.kitsa_id']),
    ],
        schema='kitsa'
    )
    
    
    # Create site_curation_location table
    create_table_safely('site_curation_location',
    [
        sa.Column('id', sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column('kitsa_id', sa.String(16), nullable=False),
        sa.Column('address', sa.String(255), nullable=True),
        sa.Column('address2', sa.String(255), nullable=True),
        sa.Column('city', sa.String(100), nullable=True),
        sa.Column('state', sa.String(100), nullable=True),
        sa.Column('zip', sa.String(20), nullable=True),
        sa.Column('country', sa.String(100), nullable=True),
        sa.Column('is_current', sa.Boolean(), nullable=False, server_default='true'),
        sa.Column('change_reason', sa.Text(), nullable=True),
        sa.Column('status', curation_verification_status, nullable=False, server_default='PENDING'),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('created_by', sa.BigInteger(), nullable=True),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_by', sa.BigInteger(), nullable=True),
    ],
    [
        sa.PrimaryKeyConstraint('id'),
        sa.ForeignKeyConstraint(['kitsa_id'], ['kitsa.site_curation_master.kitsa_id']),
    ],
        schema='kitsa'
    )
    
    
    # Create site_curation_coordinates table
    create_table_safely('site_curation_coordinates',
    [
        sa.Column('id', sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column('kitsa_id', sa.String(16), nullable=False),
        sa.Column('latitude', sa.Numeric(10, 6), nullable=False),
        sa.Column('longitude', sa.Numeric(10, 6), nullable=False),
        sa.Column('coordinate_source', sa.String(50), nullable=True),
        sa.Column('is_current', sa.Boolean(), nullable=False, server_default='true'),
        sa.Column('change_reason', sa.Text(), nullable=True),
        sa.Column('status', curation_verification_status, nullable=False, server_default='PENDING'),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('created_by', sa.BigInteger(), nullable=True),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_by', sa.BigInteger(), nullable=True),
    ],
    [
        sa.PrimaryKeyConstraint('id'),
        sa.ForeignKeyConstraint(['kitsa_id'], ['kitsa.site_curation_master.kitsa_id']),
    ],
        schema='kitsa'
    )
    
    
    # Create site_curation_visibility table
    create_table_safely('site_curation_visibility',
    [
        sa.Column('id', sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column('kitsa_id', sa.String(16), nullable=False),
        sa.Column('is_visible', sa.Boolean(), nullable=False, server_default='true'),
        sa.Column('is_current', sa.Boolean(), nullable=False, server_default='true'),
        sa.Column('change_reason', sa.Text(), nullable=True),
        sa.Column('status', curation_verification_status, nullable=False, server_default='PENDING'),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('created_by', sa.BigInteger(), nullable=True),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_by', sa.BigInteger(), nullable=True),
    ],
    [
        sa.PrimaryKeyConstraint('id'),
        sa.ForeignKeyConstraint(['kitsa_id'], ['kitsa.site_curation_master.kitsa_id']),
    ],
        schema='kitsa'
    )
    
    
    # Create site_curation_team_member table
    create_table_safely('site_curation_team_member',
    [
        sa.Column('id', sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column('kitsa_id', sa.String(16), nullable=False),
        sa.Column('user_id', sa.BigInteger(), nullable=False),
        sa.Column('role', site_curation_team_role, nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('created_by', sa.BigInteger(), nullable=True),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_by', sa.BigInteger(), nullable=True),
    ],
    [
        sa.PrimaryKeyConstraint('id'),
        sa.ForeignKeyConstraint(['kitsa_id'], ['kitsa.site_curation_master.kitsa_id']),
        sa.ForeignKeyConstraint(['user_id'], ['users.users.id']),
    ],
        schema='kitsa'
    )
    

def downgrade() -> None:
    
    # Drop tables in reverse order
    op.drop_table('site_curation_team_member', schema='kitsa')
    op.drop_table('site_curation_visibility', schema='kitsa')
    op.drop_table('site_curation_coordinates', schema='kitsa')
    op.drop_table('site_curation_location', schema='kitsa')
    op.drop_table('site_curation_merge', schema='kitsa')
    op.drop_table('site_curation_name', schema='kitsa')
    op.drop_table('site_curation_master', schema='kitsa')
    
