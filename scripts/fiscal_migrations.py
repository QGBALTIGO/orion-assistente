"""Qualify the core schema, back up, then upgrade the separate fiscal lineage."""

import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory

from sqlalchemy import create_engine
from sqlalchemy.engine import make_url
from sqlalchemy.pool import NullPool

from scripts.apply_variable_combo_migration import migrated_version
from scripts.backup_and_migrate_commissions import connection_values, perform_backup, storage_values
from scripts.backup_and_migrate_delivery import main as delivery_predeploy
from scripts.backup_and_migrate_exceptional_overlap import release_lock

CORE = "0119_delivery_invite_email"
TARGET = "0125_fiscal_open_mdfe"


def fiscal_revision(raw):
    engine = create_engine(raw, poolclass=NullPool)
    try:
        with engine.connect() as db:
            if (
                db.exec_driver_sql("SELECT to_regclass('public.alembic_fiscal_version')").scalar_one()
                is None
            ):
                return None
            return db.exec_driver_sql(
                "SELECT version_num FROM public.alembic_fiscal_version"
            ).scalar_one()
    finally:
        engine.dispose()


def main():
    if delivery_predeploy(audit=True) != 0:
        raise RuntimeError("Falha ao validar o esquema comercial.")
    raw, url = connection_values()
    runtime = make_url(os.environ["APP_DATABASE_URL"])
    if (runtime.host, runtime.port or 5432, runtime.database) != (
        url.host,
        url.port or 5432,
        url.database,
    ):
        raise RuntimeError("Banco do aplicativo divergente.")
    with release_lock(raw):
        if migrated_version(raw) != CORE:
            raise RuntimeError("Revisão comercial inesperada.")
        current = fiscal_revision(raw)
        if current == TARGET:
            print(f"orion_fiscal_schema_ready core={CORE} fiscal={TARGET}", flush=True)
            return
        if current not in {None, "0121_fiscal_certificates", "0122_fiscal_receipts", "0123_fiscal_submission", "0124_fiscal_sale_event"}:
            raise RuntimeError("Revisão fiscal de origem inesperada.")
        with TemporaryDirectory() as folder:
            perform_backup(
                url,
                storage_values(),
                Path(folder) / "database.dump",
                backup_context="fiscal-ms",
                schema_revision=CORE,
                preserve_ownership=True,
            )
        if migrated_version(raw) != CORE or fiscal_revision(raw) != current:
            raise RuntimeError("A revisão mudou durante o backup.")
        subprocess.run(
            [sys.executable, "-m", "alembic", "-n", "fiscal", "upgrade", TARGET],
            check=True,
            timeout=600,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            env={**os.environ, "ORION_MIGRATION_SWITCH_ROLE": "1"},
        )
        if fiscal_revision(raw) != TARGET or migrated_version(raw) != CORE:
            raise RuntimeError("A revisão fiscal não foi confirmada.")
        print(f"orion_fiscal_schema_ready core={CORE} fiscal={TARGET}", flush=True)


if __name__ == "__main__":
    try:
        main()
        from scripts.fleet_migrations import main as fleet_main
        fleet_main()
    except Exception as exc:
        print(f"orion_fiscal_predeploy_failed type={type(exc).__name__}", file=sys.stderr, flush=True)
        sys.exit(3)
