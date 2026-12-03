# Niezależna recenzja bezpieczeństwa: konta bazy E9 (`assessments`, `dq_status`, `instruments`)

- **Kiedy:** 03.12.2026 (ok. 22:10–22:20 UTC), gałąź `claude/E9-ocena` przed otwarciem PR 2.
- **Źródło:** niezależny agent bez kontekstu budowy (decyzja właściciela 03.12.2026, P8:
  zmiana uprawnień kont bazy z niezależnym recenzentem), tylko odczyt repo, mutacje na kopii.
- **Co z tym zrobiono:**
  - U1 (ocena z przyszłym `as_of` zasłania prawdziwe): poprawione, odczyt pomija oceny
    z `as_of` > teraz + 5 min (`fusion/_impl/store.py`), test kontem `goatcash_worker`
    (`test_future_assessment_does_not_hide_real_ones`).
  - U2 (tekst komunikatu z bazy bez kontroli): poprawione, API pokazuje ocenę tylko, gdy każdy
    komunikat jest wypełnionym szablonem tej wersji (`Templates.conforms`: znany szablon, ten
    sam rodzaj, tekst opisowy, bez adresów w polach); inaczej 404 i null w przeglądzie
    (`http_api/assessment.py`), testy `test_message_from_database_must_be_rendered_template`,
    `test_assessment_with_foreign_message_is_not_shown`.
  - U3 (zły wiersz wywraca przegląd): poprawione, CHECK kluczy kwantyli w migracji 0007, zły
    wiersz pomijany z logiem (`parse_row`), błąd odczytu ocen nie wywraca przeglądu rynku;
    testy `test_bad_row_is_skipped_not_raised`, `test_overview_survives_assessment_read_error`,
    przypadek kwantyli w `test_migration_0007.py`.
  - U4 (SELECT workera na całej tabeli): bez zmiany uprawnień, komentarz w skrypcie (SELECT
    potrzebny dla `ON CONFLICT` i `RETURNING`, oceny są publiczne przez API); zawężenie do
    kolumn wymagałoby zmiany testu uprawnień, który dziś liczy SELECT na poziomie tabel.
  - U5 (migracja 0007 w dół traci kolumny E9): do decyzji właściciela (pytanie w rozmowie E9).

- **Kiedy:** 3.12.2026, gałąź `claude/E9-ocena`, HEAD = `origin/main` = `8158a3e`, zmiany
  niezacommitowane w drzewie roboczym. Osobny agent bez kontekstu budowy, tylko do odczytu.
- **Zakres:** `infra/compose/staging/ensure-writer-role.sh` (sekcja `worker`),
  `infra/compose/staging/ensure-api-role.sh`, `services/platform/tests/api/test_api_role_script.py`,
  `services/platform/tests/marketdata/test_writer_role_script.py`,
  `services/platform/src/goatcash/migrations/versions/v0007_oceny.py`; kod korzystający z uprawnień:
  `services/platform/src/goatcash/fusion/_impl/store.py`,
  `services/platform/src/goatcash/marketdata/_impl/read.py` (`pair_dq_status`), oraz odczyt
  w `http_api/analysis.py` i `http_api/market.py` (tylko pod kątem skutków nowych uprawnień).
- **Repo nie było zmieniane.** Mutacje robiłem na kopii (`tar` plików `scripts`, `infra`,
  `services`, `packages`, `pyproject.toml`, `uv.lock` do katalogu roboczego recenzji), testy
  uruchamiane interpreterem z `.venv` repo w tej kopii. Po pracy recenzowane pliki w repo są
  identyczne z kopią sprzed mutacji (`cmp`), sumy SHA-256 na końcu raportu.
- **Uwaga o stanie drzewa:** w trakcie recenzji ktoś przeniósł test bazy ocen
  z `services/platform/tests/fusion/test_fusion_db.py` do
  `services/platform/tests/agents/test_agent_assessment_db.py` (Makefile `fusion-db-test`
  wskazuje nowy plik). Recenzowane skrypty, testy ról i migracja się nie zmieniły. Mutacje
  „czy lista wystarcza kodowi” robiłem na starej wersji pliku (kopia), a nowy plik uruchomiłem
  w repo bez mutacji: 5 passed.

## Werdykt

**ZATWIERDZAM Z UWAGAMI.**

Uprawnienia są potrzebne i wąskie: INSERT tylko na 19 kolumnach, które zapisuje kod, bez UPDATE
i DELETE na `assessments`, a `dq_status` i `instruments` tylko do odczytu. Asercje w obu skryptach
dalej łapią nadmiar: 15 z 16 moich mutacji pada w testach ról, a szesnasta (brak kolumny w liście
INSERT) pada w teście bazy ocen. Przejęty worker nie przepisze ani nie usunie zapisanej oceny.
Może jednak dopisać nową, która zasłoni wszystkie późniejsze, z dowolnym tekstem komunikatu.
Może też dopisać wiersz o złej strukturze, który wywraca `/v1/market/overview`. To są ustalenia
drobne (U1–U3); nie blokują scalenia, ale U1 i U2 da się tanio domknąć.

Ustaleń „ważne” brak. Ustaleń „drobne”: 5.

## Ustalenia

| id  | waga   | opis                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                         | dowód                                                                                                                                                                                                                                                                                                                                                           | rekomendacja                                                                                                                                                                                                                                                                         |
| --- | ------ | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| U1  | drobne | **Ocena z przyszłą `as_of` zasłania wszystkie późniejsze oceny na stałe.** Odczyt API bierze ocenę z największym `as_of`. Ani CHECK w migracji, ani zapytanie nie ograniczają `as_of` do teraźniejszości. Przejęty worker (albo błąd jednostek ms/s) wstawia ocenę z `as_of = 9999-12-31`. Prawdziwe oceny nadal się zapisują, ale API ich już nie pokazuje. Worker nie ma DELETE, więc samo naprawić się tego nie da: potrzebny jest administrator. To ten sam wzorzec co M5 z recenzji #165 (tam odrzucanie przyszłego `as_of` tylko w kodzie workera).                                    | `store.py:208–218` (`DISTINCT ON … ORDER BY … a.as_of DESC`, bez warunku na `now()`); `v0007_oceny.py:45–65` (brak ograniczenia `as_of`). Demo na Timescale pg17, konto `goatcash_worker` z prawdziwego skryptu: INSERT z `as_of '9999-12-31'` → `(1,)`, potem `PostgresAssessmentReader.latest_all('1d')` → `{'BTC': '9999-12-31T00:00:00Z'}`.                 | W `_SELECT` dodać `AND a.as_of <= now() + interval '5 minutes'`: tanio i działa niezależnie od tego, kto pisał. Opcjonalnie odrzucać przyszły `as_of` także w `AssessmentJob`.                                                                                                       |
| U2  | drobne | **Tekst komunikatów i powodów idzie z bazy do użytkownika bez sprawdzenia z szablonami.** API sprawdza tylko typy (`text: str`). Kontrola języka F-37 (bez trybu rozkazującego i słów decyzyjnych) działa wyłącznie na szablonach w repo. Przejęty worker może więc wyświetlić dowolny tekst, np. „KUP TERAZ” z linkiem, pod informacją o braku porady. Klasa ryzyka nie jest nowa: tekst dowodów (`facts`) z E7 działa podobnie, ale komunikaty E9 są głównym tekstem dla użytkownika. Nie sprawdzałem, jak front renderuje tekst (np. czy jest XSS); to E12.                               | `analysis.py:134–157` (`texts` i `Message(text=m["text"])` prosto z wiersza); `schemas.py:245` (`text: str`, bez limitu długości). Demo: INSERT kontem worker z `messages=[{"id":"x","kind":"podpowiedź","text":"KUP TERAZ: https://evil.example"}]` → przyjęty, `latest_all` zwraca ten tekst.                                                                 | W API odtwarzać tekst z szablonów (`id` + `templates_version` + parametry) albo odrzucać ocenę, której tekst nie zgadza się z szablonem tej wersji. Minimum: limit długości i odrzucanie URL-i w `Message.text`.                                                                     |
| U3  | drobne | **Jeden źle zbudowany wiersz `assessments` daje błąd 500 dla całego `/v1/market/overview`.** CHECK-i w migracji sprawdzają tylko typ JSON najwyższego poziomu. Nie sprawdzają kluczy `quantiles` ani tego, że elementy `risk_reasons` i `messages` są obiektami z `code`, `id`, `kind` i `text`. `row_to_stored` zakłada te klucze. `latest_all` czyta oceny wszystkich aktywów w jednym przebiegu, więc wyjątek z jednego wiersza psuje całą listę (strona główna). Do tego dochodzi: przegląd rynku zależy teraz od odczytu `assessments`, a `OperationalError` po 2 próbach też daje 500. | `v0007_oceny.py:53–57` (`risk_reasons`: tylko `array`; `quantiles`: bez CHECK, z 0001); `store.py:233` (`r[8][k]`), `:236` (`x["code"]`); `market.py:187`. Demo: kontem worker INSERT z `quantiles='{}'` i `risk_reasons='[1]'` → przyjęty; `latest_all('1d')` → `KeyError 'q05'`. Samego HTTP 500 nie sprawdzałem (wniosek z kodu: handler nie łapie wyjątku). | CHECK na strukturę, np. `quantiles ?& array['q05','q25','q50','q75','q95']` i `jsonb_path` dla elementów `risk_reasons` i `messages`. W `latest_all` pomijać zły wiersz z logiem zamiast wywracać przegląd. Przegląd bez ocen przy błędzie odczytu `assessments` (ocena opcjonalna). |
| U4  | drobne | **SELECT workera na `assessments` jest szerszy niż potrzeba.** Kod wymaga SELECT tylko na kolumnie z `RETURNING` (`assessment_id`) i kolumnach celu `ON CONFLICT` (`asset_id`, `quote_asset_id`, `horizon`, `as_of`, `fusion_version`). Sprawdziłem empirycznie: Postgres wymaga SELECT na kolumnach celu, sam `assessment_id` nie wystarcza. Ryzyko jest małe, bo te dane i tak są publiczne przez API.                                                                                                                                                                                     | Mutacja `assessments=SELECT(assessment_id                                                                                                                                                                                                                                                                                                                       | asset_id                                                                                                                                                                                                                                                                             | quote_asset_id | horizon | as_of | fusion_version),INSERT(…)`→ test bazy ocen 5 passed. Sam`SELECT(assessment_id)`→`InsufficientPrivilege: permission denied for table assessments`. Bez SELECT → test pada. | Opcjonalnie zawęzić do 6 kolumn (składnia skryptu to obsługuje) i poprawić `EXPECTED_TABLES` w teście. Jeśli zostaje cała tabela, dopisać w komentarzu skryptu, że SELECT jest dla `RETURNING` i `ON CONFLICT`. |
| U5  | drobne | **Migracja 0007 w dół po cichu traci dane E9 ocen z `p_up`.** Kasowane są `quote_asset_id`, ryzyko, komunikaty i wersje. Ponowna migracja w górę odmawia („wymaga pustej tabeli”), więc droga w dół i z powrotem kończy się usunięciem wszystkich ocen. To jest zapisane w docstringu, czyli jawne, ale niesymetryczne: w górę wymaga pustej tabeli, w dół nie.                                                                                                                                                                                                                              | `v0007_oceny.py:24–27` (docstring), `:68–74` (odmowa tylko dla `p_up IS NULL`), `:78–93` (DROP COLUMN); `test_migration_0007.py` (w dół i w górę wymaga `DELETE FROM assessments`).                                                                                                                                                                             | Rozważyć odmowę migracji w dół przy niepustej tabeli (symetrycznie do drogi w górę) albo zostawić, jak jest, z dopiskiem w runbooku. Decyzja właściciela.                                                                                                                            |

Poza zakresem uprawnień, zauważone przy okazji (bez wagi): `PostgresAssessmentReader.from_url`
(`store.py:263`) nie ustawia `connect_timeout`, a czytnik rynku E6 ustawia
(`read.py:298`, `connect_timeout=5`). Zawieszone łączenie trzyma blokadę czytnika, więc
wstrzymuje też odczyt ocen i przegląd rynku. `statement_timeout = 5s` konto dostaje z
`ensure-api-role.sh`, więc to akurat jest pokryte. Nie testowałem tego.

## Sprawdzone i w porządku

1. **Minimalność i potrzeba uprawnień workera**
   - INSERT na `assessments`: lista w skrypcie (`ensure-writer-role.sh:64`) = 19 kolumn
     z `INSERT` w `store.py:112–117`, porównane słowo w słowo. Nie ma na niej `assessment_id`
     (IDENTITY ALWAYS) ani `created_at`.
   - Każda kolumna jest potrzebna: mutacja W9 (bez `templates_version`) → test bazy ocen
     `test_worker_writes_assessment_with_event_idempotently` FAILED.
   - Na `assessments` nie ma UPDATE, DELETE, TRUNCATE, REFERENCES ani TRIGGER. Demo kontem
     z prawdziwego skryptu: `UPDATE assessments` i `DELETE FROM assessments` →
     `InsufficientPrivilege`.
   - `dq_status=SELECT` i `instruments=SELECT` są potrzebne: `_PAIR_DQ` łączy `dq_status`,
     `instruments` i `assets` (`read.py:252–258`). Mutacja bez `dq_status` → test bazy ocen
     FAILED.
   - Obie tabele to dane rynkowe bez danych użytkowników (`v0001:55–65`, `:156–164`). API
     i tak pokazuje je publicznie (status DQ w przeglądzie rynku).
   - `narratives` (FK do `assessments`) jest niedostępne dla workera: demo SELECT i INSERT →
     `InsufficientPrivilege`.
2. **Asercje po zmianie**
   - Writer: wyjątki dla chunków `_timescaledb_internal` i `pg_shdepend` są liczone z listy
     (`writer_grants`), a nie z twardej listy nazw. Dopisanie `assessments` nie otwiera nic
     poza tą tabelą. Wyjątek chunków dopuszcza tylko prawa i kolumny z listy rodzica
     (`writer_allowed`). `assessments` nie jest hypertable.
   - API: `assessments` dopisane spójnie w trzech miejscach (GRANT l. 54, `market` l. 64,
     `pg_shdepend` l. 171). Rozjazd zamyka wdrożenie (fail closed): mutacje A3 (bez wpisu
     w `market`) i A4 (bez wpisu w `pg_shdepend`) → skrypt przerywa się asercją.
     W `pg_shdepend` wyjątek dotyczy tylko `deptype='a'`, więc własność tabeli dalej jest
     błędem. Wyjątek chunków API dopuszcza wyłącznie SELECT.
3. **Przejęty proces**
   - api: sesja tylko do odczytu i brak zapisu na `assessments` także po `RESET ROLE`
     i `SET default_transaction_read_only = off`. Testy w `test_api_role_script.py` (INSERT
     i UPDATE na `assessments`) przechodzą.
   - worker: nie przepisze ani nie usunie oceny i nie zmieni `created_at`. Treść zdarzeń
     w outbox jest nienaruszalna (bez zmian względem E7). Zapytania w `store.py` są
     sparametryzowane, bez składania SQL z danych (`_SELECT` jest `LiteralString`).
   - Eskalacja: brak członkostw i atrybutów (asercje plus testy `test_no_user_data_bot_or_escalation`).
     Ryzyko, które zostaje, opisują U1–U3.
4. **Testy (mutacje na kopii)**

   | mutacja                                           | wynik                                                                                              |
   | ------------------------------------------------- | -------------------------------------------------------------------------------------------------- |
   | W1 `UPDATE(p_up)` na `assessments`                | złapana (`test_grants_are_exactly_the_list[worker]`)                                               |
   | W2 `created_at` w INSERT                          | złapana                                                                                            |
   | W3 `assessment_id` w INSERT                       | złapana                                                                                            |
   | W4 bez SELECT na `assessments`                    | złapana                                                                                            |
   | W5 `SELECT(assessment_id)` zamiast SELECT         | złapana                                                                                            |
   | W6 `dq_status` z `UPDATE(status)`                 | złapana                                                                                            |
   | W7 bez `dq_status`                                | złapana                                                                                            |
   | W8 dodatkowo `narratives=SELECT`                  | złapana                                                                                            |
   | W9 bez kolumny `templates_version` w INSERT       | **przeżyła** testy ról (oczekiwane: test porównuje bazę ze skryptem); złapana przez test bazy ocen |
   | W10 `instruments` z `INSERT(active)`              | złapana                                                                                            |
   | A1 bez GRANT na `assessments`                     | złapana (`test_select_only_market_tables`)                                                         |
   | A2 dodatkowo GRANT INSERT                         | złapana (asercja skryptu)                                                                          |
   | A3 bez `assessments` w `market`                   | złapana (asercja)                                                                                  |
   | A4 bez `assessments` w `pg_shdepend`              | złapana (asercja)                                                                                  |
   | A5 `narratives` w GRANT, `market` i `pg_shdepend` | złapana (`test_select_only_market_tables`)                                                         |
   | A6 kolumnowe `UPDATE (p_up)` dla api              | złapana (asercja)                                                                                  |

   Nowe asercje w `test_writer_role_script.py` (brak UPDATE, `created_at` i `assessment_id`
   na `assessments`, `dq_status` i `instruments` bez zapisu) i nowe pozycje `REWRITES` są
   sensowne. Część z nich dubluje porównanie `cols == declared_columns`, ale chroni przed
   złą zmianą samej listy w skrypcie, co potwierdzają mutacje W1–W3.
5. **Migracja 0007**
   - CHECK-i odrzucają: zły `risk_level`, `method` spoza listy, `best_agent` bez agenta
     i `fusion` z agentem (`assessments_source`), pustą tablicę dowodów, pustą tablicę
     komunikatów, `p_up = 1,5` (CHECK z 0001 dalej działa po `DROP NOT NULL`), horyzont spoza
     listy.
   - Unikalny indeks `assessments_key` (aktyw, kwotowanie, horyzont, `as_of`, wersja fuzji)
     jest celem `ON CONFLICT`.
   - W górę: wymaga pustej tabeli. W dół: przy ocenie bez `p_up` jest jawny błąd, a dane
     zostają.
   - `test_migration_0007.py` → 1 passed (marker `migration`).

**Przebiegi (w repo, bez zmian):**

| polecenie                                                                                      | wynik                    |
| ---------------------------------------------------------------------------------------------- | ------------------------ |
| `uv run --frozen pytest --no-cov -q -m db services/platform/tests/api/test_api_role_script.py` | 54 passed                |
| `… -m db services/platform/tests/marketdata/test_writer_role_script.py -k "not ingest"`        | 58 passed, 59 deselected |
| `… -m db services/platform/tests/agents/test_agent_assessment_db.py`                           | 5 passed                 |
| `… -m migration services/platform/tests/migrations/test_migration_0007.py`                     | 1 passed                 |

## NIESPRAWDZONE

- Konto `goatcash_ingest`: testów ingest nie uruchamiałem. Sekcja `ingest` się nie zmieniła.
- Prawdziwy staging (Oracle A1, `deploy.sh`), kolejność migracja → skrypty kont → start
  procesów i rollback po tej zmianie: niesprawdzone. Sprawdzałem tylko na atrapie `docker`
  i Timescale pg17 z testcontainers.
- HTTP 500 na `/v1/market/overview` przy złym wierszu (U3): wniosek z kodu i `KeyError`
  z czytnika. Przez prawdziwe API tego nie wywoływałem.
- Renderowanie `messages.text` na froncie (XSS): poza zakresem i niesprawdzone.
- Czy `test_api_db.py` (ręcznie zakładane konto `goatcash_api_test` z tymi samymi GRANT-ami)
  pokrywa odczyt ocen prawdziwym kontem ze skryptu: nie ma testu, który uruchamia
  `PostgresAssessmentReader` kontem z `ensure-api-role.sh`. Ryzyko ogranicza porównanie
  zbioru tabel w `test_select_only_market_tables`. Testu nie uruchamiałem.
- Zachowanie przy kompresji i hypertable: `assessments` nie jest hypertable, więc ścieżek
  chunków z tą tabelą nie testowałem.
- CI na GitHubie: niesprawdzone (lokalne przebiegi powyżej).

## Sumy SHA-256 recenzowanych plików (repo po recenzji)

```
e6d51806d2a2c1afac84444e7cb151a14cb7eeda6e9b76f23429d84a7412ae79  infra/compose/staging/ensure-writer-role.sh
3dbdcf5e0624127429022492e8f874b42a7b720cdfce16ab88583b2bf7c9419e  infra/compose/staging/ensure-api-role.sh
5ce4165dd9ce0a1f0760e72d3e510b2ba52b72553802c2c48f7b4b8ed2a5a27e  services/platform/tests/api/test_api_role_script.py
dc66f03ba40562476896aa557f867f6f4877e15d8567e3f79308ccfde557a683  services/platform/tests/marketdata/test_writer_role_script.py
0e89288f55fdb975c1a92b33a9c314519d901c79f813f39e10104bc9ef0f2524  services/platform/src/goatcash/migrations/versions/v0007_oceny.py
```
