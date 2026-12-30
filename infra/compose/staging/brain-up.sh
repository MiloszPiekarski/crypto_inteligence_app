#!/usr/bin/env bash
# brain-up.sh TAG: start albo aktualizacja Mózgu AI (usługa brain; ADR-0014 BA-17).
# Osobny krok deploy-staging.yml po testach dymnych aplikacji: jego błąd niczego nie cofa.
#   1. konto bazy goatcash_brain (ensure-writer-role.sh);
#   2. przy każdej zmianie obrazu STARY obraz sprawdza wpisy dziennika od ostatniej sprawdzonej
#      sumy, najwyżej 8 minut. Dzięki temu przy zmianie reguł silnika zostaje mało do policzenia,
#      a nowy obraz i tak nie umie policzyć tamtych decyzji. Niezgodny dziennik = stop i blokada;
#   3. start i czekanie na pierwszy zapisany cykl;
#   4. analityk newsów (usługa brain-news), gdy ma budżet i klucz; jego błąd nie jest błędem mózgu.
#      Stary staje na samym początku, więc bez działającego mózgu nie pracuje.
# Pusty dziennik zaczyna tylko obraz, którego detektor stanu rynku ma zaliczony pomiar
# (ADR-0014 BA-17, BA-19). Bez tego skrypt kończy się sukcesem, a mózg czeka na następne wdrożenie.
# Sprawdzanie ścisłe (mózg stoi i rusza tylko po sprawdzeniu wszystkiego): nowe reguły silnika,
# blokada po niezgodnym dzienniku, nieznany poprzedni obraz (nowy serwer).
# Pliki stanu (deploy-staging.yml ich nie usuwa): .brain-tag (obraz, którym mózg pracował),
# .brain-checked (ostatnia sprawdzona suma), .brain-blocked (dziennik niezgodny), .brain-sums
# (historia sum i obrazów, potrzebna po odtworzeniu bazy z kopii: docs/runbooks/mozg-ai-staging.md),
# .brain-off (trwały wyłącznik z workflow brain-switch: żadne wdrożenie nie ruszy mózgu).
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")"
TAG="${1:?Użycie: brain-up.sh sha-<commit>}"
# Zerwany przebieg wdrożenia mógł zostawić ten skrypt w pracy.
if command -v flock > /dev/null; then
  exec 9> .brain-lock
  flock -w 60 9 || { echo "mózg: brain-up.sh już działa"; exit 1; }
fi
OLD="$(cat .brain-tag 2>/dev/null || true)"
CHECKED="$(cat .brain-checked 2>/dev/null || true)"

compose() { GOATCASH_IMAGE_TAG="$1" docker compose --profile brain "${@:2}"; }
brain() { compose "$1" run --rm --no-deps -T brain timeout "$2" python -m goatcash.brain "${@:3}"; }
# Wyłączony mózg to sukces wdrożenia, nie błąd. Zatrzymanie także tutaj: plik mógł powstać w chwili,
# gdy ten skrypt właśnie startował usługę.
stop_if_off() {
  [ -e .brain-off ] || return 0
  compose "$TAG" stop brain brain-news
  echo "::notice title=Mózg AI wyłączony::plik .brain-off, start obrazu $TAG pominięty (workflow brain-switch, akcja wlacz)"
  exit 0
}
save() { printf '%s\n' "$2" > "$1.tmp" && mv "$1.tmp" "$1"; }
engine() {
  local id
  id="$(brain "$1" 60 engine)" || id=""
  [[ "$id" =~ ^be-[0-9]+-[0-9a-f]{12}$ ]] || { echo "mózg: obraz $1 nie podał wersji silnika" >&2; return 1; }
  printf '%s\n' "$id"
}

stop_if_off
# Od razu, a nie po starcie mózgu: przy każdym wcześniejszym wyjściu stary analityk newsów płaciłby
# dalej według starego budżetu, także po jego wyłączeniu.
compose "$TAG" rm -sf brain-news
./ensure-writer-role.sh brain "$TAG"

strict=0
if [ -z "$OLD" ] || [ -e .brain-blocked ]; then strict=1; fi
if [ "$strict" = 0 ] && [ "$OLD" != "$TAG" ]; then
  old_engine="$(engine "$OLD")"
  new_engine="$(engine "$TAG")"
  if [ "$old_engine" != "$new_engine" ]; then
    strict=1
    echo "mózg: nowe reguły silnika ($old_engine → $new_engine)"
  fi
fi

if [ "$strict" = 1 ] || [ "$OLD" != "$TAG" ]; then
  [ "$strict" = 0 ] || compose "$TAG" stop brain
  args=(--seconds 480)
  [ -z "$CHECKED" ] || args+=(--checked-to "$CHECKED")
  code=0
  out="$(brain "${OLD:-$TAG}" 840 replay "${args[@]}")" || code=$?
  # Najpierw pliki stanu i zatrzymanie, potem wypisywanie: po zerwaniu ssh pierwsze słowo na
  # ekranie kończy skrypt, a wynik sprawdzenia nie może wtedy zginąć (recenzja, N1).
  # Decyduje kod i początek wyniku, nigdy tekst ze środka: może pochodzić z podrobionego wpisu.
  stop=0
  say=""
  line=""
  now="$(date -u +%Y-%m-%dT%H:%M:%SZ)"
  case "$code:$out" in
    4:*) # dziennik pusty
      code=0
      brain "$TAG" 60 detector || code=$?
      case "$code" in
        0) ;;
        5)
          echo "::notice title=Mózg AI czeka::detektor stanu rynku bez zaliczonego pomiaru, start obrazu $TAG wstrzymany"
          exit 0
          ;;
        *)
          echo "mózg: obraz $TAG nie powiedział, czy detektor ma zaliczony pomiar (kod $code)"
          exit 1
          ;;
      esac
      line="$now pusty dalej $TAG"
      echo "$line" >> .brain-sums
      rm -f .brain-blocked
      ;;
    0:* | 3:*)
      sum="$(sed -n 's/^ostatnia suma \([0-9a-f]\{64\}\)$/\1/p' <<<"$out")"
      if [ -z "$sum" ]; then
        stop=1
        say="mózg: replay nie podał sumy, mózg zostaje bez zmian"
      else
        # Kto liczy wpisy po tej sumie: nowy obraz, a po niepełnym sprawdzeniu ścisłym nadal stary.
        next="$TAG"
        if [ "$code$strict" = 31 ]; then
          next="${OLD:-$TAG}"
          stop=1
          say="mózg: dziennik sprawdzony tylko w części, mózg stoi; powtórz ./brain-up.sh $TAG"
        fi
        line="$now suma $sum dalej $next"
        echo "$line" >> .brain-sums
        save .brain-checked "$sum"
        [ "$stop" = 1 ] || rm -f .brain-blocked
      fi
      ;;
    1:"NIEZGODNY: "*)
      : > .brain-blocked
      compose "$TAG" stop brain > /dev/null 2>&1 || true
      stop=1
      say="mózg: dziennik niezgodny, mózg zatrzymany"
      ;;
    *)
      # baza, brak obrazu albo limit czasu: bez zmiany reguł następne wdrożenie sprawdzi to samo
      stop="$strict"
      say="::warning title=Dziennik mózgu niesprawdzony::kod $code (docs/runbooks/mozg-ai-staging.md)"
      ;;
  esac
  printf '%s\n' "$out"
  [ -z "$line" ] || printf '%s\n' "$line"
  [ -z "$say" ] || printf '%s\n' "$say"
  [ "$stop" = 0 ] || exit 1
fi

# Od tej chwili w dzienniku mogą być wpisy nowego obrazu, więc tag zapisujemy przed startem.
stop_if_off
save .brain-tag "$TAG"
code=0
compose "$TAG" up -d --no-deps --wait --wait-timeout 300 brain || code=$?
stop_if_off
[ "$code" = 0 ] || exit "$code"
echo "mózg: działa ($TAG)"

# Analityk newsów (E21b, BA6): o tym, czy ma ruszyć, mówi nowy obraz (budżet W3 i klucz). Każde
# polecenie z `&&`, bo w funkcji wołanej z `||` powłoka nie pilnuje błędów.
news_up() {
  local code=0
  compose "$TAG" run --rm --no-deps -T brain-news timeout 120 python -m goatcash.brain news --check || code=$?
  case "$code" in
    0)
      ./ensure-writer-role.sh news "$TAG" \
        && compose "$TAG" up -d --no-deps --wait --wait-timeout 180 brain-news \
        && echo "newsy: analityk działa"
      ;;
    5) ;;
    *) return 1 ;;
  esac
}
news_up || echo "::warning title=Analityk newsów nie działa::mózg pracuje dalej, bez nowych newsów (docs/runbooks/mozg-ai-staging.md)"
stop_if_off
