import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy.exc import IntegrityError

from .core.config import settings as cfg
from .core.db import engine
from .core.validation import messages
from .costs.router import router as costs_router
from .currency.router import router as currency_router
from .dashboard.router import router as dashboard_router
from .documents.router import router as documents_router
from .employees.router import router as employees_router
from .identity.router import router as identity_router
from .leave.router import me as my_leave_router
from .leave.router import router as leave_router
from .org.router import router as org_router
from .pay.router import router as pay_router
from .projects.router import me as my_projects_router
from .projects.router import router as projects_router
from .projects.tasks_router import router as tasks_router
from .worktime.periods_router import router as periods_router
from .worktime.router import me as my_timesheets_router
from .worktime.router import router as timesheets_router

log = logging.getLogger("kadry")
VERSION = "0.1.0"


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
    if cfg.schema_check != "off" and check_schema() in ("outdated", "error"):
        msg = "Schemat bazy nie odpowiada wersji programu. Uruchom: python -m app.migrate"
        if cfg.schema_check == "strict":
            raise RuntimeError(msg)
        log.warning(msg)
    yield


app = FastAPI(title="Kadry i czas pracy – API", version=VERSION, lifespan=lifespan,
              docs_url="/api/docs" if cfg.app_env == "development" else None, redoc_url=None,
              openapi_url="/api/openapi.json" if cfg.app_env != "production" else None)

app.add_middleware(CORSMiddleware, allow_origins=list(cfg.cors_origins), allow_credentials=True,
                   allow_methods=["*"], allow_headers=["*"], expose_headers=["Content-Disposition", "X-Total-Count"])


# Interfejs nie ma skryptów inline ani zasobów z zewnątrz. Mantine wstawia style inline – stąd 'unsafe-inline'
# tylko dla styli.
CSP = ("default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data: blob:; "
       "font-src 'self' data:; connect-src 'self'; frame-ancestors 'none'; base-uri 'self'; form-action 'self'; "
       "object-src 'none'")


@app.middleware("http")
async def security_headers(request: Request, call_next):
    response = await call_next(request)
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("Referrer-Policy", "same-origin")
    response.headers.setdefault("X-Frame-Options", "DENY")
    response.headers.setdefault("Permissions-Policy", "camera=(), microphone=(), geolocation=(), payment=()")
    response.headers.setdefault("Cross-Origin-Opener-Policy", "same-origin")
    if not request.url.path.startswith("/api/docs"):   # Swagger (tylko development) ładuje skrypty z CDN
        response.headers.setdefault("Content-Security-Policy", CSP)
    if cfg.is_production:
        response.headers.setdefault("Strict-Transport-Security", "max-age=31536000; includeSubDomains")
    return response


@app.exception_handler(RequestValidationError)
async def validation_error(_: Request, exc: RequestValidationError):
    """422 z czytelnym komunikatem po polsku (szczegóły pól zostają w `errors`)."""
    errors = [{"loc": list(e.get("loc", ())), "type": e.get("type"), "msg": e.get("msg")}
              for e in exc.errors()]
    return JSONResponse(status_code=422, content={"detail": messages(exc.errors()), "errors": errors})


@app.exception_handler(IntegrityError)
async def integrity_error(_: Request, exc: IntegrityError):
    """Naruszenie unikalności = 409 zamiast 500; transakcja nie jest zatwierdzana."""
    if type(exc.orig).__name__ == "UniqueViolation":
        return JSONResponse(status_code=409,
                            content={"detail": "Taka pozycja już istnieje. Dane nie zostały zmienione."})
    log.warning("Naruszenie spójności danych: %s", exc.orig)
    return JSONResponse(status_code=422, content={"detail": "Dane naruszają reguły spójności. Dane nie zostały "
                                                            "zmienione."})


@app.exception_handler(Exception)
async def unhandled(_: Request, exc: Exception):
    log.exception("Nieobsłużony błąd: %s", exc)
    return JSONResponse(status_code=500, content={"detail": "Błąd serwera – szczegóły w logach."})


for r in (identity_router, org_router, currency_router, employees_router, pay_router,
          my_timesheets_router, timesheets_router, my_leave_router, leave_router,
          my_projects_router, projects_router, periods_router, costs_router, tasks_router,
          dashboard_router, documents_router):
    app.include_router(r)


@app.get("/api/health")
def health():
    """Dostępność aplikacji i bazy (bez danych i wersji – endpoint publiczny)."""
    try:
        with engine.connect() as conn:
            conn.exec_driver_sql("SELECT 1")
        db_ok = True
    except Exception:  # noqa: BLE001
        db_ok = False
    schema = check_schema() if db_ok else "error"
    ok = db_ok and schema in ("current", "unmanaged")
    return JSONResponse(status_code=200 if ok else 503, content={"ok": ok, "db": db_ok, "schema": schema})


# Zbudowany frontend (produkcja: jeden proces serwuje API i interfejs).
DIST = cfg.frontend_dist
if (DIST / "index.html").exists():
    app.mount("/assets", StaticFiles(directory=DIST / "assets"), name="assets")

    @app.get("/{path:path}", include_in_schema=False)
    def spa(path: str):
        if path.startswith("api/"):
            return JSONResponse(status_code=404, content={"detail": "Nie znaleziono"})
        f = (DIST / path).resolve()
        if path and f.is_file() and DIST.resolve() in f.parents:
            return FileResponse(f)
        return FileResponse(DIST / "index.html")
