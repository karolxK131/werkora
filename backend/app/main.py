import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from .config import settings as cfg
from .db import engine
from .routers import auth, library, materials, offers, projects, settings

log = logging.getLogger("wyceny")

def check_schema() -> str:
    """Zgodność schematu bazy z kodem. Aplikacja nie migruje – robi to `python -m app.migrate`."""
    from .migrate import status

    try:
        st = status()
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
        if state in ("outdated", "error"):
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


app = FastAPI(title="Wyceny Elektryczne API", version="0.3.0", lifespan=lifespan,
              description="System wycen i ofertowania prac elektrycznych. Dokumentacja silnika: docs/SILNIK.md")

app.add_middleware(CORSMiddleware, allow_origins=list(cfg.cors_origins), allow_credentials=True,
                   allow_methods=["*"],
                   allow_headers=["*"], expose_headers=["X-Offer-Id", "Content-Disposition"])


@app.exception_handler(ValueError)
async def value_error(_: Request, exc: ValueError):
    # Błędy walidacji z silnika (np. niepoprawna podstawa narzutu) jako czytelny komunikat
    return JSONResponse(status_code=422, content={"detail": str(exc)})


@app.exception_handler(Exception)
async def unhandled(_: Request, exc: Exception):
    log.exception("Nieobsłużony błąd: %s", exc)
    return JSONResponse(status_code=500, content={"detail": "Błąd serwera – szczegóły w logach. Dane nie zostały "
                                                            "zmienione."})


for r in (auth.router, auth.session_router, settings.router, materials.router, library.router, projects.router, offers.router):
    app.include_router(r)


@app.get("/api/health")
def health():
    """Dostępność aplikacji i bazy (bez szczegółów wersji – endpoint bez logowania)."""
    try:
        with engine.connect() as conn:
            conn.exec_driver_sql("SELECT 1")
        db_ok = True
    except Exception:  # noqa: BLE001
        db_ok = False
    schema = check_schema() if db_ok else "error"
    ok = db_ok and schema in ("current", "unmanaged")
    return JSONResponse(status_code=200 if ok else 503, content={"ok": ok, "db": db_ok, "schema": schema})


# Serwowanie zbudowanego frontendu (produkcja: jeden proces)
DIST = cfg.frontend_dist
if DIST.exists():
    app.mount("/assets", StaticFiles(directory=DIST / "assets"), name="assets")

    @app.get("/{path:path}", include_in_schema=False)
    def spa(path: str):
        if path.startswith("api/"):
            return JSONResponse(status_code=404, content={"detail": "Nie znaleziono"})
        f = DIST / path
        if path and f.is_file():
            return FileResponse(f)
        return FileResponse(DIST / "index.html")
