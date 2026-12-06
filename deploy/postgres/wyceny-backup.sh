#!/bin/bash
# Kopie pełne WAL-G (etap 6a, E6-03a). Uruchamiany w osobnym kontenerze z wolumenem danych bazy.
#   wyceny-backup.sh loop   – kopia od razu (gdy brak), potem codziennie o BACKUP_HOUR_UTC; retencja BACKUP_RETAIN_FULL
#   wyceny-backup.sh now    – jedna kopia teraz (np. przed migracją)
#   wyceny-backup.sh list   – lista kopii
# Po udanej kopii zapisuje czas do /ops/last-base-backup (czyta go strażnik kopii w aplikacji).
set -uo pipefail
: "${PGDATA:?}" "${WALG_S3_PREFIX:?brak WALG_S3_PREFIX}"
HOUR="${BACKUP_HOUR_UTC:-1}"
RETAIN="${BACKUP_RETAIN_FULL:-14}"

log() { echo "$(date -u +%FT%TZ) wyceny-backup: $*"; }

backup_now() {
  log "kopia pełna – start"
  if ! wal-g backup-push "$PGDATA"; then log "BŁĄD: kopia pełna nie powiodła się"; return 1; fi
  date -u +%FT%TZ > /ops/last-base-backup
  log "kopia pełna – OK"
  # Usuwanie starszych kopii: przy blokadzie obiektów (object lock) dłuższej niż retencja magazyn odmówi –
  # to oczekiwane (kopia zostaje do końca blokady); błąd jest logowany, nie przerywa pracy.
  wal-g delete retain FULL "$RETAIN" --confirm || log "UWAGA: nie usunięto starszych kopii (blokada lub błąd)"
}

case "${1:-loop}" in
  now) backup_now ;;
  list) wal-g backup-list ;;
  loop)
    until pg_isready -q; do sleep 2; done
    if [ "$(wal-g backup-list 2>/dev/null | tail -n +2 | wc -l)" -eq 0 ]; then backup_now || true; fi
    while true; do
      now=$(date -u +%s)
      next=$(date -u -d "today ${HOUR}:00" +%s)
      [ "$next" -le "$now" ] && next=$(date -u -d "tomorrow ${HOUR}:00" +%s)
      sleep $((next - now))
      backup_now || true
    done ;;
  *) echo "użycie: $0 loop|now|list" >&2; exit 2 ;;
esac
