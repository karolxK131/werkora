"""Sesja dla skanu ZAP (etap 7a, E7-06a): logowanie konta testowego (z kodem TOTP, jak smoke.py) i wypisanie
ciasteczek sesji oraz tokenu CSRF, które ZAP dołącza do każdego zapytania skanu API.

    python3 zap_session.py <adres> <e-mail> <hasło>   → "cookie<TAB>csrf" na stdout
"""

from __future__ import annotations

import sys

from smoke import Client, _state, totp


def main() -> None:
    base, email, password = sys.argv[1:4]
    c = Client(base)
    login = c.req("POST", "/api/auth/login", form={"username": email, "password": password})
    if login.get("mfa_required"):
        c.req("POST", "/api/auth/mfa/verify", body={"code": totp(_state()["secret"])})
    me = c.req("GET", "/api/auth/me")
    assert me["tenant_id"] and not me.get("mfa_setup_required"), me
    cookie = ";".join(f"{k}={v}" for k, v in c.cookies.items())
    print(f"{cookie}\t{c.cookies.get('__Host-wyceny_csrf') or c.cookies['wyceny_csrf']}")


if __name__ == "__main__":
    main()
