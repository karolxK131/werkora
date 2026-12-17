"""Nagłówki bezpieczeństwa HTTP (E7-03, ASVS 5.0 V3/V13).

Ustawiane w aplikacji, żeby działały także w instalacji Windows bez Caddy. Caddy (deploy/Caddyfile) dodaje
HSTS (tylko przy HTTPS) i powtarza te same nagłówki – wartości muszą być zgodne.

CSP: skrypty wyłącznie z własnego adresu (frontend z Vite nie ma skryptów inline). Style: ``'unsafe-inline'``
jest potrzebne, bo Mantine ustawia atrybuty ``style`` i wstrzykuje zmienne CSS – nie otwiera to wykonania kodu.
``blob:`` dla podglądu logo i pobierania plików (URL.createObjectURL).
"""
from __future__ import annotations

CSP = ("default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data: blob:; "
       "font-src 'self' data:; connect-src 'self'; object-src 'none'; base-uri 'self'; form-action 'self'; "
       "frame-ancestors 'none'")

HEADERS = {
    "Content-Security-Policy": CSP,
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "strict-origin-when-cross-origin",
    "X-Frame-Options": "DENY",
    "Permissions-Policy": "camera=(), microphone=(), geolocation=(), payment=(), usb=()",
    "Cross-Origin-Opener-Policy": "same-origin",
    "Cross-Origin-Resource-Policy": "same-origin",
}

# Odpowiedzi API z danymi nie mogą trafić do pamięci podręcznej przeglądarki ani pośredników (ASVS 14.3).
NO_STORE = "no-store"


def install_security_headers(app) -> None:
    @app.middleware("http")
    async def security_headers(request, call_next):
        response = await call_next(request)
        for k, v in HEADERS.items():
            response.headers.setdefault(k, v)
        if request.url.path.startswith("/api/"):
            response.headers.setdefault("Cache-Control", NO_STORE)
        return response


# --- E7-02: limity żądań i rozmiaru (decyzja J-6) -------------------------------------------------------
import hashlib  # noqa: E402
import re  # noqa: E402
import threading  # noqa: E402
import time  # noqa: E402

from starlette.responses import JSONResponse  # noqa: E402

# Ciężkie operacje (PDF, XLSX, import, eksport, kopia firmy) – osobny, niższy limit.
HEAVY = re.compile(r"^/api/(projects/\d+/offers$|offers/\d+/pdf$|projects/\d+/export/|materials/import$|"
                   r"materials/export/|admin/backup$|clients/\d+/export$|tenant/export$)")
EXEMPT = ("/api/health", "/api/ready")


class RateLimiter:
    """Okno stałe 60 s w pamięci procesu (J-6: jeden serwer w pilotażu; przy kilku procesach uvicorn każdy
    liczy osobno, więc faktyczny limit to N × wartość – nadal chroni przed nadużyciem). Redis przy skalowaniu."""

    def __init__(self, window: int = 60):
        self.window = window
        self._hits: dict[str, tuple[int, int]] = {}
        self._lock = threading.Lock()

    def hit(self, key: str, limit: int, now: float | None = None) -> int | None:
        """Zwraca None, gdy dozwolone, albo liczbę sekund do końca okna."""
        if limit <= 0:
            return None
        now = time.time() if now is None else now
        slot = int(now // self.window)
        with self._lock:
            if len(self._hits) > 50000:  # sprzątanie starych okien
                self._hits = {k: v for k, v in self._hits.items() if v[0] == slot}
            s, n = self._hits.get(key, (slot, 0))
            if s != slot:
                s, n = slot, 0
            n += 1
            self._hits[key] = (s, n)
        if n > limit:
            return max(1, int((slot + 1) * self.window - now))
        return None

    def reset(self) -> None:
        with self._lock:
            self._hits.clear()


limiter = RateLimiter()


def _identity(request) -> tuple[str, bool]:
    """Klucz limitu: sesja (cookie lub Bearer) – skrót, nie sam token; bez sesji – adres IP."""
    # w produkcji cookie ma prefiks __Host- (auth.cookie_names) – bez tego zalogowani liczeni byli po IP z limitem anonimowym
    token = (request.cookies.get("__Host-wyceny_session") or request.cookies.get("wyceny_session")
             or request.headers.get("authorization", ""))
    if token:
        return "s:" + hashlib.sha256(token.encode()).hexdigest()[:32], True
    ip = request.client.host if request.client else "?"
    return "ip:" + ip, False


_cfg = None  # ustawienia (app.config.settings); podmieniane w testach


def install_limits(app, cfg) -> None:
    global _cfg
    _cfg = cfg

    @app.middleware("http")
    async def limits(request, call_next):
        cfg = _cfg
        max_body = cfg.max_request_mb * 1024 * 1024
        path = request.url.path
        if not path.startswith("/api/") or path in EXEMPT:
            return await call_next(request)
        length = request.headers.get("content-length")
        if length and length.isdigit() and int(length) > max_body:
            return JSONResponse(status_code=413, content={"detail": f"Żądanie jest za duże (limit "
                                                                   f"{cfg.max_request_mb} MB)."})
        from .request_context import reset_meta, set_meta

        token = set_meta(request.client.host if request.client else "", request.headers.get("user-agent", ""))
        try:
            return await _limited(request, call_next, cfg, path)
        finally:
            reset_meta(token)

    async def _limited(request, call_next, cfg, path):
        key, authed = _identity(request)
        checks = [(key, cfg.rate_limit_user if authed else cfg.rate_limit_anon)]
        if HEAVY.match(path):
            checks.append((key + ":heavy", cfg.rate_limit_heavy))
        for k, lim in checks:
            wait = limiter.hit(k, lim)
            if wait is not None:
                return JSONResponse(status_code=429, headers={"Retry-After": str(wait)},
                                    content={"detail": "Za dużo żądań – spróbuj ponownie za chwilę."})
        return await call_next(request)
