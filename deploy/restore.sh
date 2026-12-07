#!/usr/bin/env bash
# Odtworzenie bazy produkcyjnej z wybranej kopii (awaria). ZASTĘPUJE obecne dane.
#   ./restore.sh /srv/kadry/backups/kadry-2026-12-06_023000.dump
set -euo pipefail
cd "$(dirname "$0")"
set -a; . ./.env; set +a
file="${1:?podaj plik kopii}"
read -r -p "To zastąpi bazę produkcyjną danymi z $(basename "$file"). Wpisz TAK: " ok
[ "$ok" = "TAK" ] || exit 1
docker compose stop app
docker compose exec -T db psql -U kadry -d postgres -v ON_ERROR_STOP=1 \
  -c "DROP DATABASE kadry WITH (FORCE)" -c "CREATE DATABASE kadry"
docker compose exec -T db pg_restore -U kadry -d kadry --no-owner "/backups/$(basename "$file")"
docker compose run --rm app python -m app.migrate
docker compose up -d app
echo "Odtworzono z $(basename "$file")"
