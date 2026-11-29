"""Independent fleet schema; preserve the deployed core/fiscal markers."""
from alembic import op

revision="0001_delivery_fleet"
down_revision=None
branch_labels=None
depends_on=None


def upgrade():
    op.execute("""SET LOCAL lock_timeout='5s';
        CREATE TABLE public.delivery_vehicle_profiles(
            tenant_id uuid NOT NULL,courier_id uuid NOT NULL,
            vehicles jsonb NOT NULL CHECK(jsonb_typeof(vehicles)='array' AND jsonb_array_length(vehicles)<=12),
            active_id uuid,updated_at timestamptz NOT NULL DEFAULT now(),
            PRIMARY KEY(tenant_id,courier_id),
            FOREIGN KEY(tenant_id,courier_id) REFERENCES public.delivery_couriers(tenant_id,id) ON DELETE CASCADE
        );
        CREATE TABLE public.delivery_vehicle_return_holds(
            tenant_id uuid NOT NULL,courier_id uuid NOT NULL,order_id uuid NOT NULL,vehicle_id uuid NOT NULL,
            items jsonb NOT NULL CHECK(jsonb_typeof(items)='object'),created_at timestamptz NOT NULL DEFAULT now(),
            unloaded_at timestamptz,PRIMARY KEY(tenant_id,order_id),
            FOREIGN KEY(tenant_id,courier_id) REFERENCES public.delivery_couriers(tenant_id,id) ON DELETE CASCADE,
            FOREIGN KEY(tenant_id,order_id) REFERENCES public.delivery_order_details(tenant_id,order_id) ON DELETE CASCADE
        );
        CREATE INDEX ix_vehicle_return_holds_open ON public.delivery_vehicle_return_holds(tenant_id,courier_id)
            WHERE unloaded_at IS NULL;
    """)
    for table in ("delivery_vehicle_profiles","delivery_vehicle_return_holds"):
        op.execute(f"""ALTER TABLE public.{table} ENABLE ROW LEVEL SECURITY;
            ALTER TABLE public.{table} FORCE ROW LEVEL SECURITY;
            CREATE POLICY {table}_runtime ON public.{table} TO app_runtime
                USING(tenant_id=NULLIF(current_setting('app.tenant_id',true),'')::uuid)
                WITH CHECK(tenant_id=NULLIF(current_setting('app.tenant_id',true),'')::uuid);
            CREATE POLICY {table}_migrator ON public.{table} TO app_migrator USING(true) WITH CHECK(true);
            REVOKE ALL ON public.{table} FROM PUBLIC,app_support;
            GRANT SELECT,INSERT,UPDATE ON public.{table} TO app_runtime;
        """)


def downgrade():
    raise RuntimeError("Preserve os perfis e o histórico de descarga. Reverta somente a aplicação.")
