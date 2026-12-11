"""Firmy (multi-tenancy, etap 3a): tenants, tenant_members, tenant_id we wszystkich danych, unikalności per firma

Revision ID: e3a1f0c2b7d9
Revises: e2a1b3c4d5f6
Create Date: 2026-12-05 19:40:00

Kolejność (bez utraty danych):
1. nowe tabele tenants i tenant_members; kolumny tenant_id (najpierw puste) i catalog_ref;
2. jeśli baza ma dane: „firma nr 1” (nazwa z ustawień firmy) i członkostwa z obecnych kont
   (pierwszy administrator → owner, administrator → admin, kosztorysant → estimator, podgląd → employee),
   uzupełnienie tenant_id we wszystkich tabelach. Pusta baza (produkcja, D-07 b) – żadnej firmy;
3. tenant_id NOT NULL (poza audit_log), klucze obce, indeksy;
4. unikalności per firma (np. kod materiału, numer projektu) zamiast globalnych; klucz współczynników
   trudności = firma + kod.
RLS i role bazy – etap 3b (osobna rewizja).
"""
from typing import Sequence, Union
import uuid

import sqlalchemy as sa
from alembic import op

revision: str = "e3a1f0c2b7d9"
down_revision: Union[str, Sequence[str], None] = "e2a1b3c4d5f6"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

TENANT_TABLES = [
    "company_settings", "clients", "suppliers", "manufacturers", "material_categories", "materials",
    "material_prices", "labor_trades", "labor_norms", "difficulty_factors", "assemblies", "assembly_materials",
    "assembly_labor", "assembly_equipment", "projects", "project_sections", "estimate_items", "item_components",
    "project_versions", "offers", "project_templates",
]
CATALOG_REF = ["material_categories", "materials", "labor_norms", "assemblies"]
# tabela: (stare kolumny unikalności, nowa nazwa, nowe kolumny)
UNIQUES = {
    "suppliers": (["name"], "uq_suppliers_tenant_name", ["tenant_id", "name"]),
    "manufacturers": (["name"], "uq_manufacturers_tenant_name", ["tenant_id", "name"]),
    "material_categories": (["parent_id", "name"], "uq_material_categories_tenant_parent_name",
                            ["tenant_id", "parent_id", "name"]),
    "materials": (["code"], "uq_materials_tenant_code", ["tenant_id", "code"]),
    "labor_trades": (["name", "market"], "uq_labor_trades_tenant_name_market", ["tenant_id", "name", "market"]),
    "labor_norms": (["code"], "uq_labor_norms_tenant_code", ["tenant_id", "code"]),
    "assemblies": (["code"], "uq_assemblies_tenant_code", ["tenant_id", "code"]),
    "offers": (["number"], "uq_offers_tenant_number", ["tenant_id", "number"]),
    "project_templates": (["name"], "uq_project_templates_tenant_name", ["tenant_id", "name"]),
}
NAMING = {"uq": "uq_%(table_name)s_%(column_0_N_name)s"}
LEGACY_ROLE = {"admin": "admin", "estimator": "estimator", "viewer": "employee"}


def _uq_name(bind, table: str, cols: list[str]) -> str:
    for u in sa.inspect(bind).get_unique_constraints(table):
        if u["column_names"] == cols:
            return u["name"] or f"uq_{table}_{'_'.join(cols)}"
    raise RuntimeError(f"Nie znaleziono unikalności {table}{cols}")


def upgrade() -> None:
    bind = op.get_bind()
    sqlite = bind.dialect.name == "sqlite"

    op.create_table(
        "tenants",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("name", sa.String(300), nullable=False),
        sa.Column("status", sa.String(20), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_table(
        "tenant_members",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("tenant_id", sa.Uuid(), sa.ForeignKey("tenants.id"), nullable=False),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("role", sa.String(20), nullable=False),
        sa.Column("active", sa.Boolean(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("tenant_id", "user_id", name="uq_tenant_members_tenant_user"),
        sa.CheckConstraint("role IN ('owner', 'admin', 'estimator', 'employee')", name="ck_tenant_members_role"),
    )
    op.create_index("ix_tenant_members_tenant_id", "tenant_members", ["tenant_id"])
    op.create_index("ix_tenant_members_user_id", "tenant_members", ["user_id"])

    for t in TENANT_TABLES + ["audit_log"]:
        with op.batch_alter_table(t) as b:
            b.add_column(sa.Column("tenant_id", sa.Uuid(), nullable=True))
    for t in CATALOG_REF:
        with op.batch_alter_table(t) as b:
            b.add_column(sa.Column("catalog_ref", sa.String(200), nullable=True))

    # --- dane: firma nr 1 (tylko gdy baza nie jest pusta) ---
    has_data = any(bind.execute(sa.text(f"SELECT 1 FROM {t} LIMIT 1")).first() for t in TENANT_TABLES + ["users"])
    if has_data:
        tid = uuid.uuid4()
        name = bind.execute(sa.text("SELECT name FROM company_settings ORDER BY id LIMIT 1")).scalar() or ""
        now = sa.func.now() if not sqlite else sa.text("CURRENT_TIMESTAMP")
        tenants = sa.table("tenants", sa.column("id", sa.Uuid()), sa.column("name"), sa.column("status"),
                           sa.column("created_at"), sa.column("updated_at"))
        bind.execute(tenants.insert().values(id=tid, name=name.strip() or "Firma nr 1", status="active",
                                             created_at=now, updated_at=now))
        members = sa.table("tenant_members", sa.column("tenant_id", sa.Uuid()), sa.column("user_id"),
                           sa.column("role"), sa.column("active"), sa.column("created_at"), sa.column("updated_at"))
        owner_done = False
        for uid, role, active in bind.execute(sa.text("SELECT id, role, active FROM users ORDER BY id")).all():
            r = LEGACY_ROLE.get(role, "employee")
            if r == "admin" and active and not owner_done:
                r, owner_done = "owner", True
            bind.execute(members.insert().values(tenant_id=tid, user_id=uid, role=r, active=bool(active),
                                                 created_at=now, updated_at=now))
        for t in TENANT_TABLES + ["audit_log"]:
            tbl = sa.table(t, sa.column("tenant_id", sa.Uuid()))
            bind.execute(tbl.update().values(tenant_id=tid))

    # --- NOT NULL, FK, indeksy ---
    for t in TENANT_TABLES:
        with op.batch_alter_table(t) as b:
            b.alter_column("tenant_id", existing_type=sa.Uuid(), nullable=False)
            b.create_foreign_key(f"fk_{t}_tenant_id", "tenants", ["tenant_id"], ["id"])
        if t != "difficulty_factors":
            op.create_index(f"ix_{t}_tenant_id", t, ["tenant_id"])
    with op.batch_alter_table("audit_log") as b:
        b.create_foreign_key("fk_audit_log_tenant_id", "tenants", ["tenant_id"], ["id"])
    op.create_index("ix_audit_log_tenant_id", "audit_log", ["tenant_id"])

    # --- unikalności per firma ---
    for t, (old_cols, new_name, new_cols) in UNIQUES.items():
        old = _uq_name(bind, t, old_cols)
        with op.batch_alter_table(t, naming_convention=NAMING) as b:
            b.drop_constraint(old, type_="unique")
            b.create_unique_constraint(new_name, new_cols)
    with op.batch_alter_table("projects") as b:
        b.drop_index("ix_projects_number")
        b.create_index("ix_projects_number", ["number"], unique=False)
        b.create_unique_constraint("uq_projects_tenant_number", ["tenant_id", "number"])
    with op.batch_alter_table("company_settings") as b:
        b.create_unique_constraint("uq_company_settings_tenant", ["tenant_id"])
    pk = sa.inspect(bind).get_pk_constraint("difficulty_factors")["name"]
    with op.batch_alter_table("difficulty_factors") as b:
        if pk and not sqlite:
            b.drop_constraint(pk, type_="primary")
        b.create_primary_key("pk_difficulty_factors", ["tenant_id", "code"])


def downgrade() -> None:
    bind = op.get_bind()
    sqlite = bind.dialect.name == "sqlite"
    n = bind.execute(sa.text("SELECT COUNT(*) FROM tenants")).scalar()
    if n and n > 1:
        raise RuntimeError("Cofnięcie migracji firm jest możliwe tylko przy jednej firmie (inaczej dane by się "
                           "pomieszały). Odtwórz kopię sprzed migracji.")
    pk = sa.inspect(bind).get_pk_constraint("difficulty_factors")["name"]
    with op.batch_alter_table("difficulty_factors") as b:
        if pk and not sqlite:
            b.drop_constraint(pk, type_="primary")
        b.create_primary_key("difficulty_factors_pkey", ["code"])
    with op.batch_alter_table("company_settings") as b:
        b.drop_constraint("uq_company_settings_tenant", type_="unique")
    with op.batch_alter_table("projects") as b:
        b.drop_constraint("uq_projects_tenant_number", type_="unique")
        b.drop_index("ix_projects_number")
        b.create_index("ix_projects_number", ["number"], unique=True)
    for t, (old_cols, new_name, _new) in UNIQUES.items():
        with op.batch_alter_table(t) as b:
            b.drop_constraint(new_name, type_="unique")
            b.create_unique_constraint("uq_offers_number" if t == "offers" else f"uq_{t}_{'_'.join(old_cols)}",
                                       old_cols)
    op.drop_index("ix_audit_log_tenant_id", "audit_log")
    with op.batch_alter_table("audit_log") as b:
        b.drop_constraint("fk_audit_log_tenant_id", type_="foreignkey")
        b.drop_column("tenant_id")
    for t in TENANT_TABLES:
        if t != "difficulty_factors":
            op.drop_index(f"ix_{t}_tenant_id", t)
        with op.batch_alter_table(t) as b:
            b.drop_constraint(f"fk_{t}_tenant_id", type_="foreignkey")
            b.drop_column("tenant_id")
    for t in CATALOG_REF:
        with op.batch_alter_table(t) as b:
            b.drop_column("catalog_ref")
    op.drop_index("ix_tenant_members_user_id", "tenant_members")
    op.drop_index("ix_tenant_members_tenant_id", "tenant_members")
    op.drop_table("tenant_members")
    op.drop_table("tenants")
