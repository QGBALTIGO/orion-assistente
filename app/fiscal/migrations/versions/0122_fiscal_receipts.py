"""Bridge a verified commercial receipt to its archived supplier XML exactly once."""

from alembic import op

revision = "0122_fiscal_receipts"
down_revision = "0121_fiscal_certificates"
branch_labels = None
depends_on = None


def upgrade():
    op.execute("""
    CREATE TABLE fiscal_purchase_links (
        tenant_id uuid NOT NULL, establishment_id uuid NOT NULL, incoming_id uuid NOT NULL, purchase_id uuid NOT NULL,
        reviewed_by uuid NOT NULL, review jsonb NOT NULL, created_at timestamptz NOT NULL DEFAULT now(),
        PRIMARY KEY(tenant_id,establishment_id,incoming_id), UNIQUE(tenant_id,purchase_id),
        FOREIGN KEY(tenant_id,establishment_id,incoming_id) REFERENCES fiscal_inbox(tenant_id,establishment_id,id),
        FOREIGN KEY(tenant_id,purchase_id) REFERENCES delivery_purchases(tenant_id,id)
    );
    ALTER TABLE fiscal_purchase_links ENABLE ROW LEVEL SECURITY;
    ALTER TABLE fiscal_purchase_links FORCE ROW LEVEL SECURITY;
    CREATE POLICY fiscal_tenant ON fiscal_purchase_links TO app_runtime
        USING(tenant_id=NULLIF(current_setting('app.tenant_id',true),'')::uuid)
        WITH CHECK(tenant_id=NULLIF(current_setting('app.tenant_id',true),'')::uuid);
    CREATE POLICY fiscal_migrator ON fiscal_purchase_links TO app_migrator USING(true) WITH CHECK(true);
    REVOKE ALL ON fiscal_purchase_links FROM PUBLIC,app_runtime,app_support;
    GRANT SELECT,INSERT ON fiscal_purchase_links TO app_runtime;
    """)


def downgrade():
    op.execute("""DO $$ BEGIN IF EXISTS(SELECT 1 FROM fiscal_purchase_links) THEN
        RAISE EXCEPTION 'Preserve os vínculos fiscais com as compras'; END IF; END $$; DROP TABLE fiscal_purchase_links""")
