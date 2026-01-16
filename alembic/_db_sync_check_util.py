#!/usr/bin/env python3
import os
import sys
import argparse
import importlib
import json
import logging
import re
import traceback
import warnings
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

# Suppress warnings for PostgreSQL extension types (vector, geometry) that SQLAlchemy doesn't recognize
warnings.filterwarnings('ignore', message=r"Did not recognize type '(vector|geometry)'", category=sa.exc.SAWarning)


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

    def __str__(self):
        return f"{self.issue_type.value}: {self.location} - {self.description}"


class DatabaseSyncChecker:
    """Check synchronization between SQLAlchemy models, Alembic migrations, and database"""

    def __init__(
        self, 
        stage: str, 
        alembic_ini_path: str, 
        detailed: bool = False,
        project: str = 'kitsa',
        env_region: str = 'us-east-1'
    ):
        self.stage = stage
        self.project = project
        self.env_region = env_region
        self.alembic_ini_path = alembic_ini_path
        self.detailed = detailed
        self.issues = []
        
        # Initialize database engine and connection
        self.engine = None
        self.inspector = None
        self.db_tables_info = {}  # Will store all DB table information
        self.model_metadata = None  # Will store SQLAlchemy metadata

    def setup_connections(self):
        """Set up database connections and load all metadata"""
        try:
            # Initialize the sync database engine (handles SSH tunnel automatically)
            init_sync_db_engine()
            
            # Get connection URL using the standard method
            connection_url = get_sync_connection_url()
            
            print("****Connecting to database using standard configuration****")
            
            # Create SQLAlchemy engine
            self.engine = create_engine(connection_url)
            
            # Step 1: Read ALL tables from database (all schemas)
            print(f"\nStep 1: Reading all tables from all schemas in database...")
            self._load_database_metadata()
            
            # Step 2: Auto-discover and load SQLAlchemy models
            print(f"\nStep 2: Auto-discovering SQLAlchemy models from '_common/common/sqlalchemy_models'...")
            self.model_metadata = self._auto_discover_models()
                
            # Set up Alembic
            self.alembic_config = Config(self.alembic_ini_path)
            self.alembic_config.set_main_option('script_location', 'alembic')
            
            return True
        except Exception as e:
            logger.error(f"Failed to set up connections: {e}")
            logger.error(traceback.format_exc())
            return False

    def _load_database_metadata(self):
        """Load all table information from all schemas in the database"""
        self.inspector = inspect(self.engine)
        
        # Get all schemas in the database, excluding system schemas and public
        all_schemas = self.inspector.get_schema_names()
        schemas_to_scan = [s for s in all_schemas if s not in ['information_schema', 'pg_catalog', 'pg_toast', 'public']]
        
        print(f"\nStep 1: Reading all tables from all schemas in database...")
        logger.info(f"Found {len(schemas_to_scan)} schemas to scan: {schemas_to_scan}")
        
        total_tables = 0
        for schema in sorted(schemas_to_scan):
            try:
                # Get all tables from this schema
                db_tables = self.inspector.get_table_names(schema=schema)
                
                # Filter out alembic_version table
                db_tables = [t for t in db_tables if t != 'alembic_version']
                
                if not db_tables:
                    logger.info(f"Schema '{schema}': No tables found")
                    continue
                    
                logger.info(f"Schema '{schema}': Found {len(db_tables)} tables")
                total_tables += len(db_tables)
                
                # Load detailed information for each table
                for table_name in sorted(db_tables):
                    full_table_name = f"{schema}.{table_name}"
                    try:
                        self.db_tables_info[full_table_name] = {
                            'name': table_name,
                            'schema': schema,
                            'columns': self.inspector.get_columns(table_name, schema=schema),
                            'indexes': self.inspector.get_indexes(table_name, schema=schema),
                            'foreign_keys': self.inspector.get_foreign_keys(table_name, schema=schema),
                            'pk_constraint': self.inspector.get_pk_constraint(table_name, schema=schema),
                            'unique_constraints': self.inspector.get_unique_constraints(table_name, schema=schema)
                        }
                        logger.debug(f"  ✓ Loaded: {full_table_name} ({len(self.db_tables_info[full_table_name]['columns'])} columns)")
                    except Exception as e:
                        logger.warning(f"  ✗ Could not load details for table {full_table_name}: {e}")
            except Exception as e:
                logger.warning(f"Could not access schema {schema}: {e}")
                continue
        
        print(f"Successfully loaded metadata for {len(self.db_tables_info)} tables from {len(schemas_to_scan)} schemas")

    def _auto_discover_models(self):
        """Auto-discover all SQLAlchemy models from _common/common/sqlalchemy_models"""
        # Get the path to the models directory
        script_dir = Path(__file__).parent.absolute()
        models_base_path = script_dir.parent / '_common' / 'common' / 'sqlalchemy_models'
        
        if not models_base_path.exists():
            raise ValueError(f"Models directory not found at: {models_base_path}")
        
        logger.info(f"Scanning for models in: {models_base_path}")
        
        # Add the parent directory to sys.path if not already there
        parent_dir = str(script_dir.parent / '_common')
        if parent_dir not in sys.path:
            sys.path.insert(0, parent_dir)
        
        # Create a fresh metadata instance
        metadata = MetaData()
        
        try:
            # Import the main __init__.py which imports all models in correct order
            logger.info("Importing common.sqlalchemy_models package...")
            module = importlib.import_module('common.sqlalchemy_models')
            
            # Get the Base class
            if hasattr(module, 'Base'):
                base_class = module.Base
                module_metadata = base_class.metadata
                
                # Copy all tables to our metadata
                for table_name, table in module_metadata.tables.items():
                    if table_name not in metadata.tables:
                        table.tometadata(metadata)
                        logger.debug(f"Added table: {table_name}")
                
                logger.info(f"Loaded {len(module_metadata.tables)} tables from main Base")
            else:
                raise ValueError("No Base class found in common.sqlalchemy_models")
            
            # Also import ctgov_clone which has its own separate Base
            try:
                logger.info("Importing ctgov_clone models (separate Base)...")
                ctgov_module = importlib.import_module('common.sqlalchemy_models.ctgov_clone')
                if hasattr(ctgov_module, 'Base'):
                    ctgov_base = ctgov_module.Base
                    ctgov_metadata = ctgov_base.metadata
                    
                    # Copy ctgov tables to our metadata
                    for table_name, table in ctgov_metadata.tables.items():
                        if table_name not in metadata.tables:
                            table.tometadata(metadata)
                            logger.debug(f"Added ctgov table: {table_name}")
                    
                    logger.info(f"Loaded {len(ctgov_metadata.tables)} tables from ctgov_clone Base")
            except Exception as e:
                logger.warning(f"Could not load ctgov_clone models: {e}")
                
        except Exception as e:
            logger.error(f"Error loading models: {e}")
            logger.error(traceback.format_exc())
            raise
        
        if not metadata.tables:
            raise ValueError("No SQLAlchemy tables found in models")
        
        logger.info(f"Total tables discovered: {len(metadata.tables)}")
        print(f"Successfully discovered {len(metadata.tables)} model tables")
        for table_name in sorted(metadata.tables.keys()):
            logger.debug(f"  - {table_name}")
        
        return metadata

    def check_sync(self) -> Tuple[SyncStatus, List[SyncIssue]]:
        """Check synchronization and return status with detailed issues"""
        if not self.setup_connections():
            return SyncStatus.UNKNOWN, [SyncIssue(SyncIssueType.UNKNOWN, "setup", "Failed to setup connections")]
        
        try:
            # Step 3: Compare database tables with models table-by-table
            print("\nStep 3: Comparing database tables with SQLAlchemy models...")
            self._compare_db_vs_models()
            
            # Step 4: Check Alembic migration history
            print("\nStep 4: Checking Alembic migration status...")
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

    def _compare_db_vs_models(self):
        """Compare database tables with SQLAlchemy models - database first approach"""
        # Get all database table names
        db_table_names = set(self.db_tables_info.keys())
        
        # Get all model table names (normalize to schema.table format)
        model_table_names = set()
        for table_key in self.model_metadata.tables.keys():
            if '.' in table_key:
                model_table_names.add(table_key)
            else:
                # Add schema prefix if not present
                model_table_names.add(f"{self.db_schema}.{table_key}")
        
        print(f"\nDatabase has {len(db_table_names)} tables")
        print(f"Models define {len(model_table_names)} tables")
        
        # Tables in database but not in models
        extra_db_tables = db_table_names - model_table_names
        if extra_db_tables:
            print(f"\nTables in DATABASE but NOT in MODELS: {len(extra_db_tables)}")
            for table_name in sorted(extra_db_tables):
                issue = SyncIssue(
                    SyncIssueType.EXTRA_TABLE,
                    table_name,
                    f"Table exists in database but has no corresponding SQLAlchemy model",
                    severity="medium"
                )
                self.issues.append(issue)
        
        # Tables in models but not in database
        missing_db_tables = model_table_names - db_table_names
        if missing_db_tables:
            print(f"\nTables in MODELS but NOT in DATABASE: {len(missing_db_tables)}")
            for table_name in sorted(missing_db_tables):
                issue = SyncIssue(
                    SyncIssueType.MISSING_TABLE,
                    table_name,
                    f"SQLAlchemy model exists but table is missing from database",
                    severity="high"
                )
                self.issues.append(issue)
        
        # Tables that exist in both - compare them in detail
        common_tables = db_table_names & model_table_names
        print(f"\nComparing {len(common_tables)} common tables...")
        
        for table_name in sorted(common_tables):
            self._compare_table_details(table_name)
    
    def _compare_table_details(self, full_table_name: str):
        """Compare a single table's details between database and model"""
        # Get database table info
        db_info = self.db_tables_info[full_table_name]
        table_name_only = db_info['name']
        
        # Get model table info (try both with and without schema prefix)
        model_table = None
        if full_table_name in self.model_metadata.tables:
            model_table = self.model_metadata.tables[full_table_name]
        elif table_name_only in self.model_metadata.tables:
            model_table = self.model_metadata.tables[table_name_only]
        
        if model_table is None:
            logger.warning(f"Could not find model table for {full_table_name}")
            return
        
        # Compare columns
        self._compare_columns(full_table_name, db_info, model_table)
        
        # Compare constraints if detailed mode
        if self.detailed:
            # Skip index checking - indexes are not defined in SQLAlchemy models
            # self._compare_indexes(full_table_name, db_info, model_table)
            self._compare_constraints(full_table_name, db_info, model_table)
    
    def _compare_columns(self, full_table_name: str, db_info: Dict, model_table: Table):
        """Compare columns between database and model for a specific table"""
        # Get database columns
        db_columns = {col['name']: col for col in db_info['columns']}
        
        # Get model columns
        model_columns = {col.name: col for col in model_table.columns}
        
        # Columns in database but not in model
        extra_columns = set(db_columns.keys()) - set(model_columns.keys())
        for col_name in extra_columns:
            db_col = db_columns[col_name]
            issue = SyncIssue(
                SyncIssueType.EXTRA_COLUMN,
                f"{full_table_name}.{col_name}",
                f"Column exists in database but not in model (type: {db_col['type']})",
                severity="medium"
            )
            self.issues.append(issue)
        
        # Columns in model but not in database
        missing_columns = set(model_columns.keys()) - set(db_columns.keys())
        for col_name in missing_columns:
            model_col = model_columns[col_name]
            issue = SyncIssue(
                SyncIssueType.MISSING_COLUMN,
                f"{full_table_name}.{col_name}",
                f"Column exists in model but not in database (type: {model_col.type})",
                severity="high"
            )
            self.issues.append(issue)
        
        # Compare columns that exist in both
        common_columns = set(db_columns.keys()) & set(model_columns.keys())
        for col_name in common_columns:
            self._compare_column_properties(full_table_name, col_name, db_columns[col_name], model_columns[col_name])
    
    def _compare_column_properties(self, table_name: str, col_name: str, db_col: Dict, model_col: Column):
        """Compare properties of a single column between database and model"""
        # Check nullability
        if model_col.nullable != db_col['nullable']:
            issue = SyncIssue(
                SyncIssueType.NULLABLE_MISMATCH,
                f"{table_name}.{col_name}",
                f"Column '{col_name}' nullable mismatch - Database: {db_col['nullable']}, Model: {model_col.nullable}",
                severity="high"
            )
            self.issues.append(issue)
        
        # Check data type
        self._compare_column_type(table_name, col_name, model_col, db_col)
        
        # Check default value if detailed mode
        if self.detailed and (model_col.server_default is not None or db_col.get('default') is not None):
            self._check_default_value(table_name, col_name, model_col, db_col)

    def _compare_column_type(self, table_name: str, col_name: str, model_col: Column, db_col: Dict):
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
                            f"Column '{col_name}' string length mismatch - Model: {model_type.length}, Database: {db_length}"
                        )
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
                    f"Column '{col_name}' type mismatch - Model: {model_type_str}, Database: {db_type_str}"
                )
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
                    f"Column '{col_name}' default value mismatch - Model: {model_default}, Database: {db_default}",
                    severity="medium"
                )
                self.issues.append(issue)

    def _compare_indexes(self, full_table_name: str, db_info: Dict, model_table: Table):
        """Compare indexes between database and model for a specific table"""
        db_indexes = db_info['indexes']
        db_unique_constraints = db_info['unique_constraints']
        pk_constraint = db_info['pk_constraint']
        db_foreign_keys = db_info['foreign_keys']
        
        # Build comprehensive sets of constraint-related index names
        constraint_related_indexes = set()
        
        # 1. Primary key constraint index
        if pk_constraint and pk_constraint.get('name'):
            constraint_related_indexes.add(pk_constraint['name'])
        
        # 2. Unique constraint indexes
        for uc in db_unique_constraints:
            if uc.get('name'):
                constraint_related_indexes.add(uc['name'])
        
        # 3. Foreign key constraint indexes
        for fk in db_foreign_keys:
            if fk.get('name'):
                constraint_related_indexes.add(fk['name'])
        
        # 4. Find indexes that support constraints by matching column sets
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
                if any(db_idx_columns == model_cols for model_cols in model_constraints_column_sets):
                    constraint_related_indexes.add(db_idx['name'])
        
        # Get explicitly defined model indexes
        model_indexes = list(model_table.indexes)
        model_indexes_by_name = {idx.name: idx for idx in model_indexes if idx.name}
        db_indexes_by_name = {idx['name']: idx for idx in db_indexes}
        
        # Check for missing indexes
        for idx_name, model_idx in model_indexes_by_name.items():
            if idx_name not in db_indexes_by_name:
                issue = SyncIssue(
                    SyncIssueType.INDEX_MISMATCH,
                    f"{full_table_name}.{idx_name}",
                    f"Index exists in model but not in database"
                )
                self.issues.append(issue)
        
        # Check for extra standalone indexes
        for idx_name, db_idx in db_indexes_by_name.items():
            if (idx_name not in model_indexes_by_name and 
                idx_name not in constraint_related_indexes):
                issue = SyncIssue(
                    SyncIssueType.INDEX_MISMATCH,
                    f"{full_table_name}.{idx_name}",
                    f"Standalone index exists in database but not in model",
                    severity="medium"
                )
                self.issues.append(issue)
    
    def _compare_constraints(self, full_table_name: str, db_info: Dict, model_table: Table):
        """Compare constraints between database and model for a specific table"""
        # Compare unique constraints
        self._compare_unique_constraints(full_table_name, db_info, model_table)
        
        # Compare foreign keys
        self._compare_foreign_keys(full_table_name, db_info, model_table)
    
    def _compare_unique_constraints(self, full_table_name: str, db_info: Dict, model_table: Table):
        """Compare unique constraints between database and model"""
        db_unique = db_info['unique_constraints']
        db_unique_indexes = [idx for idx in db_info['indexes'] if idx.get('unique', False)]
        pk_constraint = db_info['pk_constraint']
        
        # Get model unique constraints
        model_unique = [c for c in model_table.constraints if isinstance(c, sa.UniqueConstraint)]
        model_unique_by_name = {uc.name: uc for uc in model_unique if uc.name}
        
        # Track column sets covered by unique constraints/indexes in database
        unique_covered_columns_sets = []
        
        for uc in db_unique:
            if uc.get('column_names'):
                unique_covered_columns_sets.append(set(uc['column_names']))
        
        for idx in db_unique_indexes:
            if idx.get('column_names'):
                unique_covered_columns_sets.append(set(idx['column_names']))
        
        if pk_constraint and pk_constraint.get('constrained_columns'):
            unique_covered_columns_sets.append(set(pk_constraint['constrained_columns']))
        
        # Check model constraints
        for uc_name, model_uc in model_unique_by_name.items():
            model_columns = set(col.name for col in model_uc.columns)
            constraint_found = any(model_columns == db_columns for db_columns in unique_covered_columns_sets)
            
            if not constraint_found:
                issue = SyncIssue(
                    SyncIssueType.CONSTRAINT_MISMATCH,
                    f"{full_table_name}.{uc_name}",
                    f"Unique constraint exists in model but not in database"
                )
                self.issues.append(issue)
    
    def _compare_foreign_keys(self, full_table_name: str, db_info: Dict, model_table: Table):
        """Compare foreign keys between database and model"""
        db_fks = db_info['foreign_keys']
        model_fks = [c for c in model_table.constraints if isinstance(c, sa.ForeignKeyConstraint)]
        
        matched_model_fks = set()
        matched_db_fks = set()
        
        # Match model FKs to database FKs
        for model_fk in model_fks:
            try:
                model_columns = [col.name for col in model_fk.columns]
                # Safely get referenced table - may fail if table doesn't exist in metadata
                try:
                    model_ref_table = list(model_fk.elements)[0].column.table.name
                    model_ref_columns = [elem.column.name for elem in model_fk.elements]
                except Exception as e:
                    # FK references a table not in our metadata (e.g., ctgov.studies)
                    logger.warning(f"Could not resolve FK {model_fk.name} in {full_table_name}: {e}")
                    continue
                
                for i, db_fk in enumerate(db_fks):
                    if (set(model_columns) == set(db_fk['constrained_columns']) and
                        model_ref_table == db_fk['referred_table'] and
                        set(model_ref_columns) == set(db_fk['referred_columns'])):
                        matched_model_fks.add(id(model_fk))
                        matched_db_fks.add(i)
                        break
            except Exception as e:
                logger.warning(f"Error processing model FK in {full_table_name}: {e}")
                continue
        
        # Report unmatched model FKs
        for model_fk in model_fks:
            if id(model_fk) not in matched_model_fks:
                model_columns = [col.name for col in model_fk.columns]
                model_ref_table = list(model_fk.elements)[0].column.table.name
                model_ref_columns = [elem.column.name for elem in model_fk.elements]
                
                issue = SyncIssue(
                    SyncIssueType.FOREIGN_KEY_MISMATCH,
                    f"{full_table_name}.{model_fk.name or 'unnamed_fk'}",
                    f"Foreign key exists in model but not in database - Columns: {model_columns} -> {model_ref_table}({model_ref_columns})",
                    severity="high"
                )
                self.issues.append(issue)
        
        # Report unmatched database FKs
        for i, db_fk in enumerate(db_fks):
            if i not in matched_db_fks:
                issue = SyncIssue(
                    SyncIssueType.FOREIGN_KEY_MISMATCH,
                    f"{full_table_name}.{db_fk['name']}",
                    f"Foreign key exists in database but not in model - Columns: {db_fk['constrained_columns']} -> {db_fk['referred_table']}({db_fk['referred_columns']})",
                    severity="medium"
                )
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
                self.issues.append(issue)
                
        except Exception as e:
            issue = SyncIssue(
                SyncIssueType.MIGRATION_DISCREPANCY,
                "alembic",
                f"Error checking Alembic status: {str(e)}"
            )
            self.issues.append(issue)


def main(event):
    stage = event.get("stage", "dev")                      # Stage (dev, stg, prd)
    alembic_ini = event.get("alembic-ini", "alembic.ini")  # Path to the Alembic .ini file
    detailed = event.get("detailed", True)                  # Include detailed checks for indexes, constraints, and default values
    format_output = event.get("format", "text")             # Output format (text or json)
    
    # Create the checker (no models parameter needed - auto-discovery, scans all schemas)
    checker = DatabaseSyncChecker(
        stage=stage,
        alembic_ini_path=alembic_ini,
        detailed=detailed
    )
    
    # Run the check
    status, issues = checker.check_sync()
    
    # Output results
    if format_output == "json":
        # JSON output
        result = {
            "status": status.value,
            "issues_count": len(issues),
            "issues": [
                {
                    "type": issue.issue_type.value,
                    "location": issue.location,
                    "description": issue.description,
                    "severity": issue.severity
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
    import os
    os.environ['STAGE'] = 'dev'
    
    # Simple event - no models parameter needed, scans all schemas!
    event = {
        'stage': 'dev',
        'detailed': True,
        'format': 'text'
    }
        
    main(event)