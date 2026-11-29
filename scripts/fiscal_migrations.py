"""Additively migrate the exact fiscal predecessors under the existing release lock."""

from pathlib import Path
import os
import subprocess
import sys
from tempfile import TemporaryDirectory

from scripts.apply_variable_combo_migration import migrated_version
from scripts.backup_and_migrate_commissions import connection_values, perform_backup, storage_values
from scripts.backup_and_migrate_exceptional_overlap import release_lock

BASE = "0119_delivery_invite_email"
TARGET = "0121_fiscal_certificates"


def main():
    raw, url = connection_values()
    with release_lock(raw):
        current = migrated_version(raw)
        if current == TARGET:
            return
        if current != BASE:
            raise RuntimeError("Revisão fiscal de origem inesperada.")
        with TemporaryDirectory() as folder:
            perform_backup(
                url,
                storage_values(),
                Path(folder) / "database.dump",
                backup_context="fiscal-ms",
                schema_revision=BASE,
                preserve_ownership=True,
            )
        if migrated_version(raw) != BASE:
            raise RuntimeError("O banco mudou durante o backup fiscal.")
        subprocess.run(
            [sys.executable, "-m", "alembic", "upgrade", TARGET],
            check=True,
            timeout=600,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            env={**os.environ, "ORION_MIGRATION_SWITCH_ROLE": "1"},
        )
        if migrated_version(raw) != TARGET:
            raise RuntimeError("A migração fiscal não foi confirmada.")


if __name__ == "__main__":
    main()
