#!/usr/bin/env bash
# make compose-staging-test (bramka G3 `compose-staging`): cały stos staging z
# infra/compose/staging na lokalnym Dockerze, wdrożony PRAWDZIWYM deploy.sh:
#   1. wdrożenie obrazu platformy zbudowanego z repo: migracje, healthchecki, test dymny przez
#      Caddy (TLS), stanza pgBackRest i kopia (repozytorium lokalne zamiast R2);
#   2. Postgres 17 z TimescaleDB i pgvector, Valkey z AOF, eksportery odpowiadają, metryka kopii;
#   3. wdrożenie celowo zepsutego obrazu: deploy.sh kończy się błędem i wraca do poprzedniego
#      obrazu (automatyczny rollback), a /v1/health dalej odpowiada;
#   4. nowy serwer (F-01): wolumen bazy usunięty, deploy.sh odtwarza bazę z kopii (repozytorium
#      kopii poza wolumenem bazy, jak R2) i dane sprzed kopii są na miejscu.
# Telemetria idzie na nieistniejący adres (bez kluczy Grafana w CI); kolektor ma być zdrowy.
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/.."
WORK="$(mktemp -d)"
PROJECT="g3cs$$"
GOOD="sha-0000000000000000000000000000000000000001"
BAD="sha-0000000000000000000000000000000000000002"
PINNED_IMG="sha-0000000000000000000000000000000000000003"
REPO_IMAGE="ghcr.io/miloszpiekarski/goatcash-platform"
PORT="$(python3 -c 'import socket; s=socket.socket(); s.bind(("127.0.0.1",0)); print(s.getsockname()[1])')"
fail() { echo "  FAIL $*" >&2; exit 1; }
ok() { echo "  PASS $*"; }

cp -R infra/compose/staging "$WORK/compose"
mkdir -p "$WORK/tls" "$WORK/metrics" "$WORK/compose/env" "$WORK/repo" "$WORK/containers" \
  "$WORK/models/ml_forecaster"
chmod 0777 "$WORK/metrics" "$WORK/repo"
# Repozytorium kopii poza wolumenem bazy (na serwerze: R2), żeby przeżyło usunięcie wolumenu.
printf 'services:\n  postgres:\n    volumes:\n      - %s:/test-repo\n' "$WORK/repo" > "$WORK/compose/compose.override.yaml"
export COMPOSE_PROJECT_NAME="$PROJECT" GOATCASH_HTTPS_PORT="$PORT" GOATCASH_TLS_DIR="$WORK/tls" \
  GOATCASH_METRICS_DIR="$WORK/metrics" GOATCASH_SKIP_PULL=1 GOATCASH_INGEST_PAUSED=1 \
  GOATCASH_DOCKER_CONTAINERS_DIR="$WORK/containers" GOATCASH_MODELS_DIR="$WORK/models"
dc() { (cd "$WORK/compose" && GOATCASH_IMAGE_TAG="${TAG:-$GOOD}" docker compose "$@"); }
# Sprzątanie nie zmienia wyniku testu. Pliki repozytorium kopii należą do użytkownika
# kontenera (uid 1000): na Linuksie runner ich nie usunie, więc usuwa je kontener.
cleanup() {
  dc run --rm --no-deps -T --entrypoint sh postgres -c 'rm -rf /test-repo/*' >/dev/null 2>&1 || true
  dc down -v --remove-orphans >/dev/null 2>&1 || true
  docker image rm "$REPO_IMAGE:$GOOD" "$REPO_IMAGE:$BAD" "$REPO_IMAGE:$PINNED_IMG" >/dev/null 2>&1 || true
  rm -rf "$WORK" || true
}
trap cleanup EXIT

echo "== przygotowanie: obraz platformy z repo, certyfikat testowy, pliki środowiska"
docker build -q -f services/platform/Dockerfile -t "$REPO_IMAGE:$GOOD" . >/dev/null
# Zepsuty obraz: bez serwera HTTP (api nie przejdzie healthchecku).
printf 'FROM %s\nUSER root\nRUN rm /app/.venv/bin/uvicorn\nUSER goatcash\n' "$REPO_IMAGE:$GOOD" |
  docker build -q -t "$REPO_IMAGE:$BAD" - >/dev/null
openssl req -x509 -newkey rsa:2048 -nodes -days 1 -subj "/CN=api.goatcash.app" \
  -addext "subjectAltName=DNS:api.goatcash.app,DNS:app.goatcash.app" \
  -keyout "$WORK/tls/origin.key" -out "$WORK/tls/origin.pem" >/dev/null 2>&1
chmod 0644 "$WORK/tls/origin.key"
PW="pg-$(date +%s)"
cat > "$WORK/compose/env/postgres.env" <<EOF
POSTGRES_PASSWORD=$PW
PGBACKREST_REPO1_TYPE=posix
PGBACKREST_REPO1_PATH=/test-repo
PGBACKREST_REPO1_CIPHER_PASS=cipher-$$
EOF
echo "GOATCASH_DATABASE_URL=postgresql+psycopg://postgres:$PW@postgres:5432/postgres" > "$WORK/compose/env/api.env"
printf 'GRAFANA_OTLP_ENDPOINT=http://127.0.0.1:9\nGRAFANA_OTLP_INSTANCE_ID=0\nGRAFANA_OTLP_TOKEN=test\n' > "$WORK/compose/env/otel.env"
printf 'DATA_SOURCE_URI=postgres:5432/postgres?sslmode=disable\nDATA_SOURCE_USER=goatcash_monitor\nDATA_SOURCE_PASS=mon-%s\n' "$$" \
  > "$WORK/compose/env/postgres-exporter.env"
ok "obraz $GOOD, zepsuty $BAD, certyfikat i pliki .env"

echo "== wdrożenie deploy.sh $GOOD"
"$WORK/compose/deploy.sh" "$GOOD" > "$WORK/deploy1.log" 2>&1 || { tail -40 "$WORK/deploy1.log" >&2; fail "deploy.sh $GOOD"; }
grep -q "test dymny: OK" "$WORK/deploy1.log" || fail "brak testu dymnego w deploy.sh"
[ "$(cat "$WORK/compose/.image-tag")" = "$GOOD" ] || fail ".image-tag po wdrożeniu"
ok "deploy.sh: migracje, healthchecki, test dymny przez Caddy (TLS)"
# E6: hasło konta api powstało na serwerze (plik 600, tylko [0-9a-f]), nie z repo.
AR="$WORK/compose/env/api-read.env"
[ -f "$AR" ] && [ "$(stat -c %a "$AR")" = 600 ] || fail "deploy.sh nie utworzył env/api-read.env (600)"
grep -Eq '^PGPASSWORD=[0-9a-f]{48}$' "$AR" || fail "env/api-read.env: niepoprawny format"
grep -q "hasło konta api: utworzone" "$WORK/deploy1.log" || fail "brak komunikatu o utworzeniu hasła api"
AR_SUM="$(sha256sum "$AR")"
# #141: hasło konta ingest tak samo (env/ingest-db.env).
IR="$WORK/compose/env/ingest-db.env"
[ -f "$IR" ] && [ "$(stat -c %a "$IR")" = 600 ] || fail "deploy.sh nie utworzył env/ingest-db.env (600)"
grep -Eq '^PGPASSWORD=[0-9a-f]{48}$' "$IR" || fail "env/ingest-db.env: niepoprawny format"
grep -q "hasło konta ingest: utworzone" "$WORK/deploy1.log" || fail "brak komunikatu o utworzeniu hasła ingest"
IR_SUM="$(sha256sum "$IR")"
# E7: hasło konta worker tak samo (env/worker-db.env).
WR="$WORK/compose/env/worker-db.env"
[ -f "$WR" ] && [ "$(stat -c %a "$WR")" = 600 ] || fail "deploy.sh nie utworzył env/worker-db.env (600)"
grep -Eq '^PGPASSWORD=[0-9a-f]{48}$' "$WR" || fail "env/worker-db.env: niepoprawny format"
grep -q "hasło konta worker: utworzone" "$WORK/deploy1.log" || fail "brak komunikatu o utworzeniu hasła worker"
WR_SUM="$(sha256sum "$WR")"

for s in postgres valkey api ingest worker caddy otel-collector; do
  state="$(docker inspect -f '{{.State.Health.Status}}' "$(dc ps -q "$s")")"
  [ "$state" = healthy ] || fail "usługa $s: $state"
done
ok "healthchecki: postgres, valkey, api, ingest, worker, caddy, otel-collector"
# ingest w teście wstrzymany (bez zapytań do giełd z CI), ale połączony z bazą kontem
# goatcash_ingest (#141, #155).
# Log najpierw do zmiennej: `dc logs | grep -q` z pipefail pada przez SIGPIPE, gdy grep skończy
# przed końcem logu (lekcja z E3; G3 w #172 z długim logiem workera).
INGEST_LOG="$(dc logs ingest 2>&1)"
grep -q "ingest: wstrzymany" <<<"$INGEST_LOG" || fail "ingest: brak trybu wstrzymania w logu"
ok "ingest: działa wstrzymany (GOATCASH_INGEST_PAUSED=1), bez zapytań do giełd"
# #141, #155: ingest i worker nie mają konta postgres ani ról grupowych; konta goatcash_ingest
# i goatcash_worker czytają swoje tabele, ale nie dane użytkowników, nie tabele bota i nie
# przełączają się na inne role.
WORKER_LOG="$(dc logs worker 2>&1)"
grep -q "worker: start" <<<"$WORKER_LOG" || fail "worker: brak startu w logu"
# E8: bez artefaktu modelu ML na wolumenie agent ml_forecaster jest wyłączony z powodem.
grep -q "worker: agent ml_forecaster wyłączony: " <<<"$WORKER_LOG" \
  || fail "worker: brak jawnego wyłączenia agenta ml_forecaster"
ok "worker: agent ml_forecaster wyłączony z powodem (brak artefaktu)"
# E8: install-model.sh w prawdziwym obrazie: artefakt trenowany na runnerze (dane syntetyczne).
# Obraz z repo przypina inny artefakt: odmowa przed rozpakowaniem (audyt E8), nic na wolumenie.
# Obraz pochodny przypinający testowy artefakt: zmieniony plik = odmowa ml-check (LightGBM
# z libgomp, SHA-256) i nic na wolumenie; poprawny = weryfikacja, instalacja, restart workera.
ML_SHA="$(uv run --frozen python scripts/ml_test_artifact.py "$WORK/ml-art" | tail -1)"
[[ "$ML_SHA" =~ ^[0-9a-f]{64}$ ]] || fail "artefakt testowy: zły SHA-256 manifestu '$ML_SHA'"
ML_ID="${ML_SHA:0:16}"
ML_PIN="$(python3 -c 'import json, sys; print(json.load(open(sys.argv[1]))["manifest_sha256"] or "brak")' \
  services/platform/src/goatcash/agents/config/ml_forecaster.json)"
install_model() { (cd "$WORK/compose" && ./install-model.sh); }
if { echo "$ML_SHA"; tar -C "$WORK/ml-art" -cf - .; } | install_model > "$WORK/ml-other.log" 2>&1; then
  fail "install-model.sh przyjął artefakt, którego obraz nie przypina"
fi
grep -qF "obraz przypina '$ML_PIN', nie $ML_SHA" "$WORK/ml-other.log" || fail "install-model.sh: brak powodu odmowy"
[ -z "$(ls -A "$WORK/models/ml_forecaster")" ] || fail "odmowa zostawiła pliki na wolumenie"
mkdir -p "$WORK/pin"
printf '{"artifact_id": "%s", "manifest_sha256": "%s", "experimental": false}\n' "$ML_ID" "$ML_SHA" \
  > "$WORK/pin/ml_forecaster.json"
{
  echo "FROM $REPO_IMAGE:$GOOD"
  echo "USER root"
  echo "COPY ml_forecaster.json /tmp/ml_forecaster.json"
  echo "RUN python -c \"import shutil; from importlib.resources import files; shutil.copy('/tmp/ml_forecaster.json', str(files('goatcash.agents').joinpath('config/ml_forecaster.json')))\" && rm /tmp/ml_forecaster.json"
  echo "USER goatcash"
} > "$WORK/pin/Dockerfile"
docker build -q -t "$REPO_IMAGE:$PINNED_IMG" "$WORK/pin" >/dev/null
echo "$PINNED_IMG" > "$WORK/compose/.image-tag"
cp -R "$WORK/ml-art" "$WORK/ml-bad"
printf ' ' >> "$WORK/ml-bad/q50.txt"
if { echo "$ML_SHA"; tar -C "$WORK/ml-bad" -cf - .; } | install_model > "$WORK/ml-bad.log" 2>&1; then
  fail "install-model.sh przyjął zmieniony artefakt"
fi
[ ! -e "$WORK/models/ml_forecaster/$ML_ID" ] || fail "zmieniony artefakt został na wolumenie"
{ echo "$ML_SHA"; tar -C "$WORK/ml-art" -cf - .; } | install_model > "$WORK/ml.log" 2>&1 \
  || { tail -20 "$WORK/ml.log" >&2; fail "install-model.sh"; }
grep -q "ml-check: artefakt $ML_ID poprawny (manifest $ML_SHA)" "$WORK/ml.log" || fail "install-model.sh: brak weryfikacji w obrazie"
[ -f "$WORK/models/ml_forecaster/$ML_ID/manifest.json" ] || fail "artefakt nie trafił na wolumen"
grep -q "worker zrestartowany, agent ml_forecaster z artefaktem $ML_ID" "$WORK/ml.log" \
  || fail "install-model.sh: brak restartu workera dla przypiętego artefaktu"
echo "$GOOD" > "$WORK/compose/.image-tag"
ok "install-model.sh: odmowa bez przypięcia, zmieniony artefakt odrzucony, przypięty zweryfikowany i zainstalowany, worker zrestartowany"
for s in ingest worker; do
  if grep -qF "$PW" <<<"$(dc exec -T "$s" env)"; then fail "$s ma w środowisku hasło konta postgres"; fi
done
writer_db_check() {
  local OUT
  OUT="$(dc exec -T -e GOATCASH_CHECK_TABLE="$2" "$1" python - <<'PY' 2>&1 || true
import os
import psycopg
conn = psycopg.connect(os.environ["GOATCASH_DATABASE_URL"], autocommit=True)
conn.execute(f"SELECT count(*) FROM {os.environ['GOATCASH_CHECK_TABLE']}")
user, sup, groups = conn.execute(
    "SELECT current_user, rolsuper, (SELECT count(*) FROM pg_auth_members WHERE member = r.oid) "
    "FROM pg_roles r WHERE rolname = current_user"
).fetchone()
assert user.startswith("goatcash_") and not sup and groups == 0, (user, sup, groups)
for sql in ("SET ROLE postgres", "SET ROLE goatcash_app", "SET ROLE goatcash_readonly",
            "SET SESSION AUTHORIZATION postgres", "CREATE ROLE zz",
            'SELECT email FROM public."user"', "UPDATE bot.kill_switches SET engaged = false",
            "SELECT api_key_enc FROM bot.exchange_connections"):
    try:
        conn.execute(sql)
    except psycopg.errors.InsufficientPrivilege:
        continue
    raise SystemExit(f"konto {user} wykonało albo nie odmówiło uprawnień: {sql}")
print("writer-db: OK")
PY
)"
  grep -q "^writer-db: OK$" <<<"$OUT" || { echo "$OUT" >&2; fail "konto bazy procesu $1"; }
}
writer_db_check ingest candles_ref
writer_db_check worker evidence
ok "ingest i worker: konta goatcash_ingest i goatcash_worker (jawne uprawnienia, bez ról grupowych i superużytkownika)"

# E6: api łączy się kontem goatcash_api (tylko odczyt), nie kontem postgres; nawet po
# RESET ROLE i wyłączeniu trybu tylko do odczytu nie zapisuje i nie przełącza się na postgres.
API_ENV="$(dc exec -T api env)"
if grep -qF "$PW" <<<"$API_ENV"; then fail "api ma w środowisku hasło konta postgres"; fi
api_db_check() {
  local API_DB
  API_DB="$(dc exec -T api python - <<'PY' 2>&1 || true
import os
import psycopg
conn = psycopg.connect(os.environ["GOATCASH_DATABASE_URL"], autocommit=True)
user, ro = conn.execute("SELECT current_user, current_setting('default_transaction_read_only')").fetchone()
assert (user, ro) == ("goatcash_api", "on"), (user, ro)
conn.execute("SELECT count(*) FROM candles_ref")
conn.execute("RESET ROLE")
conn.execute("SET default_transaction_read_only = off")
for sql in ("INSERT INTO assets (symbol, name) VALUES ('ZZ', 'z')", "SET ROLE postgres",
            "SET ROLE goatcash_app", 'SELECT * FROM "user"', "SELECT * FROM alert_rules",
            "SELECT * FROM audit_log"):
    try:
        conn.execute(sql)
    except psycopg.errors.Error:
        continue
    raise SystemExit(f"konto api wykonało: {sql}")
print("api-db: OK")
PY
)"
  grep -q "^api-db: OK$" <<<"$API_DB" || { echo "$API_DB" >&2; fail "konto bazy procesu api"; }
}
api_db_check
ASSETS="$(curl -fsS -k --resolve "api.goatcash.app:$PORT:127.0.0.1" "https://api.goatcash.app:$PORT/v1/assets")" || fail "/v1/assets przez Caddy"
grep -q '"items":' <<<"$ASSETS" || fail "/v1/assets: $ASSETS"
ok "api: konto goatcash_api tylko do odczytu (bez zapisu i eskalacji po RESET ROLE), /v1/assets 200 przez Caddy"
# E6 (PR 2): cache w Valkey; drugie zapytanie z cache, gdy słuchacz candle.closed działa.
hit=""
for _ in $(seq 1 20); do
  HDRS="$(curl -fsS -k -o /dev/null -D - --resolve "api.goatcash.app:$PORT:127.0.0.1" "https://api.goatcash.app:$PORT/v1/market/overview")" || fail "/v1/market/overview przez Caddy"
  if grep -qi '^cache-status: goatcash; hit' <<<"$HDRS"; then hit=1; break; fi
  sleep 1
done
[ -n "$hit" ] || fail "cache api w Valkey: brak trafienia (Cache-Status)"
ok "api: cache w Valkey (Cache-Status: hit przez Caddy)"

exts="$(dc exec -T postgres psql -U postgres -tAc "SELECT string_agg(extname, ',' ORDER BY extname) FROM pg_extension WHERE extname IN ('timescaledb','vector')")"
ver="$(dc exec -T postgres psql -U postgres -tAc "SHOW server_version_num")"
[ "$exts" = "timescaledb,vector" ] && [ "${ver:0:2}" = 17 ] || fail "Postgres: wersja $ver, rozszerzenia '$exts'"
ok "Postgres 17 z timescaledb i vector"
aof="$(dc exec -T valkey valkey-cli CONFIG GET appendonly | tail -1)"
[ "$aof" = yes ] || fail "Valkey appendonly=$aof"
ok "Valkey: AOF włączony"

dc exec -T postgres psql -U postgres -qc "CREATE TABLE g3_marker AS SELECT 'przed-kopia'::text AS v" >/dev/null
(cd "$WORK/compose" && TAG="$GOOD" ./backup.sh full > "$WORK/backup.log" 2>&1) || { tail -20 "$WORK/backup.log" >&2; fail "backup.sh full"; }
ok "backup.sh full (pgBackRest, szyfrowanie, archiwum WAL)"

metrics() { dc exec -T api python -c "import urllib.request,sys; sys.stdout.write(urllib.request.urlopen('http://$1/metrics', timeout=5).read().decode())"; }
# Wynik najpierw do zmiennej: `cmd | grep -q` z pipefail pada przez SIGPIPE (lekcja z E3).
sleep 2
NODE="$(metrics node-exporter:9100)"; PGX="$(metrics postgres-exporter:9187)"; VKX="$(metrics valkey-exporter:9121)"
grep -q '^goatcash_backup_last_success_timestamp_seconds{type="full"}' <<<"$NODE" || fail "brak metryki kopii w node-exporter"
# Retencja: metryka najstarszej kopii zgodna z pgbackrest info (jedna pełna, sprzed chwili).
# node-exporter wypisuje wartość w notacji naukowej (1.79e+09), stąd odczyt przez Pythona.
oldest="$(python3 -c 'import sys; print(next((int(float(l.split()[1])) for l in sys.stdin if l.startswith("goatcash_backup_oldest_timestamp_seconds ")), ""))' <<<"$NODE")"
info_start="$(dc exec -T postgres pgbackrest --stanza=goatcash info --output=json |
  python3 -c 'import json,sys; print(json.load(sys.stdin)[0]["backup"][0]["timestamp"]["start"])')"
[ -n "$oldest" ] && [ "$oldest" = "$info_start" ] || fail "metryka najstarszej kopii '$oldest' != pgbackrest info '$info_start'"
[ $(( $(date +%s) - oldest )) -lt 3600 ] || fail "najstarsza kopia sprzed ponad godziny: $oldest"
grep -qE '^goatcash_backup_full_count 1$' <<<"$NODE" || fail "goatcash_backup_full_count != 1"
grep -q '^node_filesystem_avail_bytes' <<<"$NODE" || fail "brak metryk dysku"
grep -q '^pg_up 1' <<<"$PGX" || fail "postgres-exporter: pg_up != 1"
grep -q '^redis_up 1' <<<"$VKX" || fail "valkey-exporter: redis_up != 1"
ok "eksportery: dysk, metryki kopii i retencji, pg_up 1, redis_up 1"

# Ślady: test dymny deploy.sh i healthchecki to zapytania do api; kolektor ma je przyjąć
# (eksport do Grafany w teście idzie na nieistniejący adres, więc liczymy przyjęte).
spans=0
for _ in $(seq 1 15); do
  OTELM="$(metrics otel-collector:8888)"
  spans="$(python3 -c 'import sys; print(int(sum(float(l.split()[-1]) for l in sys.stdin if l.startswith("otelcol_receiver_accepted_spans") and "receiver=\"otlp\"" in l)))' <<<"$OTELM")"
  [ "$spans" -gt 0 ] && break
  sleep 2
done
[ "$spans" -gt 0 ] || fail "kolektor nie przyjął śladów z api (otelcol_receiver_accepted_spans = $spans)"
ok "ślady: kolektor przyjął $spans spanów z api (OTLP)"

echo "== rollback: wdrożenie zepsutego obrazu $BAD"
if "$WORK/compose/deploy.sh" "$BAD" > "$WORK/deploy2.log" 2>&1; then fail "deploy.sh zepsutego obrazu zakończył się sukcesem"; fi
grep -q "ROLLBACK do $GOOD" "$WORK/deploy2.log" || { tail -30 "$WORK/deploy2.log" >&2; fail "brak rollbacku"; }
[ "$(cat "$WORK/compose/.image-tag")" = "$GOOD" ] || fail ".image-tag po rollbacku"
running="$(docker inspect -f '{{.Config.Image}}' "$(dc ps -q api)")"
[ "$running" = "$REPO_IMAGE:$GOOD" ] || fail "po rollbacku działa $running"
HEALTH="$(curl -fsS -k --resolve "api.goatcash.app:$PORT:127.0.0.1" "https://api.goatcash.app:$PORT/v1/health")" || fail "/v1/health po rollbacku"
grep -q '"status":"ok"' <<<"$HEALTH" || fail "/v1/health po rollbacku: $HEALTH"
ok "zepsuty obraz: deploy.sh kod błędu, automatyczny powrót do $GOOD, /v1/health ok"
[ "$(sha256sum "$AR")" = "$AR_SUM" ] || fail "kolejne wdrożenie zmieniło hasło konta api"
[ "$(sha256sum "$IR")" = "$IR_SUM" ] || fail "kolejne wdrożenie zmieniło hasło konta ingest"
[ "$(sha256sum "$WR")" = "$WR_SUM" ] || fail "kolejne wdrożenie zmieniło hasło konta worker"

echo "== nowy serwer: pusty wolumen bazy, odtworzenie z kopii w deploy.sh"
dc down >/dev/null 2>&1
docker volume rm "${PROJECT}_pgdata" >/dev/null || fail "usunięcie wolumenu bazy"
# Nowy serwer to też brak env/api-read.env: rola z kopii ma stare hasło, deploy.sh tworzy nowe
# i ensure-api-role.sh ustawia je kontu (recenzja E6, D7).
rm -f "$AR" "$IR" "$WR"
"$WORK/compose/deploy.sh" "$GOOD" > "$WORK/deploy3.log" 2>&1 || { tail -40 "$WORK/deploy3.log" >&2; fail "deploy.sh na pustym wolumenie"; }
grep -q "odtworzenie z kopii: OK" "$WORK/deploy3.log" || { tail -30 "$WORK/deploy3.log" >&2; fail "deploy.sh nie odtworzył bazy z kopii"; }
[ "$(sha256sum "$AR")" != "$AR_SUM" ] || fail "nowy serwer: hasło konta api się nie zmieniło"
[ "$(sha256sum "$IR")" != "$IR_SUM" ] || fail "nowy serwer: hasło konta ingest się nie zmieniło"
[ "$(sha256sum "$WR")" != "$WR_SUM" ] || fail "nowy serwer: hasło konta worker się nie zmieniło"
api_db_check
writer_db_check ingest candles_ref
writer_db_check worker evidence
ok "nowy serwer: nowe hasła kont api, ingest i worker, konta z kopii działają z nowymi hasłami bez dodatkowych uprawnień"
marker="$(dc exec -T postgres psql -U postgres -tAc "SELECT v FROM g3_marker")"
[ "$marker" = przed-kopia ] || fail "po odtworzeniu brak danych sprzed kopii ('$marker')"
ok "pusty wolumen: deploy.sh odtworzył bazę z kopii, dane na miejscu, test dymny OK"
echo "compose-staging-test: OK"
