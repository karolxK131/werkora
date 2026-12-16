"""Konfiguracja aplikacji (E1-11).

Jedno miejsce odczytu ustawień ze zmiennych środowiskowych. Opcjonalnie wczytuje plik
backend/.env (KLUCZ=wartość), który NIE trafia do repozytorium. Zmienne ustawione
w środowisku mają pierwszeństwo przed plikiem .env.

Błędna konfiguracja zatrzymuje start z czytelnym komunikatem (ConfigError), zamiast
uruchamiać aplikację z niebezpiecznymi wartościami domyślnymi. Opis zmiennych:
backend/.env.example.
"""

from __future__ import annotations

import logging
import os
import re
import secrets
from dataclasses import dataclass
from pathlib import Path

log = logging.getLogger("wyceny.config")

BACKEND_DIR = Path(__file__).resolve().parents[1]
ENVIRONMENTS = ("development", "test", "production")
KNOWN_MARKETS = ("PL", "DE")
# Znane, publicznie widoczne klucze (np. z dawnego start.bat) – nigdy nie wolno ich używać.
FORBIDDEN_SECRETS = {"lokalny-klucz-0123456789abcdef0123456789abcdef", "change-me", "changeme", "secret"}
MIN_SECRET_LEN = 32
# Plik z hasłem startowym tworzony przez start.bat (poza repozytorium); usuwany po zmianie hasła.
FIRST_LOGIN_FILE = BACKEND_DIR / "pierwsze-logowanie.txt"


class ConfigError(RuntimeError):
    pass


KEY_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")


def parse_dotenv(text: str) -> dict[str, str]:
    """Parser .env zgodny z typowym zachowaniem python-dotenv dla prostych plików.

    - `KLUCZ=wartość`, dzieli na PIERWSZYM `=` (wartość może zawierać `=`),
    - opcjonalny prefiks `export `, pusta wartość = pusty napis,
    - linie puste i zaczynające się od `#` są pomijane,
    - wartość w cudzysłowach '…' lub "…" jest brana dosłownie (także `#` i spacje),
    - w wartości bez cudzysłowów ` #` (spacja + #) zaczyna komentarz,
    - linia bez `=` lub z niepoprawną nazwą klucza = ConfigError z numerem linii.
    """
    out: dict[str, str] = {}
    for n, raw in enumerate(text.lstrip("\ufeff").splitlines(), start=1):
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        if line.startswith("export "):
            line = line[7:].lstrip()
        if "=" not in line:
            raise ConfigError(f".env, linia {n}: brak znaku '=' (oczekiwano KLUCZ=wartość)")
        key, val = line.split("=", 1)
        key, val = key.strip(), val.strip()
        if not KEY_RE.match(key):
            raise ConfigError(f".env, linia {n}: niepoprawna nazwa zmiennej {key!r}")
        if val[:1] in ("'", '"'):
            q = val[0]
            end = val.find(q, 1)
            if end == -1:
                raise ConfigError(f".env, linia {n}: niezamknięty cudzysłów")
            rest = val[end + 1:].strip()
            if rest and not rest.startswith("#"):
                raise ConfigError(f".env, linia {n}: tekst po zamykającym cudzysłowie")
            val = val[1:end]
        else:
            m = re.search(r"\s#", val)
            if m:
                val = val[:m.start()].rstrip()
        out[key] = val
    return out


def load_dotenv(path: Path) -> None:
    """Wczytuje plik .env. Zmienne ustawione w środowisku mają pierwszeństwo (nie są nadpisywane)."""
    if not path.is_file():
        return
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
    migration_database_url: str
    secret_key: str
    secret_key_generated: bool
    token_hours: int
    session_idle_minutes: int
    cors_origins: tuple[str, ...]
    frontend_dist: Path
    enabled_markets: tuple[str, ...]
    backup_dir: Path
    backup_keep: int
    schema_check: str
    rls_check: str
    # E5-01: magazyn dokumentów (archiwum ofert). local = katalog na dysku, s3 = magazyn zgodny z S3.
    storage_backend: str = "local"
    documents_dir: Path = BACKEND_DIR / "documents"
    s3_endpoint_url: str | None = None
    s3_bucket: str = ""
    s3_region: str = "eu-central-1"
    s3_prefix: str = ""
    # E6-04a: logi i monitoring błędów
    log_format: str = "text"  # text / json (produkcja: json)
    sentry_dsn: str = ""  # puste = Sentry wyłączone
    sentry_environment: str = ""
    # E6-05a: wycofanie wdrożenia – poprzednia wersja programu może wystartować na schemacie nowszym
    # o migracje rozszerzające (tylko świadomie, na czas wycofania; patrz DEPLOYMENT_GUIDE §1)
    schema_allow_newer: bool = False
    # E7-02: limity (na minutę; 0 = wyłączony – domyślnie tylko w testach)
    rate_limit_user: int = 600
    rate_limit_anon: int = 120
    rate_limit_heavy: int = 20
    max_request_mb: int = 25
    import_max_mb: int = 10
    import_max_rows: int = 20000
    # E7-07 (J-2): wymaganie MFA dla Właściciela i Administratora (oraz wszystkich w firmie z require_mfa).
    # Wyłączalne tylko poza produkcją (testy); w produkcji zawsze włączone.
    mfa_enforce: bool = True
    # Werkora (decyzja Karola 2026-12-13): logowanie dwuskładnikowe i kody można na razie całkiem wyłączyć
    # (MFA_DISABLED=1) – logowanie samym hasłem, bez kodu z telefonu i kodów zapasowych, także dla kont,
    # które miały MFA włączone (sekret zostaje w bazie, więc po MFA_DISABLED=0 wraca bez ponownej konfiguracji).
    mfa_disabled: bool = False

    @property
    def is_production(self) -> bool:
        return self.app_env == "production"

    @property
    def is_sqlite(self) -> bool:
        return self.database_url.startswith("sqlite")

    def market_enabled(self, market: str | None) -> bool:
        return (market or "PL") in self.enabled_markets


def load_settings() -> Settings:
    if os.environ.get("WYCENY_NO_DOTENV") != "1":
        load_dotenv(BACKEND_DIR / ".env")

    env = (os.environ.get("APP_ENV") or "development").strip().lower()
    if env not in ENVIRONMENTS:
        raise ConfigError(f"APP_ENV musi być jednym z: {', '.join(ENVIRONMENTS)} (jest: {env!r})")

    key = os.environ.get("SECRET_KEY") or ""
    generated = False
    if key:
        if key in FORBIDDEN_SECRETS:
            raise ConfigError("SECRET_KEY ma znaną, publiczną wartość. Wygeneruj nowy klucz: "
                              "python -c \"import secrets; print(secrets.token_urlsafe(48))\"")
        if len(key) < MIN_SECRET_LEN:
            raise ConfigError(f"SECRET_KEY musi mieć co najmniej {MIN_SECRET_LEN} znaków")
    elif env == "production":
        raise ConfigError("SECRET_KEY jest wymagany w środowisku produkcyjnym")
    else:
        key = secrets.token_urlsafe(48)
        generated = True

    db_url = os.environ.get("DATABASE_URL") or "sqlite:///./wyceny.db"
    if env == "production" and db_url.startswith("sqlite") and os.environ.get("ALLOW_SQLITE_IN_PRODUCTION") != "1":
        raise ConfigError("Produkcja wymaga PostgreSQL (DATABASE_URL=postgresql+psycopg://...). "
                          "SQLite tylko lokalnie.")

    # Migracje i narzędzia operatora łączą się rolą właściciela schematu (etap 3b); aplikacja – rolą
    # wyceny_app bez BYPASSRLS. Bez osobnego adresu (SQLite, środowisko developerskie) – ten sam adres.
    migration_url = os.environ.get("MIGRATION_DATABASE_URL") or db_url
    if migration_url.startswith("sqlite") != db_url.startswith("sqlite"):
        raise ConfigError("MIGRATION_DATABASE_URL i DATABASE_URL muszą wskazywać ten sam rodzaj bazy")

    markets = tuple(dict.fromkeys(m.strip().upper() for m in (os.environ.get("ENABLED_MARKETS") or "PL").split(",")
                                  if m.strip()))
    unknown = [m for m in markets if m not in KNOWN_MARKETS]
    if unknown or not markets:
        raise ConfigError(f"ENABLED_MARKETS: dozwolone {', '.join(KNOWN_MARKETS)} (jest: {', '.join(markets) or '–'})")

    origins = tuple(o.strip() for o in (os.environ.get("CORS_ORIGINS") or "http://localhost:5173").split(",")
                    if o.strip())
    if "*" in origins:
        raise ConfigError("CORS_ORIGINS nie może zawierać '*' (wysyłane są dane logowania)")

    dist = Path(os.environ.get("FRONTEND_DIST") or BACKEND_DIR.parent / "frontend" / "dist")
    backup_dir = Path(os.environ.get("BACKUP_DIR") or BACKEND_DIR / "backups")
    documents_dir = Path(os.environ.get("DOCUMENTS_DIR") or BACKEND_DIR / "documents")
    storage_backend = _choice("STORAGE_BACKEND", "local", ("local", "s3"))
    s3_bucket = (os.environ.get("S3_BUCKET") or "").strip()
    if storage_backend == "s3" and not s3_bucket:
        raise ConfigError("STORAGE_BACKEND=s3 wymaga S3_BUCKET (klucze dostępu: S3_ACCESS_KEY_ID / S3_SECRET_ACCESS_KEY "
                          "albo standardowe zmienne AWS_*)")

    return Settings(
        app_env=env,
        database_url=db_url,
        migration_database_url=migration_url,
        secret_key=key,
        secret_key_generated=generated,
        token_hours=_int("TOKEN_HOURS", 12, 1, 168),
        # E7-01 (ASVS 7.3.1): wylogowanie po bezczynności; 0 = wyłączone
        session_idle_minutes=_int("SESSION_IDLE_MINUTES", 120, 0, 10080),
        cors_origins=origins,
        frontend_dist=dist,
        enabled_markets=markets,
        backup_dir=backup_dir,
        backup_keep=_int("BACKUP_KEEP", 30, 1, 1000),
        schema_check=_choice("SCHEMA_CHECK", "strict" if env == "production" else "warn", ("strict", "warn", "off")),
        # Produkcja: bez możliwości wyłączenia – rola omijająca RLS lub tabela bez RLS = brak startu (etap 3b).
        rls_check="strict" if env == "production" else _choice("RLS_CHECK", "warn", ("strict", "warn", "off")),
        storage_backend=storage_backend,
        documents_dir=documents_dir,
        s3_endpoint_url=(os.environ.get("S3_ENDPOINT_URL") or "").strip() or None,
        s3_bucket=s3_bucket,
        s3_region=(os.environ.get("S3_REGION") or "eu-central-1").strip(),
        s3_prefix=(os.environ.get("S3_PREFIX") or "").strip().strip("/"),
        log_format=_choice("LOG_FORMAT", "json" if env == "production" else "text", ("text", "json")),
        sentry_dsn=(os.environ.get("SENTRY_DSN") or "").strip(),
        sentry_environment=(os.environ.get("SENTRY_ENVIRONMENT") or env).strip(),
        schema_allow_newer=os.environ.get("SCHEMA_ALLOW_NEWER") == "1",
        rate_limit_user=_int("RATE_LIMIT_USER", 0 if env == "test" else 600, 0, 100000),
        rate_limit_anon=_int("RATE_LIMIT_ANON", 0 if env == "test" else 120, 0, 100000),
        rate_limit_heavy=_int("RATE_LIMIT_HEAVY", 0 if env == "test" else 20, 0, 100000),
        max_request_mb=_int("MAX_REQUEST_MB", 25, 1, 500),
        import_max_mb=_int("IMPORT_MAX_MB", 10, 1, 200),
        import_max_rows=_int("IMPORT_MAX_ROWS", 20000, 10, 1000000),
        mfa_enforce=True if env == "production" else os.environ.get("MFA_ENFORCE", "0" if env == "test" else "1") == "1",
        mfa_disabled=os.environ.get("MFA_DISABLED", "0") == "1",
    )


settings = load_settings()
if settings.secret_key_generated:
    log.warning("Brak SECRET_KEY: użyto klucza tymczasowego. Po restarcie wszyscy zostaną wylogowani. "
                "Ustaw SECRET_KEY w backend/.env.")
