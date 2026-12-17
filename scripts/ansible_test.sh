#!/usr/bin/env bash
# make ansible-test (bramka G3 `ansible`): prawdziwy infra/ansible/site.yml na kontenerze
# „jak świeży serwer” (Ubuntu 24.04 z systemd, scripts/tests/fixtures/ansible-host) zamiast
# Molecule (plan E3, PR 10; rozliczenie E3). Wolumen danych to plik na pętli podpięty jako
# /dev/oracleoci/oraclevdb, tak jak w OCI. Sprawdza:
#   1. pierwszy przebieg bez błędów (restart pominięty: --skip-tags reboot);
#   2. drugi przebieg bez zmian (changed=0), bo odtworzenie od zera i ponowne przebiegi
#      muszą być bezpieczne;
#   3. wynik na „serwerze”: ufw (tylko Tailscale i 443 z Cloudflare), wolumen danych, Docker na
#      wolumenie, klucz age 0400 root, sudo deploy tylko dwa skrypty, timery kopii, Lynis 0;
#   4. przypięte odciski kluczy apt (ADR-0007): podmieniony klucz Tailscale albo Dockera
#      zatrzymuje przebieg, a kontrola z cloud-init.yaml.tftpl odrzuca zły klucz.
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/.."
WORK="$(mktemp -d)"
NAME="gc-ansible-test-$$"
IMAGE="goatcash-ansible-host:test"
fail() { echo "  FAIL $*" >&2; exit 1; }
ok() { echo "  PASS $*"; }
cleanup() {
  docker exec "$NAME" sh -c 'swapoff -a; umount /mnt/swaptest; losetup -D' >/dev/null 2>&1 || true
  docker rm -f "$NAME" >/dev/null 2>&1 || true
  rm -rf "$WORK" || true
}
trap cleanup EXIT

echo "== kontener Ubuntu 24.04 z systemd"
# Budowanie z logiem (nie `-q`, które ukrywało błędy apt) i do 3 prób: kopie archiwum Ubuntu
# bywają chwilowo niespójne (PR #350, 16.12.2026: apt-get kod 100 bez treści błędu w logu).
built=""
for attempt in 1 2 3; do
  if docker build -t "$IMAGE" scripts/tests/fixtures/ansible-host >"$WORK/build.log" 2>&1; then
    built=1
    break
  fi
  echo "  budowanie obrazu testowego: próba $attempt nieudana" >&2
  sleep $((attempt * 20))
done
[ -n "$built" ] || { tail -40 "$WORK/build.log" >&2; fail "budowanie obrazu testowego Ubuntu"; }
docker run -d --name "$NAME" --hostname goatcash-staging --privileged --cgroupns=host \
  -v /sys/fs/cgroup:/sys/fs/cgroup:rw "$IMAGE" >/dev/null
state=""
for _ in $(seq 1 30); do
  state="$(docker exec "$NAME" systemctl is-system-running 2>/dev/null || true)"
  case "$state" in running|degraded) break ;; esac
  sleep 2
done
case "$state" in running|degraded) ;; *) fail "systemd w kontenerze: ${state:-brak odpowiedzi}" ;; esac
docker exec "$NAME" sh -c 'truncate -s 3G /data.img && L=$(losetup -f --show /data.img) &&
  mkdir -p /dev/oracleoci && ln -sf "$L" /dev/oracleoci/oraclevdb &&
  truncate -s 1G /swap.img && S=$(losetup -f --show /swap.img) && mkfs.ext4 -q "$S" &&
  mkdir -p /mnt/swaptest && mount "$S" /mnt/swaptest' || fail "wolumen danych i system plików na swap (pętle)"
ok "kontener z systemd ($state), wolumen danych jako /dev/oracleoci/oraclevdb"

# Klucz Tailscale tak jak na serwerze: na OCI wgrywa go cloud-init, Ansible go sprawdza.
TS_KEYRING=/usr/share/keyrings/tailscale-archive-keyring.gpg
curl -fsSL https://pkgs.tailscale.com/stable/ubuntu/noble.noarmor.gpg -o "$WORK/tailscale.gpg"
docker cp "$WORK/tailscale.gpg" "$NAME:$TS_KEYRING" >/dev/null

export ANSIBLE_COLLECTIONS_PATH="$WORK/collections" ANSIBLE_NOCOLOR=1
uv run --frozen ansible-galaxy collection install -r infra/ansible/requirements.yml \
  -p "$WORK/collections" >/dev/null
uv run --frozen ansible-galaxy collection install \
  -r scripts/tests/fixtures/ansible-host/requirements-test.yml -p "$WORK/collections" >/dev/null
cat > "$WORK/inventory.yml" <<EOF
all:
  vars:
    ansible_connection: community.docker.docker
    ansible_user: root
    goatcash_admin_users: [ubuntu, deploy]
  children:
    platform:
      hosts:
        $NAME:
          swap_size_mb: 512
          # Linux nie przyjmuje pliku wymiany na overlayfs kontenera: plik na ext4 z pętli.
          base_swap_file: /mnt/swaptest/swapfile
    executor:
      hosts: {}
EOF
play() {
  (cd infra/ansible && GOATCASH_AGE_KEY_STAGING="wartosc-testowa-nie-klucz" \
    uv run --frozen ansible-playbook -i "$WORK/inventory.yml" site.yml --skip-tags reboot "$@")
}

echo "== przebieg 1: site.yml"
play > "$WORK/run1.log" 2>&1 || { tail -30 "$WORK/run1.log" >&2; fail "pierwszy przebieg site.yml"; }
recap1="$(grep -E "^$NAME +:" "$WORK/run1.log" | tail -1)"
ok "pierwszy przebieg: ${recap1#*: }"

echo "== przebieg 2: bez zmian"
play > "$WORK/run2.log" 2>&1 || { tail -30 "$WORK/run2.log" >&2; fail "drugi przebieg site.yml"; }
recap2="$(grep -E "^$NAME +:" "$WORK/run2.log" | tail -1)"
grep -q 'changed=0 ' <<<"$recap2" || {
  grep -B3 '^changed:' "$WORK/run2.log" | grep '^TASK' >&2
  fail "drugi przebieg zmienia stan: ${recap2#*: }"
}
ok "drugi przebieg: changed=0 (idempotentny)"

echo "== stan serwera testowego"
check() { # opis komenda-w-kontenerze wzorzec
  local out
  out="$(docker exec "$NAME" bash -c "$2" 2>&1 || true)"
  grep -qE "$3" <<<"$out" || { printf '%s\n' "$out" | tail -10 >&2; fail "$1"; }
  ok "$1"
}
check "ufw aktywny, ruch z Tailscale dozwolony" "ufw status" "Status: active"
check "ufw: 443 tylko z zakresów Cloudflare" \
  "ufw status | grep -c '^443/tcp *ALLOW *[0-9]'" "^15$"
check "ufw: brak reguły dla 22 z internetu" "ufw status | grep -cE '^22(/tcp)? ' || true" "^0$"
check "wolumen danych w /srv/goatcash (ext4, etykieta goatcash-data)" \
  "findmnt -n -o FSTYPE,LABEL /srv/goatcash" "^ext4 +goatcash-data$"
check "Docker działa, dane na wolumenie" \
  "systemctl is-active docker && docker info --format '{{.DockerRootDir}}'" "/srv/goatcash/docker"
check "klucz age: 0400 root" "stat -c '%a %U' /etc/goatcash/age.key" "^400 root$"
check "katalog modeli ML: deploy, 0755 (E8)" \
  "stat -c '%a %U' /srv/goatcash/models/ml_forecaster" "^755 deploy$"
check "katalog modeli sygnałów: deploy, 0755 (E19)" \
  "stat -c '%a %U' /srv/goatcash/models/signals" "^755 deploy$"
check "deploy: sudo tylko render-env i Lynis" "sudo -l -U deploy | grep -c NOPASSWD" "^2$"
check "timery kopii (pełna i przyrostowa)" \
  "systemctl is-enabled goatcash-backup-full.timer goatcash-backup-incr.timer | tr '\n' ' '" "^enabled enabled"
check "plik wymiany aktywny" "swapon --show=NAME --noheadings" "^/mnt/swaptest/swapfile$"
check "SSH: bez logowania roota i haseł" "sshd -T | grep -E '^(permitrootlogin|passwordauthentication) '" \
  "passwordauthentication no"
check "aktualizacje bezpieczeństwa co godzinę (timery apt)" \
  "systemctl show -p TimersCalendar apt-daily-upgrade.timer" 'OnCalendar=\*-\*-\* \*:00:00'
check "restart w nocy po aktualizacjach jądra (03:30)" \
  "apt-config dump | grep Automatic-Reboot-Time" '"03:30"'
check "Lynis: 0 ostrzeżeń" "/usr/local/bin/goatcash-lynis | tail -1" "^Lynis: 0 warnings"
check "klucz Docker dla apt: przypięty odcisk" \
  "goatcash-key-fingerprint /etc/apt/keyrings/docker.asc" "^9DC858229FC7DD38854AE2D88D81803C0EBFCD88$"
check "klucz Tailscale: przypięty odcisk" \
  "goatcash-key-fingerprint $TS_KEYRING" "^2596A99EAAB33821893C0A79458CA832957F5868$"
check "źródło apt Tailscale ze stałej treści" "grep -c '^deb \\[signed-by=$TS_KEYRING\\] https://pkgs.tailscale.com/stable/ubuntu noble main$' /etc/apt/sources.list.d/tailscale.list" "^1$"

echo "== podmienione klucze repozytoriów"
docker exec "$NAME" cp /etc/apt/keyrings/docker.asc /root/docker.asc
docker exec "$NAME" cp /root/docker.asc "$TS_KEYRING"
if play --tags klucze > "$WORK/run3.log" 2>&1; then fail "przebieg z podmienionym kluczem Tailscale przeszedł"; fi
grep -q "Klucz repozytorium Tailscale ma inny odcisk" "$WORK/run3.log" || { tail -20 "$WORK/run3.log" >&2; fail "brak błędu odcisku Tailscale"; }
ok "podmieniony klucz Tailscale: przebieg zatrzymany"
docker cp "$WORK/tailscale.gpg" "$NAME:$TS_KEYRING" >/dev/null
docker cp "$WORK/tailscale.gpg" "$NAME:/etc/apt/keyrings/docker.asc.pobrany" >/dev/null
if play --tags klucze > "$WORK/run4.log" 2>&1; then fail "przebieg z podmienionym kluczem Docker przeszedł"; fi
grep -q "Klucz repozytorium Docker ma inny odcisk" "$WORK/run4.log" || { tail -20 "$WORK/run4.log" >&2; fail "brak błędu odcisku Docker"; }
check "podmieniony klucz Docker: przebieg zatrzymany, apt dalej ma sprawdzony klucz" \
  "goatcash-key-fingerprint /etc/apt/keyrings/docker.asc" "^9DC858229FC7DD38854AE2D88D81803C0EBFCD88$"

echo "== kontrola klucza Tailscale z cloud-init"
uv run --frozen python - infra/terraform/oci/cloud-init.yaml.tftpl > "$WORK/ci-check.sh" <<'PY'
import sys, yaml
runcmd = yaml.safe_load(open(sys.argv[1], encoding="utf-8"))["runcmd"]
print(next(c for c in runcmd if isinstance(c, str) and "--show-keys" in c))
PY
docker cp "$WORK/ci-check.sh" "$NAME:/root/ci-check.sh" >/dev/null
check "cloud-init: dobry klucz przyjęty" "sh /root/ci-check.sh && echo PRZYJETY" "^PRZYJETY$"
docker exec "$NAME" cp /root/docker.asc "$TS_KEYRING"
check "cloud-init: zły klucz odrzucony i usunięty" \
  "sh /root/ci-check.sh; echo kod=\$?; test -e $TS_KEYRING || echo USUNIETY" "kod=1"
check "cloud-init: zły klucz usunięty z dysku" "test -e $TS_KEYRING || echo USUNIETY" "^USUNIETY$"
echo "ansible-test: OK"
