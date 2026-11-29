"""Add isolated fiscal onboarding, immutable commercial snapshots and incoming XML."""

from alembic import op

revision = "0120_fiscal_workspace"
down_revision = "0119_delivery_invite_email"
branch_labels = None
depends_on = None

TABLES = (
    "fiscal_establishments",
    "fiscal_series",
    "fiscal_profiles",
    "fiscal_variants",
    "fiscal_drafts",
    "fiscal_inbox",
    "fiscal_audit",
)


def upgrade():
    op.execute("""
        SET LOCAL lock_timeout = '5s';
        CREATE TABLE fiscal_establishments (
            tenant_id uuid NOT NULL REFERENCES tenants(id), id uuid NOT NULL,
            cnpj varchar(14) NOT NULL CHECK(cnpj ~ '^[A-Z0-9]{12}[0-9]{2}$'),
            data jsonb NOT NULL, main boolean NOT NULL DEFAULT true,
            revision integer NOT NULL DEFAULT 1 CHECK(revision>0),
            PRIMARY KEY (tenant_id,id), UNIQUE (tenant_id,cnpj)
        );
        CREATE UNIQUE INDEX fiscal_main ON fiscal_establishments(tenant_id) WHERE main;
        CREATE TABLE fiscal_series (
            tenant_id uuid NOT NULL, establishment_id uuid NOT NULL, model varchar(2) NOT NULL,
            environment char(1) NOT NULL CHECK(environment IN ('1','2')),
            series integer NOT NULL CHECK(series BETWEEN 0 AND 999),
            next_number bigint NOT NULL CHECK(next_number BETWEEN 1 AND 1000000000),
            PRIMARY KEY(tenant_id,establishment_id,model,environment,series),
            FOREIGN KEY(tenant_id,establishment_id) REFERENCES fiscal_establishments(tenant_id,id),
            CHECK(model IN ('55','65','57','58'))
        );
        CREATE TABLE fiscal_profiles (
            tenant_id uuid NOT NULL, establishment_id uuid NOT NULL, id uuid NOT NULL,
            name varchar(100) NOT NULL, data jsonb NOT NULL, created_at timestamptz NOT NULL DEFAULT now(),
            PRIMARY KEY(tenant_id,establishment_id,id),
            FOREIGN KEY(tenant_id,establishment_id) REFERENCES fiscal_establishments(tenant_id,id)
        );
        CREATE TABLE fiscal_variants (
            tenant_id uuid NOT NULL, establishment_id uuid NOT NULL, variant_id uuid NOT NULL,
            profile_id uuid NOT NULL,
            PRIMARY KEY(tenant_id,establishment_id,variant_id),
            FOREIGN KEY(tenant_id,variant_id) REFERENCES commercial_variants(tenant_id,id),
            FOREIGN KEY(tenant_id,establishment_id,profile_id) REFERENCES fiscal_profiles(tenant_id,establishment_id,id)
        );
        CREATE TABLE fiscal_drafts (
            tenant_id uuid NOT NULL, establishment_id uuid NOT NULL, id uuid NOT NULL,
            order_id uuid NOT NULL, order_revision integer NOT NULL, model varchar(2) NOT NULL CHECK(model IN ('55','65')),
            status text NOT NULL DEFAULT 'draft' CHECK(status='draft'), snapshot jsonb NOT NULL,
            total_cents bigint NOT NULL CHECK(total_cents>=0), created_at timestamptz NOT NULL DEFAULT now(),
            PRIMARY KEY(tenant_id,establishment_id,id), UNIQUE(tenant_id,order_id),
            FOREIGN KEY(tenant_id,order_id) REFERENCES delivery_order_details(tenant_id,order_id),
            FOREIGN KEY(tenant_id,establishment_id) REFERENCES fiscal_establishments(tenant_id,id)
        );
        CREATE INDEX fiscal_drafts_date ON fiscal_drafts(tenant_id,establishment_id,created_at DESC,id);
        CREATE TABLE fiscal_inbox (
            tenant_id uuid NOT NULL, establishment_id uuid NOT NULL, id uuid NOT NULL,
            access_key varchar(44) NOT NULL, environment char(1) NOT NULL CHECK(environment IN ('1','2')),
            model varchar(2) NOT NULL CHECK(model='55'), issuer varchar(14) NOT NULL, recipient varchar(14) NOT NULL,
            reported_protocol varchar(17), details jsonb NOT NULL, xml bytea NOT NULL CHECK(octet_length(xml) BETWEEN 1 AND 524288),
            sha256 char(64) NOT NULL, received_at timestamptz NOT NULL DEFAULT now(),
            PRIMARY KEY(tenant_id,establishment_id,id), UNIQUE(tenant_id,establishment_id,environment,access_key),
            FOREIGN KEY(tenant_id,establishment_id) REFERENCES fiscal_establishments(tenant_id,id)
        );
        CREATE INDEX fiscal_received_date ON fiscal_inbox(tenant_id,establishment_id,received_at DESC,id);
        CREATE TABLE fiscal_audit (
            tenant_id uuid NOT NULL, establishment_id uuid NOT NULL, id uuid NOT NULL, account_id uuid NOT NULL,
            action varchar(48) NOT NULL, subject_id uuid, created_at timestamptz NOT NULL DEFAULT now(),
            PRIMARY KEY(tenant_id,id),
            FOREIGN KEY(tenant_id,establishment_id) REFERENCES fiscal_establishments(tenant_id,id)
        );
    """)
    for table in TABLES:
        op.execute(f"""
            ALTER TABLE {table} ENABLE ROW LEVEL SECURITY;
            ALTER TABLE {table} FORCE ROW LEVEL SECURITY;
            CREATE POLICY fiscal_tenant ON {table} TO app_runtime
              USING(tenant_id=NULLIF(current_setting('app.tenant_id',true),'')::uuid)
              WITH CHECK(tenant_id=NULLIF(current_setting('app.tenant_id',true),'')::uuid);
            CREATE POLICY fiscal_migrator ON {table} TO app_migrator USING(true) WITH CHECK(true);
            REVOKE ALL ON {table} FROM PUBLIC,app_runtime,app_support;
            GRANT SELECT,INSERT ON {table} TO app_runtime;
        """)
    op.execute("""
        GRANT UPDATE(data,revision) ON fiscal_establishments TO app_runtime;
        GRANT UPDATE(profile_id) ON fiscal_variants TO app_runtime;
    """)


def downgrade():
    op.execute("""DO $$ BEGIN
        IF EXISTS(SELECT 1 FROM fiscal_establishments) THEN
          RAISE EXCEPTION 'Preserve os registros fiscais e reverta apenas a aplicação'; END IF;
        END $$;""")
    for table in reversed(TABLES):
        op.execute(f"DROP TABLE {table}")
