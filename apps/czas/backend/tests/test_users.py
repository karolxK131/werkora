from tests.conftest import login, role_headers


def _user_id(client, h, email):
    return next(u["id"] for u in client.get("/api/v1/users", headers=h).json() if u["email"] == email)


def test_create_user_with_initial_password(client, owner):
    r = client.post("/api/v1/users", headers=owner, json={"email": "Nowy@Firma.pl", "name": "Nowy", "role": "EMPLOYEE"})
    assert r.status_code == 201
    body = r.json()
    assert body["user"]["email"] == "nowy@firma.pl" and body["user"]["must_change_password"]
    h = login(client, "nowy@firma.pl", body["initial_password"])
    assert client.get("/api/v1/org/company", headers=h).status_code == 403  # najpierw zmiana hasła


def test_duplicate_email(client, owner):
    r = client.post("/api/v1/users", headers=owner, json={"email": "admin@firma.pl", "name": "X", "role": "EMPLOYEE"})
    assert r.status_code == 409


def test_nobody_can_create_second_owner(client, owner):
    admin = role_headers(client, "ADMIN")
    for h in (owner, admin):
        r = client.post("/api/v1/users", headers=h, json={"email": "x@firma.pl", "name": "X", "role": "OWNER"})
        assert r.status_code == 403


def test_owner_protected(client, owner):
    admin = role_headers(client, "ADMIN")
    oid = _user_id(client, owner, "owner@firma.pl")
    assert client.patch(f"/api/v1/users/{oid}", headers=admin, json={"active": False}).status_code == 409
    assert client.patch(f"/api/v1/users/{oid}", headers=admin, json={"name": "Inny"}).status_code == 403
    assert client.post(f"/api/v1/users/{oid}/reset-password", headers=admin).status_code == 403


def test_role_change_ends_sessions(client, owner):
    emp = role_headers(client, "EMPLOYEE")
    uid = _user_id(client, owner, "employee@firma.pl")
    r = client.patch(f"/api/v1/users/{uid}", headers=owner, json={"role": "MANAGER"})
    assert r.status_code == 200 and r.json()["role"] == "MANAGER"
    assert client.get("/api/v1/me", headers=emp).status_code == 401
    assert client.get("/api/v1/me", headers=login(client, "employee@firma.pl")).json()["role"] == "MANAGER"


def test_reset_password(client, owner):
    uid = _user_id(client, owner, "employee@firma.pl")
    pw = client.post(f"/api/v1/users/{uid}/reset-password", headers=owner).json()["initial_password"]
    h = login(client, "employee@firma.pl", pw)
    assert client.get("/api/v1/me", headers=h).json()["must_change_password"] is True


def test_transfer_owner(client, owner):
    uid = _user_id(client, owner, "admin@firma.pl")
    assert client.post(f"/api/v1/users/{uid}/transfer-owner", headers=owner).status_code == 200
    roles = {u["email"]: u["role"] for u in client.get("/api/v1/users", headers=login(client, "admin@firma.pl")).json()}
    assert roles["admin@firma.pl"] == "OWNER" and roles["owner@firma.pl"] == "ADMIN"
    assert list(roles.values()).count("OWNER") == 1


def test_cannot_deactivate_self(client):
    admin = role_headers(client, "ADMIN")
    uid = _user_id(client, admin, "admin@firma.pl")
    assert client.patch(f"/api/v1/users/{uid}", headers=admin, json={"active": False}).status_code == 409
