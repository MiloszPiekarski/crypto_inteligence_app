#!/usr/bin/env bash
# install-model.sh < (SHA-256 manifestu + tar): instalacja artefaktu modelu ML (E8, agent
# ml_forecaster) na wolumenie serwera. Uruchamia go workflow ml-model.yml przez SSH (Tailscale)
# jako deploy, w /srv/goatcash/compose, stałym poleceniem zdalnym (bez argumentów): na stdin
# pierwsza linia to pełny SHA-256 manifestu (przypięcie z repo), potem tar z plikami (pliki
# tekstowe LightGBM + manifest.json).
#   1. SHA-256: dokładnie 64 znaki [0-9a-f] (czytane najwyżej 65 bajtów); katalog artefaktu to
#      jego pierwsze 16 znaków (identyfikator); nic innego nie trafia do ścieżki;
#   2. archiwum najwyżej MAX_BYTES (bez zapełnienia dysku z bazą), rozpakowane do katalogu
#      tymczasowego obok docelowego (ten sam system plików); tylko 9 oczekiwanych plików
#      zwykłych (manifest.json, direction.txt, q05…q95.txt), bez katalogów i dowiązań;
#   3. weryfikacja w jednorazowym kontenerze worker (ten sam obraz, który go użyje):
#      `python -m goatcash.agents ml-check` sprawdza pełny SHA-256 manifestu i SHA-256 plików;
#   4. atomowe przeniesienie do models/ml_forecaster/<id> (`mv -T`, GNU; istniejący artefakt zostaje
#      bez zmian: ten sam skrót = ta sama treść; strumień jest wtedy tylko odczytany do końca);
#   5. restart workera tylko wtedy, gdy obraz przypina dokładnie ten artefakt
#      (config/ml_forecaster.json) i przypięty artefakt przechodzi ml-check; inaczej komunikat
#      z powodem (agent czeka na przypięcie albo wdrożenie).
# Nie usuwa innych artefaktów (wycofanie = przypięcie poprzedniego artefaktu w repo).
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")"

MAX_BYTES="${GOATCASH_MODEL_MAX_BYTES:-$((256 * 1024 * 1024))}"
[[ "$MAX_BYTES" =~ ^[0-9]{1,12}$ ]] || { echo "BŁĄD: zły GOATCASH_MODEL_MAX_BYTES" >&2; exit 1; }
# Pierwsza linia stdin (read czyta z potoku bajt po bajcie, reszta zostaje dla tar);
# -n 65: dłuższa linia nie jest czytana w całości i nie przechodzi wzorca.
SHA=""
IFS= read -r -n 65 SHA || true
if ! [[ "$SHA" =~ ^[0-9a-f]{64}$ ]]; then
  echo "BŁĄD: zły SHA-256 manifestu (oczekiwane 64 znaki 0-9a-f): '${SHA:0:80}'" >&2
  exit 2
fi
ID="${SHA:0:16}"
ROOT="${GOATCASH_MODELS_DIR:-../models}/ml_forecaster"
[ -d "$ROOT" ] || { echo "BŁĄD: brak katalogu $ROOT (rola Ansible goatcash)" >&2; exit 1; }
TAG="$(cat .image-tag)"
dc() { GOATCASH_IMAGE_TAG="$TAG" docker compose "$@"; }
EXPECTED=(direction.txt manifest.json q05.txt q10.txt q25.txt q50.txt q75.txt q90.txt q95.txt)

if [ -e "$ROOT/$ID" ]; then
  # Reszta strumienia do końca: bez tego nadawca dostaje SIGPIPE (pipefail = czerwony przebieg).
  cat >/dev/null
  echo "install-model: artefakt $ID już jest w $ROOT"
else
  TMP="$(mktemp -d "$ROOT/.incoming.XXXXXX")"
  trap 'rm -rf "$TMP"' EXIT
  mkdir "$TMP/$ID"
  # Limit rozmiaru: o bajt więcej niż MAX_BYTES = archiwum odrzucone przed rozpakowaniem.
  head -c $((MAX_BYTES + 1)) > "$TMP/archive.tar"
  if [ "$(($(wc -c < "$TMP/archive.tar")))" -gt "$MAX_BYTES" ]; then
    echo "BŁĄD: archiwum większe niż $MAX_BYTES bajtów" >&2
    exit 1
  fi
  tar --no-same-owner --no-same-permissions -xf "$TMP/archive.tar" -C "$TMP/$ID"
  rm -f "$TMP/archive.tar"
  if [ -n "$(find "$TMP/$ID" -mindepth 1 ! -type f -print -quit)" ]; then
    echo "BŁĄD: archiwum zawiera katalogi albo dowiązania" >&2
    exit 1
  fi
  # Dokładnie oczekiwane nazwy: każda jest plikiem zwykłym i nic poza nimi.
  for f in "${EXPECTED[@]}"; do
    [ -f "$TMP/$ID/$f" ] || { echo "BŁĄD: brak pliku artefaktu $f" >&2; exit 1; }
  done
  COUNT="$(($(find "$TMP/$ID" -mindepth 1 -print0 | tr -cd '\0' | wc -c)))"
  if [ "$COUNT" -ne "${#EXPECTED[@]}" ]; then
    echo "BŁĄD: archiwum ma $COUNT plików, oczekiwane ${#EXPECTED[@]}: ${EXPECTED[*]}" >&2
    exit 1
  fi
  # Kontener działa jako goatcash (uid 10001), nie deploy: katalog montowany jako /incoming
  # (mktemp tworzy go z 0700) i artefakt muszą być czytelne dla innych.
  chmod 0755 "$TMP" "$TMP/$ID"
  chmod 0644 "$TMP/$ID"/*
  dc run --rm --no-deps -T -v "$(cd "$TMP" && pwd -P):/incoming:ro" worker \
    python -m goatcash.agents ml-check --dir /incoming --id "$SHA"
  # GNU mv (serwer): -T, czyli nigdy do środka katalogu, który pojawiłby się w międzyczasie.
  # BSD mv (testy na macOS) nie ma -T; tam samo przeniesienie (grupa współbieżności w CI).
  if mv --version >/dev/null 2>&1; then
    mv -T "$TMP/$ID" "$ROOT/$ID"
  else
    mv "$TMP/$ID" "$ROOT/$ID"
  fi
  echo "install-model: artefakt $ID zainstalowany w $ROOT"
fi

# Ten sam artefakt widziany przez worker na zamontowanym wolumenie.
dc run --rm --no-deps -T worker python -m goatcash.agents ml-check --id "$SHA"
# Restart tylko dla artefaktu przypiętego w obrazie (ten sam pełny SHA-256).
PINNED="$(dc run --rm --no-deps -T worker python -c \
  'from goatcash.agents.api import load_ml_config; print(load_ml_config().manifest_sha256 or "")' \
  | tr -d '\r' | tail -n 1)"
if [ "$PINNED" != "$SHA" ]; then
  echo "install-model: obraz przypina '${PINNED:-brak}', nie $SHA (config/ml_forecaster.json);" \
    "worker bez restartu, agent ml_forecaster czeka na wdrożenie przypięcia"
  exit 0
fi
dc run --rm --no-deps -T worker python -m goatcash.agents ml-check
dc restart worker
echo "install-model: worker zrestartowany, agent ml_forecaster z artefaktem $ID"
