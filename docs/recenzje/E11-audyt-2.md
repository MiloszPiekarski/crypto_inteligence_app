# Drugi niezależny audyt E11: backtest, `POST /v1/backtests`, bramka G11p (werdykt: DO POPRAWY, G11p zostaje zaliczona)

- **Kiedy:** 05.12.2026 (ok. 11:20–13:10 UTC), po zamknięciu E11 (`main` = `2902b1a`). Drugi
  audyt na prośbę właściciela.
- **Źródło:** raport końcowy osobnego agenta. Agent dostał tylko prompt właściciela
  i ścieżki w repo, bez wniosków budującego. Raport przeniesiony bez zmian treści, poza tym
  nagłówkiem. Pliki robocze audytora nie zostały zachowane.
- **Weryfikacja asystenta (05.12.2026, `main` = `2902b1a`, kod z repozytorium głównego):**

  | Ustalenie | Odtworzone? | Jak                                                                                                                                                                                                              |
  | --------- | ----------- | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
  | U1        | tak         | N01 i N02: 187 passed. Na kodzie `main` dokładne dotknięcie (`_cross_then((100, 105, 95, 101))`) daje `stop_loss` 95,0, a po N01 `take_profit` 105,0                                                             |
  | U2        | tak         | N22, N40, N43, N53, N57: każda 187 passed (kod wyjścia 0)                                                                                                                                                        |
  | U3        | tak         | Job „3 testy” przed E11: 18 min 47 s (47427158173) i 19 min 34 s (47232633111). Po E11: 15 min 18 s, 14 min 57 s, 11 min 17 s. Czasy pojedynczych plików w logu NIESPRAWDZONE                                    |
  | U4        | tak         | `docs/stan-pracy.md:48–49`                                                                                                                                                                                       |
  | U5        | tak         | PyPI: 0.7.1 (26.10), 0.7.2 (02.11), 0.7.3 (16.11.2026); `roadmapa.md:1191`, `metody.md:604`                                                                                                                      |
  | U6        | tak         | `compute.py:3–6` (odcinki osobno) a `strategies.py:80–87` (EMA po kolejnych zamknięciach, bez restartu po luce); test równości na `random_bars(3, 500)`                                                          |
  | U7        | tak         | `05:30+05:30` i `05:45+05:45` (= 00:00 UTC): 422 „start musi być pełną godziną UTC”                                                                                                                              |
  | U8        | tak         | N50: 187 passed, `db` 8 passed                                                                                                                                                                                   |
  | U9        | tak         | N06: 187 passed, `db` 8 passed                                                                                                                                                                                   |
  | U10       | tak         | N28 i N29: 187 passed                                                                                                                                                                                            |
  | U11       | częściowo   | Kod: `psycopg.connect` bez `prepare_threshold` (domyślnie 5). Pomiar planu ogólnego NIESPRAWDZONY                                                                                                                |
  | U12       | tak         | Karta E11 nie ma decyzji o 4. PR (#190)                                                                                                                                                                          |
  | U13       | tak         | `engine.py:352`: `missing_bars` = godziny zakresu − świece, z godzinami przed początkiem danych                                                                                                                  |
  | U14       | tak         | (a) `test_api_db.py` ma `pytestmark = pytest.mark.db`, a `addopts` wyklucza `db`; (b) `backtests.py:191`: `>` 90 dni; (c) `ensure-api-role.sh:53–54`: 8 tabel; (d) tabela dowodów w `testy.md` kończy się na G5p |
  | U15       | tak         | `text/plain`: 422 „body: Input should be a valid dictionary…”; „Value error,” w komunikatach                                                                                                                     |
  | U16       | tak         | `testy.md` §4: „< 15 min”; Dependabot `glob` po `d38df19`: failure (47471424741)                                                                                                                                 |

- **Co z tym zrobiono:** właściciel zaakceptował 05.12.2026 wszystkie rekomendacje. Poprawki
  w PR `claude/E11-audyt-2-poprawki` (karta E11, D15); obsługa każdego ustalenia i mutacje po
  poprawkach (15 z 15 wykrytych): `docs/gates/G11p.md`, sekcja „Drugi audyt E11”;
  zgłoszenia `tech-debt` #196–#198 (U15, U16).

- **Data:** 05.12.2026, ok. 11:20–13:10 UTC.
- **Stan audytowany:** `origin/main` = `2902b1a50fc8dc6aa02988b12c40ed957ca3b4bd` (#192). Kod E11 jest bez zmian od `d27c65b` (#191). Staging `api.goatcash.app` po wdrożeniu `2902b1a` (`deploy-staging` 47506783180 zielony).
- **Audytor:** osobny agent. Nie budował E11 i nie znał wniosków budującego.
  - GitHub tylko do odczytu (`gh api`, REST).
  - Staging tylko do odczytu: `curl`, najwyżej 3 zapytania naraz, łącznie 22 obliczone backtesty, bez testu obciążenia.
- **Środowisko:** sesja w chmurze (Linux, root), `.venv` repozytorium głównego (Python 3.12), Docker z Testcontainers (Timescale pg17, ten sam obraz co testy).
  - Kod uruchamiany z kopii `git worktree --detach` na `origin/main` (`PYTHONPATH=<kopia>/services/platform/src`, sprawdzone przez `goatcash.__file__`).
  - Mutacje tylko w kopii. Kopia usunięta na końcu.
  - Repozytorium główne nietknięte (`git status` czysty).
  - Pliki robocze audytora (skrypty, wyniki mutacji, odpowiedzi staging) były w katalogu roboczym sesji i nie są częścią repo.
- **Źródło prawdy:** repo na `origin/main`. Rozbieżności kodu z dokumentacją (i dokumentacji z dokumentacją) są ustaleniami.

## 1. Werdykt: DO POPRAWY. G11p zostaje zaliczona

Każde kryterium G11p (`testy.md`, sekcja 3a) sprawdziłem osobno, także własnymi, niezależnymi przeliczeniami. Wszystkie są spełnione.

- **3 strategie referencyjne.**
  - Napisałem własny symulator: `Decimal`, własna EMA, bez kodu `backtest` i bez `bt_helpers`.
  - Uruchomiłem go na 450 losowych przebiegach. Dane miały luki, początek danych po `start`, luki na końcu, oceny przedatowane i `p_up` null.
  - Wynik: 0 różnic transakcji (13 307 transakcji), maksymalna różnica kapitału końcowego 2,1e-14. Ekspozycja i liczba decyzji bez oceny identyczne.
  - Staging: BTC i APT, 120 dni, kup i trzymaj, EMA 12/26 oraz EMA z SL/TP. Wszystkie transakcje są identyczne z moim przeliczeniem ze świec pobranych z `/v1/assets/{id}/candles`, kapitał zgadza się do 1,2e-14.
- **Metryki do 1e-6.**
  - Porównałem 60 przebiegów silnika (z lukami) z `empyrical-reloaded` 0.7.3 uruchomioną osobno: `annual_volatility`, `sharpe_ratio`, `sortino_ratio`, `max_drawdown`, `cum_returns_final`, a `cagr` na przebiegach bez luk.
  - Maksymalna różnica względna: 2,2e-14.
  - Wzory sprawdziłem też w źródle `stats.py` 0.7.3 i ręcznie na serii z testu.
- **Strategia-pułapka.**
  - Każda jawna droga do przyszłości kończy się `LookAheadError`.
  - Drogi „sprytne” sprawdziłem osobno: obiekt pomocniczy `ctx._tape`, bufor zapamiętany z poprzedniej decyzji, wycinek poza prefiksem, pole `ctx._latest`. Żadna nie daje dostępu do świecy zamkniętej po t (0 h).
  - Wyjątek to introspekcja interpretera (`gc`, ramki): daje dostęp na 600 h naprzód. Ta granica jest opisana w D14 (P6).
- **SL i TP na jednej świecy.**
  - Świeca dotykająca obu poziomów jest rozliczana jako SL.
  - Kod na `main` robi to poprawnie także przy dokładnym dotknięciu: low = SL = 95 i high = TP = 105 daje `stop_loss` po 95,0.
  - Test kryterium nie obejmuje jednak dokładnego dotknięcia (U1).
- **Wydajność: 3 lata ≤ 10 s.**
  - Lokalnie 0,16–0,27 s na strategię (dane → `MarketView` → silnik → metryki, razem z kup-i-trzymaj).
  - CI: całe sprawdzenie 2 s (4 strategie).
  - Staging: całe wywołanie HTTP dla 1096 dni, z bazą, 1,2–2,0 s.
- **Dowód.** `verify_ci` z `scripts/gate_guard.py` na `G11p.passed.json` i `origin/main` zwraca `[]`, zarówno z własnym `github_get`, jak i przez `gh api`.

Nie ma ustaleń poważnych. Są drobne i uwagi:

1. **Granice bez testów z obu stron.** To powtórka lekcji E11, a w jednym miejscu dotyczy samego kryterium G11p. 12 z 55 nierównoważnych mutacji audytora przeżyło cele G11p, w większości na równościach:
   - dokładne dotknięcie SL/TP;
   - zakres 1096 dni + 1 h;
   - granica uwagi o rozgrzewce;
   - granica limitu ciała (4096 B z `Content-Length` i 4097 B bez niego);
   - wyjście przy równych EMA.
2. **Przyczyna PR #190 jest opisana nieprawdziwie.** Job testów wydłużył się przez zmienność szybkości runnera, a nie przez testy E11. Same limity są uzasadnione.
3. **Rozjazdy dokumentacji:**
   - `stan-pracy.md` nadal pisze „NIESPRAWDZONE” o staging;
   - uzasadnienie D7 („bez aktywnego utrzymania”) jest nieprawdziwe;
   - „jedna definicja EMA” nie obejmuje luk;
   - drobiazgi w `G11p.md`, `api.md` i `testy.md`.

G11p zostaje zaliczona, bo kod jest poprawny we wszystkich sprawdzonych przypadkach brzegowych, a kryteria potwierdzają moje niezależne przeliczenia, także na staging. Ustalenia dotyczą testów (luki w wykrywaniu przyszłych regresji) i dokumentacji, a nie błędnych wyników.

## 2. Ustalenia

| ID  | Waga   | Co jest źle                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                  | Dowód                                                                                                                              | Jak odtworzyć                                                                                                                                                                                                                         | Rekomendacja                                                                                                                                                                                                                             |
| --- | ------ | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ | ---------------------------------------------------------------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| U1  | drobne | Kryterium G11p „świeca **dotykająca** SL i TP = SL” nie jest testowane przy dokładnym dotknięciu. Testy używają przebicia: low 94 < SL 95 i high 106 > TP 105. Mutacje `c.low < pos.stop` (N01) i `c.high > pos.take` (N02) przeżywają wszystkie cele G11p (187 passed). Przy N01 świeca z low = SL i high = TP rozliczyłaby się jako **TP**, czyli odwrotnie niż kryterium, a bramka zostałaby zielona. Równość jest osiągalna w float: `100·(1−0,05) = 95,0`.                                                                                                                                                                                                                                                                                                                                              | `engine.py:251`, `:254`; `test_bt_reference.py:331–340` (`test_candle_touching_sl_and_tp_settles_as_sl`)                           | W kopii zamienić `<=` na `<` w `engine.py:251`; wszystkie cele G11p (te same pliki co `make backtest-stops-test` i `backtest-reference-test`) przechodzą. Kod na `main` z `_cross_then((100, 105, 95, 101))` daje `stop_loss` po 95,0 | Dodać przypadki: low = SL i high = TP (oczekiwany SL); high = TP bez SL (oczekiwany TP); low = SL bez TP (oczekiwany SL)                                                                                                                 |
| U2  | drobne | Inne granice sprawdzone tylko z jednej strony (lekcja E11: „wartość na granicy przechodzi, pierwsza za granicą jest odrzucana”). (a) Zakres 1096 dni + 1 h jest przyjmowany po mutacji N43; test ma tylko 1097 dni. (b) Uwaga o rozgrzewce przy `history_bars = needed − 1` (N40); test ma 50 z 2000. (c) Limit ciała na granicy. Po mutacji N57 (`>=` zamiast `>`) ciało dokładnie 4096 B **z** `Content-Length` (tak wysyła przeglądarka) jest odrzucane; test „na granicy” wysyła ciało tylko w kawałkach, bez `Content-Length`. Po mutacji N53 ciało 4097 B bez `Content-Length` przechodzi; test ma 4097 B paddingu, czyli ok. 4160 B ciała. (d) Wyjście z pozycji przy równych EMA (N22).                                                                                                              | `schemas.py:330`, `http_api/backtests.py:162`, `limits.py:42`, `strategies.py:96`; `test_api_backtests.py:367`, `:442`, `:640–653` | Mutacje N22, N40, N43, N53 i N57 (tabela w sekcji 3): kod wyjścia 0 dla wszystkich celów G11p                                                                                                                                         | Testy granic: 1096 d (200) i 1096 d + 1 h (422); `history = needed` (bez uwagi) i `needed − 1` (z uwagą); ciało dokładnie 4096 B z `Content-Length` (przechodzi) i 4097 B w obu wariantach (413); przypadek ręczny „równe EMA w pozycji” |
| U3  | drobne | Uzasadnienie PR #190 i komentarz w `ci.yml` są nieprawdziwe: „z testami backtestu sam pytest trwa 19–20 min” i „Przyczyna wydłużenia: testy E11 (…)”. Według logów pliki backtestu i `test_api_backtests.py` (bez wspólnego pliku Schemathesis) zajmują ok. 20 s z 19 min 23 s (47466318795) i 11 s z 10 min 52 s (47506783211). Te same 1522 testy trwały 10 min 52 s cztery godziny później. Job „3 testy” przed E11 trwał już 18 min 47 s – 19 min 34 s (47427158173 na `3c24c35`, 47232633111 na `b76e11f`). Najdłuższe pliki to `test_fusion_report.py` (186 s / 93 s) i `test_agent_properties.py` (137 s / 74 s), a nie testy E11. Przyczyną jest zmienność szybkości runnera; wolnego ani zawieszonego testu nie ma. Sam limit 30 min jest uzasadniony: ostatnie joby trwały 11–15 min, zapas ≥ 50%. | `.github/workflows/ci.yml:112–114`; opis PR #190; `docs/gates/G11p.md` (#190); `docs/lekcje.md`, E11, ostatnia pozycja             | `gh api …/actions/jobs/<id>/logs` dla joba „3 testy” w przebiegach 47466318795, 47463156860 i 47506783211; czas pliku = różnica znaczników czasu w logu                                                                               | Poprawić komentarz w `ci.yml`, zapis w `G11p.md` i lekcję: przyczyna to zmienność runnera (10–20 min na tym samym zestawie), testy E11 zajmują ok. 20 s. Lekcja E7: twierdzenia o zachowaniu systemu bierzemy z kodu (tu: z logu)        |
| U4  | drobne | `stan-pracy.md` pisze: „**NIESPRAWDZONE:** `POST /v1/backtests` na prawdziwych danych staging (wywołanie z poza sesji; D9: poza dowodem)”. To przeczy `G11p.md` („Sprawdzony 05.12.2026 z sesji w chmurze (`curl`)…”), opisowi PR #191 i `start-nowej-rozmowy.md:128`. Endpoint jest z sesji osiągalny (ten audyt: 22 obliczenia).                                                                                                                                                                                                                                                                                                                                                                                                                                                                           | `docs/stan-pracy.md:48–49`                                                                                                         | Porównać z `docs/gates/G11p.md`, sekcja „Co nie jest częścią dowodu”                                                                                                                                                                  | Zastąpić wynikiem sprawdzenia z `G11p.md` i z tego audytu                                                                                                                                                                                |
| U5  | drobne | Uzasadnienie odstępstwa D7 jest nieprawdziwe. D7 mówi „biblioteka bez aktywnego utrzymania (fork empyrical-reloaded)”, a `metody.md` §7 „fork bez aktywnego rozwoju”. PyPI pokazuje wydania `empyrical-reloaded` 0.7.1 (26.10.2026), 0.7.2 (02.11.2026) i 0.7.3 (16.11.2026). `metody.md` sam cytuje 0.7.3 „sprawdzone w źródle 05.12.2026”. Samo odstępstwo nie zmienia wyników: wzory zgadzają się z 0.7.3 do 2,2e-14 (sekcja 1).                                                                                                                                                                                                                                                                                                                                                                          | Karta E11, D7 (`docs/dokumentacja/roadmapa.md`); `docs/praca/metody.md` §7 („Odstępstwo (D7)”)                                     | `curl https://pypi.org/pypi/empyrical-reloaded/json` (daty wydań)                                                                                                                                                                     | Zmienić uzasadnienie na prawdziwe (np. nowa zależność z pandas tylko do testów; kryterium spełnia rachunek ręczny i `Fraction`). Rozważyć test porównawczy z empyrical jako zależnością tylko testową (0.7.3 ma ponad 2 tygodnie)        |
| U6  | drobne | „Jedna definicja EMA” (D4, `metody.md` §7) obejmuje tylko dane bez luk. Cechy `fs-1p` liczą EMA osobno dla każdego ciągłego odcinka („nic sprzed luki”), a strategia liczy EMA przez lukę, jakby świece następowały po sobie. Test równości (`test_ema_strategy_uses_features_ema`) używa danych bez luk. Przy luce wyniki się różnią, a dokumentacja tego nie mówi. Wpływ dziś mały: na staging BTC i APT nie mają luk w zakresie (G4p: 0 luk bez opisu).                                                                                                                                                                                                                                                                                                                                                   | `features/_impl/compute.py:3–9`; `backtest/_impl/strategies.py:278–285`; `test_bt_reference.py:378–389`                            | Przegląd kodu; test równości używa `random_bars(3, 500)` bez `gaps`                                                                                                                                                                   | Zapisać ograniczenie w D4 i w `metody.md` §7 („Ograniczenia”) albo restartować EMA po luce jak w cechach (z testem z luką)                                                                                                               |
| U7  | drobne | Walidacja „pełna godzina UTC” sprawdza minuty w strefie zapisu, a nie w UTC. `2026-11-01T05:30:00+05:30` (= 00:00 UTC) jest odrzucane z komunikatem „start musi być pełną godziną UTC”. Test ma tylko `05:00+05:30` (= 23:30 UTC, słusznie odrzucane).                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                       | `http_api/schemas.py:323–327`; `test_api_backtests.py:363`                                                                         | Staging: `POST /v1/backtests` ze `start` `2026-11-01T05:30:00+05:30` daje 422                                                                                                                                                         | Sprawdzać `value.astimezone(UTC)`; test z `+05:30` i `+05:45` dla chwili będącej pełną godziną UTC                                                                                                                                       |
| U8  | drobne | Warunek SQL świec `q.symbol = %(quote)s` nie ma w teście wiersza, który odrzuca (lekcja E11). Dane testu `db` mają świece tylko z kwotowaniem USDT (BTC/USDC jest tylko w ocenach). Mutacja N50 (bez warunku kwotowania) przeżywa cele `g11p` i `db`. Dziś bez skutku: uniwersum ma jedno kwotowanie.                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                        | `backtest/_impl/data.py:49`; `test_bt_data_db.py:55–60`, `:103–118`                                                                | Mutacja N50 + `make backtest-db-test`: 8 passed                                                                                                                                                                                       | Dodać świece BTC/USDC (z innymi cenami) do danych testu `db`                                                                                                                                                                             |
| U9  | drobne | Pierwsza warstwa ochrony ocen w silniku (`max(known_at, as_of) ≤ t`) nie ma testu z oceną przedatowaną (`created_at < as_of`) w zakresie testu. Mutacja N06 (ujawnianie tylko po `known_at`) przeżywa cele `g11p` i `db`. Skutkiem mutacji jest głośny błąd, a nie wyciek: druga warstwa (`context.py:126`) zgłasza `LookAheadError`. Lekcja E7 (każda warstwa ma test przy wyłączonej drugiej) jest więc spełniona w połowie.                                                                                                                                                                                                                                                                                                                                                                               | `engine.py:229`; `context.py:126–129`; dane `test_bt_data_db.py:78–79` (jedyna ocena przedatowana jest poza zakresem odczytu)      | Mutacja N06 + cele G11p: 187 passed, `db` 8 passed                                                                                                                                                                                    | Test silnika z oceną przedatowaną w zakresie: brak błędu, ocena użyta od `as_of`                                                                                                                                                         |
| U10 | drobne | Dwie metryki bez testu wariantu brzegowego. (a) CAGR przy lukach: mutacja N28 (lata z liczby zwrotów zamiast z czasu) przeżywa, bo żaden test z lukami nie sprawdza CAGR. (b) Profit factor przy samych stratach: mutacja N29 (None zamiast 0,0) przeżywa. Kod jest zgodny z D6 (h = godziny okresu z danymi), więc to luka testu, nie błąd.                                                                                                                                                                                                                                                                                                                                                                                                                                                                 | `metrics.py:156`, `:142`; `test_bt_metrics.py:65–83`                                                                               | Mutacje N28 i N29: kod wyjścia 0                                                                                                                                                                                                      | Test CAGR na krzywej z luką (liczba wpisana ręcznie); `profit_factor([-1, -2]) == 0`                                                                                                                                                     |
| U11 | uwaga  | Test planu zapytania o świece sprawdza tylko jedno wykonanie (plan dla konkretnych wartości). Wspólne połączenie (`_Session`) wykonuje to samo zapytanie wiele razy, a psycopg przygotowuje je po 5 wykonaniach. Przy planie ogólnym (`plan_cache_mode = force_generic_plan`) zapytanie skanuje indeksy wszystkich 21 fragmentów zamiast 3 (`Append`, `Subplans Removed: 0`). W moim pomiarze Postgres wybrał 20 planów konkretnych i 0 ogólnych (`pg_prepared_statements`), więc dziś to nie występuje. Na staging (ok. 157 fragmentów) nie mierzyłem.                                                                                                                                                                                                                                                      | `backtest/_impl/data.py:44–53`, `:154–206`; `test_bt_data_db.py:243–265`                                                           | W kopii: `PREPARE` z `CANDLES_SQL`, potem `EXPLAIN (ANALYZE) EXECUTE` przy `force_custom_plan` (3 fragmenty) i `force_generic_plan` (21)                                                                                              | Test z `force_generic_plan` (np. czas albo liczba odczytów bloków) albo `prepare_threshold=None` dla sesji backtestu                                                                                                                     |
| U12 | uwaga  | Etap ma 4 PR-y (#186, #188, #189, #190) plus dowód (#191), a zasada mówi o 1–3 PR-ach na etap (`CLAUDE.md`, tryb, pkt 4). #190 jest uzasadniony (czerwone `ci-ok` blokowało wdrożenie) i opisany jako „dodatkowy PR ponad plan D1 (decyzja asystenta…)” w `G11p.md` i w opisie PR. Karta E11 (D1–D14) nie zapisuje tego jako odstępstwa.                                                                                                                                                                                                                                                                                                                                                                                                                                                                     | `docs/gates/G11p.md` (PR-y etapu); karta E11                                                                                       | —                                                                                                                                                                                                                                     | Dopisać D15 (albo uzupełnić D1) w karcie E11                                                                                                                                                                                             |
| U13 | uwaga  | `missing_bars` i uwaga „W zakresie testu brakuje N świec 1 h (luki w danych)” liczą też godziny przed pierwszą świecą aktywa. Przykład ze staging: APT od 2022-12-01 daje „brakuje 744 świec (luki w danych)”, a 744 to cały grudzień 2022 przed początkiem danych. Obok jest uwaga „okres z danymi: od 2023-01-01”. Tak samo z ostatnią godziną przed jej zapisem: `end` = bieżąca pełna godzina o 13:00:12 dało „brakuje 1 świecy 1 h (luki w danych)”, choć świeca jeszcze nie przyszła. Liczby są poprawne, ale podpis „luki w danych” wprowadza w błąd.                                                                                                                                                                                                                                                 | `engine.py:352`; `http_api/backtests.py:168–170`; `schemas.py:386`                                                                 | Staging: APT, `ema_cross`, 2022-12-01 – 2025-12-01; BTC z `end` 2026-12-05T13:00Z wysłane o 13:00:12                                                                                                                                  | Rozdzielić „przed początkiem danych” i „luki w okresie z danymi” (osobne pole albo tekst uwagi)                                                                                                                                          |
| U14 | uwaga  | Drobne rozjazdy dokumentacji. (a) `G11p.md` pisze „Poza bramką, w pełnym `pytest`: … `test_api_db.py`”, ale ten plik ma marker `db`, wyłączony w pełnym pytest (`pyproject.toml:94`), i działa w bramce G6p (`api-db-test`). (b) D11 mówi „krzywa dziennie od 91 dni”, a kod przełącza na krzywą dzienną od 90 dni + 1 h (`> 90 dni`, `backtests.py:193`). (c) `api.md` §3 podaje, że konto `goatcash_api` ma SELECT „tylko na assets, instruments, candles_ref, dq_status”, a skrypt nadaje 8 tabel, w tym `assessments` czytane przez backtest (`ensure-api-role.sh:53–54`; zaszłość z E7/E9). (d) Tabela „Dowody zaliczonych bramek” w `testy.md` (sekcja 3) kończy się na G5p, bez G6p–G11p (zaszłość).                                                                                                  | Pliki wskazane obok                                                                                                                | —                                                                                                                                                                                                                                     | Poprawić przy najbliższym PR dokumentacji                                                                                                                                                                                                |
| U15 | uwaga  | Komunikaty 422 są częściowo po angielsku (teksty pydantic), np. `body: Input should be a valid dictionary or object to extract fields from` i przedrostek `Value error,`. Tak jest od E6. Lekcja E11 przetłumaczyła tylko 400.                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                               | Staging: `POST` z `text/plain`; `errors.py:61–68`                                                                                  | —                                                                                                                                                                                                                                     | Tłumaczyć `msg` według `type` błędu pydantic (np. `dict_type`, `value_error`) albo zapisać jako ograniczenie                                                                                                                             |
| U16 | uwaga  | Poza E11, dla porządku. (a) `testy.md` §4 podaje cel „Pełne CI < 15 min”, a job testów trwa 11–20 min przy limicie 30 min. (b) Dependabot `npm_and_yarn … glob` kończy się `failure` po pushach na `main` (`35c1964`, `a11709b`, `d38df19`).                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                 | `testy.md` §4, tabela; przebiegi 47456658811, 47466333224, 47471424741                                                             | —                                                                                                                                                                                                                                     | Zgłoszenia `tech-debt`                                                                                                                                                                                                                   |

## 3. Mutacje

Zestaw własny: 58 mutacji (N01–N58). Każdą wprowadzałem w kopii, a po każdej przywracałem plik.

- **Cele:** wszystkie cele G11p bez `db` uruchamiane razem, z tymi samymi plikami co `Makefile`: `tests/backtest` (bez `-m db`), `test_api_backtests.py`, `test_api_security.py` i `test_bt_data.py`. Przy mutacjach w `data.py` dodatkowo `-m db test_bt_data_db.py` (Timescale w kontenerze).
- **Wykryta** = kod wyjścia 1 (test nie przeszedł). Kod 5 („brak testów”) nie wystąpił.
- **Kontrola na kodzie bez mutacji:** 187 passed, `db` 8 passed.
- **N35:** pierwsza wersja była niepoprawna składniowo (pusty `finally`, błąd zbierania testów). Nie liczę jej; powtórzyłem ją z `pass`.
- **Mutacje z pierwszego audytu:** jedyna przeżywająca, M22 (koniec + 1 h), jest teraz wykrywana (N36). Wykrywane są też M2 (N04), M5 (N08), M15 (N11), M16 (N32), M17 (N49), M18 (N31) i M26 (N30).

| ID  | Miejsce             | Mutacja                                                                 | Wynik                                                                                                                                                                 | Wykrył (pierwszy test)                                           |
| --- | ------------------- | ----------------------------------------------------------------------- | --------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ---------------------------------------------------------------- |
| N01 | `engine.py:251`     | SL tylko przy low < SL (dokładne dotknięcie bez wypełnienia)            | **przeżyła** (U1)                                                                                                                                                     | —                                                                |
| N02 | `engine.py:254`     | TP tylko przy high > TP                                                 | **przeżyła** (U1)                                                                                                                                                     | —                                                                |
| N03 | `engine.py:255`     | luka przez TP wypełniona po otwarciu (lepsza cena)                      | wykryta                                                                                                                                                               | `test_ema_cross_sl_tp_reference`                                 |
| N04 | `engine.py:252`     | luka przez SL po cenie SL (M2 audytu 1)                                 | wykryta                                                                                                                                                               | `test_gap_through_stop_fills_at_open`                            |
| N05 | `engine.py:229`     | ocena ujawniana dopiero po t (`<` zamiast `≤`)                          | wykryta                                                                                                                                                               | `test_stale_and_null_assessment_mean_no_position`                |
| N06 | `engine.py:229`     | ujawnianie ocen tylko po `known_at` (bez `as_of`)                       | **przeżyła** (U9; `g11p` i `db`); skutek: `LookAheadError` drugiej warstwy                                                                                            | —                                                                |
| N07 | `engine.py:259`     | wycena kapitału po otwarciu zamiast zamknięcia                          | wykryta                                                                                                                                                               | `test_buy_and_hold_by_hand`                                      |
| N08 | `engine.py:263`     | ostatni punkt krzywej bez kosztów zamknięcia (M5)                       | wykryta                                                                                                                                                               | `test_buy_and_hold_reference`                                    |
| N09 | `engine.py:320`     | krzywa od nominalnego `start` (powrót P1)                               | wykryta                                                                                                                                                               | `test_metrics_cover_period_with_data`                            |
| N10 | `engine.py:356`     | `data_end` = koniec nominalny                                           | wykryta                                                                                                                                                               | `test_data_ending_before_end_is_described`                       |
| N11 | `engine.py:314`     | oceny od `start` bez okna 2 h (M15)                                     | wykryta                                                                                                                                                               | `test_endpoint_reads_only_data_known_at_end`                     |
| N12 | `engine.py:317`     | kontrola „ocena zapisana po końcu” z luzem 1 h                          | wykryta                                                                                                                                                               | `test_trap_assessment_source_known_after_end`                    |
| N13 | `engine.py:272`     | ekspozycja `held / (n + 1)`                                             | wykryta                                                                                                                                                               | `test_run_metrics_match_equity_and_trades`                       |
| N14 | `engine.py:308`     | pierwsza świeca testu pominięta (`>` zamiast `≥`)                       | wykryta                                                                                                                                                               | `test_threshold_hysteresis_and_trades_by_hand`                   |
| N15 | `engine.py:235`     | prowizja wejścia `(1 − f)` zamiast `1/(1 + f)` (różnica ok. 1e-6)       | wykryta                                                                                                                                                               | `test_buy_and_hold_reference`                                    |
| N16 | `engine.py:352`     | `missing_bars` o 1 mniej                                                | wykryta                                                                                                                                                               | `test_gaps_counted`                                              |
| N17 | `context.py:121`    | kontekst bez kontroli bufora świec (druga warstwa)                      | wykryta                                                                                                                                                               | `test_context_rejects_future_in_buffer`                          |
| N18 | `context.py:129`    | kontekst bez kontroli bufora ocen (druga warstwa)                       | wykryta                                                                                                                                                               | `test_context_rejects_future_in_buffer`                          |
| N19 | `context.py:146`    | `candle()` zwraca świecę trwającą w t                                   | wykryta                                                                                                                                                               | `test_trap_future_candle`                                        |
| N20 | `context.py:192`    | `assessment(as_of < t)` widzi ocenę zapisaną po `as_of`                 | wykryta                                                                                                                                                               | `test_assessment_at_earlier_moment_scans_known_only`             |
| N21 | `context.py:166`    | `bars(as_of < t)` z niezamkniętą świecą                                 | wykryta                                                                                                                                                               | `test_bars_at_earlier_moment`                                    |
| N22 | `strategies.py:96`  | wyjście przy `f ≤ s` (równe EMA)                                        | **przeżyła** (U2d)                                                                                                                                                    | —                                                                |
| N23 | `strategies.py:114` | `p_up` null: bez zmiany i bez licznika                                  | wykryta                                                                                                                                                               | `test_stale_and_null_assessment_mean_no_position`                |
| N24 | `strategies.py:59`  | start EMA od ostatniej wartości zamiast od SMA                          | wykryta                                                                                                                                                               | `test_ema_strategy_uses_features_ema`                            |
| N25 | `strategies.py:73`  | rozgrzewka `10·fast` zamiast `10·slow`                                  | wykryta                                                                                                                                                               | `test_ema_cross_reference_random`                                |
| N26 | `metrics.py:98`     | Sortino: odchylenie w dół z n − 1                                       | wykryta                                                                                                                                                               | `test_known_series_by_hand`                                      |
| N27 | `metrics.py:130`    | czas obsunięcia bez okresu do końca testu                               | wykryta                                                                                                                                                               | `test_known_series_by_hand`                                      |
| N28 | `metrics.py:156`    | CAGR z liczby zwrotów zamiast z czasu (różnica tylko przy lukach)       | **przeżyła** (U10a)                                                                                                                                                   | —                                                                |
| N29 | `metrics.py:142`    | profit factor None przy samych stratach                                 | **przeżyła** (U10b)                                                                                                                                                   | —                                                                |
| N30 | `metrics.py:136`    | trafność: zysk ≥ 0 (M26)                                                | wykryta                                                                                                                                                               | `test_trades_by_hand`                                            |
| N31 | `data.py:50`        | SQL świec bez dolnej granicy `ts` (M18)                                 | wykryta (`db`)                                                                                                                                                        | `test_postgres_data_equals_memory`                               |
| N32 | `data.py:61`        | SQL ocen bez `created_at ≤ until` (M16)                                 | wykryta (`db`)                                                                                                                                                        | `test_postgres_data_equals_memory`                               |
| N33 | `data.py:172`       | czekanie na połączenie bez limitu (powrót P2)                           | wykryta                                                                                                                                                               | `test_waiting_for_connection_counts_to_deadline`                 |
| N34 | `data.py:191`       | bez skróconego `statement_timeout` (powrót P2)                          | wykryta                                                                                                                                                               | `test_deadline_shortens_statement_timeout_and_restores`          |
| N35 | `data.py:198`       | limit sesji nieprzywracany po skróceniu                                 | wykryta                                                                                                                                                               | `test_deadline_shortens_statement_timeout_and_restores`          |
| N36 | `backtests.py:235`  | koniec ≤ ostatnia pełna godzina + 1 h (M22 audytu 1)                    | wykryta                                                                                                                                                               | `test_invalid_requests_rejected`                                 |
| N37 | `backtests.py:96`   | krzywa dzienna bez pierwszego i ostatniego punktu                       | wykryta                                                                                                                                                               | `test_equity_curve_resolution[91-1d]`                            |
| N38 | `backtests.py:131`  | lista transakcji bez limitu (powrót P8)                                 | wykryta                                                                                                                                                               | `test_trade_list_capped`                                         |
| N39 | `backtests.py:156`  | brak uwagi, gdy dane kończą się przed `end`                             | wykryta                                                                                                                                                               | `test_data_ending_before_end_is_described`                       |
| N40 | `backtests.py:162`  | uwaga o rozgrzewce dopiero przy braku > 1 świecy                        | **przeżyła** (U2b)                                                                                                                                                    | —                                                                |
| N41 | `backtests.py:232`  | endpoint bez `until(deadline)`                                          | wykryta                                                                                                                                                               | `test_time_limit_includes_reading_data`                          |
| N42 | `limits.py:26`      | limit ciała pomija PUT                                                  | **przeżyła**, bez znaczenia: PUT nie istnieje (405 zamiast 413, ciało nieczytane)                                                                                     | —                                                                |
| N43 | `schemas.py:330`    | zakres 1096 dni + 1 h przyjmowany                                       | **przeżyła** (U2a)                                                                                                                                                    | —                                                                |
| N44 | `security.py:77`    | CORS: `Authorization` dozwolony                                         | wykryta                                                                                                                                                               | `test_cors_preflight_rejects_other_request_headers`              |
| N45 | `limits.py:31`      | `Content-Length` nieliczbowy przepuszczany                              | równoważna we wdrożeniu: uvicorn używa h11 (`httptools` nie jest zainstalowany), a h11 odrzuca taki nagłówek przed ASGI (`h11/_headers.py:177`, „bad Content-Length”) | —                                                                |
| N46 | `backtests.py:263`  | oceny czytane dla każdej strategii                                      | wykryta                                                                                                                                                               | `test_endpoint_reads_only_data_known_at_end`                     |
| N47 | `metrics.py:90`     | Sharpe bez ochrony przed zerowym odchyleniem                            | wykryta                                                                                                                                                               | `test_latest_by_as_of_with_reverse_order_and_tie` (0 transakcji) |
| N48 | `context.py:24`     | wiek oceny 3 h                                                          | wykryta                                                                                                                                                               | `test_threshold_hysteresis_and_trades_by_hand`                   |
| N49 | `data.py:60`        | SQL ocen bez `horizon = '1d'` (M17)                                     | wykryta (`db`)                                                                                                                                                        | `test_postgres_data_equals_memory`                               |
| N50 | `data.py:49`        | SQL świec bez waluty kwotowania                                         | **przeżyła** (U8; `g11p` i `db`)                                                                                                                                      | —                                                                |
| N51 | `data.py:178`       | brak kontroli upłyniętego limitu (`statement_timeout = 0` = bez limitu) | wykryta                                                                                                                                                               | `test_deadline_passed_no_query`                                  |
| N52 | `backtests.py:172`  | brak uwagi o decyzjach bez oceny                                        | wykryta                                                                                                                                                               | `test_assessment_strategy_counts_decisions_without_assessment`   |
| N53 | `limits.py:42`      | limit ciała bez `Content-Length` o 1 B luźniejszy                       | **przeżyła** (U2c)                                                                                                                                                    | —                                                                |
| N54 | `engine.py:233`     | kontrolna: warunek `k > first − 1` (zawsze prawdziwy)                   | równoważna (kontrola zestawu)                                                                                                                                         | —                                                                |
| N55 | `strategies.py:94`  | wejście bez stanu równości (`pf < ps`)                                  | wykryta                                                                                                                                                               | `test_cross_from_equal_emas_by_hand`                             |
| N56 | `schemas.py:328`    | zakres zerowy przyjmowany                                               | wykryta                                                                                                                                                               | `test_invalid_requests_rejected`                                 |
| N57 | `limits.py:31`      | `Content-Length` = 4096 odrzucany (`>=` zamiast `>`)                    | **przeżyła** (U2c)                                                                                                                                                    | —                                                                |
| N58 | `limits.py:31`      | `Content-Length` = 4097 przepuszczany                                   | równoważna: liczenie bajtów przy czytaniu (`limits.py:42`) i tak daje 413                                                                                             | —                                                                |

**Podsumowanie:** 58 mutacji, z czego 3 są równoważne (N45, N54, N58). Z pozostałych 55:

- **43 wykryte**, w tym 4 przez cel `db`.
- **12 przeżyło:** N01, N02, N06, N22, N28, N29, N40, N42, N43, N50, N53 i N57.
  - N42 nie ma znaczenia praktycznego.
  - Pozostałe 11 to luki testów opisane w U1, U2, U8, U9 i U10.
  - 7 z nich to granice równości albo „pierwsza wartość za granicą”: N01, N02, N22, N40, N43, N53 i N57.

Wynik potwierdza lekcje E7–E9: ani zestawy mutacji budującego (36/37, 36/36, 15/16), ani zestaw pierwszego audytora (27/28) nie dowodziły pokrycia granic.

## 4. Sprawdzone i bez zastrzeżeń (z dowodem)

### A. Proces

- **PR-y #186, #188, #189, #190 i #191:**
  - każdy ma etykietę `E11`, nie był szkicem i został scalony squashem;
  - baza każdego PR = `main` w chwili scalenia (`fbd54d4`, `35c1964`, `66ad0e9`, `a11709b`, `d38df19`);
  - historia `main` jest liniowa;
  - w osi czasu PR-ów nie ma zdarzeń `head_ref_force_pushed`.
- **CI przed scaleniem:** `ci-ok`, `gate-guard` i CodeQL (Analyze: actions, python, javascript-typescript) były zielone przed `merged_at` każdego PR:

  | PR   | `ci-ok` zielone | Scalony  |
  | ---- | --------------- | -------- |
  | #186 | 00:44:30        | 00:45:05 |
  | #188 | 01:42:34        | 01:43:17 |
  | #189 | 02:09:48        | 02:14:27 |
  | #190 | 03:06:19        | 03:06:51 |
  | #191 | 04:01:29        | 04:01:54 |

  Czerwone były tylko oczekiwane joby `gate-next`: G11p przed raportem i G12p.
- **`main` po scaleniu:**

  | Po   | `ci.yml`                                                                    | `deploy-staging`              |
  | ---- | --------------------------------------------------------------------------- | ----------------------------- |
  | #186 | 47456630434 ✅                                                              | 47456631121 ✅                |
  | #188 | 47463156860 ✅                                                              | 47463156926 ✅                |
  | #189 | 47466318795 anulowany (limit 20 min)                                        | 47466318855 odmówił wdrożenia |
  | #190 | 47471410939 ✅ (próba 2; próba 1 padła w G6p na awarii Dockera na runnerze) | 47471410975 ✅ (próba 2)      |
  | #191 | 47476433205 ✅                                                              | 47476433225 ✅                |
  | #192 | 47506783211 ✅                                                              | 47506783180 ✅                |

  Zgodne z opisem w `G11p.md`.
- **Sekrety:** `gitleaks git --log-opts=fbd54d4..2902b1a`: 6 commitów, „no leaks found”.
- **Zależności i akcje:**
  - E11 nie dodał żadnej zależności: `pyproject.toml`, `uv.lock` i pliki npm są bez zmian w `fbd54d4..d27c65b`;
  - akcje GitHub są bez zmian;
  - w `ci.yml` zmieniły się tylko `timeout-minutes` i macierz bramek.
- **Decyzje:**
  - D1–D14 mają nagłówek „decyzje asystenta, zgoda ogólna właściciela 04.12.2026”, uzasadnienia i źródła (np. D2 z linkami do cenników Bybit i OKX);
  - odstępstwo D7 jest jawne, choć z błędnym uzasadnieniem (U5).

### B. Zakres

- **Punkty 1–5 „Zakresu w ścieżce pracy” są zrobione:**
  - silnik: `engine.py:177–275`;
  - 3 strategie i walidowany JSON: `config.py`, `strategies.py`;
  - koszty: prowizja taker i poślizg;
  - metryki: wszystkie z punktu 4, z porównaniem z kup-i-trzymaj;
  - endpoint synchroniczny z krzywą, obsunięciem i transakcjami.
- **Nic z „Dokończenia w ścieżce produktu” nie weszło.** `grep` w module i routerze: brak walk-forward, DSR, PBO, vectorbt, arq, CSV i fundingu. OpenAPI ma tylko `/v1/backtests`.
- **Uzupełnienia właściciela z 04.12.2026 są zrobione:**
  - CORS dla POST: `api.md` API-D8, `stride.md` wiersz I, testy, mutacja N44;
  - ochrona przed zalaniem: `stride.md` wiersz D, limity w aplikacji;
  - konwencje metryk w `metody.md` §7: 8760 okresów, stopa 0, Sortino, zmienność (n − 1), PF i trafność po kosztach;
  - EMA = `features.api.ema_values` (test równości), z zastrzeżeniem U6;
  - `MarketView(as_of)` bez `known_at`, z ograniczeniem `ingested_at` opisanym w D8 i w `metody.md`.

### C. Kryteria G11p i niezależność wzorców

- **Wzorzec strategii referencyjnych** (`bt_helpers.reference_run`) nie używa kodu `backtest`:
  - z `features.api` importuje tylko `RefBar` i `InMemoryRefSource`;
  - EMA bierze z TA-Lib, kwoty liczy w `Fraction`;
  - dane dają wiele wyjść każdego rodzaju (≥ 10 SL, TP i sygnałów);
  - mutacje N03, N15 i N25 są wykrywane.
- **Wzorce metryk są niezależne:** rachunek ręczny, `Fraction`, `statistics` i numpy. Rachunek ręczny sprawdziłem: σ = 0,0957427, Sharpe 24,4392, Sortino 46,7974, obsunięcie −10% przez 3 h.
- **Pułapki:** 5 dróg, po 200 losowych chwil na każdą, plus źródła z przyszłymi danymi.
- **Wydajność:** pomiar lokalny i czas z CI są w sekcji 1. Test mierzy pełną ścieżkę w pamięci: dane → `MarketView` → silnik → metryki z kup-i-trzymaj. Nie obejmuje bazy i HTTP; tę część pokazuje pomiar na staging.
- **Cele bramki uruchomione w kopii:**

  | Cel         | Wynik                   |
  | ----------- | ----------------------- |
  | reference   | 7 passed                |
  | metrics     | 6 passed                |
  | lookahead   | 15 passed               |
  | stops       | 2 passed                |
  | signal      | 29 passed               |
  | performance | 4 passed                |
  | api         | 124 passed              |
  | db          | 8 passed                |
  | coverage    | 97,77% (wymagane ≥ 95%) |

- **Kontrakt API:**
  - `export_openapi.py --check`: „zgodny z aplikacją”;
  - Spectral: bez ostrzeżeń;
  - `openapi-typescript --check` i `tsc --noEmit`: bez błędów;
  - Schemathesis na `runBacktest` (do 1000 przykładów, wszystkie sprawdzenia, w tym brak 5xx): passed.

### D. Poprawność silnika

- **Przypadki brzegowe** z punktu D (każdy ma test albo moje przeliczenie):
  - decyzja na zamknięciu, wypełnienie na otwarciu następnej świecy;
  - rozgrzewka EMA z historii przed `start`, z widoku `as_of = end`;
  - luki w środku i na końcu, początek danych po `start`;
  - pierwsza i ostatnia świeca, zamknięcie `end_of_test` z kosztami;
  - koszty przy każdym wypełnieniu, także SL i TP;
  - ekspozycja;
  - `float` wobec `Decimal`: różnica 2,1e-14;
  - strategia oceny E9: `as_of ≤ t`, `created_at ≤ t`, wiek ≤ 2 h włącznie, liczba decyzji bez oceny. Zgodne w 450 przebiegach i w `test_bt_assessment.py`.
- **0 transakcji** (staging, strategia oceny, 120 dni i 3 lata):
  - `total_return` 0, `cagr` 0,0, `volatility` 0,0, `max_drawdown` 0 przez 0 h;
  - `sharpe`, `sortino`, `win_rate` i `profit_factor` = null, zgodnie z opisem w `metrics.py` i schemacie;
  - Sharpe przy zerowym odchyleniu jest chroniony (N47 wykryta).
- **Ceny ≤ 0:** DQ odrzuca je przy zapisie (`marketdata/_impl/dq.py:101`, `ingest.py:205`), więc dzielenie przez zero w silniku jest wykluczone przez dane.

### E. API

- **Limity (staging):**
  - ciało 4,3 kB: 413 `application/problem+json`, także bez `Content-Length` (chunked);
  - zakres 1096 dni + 23 h: 422 „zakres testu najwyżej 1096 dni”;
  - `start` 00:30: 422;
  - koniec po ostatniej pełnej godzinie: 422 z godziną granicy;
  - 3 równoległe backtesty 1096 dni: 2 × 200 (1,43 s i 2,13 s) i 1 × 503 z `Retry-After: 10` oraz treścią „Trwają już 2 backtesty…”.
- **Dostęp do bazy i błędy:**
  - konto tylko do odczytu z `statement_timeout` 5 s: `ensure-api-role.sh:46–47`, opcje połączenia `data.py:236–242`, test `db`;
  - brak zapisu: tylko SELECT;
  - POST pomija cache (`cache.py:194`: tylko GET);
  - 500 i 503 w formacie RFC 9457, bez treści wyjątku (`security.py:62–68`, `errors.py:71–74`).
- **CORS (staging):**
  - zapytanie wstępne z `https://evil.example`, `https://app.goatcash.app.evil.example` i `null`: 400, bez `access-control-allow-origin`;
  - zapytanie wstępne z `https://app.goatcash.app`: 200;
  - `Authorization` i `PUT` z aplikacji: 400;
  - proste zapytania z obcego origin (`text/plain`, formularz): 422, bez obliczenia;
  - JSON z obcego origin bez zapytania wstępnego (np. `curl`): 200, ale bez nagłówka `access-control-allow-origin`, więc przeglądarka nie odda wyniku stronie;
  - nagłówki bezpieczeństwa (HSTS, CSP) są w odpowiedziach.
- **Uwagi i `disclaimer`:** uwagi w 12 odpowiedziach ze staging przechodzą `fusion.api.problems`; `disclaimer` jest w każdej.

### H. Staging (tylko odczyt)

- **Świece:** 3400 świec BTC i APT (17 stron po 200, od 2026-07-16T19:00Z), 0 luk.
- **Niezależne przeliczenie, 120 dni (2026-08-07 – 2026-12-05):**

  | Para | Strategia         | Transakcje | Kapitał końcowy | Różnica |
  | ---- | ----------------- | ---------- | --------------- | ------- |
  | BTC  | kup i trzymaj     | 1          | 7051,108027     | 2e-16   |
  | BTC  | EMA 12/26         | 55         | 7848,568887     | 1e-14   |
  | BTC  | EMA z SL/TP 3%/6% | 55         | 6974,364263     | 1e-14   |
  | APT  | kup i trzymaj     | 1          | 5319,774490     | 2e-16   |
  | APT  | EMA 12/26         | 43         | 7000,603769     | 9e-15   |
  | APT  | EMA z SL/TP 3%/6% | 43         | 7269,563368     | 9e-15   |

  Metryki przeliczyłem niezależnie z mojej krzywej godzinowej: zwrot, CAGR, zmienność, Sharpe, Sortino, maks. obsunięcie, trafność, PF, czas obsunięcia i ekspozycja. Różnica ≤ 5,4e-14, czas obsunięcia identyczny. Kup-i-trzymaj = benchmark.
- **Strategia oceny E9:** 2858 z 2880 decyzji bez oceny z kierunkiem (oceny są od 03.12.2026, D5). W 22 decyzjach z oceną `p_up` nie osiągnęło progu 0,55, więc 0 transakcji.
- **Czasy całego wywołania HTTP:**
  - 120 dni: 0,32–0,70 s;
  - 1096 dni, pojedynczo: 1,18–1,97 s (odpowiedzi 168–326 kB);
  - APT od 2022-12-01, EMA 2/3 z SL/TP 0,1%: 1,55 s, 3268 transakcji, lista 2000, 772 kB. Widać uwagi P1, P4 i P8, a rozmiar zgadza się z `api.md` (ok. 0,75 MB).
- **`/v1/health` w trakcie backtestu 3 lat:** 0,21–0,50 s, bez zauważalnego wpływu (pojedynczy pomiar, nie test obciążenia).
- **Po pełnej godzinie (13:00 UTC):**
  - 5 backtestów BTC 1096 dni (EMA z SL/TP) o 13:00:12, 13:01, 13:02, 13:03:30 i 13:06: wszystkie 200 w 1,72–1,97 s, po 453 transakcje;
  - `/v1/market/overview` w tych samych chwilach: 0,48–0,88 s;
  - po pełnej godzinie nie ma spowolnienia (lekcja E9);
  - zapytanie o 13:00:12 z `end` = 13:00 dostało 26 303 świece, bo świecy 12:00–13:00 jeszcze nie było w bazie. Wynik ma uwagę o okresie z danymi do 12:00 i „brakuje 1 świecy 1 h (luki w danych)” (U13).

### I, J. Dokumentacja i `main`

- **Statusy:**
  - tabela „Kolejność prac” i karta E11: ✅ z odsyłaczem do dowodu;
  - `testy.md` 3a: „Zaliczona”;
  - `metody.md` §7 i `praca/README.md` (rozdziały 8 i 11): ✅;
  - README i README.pl: E0–E11, następny E12b;
  - `start-nowej-rozmowy.md:128`: API z sesji osiągalne;
  - lekcje E11: 11 pozycji.
- **Liczby w dokumentach** są zgodne z moimi pomiarami albo z logiem CI. Wyjątki to U3 i U4.
  - `G11p.md`: „1522 testy w 19 min 23 s” (log), „26 304 świece, 0 luk”, „453 transakcje”, „168–327 kB” (u mnie 168–326 kB);
  - `metody.md`: „0,2–0,3 s”;
  - `api.md` API-D9: „ok. 0,75 MB”.
- **Zdrowie `main` (`2902b1a`):**
  - `ci.yml` 47506783211: 29 jobów success, czerwony tylko G12p na obu systemach (oczekiwane);
  - `deploy-staging` 47506783180: success;
  - job „3 testy”: 11 min 17 s przy limicie 30 min; dwa poprzednie po #190: 15 min 18 s i 14 min 57 s.

### G. Lekcje

| Lekcja                                                                                                                                                                               | Przestrzega?                      | Dowód                                                                                             |
| ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ | --------------------------------- | ------------------------------------------------------------------------------------------------- |
| E7: każda warstwa ochrony przed przyszłością ma test z wyłączoną drugą warstwą                                                                                                       | częściowo                         | Warstwa kontekstu: tak (N17, N18 wykryte). Warstwa silnika dla ocen przedatowanych: nie (N06, U9) |
| E7: uprawnienia sprawdzane na Timescale z danymi                                                                                                                                     | tak                               | `test_bt_data_db.py` na `timescaledb-ha:pg17`, 21 fragmentów                                      |
| E7: pozostałe (`coalesce`, `has_*_privilege`, `pg_temp`, `SET ROLE`, `_timescaledb%`, healthcheck, `gate-guard` przy repo prywatnym, znaki współczynników, dziedziczenie hypertable) | nie dotyczy                       | E11 nie zmienia skryptów kont, asercji, workera ani modeli                                        |
| E7: twierdzenia o systemie z kodu, konfiguracji i logów                                                                                                                              | nie                               | U3, U5                                                                                            |
| E7, E8, E9: niezależny zestaw mutacji                                                                                                                                                | tak, ale niewystarczający         | Audyt 1 miał 28 mutacji; tu 11 istotnych przeżywa                                                 |
| E8: komenda dla właściciela testowana w stanie jego repo                                                                                                                             | nie dotyczy                       | Brak komend dla właściciela                                                                       |
| E8: czas mierzony na wolnej maszynie                                                                                                                                                 | tak                               | CI w osobnym jobie; mój pomiar lokalny bez innych zadań                                           |
| E8: skrypty GNU/BSD, gitleaks, zizmor, `manifest_sha256`, ECE, `pipefail`, `startup_failure`, heredoc, `compose` i stdin                                                             | nie dotyczy                       | —                                                                                                 |
| E8: kod 5 nie liczy się jako wykrycie                                                                                                                                                | tak                               | Kod 5 nie wystąpił (`G11p.md` i ten audyt)                                                        |
| E8: atrapa zapisująca, na czym działała warstwa                                                                                                                                      | tak                               | `Recorder` w `test_api_backtests.py:258–299`                                                      |
| E8, E9: dane testowe dają różnicę przy mutacji                                                                                                                                       | częściowo                         | Braki: U1, U2, U8, U10                                                                            |
| E8: przy „jak w X” sprawdzić kod X                                                                                                                                                   | częściowo                         | U6                                                                                                |
| E8: `curl`, nie `urllib`                                                                                                                                                             | tak                               | Sprawdzenia staging tylko przez `curl`                                                            |
| E9: precyzja `Decimal` ustawiana tylko lokalnie                                                                                                                                      | tak                               | Testy używają `Fraction`, bez `getcontext`                                                        |
| E9: wartości referencyjne jako liczby bezwzględne                                                                                                                                    | tak                               | `test_known_series_by_hand`, `test_buy_and_hold_by_hand`                                          |
| E9: bez przepisywania historii                                                                                                                                                       | tak                               | Brak force-push, liniowa historia `main`                                                          |
| E9: przed pushem lokalnie wszystko, co sprawdza CI                                                                                                                                   | NIESPRAWDZONE                     | Opisy PR to deklarują, repo tego nie dowodzi                                                      |
| E9: wzorzec liczony z wejścia, nie z wyniku                                                                                                                                          | tak                               | `reference_run`                                                                                   |
| E9: jedna funkcja i test zgodności dróg                                                                                                                                              | tak                               | `ASSESSMENT_MAX_AGE_MS`; EMA z zastrzeżeniem U6                                                   |
| E9: ścisłe pola szablonów, NFC w kontroli języka                                                                                                                                     | tak                               | Uwagi przechodzą `problems`                                                                       |
| E9: „najnowszy” z ≥ 2 rekordami w odwrotnej kolejności i reguła wieku                                                                                                                | tak                               | `test_latest_by_as_of_with_reverse_order_and_tie`                                                 |
| E9: decyzja właściciela odróżniona od decyzji asystenta                                                                                                                              | tak                               | „Uwaga właściciela” w D4 i D10: NIESPRAWDZONE                                                     |
| E9: plan zapytania na wielu fragmentach                                                                                                                                              | tak, z uwagą                      | U11                                                                                               |
| E9: każdy czytnik ma `statement_timeout`, 503 bez ponawiania                                                                                                                         | tak                               | `test_query_canceled_not_retried`                                                                 |
| E9: pomiar po pełnej godzinie                                                                                                                                                        | nie przez budującego              | Pomiar w tym audycie (sekcja H)                                                                   |
| E9: pozostałe (Hypothesis i logit, konta, ruff, `rev-parse`, log raportu, pusta fuzja, Grafana)                                                                                      | nie dotyczy                       | —                                                                                                 |
| E11: schemat i walidacja z jednego źródła                                                                                                                                            | tak                               | Schemathesis passed                                                                               |
| E11: kontrola konfiguracji w funkcji endpointu                                                                                                                                       | tak                               | `backtests.py:68–74`                                                                              |
| E11: kontrola języka uwag                                                                                                                                                            | tak                               | `test_notes_are_descriptive`                                                                      |
| E11: wynik oczekiwany wyprowadzony krok po kroku                                                                                                                                     | tak                               | 3 rachunki z testów sprawdzone                                                                    |
| E11: każdy warunek `WHERE` ma wiersz, który odrzuca                                                                                                                                  | częściowo                         | U8                                                                                                |
| E11: kolejny PR od aktualnego `main`                                                                                                                                                 | tak                               | Bazy PR-ów (sekcja A)                                                                             |
| E11: awaria infrastruktury opisana w raporcie                                                                                                                                        | tak                               | `G11p.md`                                                                                         |
| E11: przypadki brzegowe danych sprawdzane na liczbach wyniku                                                                                                                         | tak                               | N09 wykryta                                                                                       |
| E11: limit czasu obejmuje każdy etap                                                                                                                                                 | tak                               | N33, N34, N41, N51 wykryte                                                                        |
| E11: każda granica z obu stron                                                                                                                                                       | **nie w pełni**                   | U1, U2 (7 mutacji)                                                                                |
| E11: czasy jobów wobec `timeout-minutes`                                                                                                                                             | tak dla limitu, nie dla przyczyny | U3                                                                                                |

## 5. Czego nie sprawdzono i dlaczego

- **`CI=true make gate G=11p`, `make gate G=1`, `make audit` i `pre-commit` w kopii.** `make` uruchamia `uv run`, które tworzyłoby nowe środowisko w kopii. Zamiast tego uruchomiłem bezpośrednio wszystkie cele G11p z argumentami z `Makefile`, `export_openapi.py --check`, Spectral, `openapi-typescript --check`, `tsc` i gitleaks. W CI te cele są zielone.
- **Pełne `pytest` lokalnie.** Nie uruchamiałem. W CI na `main` (47506783211): 1522 passed. Z testów `db` uruchomiłem `backtest-db-test` i `test_api_db.py -k backtest`.
- **Job bramki na macOS.** Działa tylko w CI; zielony w 47506783211 i 47471410939.
- **Plan zapytania o świece na staging** (ok. 157 fragmentów) i wybór planu ogólnego w procesie api. Nie mam dostępu do bazy staging; mierzyłem tylko lokalnie (U11).
- **Wpływ dwóch równoległych backtestów na inne endpointy (GIL).** Zmierzyłem tylko jeden backtest i `/v1/health`. Pełny pomiar byłby testem obciążenia.
- **„Uwaga właściciela 04.12.2026” w D4 i D10 oraz zgody właściciela.** Pochodzą z rozmowy poza repo, nie da się ich sprawdzić.
- **Strategia oceny E9 z transakcjami na prawdziwych ocenach.** Na staging są tylko oceny od 03.12.2026 (22 decyzje z oceną, żadna z `p_up` ≥ 0,55), więc 0 transakcji. Historycznych ocen nie da się pobrać przez API. Zgodność sprawdziłem na danych syntetycznych i w testach.
- **Reguła limitu w Cloudflare (D13).** Nie istnieje z decyzji D13, a konsola należy do właściciela.
