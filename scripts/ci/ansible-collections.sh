#!/usr/bin/env bash
# scripts/ci/ansible-collections.sh REQ DEST: kolekcje Ansible z pliku REQ do katalogu DEST.
# Najpierw Galaxy (jak dotąd). Gdy Galaxy jest niedostępne (26.12.2026: HTTP 503 przez kilka
# godzin, G3 padała w każdym PR), te same wersje z pliku REQ z przyrostkiem -git: repozytoria
# ansible-collections na GitHubie przypięte do commitów tagów, z --no-deps (zależności są
# w tym pliku jawnie). Brak pliku -git albo błąd także tej instalacji = błąd.
# Zgodność wersji obu plików: scripts/tests/test_ansible_collections_fallback.py.
set -euo pipefail
req="${1:?Użycie: ansible-collections.sh REQ DEST}"
dest="${2:?Użycie: ansible-collections.sh REQ DEST}"
git_req="${req%.yml}-git.yml"
if ansible-galaxy collection install -r "$req" -p "$dest"; then
  exit 0
fi
if [ ! -f "$git_req" ]; then
  echo "ansible-collections: Galaxy niedostępne, brak zapasowego pliku $git_req" >&2
  exit 1
fi
echo "ansible-collections: Galaxy niedostępne, instaluję te same wersje z $git_req (GitHub)" >&2
ansible-galaxy collection install --no-deps -r "$git_req" -p "$dest"
