# Produkcja: nakładka na pliki stagingu (E16, ADR-0015)

Produkcja to ten sam stos co staging (`infra/compose/staging/`). Ten katalog zawiera tylko to,
co się różni, a katalog wdrożenia powstaje na runnerze `deploy-production.yml`:

```bash
python3 infra/compose/production/render.py infra/compose/staging /tmp/compose
```

`render.py` kopiuje staging bez sekretów i stanu serwera (`env/`, każdy `*.enc.yaml` i `*.key`,
`.env`, `.image-tag`), odrzuca dowiązania i pliki nietekstowe i robi ściśle policzone podmiany:

| Plik                       | Staging                                       | Produkcja                                    |
| -------------------------- | --------------------------------------------- | -------------------------------------------- |
| `caddy/Caddyfile`          | `api.goatcash.app`, `app.goatcash.app`        | `beta-api.goatcash.app`, `beta.goatcash.app` |
| `postgres/pgbackrest.conf` | bucket `goatcash-staging-backups`, `/staging` | `goatcash-production-backups`, `/production` |
| `otel/collector.yaml`      | `deployment.environment: staging`             | `production`                                 |
| `compose.login.yaml`       | `https://app.goatcash.app`                    | `https://beta.goatcash.app`                  |
| `deploy-hosts.env`         | adresy stagingu                               | ten plik z katalogu produkcji                |

Gdy staging zmieni podmieniany wiersz albo doda nowy adres lub zasób stagingu, `render.py`
kończy się błędem (zamiast wdrożyć produkcję z adresem stagingu). Testy:
`make production-config-test` (bramka G16).

Sekrety produkcji: `infra/secrets/production.enc.yaml` (klucz age `production`, reguła
w `infra/secrets/.sops.yaml`), zakłada właściciel (runbook `docs/runbooks/produkcja.md`).
