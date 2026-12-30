#!/usr/bin/env bash
# deploy.sh TAG: wdrożenie staging na serwerze (roadmapa E3, zakres 7; ADR-0007 pkt 5).
# Uruchamia go deploy-staging.yml przez SSH (Tailscale) w /srv/goatcash/compose.
#   1. zapamiętuje bieżący tag obrazu (do rollbacku);
#   2. usuwa obrazy bez kontenerów i pobiera nowe; pusty wolumen bazy + kopia w repozytorium
#      = odtworzenie z kopii;
#      uruchamia bazę i Valkey, zakłada stanzę pgBackRest (idempotentnie);
#   0. tworzy hasła kont api, ingest, worker, users, panel i learning, jeśli ich nie ma
#      (env/api-read.env, env/ingest-db.env, env/worker-db.env, env/users-db.env,
#      env/panel-db.env, env/learning-db.env) i sekret
#      Better Auth (env/web-auth.env); dołącza nakładki compose.login.yaml, compose.mail.yaml
#      i compose.ai.yaml tylko przy kompletnych sekretach z SOPS (env/google.env, env/mail.env,
#      env/llm.env; rozszerzenie 07.12.2026 i „Moje konto” 08.12.2026, runbook
#      docs/runbooks/logowanie-i-ai-staging.md);
#   3. uruchamia migracje z nowego obrazu (alembic upgrade head, usługa migrate z api.env)
#      i zakłada konta api, ingest, worker, users, panel i learning (ensure-api-role.sh,
#      ensure-writer-role.sh, po migracjach);
#   4. podnosi całość i czeka na healthchecki;
#   5. test dymny: /v1/health i strona główna panelu (E12b) przez Caddy (TLS, nagłówek Host
#      jak z Cloudflare);
#      Mózg AI startuje osobno (brain-up.sh, krok deploy-staging.yml; ADR-0014 BA-17);
#   6. przy błędzie w krokach 4-5: powrót do poprzedniego tagu i kod błędu 1.
# Migracje muszą być wstecznie zgodne (expand/contract): rollback cofa obraz, nie schemat.
# Wyjątek jawny (E12b, recenzja wdrożenia web): wdrożenie, które wprowadza usługę web, nie ma
# do czego wrócić (obrazu goatcash-web pod poprzednim tagiem nie ma w GHCR, a compose.yaml już
# go wymaga). Przy porażce tego wdrożenia naprawa do przodu; rollback wypisuje to wprost.
# Wyjątek jawny (#155, E7, recenzja #165 I2): wdrożenie, które wprowadza ensure-writer-role.sh,
# odbiera kontu goatcash_ingest role grupowe przed startem usług; stary obraz (ingest z SET ROLE
# goatcash_app, brak workera) po rollbacku nie wstanie. Przy porażce tego wdrożenia naprawa do
# przodu (poprawka i nowe wdrożenie), nie ponowne wdrożenie starszego commitu.
# Wyjątek jawny (E11a, rozmowa 06, recenzja procesu uczenia, drobne 6): wdrożenie, które
# wprowadza usługę learning, też nie ma do czego wrócić (stary obraz nie ma
# `goatcash.learning.__main__`, a compose.yaml już wymaga usługi). Naprawa do przodu.
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")"
TAG="${1:?Użycie: deploy.sh sha-<commit>}"
case "$TAG" in sha-[0-9a-f]*) ;; *) echo "Niepoprawny tag obrazu: $TAG"; exit 2 ;; esac
PREV="$(cat .image-tag 2>/dev/null || true)"
PORT="${GOATCASH_HTTPS_PORT:-443}"
# Adresy testu dymnego (E16, ADR-0015): z deploy-hosts.env obok tego skryptu. Staging ma
# api.goatcash.app i app.goatcash.app; produkcja dostaje własny plik z nakładki
# (infra/compose/production/render.py). Odczyt bez wykonywania pliku; tylko jednopoziomowe
# nazwy w goatcash.app (inaczej --resolve i Host w teście dymnym trafiłyby gdzie indziej).
host_from() {
  local v
  v="$(sed -n "s/^$1=//p" deploy-hosts.env 2>/dev/null | tail -n 1)"
  [[ "$v" =~ ^[a-z0-9]([a-z0-9-]*[a-z0-9])?\.goatcash\.app$ ]] || {
    echo "deploy-hosts.env: brak albo zła wartość $1"
    return 1
  }
  printf '%s' "$v"
}
API_HOST="$(host_from API_HOST)" || exit 2
WEB_HOST="$(host_from WEB_HOST)" || exit 2

# Hasła kont goatcash_api (E6, env/api-read.env), goatcash_ingest (#141, env/ingest-db.env)
# i goatcash_worker (E7, env/worker-db.env): powstają na serwerze przy pierwszym wdrożeniu
# (tryb 600, poza repo, poza SOPS i poza rozmową) i zostają między wdrożeniami (rsync pomija
# env/). ensure-api-role.sh i ensure-writer-role.sh ustawiają je kontom przy każdym
# wdrożeniu, więc nowy serwer (nowy plik) albo usunięcie pliku = nowe hasło bez ręcznych
# kroków. Gdy plik SOPS ma sekcję o tej
# nazwie z hasłem [0-9a-f], goatcash-render-env zapisuje ten plik z SOPS i to hasło ma
# pierwszeństwo (hasło spoza [0-9a-f] jest zastępowane losowym).
db_secret() {
  local f="$1" who="$2" pass="" new
  # Odczyt bez wykonywania pliku (sed, nie `.`).
  [ ! -f "$f" ] || pass="$(sed -n 's/^PGPASSWORD=//p' "$f" | head -n 1)"
  case "$pass" in
    "" | *[!0-9a-f]*)
      new="$(openssl rand -hex 24)"
      [ "${#new}" -eq 48 ] || { echo "hasło konta $who: openssl nie wygenerował hasła"; return 1; }
      mkdir -p env
      # rm przed zapisem: istniejący plik tymczasowy zachowałby swój tryb mimo umask (recenzja E6).
      rm -f "$f.tmp"
      (umask 077 && printf 'PGPASSWORD=%s\n' "$new" > "$f.tmp" && mv "$f.tmp" "$f")
      echo "hasło konta $who: utworzone ($f)"
      ;;
  esac
}
db_secret env/api-read.env api
db_secret env/ingest-db.env ingest
db_secret env/worker-db.env worker
# Rozszerzenie 07.12.2026 (G6p2): goatcash_users (API, dane kont) i goatcash_panel (panel,
# tabele Better Auth). Konta powstają przy każdym wdrożeniu, także przy wyłączonym logowaniu
# (nieużywane konto bez uprawnień poza swoją listą), więc włączenie logowania to tylko sekrety.
db_secret env/users-db.env users
db_secret env/panel-db.env panel
# Ekran Mózgu AI (E21b, BA8): API czyta dziennik i dopisuje prośby administratora
db_secret env/desk-db.env desk
# E11a (rozmowa 06): proces uczenia (usługa learning), rola goatcash_learning z migracji 0030
# z logowaniem; konto powstaje przy każdym wdrożeniu, jak users i panel.
db_secret env/learning-db.env learning
# Mózg AI i analityk newsów (ADR-0014 BA-17): konta zakłada brain-up.sh, pliki muszą istnieć dla każdego `compose`.
db_secret env/brain-db.env brain
db_secret env/news-db.env news

# Pliki pochodne (tryb 600, zapis atomowy): API czyta hasło goatcash_users ze zmiennej
# GOATCASH_USERS_DATABASE_PASSWORD (PGPASSWORD w kontenerze api jest hasłem goatcash_api).
private_env() {
  local f="$1" line="$2"
  rm -f "$f.tmp"
  (umask 077 && printf '%s\n' "$line" > "$f.tmp" && mv "$f.tmp" "$f")
}
USERS_PASS="$(sed -n 's/^PGPASSWORD=//p' env/users-db.env | head -n 1)"
private_env env/api-users.env "GOATCASH_USERS_DATABASE_PASSWORD=$USERS_PASS"
unset USERS_PASS
DESK_PASS="$(sed -n 's/^PGPASSWORD=//p' env/desk-db.env | head -n 1)"
private_env env/api-desk.env "GOATCASH_DESK_DATABASE_PASSWORD=$DESK_PASS"
unset DESK_PASS
# Sekret Better Auth (podpis ciasteczek, szyfrowanie tokenów OAuth i klucza JWKS): powstaje na
# serwerze tylko przy braku pliku (pierwsze wdrożenie, nowy serwer, rotacja: rm pliku) i zostaje.
# Plik istniejący, ale zły (pusty po awarii, sekcja `web-auth` w SOPS spoza formatu) zatrzymuje
# wdrożenie zamiast po cichu zmienić sekret (recenzja wdrożenia logowania, R3). Nowy sekret nie
# odszyfruje kluczy JWKS ani nie zweryfikuje ciasteczek z bazy, więc po migracjach te wiersze
# są usuwane (NEW_AUTH_SECRET=1: klucze JWKS, sesje, stany OAuth; wszyscy są wylogowani).
NEW_AUTH_SECRET=0
if [ ! -f env/web-auth.env ]; then
  AUTH_SECRET="$(openssl rand -hex 32)"
  [ "${#AUTH_SECRET}" -eq 64 ] || { echo "sekret Better Auth: openssl nie wygenerował sekretu"; exit 1; }
  private_env env/web-auth.env "BETTER_AUTH_SECRET=$AUTH_SECRET"
  unset AUTH_SECRET
  NEW_AUTH_SECRET=1
  echo "sekret Better Auth: utworzony (env/web-auth.env)"
elif ! grep -Eqx 'BETTER_AUTH_SECRET=[0-9a-f]{64}' env/web-auth.env \
  || [ "$(grep -c . env/web-auth.env)" -ne 1 ]; then
  echo "env/web-auth.env: oczekiwana jedna linia BETTER_AUTH_SECRET=<64 znaki hex>;"
  echo "  rotacja: rm env/web-auth.env i ponowne wdrożenie (docs/runbooks/rotacja-sekretow.md)"
  exit 1
fi

# Nakładki: tylko gdy plik z SOPS ma zmienną w oczekiwanym formacie (ostatnie wystąpienie, jak
# w Compose; odczyt bez wykonywania pliku, wartość nie trafia do logu). Same spacje albo zły
# format = funkcja wyłączona (recenzja wdrożenia logowania, R7).
has_format() {
  local f="$1" v="$2" re="$3" val
  [ -f "$f" ] || return 1
  val="$(sed -n "s/^$v=//p" "$f" | tail -n 1)"
  [[ "$val" =~ $re ]]
}
FILES=(-f compose.yaml)
if has_format env/google.env GOOGLE_CLIENT_ID '^[0-9]+-[a-z0-9]+\.apps\.googleusercontent\.com$' \
  && has_format env/google.env GOOGLE_CLIENT_SECRET '^GOCSPX-[A-Za-z0-9_-]+$'; then
  FILES+=(-f compose.login.yaml)
  echo "logowanie Google: włączone (compose.login.yaml)"
else
  echo "logowanie Google: wyłączone (brak GOOGLE_CLIENT_ID i GOOGLE_CLIENT_SECRET w formacie Google w env/google.env)"
fi
# Poczta konta tylko przy logowaniu (baza kont i sieć web-egress są w compose.login.yaml).
# Reguły klucza i nadawcy takie same jak w panelu (apps/web/lib/poczta.ts; test zgodności
# w apps/web/lib/poczta.test.ts).
if [[ " ${FILES[*]} " == *" compose.login.yaml "* ]] \
  && has_format env/mail.env RESEND_API_KEY '^re_[A-Za-z0-9_]+$' \
  && has_format env/mail.env GOATCASH_MAIL_FROM '^([^<>"]{1,64} <[^[:space:]<>@]+@[^[:space:]<>@]+\.[A-Za-z]{2,}>|[^[:space:]<>@]+@[^[:space:]<>@]+\.[A-Za-z]{2,})$'; then
  FILES+=(-f compose.mail.yaml)
  echo "konta e-mailem: włączone (compose.mail.yaml)"
else
  echo "konta e-mailem: wyłączone (wymaga logowania i env/mail.env z RESEND_API_KEY w formacie re_ oraz GOATCASH_MAIL_FROM)"
fi
if has_format env/llm.env ANTHROPIC_API_KEY '^sk-ant-[A-Za-z0-9_-]+$'; then
  FILES+=(-f compose.ai.yaml)
  echo "funkcje AI na modelu: włączone (compose.ai.yaml)"
else
  echo "funkcje AI na modelu: wyłączone (brak ANTHROPIC_API_KEY w formacie sk-ant- w env/llm.env; szablony i komunikaty)"
fi
# Powiadomienia o sygnałach na Telegram (E19c, ADR-0011): token bota i chat id z SOPS (sekcja
# `telegram`, runbook docs/runbooks/sygnaly-telegram.md); bez nich kolejka powiadomień
# zapełnia się w bazie, ale worker nie ma wyjścia do internetu i nic nie wysyła.
if has_format env/telegram.env GOATCASH_TELEGRAM_BOT_TOKEN '^[0-9]{5,}:[A-Za-z0-9_-]{30,}$' \
  && has_format env/telegram.env GOATCASH_TELEGRAM_CHAT_ID '^-?[0-9]{1,20}$'; then
  FILES+=(-f compose.telegram.yaml)
  echo "powiadomienia Telegram: włączone (compose.telegram.yaml)"
else
  echo "powiadomienia Telegram: wyłączone (brak GOATCASH_TELEGRAM_BOT_TOKEN i GOATCASH_TELEGRAM_CHAT_ID w env/telegram.env)"
fi
# Skaner tokenów Solana (E18, runbook docs/runbooks/skaner-solana.md): adres RPC dostawcy
# z kluczem w zapytaniu (SOPS, sekcja `solana`). Tylko https, sama nazwa hosta i znaki adresu bez
# spacji i cudzysłowów; bez niego API skanu odpowiada 503, a api nie ma wyjścia do internetu.
# Tylko przy logowaniu: skan jest wyłącznie dla zalogowanych, bez logowania API i tak odpowiada
# 503, więc wyjście do internetu i klucz byłyby zbędne (recenzja E18 PR 4, D2).
if [[ " ${FILES[*]} " == *" compose.login.yaml "* ]] \
  && has_format env/solana.env GOATCASH_SOLANA_RPC_URL '^https://[a-z0-9.-]+\.[a-z]{2,}/[A-Za-z0-9._~/?=&-]*$'; then
  FILES+=(-f compose.solana.yaml)
  echo "skaner Solana: włączony (compose.solana.yaml)"
else
  echo "skaner Solana: wyłączony (wymaga logowania i GOATCASH_SOLANA_RPC_URL w formacie https:// w env/solana.env)"
fi
# Alerty i powiadomienia użytkowników (E13, runbook docs/runbooks/alerty-staging.md): tylko przy
# logowaniu (konta i baza kont są w compose.login.yaml) i przy sekcji `alerts` w SOPS z flagą
# i sekretem linków wypisania. Konto bazy goatcash_alerts i jego hasło powstają tylko wtedy:
# bez sekcji wdrożenie niczego nie zmienia (tydzień pomiaru G20a, decyzja rozmowy 01).
ALERTS_ON=0
if [[ " ${FILES[*]} " == *" compose.login.yaml "* ]] \
  && has_format env/alerts.env GOATCASH_ALERTS_ENABLED '^1$' \
  && has_format env/alerts.env GOATCASH_ALERTS_UNSUBSCRIBE_SECRET '^[A-Za-z0-9_-]{32,}$'; then
  ALERTS_ON=1
  FILES+=(-f compose.alerts.yaml)
  db_secret env/alerts-db.env alerts
  ALERTS_PASS="$(sed -n 's/^PGPASSWORD=//p' env/alerts-db.env | head -n 1)"
  private_env env/worker-alerts.env \
    "GOATCASH_ALERTS_DATABASE_URL=postgresql://goatcash_alerts:$ALERTS_PASS@postgres:5432/postgres"
  unset ALERTS_PASS
  echo "alerty użytkowników: włączone (compose.alerts.yaml)"
  if [[ " ${FILES[*]} " == *" compose.mail.yaml "* ]]; then
    FILES+=(-f compose.alerts-mail.yaml)
    echo "alerty e-mailem: włączone (compose.alerts-mail.yaml)"
  fi
else
  echo "alerty użytkowników: wyłączone (wymaga logowania i env/alerts.env z GOATCASH_ALERTS_ENABLED=1 oraz GOATCASH_ALERTS_UNSUBSCRIBE_SECRET)"
fi
# Plik lokalny serwera albo testu (G3: repozytorium kopii w teście); na serwerze go nie ma
# (rsync --delete). Przy jawnym -f Compose sam go nie dołącza (recenzja wdrożenia logowania, R1).
[ ! -f compose.override.yaml ] || FILES+=(-f compose.override.yaml)
# Ręczne komendy `docker compose` w tym katalogu (runbooki, ml-report, agents-report) mają
# widzieć te same pliki co wdrożenie (R8): COMPOSE_FILE w .env, zapis atomowy; rsync go pomija.
compose_file_env() {
  local list="" i
  for ((i = 1; i < ${#FILES[@]}; i += 2)); do list+="${list:+:}${FILES[i]}"; done
  rm -f .env.tmp
  printf 'COMPOSE_FILE=%s\n' "$list" > .env.tmp && mv .env.tmp .env
}
# Od razu: ensure-*.sh wołają `docker compose exec` bez -f, a .env z poprzedniego wdrożenia
# mógłby wskazywać nakładkę z usuniętym plikiem env (Compose przerwałby wtedy każdą komendę).
compose_file_env

# Skrót Caddyfile trafia do etykiety usługi caddy: zmiana pliku odtwarza kontener (Compose nie
# widzi zmiany treści montowanego pliku, a Caddy ma `admin off`).
CADDYFILE_SHA="$(openssl dgst -sha256 -r caddy/Caddyfile | cut -c1-64)"
[ "${#CADDYFILE_SHA}" -eq 64 ] || { echo "skrót Caddyfile: błąd openssl"; exit 1; }
# To samo dla konfiguracji kolektora OTel: poprawka z PR #359 nie weszła, bo kontener działał
# dalej ze starym plikiem („Up 8 days” po wdrożeniu, staging-logs 17.12.2026).
OTEL_SHA="$(openssl dgst -sha256 -r otel/collector.yaml | cut -c1-64)"
[ "${#OTEL_SHA}" -eq 64 ] || { echo "skrót konfiguracji kolektora: błąd openssl"; exit 1; }
compose() {
  GOATCASH_IMAGE_TAG="$1" GOATCASH_CADDYFILE_SHA="$CADDYFILE_SHA" GOATCASH_OTEL_SHA="$OTEL_SHA" \
    docker compose "${FILES[@]}" "${@:2}"
}

smoke_api() {
  local i body
  for i in $(seq 1 30); do
    body="$(curl -fsS --max-time 5 -k --resolve "${API_HOST}:${PORT}:127.0.0.1" \
      "https://${API_HOST}:${PORT}/v1/health" 2>/dev/null || true)"
    if grep -q '"status":"ok"' <<<"$body"; then
      echo "test dymny: OK (próba $i)"
      return 0
    fi
    sleep 2
  done
  echo "test dymny: BŁĄD (/v1/health nie odpowiada ok)"
  return 1
}

# E12b: panel przez Caddy (TLS, nagłówek Host jak z Cloudflare): strona główna z kodem 200
# i stałą informacją o braku porady (F-37). Treść najpierw do zmiennej (pipefail i SIGPIPE).
smoke_web() {
  local i body
  for i in $(seq 1 30); do
    body="$(curl -fsS --max-time 10 -k --resolve "${WEB_HOST}:${PORT}:127.0.0.1" \
      "https://${WEB_HOST}:${PORT}/" 2>/dev/null || true)"
    if grep -q 'To nie jest porada inwestycyjna' <<<"$body"; then
      echo "test dymny panelu: OK (próba $i)"
      return 0
    fi
    sleep 2
  done
  echo "test dymny panelu: BŁĄD (strona główna bez informacji o braku porady)"
  return 1
}

smoke() { smoke_api && smoke_web; }

rollback() {
  if [ -z "$PREV" ]; then
    echo "ROLLBACK: brak poprzedniego tagu (pierwsze wdrożenie); zostawiam stan do diagnozy"
    return 1
  fi
  echo "ROLLBACK do $PREV"
  if ! compose "$PREV" up -d --wait --remove-orphans; then
    echo "ROLLBACK nieudany: brak obrazu albo usługi pod tagiem $PREV (np. pierwsze wdrożenie nowej usługi); naprawa do przodu"
    return 1
  fi
  smoke
}

# Nowy serwer (odtworzenie od zera, F-01): pusty wolumen bazy, a w repozytorium kopii jest
# stanza z kopiami. Wtedy najpierw odtwarzamy bazę z kopii (najnowsza kopia + cały WAL),
# zamiast zakładać pustą bazę (stanza-create i tak odrzuciłby obcą instancję).
restore_if_empty() {
  local pg=(compose "$1" run --rm --no-deps -T --entrypoint)
  if "${pg[@]}" test postgres -s /home/postgres/pgdata/data/PG_VERSION; then return 0; fi
  local info
  info="$("${pg[@]}" pgbackrest postgres --stanza=goatcash --output=json info 2>/dev/null || true)"
  if grep -q '"backup":\[{' <<<"$info"; then
    echo "== pusty wolumen bazy, kopia w repozytorium: odtwarzam z kopii"
    # Cofnięty dziennik mózgu trzeba sprawdzić, zanim ktoś do niego dopisze (ADR-0014 BA-17).
    : > .brain-blocked
    compose "$1" --profile brain stop brain brain-news
    "${pg[@]}" pgbackrest postgres --stanza=goatcash restore
    echo "odtworzenie z kopii: OK"
  else
    echo "== pusty wolumen bazy i brak kopii: nowa baza"
  fi
}

# Po odtworzeniu z kopii Postgres jest „zdrowy”, ale jeszcze odgrywa WAL (tryb recovery);
# stanza-create i migracje wymagają serwera głównego (wdrożenie 45509198812: „are all
# available clusters in recovery?”). Czekamy na koniec odtwarzania, najwyżej 15 min.
wait_primary() {
  local i r
  for i in $(seq 1 180); do
    r="$(compose "$1" exec -T postgres psql -U postgres -tAc "SELECT pg_is_in_recovery()" 2>/dev/null || true)"
    if [ "$r" = f ]; then
      [ "$i" -eq 1 ] || echo "baza poza trybem odtwarzania (po ${i}. próbie)"
      return 0
    fi
    sleep 5
  done
  echo "baza nadal w trybie odtwarzania po 15 min"
  return 1
}

echo "== wdrożenie $TAG (poprzedni: ${PREV:-brak})"
# Test wytrzymałości (soak 24 h, `load-test-staging.yml`, rozmowa 09): restart api psuje
# pomiar, a test dymny niżej biegłby pod obciążeniem (recenzja #517, R4). Główna ochrona to
# okno bez wdrożeń ogłoszone przez rozmowę 01 (zamrożenie scaleń i strażnik anulujący
# deploy-staging; koordynacja.md, „Okna bez wdrożeń”). To druga warstwa: gdy kontener testu
# działa, wdrożenie kończy się wyraźnym błędem, zanim cokolwiek zmieni (bez pobierania obrazów,
# bez restartu); po teście wdraża następne scalenie albo ponowione wdrożenie.
soak_guard() {
  if [ -n "$(docker ps -q --filter 'name=^goatcash-k6-soak$')" ]; then
    echo "trwa test wytrzymałości (kontener goatcash-k6-soak): wdrożenie przerwane, nic nie zmieniono"
    echo "okno bez wdrożeń: koordynacja.md, sekcja Okna bez wdrożeń; po teście ponów wdrożenie"
    return 1
  fi
}
soak_guard
# GOATCASH_SKIP_PULL=1 tylko w teście (obraz zbudowany lokalnie, nie w GHCR).
if [ "${GOATCASH_SKIP_PULL:-0}" != 1 ]; then
  # Przed pobraniem: usunięcie obrazów, których nie używa żaden kontener (stare tagi
  # z poprzednich wdrożeń). Obrazy działającej wersji ($PREV, cel rollbacku) zostają, bo
  # używają ich kontenery; usunięte są w GHCR i Docker Hub, więc da się je pobrać ponownie.
  # Bez tego obrazy każdego wdrożenia zostawały na dysku, aż się zapełnił (deploy-staging
  # 48509465418, 10.12.2026: „no space left on device”; audyt końcowy rozszerzenia).
  # Tylko obrazy: wolumeny (baza, kopie) nietknięte.
  docker image prune --all --force | tail -1
  compose "$TAG" pull --quiet
fi
restore_if_empty "$TAG"
compose "$TAG" up -d --wait postgres valkey
wait_primary "$TAG"
# Nocna kopia (pgBackRest) trzyma blokadę stanzy; wdrożenie w tej samej chwili kończyło się
# „[050] unable to acquire lock” (wdrożenie 49438027426, 15.12.2026). Przy zajętej blokadzie
# czekamy do 15 min (30 × 30 s); każdy inny błąd kończy wdrożenie od razu.
pgbr_wait_lock() {
  local i out
  for i in $(seq 1 30); do
    if out=$(compose "$TAG" exec -T postgres pgbackrest --stanza=goatcash "$@" 2>&1); then
      printf '%s\n' "$out"
      return 0
    fi
    printf '%s\n' "$out"
    case "$out" in
      *"[050]"*) echo "pgBackRest zajęty (nocna kopia?), czekam 30 s ($i/30)" ;;
      *) return 1 ;;
    esac
    sleep 30
  done
  return 1
}
pgbr_wait_lock stanza-create
pgbr_wait_lock check
./ensure-roles.sh "$TAG"
# Migracje jednorazową usługą migrate (api.env, konto postgres, profil tools); api, ingest
# i worker mają własne konta bez uprawnień superużytkownika i bez ról grupowych (E6, #141,
# #155): api tylko odczyt, ingest i worker jawna lista tabel (ensure-writer-role.sh).
compose "$TAG" run --rm --no-deps -T migrate
./ensure-api-role.sh "$TAG"
./ensure-writer-role.sh ingest "$TAG"
./ensure-writer-role.sh worker "$TAG"
./ensure-writer-role.sh users "$TAG"
./ensure-writer-role.sh panel "$TAG"
./ensure-writer-role.sh desk "$TAG"
./ensure-writer-role.sh learning "$TAG"
[ "$ALERTS_ON" != 1 ] || ./ensure-writer-role.sh alerts "$TAG"
if [ "$NEW_AUTH_SECRET" = 1 ]; then
  compose "$TAG" exec -T postgres psql -U postgres -d postgres -v ON_ERROR_STOP=1 -q \
    -c 'BEGIN; DELETE FROM jwks; DELETE FROM session; DELETE FROM verification; COMMIT;'
  echo "sekret Better Auth nowy: klucze JWKS, sesje i stany OAuth usunięte (wszyscy wylogowani)"
fi

if compose "$TAG" up -d --wait --remove-orphans && smoke; then
  echo "$TAG" > .image-tag
  echo "== wdrożono $TAG"
else
  echo "== wdrożenie $TAG nieudane"
  rollback || true
  exit 1
fi
