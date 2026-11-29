"""Durable homologation sales, number reservation and immutable authorizer evidence."""

from alembic import op

revision = "0123_fiscal_submission"
down_revision = "0122_fiscal_receipts"
branch_labels = None
depends_on = None


def upgrade():
    op.execute("""
    CREATE TABLE fiscal_submissions (
      tenant_id uuid NOT NULL, establishment_id uuid NOT NULL, draft_id uuid NOT NULL,
      model text NOT NULL CHECK(model IN ('55','65')), environment char(1) NOT NULL CHECK(environment='2'),
      series integer NOT NULL, number integer NOT NULL CHECK(number BETWEEN 1 AND 999999999),
      access_key varchar(44) NOT NULL, signed_xml bytea NOT NULL CHECK(octet_length(signed_xml) BETWEEN 1 AND 524288),
      sha256 char(64) NOT NULL, digest text NOT NULL,
      state text NOT NULL DEFAULT 'queued' CHECK(state IN ('queued','uncertain','authorized','rejected','needs_review')),
      attempts integer NOT NULL DEFAULT 0, lease_id uuid, lease_until timestamptz, next_check timestamptz NOT NULL DEFAULT now(),
      last_code varchar(3), reason text, protocol varchar(20), created_at timestamptz NOT NULL DEFAULT now(),
      PRIMARY KEY(tenant_id,establishment_id,draft_id), UNIQUE(tenant_id,establishment_id,environment,access_key),
      UNIQUE(tenant_id,establishment_id,model,environment,series,number),
      FOREIGN KEY(tenant_id,establishment_id,draft_id) REFERENCES fiscal_drafts(tenant_id,establishment_id,id),
      FOREIGN KEY(tenant_id,establishment_id,model,environment,series) REFERENCES fiscal_series(tenant_id,establishment_id,model,environment,series)
    );
    CREATE INDEX fiscal_submissions_pending ON fiscal_submissions(tenant_id,establishment_id,next_check)
      WHERE state IN ('queued','uncertain');
    CREATE TABLE fiscal_submission_evidence (
      tenant_id uuid NOT NULL, establishment_id uuid NOT NULL, draft_id uuid NOT NULL, attempt_id uuid NOT NULL,
      action text NOT NULL CHECK(action IN ('submit','query')), cstat varchar(3), xml bytea CHECK(octet_length(xml)<=524288),
      sha256 char(64), created_at timestamptz NOT NULL DEFAULT now(),
      PRIMARY KEY(tenant_id,establishment_id,draft_id,attempt_id),
      FOREIGN KEY(tenant_id,establishment_id,draft_id) REFERENCES fiscal_submissions(tenant_id,establishment_id,draft_id),
      CHECK((xml IS NULL)=(sha256 IS NULL))
    )
    """)
    for table in ("fiscal_submissions", "fiscal_submission_evidence"):
        op.execute(f"""ALTER TABLE {table} ENABLE ROW LEVEL SECURITY; ALTER TABLE {table} FORCE ROW LEVEL SECURITY;
        CREATE POLICY fiscal_tenant ON {table} TO app_runtime
          USING(tenant_id=NULLIF(current_setting('app.tenant_id',true),'')::uuid)
          WITH CHECK(tenant_id=NULLIF(current_setting('app.tenant_id',true),'')::uuid);
        CREATE POLICY fiscal_migrator ON {table} TO app_migrator USING(true) WITH CHECK(true);
        REVOKE ALL ON {table} FROM PUBLIC,app_runtime,app_support;
        GRANT SELECT,INSERT ON {table} TO app_runtime;""")
    op.execute("""GRANT UPDATE(next_number) ON fiscal_series TO app_runtime;
      GRANT UPDATE(state,attempts,lease_id,lease_until,next_check,last_code,reason,protocol) ON fiscal_submissions TO app_runtime""")


def downgrade():
    op.execute("""DO $$ BEGIN IF EXISTS(SELECT 1 FROM fiscal_submissions) THEN RAISE EXCEPTION 'Preserve as transmissões fiscais'; END IF; END $$;
        REVOKE UPDATE(next_number) ON fiscal_series FROM app_runtime;
        DROP TABLE fiscal_submission_evidence; DROP TABLE fiscal_submissions""")
