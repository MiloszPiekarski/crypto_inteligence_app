# Recenzja: limit połączeń konta `goatcash_worker` i okablowanie workera (08.12.2026)

Niezależny recenzent (osobny agent, zgoda ogólna właściciela 04.12.2026, „Tryb ścieżki
pracy” pkt 5: zmiana w `ensure-writer-role.sh`, który obsługuje hasła kont). Zakres: limit
połączeń kont w skrypcie ról, wydzielenie `wire_worker` i `narration_job` w
`goatcash/agents/__main__.py`, test bazy na prawdziwym okablowaniu.

## Kontekst

Na staging po każdej godzinnej ocenie narracja pada dla wszystkich 20 aktywów w odczycie
dowodów (`job.py` → `reader.py:latest_evidence` → `pgstore.py:289 self._rows`). Odczyty
oceny i ostatniej narracji w tym samym przebiegu przechodzą. Hipoteza: worker ma 8 połączeń,
narracja otwiera 3 kolejne, odczyt dowodów jest 11. połączeniem przy `CONNECTION LIMIT 10`.

## Werdykt recenzenta

Rachunek połączeń (6 od razu, 2 leniwe oceny, 3 leniwe narracji; `recompute_missing`
zamyka swoje) i kolejność `latest` → `last` → `evidence` są zgodne ze śladem. Refaktor
zachowuje zachowanie procesu. Skrypt ról bez wstrzyknięcia (`CONNLIMIT` stała z `case`,
`:'connlimit'::int`), obsługa hasła bez zmian, transakcja i asercje nienaruszone. Test pada
bez poprawki (`errors == 1`) i przechodzi z nią. Można scalić po poprawce R2 i potwierdzeniu
przyczyny (R1).

## Ustalenia i co z nimi zrobiono

| #   | Waga     | Ustalenie                                                                                                                   | Decyzja                                                                                                                                                                                                                                  |
| --- | -------- | --------------------------------------------------------------------------------------------------------------------------- | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| R1  | ryzyko   | Przyczyna zapisana jako fakt, a klasa wyjątku nieznana (ten sam ślad dałyby „too many clients” albo `QueryCanceled` po 5 s) | Potwierdzone przed scaleniem: filtr poszerzony w #250, przebieg `staging-logs.yml` 48094373913 pokazał we wszystkich 20 błędach `FATAL: too many connections for role "goatcash_worker"`; dopiero wtedy przyczyna trafiła do `lekcje.md` |
| R2  | ryzyko   | `pg_stat_activity` zaraz po `close`/GC może jeszcze pokazywać backend                                                       | Naprawione: `_worker_role_connections` czeka na oczekiwaną liczbę (termin 10 s)                                                                                                                                                          |
| R3  | ryzyko   | Leniwe połączenia oceny test otwiera wprost; nowe leniwe połączenie procesu nie zostałoby zauważone                         | Naprawione jawnie: opis w docstringu testu i komentarz przy `WORKER_DB_CONNECTIONS` (puszczenie oceny przez okablowanie wymagałoby testowego uniwersum zamiast `_universe()`)                                                            |
| R4  | drobiazg | „max_connections 100” bez pokrycia w repo                                                                                   | Naprawione: test sprawdza sumę limitów kont < `max_connections - superuser_reserved_connections` na tym samym obrazie Postgresa co staging (ten sam digest)                                                                              |
| D1  | drobiazg | `narration_job` dostawał zawsze zegar, wbrew docstringowi                                                                   | Naprawione: przekazywany `now_ms` (na produkcji `None`)                                                                                                                                                                                  |
| D2  | drobiazg | Nazwa testu bez „narrat”: poza `make llm-db-test` (G10p)                                                                    | Naprawione: `test_worker_narrates_within_role_connection_limit`                                                                                                                                                                          |
| D3  | drobiazg | `finally` zamyka tylko wątek; połączenia okablowania zamyka GC                                                              | Bez zmian: moduł ma własny kontener; przy wspólnej bazie (`GOATCASH_TEST_DB_URL`) połączenia zamyka GC po teście                                                                                                                         |
| D4  | drobiazg | Docstring testu CLI mówił o `worker_main`                                                                                   | Naprawione                                                                                                                                                                                                                               |
| D5  | drobiazg | `WorkerWiring` z polami `Any`                                                                                               | Bez zmian: typy modułów importowane leniwie (jak dotąd w `worker_main`)                                                                                                                                                                  |
