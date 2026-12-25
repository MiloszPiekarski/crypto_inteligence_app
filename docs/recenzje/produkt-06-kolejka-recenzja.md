# Recenzja: kolejka backtestów E11-7 (rozmowa 06, 25.12.2026)

Niezależny recenzent (osobny agent), obowiązkowy według „Tryb ścieżki produktu”, pkt 5:
nowe endpointy tylko dla zalogowanych, limity na konto i dostęp tylko do własnych zleceń.
Przedmiot: gałąź `claude/E11-kolejka-backtestow` (`http_api/backtest_jobs.py`,
`backtest_worker.py`, reguły `backtest_job` w `auth.py` i `users/_impl/ratelimit.py`, usługa
`backtest-worker` w `infra/compose/staging/compose.yaml`).

## Werdykt

Akceptuję z uwagami. Brak problemów krytycznych i wysokich.

Potwierdzone bez uwag:

- **Dostęp:** identyfikator ma 128 bitów (`secrets.token_hex`), walidacja 32 małych znaków
  szesnastkowych blokuje wstrzyknięcie klucza Valkey, cudze, wygasłe i nieistniejące zlecenie
  daje to samo 404, właściciel porównywany `compare_digest`, zablokowane konto nie czyta
  zleceń, odczyt pod globalnym limitem odczytu.
- **Deserializacja:** JSON bez pickle, worker ponownie waliduje `BacktestRequest`, użytkownik
  widzi tylko stałe teksty błędów (szczegóły tylko w logu).
- **Awaria Valkey w API:** brak fail-open dla `backtest_job`, limit czasu 0,25 s bez ponowień,
  503 z `Retry-After`; wątki API nie wiszą.
- **Pętla dostarczania:** zlecenie inne niż `queued` nie jest liczone drugi raz, przerwane
  dostaje `failed`; limit czasu obejmuje czytanie z bazy.
- **Compose:** konto `goatcash_api` tylko do odczytu, sieć `backend`, 0,5 CPU, 512 MB,
  healthcheck nie jest fałszywie zdrowy.

## Ustalenia i poprawki

| Nr  | Waga       | Ustalenie                                                                                               | Poprawka                                                                                                                                                                     |
| --- | ---------- | ------------------------------------------------------------------------------------------------------- | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| 1   | średnia    | jedno konto (albo kilka) może wypełnić całą kolejkę (tylko globalne `MAX_PENDING`)                      | najwyżej `MAX_INFLIGHT` = 2 zlecenia w toku na konto (licznik `bt:inflight:<skrót konta>`, zwalniany przy wyniku, błędzie i przerwaniu), 429 przy przekroczeniu              |
| 2   | niska      | limit dzienny konta zużywał się na odpowiedziach 503 (pełna kolejka, awaria)                            | zależność `room` przed limitem: pełna albo niedostępna kolejka to 503 bez zużycia próby (test `test_full_queue_does_not_spend_daily_attempts`)                               |
| 3   | niska      | łączny rozmiar wyników w Valkey bez górnej granicy                                                      | `DAILY_CAP` = 300 zleceń dziennie łącznie (wyniki do ok. 2 MB przez dobę: najwyżej ok. 600 MB)                                                                               |
| 4   | niska      | uszkodzony wpis albo awaria Valkey mogły zapętlić worker                                                | `load` zwraca brak dla niepoprawnego JSON i nie-obiektu, obie pętle łapią wyjątki i zawsze potwierdzają wpis, `main` czeka 5 s przy `RedisError` (także przy starcie)        |
| 5   | niska      | wynik ze starszej wersji schematu dawał 500                                                             | odczyt jako `failed` z tekstem „Wynik wygasł albo pochodzi ze starszej wersji”                                                                                               |
| 6   | informacja | usunięcie konta nie kasuje zleceń i liczników                                                           | do przyjęcia (wygasają do 24 h, identyfikator losowy, sesje unieważnione); zdanie w docstringu `backtest_jobs.py`; licznik limitu `backtest_job` kasuje się z innymi akcjami |
| 7   | informacja | `unhealthy` nie restartuje kontenera (brak autoheal), brak `read_only` i `cap_drop` jak w usłudze `api` | bez zmian w tym PR; utwardzenie usług osobno                                                                                                                                 |

Przy poprawce 2 test zablokowanego konta (`test_blocked_account_allow_list_is_explicit`)
wykrył, że `room` sprawdzało kolejkę przed blokadą (503 zamiast 403); `room` zależy teraz od
`CurrentUser`. Po poprawkach: 18 testów kolejki, pełne testy API, skryptów i Schemathesis
zielone lokalnie; ruff, pyright i 24 kontrakty import-linter bez błędów.
