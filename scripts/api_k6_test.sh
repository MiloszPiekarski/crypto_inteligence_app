#!/usr/bin/env bash
# scripts/api_k6_test.sh: k6 na API z prawdziwym Valkey (pełny E6, bramka G6, F-11).
# Valkey i k6 w kontenerach przypiętych do skrótu; API z danymi testowymi na 127.0.0.1
# (services/platform/tests/api/serwer_testowy.py). Kod 0 tylko, gdy wszystkie sprawdzenia k6 przechodzą.
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/.."
VALKEY_IMAGE="valkey/valkey:9.0.8-alpine@sha256:139d21c97b1a956e42e29b1e4ede4752a6ff52d1a0db9ef0ff4954a570f23976"
K6_IMAGE="grafana/k6:2.3.0@sha256:2dd4756ec6e14e62778916e1eb850108e4b499304c02df56760fa0bdb0fba0b8"
PORT="${API_TEST_PORT:-8765}"
OUT="reports/api-test"
mkdir -p "$OUT"
name="goatcash-k6-valkey-$$"
cleanup() {
  [ -n "${server:-}" ] && kill "$server" 2>/dev/null || true
  docker rm -f "$name" >/dev/null 2>&1 || true
}
trap cleanup EXIT
docker run -d --rm --name "$name" -p 127.0.0.1::6379 "$VALKEY_IMAGE" >/dev/null
vport="$(docker port "$name" 6379/tcp | head -n 1 | sed 's/.*://')"
GOATCASH_VALKEY_URL="redis://127.0.0.1:$vport/0" uv run -q --frozen python \
  services/platform/tests/api/serwer_testowy.py --port "$PORT" --tokens "$OUT/tokens.json" &
server=$!
for _ in $(seq 1 60); do
  curl -sf "http://127.0.0.1:$PORT/v1/health" >/dev/null && break
  sleep 1
done
curl -sf "http://127.0.0.1:$PORT/v1/health" >/dev/null || { echo "API nie wystartowało"; exit 1; }
asset="$(curl -sf "http://127.0.0.1:$PORT/v1/assets" | uv run -q --frozen python -c \
  'import json,sys; print(json.load(sys.stdin)["items"][0]["id"])')"
docker run --rm --network host -v "$PWD/tests/k6:/scripts:ro" -v "$PWD/$OUT:/out:ro" \
  -e API_URL="http://127.0.0.1:$PORT" -e TOKENS_FILE=/out/tokens.json -e ASSET_ID="$asset" \
  "$K6_IMAGE" run --quiet /scripts/limity.js
echo "k6: wszystkie sprawdzenia limitów przeszły"
