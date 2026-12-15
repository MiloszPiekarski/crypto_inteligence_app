#!/usr/bin/env bash
# scripts/ci/wait-for-ci.sh SHA: czeka, aż przebieg ci.yml (push na main) dla commitu SHA skończy
# job `ci-ok` (deploy-staging.yml: wdrażamy tylko commit z zielonym CI, czyli z obrazem
# zbudowanym, przeskanowanym i podpisanym w GHCR). Kod 0 tylko przy `ci-ok` = success.
# Nie patrzymy na wynik całego przebiegu: job bramki etapu w toku jest poza ci-ok.
# Wymaga GH_TOKEN (actions: read) i GH_REPO. Limit: WAIT_MAX_SECONDS (domyślnie 7200; 2700
# nie wystarczyło 07.12.2026, gdy G1 na macOS czekała 18 min w kolejce i CI trwało 45 min 45 s;
# 14.12.2026 limit G1 podniesiony do 60 min, CI na main trwało już do 67 min, stąd 75 min;
# 14.12.2026 z bramkami G19a–G19c w macierzy CI trwało 76 min (joby macOS w kolejce do 55 min
# od startu), wdrożenie #332 nie doczekało się zielonego CI, stąd 120 min;
# zapas do timeout-minutes joba deploy pilnuje test w scripts/tests/test_workflows.py).
set -euo pipefail
sha="${1:?Użycie: wait-for-ci.sh SHA}"
deadline=$(( $(date +%s) + ${WAIT_MAX_SECONDS:-7200} ))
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
