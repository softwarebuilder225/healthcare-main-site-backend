import os
import boto3

from logging.config     import fileConfig
from alembic            import context

from sqlalchemy         import engine_from_config
from sqlalchemy         import pool, create_engine
from sshtunnel          import SSHTunnelForwarder


from common.utils.rds_connect_param  import rds_connect_param


# this is the Alembic Config object, which provides
# access to the values within the .ini file in use.
config = context.config

# Interpret the config file for Python logging.
# This line sets up loggers basically.
if config.config_file_name is not None:
    fileConfig(config.config_file_name)


# add your model's MetaData object here
# for 'autogenerate' support
# from myapp import mymodel
# target_metadata = mymodel.Base.metadata
target_metadata = None

# other values from the config, defined by the needs of env.py,
# can be acquired:
# my_important_option = config.get_main_option("my_important_option")
# ... etc.


def run_migrations_offline() -> None:
    """Run migrations in 'offline' mode.

    This configures the context with just a URL
    and not an Engine, though an Engine is acceptable
    here as well.  By skipping the Engine creation
    we don't even need a DBAPI to be available.

    Calls to context.execute() here emit the given string to the
    script output.

    """
    url = config.get_main_option("sqlalchemy.url")
    context.configure(
        url=url,
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
    )

    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    """Run migrations in 'online' mode.

    In this scenario we need to create an Engine
    and associate a connection with the context.

    """

    env_region      = os.environ.get('region')  or config.get_main_option("region")  or "us-east-1"
    project_name    = os.environ.get('project') or config.get_main_option("project") or "kitsa"
    stage           = os.environ.get('stage')   or config.get_main_option("stage")

    rds_pg_proxy_host, rds_pg_user, rds_pg_password, rds_pg_dbname, rds_pg_port = rds_connect_param(project_name, stage, env_region, type='website')

    dir_path = os.path.dirname(os.path.realpath(__file__))
    ssm_client   = boto3.client('ssm', region_name=env_region)
    ssh_key_path = dir_path + '/' + ssm_client.get_parameter(Name=f'/{project_name}/{stage}/cdk/kitsa_pre_cicd_infra/bastion_ec2_pem_file').get('Parameter',{}).get('Value') + '.pem'
    ssh_host     = ssm_client.get_parameter(Name=f'/{project_name}/{stage}/cdk/kitsa_pre_cicd_infra/bastion_ec2_public_dns_name').get('Parameter',{}).get('Value')
    ssh_username = ssm_client.get_parameter(Name=f'/{project_name}/{stage}/cdk/kitsa_pre_cicd_infra/bastion_ec2_username').get('Parameter',{}).get('Value')
    

    # Establish SSH tunnel
    with SSHTunnelForwarder(
        (ssh_host, 22),
        ssh_username=ssh_username,
        ssh_pkey=ssh_key_path,
        remote_bind_address=(rds_pg_proxy_host, rds_pg_port)
    ) as server:
        server.start()
        print("****SSH Tunnel Established****")
        
        # PostgreSQL connection URL via SSH tunnel
        pg_conn_url = f"postgresql://{rds_pg_user}:{rds_pg_password}@localhost:{server.local_bind_port}/{rds_pg_dbname}"
        
        # Create SQLAlchemy engine
        pg_engine = create_engine(pg_conn_url)
        
        # Configure Alembic context
        context.configure(
            connection=pg_engine.connect(),
            target_metadata=target_metadata
        )
        
        # Run migrations
        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
