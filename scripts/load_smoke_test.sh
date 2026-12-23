#!/usr/bin/env bash
# scripts/load_smoke_test.sh: profil `smoke` testu obciążeniowego k6 (tests/k6/beta10.js)
# na lokalnym serwerze testowym API (E15-5, bramka G15). Sprawdza skrypt profilu beta × 10
# (progi, sprawdzenia, czas namysłu w limicie odczytu), nie wydajność: NF-02 mierzy profil
# `beta10` na stagingu (po 24.12.2026 16:00 UTC, w oknie od rozmowy 01). k6 z `make tools`.
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/.."
K6="${K6:-$PWD/.tools/bin/k6}"
[ -x "$K6" ] || { echo "brak $K6: uruchom make tools"; exit 1; }
PORT="${LOAD_TEST_PORT:-8767}"
OUT="reports/load-test"
mkdir -p "$OUT"
cleanup() { [ -n "${server:-}" ] && kill "$server" 2>/dev/null || true; }
trap cleanup EXIT
uv run -q --frozen python services/platform/tests/api/serwer_testowy.py --port "$PORT" --tokens "$OUT/tokens.json" &
server=$!
for _ in $(seq 1 60); do
  curl -sf "http://127.0.0.1:$PORT/v1/health" >/dev/null && break
  sleep 1
done
curl -sf "http://127.0.0.1:$PORT/v1/health" >/dev/null || { echo "API nie wystartowało"; exit 1; }
asset="$(curl -sf "http://127.0.0.1:$PORT/v1/assets" | uv run -q --frozen python -c \
  'import json,sys; print(json.load(sys.stdin)["items"][0]["id"])')"
K6_NO_USAGE_REPORT=true PROFILE=smoke ASSET_ID="$asset" API_URL="http://127.0.0.1:$PORT" \
  "$K6" run --quiet --summary-export "$OUT/smoke.json" tests/k6/beta10.js
echo "k6 smoke: wszystkie progi i sprawdzenia przeszły ($OUT/smoke.json)"
