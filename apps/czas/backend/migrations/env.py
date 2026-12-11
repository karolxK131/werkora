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


def run_migrations_online() -> None:
    connectable = engine_from_config(config.get_section(config.config_ini_section, {}), prefix="sqlalchemy.",
                                     poolclass=pool.NullPool)
    with connectable.connect() as connection:
        context.configure(connection=connection, target_metadata=target_metadata, compare_type=True)
        with context.begin_transaction():
            # Blokada przed równoczesnymi migracjami; zwalniana z końcem transakcji.
            connection.exec_driver_sql("SELECT pg_advisory_xact_lock(724391002)")
            context.run_migrations()


if context.is_offline_mode():
    raise SystemExit("Tryb offline nie jest obsługiwany")
run_migrations_online()
