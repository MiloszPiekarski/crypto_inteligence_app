# Niezależna recenzja poprawek S24 (gałąź `claude/E19-audyt-strona`), 14.12.2026

Recenzent: osobny agent, tylko odczyt. Zakres: `git diff d4f2ebf..HEAD` (7 commitów, 61 plików)
oraz zmiany bramek i CI z `75d41a0..d4f2ebf`. Waga: **B** blokujące cel właściciela, **W** ważne,
**D** drobne. CONFIRMED = sprawdzone w kodzie, skryptem albo testem; PLAUSIBLE = prawdopodobne.

## Uruchomione

- `uv run pytest --no-cov tests/signals tests/api/test_api_signals.py tests/api/test_api_future.py
  tests/llm/test_llm_owner_threshold.py tests/agents/test_agents_reconnect.py
  tests/alerts/test_alerts_notify.py`: **116 passed**, 3 deselected (db).
- `make -s derivatives-alerts-unit-test`: 11 passed, 2 deselected (db).
- `uv run python scripts/web_fixtures_check.py`: PASS (720 odpowiedzi, 12 scenariuszy).
- `uv run python scripts/export_openapi.py --check`: zgodny; `openapi-typescript … --check`: aktualny.
- Vitest `lib/sygnaly.test.ts lib/scenariusze.test.ts components/komponenty.test.tsx
  test/spojnosc-kina.test.ts`: 89 passed; `tsc --noEmit` w `apps/web`: bez błędów.
- Skrypt: `types.json` = `polityka/wyniki.json` przy progu 0,6 dla wszystkich 12 typów (n, trafność,
  wynik, miesiące, `mean_p`): zgodne; `config/types.json` bajt w bajt = `docs/…/polityka/types.json`.
- Skrypt: `governor.reasons` na każdym typie z fixture'ów e2e = `disabled_reasons` i status.
- Skrypt: symulacja z knotami vs Monte Carlo ruchu Browna (60 podkroków/h): σ 0,8%, stop 2%:
  knoty 55,6%, zamknięcia 48,2%, prawda 57,3%; σ 0,4%, stop 1%: 55,9 / 48,3 / 57,5%.
  Poprawka W2 działa (reszta zaniżenia ok. 1–2 pkt proc. na danych syntetycznych).

---

## Ustalenia

### W1. Tabela „Poprawki” w audycie twierdzi, że S7 przeliczono i D9 naprawiono; w repo tego nie ma (CONFIRMED)

**Gdzie:** `docs/recenzje/sygnaly-e19-audyt-2.md:313` (W4: „S7 przeliczony”), `:323` (D9: „raport S7:
wynik carry podany także na zaangażowany kapitał”); `ml/sygnaly/eksperyment_s7.py:469-497`;
`docs/praca/raport-sygnaly-s7.md`, `docs/praca/raport-sygnaly-s7/*.json`.

**Co jest źle:** `git log -- docs/praca/raport-sygnaly-s7*` kończy się na `75d41a0` (przed
poprawkami). Kod S7 zmienił się trzy razy (kolejność `lexsort((−p, as_of))`, `calendar_month`,
a pośrednio luka przez stop w `label`), ale `bazowy.json`, `chronos.json`, `optuna.json` i tabela
w `raport-sygnaly-s7.md` są ze starego kodu (pary alfabetycznie, przedziały 30-dniowe, wyjście
po stopie przy luce). Raport nadal pisze „12/23 miesięcy” i „+0,27%” carry bez wyniku na
zaangażowany kapitał (grep: brak „kapitał”/„zaangażowan” w raporcie). Zapisane wyniki nie dają się
więc odtworzyć z zapisanego kodu, a dokument poprawek mówi „zrobione”, czego reguła projektu
(„bez udawania, ✅ tylko z dowodem”) zabrania. Wniosek „brak przewagi” raczej się nie zmieni
(audyt W4), ale to nie usprawiedliwia wpisu.

**Scenariusz:** właściciel albo recenzent pracy czyta tabelę poprawek, uznaje D9 za zamknięte
i podejmuje decyzję o carry na liczbie „+0,27% na transakcję”, która na kapitale jest ok. połową.

**Poprawka:** albo uruchomić S7 ponownie (`eksperyment_s7.py`, JSON-y i tabela, akapit carry na
kapitał dwóch nóg), albo w tabeli poprawek zapisać jawnie „kod poprawiony, raport S7 nie
przeliczony (⚠️), D9 otwarte” i dopisać zastrzeżenie w `raport-sygnaly-s7.md`.

### W2. „Szanse dotknięcia różniły się od rzeczywistych średnio o 0,8 / 1,8 pkt proc.” zawyża jakość; zaniżenie szansy dotknięcia w dół zostało i nie jest podane przy kalkulatorze (CONFIRMED)

**Gdzie:** `ml/sygnaly/kalibracja_przyszlosci.py:71-96` (miara), `signals/config/future_check.json`,
`apps/web/lib/sygnaly.ts` `sprawdzenieSlowami`, `apps/web/components/WykresPrzyszlosci.tsx:153-158`
(kalkulator), roadmapa S24.

**Co jest źle:**

1. Miara to kalibracja „w dużym”: dla każdego poziomu średnia przewidziana szansa ze wszystkich
   ~21 tys. przypadków porównana z odsetkiem dotknięć. Nie sprawdza, czy szansa podana _w danym
   dniu_ jest trafna (brak przedziałów przewidzianej szansy / krzywej niezawodności). Stały
   predyktor równy częstości z historii dostałby podobnie mały błąd. Zdanie pod wykresem
   „Szanse dotknięcia poziomów różniły się od rzeczywistych średnio o X pkt proc.” czyta się jak
   dokładność każdej pokazanej szansy.
2. Średnia jest rozcieńczona poziomami 7,5–30%, gdzie obie szanse są bliskie 0 (błędy 0,0–0,3 pkt).
   Z `kalibracja-przyszlosci.json`: 24 h, poziomy 0,5–5%: średni błąd ok. 1,4 pkt (nie 0,8);
   7 dni, w dół 2–10%: 2,8 / 4,4 / 5,8 / 5,8 / 5,2 pkt (nie 1,8).
3. Błąd ma znak: **szansa dotknięcia w dół jest systematycznie zaniżona** na wszystkich poziomach
   0,5–30% (24 h: −1,3 … −3,2 pkt; 7 dni: −0,6 … −5,8 pkt), w górę lekko zawyżona. To dokładnie
   przypadek z audytu W2 (stop pozycji długiej za blisko). `metody.md` mówi to uczciwie, ale
   kalkulator stopu pisze „dotknie stopu … z szansą około X%” bez zastrzeżenia, a zdanie pod
   wykresem podaje tylko wartość bezwzględną.

**Scenariusz:** 7 dni, stop 5% pod ceną: kalkulator „około 56%”, w okresie testu realnie 62%;
użytkownik czyta „różniły się średnio o 1,8 pkt” i uznaje 56% za pewne ±2 pkt.

**Poprawka:** w `checked` podawać osobno błąd ze znakiem dla dotknięcia w dół i w górę na
poziomach o szansie 5–95% (albo krzywą niezawodności po przedziałach przewidzianej szansy); zdanie
pod wykresem i przy kalkulatorze: „w teście spadki o 2–10% w 7 dni zdarzały się o 3–6 pkt proc.
częściej, niż podaje symulacja”; ewentualnie korekta empiryczna szansy w dół.

### W3. Poprawka W1 niepełna: trafność na żywo przy n < 30 nadal na karcie planu i w „Dzienniku” (CONFIRMED, dziś uśpione)

**Gdzie:** `apps/web/components/PlanTransakcji.tsx:57-58` (`na żywo w ${procent(live_hit_rate)} z
${live_settled}` przy każdym `live_settled > 0`), `apps/web/app/sygnaly/page.tsx` sekcja „Dziennik
i wynik” (`trafione … procent(d.hit_rate)` przy każdym `settled > 0`), `apps/web/app/page.tsx`
(„Średni wynik jednego sygnału … (N rozliczonych)” od N = 1).

**Co jest źle:** audyt W1 wskazał wprost `PlanTransakcji.tsx:53-61` i zalecił „Na żywo
analogicznie (bez procentu do 30)”. Poprawka zmieniła tylko tabelę typów (`naZywoTypu`); karta
planu (pliku nie ma w diffie), dziennik i strona główna pokażą „na żywo w 50% z 2” albo
„trafione 50%” przy 2 rozliczeniach, czyli dokładnie liczbę ~50% bez wartości, którą tabela teraz
ukrywa. Dziś niewidoczne (brak włączonych typów i rozliczeń).

**Poprawka:** `naZywoTypu`/`ocenialny` także w `PlanTransakcji`, w „Dzienniku i wyniku” i na stronie
głównej (przy N < `min_signals`: „N rozliczonych, za mało do oceny”); test Vitest.

### D1. Powody wyłączenia przy n < 30 z próby, którą podpis nazywa bezwartościową (CONFIRMED)

`apps/web/app/sygnaly/page.tsx` (`powodyTypu`), `governor.reasons`. Dla H72_k1.25 short (n = 6)
strona ukrywa trafność, ale w „Dlaczego taki status” pisze „trafność poniżej 60%; trafia rzadziej,
niż obiecuje model”, a podpis mówi „przy mniej niż 30 sygnałach trafność i wynik nic nie mówią”.
Zdania są dosłownie prawdziwe o próbie, ale sprzeczne z podpisem. Poprawka: przy n < `min_signals`
pokazywać tylko powody liczebności (`za_malo_sygnalow`, `za_malo_miesiecy`) albo dopisek „(na
małej próbie)”.

### D2. `_up_share_shown` przepuszcza `n_up`, gdy nie umie policzyć częstości (fail-open) (PLAUSIBLE)

`services/platform/src/goatcash/llm/_impl/narrator.py:212-224`: `up_share` zwraca `None`, gdy `n_up`
albo `k`/`n_windows` nie jest `int` (np. `11.0` po innej serializacji, brak `k`), a wtedy
`_up_share_shown` = True i `n_up` trafia do modelu (i do faktów walidatora). Panel (`lib/fakty.ts`)
sprawdza `typeof === "number"`, więc zachowuje się inaczej. Dziś agenci zapisują `int`, więc bez
skutku. Poprawka: `n_up` przepuszczać tylko przy obliczalnej częstości z przewagą (fail-closed),
akceptować liczby całkowite zapisane jako float; test z `11.0` i z brakiem `k`.

### D3. Podpis tabeli: „najwyżej 3 naraz” (CONFIRMED, drobne)

`apps/web/app/sygnaly/page.tsx` (caption), `types.json` `policy`. Na żywo `plan.select` ogranicza 3
sygnały **w tym samym kierunku** (łącznie do 6) i liczy wszystkie typy razem, a `policy_mask`
w raporcie liczy osobno każdy typ i stronę. „Jak na żywo (… najwyżej 3 naraz)” jest uproszczeniem.
Poprawka: „najwyżej 3 naraz w jednym kierunku, osobno dla każdego typu”.

### D4. Opis pochodzenia `types.json` nie jest wynikiem komendy (CONFIRMED, drobne)

`report.types_doc` daje `policy` bez „; miesiące kalendarzowe UTC” i `source`
„python -m goatcash.signals report (<plik>)”, a zapisane `config/types.json` i
`docs/…/polityka/types.json` mają inny `source` i dłuższe `policy`: plik z „wyniku komendy” był
edytowany ręcznie. Liczby się zgadzają (test B1). `wyniki.json` nie ma okresu, commitu ani nazwy
świec. Poprawka: dopisać tekst w `types_doc` i metadane (okres, commit, świece) do `wyniki.json`.

### D5. Nieaktualne opisy i dane testowe (CONFIRMED, drobne)

- `gates/G19b.yaml` check `web`: nazwa nadal „… i kup i trzymaj (Vitest)”, a `kupITrzymaj` usunięto.
- Fixture'y e2e (`signals-brak.json`, `signals.json`, `signals-history*.json`) mają liczby starego
  przebiegu S0 (np. H24_k1 short 13 / 0,846; H12_k0.5 long 302) i sztuczne `mean_p` 0,66 dla
  wszystkich typów. Są spójne wewnętrznie i z OpenAPI, ale e2e i Vitest sprawdzają stronę na
  liczbach, które B1 uznał za fałszywe. Poprawka: przepisać typy z `types.json`.
- `docs/stan-pracy.md` nie ma wpisu o S24 (ostatni: S7), choć `CLAUDE.md` wymaga aktualizacji po
  kroku; `docs/lekcje.md` bez lekcji z B1 (liczby wklejone z innego przebiegu).
- `sprawdzenieSlowami` ma „20 par” wpisane na sztywno (API tej liczby nie zwraca).

---

## Sprawdzone i bez uwag

- **Luka przez stop:** `barriers.label` — w świecy wejścia (j = 1) `open = entry > stop`, więc
  `min(open, sl) = sl`; dalej wyjście po gorszym z otwarcia i stopu, cel bez zmian.
  `settle._exit(gap_open=not first)` — świeca wejścia po cenie stopu (otwarcie było przed wejściem),
  następne po otwarciu; zgodne z etykietą. Testy referencyjne (Hypothesis) i nowe przechodzą.
- **`calendar_month`:** `datetime64[ms]→[M]`, test na granicy 31.01/01.02 i 28.02 23:00; w raporcie
  i w S7 `gate_stats`.
- **`governor.reasons` ⇔ `status`:** te same wyrażenia (także `months_positive*5 < 3*months`
  i `hit < mean_p − 0,05` w tej samej postaci zmiennoprzecinkowej); pusta krotka ⇔ nie wyłączony;
  test na wszystkich granicach.
- **`catalog.parse` `period`:** wymagany, `from < to`, `date.fromisoformat`; brak = ValueError;
  `_period` w API (503) nieosiągalne przy poprawnym pliku.
- **`__main__ report`:** okres od `FIRST_FOLD_MS` (2024-01-01) do dnia ostatniej świecy.
- **`types.json` = `wyniki.json` przy 0,6** dla 12 typów (skrypt i test
  `test_types_json_equals_production_policy_report`); `report.summary` liczy tabelę przez
  `policy_mask` (pierwszeństwo wyższej pewności, para zajęta do wyjścia).
- **`market_from_closes(closes, ts)`:** luka w ostatnich 169 świecach = brak rynku, starsza luka
  bez wpływu; predyktor podaje `bars["ts"]` z `MarketView` (kolumna istnieje).
- **`ReconnectingRefSource`:** połączenie leniwe, jedno ponowienie przy `OperationalError`/
  `InterfaceError`, `autocommit=True` (brak stanu „transakcja przerwana”), tylko `pairs` i `ref_bars`
  (to cały protokół `RefCandleSource`).
- **API:** `no_edge(cfg)` — okres z danych; dysjunkcja w treści („nie trafiały w 60% / rzadziej, niż
  obiecywał / bez stabilnego zysku”) jest prawdziwa dla każdego z 12 typów (H24_k1 short: 75% <
  95,4% − 5 pp). `walk_forward_mean_p`, `disabled_reasons`, `min_signals`, okres w `SignalsNow`
  i `SignalHistory`; `checked` w `/future`.
- **`paths.py`:** knoty z tych samych wylosowanych godzin co zwroty, wycentrowane i przeskalowane
  tak samo, niższe/wyższe niż zamknięcie (`max/min` z `r`), bez godzin po luce, cena startowa
  w min/max; kwantyle bez zmian (test); bez zaglądania w przyszłość (wejście tylko do ostatniej
  świecy). Przesunięcie knota o średnią okna (rząd 1e-4) pomijalne.
- **`kalibracja_przyszlosci.py`:** ta sama funkcja `simulate`, 2000 świec jak `FUTURE_CANDLES`, to
  samo ziarno (`ts // 1 h`), wejście kończy się na świecy zamkniętej w chwili decyzji, przyszłe
  świece tylko do oceny, luka w przyszłości = przypadek pominięty; `future_check.json` = raport
  (test `test_future_check_equals_measured_report`). Liczba przypadków (21 359 ≈ 20 par × 1068 dni)
  zgadza się z „20 par”.
- **LLM (`_plain_facts`):** `n_up` usuwany przy częstości Laplace'a w (40%; 60%); Laplace ściąga ku
  50%, więc „pokazane” ⇒ także surowa częstość poza pasmem. `facts_of` buduje fakty walidatora
  z danych po filtrze, więc liczba `n_up` w tekście modelu będzie „spoza danych”; `baseline_freq`
  (z `n_windows`) i tak jest odfiltrowany (`BASELINES`); stringi analogii (`analog_NN`) nie
  przechodzą `_IDENT`; żaden szablon ani prompt nie używa `n_up`. Regresji walidatora nie widać.
- **Panel:** `fakty.ts` i `analogie` tą samą regułą (`udzialWzrostow` + `szansaDoPokazania`),
  mediana analogii ukryta bez przewagi, `n_up` nie trafia do „technicznych”; etykieta CVaR;
  strona główna bez porównania z BTC (odstępstwo od ADR-0011 pkt 6 zapisane w S24).
  Trafności 40–60% w tabeli typów (np. 56%, 48%) są pomiarem, wyłączonym z reguły przez S21.
- **Powiadomienia:** dopisek „Typ testowy …” dla nie-potwierdzonych, wejście w treści zamknięcia.
- **S7 `simulate`:** `lexsort((−p, as_of))` = najpierw czas, potem wyższa pewność (jak
  `policy_mask`); NaN pomijane progiem; test z remisem.
- **Bramki i CI:** G19a `db` i G19c `derivatives`/`alerts` z `skip_on_ci_os: [macOS]` i `reason`;
  `derivatives-alerts-unit-test` bez `-m`, więc `addopts` odrzuca testy `db` (2 deselected),
  testy w pamięci działają bez Dockera; `signals-engine-test` bez testów z kontenerem; macierz
  `ci.yml` z 19a–19c; `gates/requirements.yaml` przypisuje G19a etapom E19.

---

## Poprawki (14.12.2026, ta sama gałąź)

| Ustalenie | Poprawka                                                                                                                                                                                                                                                                                           |
| --------- | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| W1        | S7 przeliczony z kodem po poprawkach (`bazowy.json`, `chronos.json`, `optuna.json`), tabela i akapit Optuny w raporcie zaktualizowane; carry 30 dni także na kapitał obu nóg (D9 audytu)                                                                                                           |
| W2        | `kalibracja_przyszlosci.py`: błąd ze znakiem w dół i w górę na poziomach do 5%, krzywa kalibracji według szansy danego dnia, rzadkie ruchy; API `checked` (zaniżenie w dół, rzadkie ruchy), zdanie pod wykresem i zastrzeżenie „dolna granica” przy kalkulatorze stopu; `metody.md` z pełną tabelą |
| W3        | `min_signals` także w `AssetSignal`; karta planu, dziennik na `/sygnaly` i strona główna bez trafności i średniego wyniku poniżej 30 rozliczonych                                                                                                                                                  |
| D1        | powody statusu przy n < 30: tylko „za mało sygnałów do oceny (6 z 30)”                                                                                                                                                                                                                             |
| D2        | `n_up` ukryty, gdy częstości nie da się policzyć (LLM i panel)                                                                                                                                                                                                                                     |
| D3        | podpis tabeli: limit 3 otwarte naraz, w teście liczony dla każdego typu osobno                                                                                                                                                                                                                     |
| D4        | `types.json`, `wyniki.json` i `raport.md` z `python -m goatcash.signals report` bez ręcznych zmian (okres, świece i polityka zapisywane przez kod)                                                                                                                                                 |
| D5        | nazwa sprawdzenia G19b, fixture'y typów z prawdziwego `types.json`, wpis w `stan-pracy.md`, lekcje, liczba par z danych                                                                                                                                                                            |
