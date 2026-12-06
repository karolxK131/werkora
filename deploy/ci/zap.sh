#!/usr/bin/env bash
# Skan bezpieczeństwa OWASP ZAP (etap 7a, E7-06a) na stosie z testu wdrożenia (ci/e2e.sh z E2E_KEEP=1).
#   ci/zap.sh <e-mail> <hasło>
# 1. skan bazowy (pasywny) interfejsu przez Caddy – nagłówki, ciasteczka, ujawnianie informacji;
# 2. skan API (aktywny) wg OpenAPI wygenerowanego z obrazu, z sesją właściciela (TOTP) i tokenem CSRF.
# Na czas skanu limity zapytań są wyłączone (inaczej większość prób kończyłaby się 429; limity sprawdzają
# testy jednostkowe). Wynik: raporty HTML/JSON w $ZAP_OUT. Test nie przechodzi przy alertach z ci/zap-rules.tsv
# oznaczonych FAIL; pozostałe (WARN) trafiają do raportu i są przeglądane ręcznie (docs/SECURITY_ASVS.md).
set -euo pipefail
cd "$(dirname "$0")/.."
EMAIL="$1"; PASSWORD="$2"
export ENV_FILE="${ENV_FILE:-.env.ci}"
C=(docker compose --env-file "$ENV_FILE" -f compose.prod.yml -f ci/compose.ci.yml)
BASE="${ZAP_TARGET:-http://localhost:8080}"
OUT="${ZAP_OUT:-/tmp/zap}"
IMAGE="${ZAP_IMAGE:-zaproxy/zap-stable}"
mkdir -p "$OUT" && chmod 777 "$OUT"
cp ci/zap-rules.tsv "$OUT/rules.tsv"

echo "zap: limity zapytań wyłączone na czas skanu"
RATE_LIMIT_USER=0 RATE_LIMIT_ANON=0 RATE_LIMIT_HEAVY=0 "${C[@]}" up -d --no-deps app >/dev/null
for i in $(seq 1 60); do curl -sf "$BASE/api/ready" >/dev/null && break; sleep 2; done
curl -sf "$BASE/api/ready" >/dev/null

# OpenAPI z obrazu (w produkcji /openapi.json jest wyłączone). Bez tras, które zakończyłyby sesję skanu
# albo zmieniły dane logowania konta testowego – te sprawdzają testy jednostkowe.
docker run --rm -e APP_ENV=test "${WYCENY_IMAGE:-wyceny}:ci" python -c '
import json
from app.main import app
spec = app.openapi()
skip = ("/api/auth/logout", "/api/auth/change-password", "/api/auth/mfa", "/api/auth/account",
        "/api/tenant/deletion", "/api/session/tenant", "/api/tenant/transfer-owner", "/api/auth/sessions")
spec["paths"] = {p: v for p, v in spec["paths"].items() if not p.startswith(skip)}
print(json.dumps(spec))' > "$OUT/openapi.json"

SCAN_START="$(date -u +%Y-%m-%dT%H:%M:%SZ)"
SESSION="$(python3 ci/zap_session.py "$BASE" "$EMAIL" "$PASSWORD")"
IFS=$'\t' read -r COOKIE CSRF <<< "$SESSION"
[ -n "$COOKIE" ] && [ -n "$CSRF" ]

set +e
docker run --rm --network host -v "$OUT":/zap/wrk:rw "$IMAGE" \
  zap-baseline.py -t "$BASE" -m 2 -c rules.tsv -I -r zap-baseline.html -J zap-baseline.json
rc_base=$?
docker run --rm --network host -v "$OUT":/zap/wrk:rw "$IMAGE" \
  zap-api-scan.py -t openapi.json -f openapi -O "$BASE" -c rules.tsv -I -r zap-api.html -J zap-api.json \
  -z "-config scanner.maxScanDurationInMins=15 -config scanner.maxRuleDurationInMins=2 \
      -config replacer.full_list(0).description=sesja -config replacer.full_list(0).enabled=true \
      -config replacer.full_list(0).matchtype=REQ_HEADER -config replacer.full_list(0).matchstr=Cookie \
      -config replacer.full_list(0).regex=false -config replacer.full_list(0).replacement=$COOKIE \
      -config replacer.full_list(1).description=csrf -config replacer.full_list(1).enabled=true \
      -config replacer.full_list(1).matchtype=REQ_HEADER -config replacer.full_list(1).matchstr=X-CSRF-Token \
      -config replacer.full_list(1).regex=false -config replacer.full_list(1).replacement=$CSRF"
rc_api=$?
set -e

# Błędy 500 aplikacji w czasie skanu (log JSON) – każdy to nieobsłużony przypadek do poprawienia
"${C[@]}" logs --no-color --since "$SCAN_START" app 2>/dev/null | grep '"logger": "wyceny.access"' \
  | grep -E '"status": 5[0-9][0-9]' | sed -E 's/.*"msg": "([A-Z]+ [^ ]+) ([0-9]+)".*/\2 \1/; s#/[0-9]+#/N#g' \
  | sort | uniq -c | sort -rn > "$OUT/app-5xx.txt" || true
echo "zap: odpowiedzi 5xx aplikacji w czasie skanu: $(awk '{s+=$1} END {print s+0}' "$OUT/app-5xx.txt")"
cat "$OUT/app-5xx.txt"
echo "zap: przywrócenie limitów zapytań"
"${C[@]}" up -d --no-deps app >/dev/null
python3 - "$OUT" <<'PY'
import json, sys, pathlib
out = pathlib.Path(sys.argv[1])
for name in ("zap-baseline.json", "zap-api.json"):
    f = out / name
    if not f.exists():
        print(f"{name}: brak raportu"); continue
    alerts = [a for s in json.loads(f.read_text()).get("site", []) for a in s.get("alerts", [])]
    print(f"{name}: {len(alerts)} rodzajów alertów")
    for a in sorted(alerts, key=lambda a: -int(a.get("riskcode", 0))):
        print(f"  [{a.get('riskdesc')}] {a.get('pluginid')} {a.get('name')} ({a.get('count')})")
PY
echo "zap: skan bazowy rc=$rc_base, skan API rc=$rc_api (0 = brak FAIL; 1 = FAIL; 2 = tylko WARN; 3 = błąd)"
# -I: ostrzeżenia nie przerywają; przerywa FAIL (1) albo błąd narzędzia (3)
[ "$rc_base" = 0 ] || [ "$rc_base" = 2 ] || exit 1
[ "$rc_api" = 0 ] || [ "$rc_api" = 2 ] || exit 1
[ ! -s "$OUT/app-5xx.txt" ] || { echo "zap: BŁĄD – aplikacja zwróciła 5xx (lista wyżej)"; exit 1; }
