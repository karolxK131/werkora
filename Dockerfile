# Obraz aplikacji (etap 6a, E6-01): frontend zbudowany w obrazie, backend jako użytkownik bez uprawnień root.
# Konfiguracja wyłącznie przez zmienne środowiskowe (bez backend/.env w obrazie). Migracje to osobny krok:
#   docker compose run --rm migrate
# syntax=docker/dockerfile:1

FROM node:22-alpine AS frontend
WORKDIR /src/frontend
COPY frontend/package.json frontend/package-lock.json ./
RUN --mount=type=secret,id=extra_ca,required=false \
    if [ -s /run/secrets/extra_ca ]; then export NODE_EXTRA_CA_CERTS=/run/secrets/extra_ca; fi; \
    npm ci --no-audit --no-fund
COPY frontend/ ./
RUN npm run build

FROM python:3.12-slim AS runtime
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    APP_ENV=production \
    WYCENY_NO_DOTENV=1 \
    FRONTEND_DIST=/app/frontend/dist \
    DOCUMENTS_DIR=/data/documents \
    BACKUP_DIR=/data/backups
WORKDIR /app/backend
COPY backend/requirements.txt ./
# extra_ca: opcjonalny certyfikat proxy firmowego/środowiska budowania (docker build --secret id=extra_ca,src=...);
# w CI i na serwerze nieużywany, do obrazu nie trafia
RUN --mount=type=secret,id=extra_ca,required=false \
    if [ -s /run/secrets/extra_ca ]; then export PIP_CERT=/run/secrets/extra_ca; fi; \
    pip install -r requirements.txt
COPY backend/app ./app
COPY backend/migrations ./migrations
COPY backend/alembic.ini ./
COPY --from=frontend /src/frontend/dist /app/frontend/dist
RUN useradd --system --uid 10001 --home-dir /nonexistent --shell /usr/sbin/nologin wyceny \
 && mkdir -p /data/documents /data/backups && chown -R wyceny /data
USER 10001
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --retries=3 \
  CMD python -c "import urllib.request,sys; sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:8000/api/health', timeout=4).status == 200 else 1)"
# Za Caddy w sieci kontenerów: adres klienta z X-Forwarded-For (limit prób logowania liczy po adresie IP).
# Port aplikacji nie jest publikowany na zewnątrz – nagłówki może ustawić tylko Caddy.
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--workers", "2", \
     "--proxy-headers", "--forwarded-allow-ips", "*", "--no-access-log"]
