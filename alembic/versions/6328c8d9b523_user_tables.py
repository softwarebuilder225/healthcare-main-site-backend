"""User Tables

Revision ID: 6328c8d9b523
Revises: 50ff38718df8
Create Date: 2025-04-08 10:54:21.131656

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql
from common.utils.utils_alembic import create_table_safely


# revision identifiers, used by Alembic.
revision: str = '6328c8d9b523'
down_revision: Union[str, None] = '50ff38718df8'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:


    # Create users table
    create_table_safely('users',
    [
        sa.Column('id'                  , sa.BigInteger()               , autoincrement=True, nullable=False),
        sa.Column('user_uq_id'          , sa.String(255)                , nullable=False),
        sa.Column('profile_id'          , sa.String(255)                , nullable=False),
        sa.Column('name'                , sa.String(255)                , nullable=True),
        sa.Column('email'               , sa.String(255)                , nullable=False),
        sa.Column('is_email_verified'   , sa.Boolean()                  , nullable=False, server_default='false'),
        sa.Column('email_verified_dt'   , sa.DateTime(timezone=True)    , nullable=True),
        sa.Column('image'               , sa.String(255)                , nullable=True),
        sa.Column('password'            , sa.String(255)                , nullable=True),

        sa.Column('profile_photo_original_url'  , sa.String(512)        , nullable=True),
        sa.Column('profile_photo_thumbnail_url' , sa.String(512)        , nullable=True),
        sa.Column('profile_photo_medium_url'    , sa.String(512)        , nullable=True),
        sa.Column('qr_code_url'                 , sa.String(512)        , nullable=True),

        sa.Column('created_at'          , sa.DateTime(timezone=True)    , server_default=sa.text('now()'), nullable=False),
        sa.Column('created_by'          , sa.BigInteger()               , nullable=True),
        sa.Column('updated_at'          , sa.DateTime(timezone=True)    , server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_by'          , sa.BigInteger()               , nullable=True),
    ],
    [
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('email', name='uq_users_users'),
        sa.UniqueConstraint('user_uq_id', name='uq_users_users_uq_id'),
        sa.UniqueConstraint('profile_id', name='uq_users_users_profile_id')
    ],
        schema='users'
    )
    
    # Create accounts table
    create_table_safely('accounts',
    [
        sa.Column('id'                  , sa.BigInteger()               , autoincrement=True, nullable=False),
        sa.Column('user_id'             , sa.BigInteger()               , nullable=False),
        sa.Column('type'                , sa.String(255)                , nullable=False),
        sa.Column('provider'            , sa.String(255)                , nullable=False),
        sa.Column('provider_account_id' , sa.String(255)                , nullable=False),
        sa.Column('refresh_token'       , sa.Text()                     , nullable=True),
        sa.Column('access_token'        , sa.Text()                     , nullable=True),
        sa.Column('expires_at'          , sa.Integer()                  , nullable=True),
        sa.Column('token_type'          , sa.String(255)                , nullable=True),
        sa.Column('scope'               , sa.String(255)                , nullable=True),
        sa.Column('id_token'            , sa.Text()                     , nullable=True),
        sa.Column('session_state'       , sa.String(255)                , nullable=True),
        sa.Column('created_at'          , sa.DateTime(timezone=True)    , server_default=sa.text('now()'), nullable=False),
        sa.Column('created_by'          , sa.BigInteger()               , nullable=True),
        sa.Column('updated_at'          , sa.DateTime(timezone=True)    , server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_by'          , sa.BigInteger()               , nullable=True),
    ],
    [
        sa.ForeignKeyConstraint(['user_id'], ['users.users.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('provider', 'provider_account_id' , name='uq_users_accounts')
    ],
        schema='users'
    )
    
    # Create verification tokens table
    create_table_safely('verification_tokens',
    [
        sa.Column('id'          , sa.BigInteger()                           , autoincrement=True, nullable=False),
        sa.Column('identifier'  , sa.String(255)                            , nullable=False),
        sa.Column('token'       , sa.String(255)                            , nullable=False),
        sa.Column('expires'     , sa.DateTime(timezone=True)                , nullable=False),
        sa.Column('user_id'     , sa.BigInteger()                           , nullable=True),  # Added column
        sa.Column('user_data'   , postgresql.JSONB()                        , nullable=False, server_default='{}'),
        sa.Column('created_at'  , sa.DateTime(timezone=True)                , server_default=sa.text('now()'), nullable=False),
        sa.Column('created_by'  , sa.BigInteger()                           , nullable=True),
        sa.Column('updated_at'  , sa.DateTime(timezone=True)                , server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_by'  , sa.BigInteger()                           , nullable=True),
    ],
    [
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('identifier', 'token', name='uq_users_verification_tokens'),
        sa.ForeignKeyConstraint(['user_id'], ['users.users.id'], ondelete='CASCADE'),  # Added foreign key
    ],
        schema='users'
    )

    # Create OAuth state tokens for CSRF protection
    create_table_safely('oauth_state',
    [
        sa.Column('id'              , sa.BigInteger()                           , autoincrement=True, nullable=False),
        sa.Column('state'           , sa.String(64)                             , nullable=False),
        sa.Column('provider'        , sa.String(50)                             , nullable=False),
        sa.Column('redirect_uri'    , sa.String(512)                            , nullable=False),
        sa.Column('expires'         , sa.DateTime(timezone=True)                , nullable=False),
        sa.Column('nonce'           , sa.String(32)                             , nullable=True),  # For replay protection
        sa.Column('created_at'      , sa.DateTime(timezone=True)                , server_default=sa.text('now()'), nullable=False),
        sa.Column('created_by'      , sa.BigInteger()                           , nullable=True),
        sa.Column('updated_at'      , sa.DateTime(timezone=True)                , server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_by'      , sa.BigInteger()                           , nullable=True),
    ],
    [
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('state', name='uq_users_oauth_state'),
    ],
        schema='users'
    )
    
    # Create password reset tokens table
    create_table_safely('password_reset_tokens',
    [
        sa.Column('id'          , sa.BigInteger()               , autoincrement=True, nullable=False),
        sa.Column('user_id'     , sa.BigInteger()               , nullable=False),
        sa.Column('token'       , sa.String(255)                , nullable=False),
        sa.Column('expires_at'  , sa.DateTime(timezone=True)    , nullable=False),
        sa.Column('created_at'  , sa.DateTime(timezone=True)    , server_default=sa.text('now()'), nullable=False),
        sa.Column('created_by'  , sa.BigInteger()               , nullable=True),
        sa.Column('updated_at'  , sa.DateTime(timezone=True)    , server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_by'  , sa.BigInteger()               , nullable=True),
    ],
    [
        sa.ForeignKeyConstraint(['user_id'], ['users.users.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('token', name='uq_users_password_reset_tokens'),
        sa.UniqueConstraint('user_id', name='uq_users_password_reset_tokens_user_id')
    ],
        schema='users'
    )
    
    # Create blacklisted_tokens table for JWT token management
    create_table_safely('blacklisted_tokens',
    [
        sa.Column('id'              , sa.BigInteger()               , autoincrement=True, nullable=False),
        sa.Column('jti'             , sa.String(255)                , nullable=False),
        sa.Column('user_id'         , sa.BigInteger()               , nullable=False),
        sa.Column('blacklisted_at'  , sa.DateTime(timezone=True)    , server_default=sa.text('now()'), nullable=False),
        sa.Column('expires_at'      , sa.DateTime(timezone=True)    , nullable=False),
        sa.Column('reason'          , sa.String(100)                , nullable=True),
        sa.Column('token_type'      , sa.String(20)                 , nullable=True, server_default='access'),
        sa.Column('device_info'     , sa.Text()                     , nullable=True),
        sa.Column('created_at'      , sa.DateTime(timezone=True)    , server_default=sa.text('now()'), nullable=False),
        sa.Column('created_by'      , sa.BigInteger()               , nullable=True),
        sa.Column('updated_at'      , sa.DateTime(timezone=True)    , server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_by'      , sa.BigInteger()               , nullable=True),
    ],
    [
        sa.ForeignKeyConstraint(['user_id'], ['users.users.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('jti', name='uq_users_blacklisted_tokens_jti')
    ],
        schema='users'
    )
    
    # Create token_sessions table for enhanced session management
    create_table_safely('token_sessions',
    [
        sa.Column('id'                  , sa.BigInteger()               , autoincrement=True, nullable=False),
        sa.Column('user_id'             , sa.BigInteger()               , nullable=False),
        sa.Column('access_jti'          , sa.String(255)                , nullable=False),
        sa.Column('refresh_jti'         , sa.String(255)                , nullable=False),
        sa.Column('expires_at'          , sa.DateTime(timezone=True)    , nullable=False),
        sa.Column('refresh_expires_at'  , sa.DateTime(timezone=True)    , nullable=False),
        sa.Column('device_fingerprint'  , sa.String(64)                 , nullable=True),
        sa.Column('ip_address'          , sa.String(45)                 , nullable=True),
        sa.Column('user_agent'          , sa.Text()                     , nullable=True),
        sa.Column('is_active'           , sa.String(20)                 , nullable=False, server_default='active'),
        sa.Column('revoked_at'          , sa.DateTime(timezone=True)    , nullable=True),
        sa.Column('revoked_reason'      , sa.String(100)                , nullable=True),
        sa.Column('created_at'          , sa.DateTime(timezone=True)    , server_default=sa.text('now()'), nullable=False),
        sa.Column('created_by'          , sa.BigInteger()               , nullable=True),
        sa.Column('updated_at'          , sa.DateTime(timezone=True)    , server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_by'          , sa.BigInteger()               , nullable=True),
    ],
    [
        sa.ForeignKeyConstraint(['user_id'], ['users.users.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('access_jti', name='uq_users_token_sessions_access_jti'),
        sa.UniqueConstraint('refresh_jti', name='uq_users_token_sessions_refresh_jti')
    ],
        schema='users'
    )
    
    # Create security_events table for auditing and security monitoring
    create_table_safely('security_events',
    [
        sa.Column('id'                  , sa.BigInteger()               , autoincrement=True, nullable=False),
        sa.Column('user_id'             , sa.BigInteger()               , nullable=False),
        sa.Column('event_type'          , sa.String(50)                 , nullable=False),
        sa.Column('event_timestamp'     , sa.DateTime(timezone=True)    , server_default=sa.text('now()'), nullable=False),
        sa.Column('description'         , sa.Text()                     , nullable=True),
        sa.Column('ip_address'          , sa.String(45)                 , nullable=True),
        sa.Column('user_agent'          , sa.Text()                     , nullable=True),
        sa.Column('event_info'          , sa.Text()                     , nullable=True),
        sa.Column('actions_taken'       , sa.Text()                     , nullable=True),
        sa.Column('severity'            , sa.String(20)                 , nullable=False, server_default='medium'),
        sa.Column('created_at'          , sa.DateTime(timezone=True)    , server_default=sa.text('now()'), nullable=False),
        sa.Column('created_by'          , sa.BigInteger()               , nullable=True),
        sa.Column('updated_at'          , sa.DateTime(timezone=True)    , server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_by'          , sa.BigInteger()               , nullable=True),
    ],
    [
        sa.ForeignKeyConstraint(['user_id'], ['users.users.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id')
    ],
        schema='users'
    )
    

def downgrade():
    op.drop_table('security_events', schema='users')
    op.drop_table('token_sessions', schema='users')
    op.drop_table('blacklisted_tokens', schema='users')
    op.drop_table('password_reset_tokens', schema='users')
    op.drop_table('oauth_state', schema='users')
    op.drop_table('verification_tokens', schema='users')
    op.drop_table('accounts', schema='users')
    op.drop_table('users', schema='users')