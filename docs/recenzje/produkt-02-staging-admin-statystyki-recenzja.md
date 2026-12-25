# Recenzja: `staging-admin.yml`, akcje `top-zapytan` i `reset-statystyk-zapytan` (rozmowa 02, 25.12.2026)

Recenzję robił niezależny recenzent, osobny agent („Tryb ścieżki produktu”, pkt 5). Powód: workflow
ma klucz SSH wdrożeń i dostęp superużytkownika do bazy staging. Zakres recenzji:

- `.github/workflows/staging-admin.yml` (krok „statystyki zapytań (pg_stat_statements)”);
- `scripts/tests/test_workflows.py` (`test_staging_admin_query_stats_fixed_sql_least_privilege`);
- `services/platform/tests/api/test_staging_admin_db.py` (`test_query_stats_top_and_reset_with_least_privilege`).

Powód zmiany: decyzja rozmowy 01 z 25.12.2026. Rozmowa 09 (E15) potrzebuje listy zapytań Postgresa,
które zużyły najwięcej czasu w oknie powtórki beta10. `pg_stat_statements` sumuje statystyki od
resetu, więc przed testem trzeba je wyzerować, a po teście odczytać. Wymagania 01:

- najmniejsze uprawnienia;
- żadnego dowolnego SQL z wejścia workflow;
- tekst zapytań znormalizowany, bez danych użytkowników (repo jest publiczne, a z nim log i Summary).

Werdykt recenzenta: **nie scalać w pierwotnej postaci (K1)**. Po poprawce K1, najlepiej razem z D1
i D3, zmianę można scalić. Poniżej rozstrzygnięcia wszystkich ustaleń.

| Nr  | Waga      | Ustalenie                                                                                                                                                                                                                                                                                                                                          | Rozstrzygnięcie                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                        |
| --- | --------- | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| K1  | krytyczne | `CREATE EXTENSION pg_stat_statements` w bazie aplikacji (`postgres`) tworzy w `public` widoki i funkcje z prawami dla PUBLIC. Skutki: odczyt statystyk wszystkich ról dla kont procesów (także `goatcash_api` z internetu) oraz przerwane wdrożenie, bo asercje `ensure-api-role.sh` i `ensure-writer-role.sh` zgłaszają „nadmiarowe uprawnienia”. | ✅ Rozszerzenie trafia do schematu `goatcash_stats` (`REVOKE ALL ON SCHEMA … FROM PUBLIC`, USAGE tylko dla roli statystyk). Jeśli rozszerzenie już istniało, `ALTER EXTENSION … SET SCHEMA` je przenosi. Na wszystkich obiektach rozszerzenia (widoki i funkcje, wykryte przez `pg_depend`) PUBLIC traci prawa, a `goatcash_stats` je dostaje. Nazwy są kwalifikowane schematem. Test DB sprawdza: schemat rozszerzenia; brak SELECT i EXECUTE dla roli z prawami PUBLIC; brak USAGE schematu; przeniesienie z `public` (sprawdzone lokalnie na PG16). |
| D1  | drobne    | Komentarze wewnątrz zapytań DML zostają w tekście pg_stat_statements bez maskowania.                                                                                                                                                                                                                                                               | ✅ `/* … */` i `-- …` są usuwane przed maskowaniem. Test DB: komentarz z adresem e-mail nie trafia do wyniku.                                                                                                                                                                                                                                                                                                                                                                                                                                          |
| D2  | drobne    | Maskowane były tylko `'…'`. Tekst nieznormalizowany (wpis wyparty z pg_stat_statements) mógł zostawić `$$…$$`, `$tag$…$tag$` albo resztę `E'…\'…'`.                                                                                                                                                                                                | ✅ Maskowane są też `E'…'` (z ucieczkami i podwojonym apostrofem), `$$…$$` i `$tag$…$tag$`. Wyrażenia sprawdzone lokalnie na przykładach (wynik w opisie PR). Liczby zostają: nie są danymi użytkowników.                                                                                                                                                                                                                                                                                                                                              |
| D3  | drobne    | Nic nie sprawdzało, komu nadano rolę `goatcash_stats`. Przypadkowe `GRANT goatcash_stats TO goatcash_api` dałoby kontu api `pg_read_all_stats`.                                                                                                                                                                                                    | ✅ Każde uruchomienie odbiera rolę statystyk wszystkim członkom i odbiera jej członkostwa inne niż `pg_read_all_stats`. Test DB nadaje rolę roli próbnej i sprawdza, że akcja ją odbiera.                                                                                                                                                                                                                                                                                                                                                              |
| D4  | drobne    | Superużytkownik używał niekwalifikowanych nazw w bazie aplikacji (`search_path`, CVE-2018-1058).                                                                                                                                                                                                                                                   | ✅ `SET search_path = pg_catalog` na początku sesji, obiekty rozszerzenia kwalifikowane schematem `goatcash_stats`.                                                                                                                                                                                                                                                                                                                                                                                                                                    |
| D5  | drobne    | Luki w testach: brak sprawdzenia, że reset czyści statystyki; brak zakazu `RESET ROLE`; brak dynamicznego testu polecenia zdalnego.                                                                                                                                                                                                                | ✅ Test DB: po resecie zapytanie z `pg_class` znika. Test statyczny: `RESET ROLE` zabronione, `SET ROLE` przed odczytem i resetem. Dynamicznego testu polecenia zdalnego nie dodałem, bo ma ten sam wzorzec co `nadaj-admina` (`read -r` i `case` na serwerze), już sprawdzony w recenzji 19.12.2026.                                                                                                                                                                                                                                                  |
| D6  | drobne    | ``` w tekście zapytania zamknąłby blok kodu w zakładce Summary.                                                                                                                                                                                                                                                                                    | ✅ Wynik idzie przez `tr` (backtick zamieniony na apostrof) przed zapisem do pliku wyniku.                                                                                                                                                                                                                                                                                                                                                                                                                                                             |

Pytania, na które recenzent odpowiedział bez ustaleń:

- **Wejście workflow:** tylko `choice`. Tryb `top|reset` idzie przez stdin, a serwer sprawdza go
  drugi raz (`case`). Nie ma drogi do metapoleceń psql.
- **Polecenia narzędziowe** z hasłem (`CREATE ROLE … PASSWORD`) są zapisywane dosłownie, ale
  odpada je warunek „tylko SELECT/INSERT/UPDATE/DELETE/WITH”. Hasła z `ensure-*-role.sh` idą przez
  `format(… %L, :'pass')`, więc w statystykach są znormalizowane do `$n`.
- **Uprawnienia:** `pg_read_all_stats` z EXECUTE na resecie to minimum. Rola ma NOLOGIN, więc
  `SET ROLE` może zrobić tylko superużytkownik.
- **Idempotentność:** sprawdzona. `\gset`, `\if` i `ON_ERROR_STOP` działają, grep wyniku też.

Uruchomić akcję mogą tylko osoby z prawem zapisu i tylko z `main` (środowisko `staging`).
Skutek na stagingu: rola NOLOGIN `goatcash_stats`, schemat `goatcash_stats` i rozszerzenie
`pg_stat_statements` w tym schemacie. Wszystko jest odwracalne:
`DROP EXTENSION pg_stat_statements; DROP SCHEMA goatcash_stats; DROP ROLE goatcash_stats;`.

## Druga runda (weryfikacja poprawek, ten sam recenzent)

Recenzent sprawdził poprawki i uznał K1 za zamknięte; zmianę można scalić. Nowe ustalenia
(wszystkie drobne) i ich rozstrzygnięcia:

| Nr  | Waga   | Ustalenie                                                                                                                                                          | Rozstrzygnięcie                                                                                                                                                                                                                           |
| --- | ------ | ------------------------------------------------------------------------------------------------------------------------------------------------------------------ | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| N1  | drobne | Wyrażenie `[Ee]?'…'` traktowało `\` jako znak ucieczki także w zwykłym literale. Przy tekście nieznormalizowanym `'C:\' , 'sekret'` przepuszczało kolejny literał. | ✅ Dwa przebiegi: najpierw `\m[Ee]'…'` z ucieczkami, potem `'(?:[^']\|'')*'`. Test DB `test_query_stats_masking_on_unnormalized_text` wykonuje wyrażenie z workflow na próbkach (`'C:\'`, `E'…\'…'`, `$$…$$`, `$tag$…$tag$`, komentarze). |
| N2  | drobne | Wycinanie komentarzy i dollar-quote jest zachłanne: od pierwszego `/*` do ostatniego `*/`.                                                                         | Przyjęte: błąd w bezpieczną stronę, bo maskowane jest więcej. Odczytu top zapytań to nie psuje.                                                                                                                                           |
| N3  | drobne | `REVOKE … FROM …` bez `GRANTED BY` nie usuwa nadań od innego nadającego, a krok nie sprawdzał wyniku.                                                              | ✅ `REVOKE %I FROM %I GRANTED BY %I CASCADE` (nadający z `pg_auth_members.grantor`), a po pętli `RAISE EXCEPTION`, gdy zostało jakiekolwiek członkostwo poza `pg_read_all_stats`.                                                         |
| N4  | drobne | `ALTER EXTENSION … UPDATE` po zmianie obrazu może przywrócić prawa PUBLIC. Asercje ról zatrzymają wtedy wdrożenie, aż ktoś ponownie uruchomi akcję.                | Przyjęte jako uwaga operacyjna. Skutek jest bezpieczny: wdrożenie stoi, nic nie wycieka. Naprawa to ponowne uruchomienie `top-zapytan` albo `reset-statystyk-zapytan`, które odbiera prawa PUBLIC.                                        |

## Po recenzji: moduł w konfiguracji Postgresa (CI #534)

CI pokazało, że obraz `timescaledb-ha:pg17` ładuje tylko `timescaledb,pg_textsearch`, a compose
staging nie ustawiało `shared_preload_libraries`. Akcje kończyłyby się więc jawnym błędem.
Usługa `postgres` w `infra/compose/staging/compose.yaml` dostaje dwa argumenty:

- `-c shared_preload_libraries=timescaledb,pg_textsearch,pg_stat_statements`;
- `-c pg_stat_statements.track_utility=off`: polecenia narzędziowe, np. `ALTER ROLE … PASSWORD`,
  w ogóle nie trafiają do statystyk, co dodatkowo zabezpiecza ten sam przypadek co filtr „tylko
  DML” w zapytaniu.

Test DB uruchamia kontener z tymi samymi argumentami, czytanymi z compose. Na bazie bez modułu
sprawdza jawny błąd. Wdrożenie odtworzy kontener bazy, czyli krótki restart Postgresa; na to
potrzebna jest zgoda rozmowy 01 przed scaleniem.
