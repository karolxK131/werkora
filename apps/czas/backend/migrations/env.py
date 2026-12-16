import os
import sys
from logging.config import fileConfig

from alembic import context
from sqlalchemy import engine_from_config, pool

config = context.config
if config.config_file_name is not None:
    fileConfig(config.config_file_name)

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import app.models  # noqa: E402,F401
from app.core.config import settings as app_settings  # noqa: E402
from app.core.db import Base  # noqa: E402

config.set_main_option("sqlalchemy.url",
                       (config.attributes.get("database_url") or app_settings.database_url).replace("%", "%%"))
target_metadata = Base.metadata


def _include_name(schema: str):
    """Wspólna baza: przy search_path czas,public PostgreSQL pokazuje też tabele Wycen z public – porównujemy
    (alembic check / autogenerate) tylko tabele Czasu pracy."""
    if not schema:
        return None

    def include(name, type_, parent_names):
        return type_ != "table" or name in target_metadata.tables

    return include


def run_migrations_online() -> None:
    schema = app_settings.db_schema
    connect_args = {"options": f"-csearch_path={schema},public"} if schema else {}
    connectable = engine_from_config(config.get_section(config.config_ini_section, {}), prefix="sqlalchemy.",
                                     poolclass=pool.NullPool, connect_args=connect_args)
    with connectable.connect() as connection:
        if schema:  # wspólna baza Werkora: własny schemat i własna tabela wersji (public.alembic_version = Wyceny)
            # schemat zakłada zwykle administrator bazy (deploy/werkora/initdb); CREATE SCHEMA tylko gdy go brak,
            # bo nawet IF NOT EXISTS wymaga prawa CREATE do całej bazy
            if not connection.exec_driver_sql("SELECT 1 FROM pg_namespace WHERE nspname = %s", (schema,)).scalar():
                connection.exec_driver_sql(f'CREATE SCHEMA "{schema}"')
            connection.commit()
        context.configure(connection=connection, target_metadata=target_metadata, compare_type=True,
                          version_table_schema=schema or None, include_name=_include_name(schema))
        with context.begin_transaction():
            # Blokada przed równoczesnymi migracjami; zwalniana z końcem transakcji.
            connection.exec_driver_sql("SELECT pg_advisory_xact_lock(724391002)")
            context.run_migrations()


if context.is_offline_mode():
    raise SystemExit("Tryb offline nie jest obsługiwany")
run_migrations_online()
