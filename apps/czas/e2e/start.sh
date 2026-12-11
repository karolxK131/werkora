#!/usr/bin/env bash
# Serwer do testów E2E: czysta baza z danymi testowymi i aplikacja na porcie E2E_PORT (frontend z frontend/dist).
set -euo pipefail
cd "$(dirname "$0")/../backend"
export DATABASE_URL="${E2E_DATABASE_URL:-postgresql+psycopg://kadry@localhost:5432/kadry_e2e}"
export SECRET_KEY="e2e-only-secret-key-0123456789abcdef"
export KADRY_NO_DOTENV=1 APP_ENV=test NBP_FETCH=0
export FILES_DIR="${FILES_DIR:-$(mktemp -d)}"
export FRONTEND_DIST="$(cd ../frontend && pwd)/dist"
python ../e2e/seed.py
exec uvicorn app.main:app --port "${E2E_PORT:-8020}"
