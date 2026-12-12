# API v1 bez zapisu danych (E6, bramka G6p; od E11 backtest, G11p): materiał do pracy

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
  `instruments`, `candles_ref`, `dq_status` (E6) oraz `agents`, `evidence`,
  `forecast_outcomes` i `assessments` (dane agentów i ocen z E7–E9; backtest E11 czyta
  `candles_ref` i `assessments`; lista w `ensure-api-role.sh`), bez członkostw w innych rolach, z sesją tylko do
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
  odpowiedzi; CORS tylko dla `https://app.goatcash.app`, `GET` i od E11 `POST` (tylko
  `/v1/backtests`, sekcja 5b), nagłówek zapytania tylko `Content-Type`, bez ciasteczek; strony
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

## 5b. Backtest (E11, bramka G11p)

**Endpoint.** `POST /v1/backtests` liczy synchronicznie backtest jednej strategii na świecach
1 h aktywa i zwraca wynik w odpowiedzi (bez zapisu i bez kolejki). Ciało: `asset_id`
(publiczny UUID), `start` i `end` (pełne godziny UTC w dowolnej strefie zapisu, np.
`05:30+05:30` = 00:00 UTC; zakres [start, end)), `strategy`
(`buy_and_hold`, `ema_cross` z opcjonalnym `stop_loss` i `take_profit`,
`assessment_threshold` z progami na `p_up` oceny E9; walidowany JSON bez kodu użytkownika),
`costs` (prowizja taker i stały poślizg, domyślnie 0,10% i 0,05%) i `initial_capital`.
Wynik: przebieg strategii i kup-i-trzymaj z tymi samymi kosztami (kapitał końcowy, metryki,
krzywa kapitału z obsunięciem, lista transakcji z przyczyną wyjścia), pokrycie danych
(świece, luki, historia rozgrzewki, decyzje bez aktualnej oceny), uwagi w języku opisowym
i `disclaimer`. Silnik i metody: [`metody.md`](metody.md), sekcja 7.

**Decyzje (decyzje asystenta, zgoda ogólna właściciela 04.12.2026; karta E11, D10, D11 i D14).**
Numery API-D6–API-D11 dotyczą tej sekcji; D1–D14 bez przedrostka to decyzje z karty E11
w roadmapie.

| Decyzja                                                                                                                                                                                                                                                                                                                                                                                                                                                                                       | Uzasadnienie                                                                                                                                                                                                                                                                                                               | Alternatywa odrzucona                                                                              |
| --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | -------------------------------------------------------------------------------------------------- |
| **API-D6** synchronicznie, bez zapisu wyniku                                                                                                                                                                                                                                                                                                                                                                                                                                                  | 3 lata świec 1 h liczą się w ok. 0,3 s (G11p), więc kolejka nie jest potrzebna; brak zapisu = endpoint bez skutków ubocznych                                                                                                                                                                                               | kolejka arq i `GET /v1/backtests/{id}` (produkt: limity na konto, cache wyników)                   |
| **API-D7** limity: zakres 1 h–1096 dni na pełnych godzinach, koniec ≤ ostatnia pełna godzina, najwyżej 2 backtesty naraz w procesie (kolejne od razu 503 z `Retry-After: 10`), limit czasu 10 s na całe wywołanie razem z czekaniem na połączenie z bazą i zapytaniami (każde ≤ 5 s i ≤ pozostały czas; audyt E11, P2), ciało ≤ 4096 B (413)                                                                                                                                                  | bez kont nie ma limitów na użytkownika, więc ochrona przed zalaniem jest w aplikacji: koszt jednego wywołania jest ograniczony (dane ≤ 3 lata, czas ≤ 10 s), a liczba równoległych obliczeń nie rośnie z ruchem; zapytanie ma kilkaset bajtów                                                                              | kolejka czekających (zalanie wydłuża czas wszystkich); limity per IP w Valkey (produkt, z kontami) |
| **API-D8** CORS dla `POST` tylko z `https://app.goatcash.app`, nagłówek tylko `Content-Type` (zmiana zasady z E6: „tylko GET”)                                                                                                                                                                                                                                                                                                                                                                | interfejs (E12b) wywołuje backtest z przeglądarki; endpoint nie zapisuje danych i nie używa ciasteczek ani tokenów, więc obca strona nic nie zmieni; „proste” zapytanie obcej strony (formularz, `text/plain`) bez zapytania wstępnego nie uruchamia obliczenia, bo endpoint przyjmuje tylko `application/json` (test)     | backtest przez serwer interfejsu (dodatkowy proces w ścieżce pracy); `allow_origins=*`             |
| **API-D9** krzywa kapitału co godzinę do 90 dni, dłużej dziennie (północ UTC, pierwszy i ostatni punkt); metryki zawsze z danych godzinowych; lista transakcji: najwyżej 2000 pierwszych z uwagą (metryki ze wszystkich; audyt E11, P8)                                                                                                                                                                                                                                                       | 3 lata co godzinę to 26 tys. punktów na przebieg (ok. 2 MB odpowiedzi), a wykres dziennej rozdzielczości wygląda tak samo; metryki nie zależą od rozdzielczości wykresu; częste transakcje dawały ponad 1 MB (3300 transakcji w audycie), 2000 to ok. 0,75 MB                                                              | zawsze co godzinę; próbkowanie metryk                                                              |
| **API-D10** dane: świece przez `MarketView(as_of = end)` od początku historii rozgrzewki (stała dolna granica w zapytaniu), oceny 24 h z `as_of` w [start − 2 h, end] zapisane najpóźniej w `end`                                                                                                                                                                                                                                                                                             | brak danych spoza testu (point-in-time) i zapytanie na hypertable z obiema granicami czasu (lekcja E9: Timescale pomija fragmenty spoza zakresu; test planu); połączenie bez przygotowanych zapytań (`prepare_threshold=None`), bo plan ogólny przygotowanego zapytania skanuje wszystkie fragmenty (drugi audyt E11, U11) | całe świece pary od 2023 r. przy każdym wywołaniu                                                  |
| **API-D11** okres metryk: krzywa kapitału i metryki od otwarcia pierwszej do zamknięcia ostatniej świecy w zakresie (`coverage.data_start`, `data_end`), z uwagą, gdy okres z danymi jest krótszy niż zakres; uwaga, gdy historii przed startem jest mniej niż rozgrzewka wskaźników (`history_bars` < `history_bars_needed`); uwaga o brakach (`missing_bars`) rozdziela godziny przed pierwszą świecą w bazie, luki w okresie z danymi i godziny po ostatniej świecy (drugi audyt E11, U13) | audyt E11, P1 i P4: 9 dni danych w zakresie 1096 dni dawało CAGR z 3 lat i czas obsunięcia 26 091 h; przy krótkiej historii EMA startuje z innej wartości, a użytkownik o tym nie wiedział                                                                                                                                 | 422 przy danych krótszych niż zakres (odrzucałoby zakres „od początku notowań”)                    |

**Błędy** (RFC 9457): 400 (ciało nie jest JSON w UTF-8), 404 (nieznane aktywo), 413 (ciało
większe niż 4096 B, także bez `Content-Length`), 422 (walidacja, koniec po ostatniej pełnej
godzinie, brak świec w zakresie), 503 (2 backtesty w toku, limit czasu, baza niedostępna albo
dane nieskonfigurowane; `Retry-After`). Ograniczenie (od E6): część komunikatów 422 to teksty
pydantic po angielsku (np. `Input should be a valid dictionary…`, przedrostek
`Value error,`); zgłoszenie `tech-debt` #196.

**Testy** (`make backtest-api-test`, `make backtest-db-test`, G11p): wynik endpointu = silnik
(przebieg, kup-i-trzymaj, transakcje, metryki, pokrycie), krzywa na granicy 90/91 dni,
endpoint pyta tylko o dane do końca testu, oceny zapisane po końcu nie zmieniają wyniku,
uwagi przechodzą kontrolę języka (`fusion.api.problems`), limity i zwalnianie miejsca po
każdym błędzie, prawdziwe zapytania równoległe (trzecie: 503), 413 z `Content-Length` i bez,
CORS (zapytanie wstępne, obce i podobne origin, `null`, inne nagłówki i metody, proste
zapytania obcej strony), Schemathesis (także na Postgresie), dane z Postgresa = dane
w pamięci i plan zapytania bez fragmentów spoza zakresu.

## 5c. Dane dla panelu wyników (E12b, bramka G12p)

Panel (E12b) niczego nie liczy w przeglądarce, więc API v1 dostało dwa rozszerzenia bez
zmiany istniejących pól:

- **`GET /v1/assets/{id}/indicators?timeframe=1h|4h|1d&limit=1..200`** (`listIndicators`):
  EMA 20 i 50, wstęgi Bollingera (20, 2) i RSI 14 dla ostatnich świec, od najnowszej. Te
  same wyrażenia co cechy `fs-1p` z E5 (`features/_impl/indicators.py` korzysta z `_ema`,
  `_bands`, `_rsi`), liczone na świecach wybranego interwału. Po luce w świecach wskaźnik
  startuje od nowa, a wartość przed końcem okna to `null`. API dolicza historię rozgrzewki
  (pole `warmup`), żeby pierwsze zwrócone punkty nie zależały od `limit`.
- **`AgentMetrics.brier_by_day`** w `GET /v1/agents/{name}/metrics`: średni Brier prognoz
  na żywo z każdego dnia UTC chwili oceny, z punktami odniesienia `baseline_50`
  i `baseline_freq` na tych samych chwilach (wykres „Brier w czasie”).

Testy: `tests/features/test_indicators.py` (TA-Lib i przykłady liczone ręcznie, kryterium
1e-9; zgodność z cechami `fs-1p`; luka; interwały 4 h i 1 d), `tests/api/test_api_indicators.py`
(odpowiedź równa serii liczonej niezależnie, rozgrzewka, 404, 422), schemathesis
(`listIndicators`), cache (`tests/api/test_api_cache.py`).

## 5d. Konto użytkownika (rozszerzenie 07.12.2026, bramka G6p2)

Logowanie tylko przez Google robi Better Auth w `web` (ADR-0004 „Zmiany”); API nie zna
ciasteczek ani haseł, tylko **JWT EdDSA** (15 min) wydany przez `web` i sprawdzany kluczami
z JWKS `web` (`goatcash.users`, `Verifier`): tylko `EdDSA`, `iss`, `aud`, wymagane `exp`,
`iat`, `sub`, życie tokena ≤ 15 min; JWKS odświeżany co 10 min i przy nieznanym `kid`
(najwyżej raz na 30 s); pusty JWKS nie kasuje znanych kluczy. Operacje (`/v1/me…`, tag `account`):

- `GET`/`DELETE /v1/me` (profil, usunięcie konta: wymaga sesji utworzonej najwyżej dobę temu, claim `sat`;
  kaskada w Postgresie; konto z historią bota 409),
- `GET`/`PUT /v1/me/watchlist` (obserwowane aktywa, najwyżej 20),
- `GET`/`POST /v1/me/strategies`, `GET`/`PUT`/`DELETE /v1/me/strategies/{id}` (strategie
  w formacie E11, najwyżej 50 na konto, blokada doradcza przy dodawaniu).

Każdy zasób konta przechodzi przez `require_owner` (właściciel z `sub` tokenu; cudzy zasób
= 404, nie 403, żeby nie zdradzać istnienia). Limity okna przesuwnego w Valkey (jeden skrypt
Lua) per użytkownik, per IP i per /48 dla IPv6; odpowiedź 429 z `RateLimit-Policy`,
`RateLimit` i `Retry-After`. Decyzje po recenzji (liczniki po usunięciu konta, nagłówek
`X-GoatCash-Client-IP`, limity dzienne czatu i generatora): ADR-0004 „Zmiany” 07.12.2026.
Konto bazy `goatcash_users` ma tylko tabele konta (bez `UPDATE` na `profiles`).

Testy: `tests/api/test_api_auth_jwt.py` (ataki z ADR-0004, Hypothesis na zmienionych bajtach
tokena, cache JWKS), `test_api_account.py` (0 IDOR na każdej operacji
z OpenAPI, mutacje `require_owner`), `test_api_ratelimit.py` (prawdziwy Valkey),
`test_api_account_db.py` (prawdziwy Postgres: kaskady, konto `goatcash_users`, limit 50
przy współbieżności), Schemathesis z tokenem świeżego użytkownika na każdy przypadek.
Recenzja: `docs/recenzje/rozszerzenie-recenzja-kont.md`.

## 6. Co przechodzi do produktu

Radar okazji (`/v1/radar`) i Indeks Gotowości (`/v1/market/readiness`) z E9; role użytkowników i e-mail z hasłem (konto Google, JWT/JWKS, `require_owner` i limity są
w 5d), audyt, panel administratora, WebSocket `/v1/stream`, testy
autoryzacji, IDOR, k6, OWASP ZAP (pełna bramka G6); parametr kwotowania i krótsze interwały
przy szerszym zbieraniu danych.
