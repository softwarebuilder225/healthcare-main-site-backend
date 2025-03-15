#!/usr/bin/env python3

import os
import sys
import argparse
import importlib
import json
from typing import Dict, List, Any, Tuple, Set, Optional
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
        env_name: str, 
        models_module: str, 
        alembic_ini_path: str, 
        detailed: bool = False,
        fix_suggestions: bool = True
    ):
        self.env_name = env_name
        self.models_module = models_module
        self.alembic_ini_path = alembic_ini_path
        self.detailed = detailed
        self.fix_suggestions = fix_suggestions
        self.issues = []
        
        # Load environment variables
        load_dotenv()
        
        # Database connection settings from environment variables
        self.db_host = os.getenv(f"{env_name.upper()}_DB_HOST", "localhost")
        self.db_port = os.getenv(f"{env_name.upper()}_DB_PORT", "5432")
        self.db_name = os.getenv(f"{env_name.upper()}_DB_NAME", "postgres")
        self.db_user = os.getenv(f"{env_name.upper()}_DB_USER", "postgres")
        self.db_password = os.getenv(f"{env_name.upper()}_DB_PASSWORD", "postgres")
        
        # Construct the database URL
        self.db_url = f"postgresql://{self.db_user}:{self.db_password}@{self.db_host}:{self.db_port}/{self.db_name}"

    def setup_connections(self):
        """Set up database connections and import models"""
        try:
            # Create SQLAlchemy engine
            self.engine = create_engine(self.db_url)
            self.inspector = inspect(self.engine)
            
            # Import SQLAlchemy models
            try:
                self.models = importlib.import_module(self.models_module)
                self.Base = getattr(self.models, 'Base', None)
                if not self.Base:
                    # Try to find the Base class if it's not directly exposed
                    for attr_name in dir(self.models):
                        attr = getattr(self.models, attr_name)
                        if isinstance(attr, type) and hasattr(attr, '__tablename__'):
                            # Found a model class, try to get its base
                            self.Base = attr.__base__
                            break
                
                if not self.Base:
                    raise ImportError(f"Could not find SQLAlchemy Base class in module {self.models_module}")
                    
                self.metadata = self.Base.metadata
                
            except ImportError as e:
                logger.error(f"Failed to import models from {self.models_module}: {e}")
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
            # Check database schema against SQLAlchemy models
            self._check_models_vs_db()
            
            # Check Alembic migration history
            self._check_alembic_status()
            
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
            logger.error(f"Error during sync check: {e}")
            self.issues.append(SyncIssue(
                SyncIssueType.UNKNOWN, 
                "general", 
                f"Error during sync check: {str(e)}"
            ))
            return SyncStatus.UNKNOWN, self.issues

    def _check_models_vs_db(self):
        """Compare SQLAlchemy models with the actual database schema"""
        # Get database tables
        db_tables = set(self.inspector.get_table_names())
        
        # Get model tables
        model_tables = set(self.metadata.tables.keys())
        
        # Check for missing or extra tables
        for table_name in model_tables - db_tables:
            self.issues.append(SyncIssue(
                SyncIssueType.MISSING_TABLE, 
                table_name, 
                f"Table '{table_name}' exists in SQLAlchemy models but not in the database"
            ).suggest_fix(f"Create migration to add table '{table_name}'") if self.fix_suggestions else None)
        
        for table_name in db_tables - model_tables:
            # Skip alembic_version table
            if table_name == 'alembic_version':
                continue
                
            self.issues.append(SyncIssue(
                SyncIssueType.EXTRA_TABLE, 
                table_name, 
                f"Table '{table_name}' exists in the database but not in SQLAlchemy models",
                severity="medium"
            ).suggest_fix(f"Either add model for '{table_name}' or create migration to remove it") if self.fix_suggestions else None)
        
        # Check columns for tables that exist in both
        for table_name in model_tables.intersection(db_tables):
            self._check_table_columns(table_name)
            
            if self.detailed:
                self._check_table_indexes(table_name)
                self._check_table_constraints(table_name)

    def _check_table_columns(self, table_name: str):
        """Compare columns between SQLAlchemy model and database table"""
        # Get database columns
        db_columns = {col['name']: col for col in self.inspector.get_columns(table_name)}
        
        # Get model columns
        model_table = self.metadata.tables[table_name]
        model_columns = {col.name: col for col in model_table.columns}
        
        # Check for missing or extra columns
        for col_name in model_columns.keys() - db_columns.keys():
            self.issues.append(SyncIssue(
                SyncIssueType.MISSING_COLUMN, 
                f"{table_name}.{col_name}", 
                f"Column '{col_name}' exists in model but not in database table"
            ).suggest_fix(f"Create migration to add column '{col_name}' to table '{table_name}'") if self.fix_suggestions else None)
        
        for col_name in db_columns.keys() - model_columns.keys():
            self.issues.append(SyncIssue(
                SyncIssueType.EXTRA_COLUMN, 
                f"{table_name}.{col_name}", 
                f"Column '{col_name}' exists in database table but not in model",
                severity="medium"
            ).suggest_fix(f"Either update model to include '{col_name}' or create migration to remove it") if self.fix_suggestions else None)
        
        # Check column properties for columns that exist in both
        for col_name in model_columns.keys() & db_columns.keys():
            model_col = model_columns[col_name]
            db_col = db_columns[col_name]
            
            # Check nullability
            if model_col.nullable != db_col['nullable']:
                self.issues.append(SyncIssue(
                    SyncIssueType.NULLABLE_MISMATCH, 
                    f"{table_name}.{col_name}", 
                    f"Nullability mismatch: model={model_col.nullable}, db={db_col['nullable']}"
                ).suggest_fix(f"Create migration to set '{col_name}' nullable={model_col.nullable}") if self.fix_suggestions else None)
            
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
                    self.issues.append(SyncIssue(
                        SyncIssueType.TYPE_MISMATCH, 
                        f"{table_name}.{col_name}", 
                        f"String length mismatch: model={model_length}, db={db_length}"
                    ).suggest_fix(f"Create migration to alter column '{col_name}' type to VARCHAR({model_length})") if self.fix_suggestions else None)
                    return
                    
        # Basic type name check
        if model_type_str not in db_type_str and db_type_str not in model_type_str:
            self.issues.append(SyncIssue(
                SyncIssueType.TYPE_MISMATCH, 
                f"{table_name}.{col_name}", 
                f"Type mismatch: model={model_type}, db={db_type}"
            ).suggest_fix(f"Create migration to alter column '{col_name}' type to match model") if self.fix_suggestions else None)

    def _check_default_value(self, table_name: str, col_name: str, model_col: Column, db_col: Dict):
        """Check if default values match between model and database"""
        if 'default' not in db_col:
            return
            
        model_default = model_col.server_default.arg.text if model_col.server_default else None
        db_default = db_col['default']
        
        # Normalize for comparison
        if model_default and db_default:
            model_default = model_default.strip("'").lower()
            db_default = str(db_default).strip("'").lower()
            
            # Remove prefix like 'nextval(' for sequences
            if 'nextval(' in db_default:
                return  # Skip sequence defaults
                
            if model_default != db_default:
                self.issues.append(SyncIssue(
                    SyncIssueType.DEFAULT_MISMATCH, 
                    f"{table_name}.{col_name}", 
                    f"Default value mismatch: model='{model_default}', db='{db_default}'",
                    severity="medium"
                ).suggest_fix(f"Create migration to alter column '{col_name}' default to '{model_default}'") if self.fix_suggestions else None)

    def _check_table_indexes(self, table_name: str):
        """Compare indexes between SQLAlchemy model and database table"""
        # Get database indexes
        db_indexes = self.inspector.get_indexes(table_name)
        db_indexes_by_name = {idx['name']: idx for idx in db_indexes}
        
        # Get model indexes
        model_table = self.metadata.tables[table_name]
        model_indexes = list(model_table.indexes)
        model_indexes_by_name = {idx.name: idx for idx in model_indexes}
        
        # Check for missing indexes
        for idx_name, model_idx in model_indexes_by_name.items():
            if idx_name not in db_indexes_by_name:
                self.issues.append(SyncIssue(
                    SyncIssueType.INDEX_MISMATCH, 
                    f"{table_name}.index.{idx_name}", 
                    f"Index '{idx_name}' exists in model but not in database",
                    severity="medium"
                ).suggest_fix(f"Create migration to add index '{idx_name}' on {table_name}") if self.fix_suggestions else None)
                continue
                
            # Check index columns
            model_cols = sorted([col.name for col in model_idx.columns])
            db_cols = sorted(db_indexes_by_name[idx_name]['column_names'])
            
            if model_cols != db_cols:
                self.issues.append(SyncIssue(
                    SyncIssueType.INDEX_MISMATCH, 
                    f"{table_name}.index.{idx_name}", 
                    f"Index column mismatch: model={model_cols}, db={db_cols}",
                    severity="medium"
                ).suggest_fix(f"Create migration to drop and recreate index '{idx_name}' on {table_name}") if self.fix_suggestions else None)
        
        # Check for extra indexes (excluding primary key and unique constraints)
        for idx_name, db_idx in db_indexes_by_name.items():
            if not db_idx['unique'] and idx_name not in model_indexes_by_name:
                self.issues.append(SyncIssue(
                    SyncIssueType.INDEX_MISMATCH, 
                    f"{table_name}.index.{idx_name}", 
                    f"Index '{idx_name}' exists in database but not in model",
                    severity="low"
                ).suggest_fix(f"Either add index '{idx_name}' to model or create migration to remove it") if self.fix_suggestions else None)

    def _check_table_constraints(self, table_name: str):
        """Compare constraints between SQLAlchemy model and database table"""
        # Check unique constraints
        self._check_unique_constraints(table_name)
        
        # Check foreign keys
        self._check_foreign_keys(table_name)

    def _check_unique_constraints(self, table_name: str):
        """Compare unique constraints between SQLAlchemy model and database table"""
        # Get database unique constraints
        db_unique = self.inspector.get_unique_constraints(table_name)
        db_unique_by_name = {uc['name']: uc for uc in db_unique if uc['name']}
        
        # Get model unique constraints
        model_table = self.metadata.tables[table_name]
        model_unique = [c for c in model_table.constraints if isinstance(c, sa.UniqueConstraint)]
        model_unique_by_name = {uc.name: uc for uc in model_unique if uc.name}
        
        # Some unique constraints may be unnamed, so also check by columns
        for uc_name, model_uc in model_unique_by_name.items():
            if uc_name not in db_unique_by_name:
                model_cols = sorted([col.name for col in model_uc.columns])
                # Check if it exists by columns
                found = False
                for db_uc in db_unique:
                    db_cols = sorted(db_uc['column_names'])
                    if model_cols == db_cols:
                        found = True
                        break
                        
                if not found:
                    self.issues.append(SyncIssue(
                        SyncIssueType.CONSTRAINT_MISMATCH, 
                        f"{table_name}.constraint.{uc_name}", 
                        f"Unique constraint '{uc_name}' on columns {model_cols} exists in model but not in database",
                        severity="medium"
                    ).suggest_fix(f"Create migration to add unique constraint on {model_cols}") if self.fix_suggestions else None)

    def _check_foreign_keys(self, table_name: str):
        """Compare foreign keys between SQLAlchemy model and database table"""
        # Get database foreign keys
        db_fks = self.inspector.get_foreign_keys(table_name)
        
        # Get model foreign keys
        model_table = self.metadata.tables[table_name]
        model_fks = [c for c in model_table.constraints if isinstance(c, sa.ForeignKeyConstraint)]
        
        # Check for missing foreign keys in database
        for model_fk in model_fks:
            model_cols = [col.name for col in model_fk.columns]
            model_ref_table = list(model_fk.elements)[0].column.table.name
            model_ref_cols = [fk.column.name for fk in model_fk.elements]
            
            # Try to find a matching FK in the database
            found = False
            for db_fk in db_fks:
                if db_fk['referred_table'] == model_ref_table and \
                   sorted(db_fk['constrained_columns']) == sorted(model_cols) and \
                   sorted(db_fk['referred_columns']) == sorted(model_ref_cols):
                    found = True
                    break
                    
            if not found:
                self.issues.append(SyncIssue(
                    SyncIssueType.FOREIGN_KEY_MISMATCH, 
                    f"{table_name}.fk.{model_fk.name}", 
                    f"Foreign key from {model_cols} to {model_ref_table}({model_ref_cols}) exists in model but not in database",
                    severity="medium"
                ).suggest_fix(f"Create migration to add foreign key constraint") if self.fix_suggestions else None)
        
        # Check for extra foreign keys in database
        for db_fk in db_fks:
            db_cols = db_fk['constrained_columns']
            db_ref_table = db_fk['referred_table']
            db_ref_cols = db_fk['referred_columns']
            
            # Try to find a matching FK in the model
            found = False
            for model_fk in model_fks:
                model_cols = [col.name for col in model_fk.columns]
                model_ref_table = list(model_fk.elements)[0].column.table.name
                model_ref_cols = [fk.column.name for fk in model_fk.elements]
                
                if model_ref_table == db_ref_table and \
                   sorted(model_cols) == sorted(db_cols) and \
                   sorted(model_ref_cols) == sorted(db_ref_cols):
                    found = True
                    break
                    
            if not found:
                self.issues.append(SyncIssue(
                    SyncIssueType.FOREIGN_KEY_MISMATCH, 
                    f"{table_name}.fk.{db_fk['name']}", 
                    f"Foreign key from {db_cols} to {db_ref_table}({db_ref_cols}) exists in database but not in model",
                    severity="low"
                ).suggest_fix(f"Either add foreign key to model or create migration to remove it") if self.fix_suggestions else None)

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
                
                self.issues.append(SyncIssue(
                    SyncIssueType.MIGRATION_DISCREPANCY, 
                    "alembic_version", 
                    message
                ).suggest_fix(suggestion) if self.fix_suggestions else None)
        except Exception as e:
            logger.error(f"Error checking Alembic status: {e}")
            self.issues.append(SyncIssue(
                SyncIssueType.MIGRATION_DISCREPANCY, 
                "alembic_version", 
                f"Error checking Alembic status: {str(e)}"
            ))


def main():
    parser = argparse.ArgumentParser(description="Check synchronization between SQLAlchemy, Alembic, and the database")
    parser.add_argument("--environment", "-e", default="dev",
                        help="Environment to check (dev, stg, prd)")
    parser.add_argument("--models", "-m", required=True,
                        help="SQLAlchemy models module path (e.g. 'myapp.models')")
    parser.add_argument("--alembic-ini", "-a", default="alembic-dev.ini",
                        help="Path to the Alembic .ini file")
    parser.add_argument("--detailed", "-d", action="store_true",
                        help="Include detailed checks for indexes, constraints, and default values")
    parser.add_argument("--no-suggestions", action="store_true",
                        help="Don't include suggestions for fixing issues")
    parser.add_argument("--format", "-f", choices=["text", "json"], default="text",
                        help="Output format (text or json)")
    
    args = parser.parse_args()
    
    # Create the checker
    checker = DatabaseSyncChecker(
        env_name=args.environment,
        models_module=args.models,
        alembic_ini_path=args.alembic_ini,
        detailed=args.detailed,
        fix_suggestions=not args.no_suggestions
    )
    
    # Run the check
    status, issues = checker.check_sync()
    
    # Output results
    if args.format == "json":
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
    main()