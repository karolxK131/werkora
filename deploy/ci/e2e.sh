#!/usr/bin/env bash
# Test wdrożenia i ćwiczenie odtworzenia (etap 6a, E6-01/E6-03a/E6-05a). Uruchamiany w CI i lokalnie z deploy/:
#   ci/e2e.sh            (obrazy wyceny:ci i wyceny-db:ci zbudowane wcześniej)
# 1. pierwsze wdrożenie na pustym serwerze (deploy.sh), konto właściciela, test dymny przez Caddy;
# 2. PITR: dane przed punktem T i po nim → „awaria” (skasowany wolumen bazy) → odtworzenie do T →
#    dane sprzed T są (te same sumy i SHA-256 oferty), danych po T nie ma; pomiar czasu odtworzenia;
# 3. wdrożenie kolejnej wersji i wersji wadliwej – automatyczne wycofanie.
set -euo pipefail
cd "$(dirname "$0")/.."
export ENV_FILE=.env.ci COMPOSE_EXTRA=ci/compose.ci.yml DEPLOY_SKIP_PULL=1
cp ci/env.ci "$ENV_FILE"
C=(docker compose --env-file "$ENV_FILE" -f compose.prod.yml -f ci/compose.ci.yml)
BASE="http://localhost:8080"
REPORT="${E2E_REPORT:-/tmp/wyceny-e2e-report.txt}"
: > "$REPORT"
export SMOKE_MFA_FILE="${SMOKE_MFA_FILE:-/tmp/wyceny-e2e-mfa.json}"
rm -f "$SMOKE_MFA_FILE"
say() { echo "$(date -u +%FT%TZ) e2e: $*" | tee -a "$REPORT"; }
psql_db() { "${C[@]}" exec -T db psql -U wyceny -d wyceny -tAc "$1"; }
cleanup() { [ "${E2E_KEEP:-0}" = 1 ] || "${C[@]}" down -v --remove-orphans >/dev/null 2>&1 || true; }
trap cleanup EXIT

say "start magazynu S3 (test) i bucketów"
"${C[@]}" down -v --remove-orphans >/dev/null 2>&1 || true
"${C[@]}" up -d s3
NET="$("${C[@]}" ps -q s3 | xargs docker inspect -f '{{range $k, $v := .NetworkSettings.Networks}}{{$k}}{{end}}')"
for i in $(seq 1 40); do
  docker run --rm --network "$NET" wyceny:ci python -c "
import boto3
s3 = boto3.client('s3', endpoint_url='http://s3:8333', region_name='us-east-1',
                  aws_access_key_id='ci-only-key', aws_secret_access_key='ci-only-secret')
for b in ('wyceny-docs', 'wyceny-backup'):
    try: s3.create_bucket(Bucket=b)
    except s3.exceptions.BucketAlreadyOwnedByYou: pass
" >/dev/null 2>&1 && break
  sleep 2
done

say "1. pierwsze wdrożenie (pusty serwer)"
./deploy.sh ci
OUT="$("${C[@]}" run --rm -T migrate python -m app.seed --admin-email wlasciciel@wyceny-ci.pl \
       --generate-password --company-name "Firma testowa CI")"
PW="$(echo "$OUT" | sed -n 's/^Hasło startowe: //p' | head -1)"
[ -n "$PW" ] || { echo "$OUT"; exit 1; }
NEWPW="Ci-Nowe-Haslo-$(date +%s)"
for i in $(seq 1 30); do curl -sf "$BASE/api/health" >/dev/null && break; sleep 2; done
A="$(python3 ci/smoke.py "$BASE" wlasciciel@wyceny-ci.pl "$PW" "Przed awarią" "$NEWPW")"
say "test dymny przez Caddy OK: $A"
# E7-01: frontend nie wydaje plików spoza swojego katalogu (błąd z 0.1.0 znaleziony w etapie 7a)
if curl -s --path-as-is "$BASE/..%2f..%2f..%2f..%2fetc%2fpasswd" | grep -q "root:"; then
  say "BŁĄD: odczyt pliku serwera przez ścieżkę z ../"; exit 1
fi

say "2. PITR – kopia pełna, punkt T, dane po T"
"${C[@]}" exec -T pgbackup wyceny-backup.sh now >/dev/null
B="$(python3 ci/smoke.py "$BASE" wlasciciel@wyceny-ci.pl "$NEWPW" "Też przed awarią")"
sleep 2
T="$(psql_db "SELECT to_char(now() AT TIME ZONE 'UTC', 'YYYY-MM-DD HH24:MI:SS') || '+00'")"
sleep 2
C2="$(python3 ci/smoke.py "$BASE" wlasciciel@wyceny-ci.pl "$NEWPW" "Po punkcie T")"
psql_db "SELECT pg_switch_wal()" >/dev/null
# czekamy, aż WAL z danymi po T trafi do magazynu (RPO: archive_timeout)
WAL="$(psql_db "SELECT pg_walfile_name(pg_current_wal_lsn())")"
for i in $(seq 1 60); do
  [ "$(psql_db "SELECT coalesce(last_archived_wal,'') >= '$WAL' FROM pg_stat_archiver")" = t ] && break
  psql_db "SELECT pg_switch_wal()" >/dev/null; sleep 1
done
psql_db "SELECT last_archived_wal, last_archived_time, failed_count FROM pg_stat_archiver" | tee -a "$REPORT"
say "punkt T = $T; projektów przed T: 2, po T: 1"

say "awaria: zatrzymanie i skasowanie wolumenu bazy"
"${C[@]}" stop app ops pgbackup db >/dev/null
"${C[@]}" rm -f db pgbackup >/dev/null
docker volume rm wyceny-ci_pgdata >/dev/null
START=$(date +%s)
"${C[@]}" run --rm -T -e TARGET_TIME="$T" restore
"${C[@]}" up -d db
for i in $(seq 1 120); do
  [ "$(psql_db "SELECT pg_is_in_recovery()" 2>/dev/null)" = f ] && break
  sleep 1
done
[ "$(psql_db "SELECT pg_is_in_recovery()")" = f ] || { "${C[@]}" logs --tail 80 db; exit 1; }
psql_db "ALTER SYSTEM RESET recovery_target_time" >/dev/null
psql_db "ALTER SYSTEM RESET recovery_target_action" >/dev/null
"${C[@]}" up -d app ops pgbackup
for i in $(seq 1 60); do curl -sf "$BASE/api/health" >/dev/null && break; sleep 2; done
END=$(date +%s)
say "odtworzenie do T zakończone w $((END - START)) s (RTO w teście; cel ≤ 4 h)"

NAMES="$("${C[@]}" exec -T db psql -U wyceny -d wyceny -tAc "SELECT string_agg(name, '|' ORDER BY id) FROM projects")"
say "projekty po odtworzeniu: $NAMES"
echo "$NAMES" | grep -q "Przed awarią" && echo "$NAMES" | grep -q "Też przed awarią" || { say "BŁĄD: brak danych sprzed T"; exit 1; }
echo "$NAMES" | grep -q "Po punkcie T" && { say "BŁĄD: dane po T nie powinny istnieć"; exit 1; }
for J in "$A" "$B"; do
  OID="$(python3 -c "import json,sys; print(json.loads(sys.argv[1])['offer_id'])" "$J")"
  SHA="$(python3 -c "import json,sys; print(json.loads(sys.argv[1])['sha256'])" "$J")"
  DB_SHA="$("${C[@]}" exec -T db psql -U wyceny -d wyceny -tAc "SELECT d.sha256 FROM offers o JOIN documents d ON d.id = o.document_id WHERE o.id = $OID")"
  [ "$DB_SHA" = "$SHA" ] || { say "BŁĄD: SHA-256 oferty $OID po odtworzeniu: $DB_SHA ≠ $SHA"; exit 1; }
done
"${C[@]}" exec -T app python -m app.documents check | tee -a "$REPORT"
"${C[@]}" exec -T ops python -m app.ops check | tee -a "$REPORT" || true
D="$(python3 ci/smoke.py "$BASE" wlasciciel@wyceny-ci.pl "$NEWPW" "Po odtworzeniu")"
say "PITR OK: dane sprzed T kompletne (SHA-256 ofert zgodne), danych po T brak, aplikacja działa: $D"

say "3. wdrożenie kolejnej wersji i wersji wadliwej"
docker tag wyceny:ci wyceny:ci2
./deploy.sh ci2
printf 'FROM wyceny:ci2\nCMD ["python", "-c", "import time; time.sleep(3600)"]\n' | docker build -q -t wyceny:broken - >/dev/null
set +e
READY_TIMEOUT=20 ./deploy.sh broken
rc=$?
set -e
[ "$rc" != 0 ] || { say "BŁĄD: wadliwa wersja nie została odrzucona"; exit 1; }
grep -q '^WYCENY_VERSION=ci2$' "$ENV_FILE" || { say "BŁĄD: po wycofaniu wersja nie jest ci2"; exit 1; }
# Caddy sprawdza aplikację co 15 s – po wycofaniu chwilę trwa, zanim znów skieruje ruch
for i in $(seq 1 20); do curl -sf "$BASE/api/ready" >/dev/null && break; sleep 2; done
curl -sf "$BASE/api/ready" >/dev/null || { say "BŁĄD: po wycofaniu aplikacja nie działa"; exit 1; }
say "wycofanie OK: wadliwa wersja odrzucona, działa ci2"
if [ "${E2E_ZAP:-0}" = 1 ]; then
  say "4. skan bezpieczeństwa OWASP ZAP (ci/zap.sh)"
  ZAP_OUT="${ZAP_OUT:-/tmp/zap}" bash ci/zap.sh wlasciciel@wyceny-ci.pl "$NEWPW" | tee -a "$REPORT"
  say "skan ZAP OK: brak alertów oznaczonych FAIL (raporty w ${ZAP_OUT:-/tmp/zap})"
fi
say "WYNIK: wszystkie kroki zaliczone"
