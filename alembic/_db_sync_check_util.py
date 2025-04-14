#!/usr/bin/env python3

import os
import boto3
import sys
import argparse
import importlib
import json
from typing import Dict, List, Any, Tuple, Set, Optional, Union
import logging
import re
from enum import Enum
from pathlib import Path
import sqlalchemy as sa
from sqlalchemy import create_engine, inspect, MetaData, Table, Column, text
from sqlalchemy.ext.declarative import declarative_base
from sqlalchemy.orm import sessionmaker
from sqlalchemy.engine import reflection
from dotenv import load_dotenv
from alembic.migration import MigrationContext
from alembic.config import Config
from alembic.script import ScriptDirectory
from alembic.runtime.environment import EnvironmentContext
from difflib import unified_diff
import traceback

from sshtunnel import SSHTunnelForwarder
from common.utils.rds_connect_param import rds_connect_param

# Configure logging
logging.basicConfig(level=logging.INFO, format='%(levelname)s: %(message)s')
logger = logging.getLogger('db_sync_checker')


class SyncStatus(Enum):
    IN_SYNC = "In Sync"
    OUT_OF_SYNC = "Out of Sync"
    PARTIALLY_SYNCED = "Partially Synced"
    UNKNOWN = "Unknown"


class SyncIssueType(Enum):
    MISSING_TABLE = "Missing Table"
    EXTRA_TABLE = "Extra Table"
    MISSING_COLUMN = "Missing Column"
    EXTRA_COLUMN = "Extra Column"
    TYPE_MISMATCH = "Column Type Mismatch"
    NULLABLE_MISMATCH = "Column Nullable Mismatch"
    CONSTRAINT_MISMATCH = "Constraint Mismatch"
    INDEX_MISMATCH = "Index Mismatch"
    FOREIGN_KEY_MISMATCH = "Foreign Key Mismatch"
    DEFAULT_MISMATCH = "Default Value Mismatch"
    MIGRATION_DISCREPANCY = "Migration Discrepancy"
    UNKNOWN = "Unknown Issue"


class SyncIssue:
    def __init__(self, issue_type: SyncIssueType, location: str, description: str, severity: str = "high"):
        self.issue_type = issue_type
        self.location = location
        self.description = description
        self.severity = severity
        self.suggested_fix = None

    def __str__(self):
        return f"{self.issue_type.value}: {self.location} - {self.description}"

    def suggest_fix(self, suggestion: str):
        self.suggested_fix = suggestion
        return self


class DatabaseSyncChecker:
    """Check synchronization between SQLAlchemy models, Alembic migrations, and database"""

    def __init__(
        self, 
        stage: str, 
        models_modules: Union[str, List[str]], 
        alembic_ini_path: str, 
        detailed: bool = False,
        fix_suggestions: bool = True,
        project : str = 'kitsa',
        env_region: str = 'us-east-1'
    ):
        self.stage              = stage
        self.project            = project
        self.env_region         = env_region
        
        # Convert single module to list for consistent handling
        if isinstance(models_modules, str):
            self.models_modules = [models_modules]
        else:
            self.models_modules = models_modules
            
        self.alembic_ini_path   = alembic_ini_path
        self.detailed           = detailed
        self.fix_suggestions    = fix_suggestions
        self.issues = []

        # Make connection with DB        
        self.rds_pg_proxy_host, self.rds_pg_user, self.rds_pg_password, self.rds_pg_dbname, self.rds_pg_port = rds_connect_param(self.project, self.stage, self.env_region)

        dir_path = os.path.dirname(os.path.realpath(__file__))
        ssm_client   = boto3.client('ssm', region_name=self.env_region)
        self.ssh_key_path = dir_path + '/' + ssm_client.get_parameter(Name=f'/{self.project}/{self.stage}/cdk/kitsa_pre_cicd_infra/bastion_ec2_pem_file').get('Parameter',{}).get('Value') + '.pem'
        self.ssh_host     = ssm_client.get_parameter(Name=f'/{self.project}/{self.stage}/cdk/kitsa_pre_cicd_infra/bastion_ec2_public_dns_name').get('Parameter',{}).get('Value')
        self.ssh_username = ssm_client.get_parameter(Name=f'/{self.project}/{self.stage}/cdk/kitsa_pre_cicd_infra/bastion_ec2_username').get('Parameter',{}).get('Value')
    
    def setup_connections(self):
        """Set up database connections and import models"""
        try:
            # Create SSH tunnel - but don't start it yet
            self.server = SSHTunnelForwarder(
                (self.ssh_host, 22),
                ssh_username=self.ssh_username,
                ssh_pkey=self.ssh_key_path,
                remote_bind_address=(self.rds_pg_proxy_host, 5432)
            )
            
            # Import SQLAlchemy models from multiple modules
            try:
                # Create combined metadata
                self.metadata = MetaData()
                self.Base = None
                
                for module_name in self.models_modules:
                    logger.info(f"Importing models from {module_name}")
                    module = importlib.import_module(module_name)
                    
                    # Look for Base class if we haven't found it yet
                    if not self.Base:
                        base = getattr(module, 'Base', None)
                        if base:
                            self.Base = base
                        else:
                            # Try to find the Base class if it's not directly exposed
                            for attr_name in dir(module):
                                attr = getattr(module, attr_name)
                                if isinstance(attr, type) and hasattr(attr, '__tablename__'):
                                    # Found a model class, try to get its base
                                    self.Base = attr.__base__
                                    break
                    
                    # Add all tables from this module's metadata to our combined metadata
                    if hasattr(module, 'Base') and hasattr(module.Base, 'metadata'):
                        for table_name, table in module.Base.metadata.tables.items():
                            # Only add if table doesn't already exist in our metadata
                            if table_name not in self.metadata.tables:
                                # Use to_metadata() instead of tometadata() to address deprecation warning
                                table.to_metadata(self.metadata)
                    
                    # Look for individual models in the module
                    for attr_name in dir(module):
                        attr = getattr(module, attr_name)
                        if (isinstance(attr, type) and 
                            hasattr(attr, '__tablename__') and 
                            hasattr(attr, '__table__')):
                            
                            table_name = attr.__tablename__
                            
                            # Handle different ways schema might be specified in table_args
                            schema = 'public'
                            if hasattr(attr, '__table_args__'):
                                table_args = attr.__table_args__
                                
                                # Handle dictionary style
                                if isinstance(table_args, dict) and 'schema' in table_args:
                                    schema = table_args['schema']
                                
                                # Handle tuple style with dict as first or last element
                                elif isinstance(table_args, tuple):
                                    for arg in table_args:
                                        if isinstance(arg, dict) and 'schema' in arg:
                                            schema = arg['schema']
                                            break
                            
                            full_table_name = f"{schema}.{table_name}" if schema != 'public' else table_name
                            
                            # Only add if table doesn't already exist in our metadata
                            if full_table_name not in self.metadata.tables:
                                if hasattr(attr, '__table__'):
                                    # Use to_metadata() instead of tometadata() to address deprecation warning
                                    attr.__table__.to_metadata(self.metadata)
                
                if not self.Base:
                    raise ImportError(f"Could not find SQLAlchemy Base class in any of the provided modules")
                
                logger.info(f"Imported {len(self.metadata.tables)} tables from {len(self.models_modules)} modules")
                
            except ImportError as e:
                logger.error(f"Failed to import models: {e}")
                raise
                
            # Set up Alembic
            self.alembic_config = Config(self.alembic_ini_path)
            self.alembic_config.set_main_option('script_location', 'alembic')
            
            return True
        except Exception as e:
            logger.error(f"Failed to set up connections: {e}")
            return False

    def check_sync(self) -> Tuple[SyncStatus, List[SyncIssue]]:
        """Check synchronization and return status with detailed issues"""
        if not self.setup_connections():
            return SyncStatus.UNKNOWN, []
        
        try:
            # Start the SSH tunnel here, right before we need it
            self.server.start()
            print("****SSH Tunnel Established****")
            
            # Create the database connection after the tunnel is established
            self.db_url = f"postgresql://{self.rds_pg_user}:{self.rds_pg_password}@localhost:{self.server.local_bind_port}/{self.rds_pg_dbname}"
            self.engine = create_engine(self.db_url)
            
            # Set search path to include kitsa schema
            with self.engine.connect() as connection:
                connection.execute(text("SET search_path TO kitsa, public"))
                
            self.inspector = inspect(self.engine)
            
            # Preload schema information to avoid repeated calls
            print("Preloading schema information...")
            self._preload_schema_info()
            
            # Check database schema against SQLAlchemy models
            print("Checking models vs database...")
            self._check_models_vs_db()
            
            # Check Alembic migration history
            print("Checking Alembic status...")
            self._check_alembic_status()
            
            # Close the tunnel when we're done
            self.server.stop()
            
            # Determine overall status
            if not self.issues:
                return SyncStatus.IN_SYNC, []
            else:
                # Count high severity issues
                high_severity_issues = [i for i in self.issues if i.severity == "high"]
                if high_severity_issues:
                    return SyncStatus.OUT_OF_SYNC, self.issues
                else:
                    return SyncStatus.PARTIALLY_SYNCED, self.issues
                
        except Exception as e:
            # Make sure to close the tunnel if we hit an exception
            if hasattr(self, 'server') and self.server.is_active:
                self.server.stop()
                
            logger.error(f"Error during sync check: {e}")
            logger.error(traceback.format_exc())
            self.issues.append(SyncIssue(
                SyncIssueType.UNKNOWN, 
                "general", 
                f"Error during sync check: {str(e)}"
            ))
            return SyncStatus.UNKNOWN, self.issues

    def _preload_schema_info(self):
        """Preload schema information to avoid repeated calls to the database"""
        self.schema_info = {}
        
        # Track all schemas we need to check
        schemas_to_check = set()
        
        # Get model tables and their schemas
        self.model_tables = set()
        self.model_tables_by_schema = {}
        
        for table_key in self.metadata.tables.keys():
            # The table key in metadata will include schema if defined
            if '.' in table_key:
                schema, table_name = table_key.split('.')
                schemas_to_check.add(schema)
                
                if schema not in self.model_tables_by_schema:
                    self.model_tables_by_schema[schema] = set()
                
                self.model_tables_by_schema[schema].add(table_name)
                self.model_tables.add(table_key)  # Keep the full name for later use
            else:
                # No schema specified, assume default (public)
                schemas_to_check.add('public')
                
                if 'public' not in self.model_tables_by_schema:
                    self.model_tables_by_schema['public'] = set()
                    
                self.model_tables_by_schema['public'].add(table_key)
                self.model_tables.add(f"public.{table_key}")
    
        # Get database tables and cache their information
        self.db_tables = set()
        
        for schema in schemas_to_check:
            # Cache table list
            schema_tables = self.inspector.get_table_names(schema=schema)
            
            # Cache schema information
            self.schema_info[schema] = {
                'tables': schema_tables,
                'table_details': {}
            }
            
            for table in schema_tables:
                full_table_name = f"{schema}.{table}"
                self.db_tables.add(full_table_name)
                
                # Only fetch details for tables that exist in both model and database
                # to avoid unnecessary database calls
                if (full_table_name in self.model_tables or 
                    (schema in self.model_tables_by_schema and table in self.model_tables_by_schema[schema])):
                    
                    # Cache table details in a single call
                    self.schema_info[schema]['table_details'][table] = {
                        'columns': self.inspector.get_columns(table, schema=schema),
                        'unique_constraints': self.inspector.get_unique_constraints(table, schema=schema),
                        'indexes': self.inspector.get_indexes(table, schema=schema),
                        'pk_constraint': self.inspector.get_pk_constraint(table, schema=schema),
                        'foreign_keys': self.inspector.get_foreign_keys(table, schema=schema)
                    }
    
        # Skip alembic_version table
        if 'public.alembic_version' in self.db_tables:
            self.db_tables.remove('public.alembic_version')
            
        print(f"Preloaded information for {len(schemas_to_check)} schemas, {len(self.db_tables)} database tables")

    def _check_models_vs_db(self):
        """Compare SQLAlchemy models with the actual database schema"""
        # Check for missing tables
        for table_name in self.model_tables - self.db_tables:
            issue = SyncIssue(
                SyncIssueType.MISSING_TABLE, 
                table_name, 
                f"Table '{table_name}' exists in SQLAlchemy models but not in the database"
            )
            if self.fix_suggestions:
                issue.suggest_fix(f"Create migration to add table '{table_name}'")
            self.issues.append(issue)
        
        # Check for extra tables
        for table_name in self.db_tables - self.model_tables:
            issue = SyncIssue(
                SyncIssueType.EXTRA_TABLE, 
                table_name, 
                f"Table '{table_name}' exists in the database but not in SQLAlchemy models",
                severity="medium"
            )
            if self.fix_suggestions:
                issue.suggest_fix(f"Either add model for '{table_name}' or create migration to remove it")
            self.issues.append(issue)
        
        # Check columns for tables that exist in both
        for table_name in self.model_tables.intersection(self.db_tables):
            self._check_table_columns(table_name)
            
            if self.detailed:
                self._check_table_indexes(table_name)
                self._check_table_constraints(table_name)

    def _check_table_columns(self, table_name: str):
        """Compare columns between SQLAlchemy model and database table"""
        # Parse schema and table
        schema, actual_table_name = table_name.split('.')
        
        # Get database columns from cached info
        db_columns = {col['name']: col for col in self.schema_info[schema]['table_details'][actual_table_name]['columns']}
        
        # Get model columns
        model_table = self.metadata.tables[table_name]
        model_columns = {col.name: col for col in model_table.columns}
        
        # Check for missing or extra columns
        for col_name in model_columns.keys() - db_columns.keys():
            issue = SyncIssue(
                SyncIssueType.MISSING_COLUMN, 
                f"{table_name}.{col_name}", 
                f"Column '{col_name}' exists in model but not in database table"
            )
            if self.fix_suggestions:
                issue.suggest_fix(f"Create migration to add column '{col_name}' to table '{table_name}'")
            self.issues.append(issue)
        
        for col_name in db_columns.keys() - model_columns.keys():
            issue = SyncIssue(
                SyncIssueType.EXTRA_COLUMN, 
                f"{table_name}.{col_name}", 
                f"Column '{col_name}' exists in database table but not in model",
                severity="medium"
            )
            if self.fix_suggestions:
                issue.suggest_fix(f"Either update model to include '{col_name}' or create migration to remove it")
            self.issues.append(issue)
        
        # Check column properties for columns that exist in both
        for col_name in model_columns.keys() & db_columns.keys():
            model_col = model_columns[col_name]
            db_col = db_columns[col_name]
            
            # Check nullability
            if model_col.nullable != db_col['nullable']:
                issue = SyncIssue(
                    SyncIssueType.NULLABLE_MISMATCH, 
                    f"{table_name}.{col_name}", 
                    f"Nullability mismatch: model={model_col.nullable}, db={db_col['nullable']}"
                )
                if self.fix_suggestions:
                    issue.suggest_fix(f"Create migration to set '{col_name}' nullable={model_col.nullable}")
                self.issues.append(issue)
            
            # Check data type (this is complex and may need refinement)
            self._check_column_type(table_name, col_name, model_col, db_col)
            
            # Check default value if detailed mode
            if self.detailed and model_col.server_default is not None:
                self._check_default_value(table_name, col_name, model_col, db_col)

    def _check_column_type(self, table_name: str, col_name: str, model_col: Column, db_col: Dict):
        """Check if column types match between model and database"""
        # This is a simplified check and might need adjustments for specific types
        model_type = model_col.type
        db_type = db_col['type']
        
        # Convert both to string representations for comparison
        model_type_str = str(model_type).lower().replace('(', '').replace(')', '')
        db_type_str = str(db_type).lower().replace('(', '').replace(')', '')
        
        # Handle common type mappings
        type_map = {
            'character varying': 'varchar',
            'integer': 'int',
            'timestamp without time zone': 'timestamp',
            'timestamp with time zone': 'timestamptz',
            'double precision': 'float',
            'boolean': 'bool',
            'datetime': 'timestamp',
        }
        
        for db_name, sa_name in type_map.items():
            db_type_str = db_type_str.replace(db_name, sa_name)
        
        # Special case for string length
        if isinstance(model_type, sa.String) and hasattr(model_type, 'length'):
            model_length = model_type.length
            # Try to extract length from db_type
            db_length_match = re.search(r'varchar\((\d+)\)', str(db_type).lower())
            if db_length_match:
                db_length = int(db_length_match.group(1))
                if model_length != db_length:
                    issue = SyncIssue(
                        SyncIssueType.TYPE_MISMATCH, 
                        f"{table_name}.{col_name}", 
                        f"String length mismatch: model={model_length}, db={db_length}"
                    )
                    if self.fix_suggestions:
                        issue.suggest_fix(f"Create migration to alter column '{col_name}' type to VARCHAR({model_length})")
                    self.issues.append(issue)
                    return
                    
        # Basic type name check
        if model_type_str not in db_type_str and db_type_str not in model_type_str:
            issue = SyncIssue(
                SyncIssueType.TYPE_MISMATCH, 
                f"{table_name}.{col_name}", 
                f"Type mismatch: model={model_type}, db={db_type}"
            )
            if self.fix_suggestions:
                issue.suggest_fix(f"Create migration to alter column '{col_name}' type to match model")
            self.issues.append(issue)

    def _check_default_value(self, table_name: str, col_name: str, model_col: Column, db_col: Dict):
        """Check if default values match between model and database"""
        if 'default' not in db_col:
            return
            
        # Handle different types of server_default objects
        if model_col.server_default:
            # Check if arg is a string or an object with text attribute
            if hasattr(model_col.server_default.arg, 'text'):
                model_default = model_col.server_default.arg.text
            else:
                # If it's a string or another type without text attribute
                model_default = str(model_col.server_default.arg)
        else:
            model_default = None
            
        db_default = db_col['default']
        
        # Normalize for comparison
        if model_default and db_default:
            model_default = model_default.strip("'").lower()
            db_default = str(db_default).strip("'").lower()
            
            # Remove prefix like 'nextval(' for sequences
            if 'nextval(' in db_default:
                return  # Skip sequence defaults

            # Handle array defaults with type casting
            if model_default == '{}' and ('{}::' in db_default or db_default.startswith('{}')):
                return  # Skip array defaults with type casting
                
            if model_default != db_default:
                issue = SyncIssue(
                    SyncIssueType.DEFAULT_MISMATCH, 
                    f"{table_name}.{col_name}", 
                    f"Default value mismatch: model='{model_default}', db='{db_default}'",
                    severity="medium"
                )
                if self.fix_suggestions:
                    issue.suggest_fix(f"Create migration to alter column '{col_name}' default to '{model_default}'")
                self.issues.append(issue)

    def _check_table_indexes(self, table_name: str):
        """Compare indexes between SQLAlchemy model and database table"""
        # Parse schema and table
        schema, actual_table_name = table_name.split('.')
        
        # Get database indexes from cached data
        db_indexes = self.schema_info[schema]['table_details'][actual_table_name]['indexes']
        db_indexes_by_name = {idx['name']: idx for idx in db_indexes}
        
        # Get model indexes
        model_table = self.metadata.tables[table_name]
        model_indexes = list(model_table.indexes)
        model_indexes_by_name = {idx.name: idx for idx in model_indexes}
        
        # Check for missing indexes
        for idx_name, model_idx in model_indexes_by_name.items():
            if idx_name not in db_indexes_by_name:
                issue = SyncIssue(
                    SyncIssueType.INDEX_MISMATCH, 
                    f"{table_name}.index.{idx_name}", 
                    f"Index '{idx_name}' exists in model but not in database",
                    severity="medium"
                )
                if self.fix_suggestions:
                    issue.suggest_fix(f"Create migration to add index '{idx_name}' on {table_name}")
                self.issues.append(issue)
                continue
                
            # Check index columns
            model_cols = sorted([col.name for col in model_idx.columns])
            db_cols = sorted(db_indexes_by_name[idx_name]['column_names'])
            
            if model_cols != db_cols:
                issue = SyncIssue(
                    SyncIssueType.INDEX_MISMATCH, 
                    f"{table_name}.index.{idx_name}", 
                    f"Index column mismatch: model={model_cols}, db={db_cols}",
                    severity="medium"
                )
                if self.fix_suggestions:
                    issue.suggest_fix(f"Create migration to drop and recreate index '{idx_name}' on {table_name}")
                self.issues.append(issue)
        
        # Check for extra indexes (excluding primary key and unique constraints)
        for idx_name, db_idx in db_indexes_by_name.items():
            if not db_idx['unique'] and idx_name not in model_indexes_by_name:
                # Skip auto-generated indexes
                if idx_name.startswith('ix_') or '_pkey' in idx_name:
                    continue
                
                issue = SyncIssue(
                    SyncIssueType.INDEX_MISMATCH, 
                    f"{table_name}.index.{idx_name}", 
                    f"Index '{idx_name}' exists in database but not in model",
                    severity="low"
                )
                if self.fix_suggestions:
                    issue.suggest_fix(f"Either add index '{idx_name}' to model or create migration to remove it")
                self.issues.append(issue)

    def _check_table_constraints(self, table_name: str):
        """Compare constraints between SQLAlchemy model and database table"""
        # Check unique constraints
        self._check_unique_constraints(table_name)
        
        # Check foreign keys
        self._check_foreign_keys(table_name)

    def _check_unique_constraints(self, table_name: str):
        """Compare unique constraints between SQLAlchemy model and database table"""
        # Parse schema and table
        schema, actual_table_name = table_name.split('.')
        
        # Get database unique constraints with schema from cached data
        db_details = self.schema_info[schema]['table_details'][actual_table_name]
        db_unique = db_details['unique_constraints']
        db_unique_by_name = {uc['name']: uc for uc in db_unique if uc['name']}
        
        # Get unique indexes which may also represent unique constraints
        db_indexes = db_details['indexes']
        db_unique_indexes = [idx for idx in db_indexes if idx.get('unique', False)]
        
        # Get primary key which can also be a unique constraint
        pk_constraint = db_details['pk_constraint']
        
        # Get model unique constraints
        model_table = self.metadata.tables[table_name]
        model_unique = [c for c in model_table.constraints if isinstance(c, sa.UniqueConstraint)]
        model_unique_by_name = {uc.name: uc for uc in model_unique if uc.name}
        
        # Track the columns covered by unique constraints or indexes in the database
        # This avoids needing to check each model constraint against every DB constraint
        unique_covered_columns_sets = []
        
        # Add unique constraints columns
        for uc in db_unique:
            if uc.get('column_names'):
                unique_covered_columns_sets.append(frozenset(uc['column_names']))
        
        # Add unique indexes columns
        for idx in db_unique_indexes:
            if idx.get('column_names'):
                unique_covered_columns_sets.append(frozenset(idx['column_names']))
        
        # Add primary key columns
        if pk_constraint and pk_constraint.get('constrained_columns'):
            unique_covered_columns_sets.append(frozenset(pk_constraint['constrained_columns']))
        
        # Check each model constraint once
        for uc_name, model_uc in model_unique_by_name.items():
            model_cols_set = frozenset(col.name for col in model_uc.columns)
            
            # Skip trivial cases (single-column primary keys, etc.)
            if len(model_cols_set) <= 1:
                continue
                
            # First check by name in unique constraints
            if uc_name in db_unique_by_name:
                continue  # If found by name, we're good
                
            # Then check by column set
            if model_cols_set in unique_covered_columns_sets:
                continue  # Found an equivalent constraint in the DB
                
            # If not found by name or columns, report it
            issue = SyncIssue(
                SyncIssueType.CONSTRAINT_MISMATCH, 
                f"{table_name}.constraint.{uc_name}", 
                f"Unique constraint '{uc_name}' on columns {sorted(model_cols_set)} exists in model but not in database",
                severity="medium"
            )
            if self.fix_suggestions:
                issue.suggest_fix(f"Create migration to add unique constraint on {sorted(model_cols_set)}")
            self.issues.append(issue)

    def _check_alembic_status(self):
        """Check Alembic migration history against database"""
        try:
            # Get the current revision in the database
            with self.engine.connect() as conn:
                context = MigrationContext.configure(conn)
                db_revision = context.get_current_revision()
            
            # Get the latest revision in the Alembic scripts
            script_dir = ScriptDirectory.from_config(self.alembic_config)
            head_revision = script_dir.get_current_head()
            
            if db_revision != head_revision:
                # Get the migration that should be applied
                if db_revision is None:
                    message = "No Alembic revision found in database. Migrations have not been applied."
                    suggestion = "Run 'alembic upgrade head' to apply all migrations"
                else:
                    # Try to get more context about what's not applied
                    try:
                        db_script = script_dir.get_revision(db_revision)
                        head_script = script_dir.get_revision(head_revision)
                        
                        # Calculate the distance
                        if hasattr(script_dir, 'get_revisions'):
                            revs = list(script_dir.get_revisions(db_revision, head_revision))
                            distance = len(revs)
                            if distance > 0:
                                next_rev = revs[0]
                                message = f"Database is {distance} revisions behind. " \
                                         f"Current: {db_revision} ({db_script.doc}), " \
                                         f"Latest: {head_revision} ({head_script.doc}). " \
                                         f"Next to apply: {next_rev.revision} ({next_rev.doc})"
                                suggestion = f"Run 'alembic upgrade head' to apply all pending migrations"
                            else:
                                message = f"Database revision ({db_revision}) is ahead of Alembic head ({head_revision})"
                                suggestion = "Check if someone applied migrations outside of version control"
                        else:
                            message = f"Database revision: {db_revision}, Alembic head: {head_revision}"
                            suggestion = "Run 'alembic upgrade head' to apply all migrations"
                    except Exception as e:
                        message = f"Database revision ({db_revision}) different from Alembic head ({head_revision})"
                        suggestion = "Run 'alembic upgrade head' to apply all migrations"
                
                issue = SyncIssue(
                    SyncIssueType.MIGRATION_DISCREPANCY, 
                    "alembic_version", 
                    message
                )
                if self.fix_suggestions:
                    issue.suggest_fix(suggestion)
                self.issues.append(issue)

        except Exception as e:
            logger.error(f"Error checking Alembic status: {e}")
            issue = SyncIssue(
                SyncIssueType.MIGRATION_DISCREPANCY, 
                "alembic_version", 
                f"Error checking Alembic status: {str(e)}"
            )
            self.issues.append(issue)

    def _check_foreign_keys(self, table_name: str):
        """Compare foreign keys between SQLAlchemy model and database table"""
        # Parse schema and table
        schema, actual_table_name = table_name.split('.')
        
        # Get database foreign keys from cached data
        db_fks = self.schema_info[schema]['table_details'][actual_table_name]['foreign_keys']
        
        # Get model foreign keys
        model_table = self.metadata.tables[table_name]
        model_fks = [c for c in model_table.constraints if isinstance(c, sa.ForeignKeyConstraint)]
        
        # Track model FKs that match something in the database
        matched_model_fks = set()
        
        # Track DB FKs that match something in the model
        matched_db_fks = set()
        
        # First pass: check model FKs against database
        for model_fk in model_fks:
            model_cols = [col.name for col in model_fk.columns]
            model_ref_table = list(model_fk.elements)[0].column.table.name
            model_ref_cols = [fk.column.name for fk in model_fk.elements]
            
            # Get the schema-qualified reference table if needed
            if '.' not in model_ref_table and schema != 'public':
                model_ref_table = f"{schema}.{model_ref_table}"
            
            # Try to find a matching FK in the database
            for i, db_fk in enumerate(db_fks):
                db_ref_table = db_fk['referred_table']
                # Add schema if it's missing
                if '.' not in db_ref_table and db_fk.get('referred_schema') and db_fk['referred_schema'] != 'public':
                    db_ref_table = f"{db_fk['referred_schema']}.{db_ref_table}"
                
                if db_ref_table == model_ref_table and \
                   sorted(db_fk['constrained_columns']) == sorted(model_cols) and \
                   sorted(db_fk['referred_columns']) == sorted(model_ref_cols):
                    matched_model_fks.add(model_fk.name if model_fk.name else str(model_cols))
                    matched_db_fks.add(i)
                    break
                    
        # Report model FKs not found in database
        for model_fk in model_fks:
            if model_fk.name not in matched_model_fks and str([col.name for col in model_fk.columns]) not in matched_model_fks:
                model_cols = [col.name for col in model_fk.columns]
                model_ref_table = list(model_fk.elements)[0].column.table.name
                model_ref_cols = [fk.column.name for fk in model_fk.elements]
                
                issue = SyncIssue(
                    SyncIssueType.FOREIGN_KEY_MISMATCH, 
                    f"{table_name}.fk.{model_fk.name if model_fk.name else 'unnamed'}", 
                    f"Foreign key from {model_cols} to {model_ref_table}({model_ref_cols}) exists in model but not in database",
                    severity="medium"
                )
                if self.fix_suggestions:
                    issue.suggest_fix(f"Create migration to add foreign key constraint")
                self.issues.append(issue)

        
        # Report database FKs not found in model
        for i, db_fk in enumerate(db_fks):
            if i not in matched_db_fks:
                db_cols = db_fk['constrained_columns']
                db_ref_table = db_fk['referred_table']
                # Add schema if needed
                if '.' not in db_ref_table and db_fk.get('referred_schema') and db_fk['referred_schema'] != 'public':
                    db_ref_table = f"{db_fk['referred_schema']}.{db_ref_table}"
                
                db_ref_cols = db_fk['referred_columns']
                
                issue = SyncIssue(
                    SyncIssueType.FOREIGN_KEY_MISMATCH, 
                    f"{table_name}.fk.{db_fk['name'] if 'name' in db_fk else 'unnamed'}", 
                    f"Foreign key from {db_cols} to {db_ref_table}({db_ref_cols}) exists in database but not in model",
                    severity="low"
                )
                if self.fix_suggestions:
                    issue.suggest_fix(f"Either add foreign key to model or create migration to remove it")
                self.issues.append(issue)


def main(event):
    stage           = event.get("stage")                            # Stage (dev, stg, prd)
    models          = event.get("models")                           # SQLAlchemy models module path (e.g. 'myapp.models' or list of modules)
    alembic_ini     = event.get("alembic-ini", "alembic.ini")       # Path to the Alembic .ini file
    detailed        = event.get("detailed", True)                   # Include detailed checks for indexes, constraints, and default values
    fix_suggestions = event.get("fix_suggestions", False)            # Include suggestions for fixing issues
    format          = event.get("format", "text")                   # Output format (text or json) 

    # Convert models to list if it's a comma-separated string
    if isinstance(models, str) and ',' in models:
        models = [model.strip() for model in models.split(',')]
    
    # Create the checker
    checker = DatabaseSyncChecker(
        stage               = stage,
        models_modules      = models,
        alembic_ini_path    = alembic_ini,
        detailed            = detailed,
        fix_suggestions     = fix_suggestions
    )
    
    # Run the check
    status, issues = checker.check_sync()
    
    # Output results
    if format == "json":
        # JSON output
        result = {
            "status": status.value,
            "issues_count": len(issues),
            "issues": [
                {
                    "type": issue.issue_type.value,
                    "location": issue.location,
                    "description": issue.description,
                    "severity": issue.severity,
                    "suggested_fix": issue.suggested_fix
                } for issue in issues
            ]
        }
        print(json.dumps(result, indent=2))
    else:
        # Text output
        print(f"\nDatabase Sync Status: {status.value}")
        print(f"Found {len(issues)} issues\n")
        
        if issues:
            # Group issues by type
            issues_by_type = {}
            for issue in issues:
                if issue.issue_type not in issues_by_type:
                    issues_by_type[issue.issue_type] = []
                issues_by_type[issue.issue_type].append(issue)
            
            # Print issues by type
            for issue_type, type_issues in issues_by_type.items():
                print(f"\n{issue_type.value} ({len(type_issues)}):")
                print("-" * 40)
                
                for issue in type_issues:
                    print(f"- {issue.location}: {issue.description}")
                    if issue.suggested_fix:
                        print(f"  Fix: {issue.suggested_fix}")
                
            # Print summary of actions needed
            print("\nSuggested Actions:")
            print("-" * 40)
            
            if SyncIssueType.MISSING_TABLE in issues_by_type or SyncIssueType.MISSING_COLUMN in issues_by_type:
                print("1. Create and apply new migrations for missing tables/columns")
                
            if SyncIssueType.EXTRA_TABLE in issues_by_type or SyncIssueType.EXTRA_COLUMN in issues_by_type:
                print("2. Update SQLAlchemy models to include extra tables/columns or create migrations to remove them")
                
            if SyncIssueType.TYPE_MISMATCH in issues_by_type or SyncIssueType.NULLABLE_MISMATCH in issues_by_type:
                print("3. Create migrations to fix column type and nullable mismatches")
                
            if SyncIssueType.MIGRATION_DISCREPANCY in issues_by_type:
                print("4. Update database to latest Alembic revision")
        else:
            print("All systems are in sync! No issues found.")


if __name__ == "__main__":
    # Default event when running directly
    event = {
        'stage': 'dev',
        'models': ['sqlalchemy_models.users', 'sqlalchemy_models.smart_match', 'sqlalchemy_models.protocol',
                   'sqlalchemy_models.my_volunteers', 'sqlalchemy_models.my_trials', 'sqlalchemy_models.my_sites', 'sqlalchemy_models.insites', 
                   'sqlalchemy_models.kitsa', 'sqlalchemy_models.ie', 'sqlalchemy_models.ctgov',  'sqlalchemy_models.geodetails', 
                   'sqlalchemy_models_pg.pgmodels']
    }    
        
    main(event)