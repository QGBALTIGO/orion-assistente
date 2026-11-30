"""Protect A1 envelopes; the application may read only certificate metadata."""

from alembic import op

revision = "0121_fiscal_certificates"
down_revision = "0120_fiscal_workspace"
branch_labels = None
depends_on = None


def upgrade():
    op.execute("""
        CREATE TABLE fiscal_certificates (
            tenant_id uuid NOT NULL, establishment_id uuid NOT NULL, fingerprint char(64) NOT NULL,
            key_id varchar(64) NOT NULL, sealed bytea NOT NULL, expires_at timestamptz NOT NULL,
            revocation text NOT NULL CHECK(revocation IN ('unverified','verified_at_upload')),
            PRIMARY KEY(tenant_id,establishment_id),
            FOREIGN KEY(tenant_id,establishment_id) REFERENCES fiscal_establishments(tenant_id,id)
        );
        ALTER TABLE fiscal_certificates ENABLE ROW LEVEL SECURITY;
        ALTER TABLE fiscal_certificates FORCE ROW LEVEL SECURITY;
        CREATE POLICY fiscal_tenant ON fiscal_certificates TO app_runtime
          USING(tenant_id=NULLIF(current_setting('app.tenant_id',true),'')::uuid)
          WITH CHECK(tenant_id=NULLIF(current_setting('app.tenant_id',true),'')::uuid);
        CREATE POLICY fiscal_migrator ON fiscal_certificates TO app_migrator USING(true) WITH CHECK(true);
        REVOKE ALL ON fiscal_certificates FROM PUBLIC,app_runtime,app_support;
        GRANT SELECT(tenant_id,establishment_id,fingerprint,expires_at,revocation),
              INSERT,UPDATE(fingerprint,key_id,sealed,expires_at,revocation),DELETE ON fiscal_certificates TO app_runtime;
    """)


def downgrade():
    op.execute("""DO $$ BEGIN IF EXISTS(SELECT 1 FROM fiscal_certificates) THEN
        RAISE EXCEPTION 'Preserve o cofre fiscal'; END IF; END $$; DROP TABLE fiscal_certificates""")
