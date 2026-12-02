"""Vehicle costs use the existing financial ledger."""

from alembic import op

revision = "0002_fleet_expenses"
down_revision = "0001_delivery_fleet"
branch_labels = None
depends_on = None


def upgrade():
    op.execute("""
        SET LOCAL lock_timeout='5s';
        SET LOCAL statement_timeout='30s';
        CREATE TABLE public.delivery_fleet_vehicles (
            tenant_id uuid NOT NULL REFERENCES public.tenants(id),
            id uuid NOT NULL,
            name varchar(100) NOT NULL CHECK (length(btrim(name))>0),
            make varchar(80) NOT NULL CHECK (length(btrim(make))>0),
            model varchar(100) NOT NULL CHECK (length(btrim(model))>0),
            plate varchar(7) NOT NULL CHECK (plate ~ '^[A-Z]{3}[0-9][A-Z0-9][0-9]{2}$'),
            kind varchar(16) NOT NULL CHECK (kind IN ('motorcycle','tricycle','car','van','truck','other')),
            active boolean NOT NULL DEFAULT true,
            model_year smallint CHECK (model_year BETWEEN 1900 AND 2100),
            color varchar(60),
            odometer_km integer CHECK (odometer_km BETWEEN 0 AND 9999999),
            acquired_on date,
            courier_id uuid,
            notes varchar(2000),
            version integer NOT NULL DEFAULT 1 CHECK (version>0),
            created_at timestamptz NOT NULL DEFAULT clock_timestamp(),
            updated_at timestamptz NOT NULL DEFAULT clock_timestamp(),
            PRIMARY KEY (tenant_id,id),
            UNIQUE (tenant_id,plate),
            FOREIGN KEY (tenant_id,courier_id) REFERENCES public.delivery_couriers(tenant_id,id)
        );
        ALTER TABLE public.financial_entries
            ADD COLUMN fleet_vehicle_id uuid,
            ADD COLUMN fleet_phase varchar(8),
            ADD COLUMN fleet_expense_type varchar(40),
            ADD COLUMN fleet_supplier varchar(160),
            ADD COLUMN fleet_odometer_km integer CHECK (fleet_odometer_km BETWEEN 0 AND 9999999),
            ADD COLUMN fleet_fuel_ml integer CHECK (fleet_fuel_ml BETWEEN 1 AND 10000000),
            ADD COLUMN fleet_unit_price_mills integer CHECK (fleet_unit_price_mills BETWEEN 1 AND 1000000),
            ADD CONSTRAINT fk_financial_fleet_vehicle FOREIGN KEY (tenant_id,fleet_vehicle_id)
                REFERENCES public.delivery_fleet_vehicles(tenant_id,id) NOT VALID,
            ADD CONSTRAINT ck_financial_fleet_details CHECK (
                (fleet_vehicle_id IS NULL AND fleet_phase IS NULL AND fleet_expense_type IS NULL
                    AND fleet_supplier IS NULL AND fleet_odometer_km IS NULL
                    AND fleet_fuel_ml IS NULL AND fleet_unit_price_mills IS NULL)
                OR (fleet_vehicle_id IS NOT NULL AND kind='expense' AND entry_type='general'
                    AND appointment_id IS NULL AND professional_id IS NULL AND customer_id IS NULL
                    AND fleet_phase IS NOT NULL AND fleet_phase IN ('expense','quote','approved')
                    AND fleet_expense_type IS NOT NULL
                    AND category IN ('Abastecimento','Manutenção','Outras despesas')
                    AND (fleet_phase<>'quote' OR status IN ('pending','cancelled'))
                    AND (category='Abastecimento' OR (fleet_fuel_ml IS NULL AND fleet_unit_price_mills IS NULL)))
            ) NOT VALID;
        ALTER TABLE public.financial_entries VALIDATE CONSTRAINT fk_financial_fleet_vehicle;
        ALTER TABLE public.financial_entries VALIDATE CONSTRAINT ck_financial_fleet_details;
        CREATE INDEX ix_financial_fleet_vehicle ON public.financial_entries
            (tenant_id,fleet_vehicle_id,COALESCE(received_at,occurred_at) DESC,id)
            WHERE fleet_vehicle_id IS NOT NULL;
        CREATE TABLE public.delivery_fleet_files (
            tenant_id uuid NOT NULL REFERENCES public.tenants(id),
            id uuid NOT NULL,
            vehicle_id uuid,
            entry_id uuid,
            kind varchar(20) NOT NULL CHECK (kind IN
                ('vehicle_photo','quote','invoice','coupon','receipt','payment','photo','service_order')),
            filename varchar(180) NOT NULL,
            media_type varchar(40) NOT NULL CHECK (media_type IN ('application/pdf','image/png','image/jpeg')),
            byte_count integer NOT NULL CHECK (byte_count BETWEEN 1 AND 8388608),
            digest char(64) NOT NULL CHECK (digest ~ '^[a-f0-9]{64}$'),
            nonce bytea NOT NULL CHECK (octet_length(nonce)=12),
            encrypted_content bytea NOT NULL CHECK (octet_length(encrypted_content)=byte_count+16),
            authored_by uuid NOT NULL REFERENCES public.panel_accounts(id),
            created_at timestamptz NOT NULL DEFAULT clock_timestamp(),
            deleted_at timestamptz,
            PRIMARY KEY (tenant_id,id),
            FOREIGN KEY (tenant_id,vehicle_id) REFERENCES public.delivery_fleet_vehicles(tenant_id,id),
            FOREIGN KEY (tenant_id,entry_id) REFERENCES public.financial_entries(tenant_id,id),
            CHECK ((vehicle_id IS NOT NULL AND entry_id IS NULL AND kind='vehicle_photo'
                    AND media_type IN ('image/png','image/jpeg'))
                OR (entry_id IS NOT NULL AND vehicle_id IS NULL AND kind<>'vehicle_photo'))
        );
        CREATE UNIQUE INDEX ux_fleet_active_photo ON public.delivery_fleet_files (tenant_id,vehicle_id)
            WHERE vehicle_id IS NOT NULL AND deleted_at IS NULL;
        CREATE UNIQUE INDEX ux_fleet_active_file ON public.delivery_fleet_files (tenant_id,entry_id,kind,digest)
            WHERE entry_id IS NOT NULL AND deleted_at IS NULL;
    """)
    for table in ("delivery_fleet_vehicles", "delivery_fleet_files"):
        op.execute(f"""
            ALTER TABLE public.{table} ENABLE ROW LEVEL SECURITY;
            ALTER TABLE public.{table} FORCE ROW LEVEL SECURITY;
            CREATE POLICY {table}_runtime ON public.{table} TO app_runtime
                USING (tenant_id=NULLIF(current_setting('app.tenant_id',true),'')::uuid)
                WITH CHECK (tenant_id=NULLIF(current_setting('app.tenant_id',true),'')::uuid);
            CREATE POLICY {table}_migrator ON public.{table} TO app_migrator USING (true) WITH CHECK (true);
            REVOKE ALL ON public.{table} FROM PUBLIC,app_support;
            GRANT SELECT,INSERT,UPDATE ON public.{table} TO app_runtime;
        """)


def downgrade():
    raise RuntimeError("Preserve os veículos, os anexos e os vínculos financeiros. Reverta a imagem da aplicação.")
