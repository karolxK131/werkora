"""Przygotowanie lokalnej konfiguracji (E1-05): tworzy backend/.env z losowym SECRET_KEY.

Uruchamiane przez start.bat przy każdym starcie. Nie nadpisuje istniejących wartości:
uzupełnia tylko brakujący SECRET_KEY. Plik .env nie trafia do repozytorium.
Celowo nie importuje app.config (walidacja konfiguracji następuje dopiero po utworzeniu pliku).
"""

from __future__ import annotations

import secrets
import sys
from pathlib import Path

ENV = Path(__file__).resolve().parents[1] / ".env"

TEMPLATE = """# Konfiguracja lokalna utworzona automatycznie przez start.bat.
# NIE udostępniaj i NIE dodawaj do repozytorium. Opis zmiennych: .env.example
APP_ENV=development
SECRET_KEY={key}
DATABASE_URL=sqlite:///./wyceny.db
ENABLED_MARKETS=PL
TOKEN_HOURS=12
"""


def ensure_env(path: Path = ENV) -> str:
    if not path.exists():
        path.write_text(TEMPLATE.format(key=secrets.token_urlsafe(48)), encoding="utf-8")
        return "created"
    text = path.read_text(encoding="utf-8-sig")
    has_key = any(line.strip().startswith("SECRET_KEY=") and line.split("=", 1)[1].strip()
                  for line in text.splitlines())
    if has_key:
        return "ok"
    lines = [ln for ln in text.splitlines() if not ln.strip().startswith("SECRET_KEY=")]
    lines.append(f"SECRET_KEY={secrets.token_urlsafe(48)}")
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return "key_added"


if __name__ == "__main__":
    state = ensure_env()
    print({"created": "Utworzono backend/.env z losowym kluczem.", "key_added": "Dodano SECRET_KEY do backend/.env.",
           "ok": "Konfiguracja backend/.env OK."}[state])
    sys.exit(0)
