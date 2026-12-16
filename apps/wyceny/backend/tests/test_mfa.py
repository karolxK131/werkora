"""Logowanie dwuskładnikowe (etap 7a, E7-07, J-2)."""
import dataclasses
import time

import pytest
from sqlalchemy import select

from app import mfa
from app.db import SessionLocal
from app.models import AuditLog, User
from tests.conftest import make_user

PW = "Haslo-Mfa-Firmy-1"


# ---------------- RFC 6238 / kryptografia ----------------

def test_totp_rfc6238_vectors():
    # RFC 6238, dodatek B (SHA-1, sekret "12345678901234567890"), 8 cyfr
    import base64
    secret = base64.b32encode(b"12345678901234567890").decode()
    for t, expected in ((59, "94287082"), (1111111109, "07081804"), (1234567890, "89005924"),
                        (2000000000, "69279037")):
        assert mfa.hotp(secret, t // 30, digits=8) == expected


def test_verify_window_and_replay():
    s = mfa.new_secret()
    now = 1_800_000_000.0
    code = mfa.hotp(s, int(now // 30))
    step = mfa.verify_totp(s, code, None, now=now)
    assert step == int(now // 30)
    assert mfa.verify_totp(s, code, step, now=now) is None  # ten sam kod drugi raz – odrzucony
    prev = mfa.hotp(s, int(now // 30) - 1)
    assert mfa.verify_totp(s, prev, None, now=now) is not None  # tolerancja jednego kroku
    old = mfa.hotp(s, int(now // 30) - 3)
    assert mfa.verify_totp(s, old, None, now=now) is None
    assert mfa.verify_totp(s, "12345", None, now=now) is None


def test_secret_encrypted_and_recovery_hashed():
    s = mfa.new_secret()
    enc = mfa.encrypt_secret(s)
    assert s not in enc and enc.startswith("v1:")
    assert mfa.decrypt_secret(enc) == s
    assert mfa.encrypt_secret(s) != enc  # losowy nonce
    codes = mfa.new_recovery_codes()
    assert len(set(codes)) == 10 and all(len(c) == 10 for c in codes)
    h = mfa.recovery_hash(codes[0])
    assert h.startswith("$2") and codes[0] not in h
    assert mfa.recovery_matches(mfa.format_recovery(codes[0]), h) and mfa.recovery_matches(codes[0].upper(), h)
    assert not mfa.recovery_matches(codes[1], h)


# ---------------- API ----------------

def _code(secret: str, offset: int = 0) -> str:
    return mfa.hotp(secret, mfa.current_step() + offset)


@pytest.fixture()
def enforce(monkeypatch):
    from app import auth
    monkeypatch.setattr(auth, "settings", dataclasses.replace(auth.settings, mfa_enforce=True))


@pytest.fixture(scope="module")
def firm(client):
    from app.auth import hash_password
    from app.tenants import create_tenant

    with SessionLocal() as db:
        o = User(email="wlasciciel-mfa@example.com", name="Właściciel MFA", role="admin",
                 password_hash=hash_password(PW))
        db.add(o)
        db.flush()
        tid = create_tenant(db, "Firma MFA", o).id
        db.commit()
    return {"id": tid}


def login(client, email, pw=PW):
    r = client.post("/api/auth/login", data={"username": email, "password": pw})
    assert r.status_code == 200, r.text
    return r.json(), {"Authorization": f"Bearer {r.json()['access_token']}"}


def enable_mfa(client, h, pw=PW):
    r = client.post("/api/auth/mfa/setup", headers=h, json={"password": pw})
    assert r.status_code == 200, r.text
    secret = r.json()["secret"]
    assert r.json()["otpauth_uri"].startswith("otpauth://totp/") and r.json()["qr"].startswith("data:image/svg+xml")
    r = client.post("/api/auth/mfa/enable", headers=h, json={"code": _code(secret)})
    assert r.status_code == 200, r.text
    return secret, r.json()["recovery_codes"]


def full_login(client, email, secret, pw=PW, offset=0):
    body, h = login(client, email, pw)
    assert body["mfa_required"] is True and "user" not in body
    r = client.post("/api/auth/mfa/verify", headers=h, json={"code": _code(secret, offset)})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


def test_owner_must_set_up_mfa_before_anything_else(client, firm, enforce):
    body, h = login(client, "wlasciciel-mfa@example.com")
    assert body["user"]["mfa_setup_required"] is True
    r = client.get("/api/projects", headers=h)
    assert r.status_code == 403 and "dwuskładnikowego" in r.json()["detail"]
    assert client.get("/api/auth/me", headers=h).status_code == 200
    assert client.post("/api/auth/mfa/setup", headers=h, json={"password": "zle-haslo-123"}).status_code == 400
    secret, codes = enable_mfa(client, h)
    assert len(codes) == 10
    assert client.get("/api/projects", headers=h).status_code == 200  # bieżąca sesja działa dalej
    # nowe logowanie: hasło nie wystarcza
    body, hp = login(client, "wlasciciel-mfa@example.com")
    assert body == {"mfa_required": True, "csrf_token": body["csrf_token"], "access_token": body["access_token"],
                    "token_type": "bearer"}
    for path in ("/api/projects", "/api/auth/me", "/api/clients", "/api/tenant/security"):
        assert client.get(path, headers=hp).status_code == 401, path
    r = client.post("/api/auth/mfa/verify", headers=hp, json={"code": "000000"})
    assert r.status_code == 401
    r = client.post("/api/auth/mfa/verify", headers=hp, json={"code": _code(secret, 1)})
    assert r.status_code == 200, r.text
    hf = {"Authorization": f"Bearer {r.json()['access_token']}"}
    assert r.json()["access_token"] != body["access_token"]  # nowy token po drugim składniku
    assert client.get("/api/projects", headers=hp).status_code == 401  # sesja „po haśle” usunięta
    assert client.get("/api/projects", headers=hf).status_code == 200
    # wyłączenie niedozwolone – rola wymaga MFA
    r = client.post("/api/auth/mfa/disable", headers=hf, json={"password": PW, "code": _code(secret, -1)})
    assert r.status_code == 403
    firm["secret"], firm["codes"] = secret, codes


def test_code_replay_rejected_and_recovery_code_single_use(client, firm, enforce):
    secret = firm["secret"]
    body, h = login(client, "wlasciciel-mfa@example.com")
    used = _code(secret, 1)  # użyty w poprzednim teście (ostatni krok) – nie przejdzie drugi raz
    assert client.post("/api/auth/mfa/verify", headers=h, json={"code": used}).status_code == 401
    rc = firm["codes"][0]
    r = client.post("/api/auth/mfa/verify", headers=h, json={"recovery_code": rc})
    assert r.status_code == 200 and r.json()["recovery_codes_left"] == 9
    body, h2 = login(client, "wlasciciel-mfa@example.com")
    assert client.post("/api/auth/mfa/verify", headers=h2, json={"recovery_code": rc}).status_code == 401


def test_mfa_attempts_limited(client, firm, enforce):
    from app.auth import _key
    from app.models import LoginAttempt

    body, h = login(client, "wlasciciel-mfa@example.com")
    codes = [client.post("/api/auth/mfa/verify", headers=h, json={"code": "111111"}).status_code for _ in range(6)]
    assert codes[:5] == [401] * 5 and codes[5] == 429
    with SessionLocal() as db:  # sprzątanie, żeby nie blokować kolejnych testów
        from sqlalchemy import delete
        db.execute(delete(LoginAttempt).where(LoginAttempt.account_key == _key("acc", "mfa:wlasciciel-mfa@example.com")))
        db.commit()


def test_secret_never_returned(client, firm, enforce):
    # sekret i jego zaszyfrowana postać nie trafiają do żadnej odpowiedzi z kontem
    body, hp = login(client, "wlasciciel-mfa@example.com")
    r = client.post("/api/auth/mfa/verify", headers=hp, json={"recovery_code": firm["codes"][1]})
    h = {"Authorization": f"Bearer {r.json()['access_token']}"}
    for resp in (r.json(), client.get("/api/auth/me", headers=h).json(), client.get("/api/auth/users", headers=h).json()):
        text = str(resp)
        assert "totp_secret" not in text and "totp_pending" not in text and "v1:" not in text
    st = client.get("/api/auth/mfa", headers=h).json()
    assert st["enabled"] and st["required"] and st["recovery_codes_left"] == 8
    logins = client.get("/api/auth/logins", headers=h).json()
    assert {"login", "login_password_ok", "mfa_failed"} <= {e["action"] for e in logins}
    assert all("ip" in e and "user_agent" in e for e in logins)
    firm["h"] = h


def test_tenant_require_mfa_and_owner_reset(client, firm, enforce):
    h = firm["h"]
    he = make_user(client, h, "kosztorysant-mfa@example.com", "estimator")
    assert client.get("/api/projects", headers=he).status_code == 200  # kosztorysant – MFA dobrowolne
    assert client.put("/api/tenant/security", headers=he, json={"require_mfa": True}).status_code == 403
    assert client.put("/api/tenant/security", headers=h, json={"require_mfa": True}).json()["require_mfa"] is True
    r = client.get("/api/projects", headers=he)
    assert r.status_code == 403 and "dwuskładnikowego" in r.json()["detail"]
    body, he = login(client, "kosztorysant-mfa@example.com", "Moje-Haslo-2026")
    secret, _ = enable_mfa(client, he, "Moje-Haslo-2026")
    sec = client.get("/api/tenant/security", headers=h).json()
    assert {m["role"]: m["mfa_enabled"] for m in sec["members"]} == {"owner": True, "estimator": True}
    uid = next(m["user_id"] for m in sec["members"] if m["role"] == "estimator")
    assert client.post(f"/api/tenant/members/{uid}/mfa-reset", headers=he).status_code == 403
    assert client.post(f"/api/tenant/members/{uid}/mfa-reset", headers=h).status_code == 200
    assert client.get("/api/projects", headers=he).status_code == 401  # sesje zakończone
    body, he = login(client, "kosztorysant-mfa@example.com", "Moje-Haslo-2026")
    assert "user" in body and body["user"]["mfa_setup_required"] is True  # MFA wyłączone, firma wymaga
    owner_id = next(m["user_id"] for m in sec["members"] if m["role"] == "owner")
    assert client.post(f"/api/tenant/members/{owner_id}/mfa-reset", headers=h).status_code == 400
    client.put("/api/tenant/security", headers=h, json={"require_mfa": False})


def test_operator_mfa_reset(client, firm):
    from app.passwords import main
    assert main(["mfa-reset", "--email", "wlasciciel-mfa@example.com"]) == 0
    body, h = login(client, "wlasciciel-mfa@example.com")
    assert "user" in body and body["user"]["mfa_enabled"] is False
    with SessionLocal() as db:
        from app.tenancy import all_tenants
        with all_tenants(db):
            assert db.scalar(select(AuditLog).where(AuditLog.action == "operator_mfa_reset"))


def test_mfa_optional_without_enforcement(client, auth):
    """Konto bez wymogu (np. lokalnie z MFA_ENFORCE=0) może włączyć i wyłączyć MFA."""
    h = make_user(client, auth, "dobrowolne-mfa@example.com", "estimator")
    secret, codes = enable_mfa(client, h, "Moje-Haslo-2026")
    time.sleep(0)  # kod z bieżącego kroku już użyty – do wyłączenia kod zapasowy
    r = client.post("/api/auth/mfa/disable", headers=h, json={"password": "Moje-Haslo-2026", "recovery_code": codes[0]})
    assert r.status_code == 200 and r.json() == {"enabled": False}
    body, _ = login(client, "dobrowolne-mfa@example.com", "Moje-Haslo-2026")
    assert "user" in body


# ---------------- Werkora: MFA_DISABLED=1 (decyzja Karola 2026-12-13) ----------------

@pytest.fixture()
def mfa_off(monkeypatch):
    from app import auth
    from app.routers import auth as auth_router
    from app.routers import mfa as mfa_router
    off = dataclasses.replace(auth.settings, mfa_enforce=True, mfa_disabled=True)
    for mod in (auth, auth_router, mfa_router):
        monkeypatch.setattr(mod, "settings", off)


def test_mfa_disabled_login_without_code_and_no_setup(client, mfa_off):
    from app.auth import hash_password
    from app.tenants import create_tenant

    with SessionLocal() as db:
        o = User(email="wlasciciel-bez-mfa@example.com", name="Bez MFA", role="admin",
                 password_hash=hash_password(PW), totp_secret=mfa.encrypt_secret(mfa.new_secret()))
        db.add(o)
        db.flush()
        create_tenant(db, "Firma bez MFA", o)
        db.commit()
    # konto ma sekret TOTP, rola właściciela – mimo to logowanie samym hasłem, bez wymogu konfiguracji
    body, h = login(client, "wlasciciel-bez-mfa@example.com")
    assert "mfa_required" not in body or body.get("user")
    assert body["user"]["mfa_setup_required"] is False and body["user"]["mfa_available"] is False
    assert client.get("/api/projects", headers=h).status_code == 200
    r = client.post("/api/auth/mfa/setup", headers=h, json={"password": PW})
    assert r.status_code == 409
