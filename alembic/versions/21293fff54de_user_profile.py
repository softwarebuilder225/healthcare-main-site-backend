"""User Profile

Revision ID: 21293fff54de
Revises: 6328c8d9b523
Create Date: 2025-04-27 00:30:37.712293

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql
from common.utils.utils_alembic import create_table_safely


# revision identifiers, used by Alembic.
revision: str = '21293fff54de'
down_revision: Union[str, None] = '6328c8d9b523'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None



def upgrade() -> None:

    # Create user_profile table
    create_table_safely('user_profile',
    [
        sa.Column('id'                  , sa.BigInteger()               , autoincrement=True, nullable=False),
        sa.Column('user_id'             , sa.BigInteger()               , nullable=False),
        sa.Column('date_of_birth'       , sa.Date()                     , nullable=True),
        sa.Column('company_name'        , sa.String(255)                , nullable=True),
        sa.Column('profile_image_url'   , sa.String(512)                , nullable=True),
        sa.Column('created_at'          , sa.DateTime(timezone=True)    , server_default=sa.text('now()'), nullable=False),
        sa.Column('created_by'          , sa.BigInteger()               , nullable=True),
        sa.Column('updated_at'          , sa.DateTime(timezone=True)    , server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_by'          , sa.BigInteger()               , nullable=True),
    ],
    [
        sa.ForeignKeyConstraint(['user_id'], ['users.users.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('user_id', name='uq_user_user_profile'),
        sa.Index('ix_users_user_profile_user_id', 'user_id'),
    ],
        schema='users'
    )
    
    # Create user_contact table
    create_table_safely('user_contact',
    [
        sa.Column('id'                  , sa.BigInteger()               , autoincrement=True, nullable=False),
        sa.Column('user_id'             , sa.BigInteger()               , nullable=False),
        
        # Phone Numbers
        sa.Column('phone_primary'       , sa.String(50)                 , nullable=True),
        sa.Column('phone_mobile'        , sa.String(50)                 , nullable=True),
        sa.Column('phone_work'          , sa.String(50)                 , nullable=True),
        
        # Address - Personal
        sa.Column('address_line1'       , sa.String(255)                , nullable=True),
        sa.Column('address_line2'       , sa.String(255)                , nullable=True),
        sa.Column('city'                , sa.String(100)                , nullable=True),
        sa.Column('state'               , sa.String(100)                , nullable=True),
        sa.Column('postal_code'         , sa.String(20)                 , nullable=True),
        sa.Column('country'             , sa.String(100)                , nullable=True),
        
        # Address - Work
        sa.Column('work_address_line1'  , sa.String(255)                , nullable=True),
        sa.Column('work_address_line2'  , sa.String(255)                , nullable=True),
        sa.Column('work_city'           , sa.String(100)                , nullable=True),
        sa.Column('work_state'          , sa.String(100)                , nullable=True),
        sa.Column('work_postal_code'    , sa.String(20)                 , nullable=True),
        sa.Column('work_country'        , sa.String(100)                , nullable=True),
        
        # Preferred contact method
        sa.Column('preferred_contact'   , sa.String(50)                 , server_default='email', nullable=True),
        
        sa.Column('created_at'          , sa.DateTime(timezone=True)    , server_default=sa.text('now()'), nullable=False),
        sa.Column('created_by'          , sa.BigInteger()               , nullable=True),
        sa.Column('updated_at'          , sa.DateTime(timezone=True)    , server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_by'          , sa.BigInteger()               , nullable=True),
    ],
    [
        sa.ForeignKeyConstraint(['user_id'], ['users.users.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('user_id', name='uq_user_user_contact'),
        sa.Index('ix_users_user_contact_user_id', 'user_id'),
    ],
        schema='users'
    )


def downgrade() -> None:
    # Drop tables in reverse order
    op.drop_table('user_contact', schema='users')
    op.drop_table('user_profile', schema='users')