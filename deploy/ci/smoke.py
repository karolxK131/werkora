"""Test dymny wdrożenia (etap 6a): logowanie, projekt z pozycją, oferta PDF z archiwum.

    python3 smoke.py <adres> <e-mail> <hasło> [nazwa projektu] [nowe hasło]   → JSON z wynikiem na stdout

Tylko biblioteka standardowa (uruchamiany na maszynie CI, poza kontenerami). Ciasteczka obsługiwane ręcznie,
bo w produkcji mają flagę Secure, a test idzie po HTTP w sieci lokalnej.
"""

from __future__ import annotations

import hashlib
import json
import sys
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
        if "wyceny_csrf" in self.cookies:
            headers["X-CSRF-Token"] = self.cookies["wyceny_csrf"]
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


def main() -> None:
    base, email, password = sys.argv[1:4]
    name = sys.argv[4] if len(sys.argv) > 4 else "Projekt testu dymnego"
    new_password = sys.argv[5] if len(sys.argv) > 5 else None
    c = Client(base)
    login = c.req("POST", "/api/auth/login", form={"username": email, "password": password})
    if login["user"]["must_change_password"]:
        assert new_password, "konto wymaga zmiany hasła – podaj nowe hasło"
        c.req("POST", "/api/auth/change-password", body={"old_password": password, "new_password": new_password})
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
