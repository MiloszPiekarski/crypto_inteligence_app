# Tabela degradacji (E15-6, bramka G15)

Oczekiwane zachowanie platformy przy awarii każdej zależności po kolei (roadmapa E15, zakres
5; tabela „Testy”: „Zachowanie zgodne z tabelą degradacji; komunikat w UI”). Kolumna
„Oczekiwane” opisuje **stan kodu** (z odnośnikiem); kolumna „Pomiar” wypełnia się dopiero
po teście z Toxiproxy (opóźnienie, zerwanie, przepustowość) albo `docker stop` w PR 2
rozmowy 09 (lokalnie i na runnerach GitHuba; na stagingu po 24.12.2026 16:00 UTC w oknie
uzgodnionym z rozmową 01).

Legenda pomiaru: ⬜ nie zmierzono, ✅ zgodne (z dowodem), ❌ niezgodne (ustalenie w
`asvs-l2.yaml` albo zgłoszenie).

| Zależność                        | Kto jej używa                                  | Oczekiwane zachowanie przy awarii                                                                                                                                                                                                   | Komunikat w UI                                                     | Dotychczasowy dowód                                                                | Pomiar          |
| -------------------------------- | ---------------------------------------------- | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ------------------------------------------------------------------ | ---------------------------------------------------------------------------------- | --------------- |
| Postgres                         | api, worker, ingest, web (Better Auth)         | API: endpointy danych 503 RFC 9457 z `Retry-After: 30`, `/v1/health` działa (`http_api/errors.py`); logowanie i konto niedostępne; ingest ponawia od punktu kontrolnego (`ingest_checkpoints`)                                      | „Dane rynkowe są chwilowo niedostępne.”                            | testy 503 w `services/platform/tests/api/`; `backup_restore_test.sh` (odtworzenie) | ❌ (#464)       |
| Valkey                           | cache API, limity, budżet LLM, kolejka zdarzeń | cache: odpowiedzi prosto z bazy (limit 0,25 s, `http_api/app.py`); limity odczytu fail-open (`readlimit.py`); czat i generator 503, budżet LLM fail-closed (`llm/_impl/guard.py`); backtest bez limitu (własny limit równoległości) | czat: „Funkcja AI chwilowo niedostępna”                            | `test_api_cache_valkey.py`, `test_llm_guard_valkey.py`, `test_api_readlimit.py`    | ✅ (21.12.2026) |
| Giełda OKX albo Bybit (REST, WS) | ingest, stream                                 | druga giełda wystarcza do ceny referencyjnej; DQ oznacza nieaktualność > 2 h (`marketdata/_impl/dq.py`); stream: ponowne łączenie i uzupełnienie dziur z REST (G20a)                                                                | stan danych `degraded`, potem `stale` przy aktywie                 | `make marketdata-resilience-test`, `make stream-dq-test`                           | ⬜              |
| Obie giełdy                      | ingest, stream, sygnały                        | brak nowych świec; oceny i sygnały nie powstają („Brak sygnału”), stare oznaczone jako nieaktualne                                                                                                                                  | `stale`, „Brak sygnału”                                            | brak testu całości                                                                 | ⬜              |
| CoinGecko i źródła dodatkowe     | ingest (metadane, `ext_daily`, `ext_klines`)   | brak uzupełnienia danych dodatkowych; błąd jednego źródła nie zatrzymuje innych (`marketdata/_impl/external.py`); model H2 trybu cienia bez nowych wejść                                                                            | brak (dane pomocnicze)                                             | testy adapterów na kasetach (`services/platform/tests/marketdata/`)                | ⬜              |
| Anthropic (LLM)                  | Narrator, Adwokat, czat, generator             | 3 błędy z rzędu otwierają wyłącznik na 300 s; narracje z szablonów, czat i generator z komunikatem (`llm/_impl/gateway.py`, `guard.py`)                                                                                             | „Funkcja AI chwilowo niedostępna”, narracja oznaczona jako szablon | `make llm-resilience-test`                                                         | ⬜              |
| Cloudflare R2 (kopie)            | pgBackRest (`infra/compose/staging/backup.sh`) | kopia się nie udaje; aplikacja działa; alert „Brak kopii > 26 h”                                                                                                                                                                    | brak                                                               | `restore-test.yml`, alert w `infra/terraform/observability/main.tf`                | ⬜              |
| Grafana Cloud                    | kolektor OTel, alerty, monitoring syntetyczny  | aplikacja działa; brak metryk i alertów (ślepota), kolektor buforuje i odrzuca po limicie                                                                                                                                           | brak                                                               | `alert-drill.yml` (ścieżka alertu)                                                 | ⬜              |
| Google OIDC                      | logowanie przez Google (Better Auth)           | logowanie Google niedostępne; istniejące sesje działają do wygaśnięcia; logowanie e-mailem działa                                                                                                                                   | komunikat błędu logowania                                          | `make auth-e2e-test` (atrapa OIDC)                                                 | ⬜              |
| Resend (poczta)                  | potwierdzenie adresu, reset hasła              | rejestracja e-mailem i reset hasła nie kończą się; logowanie Google działa                                                                                                                                                          | komunikat o błędzie wysyłki                                        | atrapa poczty w `make auth-e2e-test`                                               | ⬜              |
| Telegram                         | powiadomienia o sygnałach (E19c)               | kolejka `notifications` ponawia z licznikiem prób i wygaśnięciem (`expires_at`); sygnał w panelu bez zmian                                                                                                                          | brak (kanał zewnętrzny)                                            | `docs/runbooks/sygnaly-telegram.md`, testy `alerts/`                               | ⬜              |
| Cloudflare (DNS, proxy)          | ruch użytkowników do Caddy                     | panel niedostępny z internetu; serwer i dane pracują dalej                                                                                                                                                                          | brak (strona nie wczyta się)                                       | monitoring syntetyczny `/v1/health`                                                | ⬜              |

## Pomiary

**Valkey (21.12.2026, `make degradation-test`, prawdziwy `redis-server` 7 za Toxiproxy 2.13.0,
aplikacja API zbudowana jak w procesie api): ✅ zgodne.** Przy odmowie połączenia, opóźnieniu
3 s, wiszącym połączeniu i zerwaniu: odczyt 200 bez nagłówków limitu w 0,02–0,52 s, backtest
200 w 0,02–0,53 s, czat 503 `LIMITS_DOWN` w 0,03–0,54 s, budżet LLM odrzuca rezerwację w
0,001–0,50 s; limity wracają bez restartu po 0,01 s. Worker (klient bez `socket_timeout`)
kończy wywołanie przy wiszącym Valkey po 5,0 s (domyślny limit redis-py 8). Korekta: pierwszy
pomiar (4–10 s, zgłoszenie #461, zamknięte jako błędne) pochodził z testowego klienta
`redis.Redis(...)`, który w redis-py 8 ma domyślne ponowienia; kod używa `Redis.from_url`, który
ich nie ma.

**Postgres (21.12.2026, `make degradation-test`, Postgres 16 za Toxiproxy, czytnik
`PostgresReader.from_url` jak w procesie api): ❌ niezgodne w jednym scenariuszu.** Odmowa
połączenia i zerwanie: 503 z `Retry-After: 30` w 0,01 s; opóźnienie 3 s: 200 po 3,0 s;
`/v1/health` zawsze 200 w 0,01 s; powrót bez restartu po 0,03 s. **Połączenie wisi** (serwer
nie odpowiada, TCP potwierdzane): zapytanie bez odpowiedzi > 30 s, a drugie, równoległe
zapytanie o dane też stoi (wspólne połączenie pod blokadą). `statement_timeout` działa po
stronie serwera, więc go nie ogranicza; `tcp_user_timeout` i `keepalives` libpq też nie
(sprawdzone). Zgłoszenie z propozycją limitu po stronie klienta: #464 (rozmowa 03, moduł
`marketdata`; ten sam wzorzec w `agents`, `backtest`, `users`).

## Ustalenia z przeglądu (przed pomiarem)

1. **Limity pamięci tylko dla części usług:** `mem_limit` mają web, stream, stream-history
   i stream-compact (`infra/compose/staging/compose.yaml`); api, worker, ingest, Postgres
   i Valkey nie mają. Wyciek w workerze może wypchnąć bazę (OOM killer jądra wybiera
   największy proces). Do pomiaru w teście 24 h (E15-5); poprawka w compose po G20a
   (staging współdzielony, `docs/produkt/koordynacja.md`).
2. **Brak przełącznika wyłączającego jedną giełdę** w konfiguracji
   (`services/platform/src/goatcash/marketdata/config/universe.toml`); przy zmianie formatu
   API jednej giełdy zostaje tylko DQ (`docs/runbooks/bledne-dane-gieldy.md`). Wniosek dla
   rozmowy 03.
3. **Obie giełdy naraz** nie mają testu całości; scenariusz w PR 2 (Toxiproxy przed oboma
   adapterami na kasetach).

## Plan pomiaru (PR 2)

- Toxiproxy (obraz przypięty do skrótu) przed Postgresem, Valkey i atrapą dostawcy LLM
  w lokalnym zestawie testowym API (`services/platform/tests/api/serwer_testowy.py`);
  toksyny: `latency` 2 s, `timeout`, `reset_peer`, `bandwidth` 1 KB/s; dla każdego wiersza
  sprawdzenie kodu odpowiedzi, komunikatu i czasu (żądanie nie wisi dłużej niż limit).
- `docker stop` każdej usługi w stosie `infra/compose/staging` uruchomionym na runnerze
  (jak `compose_staging_test.sh`), z pomiarem powrotu po `docker start`.
- Wynik: kolumna „Pomiar” z odnośnikiem do przebiegu CI; niezgodność = ustalenie z ważnością.
