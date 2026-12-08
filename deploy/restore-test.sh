#!/usr/bin/env bash
# Próba odtworzenia: najnowsza kopia → tymczasowa baza kadry_restore_test → kontrola liczby rekordów → usunięcie.
# Archiwum plików z tej samej kopii: liczba plików musi się zgadzać z tabelą stored_files.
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
archive="$dir/$(basename "$name" .dump | sed 's/^kadry-/kadry-files-/').tar.gz"
in_db=$(psql -d kadry_restore_test -Atc "SELECT count(*) FROM stored_files")
in_tar=0
[ -f "$archive" ] && in_tar=$(tar -tzf "$archive" | grep -v '/$' | grep -vc '\.part$' || true)
if [ "$in_tar" -lt "$in_db" ]; then
  psql -d postgres -c "DROP DATABASE kadry_restore_test"
  echo "$(date -Is) BŁĄD: w archiwum plików $in_tar, w bazie $in_db"; exit 1
fi
restored="$restored, plików $in_tar"
live=$(psql -d kadry -Atc "$q")
psql -d postgres -c "DROP DATABASE kadry_restore_test"
echo "$(date -Is) odtworzenie OK z $name: $restored (produkcja teraz: $live)"
