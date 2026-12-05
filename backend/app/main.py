import logging
import os
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from .routers import auth, library, materials, offers, projects, settings

log = logging.getLogger("wyceny")

app = FastAPI(title="Wyceny Elektryczne API", version="0.1.0",
              description="System wycen i ofertowania prac elektrycznych. Dokumentacja silnika: docs/SILNIK.md")

origins = [o for o in os.environ.get("CORS_ORIGINS", "http://localhost:5173").split(",") if o]
app.add_middleware(CORSMiddleware, allow_origins=origins, allow_credentials=True, allow_methods=["*"],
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


for r in (auth.router, settings.router, materials.router, library.router, projects.router, offers.router):
    app.include_router(r)


@app.get("/api/health")
def health():
    return {"ok": True}


# Serwowanie zbudowanego frontendu (produkcja: jeden proces)
DIST = Path(os.environ.get("FRONTEND_DIST", Path(__file__).resolve().parents[2] / "frontend" / "dist"))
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
