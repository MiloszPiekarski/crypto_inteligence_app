# Runbook: alerty i powiadomienia użytkowników na stagingu (E13)

Alerty E13 (reguły, skrzynka w aplikacji, Telegram, e-mail, Web Push) są w kodzie na `main`
(#445, #469, #471, #481). Na stagingu są wyłączone, dopóki w SOPS nie ma sekcji `alerts`.
Bez niej panel pokazuje zakładkę Alerty, ale worker nie ocenia reguł, a wypisanie z e-maili
odpowiada 503. Włączenie dopiero po tygodniu pomiaru G20a (po 24.12.2026 16:00 UTC, decyzja
rozmowy 01) i tylko przy włączonym logowaniu (`compose.login.yaml`).

| Sekret (SOPS, `infra/secrets/staging.enc.yaml`)  | Co włącza                                                                                                                                                      |
| ------------------------------------------------ | -------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `alerts.GOATCASH_ALERTS_ENABLED: "1"`            | razem z sekretem wypisania: `compose.alerts.yaml` (worker z kontem `goatcash_alerts` i siecią `alerts-egress`), skrzynka w aplikacji                           |
| `alerts.GOATCASH_ALERTS_UNSUBSCRIBE_SECRET`      | podpis linków wypisania (HMAC); co najmniej 32 znaki `[A-Za-z0-9_-]`; zmiana unieważnia stare linki                                                            |
| `alerts.GOATCASH_ALERTS_UNSUBSCRIBE_URL`         | opcjonalnie: adres wypisania jednym kliknięciem (domyślnie `https://api.goatcash.app/v1/alerts/unsubscribe`)                                                   |
| `alerts.GOATCASH_VAPID_PRIVATE_KEY`              | opcjonalnie: Web Push (klucz EC P-256 jako jedna linia base64 DER; PEM się nie zmieści, bo pliki `.env` są jednolinijkowe)                                     |
| `alerts.GOATCASH_VAPID_SUBJECT`                  | opcjonalnie: kontakt w tokenie VAPID, np. `mailto:` albo `https://goatcash.app` (domyślnie)                                                                    |
| `alerts.GOATCASH_TELEGRAM_BOT_USERNAME`          | opcjonalnie: nazwa bota w instrukcji powiązania w panelu (bez `@`); musi to być bot tokenu z sekcji `telegram`, inaczej kody powiązania trafią do cudzego bota |
| `telegram.GOATCASH_TELEGRAM_BOT_TOKEN`           | kanał Telegram (ten sam bot i sekcja co powiadomienia o sygnałach, `sygnaly-telegram.md`)                                                                      |
| `mail.RESEND_API_KEY`, `mail.GOATCASH_MAIL_FROM` | kanał e-mail (ta sama sekcja co poczta konta; `compose.alerts-mail.yaml`)                                                                                      |

Zasady jak w `logowanie-i-ai-staging.md`: wartości sekretów nigdy w czacie ani w repo; kroki
z kluczami wykonuje właściciel. Hasło konta bazy `goatcash_alerts` powstaje na serwerze
(`deploy.sh`, `env/alerts-db.env`, tryb 600) tylko przy włączonej sekcji.

## 1. Sekret wypisania i klucz VAPID (właściciel, lokalnie)

Sekret wypisania (48 znaków hex, nie wypisuje się na ekran; trafia prosto do schowka):

```bash
openssl rand -hex 24 | tr -d '\n' | pbcopy
```

Klucz VAPID jako jedna linia base64 DER (do schowka; klucz publiczny API liczy sam):

```bash
openssl ecparam -name prime256v1 -genkey -noout | openssl pkcs8 -topk8 -nocrypt -outform DER | base64 | tr -d '\n' | pbcopy
```

Oba wklej do Bitwardena („GoatCash staging: alerty”), zanim przejdziesz dalej, a potem wyczyść
schowek:

```bash
pbcopy </dev/null
```

## 2. Sekcja `alerts` w SOPS (właściciel)

```bash
cd ~/Documents/Millosz/crypto_app && sops infra/secrets/staging.enc.yaml
```

Na końcu pliku dopisz (wartości wklejone z Bitwardena w edytorze SOPS):

```yaml
alerts:
  GOATCASH_ALERTS_ENABLED: "1"
  GOATCASH_ALERTS_UNSUBSCRIBE_SECRET: <sekret wypisania>
  GOATCASH_VAPID_PRIVATE_KEY: <klucz VAPID, jedna linia>
  GOATCASH_TELEGRAM_BOT_USERNAME: <nazwa bota tokenu z sekcji telegram, bez @>
```

Sprawdzenie bez wypisywania wartości (oczekiwane: lista nazw, `True True True`):

```bash
cd ~/Documents/Millosz/crypto_app && sops -d --output-type json infra/secrets/staging.enc.yaml | python3 -c 'import json,re,sys,base64; a=json.load(sys.stdin).get("alerts", {}); print(sorted(a), a.get("GOATCASH_ALERTS_ENABLED")=="1", bool(re.fullmatch(r"[A-Za-z0-9_-]{32,}", str(a.get("GOATCASH_ALERTS_UNSUBSCRIBE_SECRET","")))), "\n" not in str(a.get("GOATCASH_VAPID_PRIVATE_KEY","")) and len(base64.b64decode(str(a.get("GOATCASH_VAPID_PRIVATE_KEY","")) or "AA==")) > 60)'
```

STOP: wklej asystentowi sam wynik tej komendy (bez wartości). Commit i PR pliku SOPS robi
właściciel (zmiana sekretów).

## 3. Wdrożenie

Po scaleniu zmiany SOPS `deploy-staging` sam: `goatcash-render-env` zapisze `env/alerts.env`,
`deploy.sh` wypisze w logu `alerty użytkowników: włączone (compose.alerts.yaml)` (i
`alerty e-mailem: włączone`, gdy jest poczta konta), utworzy konto `goatcash_alerts`
(`ensure-writer-role.sh alerts`) i uruchomi worker z zadaniem alertów.

Sprawdzenie (log wdrożenia sprawdza asystent; panel właściciel, bo wymaga zalogowania):

- log `deploy-staging`: obie linie „włączone” i `ensure-writer-role.sh alerts` bez błędu;
- panel, Alerty → Kanały → „Włącz Web Push”: przeglądarka pyta o zgodę (API `push-key` zwraca
  klucz; bez klucza VAPID przycisk mówi, że Web Push jest wyłączony);
- panel: Alerty → reguła testowa (np. cena BTC powyżej bieżącej − 1%) → wpis w skrzynce w ciągu
  minuty (kanał w aplikacji), potem e-mail, Telegram i Web Push według kluczy.

## 4. Wyłączenie i rotacja

- Wyłączenie: usuń sekcję `alerts` z SOPS (albo ustaw `GOATCASH_ALERTS_ENABLED: "0"`) i wdroż;
  `goatcash-render-env` usunie `env/alerts.env`, nakładka zniknie, worker przestanie oceniać
  reguły. Dane alertów zostają w bazie. Konto `goatcash_alerts` zostaje z uprawnieniami; żeby je
  zamknąć: na serwerze `rm env/alerts-db.env env/worker-alerts.env` i w Postgresie
  `ALTER ROLE goatcash_alerts NOLOGIN` (ponowne włączenie: wdrożenie nada nowe hasło i LOGIN).
- Rotacja sekretu wypisania: nowa wartość w SOPS i wdrożenie; stare linki z e-maili przestają
  działać (wypisanie nadal możliwe w panelu).
- Rotacja klucza VAPID: nowa wartość w SOPS; dotychczasowe subskrypcje push dostaną 401/403
  i kanał wyłączy się po 5 błędach; użytkownik włącza Web Push w panelu ponownie.
- Hasło konta `goatcash_alerts`: `rm env/alerts-db.env` na serwerze i wdrożenie (nowe hasło).
