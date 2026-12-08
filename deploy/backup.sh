#!/usr/bin/env bash
# Kopia bazy (pg_dump, format custom) i plików (tar.gz woluminu files) do BACKUP_DIR,
# usuwanie starszych niż BACKUP_KEEP_DAYS.
# Cron (codziennie 2:30):  30 2 * * * /srv/kadry/app/deploy/backup.sh >> /var/log/kadry-backup.log 2>&1
# Kopię poza serwerem robi rclone, jeśli ustawiono RCLONE_REMOTE w .env (np. "b2:kadry-kopie") – patrz WDROZENIE.md.
set -euo pipefail
cd "$(dirname "$0")"
set -a; . ./.env; set +a
dir="${BACKUP_DIR:-/srv/kadry/backups}"
stamp="$(date +%Y-%m-%d_%H%M%S)"
file="kadry-$stamp.dump"
files="kadry-files-$stamp.tar.gz"
docker compose exec -T db pg_dump -U kadry -d kadry -Fc -f "/backups/$file"
chmod 600 "$dir/$file"
size=$(stat -c %s "$dir/$file")
[ "$size" -gt 1000 ] || { echo "BŁĄD: kopia $file ma tylko $size B"; exit 1; }
# pliki: dokumenty pracowników i załączniki zadań (spójne z bazą z tej samej chwili, z dokładnością do minut)
docker compose exec -T app tar -C /data -czf - files > "$dir/$files"
chmod 600 "$dir/$files"
tar -tzf "$dir/$files" > /dev/null || { echo "BŁĄD: archiwum plików $files jest uszkodzone"; exit 1; }
find "$dir" \( -name 'kadry-*.dump' -o -name 'kadry-files-*.tar.gz' \) -mtime +"${BACKUP_KEEP_DAYS:-30}" -delete
if [ -n "${RCLONE_REMOTE:-}" ]; then
  rclone copy "$dir/$file" "$RCLONE_REMOTE"
  rclone copy "$dir/$files" "$RCLONE_REMOTE"
fi
echo "$(date -Is) kopia OK: $file ($size B), $files ($(stat -c %s "$dir/$files") B)"
