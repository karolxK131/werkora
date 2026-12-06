"""Polecenia operatora dla kont (etap 4a, E4-06): reset hasła i odblokowanie po limicie prób.

    python -m app.passwords reset --email osoba@firma.pl            # hasło wygenerowane, wypisane raz
    python -m app.passwords reset --email osoba@firma.pl --password-file /bezpieczne/miejsce/haslo.txt
    python -m app.passwords unlock --email osoba@firma.pl           # kasuje nieudane próby logowania
    python -m app.passwords mfa-reset --email osoba@firma.pl        # wyłącza MFA (zgubiony telefon, E7-07)

Reset: nowe hasło startowe (użytkownik musi je zmienić przy logowaniu), koniec wszystkich sesji konta,
wpis w dzienniku. Hasło nie trafia do logów ani do bazy w postaci jawnej. Polecenie działa na koncie
(globalnie, niezależnie od firmy) – dlatego tylko dla operatora instalacji, nie przez API firmy.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from sqlalchemy import delete, select


def reset_password(db, email: str, password: str | None = None) -> str:
    from .auth import _key, end_sessions, hash_password, password_problem
    from .models import AuditLog, LoginAttempt, User
    from .seed import generate_password

    u = db.scalar(select(User).where(User.email == email.strip().lower()))
    if u is None:
        raise SystemExit(f"Nie ma konta {email}")
    pw = password or generate_password()
    if problem := password_problem(pw, u.email):
        raise SystemExit(f"Hasło odrzucone: {problem}")
    u.password_hash = hash_password(pw)
    u.must_change_password = True
    u.token_version = (u.token_version or 0) + 1
    n = end_sessions(db, u.id)
    db.execute(delete(LoginAttempt).where(LoginAttempt.account_key == _key("acc", u.email)))
    db.add(AuditLog(user_id=None, action="operator_password_reset", entity="user", entity_id=u.id,
                    detail={"sessions_ended": n}))
    db.commit()
    return pw


def unlock(db, email: str) -> int:
    from .auth import _key
    from .models import LoginAttempt

    n = db.execute(delete(LoginAttempt).where(LoginAttempt.account_key == _key("acc", email.strip().lower()))).rowcount
    db.commit()
    return n or 0


def mfa_reset(db, email: str) -> None:
    from .models import AuditLog, User
    from .routers.mfa import reset_mfa

    u = db.scalar(select(User).where(User.email == email.strip().lower()))
    if u is None:
        raise SystemExit(f"Nie ma konta {email}")
    reset_mfa(db, u)
    db.add(AuditLog(user_id=None, action="operator_mfa_reset", entity="user", entity_id=u.id, detail={}))
    db.commit()


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="python -m app.passwords", description="Reset hasła i odblokowanie konta")
    sub = ap.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("reset")
    r.add_argument("--email", required=True)
    r.add_argument("--password-file", help="zapisz nowe hasło do pliku zamiast wypisywać (poza repozytorium)")
    u = sub.add_parser("unlock")
    u.add_argument("--email", required=True)
    m = sub.add_parser("mfa-reset", help="wyłącza logowanie dwuskładnikowe konta i kończy jego sesje")
    m.add_argument("--email", required=True)
    a = ap.parse_args(argv)

    from .db import SessionLocal

    with SessionLocal() as db:
        if a.cmd == "mfa-reset":
            mfa_reset(db, a.email)
            print("Logowanie dwuskładnikowe wyłączone, sesje zakończone. Rola wymagająca MFA każe skonfigurować je "
                  "przy następnym logowaniu – sprawdź tożsamość osoby, zanim wykonasz to polecenie.")
            return 0
        if a.cmd == "unlock":
            print(f"Usunięto nieudane próby logowania: {unlock(db, a.email)}")
            return 0
        pw = reset_password(db, a.email)
    if a.password_file:
        Path(a.password_file).write_text(pw + "\n", encoding="utf-8")
        print(f"Nowe hasło startowe zapisane w {a.password_file}. Użytkownik zmieni je przy logowaniu.")
    else:
        print(f"Nowe hasło startowe (pokazywane raz, użytkownik zmieni je przy logowaniu): {pw}")
    print("Wszystkie sesje konta zostały zakończone.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
