from sqlalchemy import create_engine
from sqlalchemy.orm import DeclarativeBase, sessionmaker

from .config import settings

# Werkora (wspólna baza): tabele Czasu pracy w schemacie settings.db_schema, a dane wspólne (firmy, konta,
# klienci, projekty Wycen) w public – search_path pozwala zostawić w kodzie i migracjach nazwy bez schematu.
_connect_args = {"options": f"-csearch_path={settings.db_schema},public"} if settings.db_schema else {}
engine = create_engine(settings.database_url, pool_pre_ping=True, connect_args=_connect_args)
SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


class Base(DeclarativeBase):
    pass


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
