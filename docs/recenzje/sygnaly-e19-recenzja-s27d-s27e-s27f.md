# Niezależna recenzja PR #438 (S27d), #446 (S27e), #456 (S27f), 21.12.2026

Zakres: kod z gałęzi `origin/claude/E19-S27d-panel-ryzyko`, `…S27e-stany-rynku`,
`…S27f-wahania-odswiezanie` (osobne worktree w scratchpad, usunięte po pracy). Uruchomione:
`pytest` `tests/api/test_api_outlook.py` (20 ok), `tests/api/test_api_future.py` (11 ok),
`tests/signals/test_signals_volatility.py` + `-k volatil` w `tests/api` (20 ok). Własne przeliczenia
na katalog roboczy recenzenta (te same dane co w raporcie S27d; wynik skryptu S27d odtworzony
co do cyfry: 80,36%, błąd 3,04 pkt) oraz nowy przebieg `ml/sygnaly/s27c/ryzyko.py` z decyzją
o 12:00 i 16:00 UTC (skrypty katalog roboczy recenzenta, katalog roboczy recenzenta).

Wagi: **krytyczne** = liczba na stronie łamie zasadę ±3 pkt / „tylko tam, gdzie test potwierdził”
w zwykłym użyciu; **ważne** = realna niezgodność pomiar ↔ produkcja albo osłabiony dowód;
**drobne** = przypadki brzegowe, opis.

Wycieku przyszłości w samych dopasowaniach nie znalazłem: kwantyle z i mapa izotoniczna S27d
(`known = t + DAY <= start`), HMM S27e (`days < start`, standaryzacja tylko na znanych dniach,
filtr do dnia k) i `fit_coef` S27f (cele `t + 1 < before_day`, model `refit_day(D) ≤ D`) są
poprawnie przyczynowe. Problemy są w tym, że produkcja liczy co innego niż zmierzono.

---

## PR #438 (S27d, panel „Co może się stać”)

### K1 (krytyczne) Kalibracja zmierzona tylko dla decyzji o 00:00 UTC, a API liczy panel o każdej godzinie

- Pliki: `ml/sygnaly/s27c/ryzyko.py:64` (`for t in range(START, …, DAY)`, START = 00:00 UTC),
  `ml/sygnaly/s27d_panel.py` (docstring: „decyzja 00:00 UTC”) vs
  `services/platform/src/goatcash/http_api/analysis.py` `get_outlook` (σ_24h z dowodu ≤ 2 h,
  koszyk z `outlook_bucket` na ostatnich świecach 1 h, `macro_event_in(now, 24)` — o dowolnej
  godzinie).
- σ_EWMA 1 h i GARCH σ_24h mają silną sezonowość dobową (sesja USA), więc koszyk wahań i z o 12:00
  czy 16:00 mają inny rozkład niż o 00:00, na którym zmierzono kwantyle i mapę.
- Dowód (konfiguracja produkcyjna `outlook_recal.json`, te same 20 par, test 2024-01-01 –
  2026-12-18, 21 660 przypadków na godzinę, bootstrap blokowy po dniach jak w skrypcie):

  | godzina decyzji  | zakres 80% | najgorszy koszyk zakresu         | najgorsza komórka szans (koszyk × przedział)                                                                                   |
  | ---------------- | ---------- | -------------------------------- | ------------------------------------------------------------------------------------------------------------------------------ |
  | 00:00 (kontrola) | 80,3%      | 79,4%                            | 3,04 pkt (jak w raporcie)                                                                                                      |
  | 12:00            | 79,1%      | **„wysokie” 75,8% [73,5; 78,2]** | **wzrost, „bardzo niskie”, 10–20%: −4,1 [−6,2; −1,6]**; spadek „wysokie” 10–20%: +3,2                                          |
  | 16:00            | 80,1%      | „bardzo wysokie” 82,2%           | **wzrost, wszystkie koszyki, 10–20%: −2,8 [−4,3; −1,6]**; „niskie” i „bardzo wysokie” 10–20%: −4,1 (przedziały całe poniżej 0) |

  Także „ponad 10%” dla wzrostu o 12:00: 29,6% (granica prawdziwa, ale liczby 10–20% obok są
  zawyżone). Na stronie stoi zdanie „szanse myliły się najwyżej o 3,0 pkt”, prawdziwe tylko dla
  decyzji o północy UTC.

- Scenariusz: użytkownik otwiera stronę BTC o 16:00 UTC; panel podaje „szansa wzrostu o > 5%:
  14%”, w teście o tej godzinie takie przypadki kończyły się wzrostem w ok. 10,5%.
- Poprawka (jedna z): (a) pomiar i dopasowanie dla wszystkich 24 godzin (albo kwantyle z i mapa
  w grupach godzin), z bramką ±3 pkt w każdej grupie; (b) panel liczony raz dziennie z migawki
  00:00 UTC (σ, koszyk, cena z 00:00) i opisany jako „od 00:00 UTC do 24:00”; do tego czasu
  ukryć szanse poza godziną zmierzoną. Test regresji: skrypt S27d z parametrem godziny.

### W1 (ważne) Grube przedziały szans i łagodne kryterium „outside_tol” ukrywają błędy warunkowe > 3 pkt

- `ml/sygnaly/s27d_panel.py:56` (`BINS = (0, 0.02, 0.05, 0.1, 0.2, …)`) i `:181`
  (`outside_tol` tylko, gdy cały 95% przedział leży poza ±3).
- Szanse 10–20% to jeden przedział, choć strona podaje liczby co 1 pkt. W podziale co 2,5 pkt
  (te same dane, decyzja 00:00, walk-forward jak w skrypcie):
  spadek „niskie” 12,5–15%: 14,5% → 8,4% (**−6,1 [−9,3; −1,3]**, 215 przypadków);
  wzrost „niskie” 12,5–15%: 14,5% → 9,5% (**−5,0 [−8,4; −1,7]**);
  wzrost „bardzo niskie” 12,5–15%: −4,6 [−8,9; +1,8]; spadek „wysokie” 17,5–20%: −6,8 [−12,4; +0,4].
  Komórka „wzrost, bardzo wysokie, 2–5%” ma przedział [−3,0; +9,9] i liczy się jako „w ±3”.
- Scenariusz: spokojny rynek, panel „szansa spadku > 5%: 14%”, w teście takich dni było 8%.
- Poprawka: przedziały co 2,5 pkt (z minimum przypadków) w bramce; kryterium „potwierdzone” =
  przedział mieści się w ±3 (albo przynajmniej punkt w ±3 i przedział nie wyklucza ±3 po jednej
  stronie w sposób istotny); mapa izotoniczna osobno w koszyku wahań (wspólna mapa nie usuwa
  przesunięcia koszyków: niskie koszyki zawyżone, wysokie zaniżone).

### W2 (ważne) Próg testu poluzowany do 3,1 pkt, raport zaokrągla 3,04 do „3,0” i zaniża liczbę komórek

- `services/platform/tests/api/test_api_outlook.py:169` `assert check["chance_max_abs_error"] <= 0.031`
  przy wartości 0,0304 (zasada właściciela: ±3). `docs/praca/raport-sygnaly-s27d.md`, tabela:
  „najwyżej 3,0 pkt (n.s.; 2 komórki 2,5–3,0 pkt)”; w `wynik.json` są **4** komórki ≥ 2,5 pkt
  (+3,04; +2,50; −2,59; −2,54), a maksimum przekracza 3,0.
- Scenariusz: test przepuści też 3,09 pkt; strona mówi „najwyżej 3,0 pkt”.
- Poprawka: próg 0,03 bez zaokrąglenia; gdy komórka przekracza, ukryć liczby w tej komórce
  (koszyk × przedział) zamiast luzować próg; poprawić tabelę raportu.

### W3 (ważne) „mniej niż 3%” nieprawdziwe warunkowo

- `services/platform/src/goatcash/signals/_impl/outlook_recal.py:104` (`FLOOR`), test tylko
  na całości (`test_api_outlook.py:171`).
- Z tych samych danych: spadek, koszyk „bardzo wysokie”, etykieta „mniej niż 3%”: prawdziwa
  częstość **3,5%** [1,0; 5,7] (201 przypadków). Całość dla wzrostu: 2,1% z przedziałem do 3,4%;
  „niskie” 2,7% [1,1; 4,4], „zwykłe” 2,8% [0,8; 5,4].
- Poprawka: sprawdzać etykietę granicy w każdym koszyku wahań (i godzinie, por. K1); w koszyku,
  gdzie się nie trzyma, podać „mniej niż 5%” albo ukryć.

### D1 (drobne) „ponad 10%” w koszykach na bardzo małych próbach

- Spadek „zwykłe”: 11,5% [0; 15,4] (26 przypadków), wzrost „bardzo niskie”: 11,1% (9),
  „niskie” 14,3% (7). Punktowo > 10%, przedziały obejmują < 10%. Test sprawdza tylko całość.
- Poprawka: minimum przypadków na koszyk albo granica liczona na całości jawnie opisana.

### D2 (drobne) Funkcja na stronie ≠ funkcja w teście co do parametrów

- `s27d_panel.py:255` (`chance_map` z `full_map_inputs`: surowe szanse z kwantyli dopasowanych
  na tej samej historii, w próbie) vs `walk_knots` (mapa uczona na szansach poza próbą). Mapa
  produkcyjna nie widzi przesunięcia poza próbą, które koryguje mapa walk-forward. Raport mówi o
  „tej samej metodzie” (prawda), docstring skryptu o „dokładnie funkcji ze strony” (nie co do
  parametrów).
- Poprawka: mapę produkcyjną dopasować na surowych szansach z kwantyli walk-forward (jak w teście).

### D3 (drobne, niesprawdzone) Inne świece w produkcji niż w pomiarze

- Pomiar: Binance spot (`ml/sygnaly/s27c/dane.py`); produkcja: `store.candles` czyta
  `candles_ref` (mediana giełd, `marketdata/_impl/refprice.py`), z nich liczy też σ agent Ryzyko.
  Mediana kilku giełd ma mniejszy szum godzinowy → niższe σ_EWMA i σ_24h → możliwie węższy zakres.
  Nie zmierzono; warto powtórzyć S27d na świecach referencyjnych z bazy.

---

## PR #446 (S27e, stany rynku)

### K2 (krytyczne) Strona używa etykiet stanu z produkcyjnego HMM, a tabela `by_regime` jest z etykiet walk-forward (zgodność 48,8%)

- `services/platform/src/goatcash/http_api/signals.py` `_regime_check` (stan z `regime_view`
  dowodu agenta Reżim, parametry `agents/config/params.json`) vs
  `ml/sygnaly/s27e_stany.py` (HMM dopasowywany co 91 dni) → `future_check.json` `by_regime`.
  Raport S27e sam podaje, że etykiety zgadzają się w 48,8% przypadków; „Zastrzeżenia” to
  przyznają, ale `reliable` i tak jest brane z innej etykietyzacji niż ta pokazana.
- Na etykietach produkcyjnych (S27c, katalog roboczy recenzenta) wynik
  stanu „boczny” jest inny: 24 h pokrycie 87,8%, **błąd dotknięć 5,4 pkt**; 7 dni pokrycie
  87,2%, **błąd 3,9 pkt**. S27e oznacza „boczny” jako `reliable: true` (2,3 i 2,6 pkt), więc
  w najczęstszym stanie strona pokazuje szanse dotknięcia, które na etykietach, które naprawdę
  widzi użytkownik, myliły się o 5,4 pkt. Odwrotnie bywa ostrożnie (wysoka zmienność 24 h).
- Scenariusz: agent Reżim mówi „range”, kalkulator stopu podaje „dotknie stopu 3% z szansą 31%”,
  a w teście na tych etykietach błąd tej skali sięgał 5 pkt.
- Poprawka: `reliable` = AND z pomiaru na etykietach produkcyjnych i walk-forward (ostrożnie),
  albo produkcja przechodzi na model HMM z ostatniego kroku walk-forward (te same etykiety co
  w pomiarze, odświeżane co 91 dni). Test: tabela z obu pomiarów i reguła AND.

### W4 (ważne) Brak stanu = pokazujemy liczby (fail-open)

- `http_api/signals.py` `_regime_check` zwraca `None` bez czytnika, bez świeżego (≤ 2 h)
  dowodu Reżimu albo przy stanie bez komórki; `apps/web/lib/sygnaly.ts` `stanNiepotwierdzony`
  zwraca wtedy `null`, więc strona pokazuje „w paśmie 90%” i szanse dotknięcia.
- Scenariusz: agent Reżim nie działa od 3 h w czasie „trend wzrostowy”; strona wraca do „90%”
  i szans dotknięcia, które w tym stanie miały pokrycie 84–85% i błąd 4,6–7,3 pkt.
- Poprawka: przy braku świeżego stanu ukryć szanse dotknięcia (albo pokazać najgorszy stan),
  zgodnie z zasadą „brak świeżych danych → bez liczb” z S27d; pole `regime_check` z powodem
  („brak stanu”) zamiast `null`.

### W5 (ważne) „W połowie między …” (pasmo 50%) zostaje w stanach niepotwierdzonych

- `apps/web/components/WykresPrzyszlosci.tsx`, opis wachlarza: przy `stanNiepotwierdzony`
  podmieniany jest tylko tekst pasma 90%, zdanie „a w połowie między q25 a q75” zostaje.
  `ocena_stany.json`: R2_50 w „trend wzrostowy” 45,7% (24 h) i **39,8%** (7 dni), w „wysoka
  zmienność” 7 dni 63,9%; `reliable` w ogóle nie sprawdza pasma 50%.
- Poprawka: w stanie niepotwierdzonym ukryć zdanie o połowie albo podać zmierzone pokrycie;
  dodać R2_50 (±3) do warunku `reliable`.

### D4 (drobne) Tekst pasma przy `recalibrated = false`

- `stanNiepotwierdzony` podaje `coverage_90` zmierzone dla pasma skalibrowanego (R2), także gdy
  wykres pokazuje surową symulację (`recalibrated: false`, koszyk nieznany). Poprawka: w takim
  przypadku zwracać tylko powód bez liczby.

### D5 (drobne) Stan z dowolnej godziny vs pomiar o 00:00

- `RegimeAgent.evaluate` składa obserwacje co 24 h od bieżącej godziny, pomiar tylko o 00:00
  (ten sam problem co K1, tu niesprawdzony liczbowo).

---

## PR #456 (S27f, odświeżanie HAR co 30 dni)

### W6 (ważne) Pierwsze dopasowanie o 00:00 dnia r zwykle nie ma jeszcze pełnego dnia r−1, a wynik

jest pamiętany; po restarcie ta sama wersja dostaje inne współczynniki

- `services/platform/src/goatcash/signals/_impl/volatility.py` `VolatilityJob.model` (wywołane
  w `run` przed decyzjami), `day_ranges` wymaga 24 świec, `fit_coef` pomija dzień bez kompletu.
  Świeca 23:00 dnia r−1 zamyka się o 00:00 i trafia do `ext_klines` z opóźnieniem cyklu ingestu,
  a decyzja jest o 00:0x. Dopasowanie bez dnia r−1 zostaje w `_models` na 30 dni (badanie:
  `fit(…, r)` zawiera cel r−1). Restart workera w tym okresie dopasowuje ponownie już z dniem r−1
  (albo z późno uzupełnionymi świecami) → inne współczynniki pod tą samą wersją `s27b-r`
  w dzienniku; wersja przestaje identyfikować model.
- Poprawka: dopasowanie tylko przy komplecie dnia r−1 dla wszystkich par (inaczej traktować jak
  „jeszcze nie” i ponowić, decyzja i tak czeka na świece); zapisać współczynniki (np. tabela
  modeli albo skrót współczynników w wersji / kolumnie dziennika), żeby restart odczytał ten sam
  model zamiast liczyć nowy.

### D6 (drobne) `MIN_FIT_ROWS = 2000` przepuszcza dopasowanie na 1 parze

- `volatility.py` `MIN_FIT_ROWS`; brak pary w `ext_klines` jest cicho pomijany (`if not rg:
continue`). Pełne dane to ok. 20 par × ~2 500 dni ≈ 45–50 tys. wierszy; jedna para z 6 lat
  (~2 200) przechodzi i model jest pamiętany 30 dni.
- Poprawka: wymagać wszystkich par z `cfg.pairs` (albo ≥ 90% oczekiwanych wierszy).

### D7 (drobne) `model_version` w API to najnowsza wersja w dzienniku, nie wersja pokazanej decyzji

- `http_api/volatility.py` `forecast`: `model_version=f"s27b-{fitted_day(cfg, rows)}"`.
  Po restarcie z nieudanym dopasowaniem worker decyduje modelem z pliku (`s27b-20806`), a API
  pokazuje nowszą wersję z wcześniejszych wierszy. Poprawka: `d.version`, gdy jest decyzja.
- Tamże `fitted_day`: `int(r.version[5:])` rzuca `ValueError` (500) przy wersji z sufiksem
  (`s27b-20806b`); lepiej pominąć niepoprawne wersje.

### D8 (drobne) Pełne dopasowanie w pętli workera

- `model` pobiera ok. 1,2 mln świec (20 par od 2020) synchronicznie w `volatility_step`,
  przed `notify_step`; `_late` woła `model` dla 3 dni wstecz co godzinę, zanim sprawdzi, czy
  czegoś brakuje (po restarcie do dwóch pełnych dopasowań). Po błędzie ponowienie co godzinę
  (cięższe zapytanie co godzinę przy trwałej awarii). Poprawka: `model` w `_late` dopiero, gdy
  brakuje decyzji; ewentualnie zapis współczynników (W6) usuwa ponowne liczenie po restarcie.

Sprawdzone bez uwag: `refit_day` (harmonogram f, f+30, …), `stale` na modelu zapasowym, zgodność
`fit_coef` z `fit` w polars (test 1e-9), znaczenie `fitted_until_day` (cele < r) zgodne z
`app_config`/`refresh` w skrypcie badania, `ext_klines` Binance od 2019-01-01 (pokrywa start 2020).

---

## Podsumowanie

Wyciek przyszłości: nie znaleziony (kwantyle, mapa izotoniczna, HMM, `fit_coef` są przyczynowe).
Główne ryzyka to niezgodność pomiar ↔ produkcja.

1. **K1 #438** panel zmierzony tylko o 00:00 UTC, API liczy o każdej godzinie; o 12:00 zakres
   w koszyku „wysokie” 75,8%, o 12:00/16:00 szanse w koszykach mylą się o 4,1 pkt (przedziały
   całe poniżej 0).
2. **K2 #446** `reliable` z etykiet walk-forward, strona z etykiet produkcyjnych (zgodność 48,8%);
   „boczny” na etykietach produkcyjnych: błąd dotknięć 5,4 pkt (24 h), a strona pokazuje szanse.
3. **W1 #438** przedziały 10–20% i łagodne `outside_tol` ukrywają błędy do −6,1 pkt (istotne).
4. **W2 #438** test poluzowany do 0,031 przy błędzie 3,04; raport: „2 komórki”, jest 4.
5. **W3 #438** „mniej niż 3%”: spadek w koszyku „bardzo wysokie” 3,5%.
6. **W4 #446** brak świeżego stanu → strona pokazuje „90%” i szanse (fail-open).
7. **W5 #446** zdanie o paśmie 50% zostaje w stanach niepotwierdzonych (39,8% zamiast 50%).
8. **W6 #456** dopasowanie o 00:0x bez dnia r−1, pamiętane; po restarcie inne współczynniki pod tą
   samą wersją.
9. Drobne: D1 „ponad 10%” na małych próbach, D2 mapa produkcyjna w próbie, D3 `candles_ref` vs
   Binance (niesprawdzone), D4 tekst przy `recalibrated=false`, D5 godzina stanu, D6
   `MIN_FIT_ROWS`, D7 `model_version`/parsowanie wersji, D8 ciężkie dopasowanie w pętli workera.

Testy PR-ów przechodzą lokalnie (20 + 11 + 20). Rekomendacja: #456 można scalić po W6 (albo z W6
jako następnym krokiem); #438 i #446 nie spełniają reguły ±3 pkt warunkowo w warunkach, w których
strona naprawdę działa (K1, K2), do poprawy przed scaleniem.

## Odpowiedź (21.12.2026, poprawki w tych samych PR-ach)

Decyzja asystenta, zgoda ogólna właściciela 13.12.2026.

| Ustalenie    | Co zrobione                                                                                                                                                                   |
| ------------ | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| K1 (#438)    | Pomiar dla 24 godzin decyzji; kwantyle z w (godzina, koszyk); API bierze godzinę UTC; zakres w każdej z 120 komórek godzina × koszyk w ±3 pkt (77,2–82,6%).                   |
| W1 (#438)    | Przedziały co 2,5 pkt w każdym koszyku i grupie 4 godzin; mapy osobno dla spadku i wzrostu w koszyku; liczba tylko 3–12,5%, powyżej granica koszyka; największy błąd 1,6 pkt. |
| W2 (#438)    | Próg testu 0,03 bez zaokrąglenia; test sprawdza każdą komórkę; raport poprawiony.                                                                                             |
| W3 (#438)    | „mniej niż 3%” sprawdzane w każdym koszyku i grupie godzin (najwyżej 2,2%).                                                                                                   |
| D1 (#438)    | Granica „ponad X%” wybierana w koszyku i stronie (10% albo 5%), ≥ 100 przypadków.                                                                                             |
| D2 (#438)    | Mapa na stronie dopasowana na surowych szansach poza próbą (kwantyle walk-forward).                                                                                           |
| D3 (#438)    | Bez zmian, zapisane w raporcie jako zastrzeżenie (świece referencyjne vs Binance).                                                                                            |
| Dni FOMC/CPI | Przy okazji: zakres obejmował wtedy 75,5%, więc w te dni bez zakresu i bez szans.                                                                                             |
| K2 (#446)    | `reliable` tylko przy ±3 pkt w pomiarze walk-forward i na etykietach produkcji (`ocena_stany_prod.json`); rynek boczny i kryzys teraz bez szans dotknięcia.                   |
| W4 (#446)    | Bez świeżej oceny stanu API zwraca stan nieznany (`reliable=false`), strona nie podaje szans dotknięcia.                                                                      |
| W5 (#446)    | W stanie niepotwierdzonym bez zdania o paśmie 50%.                                                                                                                            |
| D4 (#446)    | Pokrycie pasma skalibrowanego tylko przy kalibracji.                                                                                                                          |
| D5 (#446)    | Bez zmian (stan z dowolnej godziny); do pomiaru razem z dziennikiem na żywo.                                                                                                  |
| W6 (#456)    | Dopasowanie czeka do 6 h na pełny dzień r−1 (`ModelPending`), restart daje te same współczynniki.                                                                             |
| D6 (#456)    | `MIN_FIT_ROWS` 30 000.                                                                                                                                                        |
| D7 (#456)    | API podaje wersję pokazanej decyzji; wersje w innym formacie pomijane.                                                                                                        |
| D8 (#456)    | Uzupełnianie spóźnionych decyzji bez dopasowania, gdy niczego nie brakuje.                                                                                                    |
