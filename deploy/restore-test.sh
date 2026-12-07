#!/usr/bin/env bash
# Próba odtworzenia: najnowsza kopia → tymczasowa baza kadry_restore_test → kontrola liczby rekordów → usunięcie.
# Uruchamiaj co miesiąc (cron) i po każdej zmianie sposobu kopii. Nie dotyka bazy produkcyjnej.
#   0 4 1 * * /srv/kadry/app/deploy/restore-test.sh >> /var/log/kadry-backup.log 2>&1
set -euo pipefail
cd "$(dirname "$0")"
set -a; . ./.env; set +a
dir="${BACKUP_DIR:-/srv/kadry/backups}"
latest=$(ls -1t "$dir"/kadry-*.dump | head -1)
name=$(basename "$latest")
psql() { docker compose exec -T db psql -U kadry -v ON_ERROR_STOP=1 "$@"; }
psql -d postgres -c "DROP DATABASE IF EXISTS kadry_restore_test" -c "CREATE DATABASE kadry_restore_test"
docker compose exec -T db pg_restore -U kadry -d kadry_restore_test --no-owner "/backups/$name"
q="SELECT (SELECT count(*) FROM users) || ' kont, ' || (SELECT count(*) FROM employees) || ' pracowników, ' ||
          (SELECT count(*) FROM timesheets) || ' kart, wersja ' || (SELECT version_num FROM alembic_version)"
restored=$(psql -d kadry_restore_test -Atc "$q")
live=$(psql -d kadry -Atc "$q")
psql -d postgres -c "DROP DATABASE kadry_restore_test"
echo "$(date -Is) odtworzenie OK z $name: $restored (produkcja teraz: $live)"
