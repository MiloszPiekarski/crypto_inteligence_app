#!/usr/bin/env bash
# scripts/api_zap_test.sh: OWASP ZAP (skan API ze specyfikacji OpenAPI, reguły aktywne)
# na lokalnej instancji API z danymi testowymi (pełny E6, bramka G6; rozmowa 02).
# Dwa przebiegi: bez logowania i z tokenem użytkownika (nagłówek Authorization dodawany
# regułą zamiany ZAP), żeby endpointy konta też były skanowane. Wynik: 0 alertów wysokich
# (riskcode 3); średnie i niskie są w raporcie (reports/api-test/zap-*.json), bez blokady.
# Pełny skan na stagingu: wzorzec external-scan.yml (krok osobny, rozmowa 02).
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/.."
ZAP_IMAGE="zaproxy/zap-stable:2.17.1@sha256:d0fa70b1d435b883ed66ab97f8b50a5406dc75e9fbaeef80a8884293c8f9437c"
PORT="${API_TEST_PORT:-8766}"
OUT="reports/api-test"
mkdir -p "$OUT"
chmod 777 "$OUT"  # ZAP w kontenerze działa jako użytkownik zap (uid 1000) i zapisuje raport
cleanup() { [ -n "${server:-}" ] && kill "$server" 2>/dev/null || true; }
trap cleanup EXIT
uv run -q --frozen python services/platform/tests/api/serwer_testowy.py --port "$PORT" --tokens "$OUT/tokens.json" &
server=$!
for _ in $(seq 1 60); do
  curl -sf "http://127.0.0.1:$PORT/v1/health" >/dev/null && break
  sleep 1
done
curl -sf "http://127.0.0.1:$PORT/v1/health" >/dev/null || { echo "API nie wystartowało"; exit 1; }
token="$(uv run -q --frozen python -c 'import json,sys; print(json.load(open(sys.argv[1]))["user"])' "$OUT/tokens.json")"
# Start ZAP bywa niestabilny: po aktualizacji dodatków przy starcie ZAP restartuje proxy
# i czasem trafia na „BindException: Address already in use” (PR #406, 20.12.2026), kończy
# pracę po kilkunastu sekundach, a zap-api-scan.py czeka na niego 600 s. Dlatego: start
# w tle, przerwanie od razu po „Terminating ZAP” albo BindException i do 3 prób od czystego
# raportu. Wynik skanu (liczba alertów) sprawdzany jest dopiero niżej, więc ponowienie
# nie ukrywa alertów.
scan() {  # scan NAZWA [wartość nagłówka Authorization]
  local name="$1" auth="${2:-}"
  local env=() attempt log cname rc
  [ -n "$auth" ] && env=(-e "ZAP_AUTH_HEADER_VALUE=$auth")
  for attempt in 1 2 3; do
    rm -f "$OUT/zap-$name.json"
    log="$OUT/zap-$name-$attempt.log"
    cname="goatcash-zap-$name-$$-$attempt"
    # ZAP_AUTH_HEADER_VALUE: skany pakietowe ZAP dodają nagłówek Authorization do każdego
    # zapytania; kod wyjścia zap-api-scan (1: FAIL, 2: WARN) nie decyduje, decyduje liczba
    # alertów wysokich niżej
    docker run --rm --name "$cname" --network host -v "$PWD/$OUT:/zap/wrk:rw" \
      ${env[@]+"${env[@]}"} "$ZAP_IMAGE" \
      zap-api-scan.py -t "http://127.0.0.1:$PORT/openapi.json" -f openapi \
      -J "zap-$name.json" -I >"$log" 2>&1 &
    local pid=$!
    rc=0
    while kill -0 "$pid" 2>/dev/null; do
      if grep -q "Terminating ZAP" "$log"; then
        echo "ZAP ($name): nieudany start (próba $attempt), przerwanie"
        docker kill "$cname" >/dev/null 2>&1 || true
        rc=1
        break
      fi
      sleep 2
    done
    wait "$pid" 2>/dev/null || true
    cat "$log"
    if [ "$rc" -eq 0 ] && [ -s "$OUT/zap-$name.json" ]; then
      return 0
    fi
  done
  echo "ZAP ($name): brak raportu po 3 próbach"
  exit 1
}
scan anonim
scan token "Bearer $token"
uv run -q --frozen python - "$OUT/zap-anonim.json" "$OUT/zap-token.json" <<'PY'
import json
import sys

high = 0
for path in sys.argv[1:]:
    report = json.load(open(path, encoding="utf-8"))
    alerts = [a for site in report.get("site", []) for a in site.get("alerts", [])]
    counts = {r: sum(1 for a in alerts if a.get("riskcode") == r) for r in "3210"}
    print(f"{path}: wysokie {counts['3']}, średnie {counts['2']}, niskie {counts['1']}, "
          f"informacyjne {counts['0']}")
    for a in alerts:
        if a.get("riskcode") in ("3", "2"):
            print(f"  [{a.get('riskdesc')}] {a.get('name')} ({a.get('count')} wystąpień)")
    high += counts["3"]
if high:
    sys.exit(f"ZAP: {high} alertów wysokich")
print("ZAP: 0 alertów wysokich")
PY
