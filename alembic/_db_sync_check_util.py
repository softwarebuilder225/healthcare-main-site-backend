#!/usr/bin/env python3
import os
import sys
import argparse
import importlib
import json
import logging
import re
import traceback
from typing import Dict, List, Any, Tuple, Set, Optional, Union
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

# Import the new database connection functions
from common.db.session import get_sync_connection_url, close_ssh_tunnel, init_sync_db_engine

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
        project: str = 'kitsa',
        env_region: str = 'us-east-1'
    ):
        self.stage = stage
        self.project = project
        self.env_region = env_region
        
        # Convert single module to list for consistent handling
        if isinstance(models_modules, str):
            self.models_modules = [models_modules]
        else:
            self.models_modules = models_modules
            
        self.alembic_ini_path = alembic_ini_path
        self.detailed = detailed
        self.fix_suggestions = fix_suggestions
        self.issues = []
        
        # Initialize database engine and connection
        self.engine = None
        self.inspector = None

    def setup_connections(self):
        """Set up database connections and import models using the new connection method"""
        try:
            # Initialize the sync database engine (handles SSH tunnel automatically)
            init_sync_db_engine()
            
            # Get connection URL using the standard method
            connection_url = get_sync_connection_url()
            
            print("****Connecting to database using standard configuration****")
            
            # Create SQLAlchemy engine
            self.engine = create_engine(connection_url)
            
            # Import SQLAlchemy models using a safer approach
            try:
                self.metadata = self._load_models_safely()
                        
            except Exception as e:
                logger.error(f"Failed to import SQLAlchemy models: {e}")
                raise
                
            # Set up Alembic
            self.alembic_config = Config(self.alembic_ini_path)
            self.alembic_config.set_main_option('script_location', 'alembic')
            
            return True
        except Exception as e:
            logger.error(f"Failed to set up connections: {e}")
            logger.error(traceback.format_exc())
            return False

    def _load_models_safely(self):
        """Load SQLAlchemy models safely to avoid circular imports and metadata conflicts"""
        # Create a fresh metadata instance
        metadata = MetaData()
        
        for module_name in self.models_modules:
            try:
                logger.info(f"Attempting to import module: {module_name}")
                
                # Try to import the module
                module = importlib.import_module(module_name)
                
                # Look for Base class or metadata in the module
                base_class = None
                module_metadata = None
                
                # Check for common Base class names
                for attr_name in ['Base', 'base', 'BaseModel']:
                    if hasattr(module, attr_name):
                        potential_base = getattr(module, attr_name)
                        if hasattr(potential_base, 'metadata'):
                            base_class = potential_base
                            module_metadata = potential_base.metadata
                            break
                
                # If no Base found, look for metadata directly
                if module_metadata is None:
                    if hasattr(module, 'metadata'):
                        module_metadata = module.metadata
                
                if module_metadata is not None:
                    # Copy tables from the module's metadata to our metadata
                    for table_name, table in module_metadata.tables.items():
                        if table_name not in metadata.tables:
                            # Create a copy of the table with our metadata
                            # Don't pass the name parameter to avoid schema duplication
                            new_table = table.tometadata(metadata)
                            logger.debug(f"Added table {table_name} from {module_name}")
                        else:
                            logger.debug(f"Table {table_name} already exists, skipping")
                    
                    logger.info(f"Successfully loaded {len(module_metadata.tables)} tables from {module_name}")
                else:
                    # Fallback: look for individual model classes
                    table_count = 0
                    for name in dir(module):
                        obj = getattr(module, name)
                        if (hasattr(obj, '__table__') and 
                            hasattr(obj.__table__, 'name') and 
                            obj.__table__.name not in metadata.tables):
                            try:
                                # Copy the table to our metadata
                                obj.__table__.tometadata(metadata)
                                table_count += 1
                                logger.debug(f"Added table {obj.__table__.name} from class {name}")
                            except Exception as e:
                                logger.warning(f"Could not add table {obj.__table__.name}: {e}")
                    
                    if table_count > 0:
                        logger.info(f"Loaded {table_count} tables from individual classes in {module_name}")
                    else:
                        logger.warning(f"No SQLAlchemy models found in {module_name}")
                        
            except ImportError as e:
                logger.error(f"Failed to import module {module_name}: {e}")
                # Don't raise here, continue with other modules
                continue
            except Exception as e:
                logger.error(f"Error processing module {module_name}: {e}")
                continue
        
        if not metadata.tables:
            raise ValueError("No SQLAlchemy tables found in any of the specified modules")
        
        logger.info(f"Total tables loaded: {len(metadata.tables)}")
        for table_name in sorted(metadata.tables.keys()):
            logger.debug(f"  - {table_name}")
        
        return metadata

    def check_sync(self) -> Tuple[SyncStatus, List[SyncIssue]]:
        """Check synchronization and return status with detailed issues"""
        if not self.setup_connections():
            return SyncStatus.UNKNOWN, [SyncIssue(SyncIssueType.UNKNOWN, "setup", "Failed to setup connections")]
        
        try:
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
            
            # Determine overall status
            if not self.issues:
                return SyncStatus.IN_SYNC, self.issues
            else:
                high_severity_issues = [issue for issue in self.issues if issue.severity == "high"]
                if high_severity_issues:
                    return SyncStatus.OUT_OF_SYNC, self.issues
                else:
                    return SyncStatus.PARTIALLY_SYNCED, self.issues
                    
        except Exception as e:
            logger.error(f"Error during sync check: {e}")
            logger.error(traceback.format_exc())
            self.issues.append(SyncIssue(
                SyncIssueType.UNKNOWN, 
                "general", 
                f"Error during sync check: {str(e)}"
            ))
            return SyncStatus.UNKNOWN, self.issues
        finally:
            # Clean up resources using the standard method
            close_ssh_tunnel()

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
                schema, table_name = table_key.split('.', 1)
                schemas_to_check.add(schema)
                self.model_tables.add(table_key)
                if schema not in self.model_tables_by_schema:
                    self.model_tables_by_schema[schema] = set()
                self.model_tables_by_schema[schema].add(table_name)
            else:
                # Table has no explicit schema, assume it belongs to 'public'
                schema = 'public'
                table_name = table_key
                schemas_to_check.add(schema)
                full_table_key = f"{schema}.{table_name}"
                self.model_tables.add(full_table_key)
                if schema not in self.model_tables_by_schema:
                    self.model_tables_by_schema[schema] = set()
                self.model_tables_by_schema[schema].add(table_name)
    
        # Get database tables and cache their information
        self.db_tables = set()
        
        for schema in schemas_to_check:
            try:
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
                    
                    try:
                        # Cache detailed table information
                        self.schema_info[schema]['table_details'][table] = {
                            'columns': self.inspector.get_columns(table, schema=schema),
                            'indexes': self.inspector.get_indexes(table, schema=schema),
                            'foreign_keys': self.inspector.get_foreign_keys(table, schema=schema),
                            'pk_constraint': self.inspector.get_pk_constraint(table, schema=schema),
                            'unique_constraints': self.inspector.get_unique_constraints(table, schema=schema)
                        }
                    except Exception as e:
                        logger.warning(f"Could not load details for table {schema}.{table}: {e}")
                        
            except Exception as e:
                logger.warning(f"Could not access schema {schema}: {e}")
                continue
    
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
                issue.suggest_fix(f"Run 'alembic revision --autogenerate' to create migration for table {table_name}")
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
                issue.suggest_fix(f"Either create a SQLAlchemy model for {table_name} or remove the table from database")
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
        if '.' in table_name:
            schema, actual_table_name = table_name.split('.', 1)
        else:
            schema, actual_table_name = 'public', table_name
        
        # Check if we have cached info for this table
        if (schema not in self.schema_info or 
            actual_table_name not in self.schema_info[schema]['table_details']):
            logger.warning(f"No cached information for table {table_name}")
            return
        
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
                issue.suggest_fix(f"Run 'alembic revision --autogenerate' to create migration for column {col_name}")
            self.issues.append(issue)
        
        for col_name in db_columns.keys() - model_columns.keys():
            issue = SyncIssue(
                SyncIssueType.EXTRA_COLUMN, 
                f"{table_name}.{col_name}", 
                f"Column '{col_name}' exists in database table but not in model",
                severity="medium"
            )
            if self.fix_suggestions:
                issue.suggest_fix(f"Either add column {col_name} to model or create migration to remove it")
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
                    f"Column '{col_name}' nullable mismatch: model={model_col.nullable}, db={db_col['nullable']}"
                )
                if self.fix_suggestions:
                    issue.suggest_fix(f"Update model or create migration to fix nullable constraint for {col_name}")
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
        
        # Special handling for DateTime with timezone
        if isinstance(model_type, sa.DateTime):
            if hasattr(model_type, 'timezone') and model_type.timezone:
                # Model has timezone=True, should match timestamptz or "timestamp with time zone"
                if any(tz_type in db_type_str for tz_type in ['timestamptz', 'timestamp with time zone']):
                    return  # This is a match, no issue
                elif 'timestamp' in db_type_str and 'without' not in db_type_str:
                    return  # Also acceptable
            else:
                # Model has timezone=False or None, should match timestamp without timezone
                if any(no_tz_type in db_type_str for no_tz_type in ['timestamp without time zone', 'timestamp']):
                    return  # This is a match, no issue
        
        # Handle SQLAlchemy DateTime type that gets reported as 'datetime' 
        if model_type_str in ['datetime', 'datetime true', 'datetime timezone=true']:
            if any(ts_type in db_type_str for ts_type in ['timestamp', 'timestamptz', 'timestamp with time zone']):
                return  # This is acceptable
        
        # Special case for string length
        if isinstance(model_type, sa.String) and hasattr(model_type, 'length'):
            if model_type.length and 'varchar' in db_type_str:
                # Extract length from db_type_str if present
                import re
                length_match = re.search(r'varchar\((\d+)\)', str(db_type).lower())
                if length_match:
                    db_length = int(length_match.group(1))
                    if model_type.length != db_length:
                        issue = SyncIssue(
                            SyncIssueType.TYPE_MISMATCH,
                            f"{table_name}.{col_name}",
                            f"Column '{col_name}' string length mismatch: model={model_type.length}, db={db_length}"
                        )
                        if self.fix_suggestions:
                            issue.suggest_fix(f"Update model or create migration to fix length for {col_name}")
                        self.issues.append(issue)
                        return
                    
        # Basic type name check - only report if it's truly a mismatch
        if model_type_str not in db_type_str and db_type_str not in model_type_str:
            # Additional lenient checks before reporting an issue
            compatible_pairs = [
                (['datetime', 'timestamp'], ['timestamp', 'timestamptz', 'timestamp with time zone', 'timestamp without time zone']),
                (['integer', 'int'], ['integer', 'int', 'bigint']),
                (['biginteger', 'bigint'], ['bigint', 'integer']),
                (['varchar', 'string'], ['varchar', 'character varying', 'text']),
                (['text'], ['text', 'varchar', 'character varying']),
                (['boolean', 'bool'], ['boolean', 'bool']),
                (['numeric', 'decimal'], ['numeric', 'decimal']),
                (['float', 'real'], ['real', 'double precision', 'float']),
            ]
            
            is_compatible = False
            for model_types, db_types in compatible_pairs:
                if any(mt in model_type_str for mt in model_types) and any(dt in db_type_str for dt in db_types):
                    is_compatible = True
                    break
            
            if not is_compatible:
                issue = SyncIssue(
                    SyncIssueType.TYPE_MISMATCH,
                    f"{table_name}.{col_name}",
                    f"Column '{col_name}' type mismatch: model={model_type_str}, db={db_type_str}"
                )
                if self.fix_suggestions:
                    issue.suggest_fix(f"Update model type or create migration to fix type for {col_name}")
                self.issues.append(issue)

    def _check_default_value(self, table_name: str, col_name: str, model_col: Column, db_col: Dict):
        """Check if default values match between model and database"""
        if 'default' not in db_col:
            return
            
        # Handle different types of server_default objects
        if model_col.server_default:
            if hasattr(model_col.server_default, 'arg'):
                model_default = str(model_col.server_default.arg)
            else:
                model_default = str(model_col.server_default)
        else:
            model_default = None
            
        db_default = db_col['default']
        
        # Normalize for comparison
        if model_default and db_default:
            # Simple string comparison for now - this could be enhanced
            if model_default.strip("'\"") != str(db_default).strip("'\""):
                issue = SyncIssue(
                    SyncIssueType.DEFAULT_MISMATCH,
                    f"{table_name}.{col_name}",
                    f"Column '{col_name}' default value mismatch: model={model_default}, db={db_default}",
                    severity="medium"
                )
                if self.fix_suggestions:
                    issue.suggest_fix(f"Update model default or create migration for {col_name}")
                self.issues.append(issue)

    def _check_table_indexes(self, table_name: str):
        """Compare indexes between SQLAlchemy model and database table"""
        # Parse schema and table
        if '.' in table_name:
            schema, actual_table_name = table_name.split('.', 1)
        else:
            schema, actual_table_name = 'public', table_name
        
        # Check if we have cached info for this table
        if (schema not in self.schema_info or 
            actual_table_name not in self.schema_info[schema]['table_details']):
            return
        
        # Get database indexes and constraints from cached data
        db_details = self.schema_info[schema]['table_details'][actual_table_name]
        db_indexes = db_details['indexes']
        db_unique_constraints = db_details['unique_constraints']
        pk_constraint = db_details['pk_constraint']
        db_foreign_keys = db_details['foreign_keys']
        
        # Build comprehensive sets of constraint-related index names
        constraint_related_indexes = set()
        
        # 1. Primary key constraint index
        if pk_constraint and pk_constraint.get('name'):
            constraint_related_indexes.add(pk_constraint['name'])
        
        # 2. Unique constraint indexes
        for uc in db_unique_constraints:
            if uc.get('name'):
                constraint_related_indexes.add(uc['name'])
        
        # 3. Foreign key constraint indexes (these are often auto-created)
        for fk in db_foreign_keys:
            if fk.get('name'):
                constraint_related_indexes.add(fk['name'])
        
        # 4. Find indexes that support constraints by matching column sets
        model_table = self.metadata.tables[table_name]
        model_constraints_column_sets = []
        
        # Get model unique constraints
        model_unique_constraints = [c for c in model_table.constraints if isinstance(c, sa.UniqueConstraint)]
        for uc in model_unique_constraints:
            model_constraints_column_sets.append(set(col.name for col in uc.columns))
        
        # Get model primary key
        if model_table.primary_key:
            model_constraints_column_sets.append(set(col.name for col in model_table.primary_key.columns))
        
        # Get model foreign keys
        model_fks = [c for c in model_table.constraints if isinstance(c, sa.ForeignKeyConstraint)]
        for fk in model_fks:
            model_constraints_column_sets.append(set(col.name for col in fk.columns))
        
        # Match database indexes to model constraints by column sets
        for db_idx in db_indexes:
            if db_idx.get('column_names'):
                db_idx_columns = set(db_idx['column_names'])
                # If this index's columns match any model constraint, it's constraint-related
                if any(db_idx_columns == model_cols for model_cols in model_constraints_column_sets):
                    constraint_related_indexes.add(db_idx['name'])
        
        # Get explicitly defined model indexes (not constraint-generated)
        model_indexes = list(model_table.indexes)
        model_indexes_by_name = {idx.name: idx for idx in model_indexes if idx.name}
        db_indexes_by_name = {idx['name']: idx for idx in db_indexes}
        
        # Check for missing indexes (model indexes not in database)
        for idx_name, model_idx in model_indexes_by_name.items():
            if idx_name not in db_indexes_by_name:
                issue = SyncIssue(
                    SyncIssueType.INDEX_MISMATCH,
                    f"{table_name}.{idx_name}",
                    f"Index '{idx_name}' exists in model but not in database"
                )
                if self.fix_suggestions:
                    issue.suggest_fix(f"Create migration to add index {idx_name}")
                self.issues.append(issue)
        
        # Check for extra indexes (database indexes not in model and not constraint-related)
        for idx_name, db_idx in db_indexes_by_name.items():
            if (idx_name not in model_indexes_by_name and 
                idx_name not in constraint_related_indexes):
                
                # This is a true standalone index that doesn't correspond to any model constraint or explicit index
                issue = SyncIssue(
                    SyncIssueType.INDEX_MISMATCH,
                    f"{table_name}.{idx_name}",
                    f"Index '{idx_name}' exists in database but not in model (standalone index)",
                    severity="medium"
                )
                if self.fix_suggestions:
                    issue.suggest_fix(f"Either add index to model or remove from database if not needed")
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
        if '.' in table_name:
            schema, actual_table_name = table_name.split('.', 1)
        else:
            schema, actual_table_name = 'public', table_name
        
        # Check if we have cached info for this table
        if (schema not in self.schema_info or 
            actual_table_name not in self.schema_info[schema]['table_details']):
            return
        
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
                unique_covered_columns_sets.append(set(uc['column_names']))
        
        # Add unique indexes columns
        for idx in db_unique_indexes:
            if idx.get('column_names'):
                unique_covered_columns_sets.append(set(idx['column_names']))
        
        # Add primary key columns
        if pk_constraint and pk_constraint.get('constrained_columns'):
            unique_covered_columns_sets.append(set(pk_constraint['constrained_columns']))
        
        # Check each model constraint once
        for uc_name, model_uc in model_unique_by_name.items():
            model_columns = set(col.name for col in model_uc.columns)
            
            # Check if this constraint is covered by any database constraint/index
            constraint_found = any(model_columns == db_columns for db_columns in unique_covered_columns_sets)
            
            if not constraint_found:
                issue = SyncIssue(
                    SyncIssueType.CONSTRAINT_MISMATCH,
                    f"{table_name}.{uc_name}",
                    f"Unique constraint '{uc_name}' exists in model but not in database"
                )
                if self.fix_suggestions:
                    issue.suggest_fix(f"Create migration to add unique constraint {uc_name}")
                self.issues.append(issue)

    def _check_alembic_status(self):
        """Check Alembic migration history against database"""
        try:
            # Get current revision from database
            with self.engine.connect() as connection:
                migration_context = MigrationContext.configure(connection)
                current_rev = migration_context.get_current_revision()
            
            # Get script directory
            script_dir = ScriptDirectory.from_config(self.alembic_config)
            
            # Get head revision
            head_rev = script_dir.get_current_head()
            
            if current_rev != head_rev:
                issue = SyncIssue(
                    SyncIssueType.MIGRATION_DISCREPANCY,
                    "alembic",
                    f"Database revision '{current_rev}' does not match head revision '{head_rev}'"
                )
                if self.fix_suggestions:
                    issue.suggest_fix("Run 'alembic upgrade head' to apply pending migrations")
                self.issues.append(issue)
                
        except Exception as e:
            issue = SyncIssue(
                SyncIssueType.MIGRATION_DISCREPANCY,
                "alembic",
                f"Error checking Alembic status: {str(e)}"
            )
            self.issues.append(issue)

    def _check_foreign_keys(self, table_name: str):
        """Compare foreign keys between SQLAlchemy model and database table"""
        # Parse schema and table
        if '.' in table_name:
            schema, actual_table_name = table_name.split('.', 1)
        else:
            schema, actual_table_name = 'public', table_name
        
        # Check if we have cached info for this table
        if (schema not in self.schema_info or 
            actual_table_name not in self.schema_info[schema]['table_details']):
            return
        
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
            model_columns = [col.name for col in model_fk.columns]
            model_ref_table = list(model_fk.elements)[0].column.table.name
            model_ref_columns = [elem.column.name for elem in model_fk.elements]
            
            # Look for matching FK in database
            for i, db_fk in enumerate(db_fks):
                if (set(model_columns) == set(db_fk['constrained_columns']) and
                    model_ref_table == db_fk['referred_table'] and
                    set(model_ref_columns) == set(db_fk['referred_columns'])):
                    matched_model_fks.add(id(model_fk))
                    matched_db_fks.add(i)
                    break
                    
        # Report model FKs not found in database
        for model_fk in model_fks:
            if id(model_fk) not in matched_model_fks:
                issue = SyncIssue(
                    SyncIssueType.FOREIGN_KEY_MISMATCH,
                    f"{table_name}.{model_fk.name or 'unnamed_fk'}",
                    f"Foreign key exists in model but not in database"
                )
                if self.fix_suggestions:
                    issue.suggest_fix("Create migration to add foreign key constraint")
                self.issues.append(issue)

        
        # Report database FKs not found in model
        for i, db_fk in enumerate(db_fks):
            if i not in matched_db_fks:
                issue = SyncIssue(
                    SyncIssueType.FOREIGN_KEY_MISMATCH,
                    f"{table_name}.{db_fk['name']}",
                    f"Foreign key exists in database but not in model",
                    severity="medium"
                )
                if self.fix_suggestions:
                    issue.suggest_fix("Either add foreign key to model or remove from database")
                self.issues.append(issue)


def main(event):
    stage = event.get("stage")                            # Stage (dev, stg, prd)
    models = event.get("models")                           # SQLAlchemy models module path (e.g. 'myapp.models' or list of modules)
    alembic_ini = event.get("alembic-ini", "alembic.ini")       # Path to the Alembic .ini file
    detailed = event.get("detailed", True)                   # Include detailed checks for indexes, constraints, and default values
    fix_suggestions = event.get("fix_suggestions", False)            # Include suggestions for fixing issues
    format = event.get("format", "text")                   # Output format (text or json) 

    # Convert models to list if it's a comma-separated string
    if isinstance(models, str) and ',' in models:
        models = [model.strip() for model in models.split(',')]
    
    # Create the checker
    checker = DatabaseSyncChecker(
        stage=stage,
        models_modules=models,
        alembic_ini_path=alembic_ini,
        detailed=detailed,
        fix_suggestions=fix_suggestions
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
        # Text output with improved formatting
        print(f"\nDatabase Sync Status: {status.value}")
        print(f"Found {len(issues)} issues")
        
        if issues:
            # Group issues by category and table for better presentation
            issues_by_category = {}
            table_issues = {}
            general_issues = []
            
            for issue in issues:
                # Categorize issues
                if issue.location in ["alembic", "general", "setup"]:
                    general_issues.append(issue)
                else:
                    # Extract table name from location (e.g., "sites.users.column" -> "sites.users")
                    if '.' in issue.location:
                        parts = issue.location.split('.')
                        if len(parts) >= 2:
                            table_name = '.'.join(parts[:2])  # schema.table
                        else:
                            table_name = parts[0]
                    else:
                        table_name = issue.location
                    
                    if table_name not in table_issues:
                        table_issues[table_name] = []
                    table_issues[table_name].append(issue)
                
                # Also group by issue type
                category = issue.issue_type.value
                if category not in issues_by_category:
                    issues_by_category[category] = []
                issues_by_category[category].append(issue)
            
            # Print general issues first
            if general_issues:
                print("\n" + "="*60)
                print("GENERAL ISSUES")
                print("="*60)
                for issue in general_issues:
                    print(f"[{issue.severity.upper()}] {issue.issue_type.value}: {issue.description}")
                    if issue.suggested_fix:
                        print(f"  → Suggested fix: {issue.suggested_fix}")
            
            # Print table-specific issues grouped by table
            if table_issues:
                print("\n" + "="*60)
                print("TABLE-SPECIFIC ISSUES")
                print("="*60)
                
                for table_name in sorted(table_issues.keys()):
                    table_issue_list = table_issues[table_name]
                    print(f"\nTable: {table_name}")
                    print("-" * (len(table_name) + 7))
                    
                    # Group by issue type within each table
                    table_issues_by_type = {}
                    for issue in table_issue_list:
                        issue_type = issue.issue_type.value
                        if issue_type not in table_issues_by_type:
                            table_issues_by_type[issue_type] = []
                        table_issues_by_type[issue_type].append(issue)
                    
                    for issue_type in sorted(table_issues_by_type.keys()):
                        type_issues = table_issues_by_type[issue_type]
                        if len(type_issues) == 1:
                            issue = type_issues[0]
                            print(f"  [{issue.severity.upper()}] {issue.issue_type.value}: {issue.description}")
                            if issue.suggested_fix:
                                print(f"    → Suggested fix: {issue.suggested_fix}")
                        else:
                            print(f"  [{type_issues[0].severity.upper()}] {issue_type} ({len(type_issues)} issues):")
                            for issue in type_issues:
                                # Extract just the column/component name from location
                                location_parts = issue.location.split('.')
                                if len(location_parts) > 2:
                                    component = '.'.join(location_parts[2:])
                                    # Show the full description for detailed issues, not just the component name
                                    print(f"    - {component}: {issue.description}")
                                else:
                                    # If no component can be extracted, show the full description
                                    print(f"    - {issue.description}")
                                if issue.suggested_fix:
                                    print(f"      → Suggested fix: {issue.suggested_fix}")
            
            # Summary by issue type
            print("\n" + "="*60)
            print("SUMMARY BY ISSUE TYPE")
            print("="*60)
            for category in sorted(issues_by_category.keys()):
                count = len(issues_by_category[category])
                severity_counts = {}
                for issue in issues_by_category[category]:
                    severity_counts[issue.severity] = severity_counts.get(issue.severity, 0) + 1
                
                severity_str = ", ".join([f"{count} {severity}" for severity, count in severity_counts.items()])
                print(f"  {category}: {count} issues ({severity_str})")
                
        else:
            print("\n✅ All checks passed! Database is in sync with models and migrations.")


if __name__ == "__main__":
    # Default event when running directly
    event = {
        'stage': 'dev',
        'models': ['common.sqlalchemy_models.manage',
                   'common.sqlalchemy_models.mlops',
                   'common.sqlalchemy_models.modules',
                   'common.sqlalchemy_models.operations',
                   'common.sqlalchemy_models.protocol',
                   'common.sqlalchemy_models.sites',
                   'common.sqlalchemy_models.user',
                   'common.sqlalchemy_models',                   
                   ]
    }    
        
    main(event)