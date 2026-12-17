#!/usr/bin/env bash
# scripts/ci/zmiany.sh: które joby CI potrzebne w tym przebiegu (ADR-0008, punkt 7).
# W PR (EVENT=pull_request, BASE = commit bazy) patrzy na zmienione pliki:
# - obrazy (build i Trivy amd64 i arm64): tylko przy zmianie Dockerfile, .dockerignore,
#   pyproject.toml, uv.lock, zależności Node (package.json, pnpm-lock.yaml,
#   pnpm-workspace.yaml; obraz panelu, E12b), konfiguracji budowania panelu albo ci.yml;
# - macOS (bramki z bash 3.2 i narzędziami BSD): w PR nigdy, chyba że PR ma etykietę `macos`
#   (FORCE_MACOS=true); decyzja właściciela 16.12.2026 („zrób bramki macOS tylko na main”):
#   17 zadań macOS w każdym PR blokowało kolejkę runnerów i wdrożenia staging.
# Na main, przy ręcznym uruchomieniu i przy każdym błędzie: wszystko (bezpieczna strona).
# Wynik w $GITHUB_OUTPUT: obrazy=true|false, systemy=<lista JSON systemów bramek>.
set -euo pipefail

obrazy=true
macos=true
if [ "${EVENT:-}" = "pull_request" ]; then
  files="$(git diff --name-only "${BASE:?brak BASE (commit bazy PR)}" HEAD)"
  obrazy=false
  macos=false
  while IFS= read -r f; do
    case "$f" in
      Dockerfile | */Dockerfile | .dockerignore | */.dockerignore | *.dockerignore | pyproject.toml | */pyproject.toml | uv.lock | .github/workflows/ci.yml)
        obrazy=true
        ;;
      package.json | */package.json | pnpm-lock.yaml | pnpm-workspace.yaml | apps/web/next.config.ts)
        obrazy=true
        ;;
    esac
  done <<<"$files"
  if [ "${FORCE_MACOS:-false}" = true ]; then
    macos=true
  fi
fi

if [ "$macos" = true ]; then
  systemy='["ubuntu-latest","macos-15"]'
else
  systemy='["ubuntu-latest"]'
fi
out="${GITHUB_OUTPUT:?brak GITHUB_OUTPUT}"
{
  echo "obrazy=$obrazy"
  echo "systemy=$systemy"
} >>"$out"
echo "obrazy: $obrazy, bramki na: $systemy"
