#!/usr/bin/env bash
# Wdrożenie nowej wersji z automatycznym wycofaniem (etap 6a, E6-05a). Uruchamiane na serwerze w katalogu deploy/.
#
#   ./deploy.sh <wersja aplikacji> [<wersja obrazu bazy>]
#
# Kroki: pobranie obrazu → sprawdzenie migracji → (gdy są) kopia pełna bazy i migracje → nowa wersja →
# test gotowości i test dymny → przy błędzie powrót do poprzedniej wersji. Migracje są wyłącznie rozszerzające
# (DEPLOYMENT_GUIDE §1), więc poprzednia wersja może pracować na nowszym schemacie (SCHEMA_ALLOW_NEWER=1);
# gdy migracja uszkodziła dane – odtworzenie do punktu sprzed migracji (czas wypisany niżej).
set -euo pipefail
cd "$(dirname "$0")"

NEW="${1:?użycie: ./deploy.sh <wersja aplikacji> [<wersja obrazu bazy>]}"
ENV_FILE="${ENV_FILE:-.env}"
COMPOSE=(docker compose --env-file "$ENV_FILE" -f compose.prod.yml)
# dodatkowe pliki compose (np. ci/compose.ci.yml z magazynem S3 do testów): COMPOSE_EXTRA="ci/compose.ci.yml"
for f in ${COMPOSE_EXTRA:-}; do COMPOSE+=(-f "$f"); done
READY_TIMEOUT="${READY_TIMEOUT:-120}"

log() { echo "$(date -u +%FT%TZ) deploy: $*"; }
die() { log "BŁĄD: $*"; exit 1; }
getenv() { grep -E "^$1=" "$ENV_FILE" | tail -n1 | cut -d= -f2-; }
setenv() {  # zmiana jednej zmiennej w .env (atomowo, z zachowaniem uprawnień)
  local tmp; tmp="$(mktemp "$ENV_FILE.XXXX")"
  if grep -qE "^$1=" "$ENV_FILE"; then sed "s|^$1=.*|$1=$2|" "$ENV_FILE" > "$tmp"; else cat "$ENV_FILE" > "$tmp"; echo "$1=$2" >> "$tmp"; fi
  chmod --reference="$ENV_FILE" "$tmp" 2>/dev/null || chmod 600 "$tmp"
  mv "$tmp" "$ENV_FILE"
}

[ -f "$ENV_FILE" ] || die "brak $ENV_FILE (wzór: env.example)"
[[ "$NEW" =~ ^[A-Za-z0-9._-]+$ ]] || die "niedozwolona nazwa wersji: $NEW"
[ -n "$(getenv WALG_S3_PREFIX)" ] || [ "$(getenv WYCENY_ALLOW_NO_ARCHIVE)" = "1" ] || die "brak WALG_S3_PREFIX – bez kopii bazy nie wdrażamy"
OLD="$(getenv WYCENY_VERSION)"
[ -n "${2:-}" ] && setenv WYCENY_DB_VERSION "$2"

ready() {  # gotowość aplikacji: baza, schemat, magazyn (z wnętrza kontenera – bez zależności od DNS/HTTPS)
  local deadline=$((SECONDS + READY_TIMEOUT))
  while [ $SECONDS -lt $deadline ]; do
    if "${COMPOSE[@]}" exec -T app python -c "import urllib.request,sys; sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:8000/api/ready', timeout=4).status == 200 else 1)" >/dev/null 2>&1; then
      return 0
    fi
    sleep 3
  done
  return 1
}

services_up() {  # usługi pracują (nie restartują się w pętli)
  sleep 5
  local running; running="$("${COMPOSE[@]}" ps --status running --services)"
  for s in app ops caddy db pgbackup; do
    grep -qx "$s" <<<"$running" || { log "usługa $s nie pracuje"; return 1; }
  done
  [ -z "$("${COMPOSE[@]}" ps --status restarting -q)" ] || { log "usługi restartują się"; return 1; }
}

smoke() {  # strona główna i API odpowiadają
  "${COMPOSE[@]}" exec -T app python - <<'PY'
import json, sys, urllib.request
html = urllib.request.urlopen("http://127.0.0.1:8000/", timeout=5).read()
assert b"<div id=\"root\">" in html or b"id=\"root\"" in html, "brak strony aplikacji"
r = json.load(urllib.request.urlopen("http://127.0.0.1:8000/api/ready", timeout=5))
assert r["ok"] is True, r
PY
}

log "wersja obecna: ${OLD:-brak}, nowa: $NEW"
if [ "${DEPLOY_SKIP_PULL:-0}" != 1 ]; then  # 1 tylko w CI/teście, gdy obrazy zbudowano lokalnie
  WYCENY_VERSION="$NEW" "${COMPOSE[@]}" pull -q app || die "nie można pobrać obrazu wersji $NEW (nic nie zmieniono)"
fi
docker image inspect "$(getenv WYCENY_IMAGE):$NEW" >/dev/null 2>&1 || die "brak obrazu $(getenv WYCENY_IMAGE):$NEW (nic nie zmieniono)"
"${COMPOSE[@]}" up -d db pgbackup

MIGRATED=0
set +e
WYCENY_VERSION="$NEW" "${COMPOSE[@]}" run --rm -T migrate python -m app.migrate --check
rc=$?
set -e
if [ "$rc" = 3 ]; then
  BEFORE="$(date -u '+%F %T+00')"
  log "są migracje – najpierw kopia pełna bazy (punkt odtworzenia: $BEFORE)"
  "${COMPOSE[@]}" exec -T pgbackup wyceny-backup.sh now || die "kopia pełna nie powiodła się – migracji nie wykonano"
  WYCENY_VERSION="$NEW" "${COMPOSE[@]}" run --rm -T migrate || die "migracja nie powiodła się – aplikacja nadal w wersji ${OLD:-brak}; dane: odtwórz do $BEFORE, jeśli trzeba"
  MIGRATED=1
elif [ "$rc" != 0 ]; then
  die "sprawdzenie migracji nie powiodło się (kod $rc) – nic nie zmieniono"
else
  # rola aplikacji i RLS uzgadniane przy każdym wdrożeniu (bez migracji szybkie)
  WYCENY_VERSION="$NEW" "${COMPOSE[@]}" run --rm -T migrate >/dev/null
fi

setenv WYCENY_VERSION "$NEW"
setenv SCHEMA_ALLOW_NEWER 0
"${COMPOSE[@]}" up -d --remove-orphans app ops caddy
if ready && smoke && services_up; then
  log "OK: działa wersja $NEW"
  exit 0
fi

log "nowa wersja nie przeszła testu – wycofanie do ${OLD:-brak}"
"${COMPOSE[@]}" logs --tail 50 app || true
[ -n "$OLD" ] || die "brak poprzedniej wersji do wycofania"
setenv WYCENY_VERSION "$OLD"
[ "$MIGRATED" = 1 ] && setenv SCHEMA_ALLOW_NEWER 1
"${COMPOSE[@]}" up -d app ops
if ready; then
  log "wycofano: działa poprzednia wersja $OLD${MIGRATED:+ }$([ "$MIGRATED" = 1 ] && echo "(na nowszym schemacie – SCHEMA_ALLOW_NEWER=1; punkt odtworzenia sprzed migracji: $BEFORE)")"
else
  log "BŁĄD: poprzednia wersja też nie działa – sprawdź logi; odtworzenie bazy: BACKUP_AND_RECOVERY.md"
fi
exit 1
