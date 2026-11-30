"""Signed, scoped NF-e and NFC-e events with one transport attempt and persistent evidence."""

from alembic import op

revision = "0124_fiscal_sale_event"
down_revision = "0123_fiscal_submission"
branch_labels = None
depends_on = None


def upgrade():
    op.execute("""
      CREATE TABLE fiscal_sale_events(
        tenant_id uuid NOT NULL, establishment_id uuid NOT NULL, draft_id uuid NOT NULL,
        kind text NOT NULL CHECK(kind IN ('cancel','correction')), sequence integer NOT NULL CHECK(sequence BETWEEN 1 AND 20),
        request_xml bytea NOT NULL CHECK(octet_length(request_xml) BETWEEN 1 AND 524288), request_sha char(64) NOT NULL,
        reason_sha char(64) NOT NULL, state text NOT NULL DEFAULT 'queued'
        CHECK(state IN ('queued','uncertain','registered','review')), attempts integer NOT NULL DEFAULT 0,
        lease_id uuid, next_check timestamptz NOT NULL DEFAULT now(), code varchar(3), reason text, protocol text,
        processed_xml bytea CHECK(octet_length(processed_xml) BETWEEN 1 AND 524288), processed_sha char(64),
        created_at timestamptz NOT NULL DEFAULT now(),
        PRIMARY KEY(tenant_id,establishment_id,draft_id,kind,sequence),
        FOREIGN KEY(tenant_id,establishment_id,draft_id) REFERENCES fiscal_submissions(tenant_id,establishment_id,draft_id),
        CHECK(kind<>'cancel' OR sequence=1),
        CHECK((state='registered')=(protocol IS NOT NULL AND processed_xml IS NOT NULL AND processed_sha IS NOT NULL)));
      CREATE TABLE fiscal_sale_event_attempts(
        tenant_id uuid NOT NULL, establishment_id uuid NOT NULL, draft_id uuid NOT NULL,
        kind text NOT NULL, sequence integer NOT NULL, attempt_id uuid NOT NULL,
        action text NOT NULL CHECK(action IN ('submit','query')), reply_xml bytea CHECK(octet_length(reply_xml) BETWEEN 1 AND 524288),
        reply_sha char(64), attempted_at timestamptz NOT NULL DEFAULT now(),
        PRIMARY KEY(tenant_id,establishment_id,draft_id,kind,sequence,attempt_id),
        FOREIGN KEY(tenant_id,establishment_id,draft_id,kind,sequence) REFERENCES fiscal_sale_events,
        CHECK((reply_sha IS NULL)=(reply_xml IS NULL)))
    """)
    for table in ("fiscal_sale_events", "fiscal_sale_event_attempts"):
        op.execute(f"""ALTER TABLE {table} ENABLE ROW LEVEL SECURITY; ALTER TABLE {table} FORCE ROW LEVEL SECURITY;
          CREATE POLICY fiscal_tenant ON {table} TO app_runtime USING(tenant_id=NULLIF(current_setting('app.tenant_id',true),'')::uuid)
          WITH CHECK(tenant_id=NULLIF(current_setting('app.tenant_id',true),'')::uuid);
          CREATE POLICY fiscal_migrator ON {table} TO app_migrator USING(true) WITH CHECK(true);
          REVOKE ALL ON {table} FROM PUBLIC, app_runtime, app_support; GRANT SELECT,INSERT ON {table} TO app_runtime;""")
    op.execute(
        "GRANT UPDATE(state,attempts,lease_id,next_check,code,reason,protocol,processed_xml,processed_sha) ON fiscal_sale_events TO app_runtime"
    )

    op.execute("""
      CREATE FUNCTION fiscal_protect_final_evidence() RETURNS trigger LANGUAGE plpgsql AS $$
      BEGIN
        IF OLD.state IN ('authorized','registered') AND NEW IS DISTINCT FROM OLD THEN
          RAISE EXCEPTION 'Preserve a autorização e seu protocolo';
        END IF;
        IF NEW.state IN ('authorized','registered') AND OLD.state <> 'uncertain' AND NEW.state<>OLD.state THEN
          RAISE EXCEPTION 'Transição sem tentativa fiscal';
        END IF;
        RETURN NEW;
      END $$;
      CREATE TRIGGER fiscal_registered_sale BEFORE UPDATE ON fiscal_submissions
        FOR EACH ROW EXECUTE FUNCTION fiscal_protect_final_evidence();
      CREATE TRIGGER fiscal_registered_event BEFORE UPDATE ON fiscal_sale_events
        FOR EACH ROW EXECUTE FUNCTION fiscal_protect_final_evidence();
    """)


def downgrade():
    op.execute("""DO $$ BEGIN IF EXISTS(SELECT 1 FROM fiscal_sale_events) THEN RAISE EXCEPTION 'Preserve o histórico de eventos'; END IF; END $$;
    DROP TRIGGER fiscal_registered_sale ON fiscal_submissions; DROP TABLE fiscal_sale_event_attempts; DROP TABLE fiscal_sale_events; DROP FUNCTION fiscal_protect_final_evidence()""")
