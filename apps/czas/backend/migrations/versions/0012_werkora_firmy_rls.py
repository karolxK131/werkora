"""Werkora (wspólna baza, faza 2): firmy Werkory w Czasie pracy i izolacja danych firm w bazie (RLS)

Revision ID: 0012_werkora_rls
Revises: 0011_werkora
Create Date: 2026-12-13 16:00:00

* ``companies.tenant_id`` – firma Werkory (UUID z platformy), której odpowiada firma w Czasie pracy;
  jedna instalacja obsługuje wiele firm.
* ``users.platform_user_id`` unikalne w obrębie firmy (ta sama osoba może pracować w kilku firmach).
* Row-Level Security na wszystkich tabelach z danymi firm. Firma bieżącego żądania trafia do ustawień
  transakcji ``app.company_id`` (i ``app.tenant_id`` – ta sama zmienna co w Wycenach). RLS działa dla roli
  aplikacji, która NIE jest właścicielem tabel (w Werkorze ``czas_app``); właściciel (migracje, ``app.setup``)
  i dotychczasowe instalacje z jedną rolą działają jak dawniej.
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0012_werkora_rls"
down_revision: Union[str, Sequence[str], None] = "0011_werkora"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

# tabele z kolumną company_id (NOT NULL)
COMPANY_TABLES = (
    "company_settings", "employee_documents", "employees", "employment_terms", "labor_costs",
    "leave_entitlements", "leave_request_days", "leave_requests", "leave_types", "monthly_time_records",
    "pay_terms", "period_locks", "positions", "project_members", "projects", "stored_files", "task_attachments",
    "task_comments", "tasks", "teams", "time_allocations", "timesheet_days", "timesheet_revisions", "timesheets",
    "users", "work_schedules",
)
# company_id może być puste: wpisy wspólne (kursy NBP) albo zdarzenia bez firmy (np. nieudane logowanie)
NULLABLE_COMPANY_TABLES = ("audit_log", "exchange_rates")

FUNCTIONS = """
CREATE OR REPLACE FUNCTION werkora_company_id() RETURNS bigint LANGUAGE sql STABLE AS
$$ SELECT nullif(current_setting('app.company_id', true), '')::bigint $$;
CREATE OR REPLACE FUNCTION werkora_tenant_id() RETURNS uuid LANGUAGE sql STABLE AS
$$ SELECT nullif(current_setting('app.tenant_id', true), '')::uuid $$;
"""


def upgrade() -> None:
    op.add_column("companies", sa.Column("tenant_id", postgresql.UUID(as_uuid=True), nullable=True))
    op.create_unique_constraint("uq_companies_tenant_id", "companies", ["tenant_id"])
    op.drop_constraint("users_platform_user_id_key", "users", type_="unique")
    op.create_unique_constraint("uq_users_company_platform_user", "users", ["company_id", "platform_user_id"])

    op.execute(FUNCTIONS)
    for t in COMPANY_TABLES:
        op.execute(f"ALTER TABLE {t} ENABLE ROW LEVEL SECURITY")
        op.execute(f"CREATE POLICY company_isolation ON {t} USING (company_id = werkora_company_id())")
    for t in NULLABLE_COMPANY_TABLES:
        op.execute(f"ALTER TABLE {t} ENABLE ROW LEVEL SECURITY")
        op.execute(f"CREATE POLICY company_isolation ON {t} USING (company_id IS NULL OR company_id = "
                   "werkora_company_id())")
    # firmy: własna (po identyfikatorze) albo firma Werkory z bieżącego żądania (pierwsze wejście, założenie)
    op.execute("ALTER TABLE companies ENABLE ROW LEVEL SECURITY")
    op.execute("CREATE POLICY company_isolation ON companies USING (id = werkora_company_id() OR "
               "(tenant_id IS NOT NULL AND tenant_id = werkora_tenant_id()))")
    # tabele podrzędne bez company_id – przez rodzica (RLS rodzica działa też w podzapytaniu)
    op.execute("ALTER TABLE work_schedule_days ENABLE ROW LEVEL SECURITY")
    op.execute("CREATE POLICY company_isolation ON work_schedule_days USING "
               "(EXISTS (SELECT 1 FROM work_schedules s WHERE s.id = schedule_id))")
    op.execute("ALTER TABLE user_sessions ENABLE ROW LEVEL SECURITY")
    op.execute("CREATE POLICY company_isolation ON user_sessions USING "
               "(EXISTS (SELECT 1 FROM users u WHERE u.id = user_id))")


def downgrade() -> None:
    for t in (*COMPANY_TABLES, *NULLABLE_COMPANY_TABLES, "companies", "work_schedule_days", "user_sessions"):
        op.execute(f"DROP POLICY IF EXISTS company_isolation ON {t}")
        op.execute(f"ALTER TABLE {t} DISABLE ROW LEVEL SECURITY")
    op.execute("DROP FUNCTION IF EXISTS werkora_company_id(); DROP FUNCTION IF EXISTS werkora_tenant_id();")
    op.drop_constraint("uq_users_company_platform_user", "users", type_="unique")
    op.create_unique_constraint("users_platform_user_id_key", "users", ["platform_user_id"])
    op.drop_constraint("uq_companies_tenant_id", "companies", type_="unique")
    op.drop_column("companies", "tenant_id")
