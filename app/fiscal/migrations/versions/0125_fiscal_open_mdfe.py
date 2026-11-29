"""Immutable snapshots of the official MDF-e open-manifest inquiry."""

from alembic import op

revision = "0125_fiscal_open_mdfe"
down_revision = "0124_fiscal_sale_event"
branch_labels = None
depends_on = None


def upgrade():
    op.execute("""
        CREATE TABLE fiscal_manifest_checks(
          tenant_id uuid NOT NULL, establishment_id uuid NOT NULL, id uuid NOT NULL,
          requested_at timestamptz NOT NULL DEFAULT now(),
          PRIMARY KEY(tenant_id,establishment_id,id),
          FOREIGN KEY(tenant_id,establishment_id) REFERENCES fiscal_establishments(tenant_id,id));
        CREATE INDEX fiscal_manifest_check_latest ON fiscal_manifest_checks(tenant_id,establishment_id,requested_at DESC);
        CREATE TABLE fiscal_manifest_results(
          tenant_id uuid NOT NULL, establishment_id uuid NOT NULL, id uuid NOT NULL,
          recorded_at timestamptz NOT NULL DEFAULT now(), code varchar(3),
          proof bytea CHECK(octet_length(proof) BETWEEN 1 AND 524288), sha256 char(64), quantity integer,
          PRIMARY KEY(tenant_id,establishment_id,id),
          FOREIGN KEY(tenant_id,establishment_id,id) REFERENCES fiscal_manifest_checks,
          CHECK((proof IS NULL)=(sha256 IS NULL) AND (proof IS NULL)=(code IS NULL)),
          CHECK((quantity IS NULL)=(code IS NULL OR code NOT IN ('111','112'))),
          CHECK(quantity IS NULL OR (code='112' AND quantity=0) OR (code='111' AND quantity>0)));
    """)
    for table in ("fiscal_manifest_checks", "fiscal_manifest_results"):
        op.execute(f"""ALTER TABLE {table} ENABLE ROW LEVEL SECURITY;
          ALTER TABLE {table} FORCE ROW LEVEL SECURITY;
          CREATE POLICY fiscal_tenant ON {table} TO app_runtime
          USING(tenant_id=NULLIF(current_setting('app.tenant_id',true),'')::uuid)
          WITH CHECK(tenant_id=NULLIF(current_setting('app.tenant_id',true),'')::uuid);
          CREATE POLICY fiscal_migrator ON {table} TO app_migrator USING(true) WITH CHECK(true);
          REVOKE ALL ON {table} FROM PUBLIC,app_support,app_runtime;
          GRANT SELECT,INSERT ON {table} TO app_runtime;""")


def downgrade():
    op.execute("""DO $$ BEGIN IF EXISTS(SELECT 1 FROM fiscal_manifest_checks)
      THEN RAISE EXCEPTION 'Preserve as consultas de MDF-e'; END IF; END $$;
      DROP TABLE fiscal_manifest_results,fiscal_manifest_checks""")
