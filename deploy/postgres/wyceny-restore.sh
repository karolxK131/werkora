#!/bin/bash
# Odtworzenie bazy z kopii WAL-G na PUSTY wolumen (etap 6a, E6-03a). Baza musi być zatrzymana.
#   TARGET_TIME='2026-12-06 01:23:45+01' wyceny-restore.sh   – do punktu w czasie (PITR)
#   wyceny-restore.sh                                         – do ostatniego zarchiwizowanego WAL
# BACKUP_NAME (domyślnie LATEST) – kopia pełna, od której zaczynamy; musi być starsza niż TARGET_TIME.
# Po starcie bazy PostgreSQL odtwarza WAL do celu i sam przechodzi w tryb normalny (promote).
set -euo pipefail
: "${PGDATA:?}" "${WALG_S3_PREFIX:?brak WALG_S3_PREFIX}"
if [ -s "$PGDATA/PG_VERSION" ]; then
  echo "BŁĄD: $PGDATA zawiera bazę – odtwarzamy tylko na pusty wolumen (nic nie zostało zmienione)." >&2
  exit 2
fi
TARGET="${TARGET_TIME:-}"
if [ -n "$TARGET" ] && ! [[ "$TARGET" =~ ^[0-9]{4}-[0-9]{2}-[0-9]{2}[\ T][0-9]{2}:[0-9]{2}(:[0-9]{2}(\.[0-9]+)?)?([+-][0-9]{2}(:?[0-9]{2})?|Z|\ UTC)$ ]]; then
  echo "BŁĄD: TARGET_TIME w formacie 'RRRR-MM-DD GG:MM:SS+01' (ze strefą czasową)." >&2
  exit 2
fi
mkdir -p "$PGDATA" && chmod 700 "$PGDATA"
echo "$(date -u +%FT%TZ) pobieranie kopii pełnej ${BACKUP_NAME:-LATEST}…"
wal-g backup-fetch "$PGDATA" "${BACKUP_NAME:-LATEST}"
touch "$PGDATA/recovery.signal"
{
  echo "# wyceny-restore $(date -u +%FT%TZ) – usuń po odtworzeniu (ALTER SYSTEM RESET …)"
  [ -n "$TARGET" ] && echo "recovery_target_time = '$TARGET'"
  echo "recovery_target_action = 'promote'"
} >> "$PGDATA/postgresql.auto.conf"
echo "$(date -u +%FT%TZ) kopia pobrana; uruchom bazę – odtworzy WAL ${TARGET:+do $TARGET} i przejdzie w tryb normalny."
