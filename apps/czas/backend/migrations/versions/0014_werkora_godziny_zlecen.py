"""Werkora (wspólna baza, faza 4): godziny i zamrożony koszt pracy zleceń z Wycen – widoki dla Wycen

Revision ID: 0014_werkora_godziny
Revises: 0013_werkora_zlecenia
"""

from alembic import op

revision = "0014_werkora_godziny"
down_revision = "0013_werkora_zlecenia"
branch_labels = None
depends_on = None

# Widoki działają z prawami właściciela (rola czas, RLS bez FORCE), więc same zawężają wynik do firmy Werkory
# z app.tenant_id – tej zmiennej, którą Wyceny ustawiają w każdej transakcji. Bez app.tenant_id: pusto.
TENANT = "nullif(current_setting('app.tenant_id', true), '')::uuid"

HOURS = f"""
CREATE VIEW werkora_job_hours AS
SELECT c.tenant_id, p.estimate_project_id, p.id AS czas_project_id, p.name AS czas_project_name,
       e.id AS employee_id, e.first_name || ' ' || e.last_name AS employee_name,
       COALESCE(sum(a.minutes) FILTER (WHERE t.status IN ('approved', 'locked')), 0)::int AS approved_minutes,
       COALESCE(sum(a.minutes), 0)::int AS total_minutes,
       min(d.work_date) AS first_day, max(d.work_date) AS last_day
FROM projects p
JOIN companies c ON c.id = p.company_id
JOIN time_allocations a ON a.project_id = p.id AND a.company_id = p.company_id
JOIN timesheet_days d ON d.id = a.timesheet_day_id
JOIN timesheets t ON t.id = d.timesheet_id
JOIN employees e ON e.id = d.employee_id
WHERE p.estimate_project_id IS NOT NULL AND c.tenant_id = {TENANT}
GROUP BY c.tenant_id, p.estimate_project_id, p.id, p.name, e.id, e.first_name, e.last_name
"""

COST = f"""
CREATE VIEW werkora_job_labor_cost AS
SELECT c.tenant_id, p.estimate_project_id, lc.period_month,
       sum(lc.minutes)::int AS minutes, sum(lc.amount_pln) AS amount_pln,
       sum(COALESCE(lc.employer_cost_pln, lc.amount_pln)) AS employer_cost_pln
FROM labor_costs lc
JOIN projects p ON p.id = lc.project_id AND p.company_id = lc.company_id
JOIN companies c ON c.id = p.company_id
WHERE lc.status = 'frozen' AND p.estimate_project_id IS NOT NULL AND c.tenant_id = {TENANT}
GROUP BY c.tenant_id, p.estimate_project_id, lc.period_month
"""

# Odczyt dla roli aplikacji Wycen – tylko we wspólnej bazie (schemat inny niż public) i gdy rola istnieje
GRANT = """
DO $$
BEGIN
  IF current_schema() <> 'public' AND EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'wyceny_app') THEN
    EXECUTE format('GRANT USAGE ON SCHEMA %I TO wyceny_app', current_schema());
    GRANT SELECT ON werkora_job_hours, werkora_job_labor_cost TO wyceny_app;
  END IF;
END $$;
"""


def upgrade() -> None:
    op.execute(HOURS)
    op.execute(COST)
    op.execute(GRANT)


def downgrade() -> None:
    op.execute("DROP VIEW IF EXISTS werkora_job_labor_cost; DROP VIEW IF EXISTS werkora_job_hours;")
