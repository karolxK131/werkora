#!/usr/bin/env bash
# Aktualizacja do nowej wersji: kopia → pobranie kodu → budowa → migracje → restart aplikacji.
set -euo pipefail
cd "$(dirname "$0")"
./backup.sh
git -C .. pull --ff-only
docker compose build app
docker compose run --rm app python -m app.migrate
docker compose up -d app
sleep 5
docker compose ps app
curl -fsS "https://$(grep '^DOMAIN=' .env | cut -d= -f2)/api/health" && echo " – działa"
