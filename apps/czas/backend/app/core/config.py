"""Konfiguracja aplikacji – jedno miejsce odczytu ustawień (wzorzec z programu wyceny).

Wczytuje opcjonalny plik backend/.env (KLUCZ=wartość, poza repozytorium). Zmienne środowiska mają
pierwszeństwo. Błędna konfiguracja zatrzymuje start (ConfigError) zamiast działać na niebezpiecznych
wartościach domyślnych. Opis zmiennych: backend/.env.example.
"""

from __future__ import annotations

import logging
import os
import re
import secrets
from dataclasses import dataclass
from pathlib import Path

log = logging.getLogger("kadry.config")

BACKEND_DIR = Path(__file__).resolve().parents[2]
ENVIRONMENTS = ("development", "test", "production")
FORBIDDEN_SECRETS = {"change-me", "changeme", "secret"}
MIN_SECRET_LEN = 32
KEY_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")


class ConfigError(RuntimeError):
    pass


def parse_dotenv(text: str) -> dict[str, str]:
    """Prosty parser .env: KLUCZ=wartość, `export `, komentarze `#`, wartości w cudzysłowach dosłownie."""
    out: dict[str, str] = {}
    for n, raw in enumerate(text.lstrip("﻿").splitlines(), start=1):
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        if line.startswith("export "):
            line = line[7:].lstrip()
        if "=" not in line:
            raise ConfigError(f".env, linia {n}: brak znaku '=' (oczekiwano KLUCZ=wartość)")
        key, val = (p.strip() for p in line.split("=", 1))
        if not KEY_RE.match(key):
            raise ConfigError(f".env, linia {n}: niepoprawna nazwa zmiennej {key!r}")
        if val[:1] in ("'", '"'):
            end = val.find(val[0], 1)
            if end == -1:
                raise ConfigError(f".env, linia {n}: niezamknięty cudzysłów")
            val = val[1:end]
        elif m := re.search(r"\s#", val):
            val = val[: m.start()].rstrip()
        out[key] = val
    return out


def load_dotenv(path: Path) -> None:
    if path.is_file():
        for key, val in parse_dotenv(path.read_text(encoding="utf-8-sig")).items():
            os.environ.setdefault(key, val)


def _int(name: str, default: int, lo: int, hi: int) -> int:
    raw = os.environ.get(name)
    if raw in (None, ""):
        return default
    try:
        v = int(raw)
    except ValueError:
        raise ConfigError(f"{name} musi być liczbą całkowitą (jest: {raw!r})") from None
    if not lo <= v <= hi:
        raise ConfigError(f"{name} musi być w zakresie {lo}–{hi} (jest: {v})")
    return v


def _choice(name: str, default: str, allowed: tuple[str, ...]) -> str:
    v = (os.environ.get(name) or default).strip().lower()
    if v not in allowed:
        raise ConfigError(f"{name} musi być jednym z: {', '.join(allowed)} (jest: {v!r})")
    return v


@dataclass(frozen=True)
class Settings:
    app_env: str
    database_url: str
    secret_key: str
    secret_key_generated: bool
    session_hours: int
    cors_origins: tuple[str, ...]
    frontend_dist: Path
    schema_check: str
    files_dir: Path
    max_upload_mb: int
    # Werkora (krok 3a): wspólne logowanie przez platformę (backend Wycen). Puste = własne logowanie jak dotąd.
    platform_url: str = ""
    platform_tenant_id: str = ""
    # Werkora: wspólna baza z Wycenami – tabele Czasu pracy w osobnym schemacie (np. "czas"). Puste = public.
    db_schema: str = ""

    @property
    def is_production(self) -> bool:
        return self.app_env == "production"


def load_settings() -> Settings:
    if os.environ.get("KADRY_NO_DOTENV") != "1":
        load_dotenv(BACKEND_DIR / ".env")

    env = (os.environ.get("APP_ENV") or "development").strip().lower()
    if env not in ENVIRONMENTS:
        raise ConfigError(f"APP_ENV musi być jednym z: {', '.join(ENVIRONMENTS)} (jest: {env!r})")

    key, generated = os.environ.get("SECRET_KEY") or "", False
    if key:
        if key in FORBIDDEN_SECRETS:
            raise ConfigError("SECRET_KEY ma znaną wartość – wygeneruj nowy klucz")
        if len(key) < MIN_SECRET_LEN:
            raise ConfigError(f"SECRET_KEY musi mieć co najmniej {MIN_SECRET_LEN} znaków")
    elif env == "production":
        raise ConfigError("SECRET_KEY jest wymagany w środowisku produkcyjnym")
    else:
        key, generated = secrets.token_urlsafe(48), True

    db_url = os.environ.get("DATABASE_URL") or "postgresql+psycopg://kadry:kadry@localhost:5432/kadry"
    if not db_url.startswith("postgresql"):
        raise ConfigError("DATABASE_URL musi wskazywać PostgreSQL (postgresql+psycopg://...) – ADR-03")

    origins = tuple(o.strip() for o in (os.environ.get("CORS_ORIGINS") or "http://localhost:5173").split(",")
                    if o.strip())
    if "*" in origins:
        raise ConfigError("CORS_ORIGINS nie może zawierać '*' (wysyłane są dane logowania)")

    platform_url = (os.environ.get("PLATFORM_URL") or "").strip().rstrip("/")
    platform_tenant = (os.environ.get("PLATFORM_TENANT_ID") or "").strip().lower()
    if platform_url and not platform_url.startswith(("http://", "https://")):
        raise ConfigError("PLATFORM_URL musi zaczynać się od http:// albo https://")
    if platform_tenant and not platform_url:
        raise ConfigError("PLATFORM_TENANT_ID bez PLATFORM_URL – ustaw adres platformy Werkora")
    if platform_tenant and not re.fullmatch(r"[0-9a-f-]{36}", platform_tenant):
        raise ConfigError("PLATFORM_TENANT_ID musi być identyfikatorem UUID firmy Werkora")

    db_schema = (os.environ.get("DATABASE_SCHEMA") or "").strip()
    if db_schema and not re.fullmatch(r"[a-z_][a-z0-9_]{0,62}", db_schema):
        raise ConfigError("DATABASE_SCHEMA: tylko małe litery, cyfry i _ (np. czas)")
    if db_schema == "public":
        db_schema = ""

    return Settings(
        app_env=env,
        database_url=db_url,
        secret_key=key,
        secret_key_generated=generated,
        session_hours=_int("SESSION_HOURS", 12, 1, 168),
        cors_origins=origins,
        frontend_dist=Path(os.environ.get("FRONTEND_DIST") or BACKEND_DIR.parent / "frontend" / "dist"),
        files_dir=Path(os.environ.get("FILES_DIR") or BACKEND_DIR / "var" / "files"),
        max_upload_mb=_int("MAX_UPLOAD_MB", 10, 1, 50),
        schema_check=_choice("SCHEMA_CHECK", "strict" if env == "production" else "warn", ("strict", "warn", "off")),
        platform_url=platform_url,
        platform_tenant_id=platform_tenant,
        db_schema=db_schema,
    )


settings = load_settings()
if settings.secret_key_generated:
    log.warning("Brak SECRET_KEY: użyto klucza tymczasowego – po restarcie wszyscy zostaną wylogowani.")
