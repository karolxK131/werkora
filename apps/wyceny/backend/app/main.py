import logging
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy.exc import DataError, IntegrityError, OperationalError
from sqlalchemy.orm.exc import ObjectDeletedError, StaleDataError

from .config import settings as cfg
from .db import engine
from .immutability import LockedError
from .http_security import install_limits, install_security_headers
from .observability import capture, configure_logging, init_sentry, install_request_logging
from .routers import auth, library, materials, mfa, offers, projects, settings, site_reports, tenant_data

VERSION = "0.9.0"
log = logging.getLogger("wyceny")
if cfg.app_env != "test":
    configure_logging(cfg.log_format)
if init_sentry(cfg.sentry_dsn, cfg.sentry_environment, f"wyceny@{VERSION}"):
    log.info("Monitoring błędów włączony (Sentry, środowisko %s)", cfg.sentry_environment)

def check_schema() -> str:
    """Zgodność schematu bazy z kodem. Aplikacja nie migruje – robi to `python -m app.migrate`."""
    from .migrate import NewerSchemaError, status

    try:
        st = status()
    except NewerSchemaError as e:
        log.warning("%s", e)
        return "newer"
    except Exception as e:  # noqa: BLE001
        log.error("Nie można sprawdzić schematu bazy: %s", e)
        return "error"
    if st["current"] is None and cfg.app_env == "test":
        return "unmanaged"  # testy tworzą schemat bez Alembica
    return "current" if not st["pending"] else "outdated"


@asynccontextmanager
async def lifespan(_: FastAPI):
    if cfg.schema_check != "off":
        state = check_schema()
        if state == "newer" and cfg.schema_allow_newer:
            log.warning("Schemat bazy jest NOWSZY niż ta wersja programu – start dozwolony (SCHEMA_ALLOW_NEWER=1, "
                        "wycofanie wdrożenia). Wróć do właściwej wersji jak najszybciej.")
        elif state in ("outdated", "error", "newer"):
            msg = ("Schemat bazy nie odpowiada wersji programu. Uruchom: python -m app.migrate "
                   "(lokalnie robi to start.bat).")
            if cfg.schema_check == "strict":
                raise RuntimeError(msg)
            log.warning(msg)
    if cfg.rls_check != "off":
        check_rls()
    yield


def check_rls() -> None:
    """Izolacja firm w PostgreSQL (etap 3b): rola aplikacji bez SUPERUSER/BYPASSRLS, RLS na tabelach firm."""
    from .db_roles import verify

    found = verify(engine)
    if not found:
        return
    msg = ("Izolacja firm w bazie nie jest zapewniona: " + "; ".join(found)
           + ". Aplikacja musi łączyć się rolą wyceny_app (python -m app.db_roles provision), "
             "a schemat musi być po migracjach (python -m app.migrate).")
    if cfg.rls_check == "strict":
        raise RuntimeError(msg)
    log.warning(msg)


# Dokumentacja API (/docs, /openapi.json) tylko poza produkcją (E7-03, decyzja J-7); w repozytorium:
# docs/API_DOCUMENTATION.md.
def api_docs_options(production: bool) -> dict:
    return {"docs_url": None, "redoc_url": None, "openapi_url": None} if production else {}


_api_docs = api_docs_options(cfg.is_production)
app = FastAPI(title="Wyceny Elektryczne API", version=VERSION, lifespan=lifespan,
              description="System wycen i ofertowania prac elektrycznych. Dokumentacja silnika: docs/SILNIK.md",
              **_api_docs)

app.add_middleware(CORSMiddleware, allow_origins=list(cfg.cors_origins), allow_credentials=True,
                   allow_methods=["*"],
                   allow_headers=["*"], expose_headers=["X-Offer-Id", "Content-Disposition"])


@app.exception_handler(RequestValidationError)
async def validation_error(_: Request, exc: RequestValidationError):
    """Błędy walidacji żądania po polsku, z nazwą pola (zamiast „Input should be less than 100”)."""
    from .validation_messages import polish_detail

    return JSONResponse(status_code=422, content={"detail": polish_detail(list(exc.errors()))})


@app.exception_handler(ValueError)
async def value_error(_: Request, exc: ValueError):
    # Błędy walidacji z silnika (np. niepoprawna podstawa narzutu) jako czytelny komunikat
    return JSONResponse(status_code=422, content={"detail": str(exc)})


@app.exception_handler(LockedError)
async def locked_error(_: Request, exc: LockedError):
    """Zapis zablokowany przez zasady niezmienności (etap 5b): projekt po wysłaniu oferty, zatwierdzona wersja,
    dokument z archiwum. Nic nie zostało zapisane."""
    return JSONResponse(status_code=409, content={"detail": exc.detail, "locked": True})


@app.exception_handler(IntegrityError)
async def integrity_error(_: Request, exc: IntegrityError):
    """Naruszenie unikalności (np. ta sama nazwa dostawcy w firmie) = 409 zamiast 500 (etap 4a).
    Sesja nie jest zatwierdzana (get_db ją zamyka), więc nic nie zostało zapisane."""
    msg = str(exc.orig)
    if "wyceny:" in msg:  # wyzwalacz niezmienności w bazie (druga warstwa, app/immutability.py)
        return JSONResponse(status_code=409, content={"detail": "Dane niezmienne (zatwierdzona wersja lub dokument "
                                                                "z archiwum) – zapis odrzucony przez bazę.",
                                                      "locked": True})
    if "UNIQUE" in msg or "unique" in msg or type(exc.orig).__name__ == "UniqueViolation":
        return JSONResponse(status_code=409, content={"detail": "Taka pozycja już istnieje (nazwa lub kod musi być "
                                                                "unikalny w firmie). Dane nie zostały zmienione."})
    log.warning("Naruszenie spójności danych: %s", msg)
    return JSONResponse(status_code=422, content={"detail": "Dane naruszają reguły spójności. Dane nie zostały "
                                                            "zmienione."})


@app.exception_handler(DataError)
@app.exception_handler(OverflowError)
async def data_error(_: Request, exc: Exception):
    """E7-06a (skan ZAP): tekst dłuższy niż kolumna, znak NUL, liczba poza zakresem bazy (np. identyfikator
    19 cyfr w adresie) = 422 zamiast 500. Nic nie zostało zapisane (transakcja wycofana)."""
    log.info("Dane odrzucone przez bazę: %s", type(getattr(exc, "orig", exc)).__name__)
    return JSONResponse(status_code=422, content={"detail": "Nieprawidłowe dane: zbyt długi tekst, niedozwolony znak "
                                                            "albo liczba poza zakresem. Dane nie zostały zmienione."})


@app.exception_handler(StaleDataError)
@app.exception_handler(ObjectDeletedError)
async def concurrent_change(_: Request, exc: Exception):
    """E7-06a (skan ZAP, równoległe żądania): rekord usunięty lub zmieniony przez inne żądanie między odczytem
    a zapisem = 409 zamiast 500. Transakcja wycofana."""
    log.info("Równoległa zmiana rekordu: %s", type(exc).__name__)
    return JSONResponse(status_code=409, content={"detail": "Rekord został w międzyczasie zmieniony lub usunięty – "
                                                            "odśwież widok. Dane nie zostały zmienione."})


@app.exception_handler(OperationalError)
async def operational_error(request: Request, exc: OperationalError):
    """Zakleszczenie / konflikt serializacji w PostgreSQL = 409 (można ponowić); inne błędy bazy – jak dotąd 500."""
    if type(getattr(exc, "orig", None)).__name__ in ("DeadlockDetected", "SerializationFailure", "LockNotAvailable"):
        log.warning("Konflikt równoległych transakcji: %s", type(exc.orig).__name__)
        return JSONResponse(status_code=409, content={"detail": "Konflikt z równoległą zmianą – spróbuj ponownie. "
                                                                "Dane nie zostały zmienione."})
    return await unhandled(request, exc)


@app.exception_handler(Exception)
async def unhandled(_: Request, exc: Exception):
    log.exception("Nieobsłużony błąd: %s", type(exc).__name__)
    capture(exc)
    return JSONResponse(status_code=500, content={"detail": "Błąd serwera – szczegóły w logach. Dane nie zostały "
                                                            "zmienione."})


@app.middleware("http")
async def employee_view(request: Request, call_next):
    """Rola employee: odpowiedź JSON tylko z polami z listy dozwolonych (permissions.EMPLOYEE_ROUTES)."""
    response = await call_next(request)
    spec = getattr(request.state, "employee_view", None)
    if spec is None or spec == "pass" or response.status_code >= 400:
        return response
    if not response.headers.get("content-type", "").startswith("application/json"):
        log.error("Odpowiedź dla roli employee nie jest JSON – zablokowana: %s", request.url.path)
        return JSONResponse(status_code=403, content={"detail": "Brak dostępu"})
    import json

    from .permissions import apply_view

    body = b"".join([chunk async for chunk in response.body_iterator])
    data = apply_view(spec, json.loads(body))
    headers = {k: v for k, v in response.headers.items() if k.lower() not in ("content-length", "content-type")}
    return JSONResponse(status_code=response.status_code, content=data, headers=headers)


install_limits(app, cfg)
install_security_headers(app)  # obejmuje też odpowiedzi 413/429 z limitów
install_request_logging(app)

from . import platform  # noqa: E402
from .routers import werkora_plan, werkora_plans, werkora_time  # noqa: E402

for r in (platform.router, auth.router, mfa.router, mfa.tenant_router, tenant_data.tenant_router, tenant_data.account_router, auth.session_router, auth.tenant_router, settings.router, materials.router, library.router, projects.router, offers.router, site_reports.router, werkora_time.router, werkora_plan.router, werkora_plans.router):
    app.include_router(r)


def _db_and_schema() -> tuple[bool, str, bool]:
    try:
        with engine.connect() as conn:
            conn.exec_driver_sql("SELECT 1")
        db_ok = True
    except Exception:  # noqa: BLE001
        db_ok = False
    schema = check_schema() if db_ok else "error"
    schema_ok = schema in ("current", "unmanaged") or (schema == "newer" and cfg.schema_allow_newer)
    return db_ok, schema, db_ok and schema_ok


@app.get("/api/health")
def health():
    """Dostępność aplikacji i bazy (bez szczegółów wersji – endpoint bez logowania)."""
    db_ok, schema, ok = _db_and_schema()
    return JSONResponse(status_code=200 if ok else 503, content={"ok": ok, "db": db_ok, "schema": schema})


@app.get("/api/ready")
def ready():
    """Gotowość do obsługi ruchu (E6-04a): baza, schemat i magazyn dokumentów. Używane przez Caddy i wdrożenie."""
    from .storage import get_storage

    db_ok, schema, ok = _db_and_schema()
    try:
        storage_ok = get_storage().ping()
    except Exception as e:  # noqa: BLE001
        log.error("Magazyn dokumentów niedostępny: %s", type(e).__name__)
        storage_ok = False
    ok = ok and storage_ok
    return JSONResponse(status_code=200 if ok else 503,
                        content={"ok": ok, "db": db_ok, "schema": schema, "storage": storage_ok})


# Serwowanie zbudowanego frontendu (produkcja: jeden proces)
def install_spa(app: FastAPI, dist: Path) -> None:
    app.mount("/assets", StaticFiles(directory=dist / "assets"), name="assets")
    root = dist.resolve()

    @app.get("/{path:path}", include_in_schema=False)
    def spa(path: str):
        if path == "api" or path.startswith("api/"):
            return JSONResponse(status_code=404, content={"detail": "Nie znaleziono"})
        # E7-01: ścieżka z adresu jest odkodowana (%2e%2e, %2f) – plik musi leżeć wewnątrz dist, inaczej
        # „/..%2f..%2fetc/passwd” czytałby dowolny plik serwera (błąd od wersji 0.1.0, znaleziony w etapie 7a).
        f = (root / path).resolve()
        if path and f.is_relative_to(root) and f.is_file():
            return FileResponse(f)
        return FileResponse(root / "index.html")


DIST = cfg.frontend_dist
if DIST.exists():
    install_spa(app, DIST)
