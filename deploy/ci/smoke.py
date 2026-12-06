"""Test dymny wdrożenia (etap 6a): logowanie, projekt z pozycją, oferta PDF z archiwum.

    python3 smoke.py <adres> <e-mail> <hasło> [nazwa projektu] [nowe hasło]   → JSON z wynikiem na stdout

Od etapu 7a produkcja wymaga TOTP od właściciela: przy pierwszym logowaniu test konfiguruje MFA (jak użytkownik
w aplikacji), sekret zapisuje w pliku SMOKE_MFA_FILE i przy kolejnych logowaniach podaje kod (drugi krok).

Tylko biblioteka standardowa (uruchamiany na maszynie CI, poza kontenerami). Ciasteczka obsługiwane ręcznie,
bo w produkcji mają flagę Secure, a test idzie po HTTP w sieci lokalnej.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import os
import struct
import sys
import time
import urllib.error
import urllib.parse
import urllib.request


class Client:
    def __init__(self, base: str):
        self.base = base.rstrip("/")
        self.cookies: dict[str, str] = {}

    def req(self, method: str, path: str, body=None, form=None, raw=False):
        data, headers = None, {}
        if form is not None:
            data = urllib.parse.urlencode(form).encode()
            headers["Content-Type"] = "application/x-www-form-urlencoded"
        elif body is not None:
            data = json.dumps(body).encode()
            headers["Content-Type"] = "application/json"
        if self.cookies:
            headers["Cookie"] = "; ".join(f"{k}={v}" for k, v in self.cookies.items())
        csrf = self.cookies.get("__Host-wyceny_csrf") or self.cookies.get("wyceny_csrf")
        if csrf:
            headers["X-CSRF-Token"] = csrf
        r = urllib.request.Request(self.base + path, data=data, method=method, headers=headers)
        try:
            resp = urllib.request.urlopen(r, timeout=30)
        except urllib.error.HTTPError as e:
            raise SystemExit(f"{method} {path} → {e.code}: {e.read()[:300]!r}") from None
        for c in resp.headers.get_all("Set-Cookie") or []:
            k, v = c.split(";", 1)[0].split("=", 1)
            self.cookies[k.strip()] = v.strip()
        content = resp.read()
        return (content, resp.headers) if raw else json.loads(content or b"null")


MFA_FILE = os.environ.get("SMOKE_MFA_FILE", "/tmp/wyceny-smoke-mfa.json")


def _state() -> dict:
    try:
        with open(MFA_FILE) as f:
            return json.load(f)
    except FileNotFoundError:
        return {}


def totp(secret: str) -> str:
    """RFC 6238 (SHA-1, 6 cyfr, 30 s). Kod z kroku nowszego niż ostatnio użyty – serwer odrzuca powtórzenia."""
    st = _state()
    while int(time.time()) // 30 <= st.get("last_step", -1):
        time.sleep(1)
    step = int(time.time()) // 30
    key = base64.b32decode(secret.upper() + "=" * (-len(secret) % 8))
    h = hmac.new(key, struct.pack(">Q", step), hashlib.sha1).digest()
    o = h[-1] & 15
    code = (struct.unpack(">I", h[o:o + 4])[0] & 0x7FFFFFFF) % 1_000_000
    st.update(secret=secret, last_step=step)
    with open(MFA_FILE, "w") as f:
        json.dump(st, f)
    return f"{code:06d}"


def main() -> None:
    base, email, password = sys.argv[1:4]
    name = sys.argv[4] if len(sys.argv) > 4 else "Projekt testu dymnego"
    new_password = sys.argv[5] if len(sys.argv) > 5 else None
    c = Client(base)
    login = c.req("POST", "/api/auth/login", form={"username": email, "password": password})
    if login.get("mfa_required"):
        c.req("POST", "/api/auth/mfa/verify", body={"code": totp(_state()["secret"])})
    # E7-01: w produkcji cookie z prefiksem __Host- (ASVS 3.3.3)
    assert "__Host-wyceny_session" in c.cookies, f"brak cookie __Host-: {sorted(c.cookies)}"
    me = c.req("GET", "/api/auth/me")
    if me["must_change_password"]:
        assert new_password, "konto wymaga zmiany hasła – podaj nowe hasło"
        c.req("POST", "/api/auth/change-password", body={"old_password": password, "new_password": new_password})
        password = new_password
        me = c.req("GET", "/api/auth/me")
    if me.get("mfa_setup_required"):
        secret = c.req("POST", "/api/auth/mfa/setup", body={"password": password})["secret"]
        codes = c.req("POST", "/api/auth/mfa/enable", body={"code": totp(secret)})["recovery_codes"]
        assert len(codes) == 10, "brak kodów zapasowych"
    p = c.req("POST", "/api/projects", body={"name": name, "start": "sections"})
    sec = p["sections"][0]["id"]
    p = c.req("POST", f"/api/projects/{p['id']}/items",
              body={"section_id": sec, "source_type": "manual", "name": "Gniazdo 230 V (test)", "unit": "szt",
                    "quantity": "10", "unit_cost": "55.50", "labor_hours": "0.5"})
    pdf, headers = c.req("POST", f"/api/projects/{p['id']}/offers",
                         body={"kind": "detailed", "accept_missing_prices": True}, raw=True)
    oid = int(headers["X-Offer-Id"])
    again, h2 = c.req("GET", f"/api/offers/{oid}/pdf", raw=True)
    assert pdf[:4] == b"%PDF" and again == pdf, "pobrana oferta różni się od wystawionej"
    full = c.req("GET", f"/api/projects/{p['id']}")
    print(json.dumps({"project_id": p["id"], "name": name, "net": full["calculation"]["net"], "offer_id": oid,
                      "sha256": hashlib.sha256(pdf).hexdigest()}))


if __name__ == "__main__":
    main()
