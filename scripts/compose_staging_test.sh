#!/usr/bin/env bash
# make compose-staging-test (bramka G3 `compose-staging`): cały stos staging z
# infra/compose/staging na lokalnym Dockerze, wdrożony PRAWDZIWYM deploy.sh:
#   1. wdrożenie obrazu platformy zbudowanego z repo: migracje, healthchecki, test dymny przez
#      Caddy (TLS), stanza pgBackRest i kopia (repozytorium lokalne zamiast R2);
#   2. Postgres 17 z TimescaleDB i pgvector, Valkey z AOF, eksportery odpowiadają, metryka kopii;
#   3. wdrożenie celowo zepsutego obrazu: deploy.sh kończy się błędem i wraca do poprzedniego
#      obrazu (automatyczny rollback), a /v1/health dalej odpowiada; to samo dla zepsutego
#      obrazu panelu (E12b);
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
BAD_WEB="sha-0000000000000000000000000000000000000004"
REPO_IMAGE="ghcr.io/miloszpiekarski/goatcash-platform"
WEB_IMAGE="ghcr.io/miloszpiekarski/goatcash-web"
PORT="$(python3 -c 'import socket; s=socket.socket(); s.bind(("127.0.0.1",0)); print(s.getsockname()[1])')"
fail() { echo "  FAIL $*" >&2; exit 1; }
ok() { echo "  PASS $*"; }

cp -R infra/compose/staging "$WORK/compose"
mkdir -p "$WORK/tls" "$WORK/metrics" "$WORK/compose/env" "$WORK/repo" \
  "$WORK/models/ml_forecaster" "$WORK/models/signals"
chmod 0777 "$WORK/metrics" "$WORK/repo"
# Repozytorium kopii poza wolumenem bazy (na serwerze: R2), żeby przeżyło usunięcie wolumenu.
# Mózg AI bez wyjścia do internetu: „giełda milczy”, więc cykle powstają bez zapytań do giełd z CI.
printf 'services:\n  postgres:\n    volumes:\n      - %s:/test-repo\n  brain:\n    networks: !override [backend]\n' "$WORK/repo" > "$WORK/compose/compose.override.yaml"
export COMPOSE_PROJECT_NAME="$PROJECT" GOATCASH_HTTPS_PORT="$PORT" GOATCASH_TLS_DIR="$WORK/tls" \
  GOATCASH_METRICS_DIR="$WORK/metrics" GOATCASH_SKIP_PULL=1 GOATCASH_INGEST_PAUSED=1 \
  GOATCASH_MODELS_DIR="$WORK/models"
dc() { (cd "$WORK/compose" && GOATCASH_IMAGE_TAG="${TAG:-$GOOD}" docker compose "$@"); }
# Sprzątanie nie zmienia wyniku testu. Pliki repozytorium kopii należą do użytkownika
# kontenera (uid 1000): na Linuksie runner ich nie usunie, więc usuwa je kontener.
cleanup() {
  dc run --rm --no-deps -T --entrypoint sh postgres -c 'rm -rf /test-repo/*' >/dev/null 2>&1 || true
  dc --profile brain down -v --remove-orphans >/dev/null 2>&1 || true
  docker image rm "$REPO_IMAGE:$GOOD" "$REPO_IMAGE:$BAD" "$REPO_IMAGE:$PINNED_IMG" \
    "$REPO_IMAGE:$BAD_WEB" "$WEB_IMAGE:$GOOD" "$WEB_IMAGE:$BAD" "$WEB_IMAGE:$PINNED_IMG" \
    "$WEB_IMAGE:$BAD_WEB" >/dev/null 2>&1 || true
  rm -rf "$WORK" || true
}
trap cleanup EXIT

echo "== przygotowanie: obraz platformy z repo, certyfikat testowy, pliki środowiska"
docker build -q -f services/platform/Dockerfile -t "$REPO_IMAGE:$GOOD" . >/dev/null
# Zepsuty obraz: bez serwera HTTP (api nie przejdzie healthchecku).
printf 'FROM %s\nUSER root\nRUN rm /app/.venv/bin/uvicorn\nUSER goatcash\n' "$REPO_IMAGE:$GOOD" |
  docker build -q -t "$REPO_IMAGE:$BAD" - >/dev/null
# E12b: obraz panelu z repo pod każdym tagiem wdrożeń platformy; pod tagiem BAD_WEB dobra
# platforma i zepsuty panel (serwer kończy pracę zaraz po starcie).
docker build -q -f apps/web/Dockerfile -t "$WEB_IMAGE:$GOOD" . >/dev/null
docker tag "$WEB_IMAGE:$GOOD" "$WEB_IMAGE:$BAD"
docker tag "$WEB_IMAGE:$GOOD" "$WEB_IMAGE:$PINNED_IMG"
docker tag "$REPO_IMAGE:$GOOD" "$REPO_IMAGE:$BAD_WEB"
printf 'FROM %s\nCMD ["node", "-e", "process.exit(1)"]\n' "$WEB_IMAGE:$GOOD" |
  docker build -q -t "$WEB_IMAGE:$BAD_WEB" - >/dev/null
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
ok "obrazy platformy i panelu $GOOD, zepsute $BAD i $BAD_WEB, certyfikat i pliki .env"

echo "== wdrożenie deploy.sh $GOOD"
"$WORK/compose/deploy.sh" "$GOOD" > "$WORK/deploy1.log" 2>&1 || { tail -40 "$WORK/deploy1.log" >&2; fail "deploy.sh $GOOD"; }
grep -q "test dymny: OK" "$WORK/deploy1.log" || fail "brak testu dymnego w deploy.sh"
grep -q "test dymny panelu: OK" "$WORK/deploy1.log" || fail "brak testu dymnego panelu w deploy.sh"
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

for s in postgres valkey api web ingest worker caddy otel-collector; do
  state="$(docker inspect -f '{{.State.Health.Status}}' "$(dc ps -q "$s")")"
  [ "$state" = healthy ] || fail "usługa $s: $state"
done
ok "healthchecki: postgres, valkey, api, web, ingest, worker, caddy, otel-collector"
# Mózg AI (E21a, ADR-0014 BA-17): osobny krok po wdrożeniu aplikacji, pisze do dziennika własnym
# kontem. Giełda w teście nie odpowiada, więc bez zgód.
brain_up() { "$WORK/compose/brain-up.sh" "$1" > "$WORK/brain.log" 2>&1 || { tail -40 "$WORK/brain.log" >&2; fail "brain-up.sh $1"; }; }
brain_up "$GOOD"
if grep -q "^bez zaliczonego pomiaru " "$WORK/brain.log"; then
  [ -z "$(dc --profile brain ps -q brain)" ] && [ ! -e "$WORK/compose/.brain-tag" ] || fail "mózg ruszył bez zaliczonego pomiaru detektora"
  ok "mózg: bez zaliczonego pomiaru detektora nie rusza"
  echo "$GOOD" > "$WORK/compose/.brain-tag" # dalej test pracy mózgu, jakby pomiar był zaliczony
  brain_up "$GOOD"
else
  grep -q "^dziennik pusty" "$WORK/brain.log" || fail "pierwszy start mózgu bez sprawdzenia dziennika"
fi
BR="$WORK/compose/env/brain-db.env"
[ -f "$BR" ] && [ "$(stat -c %a "$BR")" = 600 ] || fail "deploy.sh nie utworzył env/brain-db.env (600)"
if grep -qF "$(sed -n 's/^PGPASSWORD=//p' "$BR")" "$WORK/deploy1.log" "$WORK/brain.log"; then fail "hasło konta brain w logu wdrożenia"; fi
bdc() { dc --profile brain "$@"; }
state="$(docker inspect -f '{{.State.Health.Status}}' "$(bdc ps -q brain)")"
[ "$state" = healthy ] || fail "usługa brain: $state"
REPLAY="$(bdc exec -T brain python -m goatcash.brain replay)" || fail "mózg: dziennik niezgodny ($REPLAY)"
grep -q "^ZGODNY: " <<<"$REPLAY" || fail "mózg: replay: $REPLAY"
ok "mózg: działa po wdrożeniu, dziennik zgodny"
# Analityk newsów (E21b, BA6): obraz ma budżet 0 USD (W3), więc usługa nie rusza i nie ma konta w bazie.
grep -q "^analiza newsów wyłączona: " "$WORK/brain.log" || fail "brain-up.sh nie zapytał o analizę newsów"
[ -z "$(bdc ps -q --all brain-news)" ] || fail "analityk newsów ruszył bez budżetu"
NR="$WORK/compose/env/news-db.env"
[ -f "$NR" ] && [ "$(stat -c %a "$NR")" = 600 ] || fail "deploy.sh nie utworzył env/news-db.env (600)"
ok "newsy: bez budżetu analityk nie rusza"
# Trwały wyłącznik (workflow brain-switch): następne wdrożenie nie rusza mózgu, po włączeniu wraca.
touch "$WORK/compose/.brain-off"
brain_up "$GOOD"
[ -z "$(bdc ps -q --status running brain)" ] || fail "mózg działa mimo .brain-off"
rm "$WORK/compose/.brain-off"
brain_up "$GOOD"
[ -n "$(bdc ps -q --status running brain)" ] || fail "mózg nie wrócił po usunięciu .brain-off"
ok "mózg: wyłącznik zatrzymuje na stałe, włączenie przywraca pracę"
# E12b: panel przez Caddy (TLS): strona główna z informacją o braku porady, CSP z nonce
# i HSTS; kontener bez uprawnień roota, z systemem plików tylko do odczytu, bez dostępu do
# bazy i Valkey (nie jest w sieci backend) i bez wyjścia do internetu; z api rozmawia przez
# wewnętrzną sieć front.
app_get() { curl -sS -k --max-time 15 --resolve "app.goatcash.app:$PORT:127.0.0.1" "$@"; }
PAGE="$(app_get "https://app.goatcash.app:$PORT/")" || fail "panel: strona główna przez Caddy"
grep -q "To nie jest porada inwestycyjna" <<<"$PAGE" || fail "panel: brak informacji o braku porady"
grep -q "<h1[^>]*>Zrozum rynek kryptowalut" <<<"$PAGE" || fail "panel: brak nagłówka strony głównej"
# Przegląd rynku od poprawek interfejsu 10.12.2026 jest pod /rynek (strona główna: /)
RYNEK="$(app_get "https://app.goatcash.app:$PORT/rynek")" || fail "panel: Przegląd rynku przez Caddy"
grep -q "To nie jest porada inwestycyjna" <<<"$RYNEK" || fail "panel: /rynek bez informacji o braku porady"
grep -q "<h1[^>]*>Przegląd rynku</h1>" <<<"$RYNEK" || fail "panel: brak nagłówka Przegląd rynku"
HEAD="$(app_get -o /dev/null -D - "https://app.goatcash.app:$PORT/" | tr -d '\r' | tr '[:upper:]' '[:lower:]')"
grep -q "^http/[0-9.]* 200" <<<"$HEAD" || fail "panel: kod inny niż 200"
grep -Eq "^content-security-policy: .*script-src 'self' 'nonce-[a-z0-9+/=]+' 'strict-dynamic'" <<<"$HEAD" \
  || fail "panel: brak CSP z nonce"
grep -q "^strict-transport-security: max-age=31536000; includesubdomains" <<<"$HEAD" || fail "panel: brak HSTS"
grep -q "^x-content-type-options: nosniff" <<<"$HEAD" || fail "panel: brak X-Content-Type-Options"
grep -q "^cross-origin-opener-policy: same-origin" <<<"$HEAD" || fail "panel: brak COOP"
grep -q "^cross-origin-resource-policy: same-origin" <<<"$HEAD" || fail "panel: brak CORP"
# drugi audyt E12b, U1: pośrednik (Cloudflare) nie może zmieniać treści strony
grep -Eq "^cache-control: .*no-store.*, no-transform$" <<<"$HEAD" || fail "panel: Cache-Control bez no-transform"
H404="$(app_get -o /dev/null -D - "https://app.goatcash.app:$PORT/nie-ma-takiej-strony" | tr -d '\r' | tr '[:upper:]' '[:lower:]')"
grep -Eq "^cache-control: .*no-transform$" <<<"$H404" || fail "panel: 404 bez no-transform"
if grep -Eq "^(server|x-powered-by):" <<<"$HEAD"; then fail "panel: nagłówek Server albo X-Powered-By"; fi
CODE="$(app_get -o /dev/null -w '%{http_code}' "https://app.goatcash.app:$PORT/metody")"
[ "$CODE" = 200 ] || fail "panel: /metody kod $CODE"
CODE="$(app_get -o /dev/null -w '%{http_code}' "https://app.goatcash.app:$PORT/nie-ma-takiej-strony")"
[ "$CODE" = 404 ] || fail "panel: nieistniejąca strona kod $CODE"
ok "panel przez Caddy: strona główna z informacją o braku porady, CSP z nonce, HSTS, 404"
[ "$(dc exec -T web id -u)" = 10001 ] || fail "web: proces nie działa jako uid 10001"
if dc exec -T web sh -c 'touch /app/proba' 2>/dev/null; then fail "web: system plików do zapisu"; fi
web_node() { dc exec -T web node -e "$1"; }
for host in postgres valkey; do
  out="$(web_node "require('node:dns').lookup('$host', (e) => console.log(e ? 'brak' : 'jest'))")"
  [ "$out" = brak ] || fail "web: widzi usługę $host (powinien być poza siecią backend)"
done
out="$(web_node "fetch('http://api:8000/v1/health').then(async (r) => console.log(r.status, await r.text()))")"
grep -q '^200 .*"status":"ok"' <<<"$out" || fail "web: nie łączy się z api ($out)"
[ -z "$(docker inspect -f '{{range .Config.Env}}{{println .}}{{end}}' "$(dc ps -q web)" | grep -Ei 'PASSWORD|SECRET|TOKEN|DATABASE' || true)" ] \
  || fail "web: zmienne środowiska z sekretami"
# Sieć front jest wewnętrzna: web i api nie mają wyjścia do internetu (połączenie TCP z adresem
# publicznym nie może się udać); z kontenera kolektora (sieć egress) to samo połączenie działa,
# więc test nie przechodzi tylko dlatego, że runner nie ma sieci.
tcp_probe="const s=require('node:net').connect({host:'1.1.1.1',port:443,timeout:4000});s.on('connect',()=>{console.log('jest');process.exit(0)});for(const e of ['error','timeout'])s.on(e,()=>{console.log('brak');process.exit(0)})"
[ "$(web_node "$tcp_probe")" = brak ] || fail "web: ma wyjście do internetu"
out="$(dc exec -T api python -c "
import socket
try:
    socket.create_connection(('1.1.1.1', 443), timeout=4).close(); print('jest')
except OSError:
    print('brak')")"
[ "$out" = brak ] || fail "api: ma wyjście do internetu"
if curl -sS -o /dev/null --max-time 6 https://1.1.1.1/ 2>/dev/null; then
  ok "web i api: bez wyjścia do internetu (runner ma internet, więc wynik jest miarodajny)"
else
  echo "  UWAGA runner bez internetu: brak wyjścia z web i api niepotwierdzony porównaniem"
fi
head -c 1500000 /dev/zero > "$WORK/duze.bin"
CODE="$(app_get -o /dev/null -w '%{http_code}' -X POST -H 'content-type: text/plain' \
  --data-binary "@$WORK/duze.bin" "https://app.goatcash.app:$PORT/laboratorium" || true)"
[ "$CODE" = 413 ] || fail "panel: ciało 1,5 MB nie zostało odrzucone przez Caddy (kod $CODE)"
CODE="$(app_get -o /dev/null -w '%{http_code}' "https://app.goatcash.app:$PORT/zdrowie-panelu")"
[ "$CODE" = 200 ] || fail "panel: /zdrowie-panelu kod $CODE"
ok "web: uid 10001, system plików tylko do odczytu, bez sieci backend i bez sekretów, api osiągalne, limit ciała 1 MB"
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
  OUT="$(dc --profile brain exec -T -e GOATCASH_CHECK_TABLE="$2" "$1" python - <<'PY' 2>&1 || true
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
writer_db_check brain brain_ledger
writer_db_check brain brain_team
ok "ingest, worker i brain: konta goatcash_ingest, goatcash_worker i goatcash_brain (jawne uprawnienia, bez ról grupowych i superużytkownika)"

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

# Logi kontenerów sterownikiem `fluentd` (#139): kolektor je przyjmuje, nie montuje katalogu
# kontenerów Dockera (tam `config.v2.json` z sekretami) i nie działa jako root; `docker logs`
# dalej działa (podwójne logowanie; sprawdzone wyżej logami ingest i worker).
logs=0
for _ in $(seq 1 15); do
  OTELM="$(metrics otel-collector:8888)"
  logs="$(python3 -c 'import sys; print(int(sum(float(l.split()[-1]) for l in sys.stdin if l.startswith("otelcol_receiver_accepted_log_records") and "receiver=\"fluentforward\"" in l)))' <<<"$OTELM")"
  [ "$logs" -gt 0 ] && break
  sleep 2
done
[ "$logs" -gt 0 ] || fail "kolektor nie przyjął logów kontenerów (fluentforward = $logs)"
otel_id="$(dc ps -q otel-collector)"
otel_user="$(docker inspect -f '{{.Config.User}}' "$otel_id")"
case "$otel_user" in "" | 0 | 0:* | root | root:*) fail "kolektor działa jako root ('$otel_user')" ;; esac
otel_mounts="$(docker inspect -f '{{range .Mounts}}{{.Destination}};{{end}}' "$otel_id")"
[ "$otel_mounts" = "/etc/otelcol/collector.yaml;" ] \
  || fail "kolektor montuje coś poza konfiguracją: $otel_mounts"
[ "$(docker inspect -f '{{.HostConfig.LogConfig.Type}}' "$(dc ps -q api)")" = fluentd ] \
  || fail "api nie loguje sterownikiem fluentd"
ok "logi: kolektor przyjął $logs linii (fluentforward), bez roota ('$otel_user') i bez katalogu kontenerów"

# WebSocket /v1/stream (E6-8) na prawdziwym uvicornie z obrazu: pierwsza wiadomość to stan
# zbierania danych (w teście zbieranie wstrzymane, więc „brak danych”, ale ten sam format).
ws_first="$(dc exec -T api python -c "
import asyncio, json, websockets
async def main():
    # adres klienta wymagany (GOATCASH_REQUIRE_CLIENT_IP=1): nagłówek jak od Caddy
    async with websockets.connect('ws://127.0.0.1:8000/v1/stream', additional_headers={'x-goatcash-client-ip': '198.51.100.76'}) as ws:
        print(json.loads(await asyncio.wait_for(ws.recv(), 10))['type'])
asyncio.run(main())
")"
[ "$ws_first" = "data-status" ] || fail "WebSocket /v1/stream: pierwsza wiadomość '$ws_first'"
ok "WebSocket /v1/stream: stan zbierania danych przez uvicorn w obrazie"
# Ta sama droga co produkcja: TLS w Caddy (reverse_proxy z upgrade), adres klienta
# z CF-Connecting-IP jak od Cloudflare (recenzja N1). Certyfikat testowy bez weryfikacji.
ws_caddy="$(uv run -q --frozen python - "$PORT" <<'PY'
import asyncio, json, socket, ssl, sys
import websockets
ctx = ssl.create_default_context()
ctx.check_hostname = False
ctx.verify_mode = ssl.CERT_NONE
async def main() -> None:
    # jak curl --resolve: adres z nazwą (Host i SNI), gniazdo TCP do 127.0.0.1
    sock = socket.create_connection(("127.0.0.1", int(sys.argv[1])), timeout=10)
    async with websockets.connect(
        f"wss://api.goatcash.app:{sys.argv[1]}/v1/stream",
        sock=sock,
        ssl=ctx,
        additional_headers={"CF-Connecting-IP": "198.51.100.77"},
    ) as ws:
        print(json.loads(await asyncio.wait_for(ws.recv(), 10))["type"])
asyncio.run(main())
PY
)" || fail "WebSocket /v1/stream przez Caddy"
[ "$ws_caddy" = "data-status" ] || fail "WebSocket /v1/stream przez Caddy: '$ws_caddy'"
ok "WebSocket /v1/stream przez Caddy (TLS, adres klienta z CF-Connecting-IP)"

# Recenzja wdrożenia web (E12b): zmiana Caddyfile na działającym stosie musi dotrzeć do Caddy
# (plik jest montowany, Caddy ma `admin off`); bez etykiety ze skrótem pliku w compose.yaml
# kolejne wdrożenie zostawiało stary kontener ze starą konfiguracją.
echo "== ponowne wdrożenie ze zmienionym Caddyfile"
CADDY_BEFORE="$(dc ps -q caddy)"
python3 - "$WORK/compose/caddy/Caddyfile" <<'PY'
import pathlib, sys

path = pathlib.Path(sys.argv[1])
text = path.read_text(encoding="utf-8")
marker = 'X-Content-Type-Options "nosniff"'
assert text.count(marker) == 1
path.write_text(text.replace(marker, marker + '\n\t\tX-Goatcash-Test "zmiana"'), encoding="utf-8")
PY
"$WORK/compose/deploy.sh" "$GOOD" > "$WORK/deploy1c.log" 2>&1 || { tail -40 "$WORK/deploy1c.log" >&2; fail "deploy.sh po zmianie Caddyfile"; }
[ "$(dc ps -q caddy)" != "$CADDY_BEFORE" ] || fail "zmiana Caddyfile nie odtworzyła kontenera caddy"
HEAD="$(app_get -o /dev/null -D - "https://app.goatcash.app:$PORT/" | tr -d '\r' | tr '[:upper:]' '[:lower:]')"
grep -q "^x-goatcash-test: zmiana" <<<"$HEAD" || fail "Caddy nie wczytał zmienionego Caddyfile"
CADDY_BEFORE="$(dc ps -q caddy)"
"$WORK/compose/deploy.sh" "$GOOD" > "$WORK/deploy1d.log" 2>&1 || { tail -40 "$WORK/deploy1d.log" >&2; fail "deploy.sh bez zmian"; }
[ "$(dc ps -q caddy)" = "$CADDY_BEFORE" ] || fail "wdrożenie bez zmiany Caddyfile odtworzyło kontener caddy"
ok "zmiana Caddyfile: kolejne wdrożenie odtwarza caddy i nowa konfiguracja działa; bez zmiany kontener zostaje"

# Rozszerzenie 07.12.2026 (G6p2, G10p): logowanie i AI włączane samymi sekretami z SOPS.
# Atrapowe sekrety w formatach dostawców (bez połączenia z Google i Anthropic): deploy.sh dołącza
# compose.login.yaml i compose.ai.yaml, panel łączy się z bazą kontem goatcash_panel (tylko
# tabele Better Auth) przez sieć authdb (bez Valkey) i zapisuje klucz JWKS, API pobiera go
# z panelu siecią front i weryfikuje nim tokeny (bez tokena 401, nie 503 jak bez konfiguracji),
# a dane kont czyta kontem goatcash_users. Usunięcie pliku (tak robi goatcash-render-env po
# usunięciu sekcji z SOPS) wraca do stanu bez logowania i AI. Recenzja wdrożenia logowania:
# R1-R4, R7, R9. „Moje konto” (08.12.2026): poczta konta (compose.mail.yaml, klucz Resend
# w formacie `re_`) tylko razem z logowaniem; klucz tylko w panelu.
echo "== logowanie i AI włączone (atrapowe sekrety w formatach dostawców)"
api_code() { curl -sS -k -o /dev/null -w '%{http_code}' --max-time 15 --resolve "api.goatcash.app:$PORT:127.0.0.1" "https://api.goatcash.app:$PORT$1"; }
nets_of() { docker inspect -f '{{range $k, $v := .NetworkSettings.Networks}}{{$k}} {{end}}' "$(dc ps -q "$1")"; }
env_of() { docker inspect -f '{{range .Config.Env}}{{println .}}{{end}}' "$(dc ps -q "$1")" | sed 's/=.*//'; }
[ "$(api_code /v1/me)" = 503 ] || fail "bez logowania /v1/me powinno dać 503"
grep -q "logowanie Google: wyłączone" "$WORK/deploy1d.log" || fail "deploy.sh: brak komunikatu o wyłączonym logowaniu"
grep -q "funkcje AI na modelu: wyłączone" "$WORK/deploy1d.log" || fail "deploy.sh: brak komunikatu o wyłączonym AI"
for f in users-db panel-db desk-db; do
  F="$WORK/compose/env/$f.env"
  [ -f "$F" ] && [ "$(stat -c %a "$F")" = 600 ] || fail "deploy.sh nie utworzył env/$f.env (600)"
  grep -Eq '^PGPASSWORD=[0-9a-f]{48}$' "$F" || fail "env/$f.env: niepoprawny format"
done
F="$WORK/compose/env/web-auth.env"
[ -f "$F" ] && [ "$(stat -c %a "$F")" = 600 ] || fail "deploy.sh nie utworzył env/web-auth.env (600)"
grep -Eqx 'BETTER_AUTH_SECRET=[0-9a-f]{64}' "$F" || fail "env/web-auth.env: niepoprawny format"
WA_SUM="$(sha256sum "$F")"
F="$WORK/compose/env/api-users.env"
[ "$(stat -c %a "$F")" = 600 ] || fail "env/api-users.env nie ma trybu 600"
[ "$(sed -n 's/^GOATCASH_USERS_DATABASE_PASSWORD=//p' "$F")" = "$(sed -n 's/^PGPASSWORD=//p' "$WORK/compose/env/users-db.env")" ] \
  || fail "env/api-users.env: inne hasło niż env/users-db.env"
F="$WORK/compose/env/api-desk.env"
[ "$(stat -c %a "$F")" = 600 ] || fail "env/api-desk.env nie ma trybu 600"
[ "$(sed -n 's/^GOATCASH_DESK_DATABASE_PASSWORD=//p' "$F")" = "$(sed -n 's/^PGPASSWORD=//p' "$WORK/compose/env/desk-db.env")" ] \
  || fail "env/api-desk.env: inne hasło niż env/desk-db.env"
grep -qx "COMPOSE_FILE=compose.yaml:compose.override.yaml" "$WORK/compose/.env" || fail "deploy.sh: .env bez COMPOSE_FILE"
# R7: sama połowa sekretów albo zły format = wyłączone
GID=123456789012-g3atrapa0123456789.apps.googleusercontent.com
GSEC=GOCSPX-g3atrapa_0123456789abcdef
AKEY=sk-ant-api03-g3atrapa_0123456789abcdef
RKEY=re_atrapa_g3_resend
SKEY='https://mainnet.atrapa-rpc.example/?api-key=atrapa-g3'
(umask 077 && printf 'GOOGLE_CLIENT_ID=%s\nGOOGLE_CLIENT_SECRET=   \n' "$GID" > "$WORK/compose/env/google.env")
(umask 077 && printf 'ANTHROPIC_API_KEY=nie-klucz\n' > "$WORK/compose/env/llm.env")
(umask 077 && printf 'GOATCASH_SOLANA_RPC_URL=http://mainnet.atrapa-rpc.example/?api-key=x\n' > "$WORK/compose/env/solana.env")
# poczta w dobrym formacie, ale bez logowania: zostaje wyłączona
(umask 077 && printf 'RESEND_API_KEY=%s\nGOATCASH_MAIL_FROM=GoatCash <konto@goatcash.app>\n' "$RKEY" > "$WORK/compose/env/mail.env")
"$WORK/compose/deploy.sh" "$GOOD" > "$WORK/deploy1e.log" 2>&1 || { tail -40 "$WORK/deploy1e.log" >&2; fail "deploy.sh z niepełnymi sekretami"; }
grep -q "logowanie Google: wyłączone" "$WORK/deploy1e.log" || fail "niepełne sekrety Google włączyły logowanie"
grep -q "funkcje AI na modelu: wyłączone" "$WORK/deploy1e.log" || fail "zły format klucza włączył AI"
grep -q "konta e-mailem: wyłączone" "$WORK/deploy1e.log" || fail "poczta konta włączona bez logowania"
grep -q "skaner Solana: wyłączony" "$WORK/deploy1e.log" || fail "adres RPC bez https włączył skaner Solana"
ok "niepełne albo źle sformatowane sekrety: logowanie, poczta konta, AI i skaner Solana zostają wyłączone"
(umask 077 && printf 'GOOGLE_CLIENT_ID=%s\nGOOGLE_CLIENT_SECRET=%s\n' "$GID" "$GSEC" > "$WORK/compose/env/google.env")
(umask 077 && printf 'ANTHROPIC_API_KEY=%s\n' "$AKEY" > "$WORK/compose/env/llm.env")
(umask 077 && printf 'GOATCASH_SOLANA_RPC_URL=%s\n' "$SKEY" > "$WORK/compose/env/solana.env")
"$WORK/compose/deploy.sh" "$GOOD" > "$WORK/deploy1f.log" 2>&1 || { tail -40 "$WORK/deploy1f.log" >&2; fail "deploy.sh z logowaniem i AI"; }
grep -q "logowanie Google: włączone" "$WORK/deploy1f.log" || fail "deploy.sh nie włączył logowania"
grep -q "funkcje AI na modelu: włączone" "$WORK/deploy1f.log" || fail "deploy.sh nie włączył AI"
grep -q "konta e-mailem: włączone" "$WORK/deploy1f.log" || fail "deploy.sh nie włączył poczty konta"
grep -q "skaner Solana: włączony" "$WORK/deploy1f.log" || fail "deploy.sh nie włączył skanera Solana"
grep -qx "COMPOSE_FILE=compose.yaml:compose.login.yaml:compose.mail.yaml:compose.ai.yaml:compose.solana.yaml:compose.override.yaml" "$WORK/compose/.env" \
  || fail "deploy.sh: .env bez nakładek ($(cat "$WORK/compose/.env"))"
[ "$(sha256sum "$WORK/compose/env/web-auth.env")" = "$WA_SUM" ] || fail "kolejne wdrożenie zmieniło sekret Better Auth"
for log in "$WORK"/deploy*.log; do
  for secret in "$GSEC" "$AKEY" "$RKEY" "$SKEY" "$(sed -n 's/^BETTER_AUTH_SECRET=//p' "$WORK/compose/env/web-auth.env")" \
    "$(sed -n 's/^PGPASSWORD=//p' "$WORK/compose/env/users-db.env")" "$(sed -n 's/^PGPASSWORD=//p' "$WORK/compose/env/panel-db.env")"; do
    if grep -qF "$secret" "$log"; then fail "sekret w logu wdrożenia $(basename "$log")"; fi
  done
done
[ "$(nets_of web)" = "${PROJECT}_authdb ${PROJECT}_front ${PROJECT}_web-egress " ] || fail "web z logowaniem: sieci $(nets_of web)"
[ "$(nets_of api)" = "${PROJECT}_ai-egress ${PROJECT}_backend ${PROJECT}_front ${PROJECT}_solana-egress " ] \
  || fail "api z AI i skanerem Solana: sieci $(nets_of api)"
[ "$(nets_of worker)" = "${PROJECT}_ai-egress ${PROJECT}_backend " ] || fail "worker z AI: sieci $(nets_of worker)"
# sekrety tylko w swoich usługach
env_of web | grep -qx ANTHROPIC_API_KEY && fail "web ma ANTHROPIC_API_KEY"
env_of web | grep -qx RESEND_API_KEY || fail "web z pocztą konta bez RESEND_API_KEY"
for svc in api worker; do env_of "$svc" | grep -qx RESEND_API_KEY && fail "$svc ma RESEND_API_KEY"; done
app_get "https://app.goatcash.app:$PORT/konto" | grep -q 'data-testid="logowanie-email"' \
  || fail "panel z pocztą konta: brak logowania e-mailem na /konto"
env_of api | grep -Eqx 'BETTER_AUTH_SECRET|GOOGLE_CLIENT_SECRET' && fail "api ma sekret Better Auth albo Google"
env_of worker | grep -Eqx 'BETTER_AUTH_SECRET|GOOGLE_CLIENT_SECRET|GOATCASH_USERS_DATABASE_PASSWORD' && fail "worker ma sekret logowania"
env_of api | grep -qx ANTHROPIC_API_KEY || fail "api z AI bez ANTHROPIC_API_KEY"
env_of worker | grep -qx ANTHROPIC_API_KEY || fail "worker z AI bez ANTHROPIC_API_KEY"
env_of api | grep -qx GOATCASH_SOLANA_RPC_URL || fail "api ze skanerem Solana bez GOATCASH_SOLANA_RPC_URL"
for svc in web worker; do env_of "$svc" | grep -qx GOATCASH_SOLANA_RPC_URL && fail "$svc ma GOATCASH_SOLANA_RPC_URL"; done
# R4: panel widzi Postgres (authdb), ale nie Valkey ani kolektor
for target in valkey:6379 otel-collector:4318; do
  host="${target%%:*}" port="${target##*:}"
  dc exec -T web node -e "const s=require('node:net').connect($port,'$host');s.on('connect',()=>process.exit(1));s.on('error',()=>process.exit(0));setTimeout(()=>process.exit(0),3000)" \
    || fail "web z logowaniem łączy się z $host"
done
JWKS="$(app_get "https://app.goatcash.app:$PORT/api/auth/jwks")" || fail "panel: /api/auth/jwks przez Caddy"
python3 -c 'import json,sys; k=json.load(sys.stdin)["keys"]; assert k and all(x["kty"]=="OKP" and x["crv"]=="Ed25519" and "d" not in x for x in k), k' <<<"$JWKS" \
  || fail "panel: JWKS bez klucza Ed25519 albo z kluczem prywatnym: $JWKS"
dc exec -T api python -c "import urllib.request,sys; sys.exit(0 if urllib.request.urlopen('http://web:3000/api/auth/jwks', timeout=5).status == 200 else 1)" \
  || fail "api nie pobiera JWKS z panelu (http://web:3000/api/auth/jwks)"
dc exec -T api python -c "import os,psycopg; psycopg.connect(os.environ['GOATCASH_USERS_DATABASE_URL'], password=os.environ['GOATCASH_USERS_DATABASE_PASSWORD']).close()" \
  || fail "api nie łączy się kontem goatcash_users"
dc exec -T api python -c "import os; from goatcash.brain.api import DeskScreen; print(DeskScreen.from_url(os.environ['GOATCASH_DESK_DATABASE_URL'], os.environ['GOATCASH_DESK_DATABASE_PASSWORD']).read()['status'])" \
  || fail "api nie czyta ekranu Mózgu AI kontem goatcash_desk"
KEYS="$(dc exec -T postgres psql -U postgres -tAc 'SELECT count(*) FROM jwks')"
[ "$KEYS" -ge 1 ] || fail "panel nie zapisał klucza JWKS w bazie (konto goatcash_panel)"
[ "$(api_code /v1/me)" = 401 ] || fail "z logowaniem /v1/me bez tokena powinno dać 401"
CODE="$(app_get -o /dev/null -w '%{http_code}' -X POST "https://app.goatcash.app:$PORT/api/auth/sign-out")"
[ "$CODE" = 404 ] || fail "panel: POST /api/auth/sign-out kod $CODE (tylko powrót od Google i JWKS)"
ok "logowanie, poczta konta i AI: nakładki, panel kontem goatcash_panel bez Valkey, JWKS w bazie, API 401 i konto goatcash_users, sekrety tylko w swoich usługach i nie w logach"
# R3: rotacja sekretu Better Auth czyści klucze JWKS i sesje; zły plik zatrzymuje wdrożenie
printf 'BETTER_AUTH_SECRET=zly\n' > "$WORK/compose/env/web-auth.env"
if "$WORK/compose/deploy.sh" "$GOOD" > "$WORK/deploy1g.log" 2>&1; then fail "deploy.sh przyjął zły sekret Better Auth"; fi
grep -q "env/web-auth.env: oczekiwana jedna linia" "$WORK/deploy1g.log" || fail "brak komunikatu o złym sekrecie Better Auth"
rm -f "$WORK/compose/env/web-auth.env"
"$WORK/compose/deploy.sh" "$GOOD" > "$WORK/deploy1h.log" 2>&1 || { tail -40 "$WORK/deploy1h.log" >&2; fail "deploy.sh po rotacji sekretu Better Auth"; }
grep -q "sekret Better Auth nowy: klucze JWKS, sesje i stany OAuth usunięte" "$WORK/deploy1h.log" || fail "rotacja sekretu bez czyszczenia JWKS"
JWKS2="$(app_get "https://app.goatcash.app:$PORT/api/auth/jwks")" || fail "panel: JWKS po rotacji sekretu"
[ "$JWKS2" != "$JWKS" ] || fail "po rotacji sekretu panel podaje stary klucz JWKS"
ok "sekret Better Auth: zły plik zatrzymuje wdrożenie, rotacja (rm) daje nowy klucz JWKS i usuwa sesje"
# env/solana.env zostaje w dobrym formacie: bez logowania skaner i tak ma być wyłączony (D2)
rm -f "$WORK/compose/env/google.env" "$WORK/compose/env/llm.env" "$WORK/compose/env/mail.env"
"$WORK/compose/deploy.sh" "$GOOD" > "$WORK/deploy1i.log" 2>&1 || { tail -40 "$WORK/deploy1i.log" >&2; fail "deploy.sh po wyłączeniu logowania i AI"; }
grep -q "logowanie Google: wyłączone" "$WORK/deploy1i.log" || fail "deploy.sh nie wyłączył logowania"
grep -q "funkcje AI na modelu: wyłączone" "$WORK/deploy1i.log" || fail "deploy.sh nie wyłączył AI"
grep -q "konta e-mailem: wyłączone" "$WORK/deploy1i.log" || fail "deploy.sh nie wyłączył poczty konta"
grep -q "skaner Solana: wyłączony" "$WORK/deploy1i.log" || fail "skaner Solana włączony bez logowania"
[ "$(nets_of web)" = "${PROJECT}_front " ] || fail "web bez logowania: sieci $(nets_of web) (tylko front)"
[ "$(nets_of api)" = "${PROJECT}_backend ${PROJECT}_front " ] || fail "api bez AI: sieci $(nets_of api)"
env_of api | grep -qx ANTHROPIC_API_KEY && fail "api bez AI ma ANTHROPIC_API_KEY"
env_of api | grep -qx GOATCASH_SOLANA_RPC_URL && fail "api bez logowania ma GOATCASH_SOLANA_RPC_URL"
grep -qF "$SKEY" "$WORK/deploy1i.log" && fail "adres RPC Solany w logu wdrożenia"
rm -f "$WORK/compose/env/solana.env"
[ "$(api_code /v1/me)" = 503 ] || fail "po wyłączeniu logowania /v1/me powinno dać 503"
ok "wyłączenie: usunięcie sekretów przywraca panel tylko w sieci front, api bez wyjścia i 503 kont"

echo "== rollback: wdrożenie zepsutego obrazu $BAD"
if "$WORK/compose/deploy.sh" "$BAD" > "$WORK/deploy2.log" 2>&1; then fail "deploy.sh zepsutego obrazu zakończył się sukcesem"; fi
grep -q "ROLLBACK do $GOOD" "$WORK/deploy2.log" || { tail -30 "$WORK/deploy2.log" >&2; fail "brak rollbacku"; }
[ "$(cat "$WORK/compose/.image-tag")" = "$GOOD" ] || fail ".image-tag po rollbacku"
running="$(docker inspect -f '{{.Config.Image}}' "$(dc ps -q api)")"
[ "$running" = "$REPO_IMAGE:$GOOD" ] || fail "po rollbacku działa $running"
running="$(docker inspect -f '{{.Config.Image}} {{.State.Status}}' "$(bdc ps -q brain)")"
[ "$running" = "$REPO_IMAGE:$GOOD running" ] || fail "wycofanie aplikacji ruszyło mózg ($running)"
HEALTH="$(curl -fsS -k --resolve "api.goatcash.app:$PORT:127.0.0.1" "https://api.goatcash.app:$PORT/v1/health")" || fail "/v1/health po rollbacku"
grep -q '"status":"ok"' <<<"$HEALTH" || fail "/v1/health po rollbacku: $HEALTH"
ok "zepsuty obraz: deploy.sh kod błędu, automatyczny powrót do $GOOD, /v1/health ok"
# E12b: dobra platforma i zepsuty panel: wdrożenie też musi się cofnąć.
echo "== rollback: wdrożenie zepsutego obrazu panelu $BAD_WEB"
if "$WORK/compose/deploy.sh" "$BAD_WEB" > "$WORK/deploy2w.log" 2>&1; then fail "deploy.sh zepsutego panelu zakończył się sukcesem"; fi
grep -q "ROLLBACK do $GOOD" "$WORK/deploy2w.log" || { tail -30 "$WORK/deploy2w.log" >&2; fail "brak rollbacku panelu"; }
[ "$(cat "$WORK/compose/.image-tag")" = "$GOOD" ] || fail ".image-tag po rollbacku panelu"
running="$(docker inspect -f '{{.Config.Image}}' "$(dc ps -q web)")"
[ "$running" = "$WEB_IMAGE:$GOOD" ] || fail "po rollbacku panelu działa $running"
PAGE="$(app_get "https://app.goatcash.app:$PORT/")" || fail "panel po rollbacku"
grep -q "To nie jest porada inwestycyjna" <<<"$PAGE" || fail "panel po rollbacku: brak strony"
ok "zepsuty panel: deploy.sh kod błędu, automatyczny powrót do $GOOD, panel odpowiada"
# Pod BAD_WEB jest ta sama dobra platforma, więc to zwykła aktualizacja mózgu do nowego obrazu.
brain_up "$BAD_WEB"
grep -Eq "^[0-9TZ:-]+ suma [0-9a-f]{64} dalej $BAD_WEB$" "$WORK/compose/.brain-sums" || fail "mózg: brak sumy po aktualizacji"
running="$(docker inspect -f '{{.Config.Image}} {{.State.Health.Status}}' "$(bdc ps -q brain)")"
[ "$running" = "$REPO_IMAGE:$BAD_WEB healthy" ] || fail "po aktualizacji mózg: $running"
bdc run --rm --no-deps -T brain python -m goatcash.brain replay --checked-to "$(cat "$WORK/compose/.brain-checked")" > "$WORK/replay.log" 2>&1 \
  || { cat "$WORK/replay.log" >&2; fail "mózg: dziennik po aktualizacji"; }
ok "aktualizacja mózgu: stary obraz sprawdził dziennik, nowy pisze dalej"
[ "$(sha256sum "$AR")" = "$AR_SUM" ] || fail "kolejne wdrożenie zmieniło hasło konta api"
[ "$(sha256sum "$IR")" = "$IR_SUM" ] || fail "kolejne wdrożenie zmieniło hasło konta ingest"
[ "$(sha256sum "$WR")" = "$WR_SUM" ] || fail "kolejne wdrożenie zmieniło hasło konta worker"

echo "== nowy serwer: pusty wolumen bazy, odtworzenie z kopii w deploy.sh"
dc --profile brain down >/dev/null 2>&1
docker volume rm "${PROJECT}_pgdata" >/dev/null || fail "usunięcie wolumenu bazy"
# Nowy serwer to też brak env/api-read.env: rola z kopii ma stare hasło, deploy.sh tworzy nowe
# i ensure-api-role.sh ustawia je kontu (recenzja E6, D7).
rm -f "$AR" "$IR" "$WR"
"$WORK/compose/deploy.sh" "$GOOD" > "$WORK/deploy3.log" 2>&1 || { tail -40 "$WORK/deploy3.log" >&2; fail "deploy.sh na pustym wolumenie"; }
[ -e "$WORK/compose/.brain-blocked" ] || fail "odtworzenie z kopii nie zablokowało mózgu do sprawdzenia dziennika"
[ -z "$(bdc ps -q brain)" ] || fail "mózg pracuje na odtworzonej bazie przed sprawdzeniem dziennika"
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
