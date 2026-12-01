"""Private backed-up, additive fleet migration; no API startup DDL."""
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from sqlalchemy import create_engine
from sqlalchemy.engine import make_url
from sqlalchemy.pool import NullPool
from scripts.apply_variable_combo_migration import migrated_version
from scripts.backup_and_migrate_commissions import connection_values,perform_backup,storage_values
from scripts.backup_and_migrate_exceptional_overlap import release_lock

TARGET="0002_fleet_expenses"
CORE="0119_delivery_invite_email"


def version(raw):
    engine=create_engine(raw,poolclass=NullPool)
    try:
        with engine.connect() as db:
            if db.exec_driver_sql("SELECT to_regclass('public.alembic_fleet_version')").scalar_one() is None:return None
            return db.exec_driver_sql("SELECT version_num FROM public.alembic_fleet_version").scalar_one()
    finally:engine.dispose()


def main():
    raw,url=connection_values()
    runtime=make_url(os.environ["APP_DATABASE_URL"])
    if (runtime.host,runtime.port or 5432,runtime.database)!=(url.host,url.port or 5432,url.database):
        raise RuntimeError("Banco de dados divergente.")
    with release_lock(raw):
        if migrated_version(raw)!=CORE:raise RuntimeError("Revisão comercial inesperada.")
        current=version(raw)
        if current==TARGET:
            print(f"orion_fleet_schema_ready fleet={TARGET}",flush=True)
            return
        if current not in {None,"0001_delivery_fleet"}:raise RuntimeError("Revisão de veículos inesperada.")
        with TemporaryDirectory() as folder:
            perform_backup(url,storage_values(),Path(folder)/"database.dump",backup_context="delivery-fleet",
                schema_revision=CORE,preserve_ownership=True)
        if migrated_version(raw)!=CORE or version(raw)!=current:raise RuntimeError("A revisão mudou durante o backup.")
        subprocess.run([sys.executable,"-m","alembic","-n","fleet","upgrade",TARGET],check=True,timeout=600,
            env={**os.environ,"ORION_MIGRATION_SWITCH_ROLE":"1"},stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
        if version(raw)!=TARGET:raise RuntimeError("Esquema de veículos não confirmado.")
        print(f"orion_fleet_schema_ready fleet={TARGET}",flush=True)


if __name__=="__main__":
    try:main()
    except Exception as exc:
        print("orion_fleet_predeploy_failed type="+type(exc).__name__,file=sys.stderr,flush=True)
        sys.exit(3)
