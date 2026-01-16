#!/usr/bin/env python3
"""
Create concurrent indexes for site filter optimization.

Usage: python create_concurrent_indexes.py
"""

import sys
import os


from sqlalchemy import create_engine, text
from common.db.session import get_sync_connection_url, close_ssh_tunnel


def create_concurrent_indexes():
    """Create concurrent indexes for site filter optimization."""
    
    connection_url = get_sync_connection_url()
    engine = create_engine(connection_url, isolation_level='AUTOCOMMIT')
    
    indexes = [
        "CREATE INDEX CONCURRENTLY IF NOT EXISTS ctgov_conditions_downcase_name_gist_trgm_idx ON ctgov.conditions USING GIST (downcase_name gist_trgm_ops);",
        "CREATE INDEX CONCURRENTLY IF NOT EXISTS ctgov_browse_conditions_downcase_mesh_term_gist_trgm_idx ON ctgov.browse_conditions USING GIST (downcase_mesh_term gist_trgm_ops);",
        "CREATE INDEX CONCURRENTLY IF NOT EXISTS ctgov_sponsors_name_gist_trgm_idx ON ctgov.sponsors USING GIST (name gist_trgm_ops);",
        "CREATE INDEX CONCURRENTLY IF NOT EXISTS ctgov_conditions_covering_idx ON ctgov.conditions (nct_id, downcase_name) INCLUDE (id);",
        "CREATE INDEX CONCURRENTLY IF NOT EXISTS ctgov_browse_conditions_covering_idx ON ctgov.browse_conditions (nct_id, downcase_mesh_term) INCLUDE (id);",
        "CREATE INDEX CONCURRENTLY IF NOT EXISTS ctgov_sponsors_covering_idx ON ctgov.sponsors (nct_id, name) INCLUDE (id);",
        "CREATE INDEX CONCURRENTLY IF NOT EXISTS idx_site_data_ctgov_trials_user_visible_count ON sites.site_data_ctgov_trials(site_id, from_user, is_visible) WHERE from_user = true AND is_visible = true;",
        
        # Token blacklist performance optimization indexes (fixed - removed NOW() predicate)
        "CREATE INDEX CONCURRENTLY IF NOT EXISTS idx_blacklisted_tokens_jti_expires ON users.blacklisted_tokens (jti, expires_at);",
        "CREATE INDEX CONCURRENTLY IF NOT EXISTS idx_blacklisted_tokens_user_id ON users.blacklisted_tokens (user_id, blacklisted_at);",
        "CREATE INDEX CONCURRENTLY IF NOT EXISTS idx_blacklisted_tokens_expires_cleanup ON users.blacklisted_tokens (expires_at);",
        
        # Token session indexes for better performance
        "CREATE INDEX CONCURRENTLY IF NOT EXISTS idx_token_sessions_refresh_jti_active ON users.token_sessions (refresh_jti, is_active) WHERE is_active = 'active';",
        "CREATE INDEX CONCURRENTLY IF NOT EXISTS idx_token_sessions_access_jti_active ON users.token_sessions (access_jti, is_active) WHERE is_active = 'active';",
        "CREATE INDEX CONCURRENTLY IF NOT EXISTS idx_token_sessions_user_id_active ON users.token_sessions (user_id, is_active, expires_at) WHERE is_active = 'active';"
    ]
    
    with engine.connect() as conn:
        for sql in indexes:
            try:
                conn.execute(text(sql))
                print(f"Created: {sql.split()[5]}")
            except Exception as e:
                print(f"Error creating index: {e}")
                return False
    
    return True


def main():
    """Main function."""
    try:
        if create_concurrent_indexes():
            print("Concurrent indexes created successfully.")
        else:
            print("Some indexes failed to create.")
            sys.exit(1)
    except Exception as e:
        print(f"Error: {e}")
        sys.exit(1)
    finally:
        try:
            close_ssh_tunnel()
        except:
            pass


if __name__ == "__main__":
    import os
    os.environ['STAGE'] = 'prd'
    main()