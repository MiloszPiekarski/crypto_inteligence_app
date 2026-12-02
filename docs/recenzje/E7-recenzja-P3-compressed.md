# Krótka niezależna recenzja reguły `X_compressed` (audyt E7: P3)

- **Kiedy:** 1.12.2026, w trakcie #170. Osobny agent bez kontekstu budowy, tylko do odczytu (zgoda właściciela).
- **Źródło:** raport końcowy recenzenta przeniesiony bez zmian treści z zapisu sesji
  (ścieżki do plików roboczych zastąpione opisem; te pliki nie zostały zachowane).
- **Co z tym zrobiono:** W1, W2, D1, D2 w #170 (reguła z ograniczeniem do kolumn, usunięta stara reguła `_compressed_hypertable_%`, przypadki testowe (a)–(e), mutacje 8/8).

Nie zmieniałem plików repo. Reprodukcje są w (katalog roboczy sesji recenzenta, niezachowany): test przechodzi, gdy asercja nie wykryje nadmiarowego uprawnienia. Mutacje skryptów robiłem przez `mutplugin.py` i `mutate.py` w tym samym katalogu. Uruchamiałem wszystko na PG16 bez Timescale. Baza jest posprzątana: nie zostały tabele w `_timescaledb_internal` ani role `r_*`, `e6_*`, `e7_*`. Bazowy przebieg obu plików testów: 155 passed, 1 deselected.

## Ważne

**W1. Writer: reguła `X_compressed` pomija ograniczenie do kolumn** (`ensure-writer-role.sh:215-222`).

- `JOIN writer_grants g ON g.rel = pc.relname AND g.priv = x.privilege_type` nie patrzy na `g.cols` ani na `x.col`.
- Skutek: ingest ma UPDATE tylko na wybranych kolumnach `candles_ref`, a worker na wybranych kolumnach `feature_values`. Mimo to UPDATE na całej tabeli `X_compressed` przechodzi.
- Dowód: przypadek `test_writer[kolumny]` (GRANT SELECT, UPDATE na `r_k_compressed`) przechodzi dla ingest i worker.
- To osłabia zasadę M4 / F-13 („INSERT i UPDATE tylko na kolumnach, które kod zapisuje”) w skompresowanym zakresie.
- Reguła dla chunków robi to dobrze: używa `writer_allowed(par.parent, priv, x.col)`.
- Propozycja: w EXISTS zamiast JOIN na `writer_grants` dać warunek `pg_temp.writer_allowed(pc.relname, x.privilege_type, x.col)`.
- Uwaga: nie wiem, czy Timescale przenosi uprawnienia do kolumn na skompresowany chunk jako uprawnienia do kolumn. Trzeba to sprawdzić testem w CI na Timescale (`test_hypertable_chunks_and_compression_do_not_abort`). Jeśli nie przenosi, decyzję trzeba zapisać jawnie.

**W2. Stara reguła `_compressed_hypertable_%` jest szersza niż trzeba i nie ma żadnego testu** (writer:209-212, api:134-136).

- Reguła nie wiąże tabeli z hypertable z listy konta. Przechodzi każda tabela o tej nazwie albo jej dziecko.
- W writerze przechodzi też dowolne z SELECT/INSERT/UPDATE, niezależnie od listy. Przykład: worker ma na `candles_ref` tylko SELECT, a INSERT/UPDATE na skompresowanych danych `candles_ref` (ceny referencyjne do rozliczeń) przeszłoby.
- Dowód: `test_writer[stara]` (ingest i worker: SELECT, INSERT, UPDATE na `_compressed_hypertable_999` z „kopią danych użytkownika”) przechodzi. `test_api[stara]`: skrypt kończy się kodem 0, a `goatcash_api` czyta `[('kopia danych użytkownika',)]`.
- W testach repo nie ma ani jednego przypadku `_compressed_hypertable` (grep: 0 trafień).
- Obraz staging (`timescaledb-ha:pg17`) jest nowszy, więc ta gałąź może już nie występować. Kod jest jednak aktywny.
- Propozycja, do wyboru:
  - (a) usunąć regułę, jeśli Timescale w obrazie staging jej nie potrzebuje (sprawdzić w CI);
  - (b) wiązać ją przez katalog: `_timescaledb_catalog.hypertable.compressed_hypertable_id` → hypertable źródłowa w `public` z listy, a prawo z listy jak w W1.
- W obu wariantach dodać przypadek negatywny.

## Drobne

**D1. Dopasowanie po nazwie da się podrobić, ale tylko z prawami superużytkownika** (pytanie 1).

- Kto może tworzyć tabele w `_timescaledb_internal`: tylko właściciel schematu (właściciel rozszerzenia, `postgres`) i superużytkownik. Timescale daje PUBLIC tylko USAGE; w lokalnej bazie ACL to `{postgres=UC/postgres}`.
- Same konta nie mogą tego zrobić:
  - writer odrzuca CREATE w każdym schemacie poza `pg_*` (kontrola „schemat”);
  - api sprawdza CREATE tylko na `bot` i `public`, ale własność tabeli albo ACL schematu dla konta wpada w `pg_shdepend`.
- Administrator może jednak omyłkowo stworzyć `_timescaledb_internal.<chunk>_compressed` z dowolną treścią i nadać SELECT. Wystarczy, że istnieje chunk X tabeli z listy. Asercja to przepuści.
- Dowód: `test_writer[nazwa]` i `test_api[nazwa]` (api czyta `[('x@y',)]`).
- Komentarze w skryptach mówią: „Kopia danych użytkowników w tym schemacie nie przejdzie” (writer:182-183, api:111-112). To nie jest w pełni prawdą. Tej samej klasy luka była już w regule chunków: dziecko `INHERITS (public.candles_ref)` może mieć dodatkowe kolumny, np. `email`.
- Propozycja:
  - powiązanie przez `_timescaledb_catalog.chunk.compressed_chunk_id` zamiast nazwy (katalog zapisuje tylko Timescale albo superużytkownik);
  - albo złagodzić komentarz do „przypadkowe nadanie na tabeli spoza chunków i danych kompresji tabel z listy”.

**D2. Brakujące przypadki testowe** (pytanie 5). Mutacje na kopiach skryptów:

| Mutacja                                                | Wynik            |
| ------------------------------------------------------ | ---------------- |
| MW1: usunięcie `g.priv = x.privilege_type`             | wykryta          |
| MW6: zła długość sufiksu                               | wykryta          |
| MA1: usunięcie `pc.relname = ANY (market)`             | wykryta (`e6_n`) |
| MA0: wyłączenie reguły (przypadek pozytywny)           | wykryta          |
| MW2/MA2: usunięcie `pn.nspname = 'public'`             | **przeżyła**     |
| MW3/MA3: usunięcie `src.relnamespace = c.relnamespace` | **przeżyła**     |

- Brakujące przypadki:
  - (a) X jest dzieckiem tabeli o nazwie z listy w innym schemacie, np. `bot.<nazwa>`;
  - (b) X istnieje w innym schemacie niż `_timescaledb_internal`;
  - (c) writer: kolumny (W1);
  - (d) writer: worker i X dziecko tabeli spoza jego listy, np. `public.candles`; dziś jest tylko `e7_c` z DELETE na tabeli z listy;
  - (e) stara reguła (W2).
- Nowe przypadki api (`e6_sierota_compressed`, `e6_n_compressed`, `test_compressed_data_of_listed_table_does_not_abort`) są poprawne. Nadają przez inną rolę, więc REVOKE ich nie usuwa i dochodzą do asercji. Przechodzą.

## Brak (pytania 2 i 3)

**Pytanie 2, porównanie nazw: poprawne.**

- `LIKE '%\_compressed'`: przy `standard_conforming_strings=on` (domyślne; skrypt go nie zmienia) i domyślnym escape `\` znak `_` jest literałem.
- `left(c.relname, -length('_compressed'))`: długość liczona w znakach, więc wielobajtowe nazwy też działają.
- Porównanie `name` jest dokładne, z uwzględnieniem wielkości liter. Nazwy w cudzysłowach muszą się zgadzać bajt w bajt.
- Nazwa skrócona do 63 bajtów nie znajdzie X. To błąd „w bezpieczną stronę” (fałszywy alarm), nie obejście.

**Pytanie 3, NULL i AND/OR: poprawne.**

- `writer_allowed` zwraca EXISTS, więc nigdy NULL.
- Gałęzie z `par.*` mogą dać NULL, ale `NULL OR true = true`, a `NULL OR false = NULL` → `coalesce(..., false)` → odrzucenie.
- `is_grantable` i `privilege_type` z `aclexplode` nie są NULL.
- W api warunki `is_grantable OR privilege_type <> 'SELECT' OR NOT coalesce(...)` są dobrze ułożone.
- Uwaga poza zakresem, niezweryfikowana: blok filtruje `x.grantee = me`, więc wpis dla PUBLIC na tabeli w `_timescaledb_internal` nie jest tu sprawdzany. Pozostałe kontrole pomijają schematy `\_timescaledb%`.

## git status

`git status --short` pokazuje teraz **6 plików**, wszystkie w indeksie (`M ` w pierwszej kolumnie):

- `docs/gates/G7p.md`
- `docs/praca/metody.md`
- `docs/stan-pracy.md`
- `services/platform/tests/agents/test_agent_reference.py`
- `services/platform/tests/agents/test_agent_walkforward.py`
- `services/platform/tests/api/test_api_role_script.py`

Na początku zastałem 3 pliki testów, niezaindeksowane (` M`). Trzy pliki docs i zaindeksowanie doszły w trakcie mojej pracy, nie z mojej strony: nie uruchamiałem żadnych komend git zmieniających stan, a pisałem tylko do scratchpad.
