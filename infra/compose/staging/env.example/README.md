# Pliki środowiska staging (wzór)

Na serwerze `/srv/goatcash/compose/env/*.env` powstają przy wdrożeniu z
`infra/secrets/staging.enc.yaml` (SOPS, klucz age `staging`), tryb `600`, właściciel `deploy` (skrypt `goatcash-render-env`, rola Ansible `goatcash`).
Ten katalog zawiera tylko nazwy zmiennych, bez wartości. Klucze w pliku SOPS mają postać
`<plik>.<ZMIENNA>`, np. `postgres.POSTGRES_PASSWORD`. Układ pliku (przed zaszyfrowaniem):

```yaml
postgres:
  POSTGRES_PASSWORD: …
  PGBACKREST_REPO1_S3_ENDPOINT: <account_id>.r2.cloudflarestorage.com
  # … pozostałe zmienne z tabeli
api:
  GOATCASH_DATABASE_URL: postgresql+psycopg://postgres:…@postgres:5432/postgres
otel: { … }
postgres-exporter: { … }
google: # opcjonalne, logowanie (runbook docs/runbooks/logowanie-i-ai-staging.md)
  GOOGLE_CLIENT_ID: …apps.googleusercontent.com
  GOOGLE_CLIENT_SECRET: …
llm: # opcjonalne, funkcje AI na modelu (ten sam runbook)
  ANTHROPIC_API_KEY: …
tls:
  ORIGIN_KEY: | # cała zawartość pliku klucza PEM (wiele linii)
    …
```

Tworzy go właściciel: `sops infra/secrets/staging.enc.yaml` (edytor otwiera pusty plik,
SOPS szyfruje przy zapisie kluczem age `staging` z `infra/secrets/.sops.yaml`).

| Plik                    | Zmienne                                                                                                                                                                                                                             |
| ----------------------- | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `postgres.env`          | `POSTGRES_PASSWORD`, `PGBACKREST_REPO1_S3_ENDPOINT`, `PGBACKREST_REPO1_S3_KEY`, `PGBACKREST_REPO1_S3_KEY_SECRET`, `PGBACKREST_REPO1_CIPHER_PASS`                                                                                    |
| `api.env`               | `GOATCASH_DATABASE_URL` (konto `postgres`; od #141 używa go tylko jednorazowa usługa `migrate`)                                                                                                                                     |
| `api-read.env`          | `PGPASSWORD` konta `goatcash_api`: **nie z SOPS**, tworzy go `deploy.sh` na serwerze (tryb 600); konto ustawia `ensure-api-role.sh`                                                                                                 |
| `ingest-db.env`         | `PGPASSWORD` konta `goatcash_ingest` (#141): **nie z SOPS**, tworzy go `deploy.sh` na serwerze (tryb 600); konto ustawia `ensure-writer-role.sh ingest`                                                                             |
| `worker-db.env`         | `PGPASSWORD` konta `goatcash_worker` (E7): **nie z SOPS**, tworzy go `deploy.sh` na serwerze (tryb 600); konto ustawia `ensure-writer-role.sh worker`                                                                               |
| `users-db.env`          | `PGPASSWORD` konta `goatcash_users` (API, dane kont; G6p2): **nie z SOPS**, tworzy go `deploy.sh`; konto ustawia `ensure-writer-role.sh users`                                                                                      |
| `api-users.env`         | `GOATCASH_USERS_DATABASE_PASSWORD` (to samo hasło co `users-db.env`): **nie z SOPS**, `deploy.sh` odtwarza go przy każdym wdrożeniu                                                                                                 |
| `panel-db.env`          | `PGPASSWORD` konta `goatcash_panel` (panel, tabele Better Auth; G6p2): **nie z SOPS**, tworzy go `deploy.sh`; konto ustawia `ensure-writer-role.sh panel`                                                                           |
| `brain-db.env`          | `PGPASSWORD` konta `goatcash_brain` (Mózg AI, tylko dziennik `brain_ledger`; E21a): **nie z SOPS**, tworzy go `deploy.sh`; konto ustawia `ensure-writer-role.sh brain` (z `brain-up.sh`)                                            |
| `news-db.env`           | `PGPASSWORD` konta `goatcash_news` (analityk newsów Mózgu AI, tylko dopisywanie do `brain_news`; E21b): **nie z SOPS**, tworzy go `deploy.sh`; konto ustawia `ensure-writer-role.sh news` (z `brain-up.sh`, gdy analityk ma ruszyć) |
| `desk-db.env`           | `PGPASSWORD` konta `goatcash_desk` (ekran Mózgu AI w API; E21b): **nie z SOPS**, tworzy go `deploy.sh`; konto ustawia `ensure-writer-role.sh desk`                                                                                  |
| `api-desk.env`          | `GOATCASH_DESK_DATABASE_PASSWORD` (to samo hasło co `desk-db.env`): **nie z SOPS**, `deploy.sh` odtwarza go przy każdym wdrożeniu                                                                                                   |
| `web-auth.env`          | `BETTER_AUTH_SECRET` (64 znaki hex): **nie z SOPS**, tworzy go `deploy.sh`, gdy brak pliku (zły format przerywa wdrożenie); nowy sekret usuwa klucze JWKS i sesje (wszyscy wylogowani)                                              |
| `google.env`            | `GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET` (SOPS, sekcja `google`; opcjonalne): oba w formacie Google włączają logowanie (`compose.login.yaml`); brak sekcji usuwa plik                                                             |
| `llm.env`               | `ANTHROPIC_API_KEY` (SOPS, sekcja `llm`; opcjonalne): `sk-ant-…` włącza funkcje AI na modelu (`compose.ai.yaml`); brak sekcji usuwa plik                                                                                            |
| `mail.env`              | `RESEND_API_KEY`, `GOATCASH_MAIL_FROM` (SOPS, sekcja `mail`; opcjonalne): `re_…` i nadawca włączają konta e-mailem (`compose.mail.yaml`), tylko razem z logowaniem; brak sekcji usuwa plik                                          |
| `solana.env`            | `GOATCASH_SOLANA_RPC_URL` (SOPS, sekcja `solana`; opcjonalne): adres RPC z kluczem, tylko `https://`, włącza skaner Solana (`compose.solana.yaml`); brak sekcji usuwa plik                                                          |
| `otel.env`              | `GRAFANA_OTLP_ENDPOINT`, `GRAFANA_OTLP_INSTANCE_ID`, `GRAFANA_OTLP_TOKEN`                                                                                                                                                           |
| `postgres-exporter.env` | `DATA_SOURCE_URI` (`postgres:5432/postgres?sslmode=disable`), `DATA_SOURCE_USER` (`goatcash_monitor`), `DATA_SOURCE_PASS`                                                                                                           |

Certyfikat Cloudflare Origin CA: `/srv/goatcash/tls/origin.pem` (publiczny, z Terraform) i
`origin.key` (prywatny, z SOPS: `tls.ORIGIN_KEY`).
