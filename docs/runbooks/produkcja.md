# Runbook: uruchomienie produkcji (E16, ADR-0015)

Kroki właściciela po decyzji z ADR-0015. Asystent nie zakłada kont, nie uruchamia
`terraform apply` ani zmian DNS i nie widzi kluczy (`CLAUDE.md`, twarde stopy). Przy każdym
kroku: oczekiwany wynik i STOP (wklej wynik asystentowi; komendy nie wypisują sekretów).

## 0. Decyzja (twardy stop kosztowy)

Właściciel pisze w rozmowie 10: wariant (A1, A2 albo B z ADR-0015) i zgodę na kwotę
miesięczną. Asystent zapisuje decyzję w ADR-0015 (status „przyjęta”) i dopiero wtedy dodaje
moduł Terraform `production` dla tego wariantu (powstanie w `infra/terraform/`), rekordy DNS bety i bucket R2
(PR z niezależnym recenzentem: sekrety i dostęp).

## 1. Konto i klucze (właściciel)

1. Konto u wybranego dostawcy (B: Hetzner Cloud, projekt `goatcash-production`; A: istniejący
   compartment Oracle z podniesionym limitem). Limit wydatków albo alarm budżetu na kwotę
   z decyzji.
2. Klucz age `production`: klucz publiczny jest już w `infra/secrets/.sops.yaml`; klucz
   prywatny tylko w Bitwardenie i jako sekret środowiska GitHub `production`. Jeśli klucza
   prywatnego nie ma, nowa para (`age-keygen`) i podmiana klucza publicznego w `.sops.yaml`
   (PR asystenta).
3. Plik `production.enc.yaml` w `infra/secrets/` (powstaje w tym kroku): te same sekcje co staging (`postgres`, `api`, `otel`,
   `tls`, opcjonalnie `google`, `mail`, `llm`), **nowe wartości** (bez kopiowania haseł ze
   stagingu). Nowy klucz R2 tylko do bucketu `goatcash-production-backups`.
4. Klucz SSH wdrożeń produkcji (osobny od stagingu): publiczny do repo
   (`goatcash_production_ci.pub` w `infra/ssh/`, PR asystenta), prywatny jako sekret
   `PRODUCTION_SSH_KEY` środowiska `production`.
5. Tailscale: tag `tag:goatcash-production` dla serwera i `tag:goatcash-ci-production` dla CI;
   ACL: `tag:goatcash-ci-production` → `tag:goatcash-production:22`, nic więcej. Klient OAuth
   CI produkcji (`TS_OAUTH_CLIENT_ID`, `TS_AUDIENCE` w środowisku `production`).

## 2. GitHub Environment `production` (właściciel)

Settings → Environments → `production`: Required reviewers = właściciel; Deployment branches =
tylko `main`; sekrety z kroku 1. Oczekiwany wynik:

```bash
gh api repos/MiloszPiekarski/crypto_inteligence_app/environments/production \
  --jq '{reviewers: [.protection_rules[] | select(.type=="required_reviewers") | .reviewers[].reviewer.login], branches: .deployment_branch_policy}'
```

zwraca login właściciela i politykę gałęzi. STOP: wklej wynik.

## 3. Zasoby (właściciel)

```bash
cd ~/Documents/Millosz/crypto_app/infra/terraform/production  # katalog z PR po kroku 0
terraform init && terraform plan -out=prod.plan
```

STOP: wklej podsumowanie `Plan: N to add, 0 to change, 0 to destroy` (ADR-0015 przewiduje
ok. 8 do dodania dla wariantu B). Dopiero po sprawdzeniu przez asystenta: `terraform apply
prod.plan`, potem Cloudflare (`infra/terraform/cloudflare`: rekordy bety, certyfikat Origin
CA produkcji) tak samo przez `plan`.

## 4. Serwer i pierwsze wdrożenie

1. Ansible produkcji (inwentarz `production.yml` w `infra/ansible/inventory/`, PR asystenta po
   kroku 3): konfiguracja serwera jak staging, klucz age `production`.
2. Actions → `deploy-production` → Run workflow (gałąź `main`) → zatwierdzenie w środowisku
   `production`. Oczekiwany wynik: zielony job `deploy`, w logu „test dymny: OK”, „test dymny
   panelu: OK”, „API z internetu: OK”, „panel z internetu: OK”.
3. Lista gotowości `docs/produkcja/gotowosc.md`: asystent odhacza pozycje z dowodami.

## Cofnięcie

Wariant B: usunięcie serwera w Terraform (`terraform destroy` tylko po „tak” właściciela,
z liczbami z `terraform plan -destroy`); opłata kończy się z godziną usunięcia. Dane produkcji
zostają w kopiach R2 (bucket `goatcash-production-backups`, retencja 30 dni).
