"""Dane do testów E2E: czysta baza, firma, konto na każdą rolę, pracownik na umowie o pracę ze stawką 50 zł/h
i zatwierdzonym pierwszym tygodniem października 2026. Drugi tydzień wypełnia pracownik w teście, w przeglądarce.

Uruchamiane przez start.sh z katalogu backend (DATABASE_URL wskazuje bazę E2E, nigdy produkcyjną).
"""

import os
import subprocess
import sys
from datetime import date, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))
assert "e2e" in os.environ["DATABASE_URL"], "seed E2E tylko na bazie z 'e2e' w nazwie"

from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import text  # noqa: E402

import app.models  # noqa: E402,F401
from app.core.db import SessionLocal, engine  # noqa: E402
from app.core.security import hash_password  # noqa: E402
from app.identity.models import User  # noqa: E402
from app.main import app  # noqa: E402
from app.setup import create_company, ensure_globals  # noqa: E402

PASSWORD = "E2e-Haslo-2026!"
START, W1 = "2026-10-19", "2026-10-19"
ROLES = {"ADMIN": "Anna Admin", "MANAGER": "Marek Kierownik", "EMPLOYEE": "Jan Kowalski", "ACCOUNTANT": "Ola Księgowa"}

with engine.begin() as conn:
    conn.execute(text("DROP SCHEMA public CASCADE; CREATE SCHEMA public"))
subprocess.run([sys.executable, "-m", "app.migrate"], check=True)   # schemat z migracji, jak na produkcji
with SessionLocal() as db:
    ensure_globals(db)
    company, owner, _ = create_company(db, "Firma E2E", "owner@e2e.pl", "Karol Szef", PASSWORD)
    owner.must_change_password = False
    for role, name in ROLES.items():
        db.add(User(company_id=company.id, email=f"{role.lower()}@e2e.pl", name=name, role=role,
                    password_hash=hash_password(PASSWORD), must_change_password=False))
    db.commit()


def login(c, email):
    r = c.post("/api/v1/auth/login", json={"email": email, "password": PASSWORD})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


with TestClient(app) as c:
    o = login(c, "owner@e2e.pl")
    users = {u["email"]: u["id"] for u in c.get("/api/v1/users", headers=o).json()}
    r = c.post("/api/v1/employees", headers=o, json={
        "first_name": "Jan", "last_name": "Kowalski", "cooperation_start": START,
        "terms": {"valid_from": START, "contract_type": "UOP", "manager_user_id": users["manager@e2e.pl"]}})
    assert r.status_code == 201, r.text
    emp = r.json()["id"]
    with SessionLocal() as db:   # konto pracownika = konto z roli EMPLOYEE (w aplikacji: „Utwórz konto” w kartotece)
        db.get(User, users["employee@e2e.pl"]).employee_id = emp
        db.commit()
    r = c.post(f"/api/v1/employees/{emp}/pay-terms", headers=o, json={
        "pay_kind": "hourly", "amount": "50", "currency": "PLN", "valid_from": START, "employer_cost_factor": "1.2"})
    assert r.status_code == 201, r.text
    e, m = login(c, "employee@e2e.pl"), login(c, "manager@e2e.pl")
    days = [{"work_date": f"2026-10-{19 + i}", "day_type": "work", "start_time": "07:00", "end_time": "15:00",
             "break_minutes": 0} for i in range(5)]
    ts = c.put(f"/api/v1/me/timesheets/{W1}", headers=e, json={"version": 0, "days": days}).json()
    ts = c.post(f"/api/v1/me/timesheets/{W1}/submit", headers=e, json={"version": ts["version"]}).json()
    r = c.post(f"/api/v1/timesheets/{ts['id']}/approve", headers=m, json={"version": ts["version"]})
    assert r.status_code == 200, r.text
    # projekt z zadaniami do tablicy Kanban i kalendarza (termin „Dokumentacji” za 2 dni od dziś);
    # wstrzymany, żeby karta tygodniowa w main-path nie wymagała podziału godzin na projekty
    r = c.post("/api/v1/projects", headers=m, json={"number": "P-1", "name": "Hala A", "status": "on_hold"})
    assert r.status_code == 201, r.text
    proj = r.json()["id"]
    assert c.post(f"/api/v1/projects/{proj}/members", headers=m, json={"employee_id": emp}).status_code == 201
    due = (date.today() + timedelta(days=2)).isoformat()
    for title, status, due_date in (("Montaż rozdzielnicy", "todo", None), ("Pomiary", "todo", None),
                                    ("Dokumentacja", "in_progress", due)):
        r = c.post(f"/api/v1/projects/{proj}/tasks", headers=m, json={
            "title": title, "status": status, "due_date": due_date, "assignee_employee_id": emp})
        assert r.status_code == 201, r.text
print("seed E2E: ok")
