"""Hasła startowe i wymuszona zmiana hasła (E1-05, H-04)."""

import pytest

from app.auth import hash_password, password_problem
from app.models import User
from sqlalchemy import select

from app.db import SessionLocal
from tests.conftest import ADMIN, make_user


def _login(client, email, pw):
    r = client.post("/api/auth/login", data={"username": email, "password": pw})
    assert r.status_code == 200, r.text
    return r.json(), {"Authorization": f"Bearer {r.json()['access_token']}"}


@pytest.fixture()
def legacy_admin(db):
    """Konto z hasłem z dawnego start.bat (stan instalacji sprzed etapu 1)."""
    from app.models import TenantMember
    from tests.conftest import TENANT
    u = User(email="legacy@example.com", name="Stary admin", role="admin", password_hash=hash_password("Admin12345"))
    db.add(u)
    db.flush()
    db.add(TenantMember(tenant_id=TENANT["id"], user_id=u.id, role="admin"))
    db.commit()
    yield u
    db.get(User, u.id).active = False  # dziennik operacji wskazuje na konto – nie usuwamy
    db.commit()


def test_known_default_password_forces_change(client, legacy_admin):
    body, h = _login(client, "legacy@example.com", "Admin12345")
    assert body["user"]["must_change_password"] is True
    assert client.get("/api/auth/me", headers=h).json()["must_change_password"] is True
    r = client.get("/api/projects", headers=h)
    assert r.status_code == 403 and "zmiana hasła" in r.json()["detail"]
    # znanego hasła nie da się ustawić ponownie, za krótkie też nie
    for bad in ("Admin12345", "krotkie1", "tylkolitery", "1234567890123"):
        r = client.post("/api/auth/change-password", headers=h, json={"old_password": "Admin12345",
                                                                      "new_password": bad})
        assert r.status_code == 400, bad
    r = client.post("/api/auth/change-password", headers=h, json={"old_password": "Admin12345",
                                                                  "new_password": "Nowe-Haslo-2026"})
    assert r.status_code == 200
    assert client.get("/api/projects", headers=h).status_code == 401  # sesja z hasłem startowym unieważniona
    h = {"Authorization": f"Bearer {r.json()['access_token']}"}
    assert client.get("/api/projects", headers=h).status_code == 200
    assert client.post("/api/auth/login", data={"username": "legacy@example.com",
                                                "password": "Admin12345"}).status_code == 401


def test_admin_reset_forces_change_for_other_user(client, auth, db):
    r = client.post("/api/auth/users", headers=auth, json={"email": "reset@example.com", "name": "R",
                                                          "role": "estimator", "password": "Start-123456"})
    assert r.status_code == 200 and r.json()["must_change_password"] is True
    uid = r.json()["id"]
    assert client.post("/api/auth/users", headers=auth, json={"email": "weak@example.com", "name": "W",
                                                             "role": "estimator", "password": "Admin12345"}
                       ).status_code == 422
    u = db.get(User, uid)
    u.must_change_password = False
    db.commit()
    r = client.put(f"/api/auth/users/{uid}", headers=auth, json={"email": "reset@example.com", "name": "R",
                                                                "role": "estimator", "password": "Nowe-Start-567890"})
    assert r.status_code == 200 and r.json()["must_change_password"] is True


def test_password_rules():
    assert password_problem("Dobre-Haslo-1") is None
    assert password_problem("Admin12345")
    assert password_problem("abc")
    # U-5 (etap 4a): min. 12 znaków, lista popularnych haseł, bez nazwy konta z e-maila
    assert "12 znaków" in password_problem("Krotkie-1234"[:11])
    assert password_problem("Krotkie-1234") is None
    assert "popularne" in password_problem("Password1234")
    assert "popularne" in password_problem("aaaa1111aaaa")
    assert "nazwy konta" in password_problem("Kowalski-2026!", "jan.kowalski@firma.pl".replace("jan.", ""))
    assert password_problem("Kowalski-2026!", "anna@firma.pl") is None


def test_login_limit_per_account_and_same_answer_for_unknown_account(client):
    from app import auth as A
    bad = {"username": "limit-nieistnieje@example.com", "password": "Zle-Haslo-1234"}
    codes = [client.post("/api/auth/login", data=bad).status_code for _ in range(A.LOGIN_LIMIT_ACCOUNT + 1)]
    assert codes[:A.LOGIN_LIMIT_ACCOUNT] == [401] * A.LOGIN_LIMIT_ACCOUNT and codes[-1] == 429
    r = client.post("/api/auth/login", data=bad)
    assert r.status_code == 429 and r.headers["Retry-After"] == "60"
    assert "Zbyt wiele" in r.json()["detail"]


def test_login_limit_blocks_correct_password_too_then_expires(client, auth):
    from datetime import timedelta

    from sqlalchemy import update

    from app import auth as A
    from app.models import LoginAttempt
    make_user(client, auth, "limit-konto@example.com", "estimator")
    for _ in range(A.LOGIN_LIMIT_ACCOUNT):
        client.post("/api/auth/login", data={"username": "limit-konto@example.com", "password": "Zle-Haslo-1234"})
    good = {"username": "limit-konto@example.com", "password": "Moje-Haslo-2026"}
    assert client.post("/api/auth/login", data=good).status_code == 429  # zgadywanie zatrzymane przed hasłem
    with SessionLocal() as s:  # minęła minuta
        s.execute(update(LoginAttempt).values(ts=A._now() - timedelta(seconds=A.LOGIN_WINDOW_S + 1)))
        s.commit()
    assert client.post("/api/auth/login", data=good).status_code == 200


def test_login_limit_per_ip(client, monkeypatch):
    from app import auth as A
    monkeypatch.setattr(A, "LOGIN_LIMIT_IP", 3)
    for i in range(3):
        client.post("/api/auth/login", data={"username": f"ip-{i}@example.com", "password": "Zle-Haslo-1234"})
    r = client.post("/api/auth/login", data={"username": "ip-inne@example.com", "password": "Zle-Haslo-1234"})
    assert r.status_code == 429
    from sqlalchemy import delete

    from app.models import LoginAttempt
    with SessionLocal() as s:  # nie blokuj kolejnych testów z tego samego adresu
        s.execute(delete(LoginAttempt))
        s.commit()


def test_attempts_store_no_plain_email_or_ip(client):
    from app.models import LoginAttempt
    client.post("/api/auth/login", data={"username": "jawny@example.com", "password": "Zle-Haslo-1234"})
    with SessionLocal() as s:
        rows = s.scalars(select(LoginAttempt)).all()
        assert rows and all("jawny" not in r.account_key and "testclient" not in r.ip_key for r in rows)


def test_seed_generated_password_is_strong():
    from app.seed import generate_password
    pws = {generate_password() for _ in range(20)}
    assert len(pws) == 20 and all(password_problem(p) is None for p in pws)


def test_password_change_invalidates_other_sessions(client, auth):
    from tests.conftest import make_user
    h_old = make_user(client, auth, "sessions@example.com", "estimator")  # po wymuszonej zmianie
    t2 = client.post("/api/auth/login", data={"username": "sessions@example.com",
                                              "password": "Moje-Haslo-2026"}).json()["access_token"]
    h2 = {"Authorization": f"Bearer {t2}"}
    r = client.post("/api/auth/change-password", headers=h2,
                    json={"old_password": "Moje-Haslo-2026", "new_password": "Kolejne-Haslo-2027"})
    assert r.status_code == 200 and r.json()["access_token"]
    assert client.get("/api/auth/me", headers=h2).status_code == 401  # stary token tej samej sesji
    assert client.get("/api/auth/me", headers=h_old).status_code == 401  # inna sesja
    h_new = {"Authorization": f"Bearer {r.json()['access_token']}"}
    assert client.get("/api/auth/me", headers=h_new).status_code == 200
    assert "token_version" not in client.get("/api/auth/me", headers=h_new).json()


def test_admin_reset_and_deactivation_end_sessions(client, auth):
    from tests.conftest import make_user
    h = make_user(client, auth, "deact@example.com", "estimator")
    uid = client.get("/api/auth/me", headers=h).json()["id"]
    assert client.put(f"/api/auth/users/{uid}", headers=auth, json={"email": "deact@example.com", "name": "D",
                                                                   "role": "viewer"}).status_code == 200
    assert client.get("/api/auth/me", headers=h).status_code == 401


def test_seed_password_file_not_printed(tmp_path, monkeypatch, capsys):
    import sys

    from app import seed
    f = tmp_path / "pierwsze-logowanie.txt"
    monkeypatch.setattr(sys, "argv", ["seed", "--admin-email", "first@example.com", "--generate-password",
                                      "--password-file", str(f)])
    seed.main()
    out = capsys.readouterr().out
    pw = [ln.split(": ", 1)[1] for ln in f.read_text(encoding="utf-8").splitlines() if ln.startswith("Hasło startowe:")][0]
    assert pw not in out and str(f) in out


def test_first_login_file_removed_after_change(client, tmp_path, monkeypatch):
    from app.routers import auth as A
    f = tmp_path / "pierwsze-logowanie.txt"
    monkeypatch.setattr(A, "FIRST_LOGIN_FILE", f)
    f.write_text("Pierwsze logowanie: first@example.com\nHasło startowe: x\n", encoding="utf-8")
    A.remove_first_login_file("inny@example.com")
    assert f.exists()
    A.remove_first_login_file("FIRST@example.com")
    assert not f.exists()


# ---------------- E7-01 (ASVS 6.2.x) ----------------


def test_long_passwords_not_truncated():
    """bcrypt bierze 72 bajty – przed etapem 7a dłuższe hasło dawało błąd 500. Teraz liczy się całe hasło."""
    from app.auth import hash_password, password_problem, verify_password

    pw = "Zażółć-gęślą-jaźń-" * 5  # 90 znaków, > 72 bajtów
    assert password_problem(pw) is None
    h = hash_password(pw)
    assert verify_password(pw, h)
    assert not verify_password(pw[:-1] + "X", h)  # różnica po 72. bajcie ma znaczenie
    assert password_problem("Aa1-" * 70) is not None  # > 256 znaków


def test_legacy_bcrypt_hashes_still_work():
    import bcrypt

    from app.auth import verify_password

    legacy = bcrypt.hashpw(b"Stare-Haslo-2025", bcrypt.gensalt()).decode()
    assert verify_password("Stare-Haslo-2025", legacy) and not verify_password("Inne-Haslo-2025", legacy)


def test_common_and_context_passwords_rejected():
    from app.auth import COMMON_PASSWORDS, password_problem

    assert len(COMMON_PASSWORDS) >= 3000
    assert password_problem("1qaz2wsx3edc") is not None
    assert password_problem("Elektryk2026!") is not None
    assert password_problem("Wyceny-123456") is not None
    assert password_problem("Elektryk-Karol-Kable-7") is None
