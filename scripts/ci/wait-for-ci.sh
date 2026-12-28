#!/usr/bin/env bash
# scripts/ci/wait-for-ci.sh SHA: czeka, aż przebieg ci.yml (push na main) dla commitu SHA skończy
# job `ci-ok` (deploy-staging.yml: wdrażamy tylko commit z zielonym CI, czyli z obrazem
# zbudowanym, przeskanowanym i podpisanym w GHCR). Kod 0 tylko przy `ci-ok` = success.
# Nie patrzymy na wynik całego przebiegu: job bramki etapu w toku jest poza ci-ok.
# Wymaga GH_TOKEN (actions: read) i GH_REPO. Limit: WAIT_MAX_SECONDS (domyślnie 12600; 2700
# nie wystarczyło 07.12.2026, gdy G1 na macOS czekała 18 min w kolejce i CI trwało 45 min 45 s;
# 14.12.2026 limit G1 podniesiony do 60 min, CI na main trwało już do 67 min, stąd 75 min;
# 14.12.2026 z bramkami G19a–G19c w macierzy CI trwało 76 min (joby macOS w kolejce do 55 min
# od startu), wdrożenie #332 nie doczekało się zielonego CI, stąd 120 min; 25.12.2026 przebiegi
# ci.yml na main idą jeden po drugim (grupa concurrency bez anulowania), a każdy trwa ok. 85 min
# (grupa macOS „panel”), więc przy scaleniach co 40–60 min przebieg commitu startował do 60 min
# po scaleniu i kończył się 140–160 min po nim; wdrożenia 7d103b1 (#526) i 15839dc odpadały,
# stąd 210 min; w grupie `staging-server` oczekuje najwyżej jedno wdrożenie (nowsze zastępuje
# oczekujące), a przebieg zastąpiony na main kończy się `cancelled` i to czekanie przerywa;
# zapas do timeout-minutes joba deploy pilnuje test w scripts/tests/test_workflows.py).
set -euo pipefail
sha="${1:?Użycie: wait-for-ci.sh SHA}"
deadline=$(( $(date +%s) + ${WAIT_MAX_SECONDS:-12600} ))
while :; do
  run_id="$(gh run list --workflow ci.yml --commit "$sha" --event push --branch main \
    --json databaseId --jq '.[0].databaseId // empty' 2>/dev/null || true)"
  if [ -n "$run_id" ]; then
    result="$(gh api "repos/$GH_REPO/actions/runs/$run_id/jobs?per_page=100" \
      --jq '[.jobs[] | select(.name == "ci-ok")][0] | "\(.status) \(.conclusion)"' 2>/dev/null || true)"
    case "$result" in
      "completed success") echo "CI $run_id: ci-ok = success"; exit 0 ;;
      completed\ *) echo "CI $run_id: ci-ok = ${result#completed }; nie wdrażam"; exit 1 ;;
    esac
  fi
  if [ "$(date +%s)" -ge "$deadline" ]; then
    echo "CI dla $sha nie skończyło się w limicie; nie wdrażam"; exit 1
  fi
  sleep 30
done
