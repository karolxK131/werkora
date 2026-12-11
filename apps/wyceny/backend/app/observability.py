"""Logi i monitoring błędów (etap 6a, E6-04a; decyzja D-09).

* ``LOG_FORMAT=json`` (domyślnie w produkcji): jeden wiersz JSON na zdarzenie, z identyfikatorem żądania.
  Dziennik żądań zawiera metodę, ścieżkę (bez parametrów zapytania – mogą zawierać nazwy klientów), status
  i czas. Nie zapisujemy treści żądań, nagłówków, haseł, tokenów ani adresów e-mail.
* ``SENTRY_DSN`` – gdy ustawione, błędy trafiają do Sentry (organizacja w regionie UE). Przed wysłaniem
  usuwamy dane osobowe: użytkownika (poza id), treść i parametry żądania, ciasteczka, nagłówki poza
  bezpiecznymi, zmienne lokalne, ślady (breadcrumbs) oraz treść błędów bazy (mogą zawierać wartości pól).
"""

from __future__ import annotations

import contextvars
import json
import logging
import re
import sys
import time
import uuid
from datetime import datetime, timezone

request_id: contextvars.ContextVar[str] = contextvars.ContextVar("request_id", default="-")
RID_RE = re.compile(r"^[A-Za-z0-9._-]{1,64}$")
SAFE_HEADERS = {"user-agent", "content-type", "accept", "x-request-id"}
DB_ERROR_MODULES = ("sqlalchemy", "psycopg", "sqlite3", "alembic")


class JsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        out = {"ts": datetime.fromtimestamp(record.created, timezone.utc).isoformat(timespec="milliseconds"),
               "level": record.levelname, "logger": record.name, "msg": record.getMessage(),
               "request_id": request_id.get()}
        for k in ("method", "path", "status", "ms"):
            if hasattr(record, k):
                out[k] = getattr(record, k)
        if record.exc_info:
            out["exc"] = self.formatException(record.exc_info)
        return json.dumps(out, ensure_ascii=False)


def configure_logging(fmt: str) -> None:
    handler = logging.StreamHandler(sys.stdout)
    if fmt == "json":
        handler.setFormatter(JsonFormatter())
    else:
        handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(name)s [%(request_id)s] %(message)s"))
        handler.addFilter(_RidFilter())
    root = logging.getLogger()
    root.handlers[:] = [handler]
    root.setLevel(logging.INFO)
    # dziennik żądań piszemy sami (bez parametrów zapytania) – dziennik uvicorna wyłączony
    logging.getLogger("uvicorn.access").disabled = True
    for name in ("uvicorn", "uvicorn.error"):  # komunikaty uvicorna w tym samym formacie
        lg = logging.getLogger(name)
        lg.handlers[:] = []
        lg.propagate = True


class _RidFilter(logging.Filter):
    def filter(self, record: logging.LogRecord) -> bool:
        record.request_id = request_id.get()
        return True


access_log = logging.getLogger("wyceny.access")


def install_request_logging(app) -> None:
    @app.middleware("http")
    async def _request_id(request, call_next):
        rid = request.headers.get("x-request-id", "")
        rid = rid if RID_RE.match(rid) else uuid.uuid4().hex
        token = request_id.set(rid)
        start = time.perf_counter()
        status = 500
        try:
            response = await call_next(request)
            status = response.status_code
            response.headers["X-Request-ID"] = rid
            return response
        finally:
            path = request.url.path
            if not path.startswith("/assets/"):
                level = logging.DEBUG if path in ("/api/health", "/api/ready") else logging.INFO
                access_log.log(level, "%s %s %s", request.method, path, status,
                               extra={"method": request.method, "path": path, "status": status,
                                      "ms": round((time.perf_counter() - start) * 1000, 1)})
            request_id.reset(token)


# ---------------- Sentry ----------------


def scrub_event(event: dict, _hint: dict | None = None) -> dict:
    """Usuwa dane osobowe i dane klientów ze zdarzenia przed wysłaniem do Sentry."""
    user = event.get("user") or {}
    event["user"] = {"id": user["id"]} if user.get("id") is not None else {}
    req = event.get("request")
    if isinstance(req, dict):
        headers = req.get("headers") or {}
        event["request"] = {
            "method": req.get("method"),
            "url": (req.get("url") or "").split("?", 1)[0],
            "headers": {k: v for k, v in headers.items() if k.lower() in SAFE_HEADERS},
        }
    event.pop("breadcrumbs", None)
    event.pop("extra", None)
    for exc in (event.get("exception") or {}).get("values") or []:
        if str(exc.get("module") or "").startswith(DB_ERROR_MODULES):
            exc["value"] = f"{exc.get('type', 'błąd bazy')} (treść usunięta – może zawierać dane)"
        for frame in (exc.get("stacktrace") or {}).get("frames") or []:
            frame.pop("vars", None)
    return event


_sentry_on = False


def init_sentry(dsn: str, environment: str, release: str) -> bool:
    global _sentry_on
    if not dsn:
        return False
    import sentry_sdk
    from sentry_sdk.integrations.logging import LoggingIntegration

    sentry_sdk.init(
        dsn=dsn, environment=environment, release=release,
        # sentry-sdk 3.x: domyślnie zbiera m.in. dane użytkownika, ciasteczka, treść żądań i zmienne lokalne –
        # wszystko to wyłączamy jawnie (pierwsza warstwa); scrub_event to druga warstwa
        data_collection={
            "user_info": False, "cookies": {"mode": "off"}, "http_bodies": [],
            "http_headers": {"request": {"mode": "allowlist", "terms": sorted(SAFE_HEADERS)}},
            "url_query_params": {"mode": "off"}, "database_query_data": False, "queues": False,
            "stack_frame_variables": False,
        },
        max_request_body_size="never", max_breadcrumbs=0, traces_sample_rate=0.0,
        # komunikaty logów mogą zawierać dane – do Sentry tylko wyjątki zgłaszane jawnie
        integrations=[LoggingIntegration(level=None, event_level=None)],
        before_send=scrub_event,
    )
    _sentry_on = True
    return True


def capture(exc: BaseException) -> None:
    if _sentry_on:
        import sentry_sdk

        sentry_sdk.capture_exception(exc)
