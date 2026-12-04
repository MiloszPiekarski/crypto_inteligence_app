# API v1 tylko do odczytu (E6, bramka G6p): materiał do pracy

Materiał do rozdziałów 4 (architektura), 5 (model danych), 13 (implementacja) i 14 (testy).
Źródła i dowody: raport [`docs/gates/G6p.md`](../gates/G6p.md), karta E6 w
[`roadmapa.md`](../dokumentacja/roadmapa.md), ADR-0002 i ADR-0003 (sekcje „Zmiany”),
kod w `services/platform/src/goatcash/http_api/` i `marketdata/_impl/read.py`.

## 1. Rola API w systemie

Proces `api` (FastAPI) udostępnia przeglądarce (od E12b: aplikacja `apps/web`) dane rynkowe
policzone przez wcześniejsze etapy: cenę referencyjną aktywów (E4) w kilku interwałach
i przegląd rynku. W ścieżce pracy API jest **tylko do odczytu i bez kont użytkowników**;
kolejne etapy dokładają endpointy odczytu (E7 dowody agentów, E9 oceny, E11 backtest).
Specyfikacja OpenAPI 3.1 powstaje z kodu (`packages/contracts/openapi/openapi.json`), a klient
TypeScript dla frontendu jest z niej generowany (`packages/contracts/src/api.ts`); zgodność
pilnuje CI (`make openapi-lint`).

| Endpoint                                 | Odpowiedź                                                                        |
| ---------------------------------------- | -------------------------------------------------------------------------------- |
| `GET /v1/health`                         | stan procesu i wersja                                                            |
| `GET /v1/assets`                         | lista aktywów (paginacja kursorowa, rosnąco po symbolu)                          |
| `GET /v1/assets/{id}`                    | jedno aktywo                                                                     |
| `GET /v1/assets/{id}/candles`            | świece ceny referencyjnej `1h`, `4h`, `1d`, od najnowszej (paginacja kursorowa)  |
| `GET /v1/market/overview`                | ostatnie zamknięcie, zmiana i wolumen 24 h, status jakości danych każdego aktywa |
| `/v1/assets/{id}/evidence`, `/v1/agents` | dowody agentów i metryki Ledgera (od E7; wcześniej 501, RFC 9457)                |
| `GET /v1/assets/{id}/assessment`         | ocena aktywa po fuzji (od E9, sekcja 5a; wcześniej 501)                          |

**Budowa.** Routery per moduł (system, rynek, analiza) w `goatcash.http_api`; dane z modułu
`marketdata` wyłącznie przez jego publiczny interfejs (`MarketReader`, pilnuje import-linter).
Dwie implementacje czytnika o tym samym zachowaniu: w pamięci (testy, Schemathesis bez bazy)
i w Postgresie (proces api); test porównuje odpowiedzi obu na tych samych danych.

## 2. Decyzje projektowe (właściciel, 28.11.2026) i uzasadnienie

| Decyzja                                                                       | Uzasadnienie                                                                                                                                                                                                                  | Alternatywa odrzucona                                                                                         |
| ----------------------------------------------------------------------------- | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------- |
| **D1** świece pod `/v1/assets/{id}/candles`                                   | świece zawsze dotyczą jednego aktywa; ścieżka była już w kontrakcie z E2 (klient TS), więc zmiana byłaby zmianą kontraktu bez zysku                                                                                           | `/v1/candles?asset=…` z karty E6 (parametr obowiązkowy w zapytaniu zamiast w ścieżce)                         |
| **D2** publiczny UUID aktywa (`assets.public_id`, md5 z symbolu)              | wewnętrzny `bigint` nie wychodzi na zewnątrz; wyliczenie z symbolu daje te same identyfikatory po cofnięciu migracji i nie zmienia procesu `ingest`; aktywa są publiczne, więc przewidywalność nie szkodzi (ADR-0002, Zmiany) | UUIDv7 losowy (wymagałby zapisu przy tworzeniu aktywa i nie przetrwałby cofnięcia migracji); symbol w ścieżce |
| **D3** interwały `1h`, `4h`, `1d`; 4h i 1d tylko z pełnych okresów UTC        | dane są zbierane co godzinę (E4), więc krótsze interwały nie istnieją; okres z brakującą świecą 1 h pominięty, żeby brak danych był widoczny, a nie ukryty w świecy z niepełnych danych                                       | `1m`–`15m` z kontraktu E2 (brak danych); agregacja z dziurami (fałszywe ekstrema i wolumen)                   |
| **D4** przegląd rynku: zamknięcie, zmiana i wolumen 24 h, najgorszy status DQ | minimum potrzebne do ekranu startowego (E12a, E12b) z jednego zapytania; status jakości danych z E4 pokazuje, kiedy liczbom nie ufać; null zamiast wartości, gdy brakuje świecy                                               | wartości liczone z niepełnych danych; status DQ każdej giełdy osobno (za dużo szczegółów na ekran przeglądu)  |
| **D5** jedno kwotowanie (USDT) bez parametru                                  | uniwersum ścieżki pracy ma 20 par z jednym kwotowaniem (E4); parametr bez drugiej wartości komplikuje kontrakt i testy                                                                                                        | parametr `quote` (wraca w produkcie przy wielu kwotowaniach)                                                  |

## 3. Bezpieczeństwo

- **Konto bazy:** api łączy się kontem `goatcash_api` z `SELECT` tylko na `assets`,
  `instruments`, `candles_ref`, `dq_status`, bez członkostw w innych rolach, z sesją tylko do
  odczytu, `statement_timeout` 5 s i limitem 20 połączeń. Nie używa konta `postgres`
  z `SET ROLE` (to `RESET ROLE` przywraca superużytkownika). Konto zakłada przy każdym
  wdrożeniu `ensure-api-role.sh` z asercją uprawnień; hasło tworzy `deploy.sh` na serwerze
  (poza repo i SOPS), a do `psql` trafia przez stdin, nie w argumentach procesu. Zmiana
  przeszła niezależną recenzję (PR #137) i jest testowana prawdziwym skryptem
  (`test_api_role_script.py`, G6p).
- **Sieć:** api nie ma wyjścia do internetu (sieci `edge` i `backend`); ruch z internetu tylko
  przez Cloudflare (WAF, limity) i Caddy.
- **Odpowiedzi:** każdy błąd w formacie RFC 9457 (`application/problem+json`), także 500 i 503,
  bez treści wyjątku; nagłówki bezpieczeństwa (HSTS, `nosniff`, `X-Frame-Options: DENY`,
  CSP `default-src 'none'`, `Referrer-Policy`, CORP, `Permissions-Policy`) na każdej
  odpowiedzi; CORS tylko dla `https://app.goatcash.app` i tylko `GET`, bez ciasteczek; strony
  dokumentacji HTML wyłączone. Model zagrożeń: `docs/architektura/stride.md` (sekcja API).
- **Ograniczenia (ścieżka produktu):** brak kont, JWT i limitów zapytań per użytkownik;
  zgłoszenia #139–#141 (kolektor OTel, tabele tymczasowe konta api, konto `ingest`).

## 4. Cache odpowiedzi (Valkey)

Odpowiedzi 200 endpointów rynkowych są w Valkey do końca bieżącego okresu interwału (świeca
1 h, 4 h, 1 d; przegląd i listy do końca godziny). Zdarzenie `candle.closed` (E4) unieważnia
odpowiedzi tego aktywa. Każda instancja api czyta strumień przez `XREAD` bez grupy
konsumentów, bo każda musi dostać każde zdarzenie (odstępstwo od ADR-0003 zapisane w ADR).

Poprawność bez wyścigu: klucz zawiera **wersje** (globalną i aktywa), czytane przed zapytaniem
do bazy, a zdarzenie podbija wersję (`INCR`). Odpowiedź policzona przed zdarzeniem, a
zapisana po nim, ląduje pod starą wersją i nigdy nie jest odczytana. Niedostępny Valkey nie
daje nieaktualnych danych: cache działa tylko przy zdrowym słuchaczu (udane `XREAD`
w ostatnich 15 s), po ponownym połączeniu cały cache jest unieważniany, a każdy błąd Valkey
oznacza odpowiedź prosto z bazy. Ograniczenia: między zapisem świecy a dostarczeniem
zdarzenia (milisekundy) może jeszcze wyjść poprzednia odpowiedź; status DQ w przeglądzie
zmienia się bez zdarzenia, opóźnienie ogranicza TTL.

## 5. Testy i wyniki (bramka G6p, zaliczona 29.11.2026)

- **Zgodność z OpenAPI:** Schemathesis, ok. 3000 zapytań (połowa z identyfikatorami
  istniejących aktywów), także niepoprawnych: 0 odpowiedzi niezgodnych, 0 błędów 5xx; to samo
  na bazie z Timescale i z włączonym cache.
- **Poprawność danych:** świece 1 h równe `candles_ref`; 4 h i 1 d równe niezależnemu
  przeliczeniu (osobna pętla po godzinach okresu) na danych z lukami; okres z luką
  pominięty; paginacja (Hypothesis): przejście wszystkich stron = pełny zbiór bez dubli.
  Wzory: [`metody.md`](metody.md), sekcja 1a.
- **Nagłówki i CORS:** na każdej odpowiedzi (2xx, 4xx, 500, 503, CORS); obce origin, podobne
  domeny i `null` bez `Access-Control-Allow-Origin`.
- **Migracja 0005:** w górę, w dół i znów w górę z danymi w 10 tabelach: sumy kontrolne
  wszystkich tabel bez zmian, te same identyfikatory (doprecyzowanie kryterium w G6p.md).
- **Cache:** trafienie, unieważnianie tylko aktywa ze zdarzenia, wyścig, awaria Valkey,
  ponowne połączenie, TTL; dwie instancje api na prawdziwym Valkey.
- **Odporność testów na błędy w kodzie:** celowo wprowadzone błędy (agregacja z luką,
  brak nagłówka, CORS dla wszystkich, błąd bez RFC 9457, klucz cache bez wersji, losowy
  UUID w migracji, utrata danych przy cofnięciu, zmiany w skrypcie konta bazy) są
  wykrywane przez testy (audyt E6, 30.11.2026).
- Dowód: `docs/gates/G6p.passed.json` (przebieg CI 46269778815 na `main`); na staging
  `https://api.goatcash.app/v1/market/overview` zwraca 20 aktywów (sprawdzenie właściciela
  29.11.2026).

## 5a. Oceny aktywów (E9, bramka G9p)

**Endpoint.** `GET /v1/assets/{id}/assessment` zwraca ostatnią ocenę 24 h aktywa: szansę
wzrostu `p_up` (null, gdy brak aktualnego dowodu agenta potrzebnego do oceny kierunku),
metodę (`fusion` albo `best_agent` z nazwą agenta, reguła awaryjna), kwantyle q05–q95,
reżim, poziom ryzyka z powodami (kod, waga, opis), komunikaty ostrzegawcze i podpowiedzi
(tekst z szablonu, rodzaj), niezgodę agentów, brakujących agentów, wersje fuzji, reguł
i szablonów oraz pole `disclaimer` („To nie jest porada inwestycyjna …”). Przegląd rynku
(`/v1/market/overview`) ma przy każdym aktywie skrót oceny (`p_up`, poziom ryzyka, metoda,
reżim, `as_of`) i `disclaimer`. Błędy w formacie RFC 9457: 404 bez aktywa albo bez oceny, 422 przy
złym identyfikatorze, 503, gdy odczyt ocen nie jest skonfigurowany. **Wiek oceny** (drugi
audyt E9, decyzja właściciela 04.12.2026): API pokazuje tylko ocenę z `as_of` nie starszym niż
2 h względem zegara aplikacji (oceny powstają co godzinę); starsza daje 404 „Brak aktualnej
oceny …” i null w przeglądzie, bo stara ocena nie może wyglądać na bieżącą. Metody: [`metody.md`](metody.md),
sekcja 6; wyniki: [`docs/gates/G9p.md`](../gates/G9p.md).

**Skąd ocena.** Ocen nie liczy api: liczy je worker po dowodach agentów dla pary i pełnej
godziny i zapisuje w `assessments` razem ze zdarzeniem `assessment.updated` v2 (outbox,
jedna transakcja, klucz idempotencji). API tylko czyta (konto `goatcash_api`: SELECT na
`assessments`), więc odpowiedź jest tą samą oceną, którą opisuje zdarzenie (test na
Postgresie: odczyt API = ładunek zdarzenia).

**Decyzje przy prezentacji (recenzja kont E9, U1–U3).** Tekst komunikatu z bazy API pokazuje
tylko wtedy, gdy jest wypełnionym szablonem tej wersji (`Templates.conforms`): konto workera
mogłoby zapisać dowolny tekst, a interfejs nie może pokazać polecenia kupna. Wiersz o złej
strukturze jest pomijany (zamiast błędu 500), a błąd odczytu ocen nie psuje przeglądu rynku
(przegląd wychodzi bez ocen). Ocena z przyszłym `as_of` (dalej niż 5 min) nie zasłania
prawdziwych. Cache przeglądu jest unieważniany także po `assessment.updated`. Od audytów
E9 API sprawdza też, że powody ryzyka są regułami `risk.yaml` z ich wagą i poziomem, pola
szablonów mają ścisły format, a adnotacje „Ocena bez agenta …” odpowiadają `missing_agents`.

**Testy.** Schemathesis obejmuje `/assessment` (wcześniej 501); `disclaimer` w 100%
odpowiedzi z oceną (endpoint i przegląd); teksty odpowiedzi przechodzą kontrolę języka;
odczyt z Postgresa = ładunek zdarzenia; unieważnianie cache po `assessment.updated`
(`tests/api/test_api_assessment.py`, `test_api_cache.py`, `test_api_db.py`,
`tests/agents/test_agent_assessment_db.py`).

## 6. Co przechodzi do produktu

Radar okazji (`/v1/radar`) i Indeks Gotowości (`/v1/market/readiness`) z E9; konta użytkowników (Better Auth, JWT/JWKS, role, `require_owner`), limity zapytań
z nagłówkami `RateLimit-*`, audyt, panel administratora, WebSocket `/v1/stream`, testy
autoryzacji, IDOR, k6, OWASP ZAP (pełna bramka G6); parametr kwotowania i krótsze interwały
przy szerszym zbieraniu danych.
