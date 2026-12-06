#!/usr/bin/env bash
# Kopia bazy (pg_dump, format custom) do BACKUP_DIR, usuwanie starszych niż BACKUP_KEEP_DAYS.
# Cron (codziennie 2:30):  30 2 * * * /srv/kadry/app/deploy/backup.sh >> /var/log/kadry-backup.log 2>&1
# Kopię poza serwerem robi rclone, jeśli ustawiono RCLONE_REMOTE w .env (np. "b2:kadry-kopie") – patrz WDROZENIE.md.
set -euo pipefail
cd "$(dirname "$0")"
set -a; . ./.env; set +a
dir="${BACKUP_DIR:-/srv/kadry/backups}"
file="kadry-$(date +%Y-%m-%d_%H%M%S).dump"
docker compose exec -T db pg_dump -U kadry -d kadry -Fc -f "/backups/$file"
chmod 600 "$dir/$file"
size=$(stat -c %s "$dir/$file")
[ "$size" -gt 1000 ] || { echo "BŁĄD: kopia $file ma tylko $size B"; exit 1; }
find "$dir" -name 'kadry-*.dump' -mtime +"${BACKUP_KEEP_DAYS:-30}" -delete
if [ -n "${RCLONE_REMOTE:-}" ]; then
  rclone copy "$dir/$file" "$RCLONE_REMOTE"
fi
echo "$(date -Is) kopia OK: $file ($size B)"
