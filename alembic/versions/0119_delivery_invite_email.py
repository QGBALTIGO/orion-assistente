"""Transactional courier invitations reuse the private Resend outbox."""
from alembic import op

revision = "0119_delivery_invite_email"
down_revision = "0118_delivery_route_batches"
branch_labels = None
depends_on = None


def upgrade():
    op.execute("""
        SET LOCAL lock_timeout='5s';
        ALTER TABLE public.panel_email_outbox
            ADD COLUMN courier_id uuid,
            ADD COLUMN courier_revision integer,
            DROP CONSTRAINT panel_email_outbox_kind_check,
            ADD CONSTRAINT panel_email_outbox_kind_check CHECK(kind IN
              ('verify','reset','password_changed','team_invite','team_access_approved','team_access_revoked','courier_invite')),
            ADD CONSTRAINT ck_email_courier_source CHECK (
              (kind='courier_invite' AND tenant_id IS NOT NULL AND courier_id IS NOT NULL
                AND courier_revision IS NOT NULL AND courier_revision>0 AND account_id IS NULL
                AND invitation_id IS NULL AND token_id IS NULL)
              OR (kind<>'courier_invite' AND courier_id IS NULL AND courier_revision IS NULL));
        CREATE UNIQUE INDEX uq_email_courier_revision ON public.panel_email_outbox(tenant_id,courier_id,courier_revision)
          WHERE kind='courier_invite';

        CREATE FUNCTION public.queue_delivery_courier_invite(p_tenant uuid,p_courier uuid,p_revision integer,
            p_digest text,p_payload text,p_expiry timestamptz)
          RETURNS text LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog AS $queue$
          DECLARE result text;
          BEGIN
            IF p_tenant IS NULL OR p_tenant IS DISTINCT FROM nullif(current_setting('app.tenant_id',true),'')::uuid
                OR p_revision IS NULL OR p_revision<1 OR p_digest IS NULL OR p_digest !~ '^[a-f0-9]{64}$'
                OR p_payload IS NULL OR length(p_payload) NOT BETWEEN 1 AND 32768
                OR p_expiry IS NULL OR p_expiry<=clock_timestamp()
                OR p_expiry>clock_timestamp()+interval '23 hours' THEN
              RAISE EXCEPTION 'invalid courier invitation scope' USING ERRCODE='42501';
            END IF;
            PERFORM 1 FROM public.delivery_couriers c JOIN public.delivery_driver_access a
              ON (a.tenant_id,a.courier_id)=(c.tenant_id,c.id)
              WHERE c.tenant_id=p_tenant AND c.id=p_courier AND c.active AND a.email IS NOT NULL
                AND a.revision=p_revision FOR SHARE OF c,a;
            IF NOT FOUND THEN RAISE EXCEPTION 'invalid courier invitation source' USING ERRCODE='42501'; END IF;
            INSERT INTO public.panel_email_outbox(kind,recipient_digest,tenant_id,courier_id,courier_revision,dedupe_key,payload_enc,expires_at)
              VALUES('courier_invite',p_digest,p_tenant,p_courier,p_revision,
                'courier-invite:'||p_tenant::text||':'||p_courier::text||':'||p_revision::text,p_payload,p_expiry)
              ON CONFLICT(dedupe_key) DO NOTHING;
            SELECT status INTO STRICT result FROM public.panel_email_outbox
              WHERE kind='courier_invite' AND tenant_id=p_tenant AND courier_id=p_courier AND courier_revision=p_revision;
            RETURN result;
          END; $queue$;

        CREATE FUNCTION public.delivery_courier_invite_status(p_tenant uuid,p_courier uuid,p_revision integer)
          RETURNS text LANGUAGE plpgsql STABLE SECURITY DEFINER SET search_path=pg_catalog AS $status$
          DECLARE result text;
          BEGIN
            IF p_tenant IS NULL OR p_tenant IS DISTINCT FROM nullif(current_setting('app.tenant_id',true),'')::uuid THEN
              RAISE EXCEPTION 'invalid courier invitation scope' USING ERRCODE='42501';
            END IF;
            SELECT status INTO result FROM public.panel_email_outbox
              WHERE kind='courier_invite' AND tenant_id=p_tenant AND courier_id=p_courier AND courier_revision=p_revision;
            RETURN result;
          END; $status$;

        CREATE FUNCTION public.current_delivery_courier_invite(p_id uuid)
          RETURNS text LANGUAGE sql SECURITY DEFINER SET search_path=pg_catalog AS $source$
            SELECT a.email::text FROM public.panel_email_outbox o
              JOIN public.delivery_couriers c ON (c.tenant_id,c.id)=(o.tenant_id,o.courier_id)
              JOIN public.delivery_driver_access a ON (a.tenant_id,a.courier_id)=(c.tenant_id,c.id)
              JOIN public.tenants t ON t.id=c.tenant_id
              WHERE o.id=p_id AND o.kind='courier_invite' AND o.status='pending'
                AND c.active AND t.status='active' AND a.email IS NOT NULL AND a.revision=o.courier_revision
              FOR SHARE OF c,a,t
          $source$;

        REVOKE ALL ON FUNCTION public.queue_delivery_courier_invite(uuid,uuid,integer,text,text,timestamptz) FROM PUBLIC,app_runtime,app_support;
        REVOKE ALL ON FUNCTION public.delivery_courier_invite_status(uuid,uuid,integer) FROM PUBLIC,app_runtime,app_support;
        REVOKE ALL ON FUNCTION public.current_delivery_courier_invite(uuid) FROM PUBLIC,app_runtime,app_support;
        GRANT EXECUTE ON FUNCTION public.queue_delivery_courier_invite(uuid,uuid,integer,text,text,timestamptz) TO app_runtime;
        GRANT EXECUTE ON FUNCTION public.delivery_courier_invite_status(uuid,uuid,integer) TO app_runtime;
        GRANT EXECUTE ON FUNCTION public.current_delivery_courier_invite(uuid) TO app_support;
    """)


def downgrade():
    raise RuntimeError("courier_invitation_outbox_forward_only")
