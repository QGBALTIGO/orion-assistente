"""Run fleet DDL with the existing migrator, leaving the core version marker intact."""

import os

from alembic import context
from sqlalchemy import create_engine
from sqlalchemy.pool import NullPool

raw = os.environ["MIGRATION_DATABASE_URL"]
if raw.startswith(("postgres://", "postgresql://")):
    raw = "postgresql+psycopg://" + raw.split("://", 1)[1]
engine = create_engine(raw, poolclass=NullPool)
try:
    with engine.begin() as db:
        if os.getenv("ORION_MIGRATION_SWITCH_ROLE") == "1":
            db.exec_driver_sql("SET LOCAL ROLE app_migrator")
        if db.exec_driver_sql("SELECT current_user").scalar_one() != "app_migrator":
            raise RuntimeError("As migrations de veículos exigem app_migrator.")
        context.configure(connection=db, version_table="alembic_fleet_version")
        with context.begin_transaction():
            context.run_migrations()
finally:
    engine.dispose()
