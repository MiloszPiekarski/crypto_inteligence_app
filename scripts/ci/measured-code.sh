#!/usr/bin/env bash
# Czy obraz na serwerze ma ten sam kod Mózgu AI co commit przebiegu? Dowód bramki wskazuje commit
# przebiegu, a pomiar liczy obraz z serwera, więc bez tego starszy obraz dałby dowód cudzego kodu.
# Porównywane są moduły, z których korzystają pomiary (pilnuje test_workflows.py), i wersje
# bibliotek (uv.lock); wersja samego Pythona i systemu w obrazie nie.
# Użycie: measured-code.sh <tag obrazu, sha-…> [commit]
set -euo pipefail

tag="${1:-}"
commit="${2:-${GITHUB_SHA:?brak GITHUB_SHA}}"
if [[ ! "$tag" =~ ^sha-[0-9a-f]{40}$ ]]; then
  echo "nieczytelny tag obrazu na serwerze" >&2
  exit 1
fi
src=services/platform/src/goatcash
modules=(backtest bot_core brain common features ledger marketdata ml signals stream)
if ! git diff --quiet "${tag#sha-}" "$commit" -- "${modules[@]/#/$src/}" uv.lock; then
  echo "serwer ma inny kod niż ten commit: poczekaj na wdrożenie i uruchom pomiar znowu" >&2
  exit 1
fi
echo "obraz $tag: kod pomiaru taki sam jak w $commit"
