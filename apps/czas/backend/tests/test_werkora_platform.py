"""Werkora (krok 3a): wspólne logowanie – Czas pracy przyjmuje sesję platformy."""

import dataclasses

import pytest
from sqlalchemy import select

from app.core.db import SessionLocal
from app.identity import platform
from app.identity.models import User

TENANT = "7b0c1f4e-8a52-4c3e-9d1a-2f3e4d5c6b7a"


def body(uid=101, email="owner@firma.pl", name="Szef Werkora", firm_role="owner", time_role="owner", tenant=TENANT,
         modules=("TIME", "ESTIMATE")):
    mods = [{"code": c, "name": c, "path": "/", "color": "#000", "role": time_role if c == "TIME" else firm_role}
            for c in modules]
    return {"user": {"id": uid, "name": name, "email": email}, "tenant": {"id": tenant, "name": "F", "role": firm_role},
            "tenants": [], "modules": mods}


@pytest.fixture
def werkora(monkeypatch):
    """Włączone wspólne logowanie; odpowiedź platformy ustawiana w teście (calls – liczba zapytań)."""
    on = dataclasses.replace(platform.settings, platform_url="http://platforma.test", platform_tenant_id=TENANT)
    monkeypatch.setattr(platform, "settings", on)
    state = {"reply": (200, body()), "calls": 0}

    def fake(name, value):
        state["calls"] += 1
        assert name == "wyceny_session" and value == "sesja-1"
        return state["reply"]

    monkeypatch.setattr(platform, "fetch_me", fake)
    platform._cache.clear()
    yield state
    platform._cache.clear()


def as_platform(client, csrf="csrf-1"):
    client.cookies.set("wyceny_session", "sesja-1")
    client.cookies.set("wyceny_csrf", csrf)
    return client


def user(email):
    with SessionLocal() as db:
        return db.scalar(select(User).where(User.email == email))


def test_disabled_by_default_platform_cookie_is_ignored(client):
    as_platform(client)
    assert client.get("/api/v1/me").status_code == 401


def test_owner_links_existing_account_and_sees_werkora_flag(client, werkora):
    r = as_platform(client).get("/api/v1/me")
    assert r.status_code == 200, r.text
    assert r.json()["role"] == "OWNER" and r.json()["werkora"] is True
    u = user("owner@firma.pl")
    assert u.platform_user_id == 101 and u.name == "Szef Werkora"


def test_new_employee_is_created_without_password(client, werkora):
    werkora["reply"] = (200, body(uid=202, email="Monter@Firma.pl", name="Monter", firm_role="member",
                                  time_role="employee"))
    r = as_platform(client).get("/api/v1/me")
    assert r.status_code == 200, r.text
    assert r.json()["role"] == "EMPLOYEE"
    u = user("monter@firma.pl")
    assert u.platform_user_id == 202 and not u.must_change_password
    client.cookies.clear()
    r = client.post("/api/v1/auth/login", json={"email": "monter@firma.pl", "password": "!werkora"})
    assert r.status_code == 401  # konto Werkora nie loguje się hasłem w Czasie pracy


def test_role_follows_platform_and_owner_stays_unique(client, werkora):
    werkora["reply"] = (200, body(uid=303, email="admin@firma.pl", firm_role="owner", time_role="owner"))
    assert as_platform(client).get("/api/v1/me").json()["role"] == "OWNER"
    assert user("owner@firma.pl").role == "ADMIN"  # poprzedni szef – administrator
    platform._cache.clear()
    werkora["reply"] = (200, body(uid=303, email="admin@firma.pl", firm_role="member", time_role="manager"))
    assert client.get("/api/v1/me").json()["role"] == "MANAGER"


@pytest.mark.parametrize(("reply", "code", "detail"), [
    ((200, body(tenant="00000000-0000-0000-0000-000000000000")), 403, platform.OTHER_FIRM),
    ((200, body(modules=("ESTIMATE",))), 403, platform.NO_ACCESS),
    ((200, body(firm_role="member", time_role="szef")), 403, platform.NO_ACCESS),
    ((401, None), 401, None),
    ((403, None), 403, platform.ACCOUNT_SETUP),  # np. hasło startowe – bez pętli przez logowanie
    ((503, None), 503, None),
])
def test_refusals(client, werkora, reply, code, detail):
    werkora["reply"] = reply
    r = as_platform(client).get("/api/v1/me")
    assert r.status_code == code, r.text
    if detail:
        assert r.json()["detail"] == detail


def test_writes_require_platform_csrf(client, werkora):
    as_platform(client)
    assert client.post("/api/v1/auth/logout").status_code == 403
    assert client.post("/api/v1/auth/logout", headers={"X-CSRF-Token": "inny"}).status_code == 403
    r = client.post("/api/v1/auth/logout", headers={"X-CSRF-Token": "csrf-1"})
    assert r.status_code == 200 and r.json()["werkora"] is True


def test_password_is_managed_by_werkora(client, werkora):
    r = as_platform(client).post("/api/v1/auth/change-password", headers={"X-CSRF-Token": "csrf-1"},
                                 json={"current_password": "x" * 12, "new_password": "Nowe-Haslo-2026!"})
    assert r.status_code == 400


def test_platform_answer_is_cached_briefly(client, werkora):
    as_platform(client)
    for _ in range(3):
        assert client.get("/api/v1/me").status_code == 200
    assert werkora["calls"] == 1


def test_revoked_access_stops_writes_immediately_despite_cache(client, werkora):
    """1.4: odczyt może korzystać z krótkiego cache, ale zapis zawsze pyta platformę na świeżo."""
    as_platform(client)
    assert client.get("/api/v1/me").status_code == 200
    werkora["reply"] = (200, body(modules=("ESTIMATE",)))  # odebrano moduł Czas pracy
    r = client.post("/api/v1/auth/change-password", headers={"X-CSRF-Token": "csrf-1"},
                    json={"current_password": "x" * 12, "new_password": "Nowe-Haslo-2026!"})
    assert r.status_code == 403 and r.json()["detail"] == platform.NO_ACCESS


def test_own_session_still_works_with_platform_enabled(client, werkora, owner):
    client.cookies.clear()
    assert client.get("/api/v1/me", headers=owner).status_code == 200
    assert werkora["calls"] == 0


def test_config_platform_url_and_optional_tenant(monkeypatch):
    from app.core.config import ConfigError, load_settings

    monkeypatch.setenv("PLATFORM_URL", "http://platforma")
    monkeypatch.delenv("PLATFORM_TENANT_ID", raising=False)
    assert load_settings().platform_tenant_id == ""  # wiele firm (faza 2)
    monkeypatch.setenv("PLATFORM_TENANT_ID", "nie-uuid")
    with pytest.raises(ConfigError):
        load_settings()
    monkeypatch.delenv("PLATFORM_URL")
    monkeypatch.setenv("PLATFORM_TENANT_ID", TENANT)
    with pytest.raises(ConfigError):
        load_settings()
    monkeypatch.setenv("PLATFORM_TENANT_ID", TENANT)
    monkeypatch.setenv("PLATFORM_URL", "ftp://platforma")
    with pytest.raises(ConfigError):
        load_settings()
    monkeypatch.setenv("PLATFORM_URL", "http://platforma/")
    s = load_settings()
    assert s.platform_url == "http://platforma" and s.platform_tenant_id == TENANT


def test_fetch_me_forwards_cookie_over_http(monkeypatch):
    """Prawdziwe połączenie HTTP: cookie sesji trafia do platformy, kody błędów są przekazywane."""
    import json
    import threading
    from http.server import BaseHTTPRequestHandler, HTTPServer

    seen = {}

    class H(BaseHTTPRequestHandler):
        def do_GET(self):  # noqa: N802
            seen["cookie"], seen["path"] = self.headers.get("Cookie"), self.path
            ok = self.headers.get("Cookie") == "wyceny_session=abc"
            data = json.dumps(body()).encode()
            self.send_response(200 if ok else 401)
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            self.wfile.write(data if ok else b"{}")

        def log_message(self, *a):
            pass

    srv = HTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    try:
        on = dataclasses.replace(platform.settings, platform_url=f"http://127.0.0.1:{srv.server_port}",
                                 platform_tenant_id=TENANT)
        monkeypatch.setattr(platform, "settings", on)
        code, data = platform.fetch_me("wyceny_session", "abc")
        assert code == 200 and data["user"]["id"] == 101
        assert seen == {"cookie": "wyceny_session=abc", "path": "/api/platform/me"}
        assert platform.fetch_me("wyceny_session", "zla")[0] == 401
    finally:
        srv.shutdown()
    monkeypatch.setattr(platform, "settings", dataclasses.replace(on, platform_url="http://127.0.0.1:9"))
    assert platform.fetch_me("wyceny_session", "abc")[0] == 503


def _empty_time_module():
    """Czas pracy bez firmy (nowa instalacja w Werkorze – bez python -m app.setup)."""
    from sqlalchemy import text

    from app.core.db import engine

    with engine.begin() as conn:  # wszystkie tabele z danymi firmy, słowniki globalne zostają
        conn.execute(text("TRUNCATE companies RESTART IDENTITY CASCADE"))


def test_first_owner_entry_sets_up_company_from_platform(client, werkora):
    _empty_time_module()
    werkora["reply"] = (200, body(uid=1, email="szef@nowa.pl", time_role="owner"))
    werkora["reply"][1]["tenant"]["name"] = "Nowa Firma sp. z o.o."
    r = as_platform(client).get("/api/v1/me")
    assert r.status_code == 200, r.text
    assert r.json()["role"] == "OWNER" and r.json()["company_name"] == "Nowa Firma sp. z o.o."
    from app.org.models import Company, CompanySettings, WorkSchedule

    with SessionLocal() as db:
        c = db.scalar(select(Company))
        assert db.scalar(select(CompanySettings).where(CompanySettings.company_id == c.id)) is not None
        assert db.scalar(select(WorkSchedule).where(WorkSchedule.company_id == c.id)) is not None


def test_employee_cannot_be_first_in_empty_time_module(client, werkora):
    _empty_time_module()
    werkora["reply"] = (200, body(uid=2, email="monter@nowa.pl", firm_role="member", time_role="employee"))
    r = as_platform(client).get("/api/v1/me")
    assert r.status_code == 409 and "szef firmy" in r.json()["detail"]


def test_name_changed_in_werkora_account_reaches_time(client, werkora):
    """Imię zmienione w „Moje konto” Werkora trafia do Czasu pracy (bez zmiany roli)."""
    werkora["reply"] = (200, body(uid=404, email="imie@firma.pl", name="Stare Imię", firm_role="member",
                                  time_role="employee"))
    assert as_platform(client).get("/api/v1/me").json()["name"] == "Stare Imię"
    platform._cache.clear()
    werkora["reply"] = (200, body(uid=404, email="imie@firma.pl", name="Nowe Imię", firm_role="member",
                                  time_role="employee"))
    assert client.get("/api/v1/me").json()["name"] == "Nowe Imię"
    assert user("imie@firma.pl").name == "Nowe Imię"
