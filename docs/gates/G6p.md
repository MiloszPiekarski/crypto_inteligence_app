# Bramka pracy G6p (E6, ścieżka pracy inżynierskiej): raport

- **Status:** ZALICZONA 29.11.2026 (dowód `ci`: [`G6p.passed.json`](G6p.passed.json),
  sprawdzany przez `gate-guard`). Zamyka zakres pracy E6; reszta E6 (pełna bramka G6):
  ⏸ ścieżka produktu.
- **Kryteria (`testy.md`, sekcja 3a, wiersz G6p; ADR-0008):** Schemathesis: 0 odpowiedzi
  niezgodnych ze schematem i 0 błędów 500; nagłówki bezpieczeństwa i CORS sprawdzone
  testem; migracje w górę i w dół z danymi bez utraty danych. Wymaganie F-09
  (`work_target` w `docs/wymagania.yaml`).
- **Definicja automatu:** [`gates/G6p.yaml`](../../gates/G6p.yaml), uruchomienie
  `make gate G=6p`. Dowód typu `ci` (G6p nie ma części na staging). Od zamknięcia E6 job
  „8 bramka G6p” jest w macierzy joba `gate` i w `ci-ok` (ochrona przed regresją).

## Dowód (G6p.passed.json)

| Część | Przebieg                              | Commit    | Wynik                                                      |
| ----- | ------------------------------------- | --------- | ---------------------------------------------------------- |
| CI    | `ci.yml` 46269778815 (push na `main`) | `1471c67` | job „8 bramka G6p (ubuntu-latest)” zielony: 8 PASS, 0 FAIL |

Na macOS w tym samym przebiegu: 6 PASS i 2 SKIP (testy z Dockerem: baza i migracja).
Dowód i dokumenty są w jednym PR (jak przy G4p i G5p): część CI pochodzi z przebiegu na `main`
po scaleniu PR #138, w którym job G6p (wtedy `gate-next`) był już zielony. Plik dowodu
utworzył `scripts/gate_pass.py 6p --run 46269778815` (29.11.2026) z tym samym podstawionym
`gh` dla `repo view` co przy G4p i G5p (GraphQL zablokowany w sesji). Skrypt i reguły bez
zmian; dowód sprawdza niezależnie `gate-guard`.

Wcześniejsze przebiegi G6p: w PR #137 7 PASS, 1 FAIL (celowo czerwone `cache` przed PR 2),
w PR #138 i na `main` po jego scaleniu 8/8.

**Staging (poza kryteriami G6p, sprawdzenie wdrożenia):** `deploy-staging.yml` 46263928480
po scaleniu #137: „hasło konta api: utworzone”, „konto goatcash_api: gotowe (SELECT tylko na
tabelach rynkowych…)”, test dymny przez Caddy i z internetu OK. Treści odpowiedzi
`api.goatcash.app` z sesji asystenta nie dało się pobrać (host zablokowany przez proxy sesji);
właściciel otworzył `https://api.goatcash.app/v1/market/overview` w przeglądarce 29.11.2026
(zrzut ekranu w rozmowie): 20 aktywów, ostatnia świeca 2026-11-29 12:00 UTC, zmiana
i wolumen 24 h, `dq_status` `ok`, a `public_id` BTC `2aa59170-4043-1bce-2e3f-7dec46717990`
= wzór z migracji 0005. Cache (#138) wdrożony: `deploy-staging.yml` 46269778895 (hasło konta
api zachowane, bez ponownego tworzenia; testy dymne OK).

## Doprecyzowanie kryterium migracji (prośba właściciela 28.11.2026, treść zaakceptowana 30.11.2026)

Jawne doprecyzowanie kryterium „migracje w górę i w dół z danymi bez utraty danych”, bo
nie każda migracja da się cofnąć z danymi:

| Migracja | Test                                                  | Z danymi         | Co sprawdza                                                                                                                                                                                                                                                |
| -------- | ----------------------------------------------------- | ---------------- | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| 0005     | `test_migration_0005.py` (G6p `migrations`, także G2) | tak              | 0004 → 0005 → 0004 → 0005 z danymi w 10 tabelach (aktywa, instrumenty, świece, `candles_ref`, DQ, punkty kontrolne, cechy, outbox): liczba wierszy i suma kontrolna treści **każdej** tabeli `public` (bez kolumny `public_id`) identyczne na każdym kroku |
| 0004     | `test_migration_0004.py` (G2)                         | odmowa           | z danymi w `feature_values` migracja 0004 w dół (i w górę) **przerywa się** zamiast po cichu zgubić cechy (E5); to jest zamierzone zachowanie, nie część „w dół z danymi”                                                                                  |
| 0001     | `test_migration_0001.py` (G2)                         | nie (pusta baza) | `upgrade head` → `downgrade base` → `upgrade head` na czystej bazie; pełny schemat, role i uprawnienia                                                                                                                                                     |

**„Bez utraty danych” przy `downgrade` 0005:** w dół znika tylko kolumna `assets.public_id`.
To kolumna generowana z symbolu (`md5('goatcash:asset:' || symbol)::uuid`, decyzja D2), więc
nie niesie żadnej informacji, której nie ma w `symbol`: ponowne 0005 odtwarza dokładnie te
same identyfikatory (test porównuje je przed i po), a wszystkie pozostałe dane są bit w bit
takie same. Publiczne identyfikatory API są więc stabilne także po cofnięciu migracji.

## Decyzje właściciela (28.11.2026)

1. **D1:** świece pod `/v1/assets/{asset_id}/candles` (kontrakt z E2), nie `/v1/candles`
   z karty E6 (do zapisania w roadmapie przy zamknięciu etapu).
2. **D2:** `assets.public_id` (UUID) z migracji 0005; `asset_id` nie wychodzi na zewnątrz.
3. **D3:** interwały `1h`, `4h`, `1d`; 4h i 1d to pełne okresy UTC ze świec 1h, okres
   z brakującą świecą 1h nie jest zwracany (test `test_period_with_missing_hour_is_not_returned`);
   `1m`, `5m`, `15m` usunięte z kontraktu do ścieżki produktu (zapytanie o nie: 422).
4. **D4:** `/v1/market/overview`: ostatnie zamknięcie, zmiana i wolumen 24 h (null, gdy
   brakuje świecy), najgorszy status DQ giełd pary.
5. **D5:** jedno kwotowanie z uniwersum (USDT), bez parametru w API.
6. **Konto bazy procesu api:** api wystawione do internetu nie łączy się kontem `postgres`
   z `SET ROLE` (`RESET ROLE` przywraca superużytkownika), tylko osobnym kontem logowania
   `goatcash_api` (bez członkostw, SELECT tylko na `assets`, `instruments`, `candles_ref`
   i `dq_status` (recenzja E6, D2), sesja tylko do odczytu, limit
   20 połączeń, `statement_timeout` 5 s), zakładanym przez `ensure-api-role.sh` przy każdym
   wdrożeniu. Hasło nie jest w SOPS: właściciel nie ma dostępu do konsoli (28.11.2026), więc
   `deploy.sh` tworzy je na serwerze przy pierwszym wdrożeniu (`env/api-read.env`, tryb 600)
   i ustawia kontu przy każdym wdrożeniu; nowy serwer = nowe hasło bez ręcznych kroków.
   Sekcja `api-read` w SOPS, jeśli kiedyś powstanie, ma pierwszeństwo. Zmiana sekretów:
   niezależny recenzent (zgoda właściciela 28.11.2026) przed scaleniem PR 1 (`CLAUDE.md`,
   tryb pkt 5): nic krytycznego, ustalenia W1, W2, D1, D2, D4–D7 poprawione w PR #137,
   D3 i uwagi spoza diffu jako zgłoszenia `tech-debt` #139, #140, #141 (komentarz w PR #137).
   Zgoda właściciela na hasło tworzone na serwerze zamiast w SOPS: 29.11.2026.
7. **PR 2 (cache):** unieważnianie przez `XREAD` (każda instancja api dostaje każde
   zdarzenie `candle.closed`); niedostępny Valkey nie może dawać nieaktualnych danych.
   Realizacja (`http_api/cache.py`): wersje (globalna i aktywa) są częścią klucza
   i są czytane przed zapytaniem do bazy, a zdarzenie je podbija, więc odpowiedź policzona
   przed zdarzeniem i zapisana po nim nie jest serwowana; cache działa tylko przy zdrowym
   słuchaczu tej instancji (ostatnie udane `XREAD` < 15 s), po ponownym połączeniu
   wersja globalna jest podbijana (zdarzenia z przerwy mogły przepaść); błąd Valkey =
   odpowiedź prosto z bazy. Ograniczenie: między zapisem świecy a dostarczeniem zdarzenia
   (milisekundy) cache może jeszcze oddać poprzednią odpowiedź; status DQ w przeglądzie
   zmienia się bez zdarzenia, opóźnienie ogranicza TTL (koniec bieżącej godziny).

## Doprecyzowania techniczne

- **Kursor nieprzezroczysty a Schemathesis:** kursor to tylko `next_cursor` wydany przez
  serwer (opis parametru w specyfikacji); inny tekst daje 400 w RFC 9457. Schemathesis
  uznaje taki tekst za „poprawne dane” (typ `string`), więc dla odpowiedzi 400 z błędem
  kursora wyłączone jest tylko sprawdzenie „poprawne dane przyjęte” (`positive_data_acceptance`);
  pozostałe sprawdzenia działają, a test wymaga, by treść błędu była błędem kursora.
- **Endpointy E7 i E9** (dowody, ocena, agenci) celowo zwracają 501 do swoich etapów, więc są
  poza Schemathesis (każdy 5xx byłby błędem); 501 w RFC 9457 sprawdza `test_http_api.py`.
- **Identyfikator w fazie generowania:** losowy UUID prawie zawsze daje 404, więc połowa
  przypadków Schemathesis dostaje identyfikator istniejącego aktywa (hak
  `before_generate_path_parameters`); bez tego wstrzyknięty błąd 500 w endpointcie świec
  nie był wykrywany (sprawdzone mutacją).
- **Dokumentacja HTML API** (Swagger UI, ReDoc) wyłączona: CSP `default-src 'none'`;
  specyfikacja pod `/openapi.json` i w `packages/contracts/openapi/openapi.json`.

## Podział E6 na PR-y (zaakceptowany przez właściciela 28.11.2026)

| PR  | Gałąź                    | Zakres                                                                                                                                                                                            | Stan      |
| --- | ------------------------ | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | --------- |
| 1   | `claude/E6-api-odczyt`   | `gates/G6p.yaml`, `gate-next`, migracja 0005, czytnik rynku (pamięć, Postgres), 4 endpointy, RFC 9457, kursor, nagłówki, CORS, OpenAPI i klient TS, Schemathesis, konto `goatcash_api` na staging | ✅ #137   |
| 2   | `claude/E6-cache-valkey` | cache Valkey: klucze z wersjami (INCR po `candle.closed`, XREAD w każdej instancji), TTL do końca okresu, cache tylko przy zdrowym słuchaczu, `Cache-Status`                                      | ✅ #138   |
| 3   | `claude/E6-g6p`          | G6p do macierzy `gate`, ten raport z dowodami, dokumentacja etapu                                                                                                                                 | ✅ ten PR |
