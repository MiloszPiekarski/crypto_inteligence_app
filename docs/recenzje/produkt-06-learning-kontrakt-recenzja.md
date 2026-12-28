# Recenzja: wyjątki w kontrakcie „learning: bez zapisu ryzyka i zleceń” (rozmowa 06, E11a, 23.12.2026)

Niezależny recenzent (osobny agent), obowiązkowy według „Tryb ścieżki produktu”, pkt 5, bo
zmiana dotyczy granicy F-24 (pętla uczenia nie zapisuje ryzyka i nie składa zleceń).
Przedmiot: gałąź `claude/E11a-learning`, commit 7db9d23e (PR #463) po aktualizacji względem
`main` z #457 i #459.

## Zmiana

Po #459 (Mózg AI, M2) pakiet `goatcash.backtest`, z którego learning korzysta przez
`goatcash.backtest.api`, importuje `goatcash.bot_core.api` (`baselines`, `lab`, `minute_engine`,
`sources`) i `goatcash.stream.api` (`sources`). Kontrakt learning (`allow_indirect_imports =
false`) pękł pośrednio. Plików Mózgu AI nie wolno ruszać (koordynacja), więc kontrakt dostał
`ignore_imports` na dokładnie pięć krawędzi, a `forbidden_modules` nowe pakiety `goatcash.brain`,
`goatcash.events` i `goatcash.onchain`.

## Werdykt recenzenta

Akceptuję z uwagami. Brak problemów blokujących; wyjątki są dziś wąskie.

- `bot_core.api` eksportuje tylko księgę pozycji i prowizje (`_impl/book.py`, `_impl/fees.py`):
  sama biblioteka standardowa, bez I/O, zleceń i bazy.
- `stream` spoza swojego pakietu importuje tylko `goatcash.marketdata.api`; brak SQL, zapisu do
  bazy, ccxt i składania zleceń („orders” tylko jako publiczny kanał odczytu likwidacji OKX).
- Prostszej szczelnej alternatywy bez zmiany plików Mózgu AI nie ma: każdy import
  `goatcash.backtest.api` ładuje te moduły; import z `backtest._impl.*` łamałby konwencję.
- `test_learning_contract_covers_every_package` nadal wymusza wpis każdego nowego pakietu.

## Ustalenia i poprawki

| Nr  | Waga                  | Ustalenie                                                                                                                                                     | Poprawka                                                                                                                                                |
| --- | --------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------- |
| U1  | średnia               | `ignore_imports` wyłącza z grafu wszystko za `stream.api` i `bot_core.api`; gdyby kiedyś zaimportowały np. `ledger`, learning dotarłby do zapisu niezauważony | nowy kontrakt „zaplecze learning (stream, bot_core) bez zapisu” (`allow_indirect_imports = false`, te same zakazy co learning plus `goatcash.learning`) |
| U2  | niska                 | test nie przypinał `ignore_imports`                                                                                                                           | `test_learning_contract_covers_every_package` porównuje listę wyjątków z dokładnie pięcioma krawędziami i sprawdza kontrakt z U1                        |
| U3  | niska (sprzed zmiany) | `goatcash.learning` nie był w `source_modules` kontraktów „tylko przez api” pakietów, z których korzysta                                                      | dopisany do kontraktów `marketdata`, `features`, `backtest`, `common`                                                                                   |
| U4  | kosmetyka             | komentarz mówił o dwóch krawędziach                                                                                                                           | „pięć krawędzi do dwóch pakietów”                                                                                                                       |

Po poprawkach: `uv run lint-imports` 23 kontrakty zachowane, 0 złamanych;
`uv run pytest services/platform/tests/learning` 57 zielonych. Warstwa 3 (rola bazy
`goatcash_learning`, migracja 0030) bez zmian; test bazy w CI (`make learning-db-test`).
