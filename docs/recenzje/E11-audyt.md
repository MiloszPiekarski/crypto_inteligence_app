# Niezależny audyt E11: silnik backtestu, strategie, metryki, `POST /v1/backtests`, bramka G11p (werdykt: DO POPRAWY)

- **Kiedy:** 05.12.2026 (ok. 00:30–01:05 UTC), przed domknięciem E11 (stan `main` = `35c1964`
  po #186, PR #188 `85159aa` otwarty). Audyt wymagany promptem etapu („Przed domknięciem
  niezależny audyt całego E11 (osobny agent, własne mutacje) i poprawki”).
- **Źródło:** raport końcowy osobnego agenta bez kontekstu budowy E11 (dostał zakres etapu,
  kryteria G11p i listę plików), przeniesiony bez zmian treści (poza tym nagłówkiem);
  pliki robocze audytora (kopia `git worktree`, skrypty) nie zostały zachowane.
- **Co z tym zrobiono:** poprawki w PR 3 `claude/E11-domkniecie` (decyzja asystenta, zgoda
  ogólna właściciela 04.12.2026); obsługa ustaleń: `docs/gates/G11p.md`, sekcja „Audyt E11”.

- **Data:** 05.12.2026, ok. 00:30–01:05 UTC. **Stan audytowany:** `origin/main` = `35c1964` (PR #186), `origin/claude/E11-api` = `85159aa` (PR #188, otwarty). Kopia `git worktree --detach` z `origin/claude/E11-api`, kod importowany z kopii (`PYTHONPATH=<kopia>/services/platform/src`, sprawdzone przez `goatcash.__file__`). Na końcu kopia usunięta (`git worktree remove --force`), `git status` kopii przed usunięciem był czysty. Repozytorium główne nietknięte. Uwaga: w repozytorium głównym są niezacommitowane zmiany na gałęzi `claude/E11-domkniecie` (ci.yml, lekcje.md, metody.md, stan-pracy.md, praca/README.md). Nie są moje i ich nie audytowałem.
- **Audytor:** osobny agent, nie budował E11. Do GitHuba tylko odczyt (`gh api`, REST).
- **Środowisko:** `.venv` repozytorium głównego (FastAPI 0.165.0, Starlette 1.10.0), Docker (Timescale pg17 z testcontainers, ten sam obraz co testy).

## 1. Werdykt: DO POPRAWY

Kryteria G11p z `testy.md` 3a są spełnione na danych, na których sprawdzają je testy:

- 3 strategie zgadzają się z niezależnym przeliczeniem (TA-Lib + `Fraction`);
- metryki zgadzają się ze wzorami;
- pułapki dają `LookAheadError`;
- świeca dotykająca SL i TP jest rozliczana jako SL;
- 3 lata danych liczą się poniżej 1 s.

Moje niezależne przeliczenia też to potwierdzają: 60 przebiegów z lukami w danych, 0 różnic w transakcjach, maksymalna różnica kapitału 1,6e-14. Na 28 moich mutacji cele `make backtest-*` wykrywają 27.

Etap nie jest jednak gotowy do domknięcia bez poprawek. Są cztery powody:

1. **(P1)** Gdy dane aktywa zaczynają się później niż `start`, endpoint zwraca metryki, które wprowadzają w błąd. Przykład: 9 dni danych w zakresie 1096 dni daje CAGR −4,3% i czas obsunięcia 26 091 h (prawie 3 lata). Ochrona „CAGR tylko ≥ 30 dni” wtedy nie działa. Ten przypadek jest w teście `test_range_limits_inclusive`, ale test nie sprawdza metryk.
2. **(P2)** Udokumentowany „limit czasu 10 s na wywołanie” nie obejmuje czytania z bazy. Zmierzyłem 13,7 s i 18,2 s dla dwóch równoległych zapytań przy wolnej bazie.
3. **(P3, P4)** Dwie uwagi pokazywane użytkownikowi są niedokładne albo ich brakuje: `p_up` null jest liczone jako „brak oceny”, a niepełna rozgrzewka EMA nie ma uwagi.
4. **(P7)** Rozjazdy dokumentacji z kodem, m.in. `metody.md` §7 nie ma wzorów ani cytatu empyrical, choć D6/D7 i docstring `metrics.py` się do nich odwołują.

## 2. Ustalenia

### P1 (średnia): metryki liczone dla nominalnego zakresu, nie dla okresu z danymi

- **Miejsce:**
  - `services/platform/src/goatcash/backtest/_impl/engine.py:192–193`: pierwszy punkt krzywej to zawsze `start_ms` z kapitałem początkowym, niezależnie od tego, kiedy jest pierwsza świeca.
  - `metrics.py:156`: CAGR z rozpiętości krzywej.
  - `metrics.py:118–122`: szczyt obsunięcia w `start`.
  - `http_api/backtests.py:146`: uwaga „cały kapitał w aktywie przez cały zakres”.
- **Dowód:** skrypt na danych testowych API (`api_data`: BTC ma 9 dni danych od 2026-01-05), strategia kup i trzymaj, ten sam koniec:

  | zakres   | bars | missing | total_return | cagr    | max_dd_duration_h |
  | -------- | ---- | ------- | ------------ | ------- | ----------------- |
  | 1096 dni | 217  | 26 087  | −12,46%      | −0,0434 | 26 091            |
  | 31 dni   | 217  | 527     | −12,46%      | −0,7913 | 531               |
  | 9 dni    | 217  | 0       | −12,46%      | None    | 175               |

  Te same 217 świec i ten sam zwrot dają trzy różne CAGR. Czas obsunięcia 26 091 h dla inwestycji trwającej 9 dni wynika z tego, że okres bez danych (od `start` do pierwszej świecy) liczy się jako obsunięcie: wejście z kosztami jest poniżej kapitału początkowego. Pierwszy „godzinowy” zwrot obejmuje ok. 3 lata. Uwaga o brakujących świecach jest w odpowiedzi, ale metryki i tekst „przez cały zakres” jej przeczą.
- **Przy lukach na końcu i w środku** (mniejszy efekt): CAGR liczy się z 1438 h zamiast 1440 h zakresu, gdy brakuje 2 ostatnich świec (mój skrypt `e1_gaps`). Zwroty przez lukę są annualizowane jak zwroty 1 h (√8760), choć D6 mówi o „zwrotach co świecę 1 h”.
- **Skutek:** dla aktywa z krótszą historią niż żądany zakres (albo przy `start` przed początkiem danych) użytkownik dostaje roczne metryki policzone z kilku dni, oznaczone jako wynik całego zakresu. Kryterium G11p „metryki zgodne ze wzorami” jest formalnie spełnione, ale wzory są stosowane do złego okresu.
- **Poprawka (jedna z):**
  - (a) zaczynać krzywą i metryki od pierwszej świecy (`times[0] = ts pierwszej świecy`) i liczyć CAGR i warunek 30 dni z okresu pokrytego danymi;
  - (b) 422, gdy pierwsza świeca jest później niż `start` (albo luki > X% zakresu).

  Do tego test: ten sam wynik metryk dla zakresu 9 dni i 1096 dni przy tych samych danych, albo 422.

### P2 (średnia): limit 10 s nie ogranicza czasu czytania danych

- **Miejsce:**
  - `http_api/backtests.py:225–227`: `deadline` jest ustawiany przed czytaniem danych;
  - `engine.py:219`: deadline jest sprawdzany tylko w pętli symulacji;
  - `backtest/_impl/data.py:159`: jedna blokada i jedno połączenie dla wszystkich backtestów.
- **Dowód:** `PostgresBacktestData` z atrapą połączenia, każde zapytanie trwa 4,5 s (poniżej `statement_timeout` 5 s). Dwa równoległe `assessment_threshold` zwracają `[(503, 'Backtest przekroczył limit czasu 10 s.', 13.7), (503, …, 18.2)]`. Zapytania obu backtestów idą szeregowo przez blokadę: 4 × 4,5 s, a dopiero potem symulacja sprawdza deadline. Górna granica wynika z kodu: ok. 4 × 5 s = 20 s plus obliczenie.
- **Skutek:** zdania „limit czasu 10 s na wywołanie” w D10, `api.md` 5b D7 i `stride.md` (wiersz D) są nieprawdziwe. Wpływ jest ograniczony, bo nadal są najwyżej 2 obliczenia naraz. Test `test_concurrency_limit_and_release_after_errors` sprawdza limit czasu tylko z `TIME_LIMIT_S = -1`, więc nie wykrywa tego przypadku.
- **Poprawka:** sprawdzać deadline przed każdym zapytaniem i ustawiać `SET LOCAL statement_timeout` na pozostały czas, albo opisać rzeczywistą granicę (ok. 20 s) w dokumentacji. Test z wolnym źródłem (jak powyżej).
- **Pomiar najgorszego przypadku bez spowolnienia** (bez zastrzeżeń): Postgres z Timescale w kontenerze, 74 048 świec, 216 208 ocen (4 horyzonty), 1096 dni + rozgrzewka 10 000 h (EMA 500/1000). Czasy całego zapytania HTTP: EMA 0,51–0,64 s, ocena co godzinę 0,46–0,69 s, kup i trzymaj 0,37–0,58 s. Plan zapytania ocen: `Index Scan using assessments_asset_as_of`, 14,9 ms. W pamięci: 0,19–0,41 s.

### P3 (drobna): uwaga „nie było aktualnej oceny” liczy też oceny z `p_up` null

- **Miejsce:** `backtest/_impl/strategies.py:115` (licznik obejmuje `p_up is None`), `http_api/backtests.py:153–156` (tekst), opis pola w `schemas.py` („decyzje bez aktualnej oceny łącznej”).
- **Dowód:** oceny 24 h co godzinę, wszystkie z `p_up = null`. Odpowiedź: `decisions_without_assessment: 960`, uwaga „Przy 960 z 960 decyzji nie było aktualnej oceny łącznej”, choć aktualna ocena była przy każdej decyzji.
- **Skutek:** tekst dla użytkownika jest nieprawdziwy. Komentarz w kodzie strategii mówi poprawnie „bez aktualnej oceny z kierunkiem”.
- **Poprawka:** rozdzielić liczniki (brak oceny / ocena bez kierunku) albo zmienić tekst uwagi i opis pola.

### P4 (drobna): brak uwagi, gdy historii jest mniej niż rozgrzewka EMA

- **Miejsce:** `strategies.py:73` (`warmup_bars = 10·slow`), `http_api/backtests.py` (`notes()` nie porównuje `history_bars` z rozgrzewką).
- **Dowód:** EMA 100/200 (potrzebne 2000 h), dostępne 50 h historii. Odpowiedź ma `history_bars: 50` i tylko 3 standardowe uwagi. Pierwsze wejście jest 2026-02-02T23:00, ok. 12 dni po początku 40-dniowego testu, bo przez pierwsze ~150 świec testu EMA nie istnieje.
- **Skutek:** wynik zależy od dostępnej historii (start EMA z innej SMA), a użytkownik o tym nie wie. „Uczciwe sprawdzanie” z celu karty wymaga takiej uwagi.
- **Poprawka:** uwaga (albo 422), gdy `history_bars < warmup_bars`. Test.

### P5 (drobna): granica „koniec ≤ ostatnia pełna godzina” sprawdzona tylko z jednej strony

- **Miejsce:** `services/platform/tests/api/test_api_backtests.py:360` (odrzucenie tylko dla `end` = limit + 23 h), `:385` (przyjęcie `end` = limit).
- **Dowód:** mutacja M22 (`if body.end > limit + timedelta(hours=1)`) **przeżyła** `make backtest-api-test` (109 passed). Opis PR #188 podaje „granice limitów … koniec” jako wykryte. Wykryta była najwyraźniej tylko strona włączna.
- **Poprawka:** dodać przypadek `end = limit + 1 h` → 422.

### P6 (drobna): „brak zaglądania w przyszłość z konstrukcji” działa tylko dla strategii używających API kontekstu

- **Miejsce:** `backtest/_impl/context.py:6` („strategia nie ma skąd jej wziąć … z konstrukcji”), `context.py:117`, `engine.py` (lista `candles` jest w ramce `simulate`).
- **Dowód:** własna strategia z `sys._getframe(1).f_locals["candles"][k]` czyta świecę, na której otwarciu nastąpi wykonanie, i kończy bez błędu: 600 podglądów, kapitał 10 380 wobec 895 dla kup i trzymaj. Przez `gc.get_referrers` też znajduje pełną listę świec.
- **Skutek:** dziś niegroźne, bo są tylko 3 wbudowane strategie i nie ma kodu użytkownika. Ale zdanie G11p „błąd silnika w 100%” dotyczy wyłącznie 5 dróg przez `DecisionContext`, a nie każdej strategii w Pythonie. Portfel strategii z E11a albo przyszły kod strategii w Pythonie tę ochronę obejdzie.
- **Poprawka:** zapisać tę granicę w karcie E11 i w `metody.md`. W produkcie: strategie w osobnym procesie albo przegląd i lint zakazujący introspekcji.

### P7 (drobna): rozjazdy dokumentacji z kodem

1. `docs/dokumentacja/roadmapa.md:1184` (D6: „wzory jak w empyrical, cytat w `metody.md`, sekcja 7”), `:1195` (D7: „Wzory empyrical są przepisane … w `metody.md`”) i docstring `metrics.py` (definicje „`docs/praca/metody.md`, sekcja 7”). Na `origin/claude/E11-api` sekcja 7 `metody.md` ma 3 zdania bez wzorów i bez cytatu (status ⬜). Jeśli to część PR 3, D6/D7 nie powinny mówić o tym w czasie teraźniejszym.
2. `docs/praca/api.md:163–167`: prettier zamienił „(ciało > 4096 B …” w cytat Markdown (`> 4096 B, także bez …`). Akapit „Błędy” renderuje się rozbity na dwie części.
3. `services/platform/src/goatcash/http_api/security.py:13`: odsyłacz do `docs/api.md`, którego nie ma (powinno być `docs/praca/api.md`).
4. `services/platform/tests/backtest/test_bt_assessment.py:54`: docstring mówi „koniec testu po zamknięciu godz. 11 (111,5)”, a asercja (i poprawna semantyka) to wyjście sygnałem na otwarciu godz. 11 po 111,0.
5. Opis PR #186: „EMA ma jedną definicję w projekcie: `features.api.ema_values`”. W kodzie są dwie implementacje (`strategies.Ema` przyrostowa i `ema_values`), a test pilnuje ich równości do 1e-9. Karta D4 opisuje to poprawnie, PR upraszcza.
6. Numeracja decyzji „D6–D10” w `api.md` 5b koliduje z D1–D13 karty E11 (np. „D8” w `stride.md` i `security.py` to D8 z `api.md`, a w karcie D8 to point-in-time). Łatwo pomylić.

### P8 (drobna): lista transakcji bez limitu

- **Dowód:** 1096 dni, EMA 2/3 z SL = TP = 0,1%: odpowiedź 1 238 552 B (3300 transakcji w samym przebiegu strategii). Uzasadnienie D9 (`api.md`) dla krzywej dziennej to „ok. 2 MB odpowiedzi”, a lista transakcji tej skali nie ma ograniczenia.
- **Poprawka:** limit albo próbkowanie listy (z uwagą) albo zapis w D9, że lista jest pełna.

## 3. Mutacje audytora (niezależny zestaw, w kopii; kod wyjścia pytest, 5 nie wystąpił)

| #   | Mutacja                                              | Plik                   | Cel make            | Wynik                                                      |
| --- | ---------------------------------------------------- | ---------------------- | ------------------- | ---------------------------------------------------------- |
| M1  | TP sprawdzany przed SL                               | engine.py              | backtest-stops-test | wykryta (1 failed)                                         |
| M2  | luka przez SL po cenie SL zamiast otwarcia           | engine.py              | stops / reference   | wykryta przez stops; reference przechodzi (7 passed)       |
| M3  | brak poślizgu na wyjściu                             | engine.py              | reference           | wykryta (5 failed)                                         |
| M4  | brak prowizji na wyjściu                             | engine.py              | reference           | wykryta (5 failed)                                         |
| M5  | ostatni punkt krzywej bez kosztów zamknięcia         | engine.py              | reference / metrics | wykryta przez reference; metrics przechodzi                |
| M6  | ekspozycja bez świec zamkniętych SL/TP               | engine.py              | metrics             | wykryta                                                    |
| M7  | SL/TP liczone od ceny z poślizgiem                   | engine.py              | reference / stops   | wykryta przez reference (2 failed); stops przechodzi       |
| M8  | wiek oceny: 2 h wyłącznie (`>=`)                     | context.py             | signal, lookahead   | wykryta w obu                                              |
| M9  | remis `as_of` bez `known_at`                         | context.py             | signal / lookahead  | wykryta przez signal                                       |
| M10 | Sortino: średnia tylko ujemnych                      | metrics.py             | metrics             | wykryta                                                    |
| M11 | czas obsunięcia: nowy szczyt tylko przy `>`          | metrics.py             | metrics             | wykryta                                                    |
| M12 | CAGR od 30 dni wyłącznie                             | metrics.py             | metrics             | wykryta                                                    |
| M13 | przecięcie `pf < ps`                                 | strategies.py          | reference           | wykryta                                                    |
| M14 | rozgrzewka EMA 2·slow zamiast 10·slow                | strategies.py          | reference           | wykryta (1 failed)                                         |
| M15 | oceny od `start` (bez okna 2 h)                      | engine.py              | signal / api / db   | wykryta tylko przez api (1 failed); signal i db przechodzą |
| M16 | SQL ocen bez `created_at <= until`                   | data.py                | db / api            | wykryta przez db (4 failed)                                |
| M17 | SQL ocen bez `horizon = '1d'`                        | data.py                | db                  | wykryta                                                    |
| M18 | SQL świec bez dolnej granicy `ts`                    | data.py                | db                  | wykryta                                                    |
| M19 | SQL ocen bez dolnej granicy `as_of`                  | data.py                | db                  | wykryta                                                    |
| M20 | 3 backtesty naraz                                    | backtests.py           | api                 | wykryta                                                    |
| M21 | brak `BacktestTimeoutError` w silniku                | engine.py              | api                 | wykryta                                                    |
| M22 | koniec ≤ ostatnia pełna godzina + 1 h                | backtests.py           | api                 | **PRZEŻYŁA** (109 passed), P5                              |
| M23 | `BodyLimit` nie liczy ciała chunked                  | limits.py              | api                 | wykryta                                                    |
| M24 | krzywa dzienna od 90 dni (`>=`)                      | backtests.py           | api                 | wykryta                                                    |
| M25 | ocena widoczna 1 h przed zapisem (silnik i kontekst) | engine.py + context.py | signal, lookahead   | wykryta w obu                                              |
| M26 | trafność: zysk `>= 0`                                | metrics.py             | metrics             | wykryta                                                    |
| M27 | zmienność z odchyleniem populacji                    | metrics.py             | metrics             | wykryta                                                    |
| M28 | annualizacja 8784 zamiast 8760                       | metrics.py             | metrics             | wykryta                                                    |

## 4. Sprawdzone i bez zastrzeżeń (z dowodem)

- **Cele G11p na kodzie z kopii:** reference 7 passed, metrics 6, lookahead 15, stops 2, signal 29, performance 4 (assessment_threshold 0,16 s), api 109, db 7 (Timescale w kontenerze), coverage 97,73% (≥ 95%). API uruchomione 5 razy z rzędu: 72/72 za każdym razem, bez niestabilności.
- **Semantyka silnika** (D3) zgodna z kodem: decyzja w t ze świec zamkniętych ≤ t, wykonanie na `open` świecy t, SL/TP od ceny otwarcia wejścia od świecy wejścia, SL przed TP, luka przez SL → otwarcie, TP po cenie TP, koszty na każde wypełnienie, zamknięcie `end_of_test` z kosztami.
- **Niezależne przeliczenie z lukami w danych:** 60 ziaren, 27 luk w każdym, także 2 ostatnie godziny. `reference_run` (TA-Lib + `Fraction`, bez kodu `backtest`) daje 0/60 różnic transakcji i maksymalną różnicę kapitału 1,6e-14.
- **Metryki:** Sharpe, Sortino i maks. obsunięcie z krzywej silnika policzone przez numpy, różnica < 1e-9 we wszystkich 60 przebiegach. Wzory zgodne z empyrical (Sharpe ddof=1, downside √mean(min(r,0)²)). Ręczny rachunek w `test_known_series_by_hand` sprawdziłem i się zgadza (σ = 0,0957427…, Sharpe 24,4392, Sortino 46,7974).
- **Ochrona przed zaglądaniem w przyszłość przez API kontekstu:**
  - prefiksy zamrożone;
  - indeks poza prefiksem daje `LookAheadError`;
  - `bars(t' > t)` i `assessment(t' > t)` dają błąd;
  - kontekst sam sprawdza bufor (M25 jest wykrywana, nawet gdy zmienione są obie warstwy);
  - oceny E9 są niezmienne (`ON CONFLICT … DO NOTHING` w `fusion/_impl/store.py`), więc `created_at` jest wiarygodnym czasem zapisu.
- **Reguła świeżości oceny** zgodna z API E9 (`http_api/assessment.py`: `now − 2 h ≤ as_of`, włącznie).
- **SQL:** parametry, obie granice `ts` na hypertable (test planu), horyzont, para, `created_at ≤ until`. Konto `goatcash_api` ma SELECT na `candles_ref` i `assessments` (`infra/compose/staging/ensure-api-role.sh:53–54`). Sesja `default_transaction_read_only` i `statement_timeout 5s`. `QueryCanceled` daje 503.
- **Walidacja:**
  - strefa `+02:00` na pełnej godzinie jest przyjmowana, a `+05:30` odrzucana;
  - liczby całkowite dla `initial_capital` i `costs` przyjmowane;
  - głęboko zagnieżdżony JSON daje 422;
  - aktywo kwotowania (USDT) daje 404;
  - `end` = limit + 1 h daje 422.
- **CORS dla POST:** FastAPI 0.165 ma `strict_content_type=True`, więc ciało bez `Content-Type` albo z `text/plain` nie jest parsowane jako JSON (test `test_simple_cross_site_post_does_not_run`, 4 warianty, 422). Proste zapytanie obcej strony nie uruchamia obliczenia.
- **Jeden proces API** (`infra/compose/staging/compose.yaml:67–79`, uvicorn bez `--workers`), więc „2 naraz w procesie” = 2 naraz na serwerze.
- **Zakres:** nic z „Dokończenia w ścieżce produktu” nie weszło (brak kolejki, walk-forward, DSR, wektorowego, CSV). Pięć punktów zakresu ścieżki pracy jest zrealizowanych: krzywa z obsunięciem i lista transakcji są w odpowiedzi.
- **CI (stan 00:59 UTC):**
  - PR #188 (`85159aa`): 19 success, 3 w toku (3 testy, G1 na obu systemach), 5 failure:
    - G11p na obu systemach: tylko „FAIL wymagany raport BRAK: docs/gates/G11p.md”, 9 PASS, w tym `db` na ubuntu (32 s); oczekiwane;
    - G12p na obu systemach: oczekiwane;
    - G9p ubuntu: błąd infrastruktury, Docker Hub zwrócił 500 przy pobieraniu `testcontainers/ryuk:0.8.1`; niezwiązany z E11, do ponowienia.
  - `main` po #186 (`35c1964`): `ci` i `deploy-staging` jeszcze w toku. G11p i G12p failure (oczekiwane), Dependabot npm failure (niezwiązane).

## 5. Czego nie sprawdzono i dlaczego

- Wyników na prawdziwych danych staging (dostęp i klucze tylko u właściciela) ani tego, czy wszystkie aktywa uniwersum mają historię od 2023 r. Od tego zależy, jak często P1 wystąpi w praktyce.
- Opóźnienia innych endpointów API w czasie trwania backtestu (CPU i GIL w puli wątków). Nie mierzone.
- Zgodności odpowiedzi z OpenAPI poza istniejącymi testami Schemathesis (nie uruchamiałem ich osobno poza `backtest-api-test`).
- Pełnego `make gate G=11p`, `make audit` i `pre-commit` w kopii. Uruchamiałem poszczególne cele pytest bezpośrednio, z tymi samymi argumentami co Makefile, przez `.venv` repozytorium głównego.
- CI w toku (stan na 00:59 UTC): nie czekałem na koniec `3 testy` i G1.
