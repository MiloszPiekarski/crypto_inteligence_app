# Recenzja niezależna: S9 carry (gałąź `claude/E19-S9-carry` wobec `origin/claude/E19-S8`)

Data: 15.12.2026. Recenzent: osobny agent, tylko odczyt. Commity 8e363de..99c3e75.

## Werdykt

**Nie scalać w obecnym stanie.** Trzy blokery (B1–B3), z czego B1 jest merytoryczny:
wdrożony model carry **nigdy nie da sygnału** (maks. skalibrowana pewność 3,7%), a strona
i status typu twierdzą, że carry „ma przewagę i czeka na moment ≥ 60%”. B2 i B3 to czerwone
testy na bazie, które CI złapie (skrypt konta api przerywa się, test limitu połączeń workera
pada).

## Blokery

### B1. Model produkcyjny carry nie może osiągnąć 60%: typ jest martwy, a strona to ukrywa (CONFIRMED)

- Miejsce: `services/platform/src/goatcash/signals/config/carry/model/calibration.json`
  (`y` max = 0,0368); `signals/__main__.py` polecenie `carry` (brak sprawdzenia, czy model
  da w ogóle sygnał); `carry_job.py:42, 166-169`; teksty `apps/web/app/sygnaly/page.tsx:146-148`,
  `apps/web/app/page.tsx:225`, `http_api/signals.py` `CARRY_NOTE`.
- Dowód: `load_carry()` + `model.predict` na 200 000 losowych wektorach cech: surowy wynik do
  0,996, a pewność po kalibracji maksymalnie **0,0368** (`cal_y.max()`; `np.interp` obcina do
  ostatniego węzła). Górny blok kalibracji obejmuje surowe 0,093–0,835 i ma dolną granicę
  Wilsona 3,7%.
- Scenariusz: worker co 8 h liczy pewności dla 20 par; `p[i] >= 0.60` nie zajdzie nigdy, więc
  nie powstanie żaden sygnał. API raportuje typ jako `testowy` (strażnik z samego
  walk-forward: 54 sygnały, 85% trafności), a /sygnaly pisze „carry ma przewagę w teście
  i czeka na moment z pewnością co najmniej 60%”, a strona główna „Carry ma przewagę w teście”.
  Ten moment nie nadejdzie. Liczba nie jest fałszywa, ale obietnica już tak; cały krok S9 nie
  działa na żywo.
- Co to mówi o przewadze: walk-forward (modele z foldów) dawał ≥ 0,6, a model z całych danych,
  kalibrowany na ostatnich 20% czasu (mniej więcej 2026), w najwyżej ocenianym bloku ma prawie
  same straty. To mocna wskazówka, że w ostatnich miesiącach przewagi carry nie było (inny
  reżim fundingu), a wynik 54 / 85% pochodzi głównie ze starszych okresów. Strażnik nie ma
  kryterium świeżości.
- Poprawka: (1) w `carry` policzyć i zapisać w `carry.json`, jaki ułamek wierszy kalibracji
  i ostatnich N miesięcy ma `p ≥ 0,60` oraz `max(cal_y)`; gdy `max(cal_y) < MIN_CONFIDENCE`,
  status `wyłączony` z jawnym powodem (np. `model_bez_pewnosci`), a `load_carry` niech to
  sprawdza; (2) w raporcie podać wynik walk-forward według lat / ostatnich foldów (ile
  sygnałów i jaka trafność w 2026); (3) teksty strony mają brać status i powód z API, a nie
  zakładać, że sygnał „czeka”; (4) test, który na wdrożonym artefakcie sprawdza
  `max(cal_y) >= 0.6` albo status `wyłączony`.

### B2. `ensure-api-role.sh` przerywa się: brak `carry_signals` na liście dozwolonych w pg_shdepend (CONFIRMED)

- Miejsce: `infra/compose/staging/ensure-api-role.sh`, kontrola pg_shdepend (ok. wierszy
  165-177): lista `d.objid IN (... 'public.signals'::regclass)` nie zawiera
  `'public.carry_signals'::regclass`, choć GRANT (wiersz 57) i tablica `market` (wiersz 68)
  już tak.
- Dowód: `uv run pytest --no-cov -m "db or migration" tests/api/test_api_role_script.py`:
  54 błędy, `ERROR: goatcash_api: nadmiarowe uprawnienia (własność, funkcja, baza albo parametr)`.
- Scenariusz: `deploy-staging` uruchamia skrypt; `psql -1` cofa całą transakcję, więc konto api
  nie dostaje SELECT na `carry_signals`, a wdrożenie pada (albo, jeśli błąd nie zatrzyma
  wdrożenia, api dostaje „permission denied” na /v1/signals).
- Poprawka: dopisać `'public.carry_signals'::regclass` do listy i poprawić komentarz („SELECT
  na 11 tabelach”).

### B3. Test limitu połączeń workera pada (13 ≠ 15); `WORKER_DB_CONNECTIONS = 15` bez dowodu (CONFIRMED)

- Miejsce: `agents/__main__.py:97` (`WORKER_DB_CONNECTIONS = 15`),
  `tests/agents/test_agent_assessment_db.py:695-706` (nie otwiera leniwych połączeń carry).
- Dowód: `pytest -m "db or migration" tests/agents/test_agent_assessment_db.py -k
  within_role_connection_limit` daje FAILED na wierszu 706 (`_worker_role_connections == n`).
- Poprawka: w teście otworzyć `w.carry.store.open()` i
  `w.carry.data.series("funding", ["BTC"], 0, 1)` (dwa leniwe połączenia). Liczba 15 jest
  poprawna (PostgresCarryStore i PostgresCarryData, oba leniwe); 15 + 3 raporty = 18 < 20,
  przy włączonym typie barier 19 < 20 (ciasno). Poprawić też komentarz
  `ensure-writer-role.sh:57-59` („trzyma 13”).

## Ostrzeżenia

### W1. Otwarty carry wygląda jak polecenie „kup teraz” przez całe 7 dni (CONFIRMED)

- Miejsce: `http_api/signals.py` (`cstore.open()` w `/signals` i `/assets/{id}/signal`),
  `apps/web/lib/sygnaly.ts` `krokiCarry`, `components/PlanTransakcji.tsx:126-142`,
  `app/page.tsx:228-238`, `alerts/_impl/notify.py` `enqueue_carry` (powiadomienie „open” ważne
  do `close_by`).
- Scenariusz: sygnał z 00:00 w poniedziałek; użytkownik wchodzi w czwartek i widzi „Na Bybit kup
  BTC… sprzedaj kontrakt… zamknij w poniedziałek”. Wchodzi z opóźnieniem: płaci pełne 0,24%,
  zbiera funding z 3 zamiast 7 dni, przy innej premii. Pewność 60%+ dotyczy wejścia w chwili
  decyzji (etykieta: premia przy `as_of`). Powiadomienie, które zawiodło i jest ponawiane, może
  przyjść kilka dni później z tym samym „KUP”. Sygnały barier mają `live()` (okno wejścia),
  carry nie ma.
- Poprawka: pole `enter_until` (np. `as_of + 1 h`, czyli założenie badania: „wypełnienie
  w ciągu godziny”); po nim karta „w trakcie: nie otwieraj teraz; jeśli masz pozycję, zamknij
  …”; wygaśnięcie powiadomienia `open` w `enter_until`.

### W2. „Zamknij obie nogi {close_by}” nie mówi, że trzeba trzymać do rozliczenia fundingu (CONFIRMED w kodzie)

- Miejsce: `carry.py:177` i `:211` (funding w (wejście, wyjście], razem z rozliczeniem
  dokładnie w `close_by`), `lib/sygnaly.ts` `krokiCarry` (krok 4), `notify.py` `carry_message`.
- Scenariusz: użytkownik zamyka o 23:59 przed `close_by` = 00:00 i traci jedną płatność fundingu
  (8 h). Przy średnim wyniku +0,13% na transakcję to znacząca część zysku, a w okresach
  wysokiego fundingu (właśnie wtedy model daje sygnał) nawet więcej.
- Poprawka: „Zamknij obie nogi **po** {close_by} (po rozliczeniu fundingu), najlepiej w ciągu
  godziny”.

### W3. Przewaga może pochodzić z szumu premii w chwili decyzji, czego nie da się wykonać (PLAUSIBLE)

- Miejsce: `carry.py:172-178` (etykieta: `p_in` = premia świecy zamkniętej w `as_of`), cecha
  `prem` = ta sama liczba.
- Scenariusz: premia indeksowa Bybit (ceny impact kontraktu wobec indeksu wielu giełd spot,
  a nie wypełnienia na Bybit spot i kontrakcie) ma krótkie skoki. Model wybiera chwile
  wysokiej `prem`, a etykieta liczy pełny powrót `p_in − p_out`. Prawdziwe wejście następuje
  minuty albo godzinę później, zleceniami z limitem, kiedy skoku już nie ma. Przy średnim
  wyniku 0,13% kilka punktów bazowych szumu wystarczy, żeby przewaga była pozorna. AUC 0,97
  przy bazie 6,7% częściowo bierze się stąd, że `prem` wchodzi wprost do etykiety.
- Poprawka (bezpłatna, przed traktowaniem typu jako przewagi): wariant walk-forward z wejściem
  opóźnionym o 1 h (`p_in` ze świecy zamkniętej w `t + 1 h`, funding w (t+1h, exit+1h]) oraz
  z basis liczonym z cen Bybit kontrakt / spot; wynik uczciwie w raporcie S8/S9.

### W4. Wyniki carry na żywo nie są nigdzie pokazane na stronie (CONFIRMED)

- Miejsce: `apps/web/app/sygnaly/page.tsx` (dziennik renderuje tylko sygnały barier;
  `SignalHistory.carry` i `CarryTypeInfo.live_*` nie są używane: `grep` w `apps/web`).
  `carryTypSlowami` pokazuje tylko walk-forward.
- Scenariusz: po kilku stratnych carry na żywo strona dalej pokazuje „85% trafności” z testu;
  zmiana widoczna jest dopiero w statusie, po 30 rozliczonych. Zasada „każdy sygnał zapisany
  przed faktem i rozliczony” nie jest widoczna dla carry.
- Poprawka: wiersze carry w dzienniku i linia „na żywo” z regułą małej próby (jak
  `naZywoTypu`).

### W5. Brak instrukcji na wypadek wypełnienia tylko jednej nogi (PLAUSIBLE)

- Miejsce: `krokiCarry`, `carry_message`.
- Scenariusz: zlecenia z limitem; spot się wypełnia, kontrakt nie (cena uciekła). Początkujący
  zostaje z gołą pozycją spot (pełne ryzyko ceny), a instrukcja mówi tylko „ruch ceny się
  znosi”.
- Poprawka: krok „Jeśli w ciągu godziny wypełni się tylko jedna noga, anuluj drugą i zamknij
  pierwszą; nie zostawiaj jednej nogi”.

### W6. Świeżość danych w chwili decyzji: cichy brak decyzji i nieświeży funding (PLAUSIBLE)

- Miejsce: `carry_job.py:149-170`, `agents/__main__.py` (krok o :05),
  `marketdata/_impl/runtime.py` (ingest o :02: najpierw świece, potem derywaty 20 par × 2
  giełdy × 3 tabele).
- Scenariusz: (a) premia za godzinę `t−1h` nie jest jeszcze w bazie o :05, więc
  `_premium_features` daje NaN, para jest pominięta, `run` kończy się sukcesem i nie ma ponowienia:
  decyzja przepada na 8 h; (b) funding z `t` jeszcze niezapisany, więc `fr_last`, `fr_1d` i `fr_7d`
  pochodzą z poprzedniego rozliczenia bez żadnej kontroli (premia i ceny mają kontrolę
  `ts == t−1h`, funding nie). To rozjazd trening / produkcja (w treningu funding z `t` jest
  zawsze).
- Poprawka: w godzinie decyzji sprawdzić świeżość (premia `t−1h`, funding z ostatniego
  oczekiwanego rozliczenia); przy braku u większości par rzucić wyjątek (ponowienie
  `SignalSchedule` za 5 min) i logować liczbę pominiętych par.

### W7. Awaria carry psuje resztę workera i API (PLAUSIBLE)

- Miejsce: `agents/__main__.py:309-312` (carry w tym samym `try` co sygnały i powiadomienia),
  `carry_job()` przy starcie (`load_carry()` bez obsługi błędu), `http_api/signals.py`
  `carry_state` (`load_carry()` przy żądaniu).
- Scenariusz: błąd bazy albo danych w carry oznacza 3 próby w godzinie, a potem pominięte
  powiadomienia sygnałów barier. Zmieniony lub uszkodzony artefakt carry wywraca start całego
  workera (cechy, agenci, narracje) i daje 500 na /v1/signals, /v1/signals/history oraz
  /v1/assets/{id}/signal. `signal_job` w takim przypadku łagodnie wyłącza typ, `carry_job` nie.
- Poprawka: osobny `try` dla carry; przy błędzie `load_carry` `carry=None` z logiem; w API
  `carry_type=None`, gdy konfiguracja się nie wczyta.

## Drobiazgi

- **D1 (CONFIRMED)** `net` carry to zwykły zwrot (funding + różnica premii − koszt), a:
  `schemas.py` `CarrySignal.net` opisuje „zwrot log”, web `carryTypSlowami` używa `wynikProcent`
  (e^x − 1), `notify.py` `_proc(math.exp(c.net) - 1)`. Liczbowo pomijalne (0,13384% →
  0,13393%), ale definicja jest błędna. Opis do poprawy, bez `exp`.
- **D2** Wynik „na nominał jednej nogi”: kapitał to ok. 2× nominał (spot + depozyt kontraktu
  przy 1×), więc wynik na kapitał to mniej więcej połowa (raport S8 to mówi, strona nie).
  „Za tę samą kwotę” lepiej zastąpić „tę samą ilość {asset}”, bo zabezpieczenie jest ilościowe.
- **D3** „Zarabiasz funding, który płacą kupujący kontrakt”: przy ujemnym fundingu płaci krótka
  noga. Dodać „gdy funding jest dodatni (zwykle); przy ujemnym płacisz ty”.
- **D4** `app/page.tsx:225`: „Carry ma przewagę w teście” pokazuje się, gdy `enabled_types > 0`
  i brak carry. Gdy kiedyś włączy się typ barier, a carry będzie wyłączony, tekst skłamie.
  Warunek powinien sprawdzać `carry_type.status`.
- **D5** `expected_net` to ta sama stała dla każdego sygnału (średnia walk-forward na progu
  0,6), opisana jako „oczekiwany wynik”. Lepiej „średni wynik sygnałów w teście”. Strona go
  nie pokazuje.
- **D6** `carry_panel`: braki to NaN (nie null); `rank()` w polars traktuje NaN jako największe,
  a `count()` je liczy, więc brak danych jednej pary przesuwa `xs_fr_7d` i `xs_prem` pozostałych.
  Lepiej `fill_nan(None)` przed rangą. Premia ma backfill 30 dni (`BACKFILL_DAYS`), więc przez
  pierwsze dni `prem_z_30d` liczy się z < 720 punktów (≥ 360 dozwolone), inaczej niż w treningu.
- **D7** Komentarz `ensure-writer-role.sh:57-59` mówi o 13 połączeniach.
- **D8** `wilson_curve` potrafi zwrócić −6·10⁻¹⁸ (szum zmiennoprzecinkowy przy p̂ = 0).
  Nieszkodliwe; `np.clip(…, 0, 1)` dla porządku. Funkcja nie ma własnego testu w
  `tests/signals` (test Wilsona jest tylko w `test_signals_s7_research.py`, dla innego kodu).
- **D9** `np.maximum.accumulate(lo)` podnosi dolną granicę wyższego, małego bloku do granicy
  niższego, dużego bloku. To uprawnione przy założeniu monotoniczności, ale warto dopisać
  w docstringu, że to nie jest czysta dolna granica bloku.

## Co sprawdziłem i jest w porządku

- **Ekonomia P&L** (long spot, short perp): funding dodatni oznacza, że krótka noga dostaje
  (+suma stawek); składnik basis `p_in − p_out` (zysk, gdy premia spada) zgadza się z
  wyprowadzeniem w pierwszym rzędzie `S_in·p_in − S_out·p_out`; koszt 4 × maker
  (0,1% + 0,1% + 0,02% + 0,02% = 0,24%).
- **Brak zaglądania w przyszłość w cechach**: funding `ts ≤ t` (searchsorted right), premia
  i ceny ze świec `ts + 1h ≤ t` z kontrolą ciągłości siatki, rangi przekrojowe w tej samej
  chwili. Etykieta znana w `exit_`, funding w (t, exit], premia przy wyjściu ze świecy
  zamkniętej w `exit_`; `settle_carry` liczy to samo co `carry_labels` (to samo okno, ta sama
  świeca, ten sam koszt).
- **Trening**: walk-forward z embargiem 1 dzień (`known + EMBARGO ≤ start`), `_split` bez
  przecieku etykiet z kalibracji do dopasowania, polityka `policy_mask` (para, 3 naraz,
  pierwszeństwo pewności) jak `_decide`. Ta sama funkcja `carry_panel` w `__main__ carry`
  i w `CarryJob`.
- **`carry.json`**: zgodny z `carry-produkcja.json` (próg 0,6: n 54, trafność 0,851852,
  średnio 0,00133844, 14 / 12 miesięcy, pewność 0,817073); SHA-256 manifestu, `model.txt`
  i `calibration.json` się zgadzają; `load_carry` przechodzi; status `testowy` = wynik
  strażnika. Pełnego odtworzenia z parquetów nie robiłem (brak danych w repo).
- **`model.py`**: domyślne `conservative=False`, `params=None` dają `PARAMS`, więc typy barier
  działają bez zmian. `wilson_curve` w 300 losowych próbach: monotoniczna, nigdy powyżej
  izotonicznej, ≥ 0 (poza D8).
- **`carry_job`**: decyzja tylko o 00/08/16 UTC (`(as_of//H) % 8 == 0`), próg ≥ 0,60 (`break`
  po posortowaniu), jedna na parę, najwyżej 3, `expected_net > 0` sprawdzane w `_check` i w
  CHECK bazy, zapis ≤ 1 h po decyzji; rozliczenie po `close_by`, unieważnienie dobę później;
  status typu ze strażnika z wynikami na żywo; przypięty SHA i sprawdzenie nazw cech oraz
  horyzontu.
- **Migracja 0012**: CHECK-i (pewność ≥ 0,6, EV > 0, zapis przed faktem, spójność statusów),
  wyzwalacz niezmienności, unikalny klucz idempotencji, regex klucza powiadomień, downgrade
  w dobrej kolejności. Testy `test_migration_0012.py` i `test_signals_carry_db.py` są zielone.
- **Uprawnienia**: ingest ma INSERT kolumn `premium_index` bez UPDATE i DELETE; worker ma SELECT
  na funding i premii, INSERT kolumn planu i UPDATE tylko kolumn rozliczenia `carry_signals`;
  `test_writer_role_script` (db) jest zielony. Api: tylko SELECT (poza B2).
- **Ingest**: `publicGetV5MarketPremiumIndexPriceKline` istnieje w ccxt 4.5.94 (sprawdzone
  `hasattr`); tylko świece zamknięte, okna po 1000 h, `close` = `r[4]`; `getattr(src,
  "premium")` pomija OKX.
- **API**: połączenie carry tylko do odczytu, `close()` w lifespan, `no_edge` zmienione na
  „brak sygnału kierunku”, `CARRY_NOTE` dopisywany tylko przy niewyłączonym typie; OpenAPI
  aktualne (`export_openapi.py --check`); `web_fixtures_check.py` daje PASS (720 odpowiedzi).
- **Testy uruchomione**: 28 jednostkowych (carry, alerts, api, derivatives, role) i 102 w
  `tests/signals` zielone; vitest `lib/sygnaly.test.ts` + `test/spojnosc-kina.test.ts` 45/45;
  db/migration: 126 zielonych, 54 błędy w `test_api_role_script` (B2), test limitu połączeń
  pada (B3).

## Poprawki (15.12.2026, asystent; zgoda ogólna właściciela 15.12.2026)

| Ustalenie | Stan       | Co zrobiono                                                                                                                                                                                                                                                                                                                                                                                        |
| --------- | ---------- | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| B1        | poprawione | Kryterium świeżości w strażniku carry (`recent_ok`: ostatnie 365 dni testu, ≥ 10 sygnałów, trafność ≥ 60%, wynik > 0); `carry.json` z wynikiem według lat i ostatniego roku, status `wyłączony`, powód `brak_przewagi_w_ostatnim_roku` w API; teksty strony z API (status, powód, lata, wynik na żywo); test: kalibracja artefaktu sięga 60% albo typ wyłączony. Raport S8, sekcja 5; decyzja S26. |
| B2        | poprawione | `public.carry_signals` na liście pg_shdepend w `ensure-api-role.sh`, komentarze „11 tabel”.                                                                                                                                                                                                                                                                                                        |
| B3        | poprawione | Test limitu połączeń otwiera dwa leniwe połączenia carry; komentarz w `ensure-writer-role.sh` (15 połączeń).                                                                                                                                                                                                                                                                                       |
| W1        | poprawione | `enter_until` = decyzja + 1 h w API; po nim karta „nie otwieraj teraz” i tylko zamknięcie; powiadomienie otwarcia wygasa w `enter_until`.                                                                                                                                                                                                                                                          |
| W2        | poprawione | „Zamknij obie nogi po … po rozliczeniu fundingu, najlepiej w ciągu godziny” (strona i Telegram).                                                                                                                                                                                                                                                                                                   |
| W3        | otwarte    | Wymaga danych spoza repo; warunek przed ponownym włączeniem typu (raport S8, sekcja 5; decyzja S26). Typ jest wyłączony, więc nie wpływa na to, co widzi użytkownik.                                                                                                                                                                                                                               |
| W4        | poprawione | Tabela carry w dzienniku `/sygnaly` i linia „na żywo” z regułą małej próby.                                                                                                                                                                                                                                                                                                                        |
| W5        | poprawione | Krok „jeśli wypełni się tylko jedna noga, anuluj drugą i zamknij pierwszą” (strona i Telegram).                                                                                                                                                                                                                                                                                                    |
| W6        | poprawione | `fresh_bases`: funding z rozliczenia w chwili decyzji i świece zamknięte w `as_of`; para bez świeżych danych pominięta, przy mniej niż połowie par `StaleCarryDataError` i ponowienie kroku; test.                                                                                                                                                                                                 |
| W7        | poprawione | Osobna obsługa błędów carry w workerze (`carry_step`, ponowienie bez blokowania powiadomień), zły artefakt przy starcie wyłącza tylko carry, API bez 500 (konfiguracja carry pominięta z logiem).                                                                                                                                                                                                  |
| D1        | poprawione | `net` opisany jako zwykły zwrot; bez `exp` w Telegramie i na stronie.                                                                                                                                                                                                                                                                                                                              |
| D2        | poprawione | „na tę samą ilość”, wynik „na nominał jednej nogi (około połowa na cały kapitał)”.                                                                                                                                                                                                                                                                                                                 |
| D3        | poprawione | „gdy jest dodatni (zwykle); przy ujemnym płacisz ty”.                                                                                                                                                                                                                                                                                                                                              |
| D4        | poprawione | Strona główna sprawdza `carry_type.status`, nie `enabled_types`.                                                                                                                                                                                                                                                                                                                                   |
| D5        | poprawione | `expected_net` opisany jako „średni wynik po kosztach sygnałów w teście”.                                                                                                                                                                                                                                                                                                                          |
| D6        | odłożone   | Zmienia cechy względem przypiętego modelu; razem z ponownym treningiem (raport S8, sekcja 5).                                                                                                                                                                                                                                                                                                      |
| D7        | poprawione | Jak B3.                                                                                                                                                                                                                                                                                                                                                                                            |
| D8        | poprawione | `np.clip` w `wilson_curve`.                                                                                                                                                                                                                                                                                                                                                                        |
| D9        | poprawione | Docstring `wilson_curve`.                                                                                                                                                                                                                                                                                                                                                                          |
