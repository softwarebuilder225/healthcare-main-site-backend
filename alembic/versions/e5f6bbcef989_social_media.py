"""Social Media

Revision ID: e5f6bbcef989
Revises: df7f510f5272
Create Date: 2025-12-17 00:41:51.747273

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql
from sqlalchemy.dialects.postgresql import ENUM
from common.utils.utils_alembic import create_table_safely, create_index_if_not_exists


# revision identifiers, used by Alembic.
revision: str = 'e5f6bbcef989'
down_revision: Union[str, None] = 'df7f510f5272'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    # Ensure site_profile value exists in the posttype enum (safe for fresh and existing DBs)
    op.execute("ALTER TYPE social.posttype ADD VALUE IF NOT EXISTS 'site_profile'")

    # Create ENUM references for use in tables (enums already exist from schema file)
    post_type = ENUM('general', 'update', 'achievement', 'question', 'poll', 'repost',
                     'trial_announcement', 'trial_update', 'advertisement', 'highlight',
                     'publication', 'event', 'kitsa_announcement', 'job_posting', 'other',
                     'site_profile',
                     name='posttype', schema='social', create_type=False)
    visibility_type = ENUM('public', 'network', 'organization', 'private', 
                          name='visibilitytype', schema='social', create_type=False)
    comment_status = ENUM('active', 'edited', 'deleted', 'flagged', 
                         name='commentstatus', schema='social', create_type=False)

    # Create posts table
    create_table_safely('posts',
    [
        sa.Column('id', sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column('post_uq_id', sa.String(50), nullable=False),
        sa.Column('user_id', sa.BigInteger(), nullable=False),
        sa.Column('organization_id', sa.BigInteger(), nullable=True),
        sa.Column('parent_post_id', sa.BigInteger(), nullable=True),
        sa.Column('content', sa.Text(), nullable=False),
        sa.Column('post_type', post_type, nullable=False, server_default='update'),
        sa.Column('visibility', visibility_type, nullable=False, server_default='public'),
        sa.Column('tags', postgresql.ARRAY(sa.String()), nullable=True, server_default='{}'),
        sa.Column('post_metadata', postgresql.JSONB(), nullable=True, server_default='{}'),
        sa.Column('like_count', sa.Integer(), nullable=False, server_default='0'),
        sa.Column('comment_count', sa.Integer(), nullable=False, server_default='0'),
        sa.Column('repost_count', sa.Integer(), nullable=False, server_default='0'),
        sa.Column('view_count', sa.Integer(), nullable=False, server_default='0'),
        sa.Column('is_edited', sa.Boolean(), nullable=False, server_default='false'),
        sa.Column('edited_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('is_deleted', sa.Boolean(), nullable=False, server_default='false'),
        sa.Column('deleted_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('created_by', sa.BigInteger(), nullable=True),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_by', sa.BigInteger(), nullable=True),
    ],
    [
        sa.PrimaryKeyConstraint('id'),
        sa.ForeignKeyConstraint(['user_id'], ['users.users.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['organization_id'], ['users.organizations.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['parent_post_id'], ['social.posts.id'], ondelete='CASCADE'),
    ],
        schema='social'
    )

    # Create post_media table
    create_table_safely('post_media',
    [
        sa.Column('id', sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column('post_id', sa.BigInteger(), nullable=False),
        sa.Column('media_type', sa.String(50), nullable=False),
        sa.Column('media_original_url', sa.String(512), nullable=False),
        sa.Column('filename', sa.String(255), nullable=True),
        sa.Column('media_thumbnail_url', sa.String(512), nullable=True),
        sa.Column('media_medium_url', sa.String(512), nullable=True),
        sa.Column('title', sa.String(255), nullable=True),
        sa.Column('description', sa.Text(), nullable=True),
        sa.Column('alt_text', sa.String(255), nullable=True),
        sa.Column('media_order', sa.Integer(), nullable=True, server_default='0'),
        sa.Column('file_size', sa.BigInteger(), nullable=True),
        sa.Column('mime_type', sa.String(100), nullable=True),
        sa.Column('width', sa.Integer(), nullable=True),
        sa.Column('height', sa.Integer(), nullable=True),
        sa.Column('duration', sa.Integer(), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('created_by', sa.BigInteger(), nullable=True),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_by', sa.BigInteger(), nullable=True),
    ],
    [
        sa.PrimaryKeyConstraint('id'),
        sa.ForeignKeyConstraint(['post_id'], ['social.posts.id'], ondelete='CASCADE'),
        sa.UniqueConstraint('post_id', 'media_original_url', name='uq_social_post_media'),
    ],
        schema='social'
    )

    # Create follows table
    create_table_safely('follows',
    [
        sa.Column('id', sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column('follower_user_id', sa.BigInteger(), nullable=False),
        sa.Column('following_user_id', sa.BigInteger(), nullable=True),
        sa.Column('following_org_id', sa.BigInteger(), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('created_by', sa.BigInteger(), nullable=True),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_by', sa.BigInteger(), nullable=True),
    ],
    [
        sa.PrimaryKeyConstraint('id'),
        sa.ForeignKeyConstraint(['follower_user_id'], ['users.users.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['following_user_id'], ['users.users.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['following_org_id'], ['users.organizations.id'], ondelete='CASCADE'),
        sa.UniqueConstraint('follower_user_id', 'following_user_id', 'following_org_id', name='uq_social_follows'),
    ],
        schema='social'
    )

    # Create likes table
    create_table_safely('likes',
    [
        sa.Column('id', sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column('user_id', sa.BigInteger(), nullable=False),
        sa.Column('post_id', sa.BigInteger(), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('created_by', sa.BigInteger(), nullable=True),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_by', sa.BigInteger(), nullable=True),
    ],
    [
        sa.PrimaryKeyConstraint('id'),
        sa.ForeignKeyConstraint(['user_id'], ['users.users.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['post_id'], ['social.posts.id'], ondelete='CASCADE'),
        sa.UniqueConstraint('user_id', 'post_id', name='uq_social_likes'),
    ],
        schema='social'
    )

    # Create comments table
    create_table_safely('comments',
    [
        sa.Column('id', sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column('post_id', sa.BigInteger(), nullable=False),
        sa.Column('user_id', sa.BigInteger(), nullable=False),
        sa.Column('parent_comment_id', sa.BigInteger(), nullable=True),
        sa.Column('content', sa.Text(), nullable=False),
        sa.Column('like_count', sa.Integer(), nullable=False, server_default='0'),
        sa.Column('reply_count', sa.Integer(), nullable=False, server_default='0'),
        sa.Column('status', comment_status, nullable=False, server_default='active'),
        sa.Column('is_edited', sa.Boolean(), nullable=False, server_default='false'),
        sa.Column('edited_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('is_deleted', sa.Boolean(), nullable=False, server_default='false'),
        sa.Column('deleted_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('comment_metadata', postgresql.JSONB(), nullable=True, server_default='{}'),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('created_by', sa.BigInteger(), nullable=True),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_by', sa.BigInteger(), nullable=True),
    ],
    [
        sa.PrimaryKeyConstraint('id'),
        sa.ForeignKeyConstraint(['post_id'], ['social.posts.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['user_id'], ['users.users.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['parent_comment_id'], ['social.comments.id'], ondelete='CASCADE'),
    ],
        schema='social'
    )

    # Create bookmarks table
    create_table_safely('bookmarks',
    [
        sa.Column('id', sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column('user_id', sa.BigInteger(), nullable=False),
        sa.Column('post_id', sa.BigInteger(), nullable=False),
        sa.Column('tags', sa.ARRAY(sa.String()), nullable=False, server_default='{}'),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('created_by', sa.BigInteger(), nullable=True),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_by', sa.BigInteger(), nullable=True),
    ],
    [
        sa.PrimaryKeyConstraint('id'),
        sa.ForeignKeyConstraint(['user_id'], ['users.users.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['post_id'], ['social.posts.id'], ondelete='CASCADE'),
        sa.UniqueConstraint('user_id', 'post_id', name='uq_social_bookmarks'),
    ],
        schema='social'
    )

    # Create post_templates table
    create_table_safely(
        'post_templates',
        [
            sa.Column('id', sa.BigInteger(), autoincrement=True, nullable=False),
            sa.Column('template_uq_id', sa.String(100), nullable=False),
            # Identity
            sa.Column('name', sa.String(255), nullable=False),
            sa.Column('slug', sa.String(100), nullable=False),
            sa.Column('description', sa.Text(), nullable=True),
            sa.Column('icon', sa.String(100), nullable=True),
            # Block definitions stored as JSONB
            sa.Column(
                'blocks',
                postgresql.JSONB(),
                nullable=False,
                server_default=sa.text("'[]'::jsonb"),
            ),
            # Flags
            sa.Column('is_system',  sa.Boolean(), nullable=False, server_default='false'),
            sa.Column('is_active',  sa.Boolean(), nullable=False, server_default='true'),
            sa.Column('is_deleted', sa.Boolean(), nullable=False, server_default='false'),
            # Audit columns (from CustomBase)
            sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
            sa.Column('created_by', sa.BigInteger(), nullable=True),
            sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
            sa.Column('updated_by', sa.BigInteger(), nullable=True),
        ],
        [
            sa.PrimaryKeyConstraint('id'),
            sa.UniqueConstraint('template_uq_id', name='uq_social_post_template_uq_id'),
            sa.UniqueConstraint('slug', name='uq_social_post_template_slug'),
        ],
        schema='social',
    )

    create_index_if_not_exists(
        'ix_social_post_templates_template_uq_id',
        'post_templates',
        ['template_uq_id'],
        schema='social',
        unique=True,
    )
    create_index_if_not_exists(
        'ix_social_post_templates_slug',
        'post_templates',
        ['slug'],
        schema='social',
        unique=True,
    )
    create_index_if_not_exists(
        'ix_social_post_templates_is_active_is_deleted',
        'post_templates',
        ['is_active', 'is_deleted'],
        schema='social',
    )


def downgrade() -> None:
    """Downgrade schema."""
    # Drop tables in reverse order (respecting foreign key dependencies)
    op.drop_index('ix_social_post_templates_is_active_is_deleted', table_name='post_templates', schema='social')
    op.drop_index('ix_social_post_templates_slug', table_name='post_templates', schema='social')
    op.drop_index('ix_social_post_templates_template_uq_id', table_name='post_templates', schema='social')
    op.drop_table('post_templates', schema='social')
    op.drop_table('bookmarks', schema='social')
    op.drop_table('comments', schema='social')
    op.drop_table('likes', schema='social')
    op.drop_table('follows', schema='social')
    op.drop_table('post_media', schema='social')
    op.drop_table('posts', schema='social')
