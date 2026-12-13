# Runbook: powiadomienia o sygnałach na Telegram (E19c, ADR-0011)

Worker zapisuje powiadomienie o każdej zmianie stanu sygnału (nowy plan, wejście, cel, stop,
koniec czasu, unieważnienie) i poranny brief (od 06:00 UTC) w tabeli `notifications`
(migracja 0011). Wysyła je tylko wtedy, gdy na serwerze są token bota i chat id. Bez nich
kolejka zapełnia się w bazie, a nic nie wychodzi, bo worker nie ma wyjścia do internetu.

| Sekret                                                                       | Gdzie                                   | Co włącza                                                                          |
| ---------------------------------------------------------------------------- | --------------------------------------- | ---------------------------------------------------------------------------------- |
| `telegram.GOATCASH_TELEGRAM_BOT_TOKEN`, `telegram.GOATCASH_TELEGRAM_CHAT_ID` | `infra/secrets/staging.enc.yaml` (SOPS) | `compose.telegram.yaml`: worker z siecią `telegram-egress` i wysyłka `sendMessage` |

Zasady jak w `logowanie-i-ai-staging.md`: wartości sekretów nigdy w czacie ani w repo; kroki
z kluczami wykonuje właściciel. Bot to ten sam `@goatcash_alerts_bot` co alerty Grafany
(E3; w `.env.local` jako `TELEGRAM_BOT_TOKEN` i `TELEGRAM_CHAT_ID`).

## 1. Sekcja `telegram` w SOPS (właściciel)

```bash
cd ~/Documents/Millosz/crypto_app && sops infra/secrets/staging.enc.yaml
```

Na końcu pliku dopisz (wartości z Bitwardena albo z `.env.local`, wklejone w edytorze SOPS):

```yaml
telegram:
  GOATCASH_TELEGRAM_BOT_TOKEN: <token bota>
  GOATCASH_TELEGRAM_CHAT_ID: <chat id>
```

Sprawdzenie formatu bez wypisywania wartości (oczekiwane: `['GOATCASH_TELEGRAM_BOT_TOKEN',
'GOATCASH_TELEGRAM_CHAT_ID'] True True`):

```bash
cd ~/Documents/Millosz/crypto_app && sops -d --output-type json infra/secrets/staging.enc.yaml | python3 -c 'import json,re,sys; t=json.load(sys.stdin).get("telegram", {}); print(sorted(t), bool(re.fullmatch(r"[0-9]{5,}:[A-Za-z0-9_-]{30,}", str(t.get("GOATCASH_TELEGRAM_BOT_TOKEN", "")))), bool(re.fullmatch(r"-?[0-9]{1,20}", str(t.get("GOATCASH_TELEGRAM_CHAT_ID", "")))))'
```

STOP: wklej asystentowi sam wynik tej komendy (bez wartości).

## 2. Wdrożenie

Zmiana pliku SOPS idzie przez PR na `main` (jak inne sekrety). Po scaleniu `deploy-staging`
rozpakowuje sekcję do `env/telegram.env`, a `deploy.sh` pisze w logu:
`powiadomienia Telegram: włączone (compose.telegram.yaml)`. Raz, przy pierwszej sekcji
`telegram`, uruchom też `ansible-staging` (skrypt `goatcash-render-env` usuwa plik po
usunięciu sekcji tylko w nowej wersji):

```bash
cd ~/Documents/Millosz/crypto_app && gh workflow run ansible-staging.yml --ref main
```

## 3. Sprawdzenie

W logu workera po pełnej godzinie (5 minut po): `worker: powiadomienia: w kolejce …, wysłane …,
błędy 0`. Poranny brief przychodzi po 06:00 UTC. Błąd wysyłki jest zapisany w kolumnie `error`
(np. `HTTP 401`: zły token), bez tokenu w treści.

## 4. Wyłączenie

Usuń sekcję `telegram` z SOPS, PR, scalenie: nakładka nie jest dołączana, powiadomienia
zostają tylko w bazie.
