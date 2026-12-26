# Recenzja: proces uczenia E11a i konto `goatcash_learning` (rozmowa 06)

Niezależny recenzent (osobny agent), 25.12.2026. Obowiązkowy według „Tryb ścieżki produktu”
pkt 5 (uprawnienia bazy, sekret: hasło konta). Zakres: gałąź `claude/E11a-proces-uczenia`,
commit 647c20a0 (proces `python -m goatcash.learning`, `ensure-writer-role.sh learning`,
`db_secret` w `deploy.sh`, usługa `learning` w `compose.yaml`, testy), decyzja 22 w
`docs/produkt/stan/06.md`.

**Werdykt pierwszego przejścia: odrzucam** (jeden błąd blokujący: test bazy padał na danych
startowych). Projekt uprawnień oceniony jako poprawny i minimalny; granica F-24 zachowana.

## Ustalenia i poprawki (commit 5442383c)

| Nr  | Waga      | Ustalenie                                                                                                                                                                                                                                                         | Poprawka                                                                                                                                                                      |
| --- | --------- | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| B1  | blokujące | `test_learning_collector_db.py`: sygnał `invalidated` z wejściem łamie CHECK `signals_settlement` (v0010), fikstura pada, żaden test bazy nie sprawdza listy uprawnień; G11a jest w `gate-next` (poza `ci-ok`), więc błąd przeszedłby niezauważony do `deploy.sh` | `invalidated` bez `entry_at` i `entry_price`; dowód: skrypt i 3 testy bazy przeszły na PG16 (niżej)                                                                           |
| W1  | ważne     | heartbeat odświeżany także po nieudanym obiegu: złe hasło albo brak uprawnienia = zdrowy kontener bez postępu                                                                                                                                                     | heartbeat tylko po udanym obiegu; 3 porażki z rzędu = wyjście kodem 1 (widoczne restarty); test `test_persistent_failure_exits_without_heartbeat`                             |
| W2  | ważne     | łapane tylko `psycopg.Error` i `ValueError`; inny wyjątek kończy proces pętlą restartów bez opisu                                                                                                                                                                 | `except Exception` na granicy obiegu (log samej nazwy klasy) i próg z W1                                                                                                      |
| 1   | drobne    | `strategy_id` dłuższy niż 80 znaków przy długim `signal_type` cofałby partię w każdym obiegu                                                                                                                                                                      | `length(s.signal_type) <= 76` w zapytaniu                                                                                                                                     |
| 2   | drobne    | reżim z bieżącej wersji cen; przy luce w danych okno sięga dni wstecz                                                                                                                                                                                             | ciągłe okno: 224 świece w ostatnich 225 h, inaczej `brak_historii` (test luki); wersje „jak wiedzieliśmy wtedy” (`candles_ref_versions`) jako jawne ograniczenie w docstringu |
| 3   | drobne    | `check_features` jest tu tautologią (wszystkie cechy znane w `as_of`)                                                                                                                                                                                             | docstring: gwarancję daje baza (brak UPDATE kolumn planu, CHECK `signals_written_before`)                                                                                     |
| 4   | drobne    | docstring i komentarz `_DOWN` v0030 opisują model „konto z członkostwem”                                                                                                                                                                                          | opis zmieniony na „rola = konto procesu” (bez zmiany SQL migracji)                                                                                                            |
| 5   | drobne    | asercja skryptu nie sprawdza ról, które są członkami konta (dawna rola grupowa)                                                                                                                                                                                   | skrypt odbiera członków konta, asercja `member = me OR roleid = me`; sonda członka w teście bazy                                                                              |
| 6   | drobne    | wdrożenie z nową usługą nie ma do czego wrócić (stary obraz bez `goatcash.learning.__main__`)                                                                                                                                                                     | wyjątek jawny w nagłówku `deploy.sh` (naprawa do przodu)                                                                                                                      |
| 7   | drobne    | nieaktualny komentarz w `ci.yml` („konto bazy w kolejnym PR”)                                                                                                                                                                                                     | poprawiony                                                                                                                                                                    |
| 8   | drobne    | fikstura testu bazy zostawia `GOATCASH_DATABASE_URL`                                                                                                                                                                                                              | przywracana w `finally`                                                                                                                                                       |

**Nie zrobione, z uzasadnieniem (decyzja asystenta, zgoda ogólna właściciela 16.12.2026):**
`learning` nie trafił do `KINDS` w `tests/marketdata/test_writer_role_script.py` (test ma
oczekiwania per konto w kilkunastu tabelach i zestawach zapytań; bez Dockera w sesji nie da się
ich iterować). Konto sprawdza `tests/learning/test_learning_collector_db.py` w G11a `db`;
gdyby lista uprawnień kiedyś nie wystarczała albo była za szeroka, asercja skryptu przerywa
wdrożenie przed startem usług (bezpieczna porażka).

## Dowód poza CI

Lokalny PostgreSQL 16 (bez Timescale): tabele `assets`, `candles_ref`, `"user"`, `bot.*` w
kształcie z v0001 oraz SQL `_UP` z v0010 i v0030 bez zmian; prawdziwy
`infra/compose/staging/ensure-writer-role.sh learning` przez `scripts/staging_db_account.py`
(dwa uruchomienia z rzędu, oba z kodem 0, członek roli dodany przed skryptem odebrany), potem trzy
testy z `test_learning_collector_db.py` wywołane na tej bazie: wszystkie przeszły (zbieranie
raz, idempotencja, etykiety i reżim; odmowy `InsufficientPrivilege`; atrybuty i członkostwa
konta). Pełny przebieg na obrazie Timescale ze stagingu: G11a `db` w CI.

## Drugie przejście

Ten sam recenzent, commit 5442383c: **akceptuję z uwagami.** B1, W1, W2 i drobne 1–8 naprawione,
bez nowych błędów blokujących; zmiana asercji członkostwa tylko zaostrza kontrolę innych kont
(w repo nie ma nadań `goatcash_<konto>` innym rolom). Uwagi:

- **U1 (ważne, warunek przed wdrożeniem):** pełny test bazy na obrazie Timescale nie biegnie
  w jobie blokującym. Przed scaleniem: zielony krok `learning-db-test` w jobie `gate-next` G11a
  na ubuntu, przebieg podlinkowany w PR. Przy porażce na stagingu skrypt pada przed `up`
  (`set -e`, jedna transakcja `psql -1`), stare kontenery działają dalej.
- **U2 (drobne, naprawione w kolejnym commicie):** okno reżimu tolerowało jedną brakującą
  świecę wbrew opisowi. Teraz bez tolerancji: 224 świece kończące się ostatnią godziną
  zamkniętą w chwili decyzji (także dla decyzji w połowie godziny), test jednej luki.
- **U3 (drobne, bez zmiany kodu):** krótka awaria bazy może chwilowo dać `unhealthy`, zanim
  proces wyjdzie po trzeciej porażce; do wiedzy przy alertach.
