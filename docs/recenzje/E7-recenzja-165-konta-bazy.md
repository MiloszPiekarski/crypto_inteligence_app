# Niezależna recenzja PR #165 (konta bazy, worker, agents-report)

- **Kiedy:** 1.12.2026, przed scaleniem #165 (#155). Osobny agent bez kontekstu budowy, tylko do odczytu (zgoda właściciela).
- **Źródło:** raport końcowy recenzenta przeniesiony bez zmian treści z zapisu sesji
  (ścieżki do plików roboczych zastąpione opisem; te pliki nie zostały zachowane).
- **Co z tym zrobiono:** I1, M1, M2, M3: asercje w `ensure-writer-role.sh` i `ensure-api-role.sh` (wpisy ACL w `_timescaledb_internal`, opcja GRANT, MAINTAIN, funkcje SECURITY DEFINER); I2: jawny wyjątek rollbacku w `infra/compose/staging/deploy.sh`; I3: zapis do skompresowanych chunków testowany na Timescale (`test_writer_role_script.py`, kompresja i upsert); M4: uprawnienia do kolumn; M5: odrzucenie `as_of` z przyszłości w workerze; M6: heartbeat na każde zdarzenie. Wszystko w #165 (commit `40e412a` na gałęzi).

Uwaga wstępna: w trakcie recenzji zmiana została zacommitowana (1fa30dc na `claude/E7-worker-api`). Potem w drzewie roboczym pojawiła się poprawka obu skryptów ról: wyjątek w pg_shdepend zawężony do `relkind='r'` w `_timescaledb_internal`, a kontrola sekwencji pomija teraz schematy pg_/Timescale. Recenzowałem stan z dysku. Niczego w repo nie zmieniałem. Scratchową bazę `rev1` i role `rv_*` usunąłem, `e7` jest nietknięta.

Jak testowałem: kopia `ensure-writer-role.sh` z jedną podmianą (`goatcash_%s` → `rv_%s`, sama logika bez zmian) i atrapa `docker`, na PG16 w bazie skopiowanej z `e7`. Wyniki istniejących testów:

- `test_writer_role_script.py`: 75 passed;
- `test_pgstore.py` i `test_agent_db.py` na kontach skryptu: passed, więc lista uprawnień wystarcza kodowi na PG16 bez Timescale;
- `test_feature_db.py`: tu nie ruszył, bo wymaga Dockera.

## IMPORTANT

**I1. Asercja przepuszcza dowolne uprawnienie do dowolnej tabeli w `_timescaledb_internal`** (`ensure-writer-role.sh`, pierwsza kontrola z wykluczeniem `\_timescaledb%` około l. 108 oraz wyjątek pg_shdepend około l. 156–161; to samo w `ensure-api-role.sh` około l. 104–107).

- Scenariusz: ktoś nadał `DELETE, TRUNCATE` na chunku hypertable kontu ingest albo `SELECT` na dowolnej tabeli w tym schemacie kontu worker. Skrypt kończy się kodem 0, a konto zachowuje uprawnienie.
- Zweryfikowane na PG16 (schemat `_timescaledb_internal` z `USAGE` dla PUBLIC jak w Timescale):
  - `GRANT SELECT, DELETE, TRUNCATE ON _timescaledb_internal._hyper_1_1_chunk TO rv_ingest` → `rc=0`;
  - `CREATE TABLE _timescaledb_internal.secret_copy AS SELECT * FROM public."user"` z `GRANT SELECT` dla rv_worker → `rc=0`, a worker czyta tę tabelę.
- Działa to także po dzisiejszym zawężeniu do `relkind='r'`.
- UNVERIFIED: czy `REVOKE ALL ON ALL TABLES IN SCHEMA public` w Timescale odbiera też uprawnienia nadane bezpośrednio na chunkach. Jeśli nie, uprawnienie usunięte kiedyś z listy zostanie na chunkach po cichu.
- Poprawka: tabela z `_timescaledb_internal` przechodzi tylko wtedy, gdy jest chunkiem (albo chunkiem kompresji) hypertable z listy, ustalonym przez `_timescaledb_catalog`. Jej uprawnienia muszą być podzbiorem listy rodzica. Uwaga: od Timescale 2.29 zmieniły się kolumny katalogu (`relid` zamiast `schema_name`/`table_name`, brak `compressed_chunk_id`).

**I2. Pierwsze wdrożenie tej zmiany nie ma działającego rollbacku** (`deploy.sh:68–76` i `126–129`).

- Przed `up` skrypt odbiera `goatcash_ingest` członkostwo w `goatcash_app` i `goatcash_readonly`, a migracja 0006 jest już wykonana.
- Jeśli `up --wait` albo test dymny padnie, `rollback` uruchamia `compose $PREV up` z nowym `compose.yaml`. Wtedy:
  - stary ingest robi `SET ROLE goatcash_app`, dostaje permission denied i wpada w pętlę restartów;
  - usługa `worker` startuje na starym obrazie, w którym nie ma `goatcash/agents/__main__.py`, i też pada w pętli;
  - `up --wait` w rollbacku zawodzi.
- Skutek: staging zostaje bez ingestu do następnego udanego wdrożenia.
- Ponowne wdrożenie starszego commitu też nie przejdzie: stary `ensure-ingest-role.sh` wymaga pustego pg_shdepend, a konto ma teraz bezpośrednie GRANT-y.
- Weryfikacja: analiza kodu. `compose_staging_test.sh` testuje rollback tylko między dwoma obrazami z nowym kodem.
- Poprawka: zapisać to jawnie (runbook: przy porażce pierwszego wdrożenia naprawiać do przodu) albo na czas przejścia zostawić w nowym obrazie zgodność wstecz.

**I3. UNVERIFIED (nie ma tu Timescale): zapis do skompresowanych chunków bez DELETE.**

- Dotyczy `candles_ref` (ingest, `ON CONFLICT DO UPDATE`) i `feature_values` (worker, `ON CONFLICT DO UPDATE`, np. `candle.closed` dla starej świecy albo przeliczenie nowej pary). Kompresja włącza się po 90 dniach.
- Wcześniej `goatcash_app` miał DELETE, nowe konta go nie mają. Jeśli Timescale sprawdza uprawnienia przy dekompresji segmentu albo przy wstawianiu do `compress_hyper_*`, upsert w starym zakresie skończy się `permission denied`.
- Poprawka: test bazy na obrazie Timescale. Kolejno `compress_chunk(...)`, potem upsert kontem ingest do `candles_ref` i kontem worker do `feature_values` w skompresowanym zakresie.

## MINOR

**M1. Opcja GRANT OPTION od innego nadającego przeżywa skrypt** (asercja l. 102–117 sprawdza `has_*_privilege` bez `WITH GRANT OPTION`).

- Zweryfikowane: rola `rv_g` z grant option nadała `UPDATE ON event_outbox TO rv_ingest WITH GRANT OPTION` → skrypt `rc=0`. Potem jako rv_ingest `GRANT UPDATE ON event_outbox TO PUBLIC` się udało i `goatcash_api` ma UPDATE na outbox. Asercja API złapie to dopiero przy następnym wdrożeniu.
- Poprawka: w pierwszej kontroli dodać `has_table_privilege(me, oid, priv || ' WITH GRANT OPTION')` (to samo dla kolumn).

**M2. Brak MAINTAIN (PG17, staging to pg17) na liście sprawdzanych uprawnień** (l. 105–106; to samo w asercji API).

- MAINTAIN od innego nadającego na tabeli z listy albo na chunku przechodzi niezauważony. Daje `LOCK ... ACCESS EXCLUSIVE`, `CLUSTER`, `REINDEX`. Tabele spoza listy łapie pg_shdepend.
- UNVERIFIED: PG16 nie ma MAINTAIN, więc nie dało się tego odtworzyć.
- Poprawka: dodać `('MAINTAIN')` przez `has_table_privilege`.

**M3. Uprawnienia przez PUBLIC do funkcji nie są sprawdzane.**

- Zweryfikowane: funkcja `SECURITY DEFINER` w `public` (domyślnie EXECUTE dla PUBLIC) czytająca `public."user"` → skrypt `rc=0` i worker czyta e-maile.
- W obecnym schemacie (PG16, bez Timescale) takich funkcji nie ma (zapytanie zwróciło 0 wierszy). Funkcje samego Timescale: UNVERIFIED.
- Poprawka: asercja „brak funkcji `prosecdef` z EXECUTE dla konta, poza członkami rozszerzeń” (przez `pg_depend` z `deptype 'e'`).

**M4. Uprawnienia szersze niż potrzebuje kod** (hardening, poza literą #155).

- Kod aktualizuje tylko te kolumny:
  - `evidence.status`;
  - `agents.kind`, `description`, `active`;
  - `event_outbox.published_at`;
  - `feature_values.value`, `status`, `data_cutoff`, `ingested_at`.
- Mimo to UPDATE jest nadany na całych tabelach:
  - przejęty worker może przepisać treść dowodu razem z `content_hash`, czyli obejść „zapis przed faktem”, albo wstawić dowód z cofniętym `created_at`;
  - przejęty ingest może zmienić `payload` zdarzeń `evidence.published` i `features.ready` przed ich przekazaniem.
- Poprawka: GRANT na kolumnach, co wymaga rozszerzenia formatu listy w skrypcie.
- Do tego UPDATE na tabeli pozwala na `LOCK TABLE ... ACCESS EXCLUSIVE` (np. ingest na `candles_ref` blokuje odczyty API). Tego nie da się uniknąć przy UPDATE.

**M5. Fałszywe zdarzenia przez Valkey** (`worker.py:86–99`).

- Valkey jest bez ACL, więc przejęty ingest może wysłać `features.ready` z `as_of` w przyszłości. Worker sprawdza tylko „za stare” (`as_of + horyzont <= now`) i zapisze dowody z przyszłym `as_of`.
- Poprawka: odrzucać `as_of > now` z małym zapasem.

**M6. Pierwszy start workera: zaległości w strumieniu** (UNVERIFIED).

- Grupa `features` powstaje z `id="0"` po przeliczeniu historii, więc worker przetwarza do ok. 20 tys. zaległych `candle.closed` (`STREAM_MAXLEN`). Każde zdarzenie BTC przelicza wszystkie pary z pełnej historii.
- Heartbeat jest odświeżany raz na obieg pętli (do 100 wiadomości). Jeśli obieg przekroczy 900 s, healthcheck uzna kontener za unhealthy i restart zacznie od nowa.
- Wartości i tak są już w bazie (brak zmian, brak zdarzeń), więc chodzi tylko o czas.
- Poprawka: heartbeat w handlerze albo mniejszy `count` przy pierwszym starcie.

## Bez problemu (z uzasadnieniem)

- **Członkostwa, atrybuty, własność, uprawnienia domyślne, baza, parametry, large objects, inna baza w klastrze:** wszystko łapie pg_shdepend (`deptype` inny niż `a`, `classid` inny niż `pg_class`, `dbid` inny niż bieżąca baza) albo `pg_auth_members`. Pokrywają to testy, a dodatkowo sprawdziłem, że grant w drugiej bazie przerywa wdrożenie (fail-closed). Członkostwo przez rolę pośrednią wymaga członkostwa bezpośredniego, a to jest sprawdzane.
- **Wykluczenie schematów `pg_%`:** schematów z przedrostkiem `pg_` nie da się utworzyć bez `allow_system_table_mods`.
- **`psql -1` z `\gexec`, `ON_ERROR_STOP` i tabelą tymczasową `ON COMMIT DROP`:** wszystko atomowe, błąd asercji cofa też hasło (test to sprawdza). Ponowne uruchomienie jest idempotentne. Na serwerze odtworzonym z kopii rola wraca razem z bazą, a skrypt ustawia nowe hasło. Trwające sesje widzą stare ACL do commitu.
- **Hasło:**
  - do psql idzie przez stdin (`printf` to builtin powłoki), nie ma go w argumentach procesu;
  - `log_statement` i `log_min_error_statement` są wyłączone;
  - pg_stat_statements normalizuje stałe w `SELECT format(...)`, a `ALTER ROLE` jako polecenie narzędziowe nie jest śledzone przy `track_utility=off`;
  - zostaje tylko chwilowa widoczność w `pg_stat_activity` dla superużytkownika i `pg_read_all_stats` (ryzyko pomijalne);
  - do logu CI nic nie trafia.
- **Lista uprawnień kontra kod:**
  - `ON CONFLICT DO UPDATE ... RETURNING` (feature_values, agents, candles_ref, dq_status, ingest_checkpoints, assets/instruments) ma SELECT+INSERT+UPDATE;
  - `ON CONFLICT DO NOTHING` (feature_sets, candles, evidence, forecast_outcomes) wymaga tylko INSERT;
  - kolumny IDENTITY i sprawdzanie FK nie wymagają uprawnień do sekwencji ani REFERENCES;
  - DELETE i `FOR UPDATE` nie są używane;
  - testy bazy przechodzą na tych kontach.
- **agents-report.yml:**
  - polecenie zdalne jest stałe, workflow nie ma wejść, więc nie ma wstrzykiwania;
  - klucz SSH tylko do pliku;
  - `run --rm --no-deps` nie dotyka działających usług, a sesja raportu ma `default_transaction_read_only`.
  - Drobiazgi: po przerwaniu runnera kontener może dalej liczyć na serwerze (tylko obciążenie), a markdown z raportu trafia bez filtrowania do Summary.
- **`recompute_missing`:** `with conn:` zamyka osobne połączenie i to jest w porządku. Każda para to jedna transakcja, więc warunek „para bez wartości” jest spójny. Heartbeat przed przeliczeniem sprawia, że `up --wait` nie czeka na całe przeliczenie.

Skrypty i atrapa z reprodukcji: (katalog roboczy sesji recenzenta, niezachowany).
