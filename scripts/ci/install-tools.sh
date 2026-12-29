#!/usr/bin/env bash
# scripts/ci/install-tools.sh KATALOG: instaluje narzędzia bramek do KATALOG/bin
# w przypiętych wersjach, sprawdzając sumy SHA-256 (Linux x64 i macOS arm64).
# Sumy pochodzą z plików checksums wydawców (gitleaks, sops, actionlint, hadolint; od E3:
# terraform (SHA256SUMS HashiCorp), tflint (checksums.txt), trivy (trivy_*_checksums.txt);
# od E15: syft (syft_*_checksums.txt, SBOM), toxiproxy (checksums.txt, testy degradacji),
# k6 (k6-v*-checksums.txt, test obciążeniowy));
# dla age, shellcheck i zizmor (bez pliku sum; age ma tylko dowody .proof) z pierwszego
# pobrania 22.11.2026. Każda suma musi mieć 64 znaki i być sprawdzona w trybie --strict.
set -euo pipefail
# Ścieżka bezwzględna: skrypt robi `cd` do KATALOG, więc ścieżka względna (np. `.tools`
# z `make tools`) wskazywałaby potem w złe miejsce.
dest="$(mkdir -p "${1:?Użycie: install-tools.sh KATALOG}/bin" && cd "$1" && pwd)"
cd "$dest"
case "$(uname -s)-$(uname -m)" in
  Linux-x86_64)
    gl=gitleaks_8.30.1_linux_x64.tar.gz;          gl_sha=551f6fc83ea457d62a0d98237cbad105af8d557003051f41f3e7ca7b3f2470eb
    so=sops-v3.13.3.linux.amd64;                  so_sha=e5bec3346a873ae91d871550f3e698c1aad962aff462a080e40f25fde17fef6b
    ag=age-v1.3.2-linux-amd64.tar.gz;             ag_sha=cbe24006683f8eb669266162894b9a522a1af52f2665fbc63a4bb032ed26ac10
    sc=shellcheck-v0.11.0.linux.x86_64.tar.xz;    sc_sha=8c3be12b05d5c177a04c29e3c78ce89ac86f1595681cab149b65b97c4e227198
    hd=hadolint-linux-x86_64;                     hd_sha=6bf226944684f56c84dd014e8b979d27425c0148f61b3bd99bcc6f39e9dc5a47
    al=actionlint_1.7.12_linux_amd64.tar.gz;      al_sha=8aca8db96f1b94770f1b0d72b6dddcb1ebb8123cb3712530b08cc387b349a3d8
    zz=zizmor-x86_64-unknown-linux-gnu.tar.gz;    zz_sha=bb110cc765eca9cd7efb2e284a956be5974c60027b0970f16397d86208a9957b
    tf=terraform_1.17.2_linux_amd64.zip;          tf_sha=e6f16b2f0b137ee5729caa8c4e79a3bae4ee261acd198a1fcfa8584a6296605b
    tl=tflint_linux_amd64.zip;                    tl_sha=d4c545ed2e29d6338604b586f34f544f380f70f243aa72f7b484713835eaec61
    tv=trivy_0.76.1_Linux-64bit.tar.gz;           tv_sha=c7cbe3137fb8a48a17574bede3dd6beb16742d1e9772929940fc90082c39d9c0
    sy=syft_1.57.2_linux_amd64.tar.gz;            sy_sha=ad92bd3ec1b94a3df01d4d0aec199afa9c42b72e86da436ff5f837914d32706b
    tx=toxiproxy-server-linux-amd64;              tx_sha=bf529e8bb9a05cd293f45a3f1d0aa66ff9469680dcdca7e0ebeae21f1b83de89
    k6="k6-v2.3.0-linux-amd64.tar.gz";            k6_sha=39c3117b6af817592dcd0ce4242105c0a7af10948c2a425306f0be8f7a8a8ab1
    ;;
  Darwin-arm64)
    gl=gitleaks_8.30.1_darwin_arm64.tar.gz;       gl_sha=b40ab0ae55c505963e365f271a8d3846efbc170aa17f2607f13df610a9aeb6a5
    so=sops-v3.13.3.darwin.arm64;                 so_sha=b97c0d434aab577dc40310e8d22ff9e45eef4c80638ab978daae9b4681c59286
    ag=age-v1.3.2-darwin-arm64.tar.gz;            ag_sha=e2020b073c44f692685a24d6abc378817eb81ffaaf49fd0531ef8565f767f2f5
    sc=shellcheck-v0.11.0.darwin.aarch64.tar.xz;  sc_sha=56affdd8de5527894dca6dc3d7e0a99a873b0f004d7aabc30ae407d3f48b0a79
    hd=hadolint-macos-arm64;                      hd_sha=3625e2e9f43dcfe7bd38738a5f5520ed50ce39ed28485266e6803dd7bc197b10
    al=actionlint_1.7.12_darwin_arm64.tar.gz;     al_sha=aba9ced2dee8d27fecca3dc7feb1a7f9a52caefa1eb46f3271ea66b6e0e6953f
    zz=zizmor-aarch64-apple-darwin.tar.gz;        zz_sha=6efed18c4539a663fd3c851a2be9533fd8456c4e646d9416206da059154a0d3c
    tf=terraform_1.17.2_darwin_arm64.zip;         tf_sha=da0c7ef278a911347862758e7573a5907365e66485c2637cf5c217c5e227992e
    tl=tflint_darwin_arm64.zip;                   tl_sha=5a71c63481ba56760864298011fdb7317a9ae80a0bbaeceefa35883c7f62ac71
    tv=trivy_0.76.1_macOS-ARM64.tar.gz;           tv_sha=11a9b6cd2752011b54f01ea4bd0dbfa9f0c41dc6538d5a3f9d23955f471bf4e5
    sy=syft_1.57.2_darwin_arm64.tar.gz;           sy_sha=38afbcc03a9d9afac2d7572432fd2c435e051e03930582ea90f4710ffb515224
    tx=toxiproxy-server-darwin-arm64;             tx_sha=21e5d0cbfc4af6e9967f617ee7a1645fa26181220fee3961630311a8de14705c
    k6="k6-v2.3.0-macos-arm64.zip";               k6_sha=b2417a3038edc5fe81dc178a889237724b595c5c9cfed875822008e46e862c7d
    ;;
  *) echo "Nieobsługiwany system: $(uname -s)-$(uname -m)"; exit 1 ;;
esac
gh=https://github.com
# Ponowienia przy chwilowych błędach GitHub Releases (np. 403/5xx w CI, zgłoszenie #25);
# przy porażce komunikat z adresem pliku. Sumy SHA-256 niżej i tak sprawdzają zawartość.
# Bez stałego odstępu przerwy rosną (1, 2, 4 … 32 s, razem ok. minuty): 28.12.2026 trzy próby
# co 3 s dwa razy nie przeczekały awarii (DNS, 403) i zatrzymały scalenie oraz wdrożenie.
fetch() {
  curl -sSfL --retry 6 --retry-all-errors -o "$1" "$2" ||
    { echo "Nie udało się pobrać: $2" >&2; exit 1; }
}
fetch "$gl" "$gh/gitleaks/gitleaks/releases/download/v8.30.1/$gl"
fetch "$so" "$gh/getsops/sops/releases/download/v3.13.3/$so"
fetch "$ag" "$gh/FiloSottile/age/releases/download/v1.3.2/$ag"
fetch "$sc" "$gh/koalaman/shellcheck/releases/download/v0.11.0/$sc"
fetch "$hd" "$gh/hadolint/hadolint/releases/download/v2.14.0/$hd"
fetch "$al" "$gh/rhysd/actionlint/releases/download/v1.7.12/$al"
fetch "$zz" "$gh/zizmorcore/zizmor/releases/download/v1.32.0/$zz"
fetch "$tf" "https://releases.hashicorp.com/terraform/1.17.2/$tf"
fetch "$tl" "$gh/terraform-linters/tflint/releases/download/v0.65.0/$tl"
fetch "$tv" "$gh/aquasecurity/trivy/releases/download/v0.76.1/$tv"
fetch "$sy" "$gh/anchore/syft/releases/download/v1.57.2/$sy"
fetch "$tx" "$gh/Shopify/toxiproxy/releases/download/v2.13.0/$tx"
fetch "$k6" "$gh/grafana/k6/releases/download/v2.3.0/$k6"
for h in "$gl_sha" "$so_sha" "$ag_sha" "$sc_sha" "$hd_sha" "$al_sha" "$zz_sha" \
         "$tf_sha" "$tl_sha" "$tv_sha" "$sy_sha" "$tx_sha" "$k6_sha"; do
  [ "${#h}" -eq 64 ] || { echo "Niepoprawna suma SHA-256: '$h'"; exit 1; }
done
# --strict: wiersz z pustą lub uciętą sumą to błąd, a nie ostrzeżenie z kodem 0.
sum() { if command -v sha256sum >/dev/null; then sha256sum --strict -c -; else shasum -a 256 --strict -c -; fi; }
printf '%s  %s\n' "$gl_sha" "$gl" "$so_sha" "$so" "$ag_sha" "$ag" "$sc_sha" "$sc" \
  "$hd_sha" "$hd" "$al_sha" "$al" "$zz_sha" "$zz" "$tf_sha" "$tf" "$tl_sha" "$tl" \
  "$tv_sha" "$tv" "$sy_sha" "$sy" "$tx_sha" "$tx" "$k6_sha" "$k6" | sum
tar -xzf "$gl" -C bin gitleaks
tar -xzf "$ag" --strip-components=1 -C bin age/age age/age-keygen
tar -xJf "$sc" --strip-components=1 -C bin shellcheck-v0.11.0/shellcheck
tar -xzf "$al" -C bin actionlint
install -m 0755 "$so" bin/sops
install -m 0755 "$hd" bin/hadolint
tar -xzf "$zz" -C bin zizmor
bin/zizmor --version | grep -q '1.32.0' || { echo "zizmor: zła wersja"; exit 1; }
unzip -o -q "$tf" terraform -d bin
unzip -o -q "$tl" tflint -d bin
tar -xzf "$tv" -C bin trivy
tar -xzf "$sy" -C bin syft
install -m 0755 "$tx" bin/toxiproxy-server
case "$k6" in
  *.zip) unzip -o -q -j "$k6" "${k6%.zip}/k6" -d bin ;;
  *) tar -xzf "$k6" --strip-components=1 -C bin "${k6%.tar.gz}/k6" ;;
esac
# Wynik najpierw do zmiennej: `cmd | grep -q` z pipefail pada, gdy grep zamknie potok
# wcześniej (SIGPIPE), np. tflint dopisuje komunikat o nowszej wersji.
version_is() {
  local out; out="$("$1" "$2" 2>&1)" || true
  case "$out" in *"$3"*) ;; *) echo "$1: zła wersja (oczekiwano $3)"; exit 1 ;; esac
}
version_is bin/terraform version 'v1.17.2'
version_is bin/tflint --version '0.65.0'
version_is bin/trivy --version '0.76.1'
version_is bin/syft version '1.57.2'
version_is bin/toxiproxy-server --version '2.13.0'
version_is bin/k6 version 'v2.3.0'
echo "Zainstalowano w $dest/bin:"; ls "$dest/bin"
