#!/bin/bash
# Start PostgreSQL z archiwizacją WAL do WAL-G. Bez skonfigurowanego magazynu kopii baza NIE startuje
# (cicha praca bez kopii byłaby gorsza niż brak startu) – chyba że świadomie WYCENY_ALLOW_NO_ARCHIVE=1 (dev).
set -euo pipefail
if [ -z "${WALG_S3_PREFIX:-}" ]; then
  if [ "${WYCENY_ALLOW_NO_ARCHIVE:-0}" = "1" ]; then
    echo "UWAGA: brak WALG_S3_PREFIX – archiwizacja WAL wyłączona (tylko środowisko developerskie)" >&2
    exec docker-entrypoint.sh postgres "$@"
  fi
  echo "BŁĄD: brak WALG_S3_PREFIX (magazyn kopii). Ustaw WALG_* / AWS_* w deploy/.env." >&2
  exit 1
fi
exec docker-entrypoint.sh postgres \
  -c wal_level=replica \
  -c archive_mode=on \
  -c "archive_command=wal-g wal-push %p" \
  -c "archive_timeout=${ARCHIVE_TIMEOUT:-60}" \
  -c "restore_command=wal-g wal-fetch %f %p" \
  "$@"
