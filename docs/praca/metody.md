# Opis zastosowanych metod analizy danych

Rozdział pracy „Metody analizy danych” (mapa: [`README.md`](README.md)). Plik jest
uzupełniany przy domknięciu etapu, który wprowadza metodę: wzór albo algorytm, dane
wejściowe (tylko sprzed `as_of`), parametry, założenia, ograniczenia, sposób sprawdzenia
poprawności (test i bramka) oraz wynik z raportu bramki. Sekcja bez treści ma status ⬜.

## 1. Dane i ich jakość (E4, G4p) ✅

Kod: `services/platform/src/goatcash/marketdata/` (`_impl/`), testy:
`services/platform/tests/marketdata/`, bramka: `gates/G4p.yaml`, raport: `docs/gates/G4p.md`.

**Źródła i uniwersum.** Dwie giełdy przez ccxt: OKX (główna) i Bybit (druga), te same pary
spot `*/USDT`. Uniwersum: stała lista 20 par (`config/universe.toml`), świece 1 h od
2023-01-01 00:00 UTC. Dostęp sprawdzony z serwera staging (Amsterdam): obie giełdy 20/20 par,
pierwsza świeca każdej pary 2023-01-01 00:00 UTC.

**Normalizacja.** Symbol `BAZA-KWOTOWANIE`, czas UTC w milisekundach (początek świecy,
wyrównany do godziny), ceny i wolumen jako liczby dziesiętne utworzone z tekstu odpowiedzi
giełdy (bez zamiany na liczby zmiennoprzecinkowe, więc bez błędów zaokrągleń), wolumen
w walucie bazowej, krok ceny i ilości instrumentu. Świeca trafia do danych dopiero po
zamknięciu (OKX: pole `confirm`, obie giełdy: koniec świecy ≤ chwila pobrania).

**Uzupełnianie historii.** Okna po 1000 h; okno = świece obu giełd → kontrola jakości →
cena referencyjna → jeden zapis atomowy razem z punktem kontrolnym (`ingest_checkpoints`).
Przerwanie w środku okna nie zostawia częściowego zapisu, a ponowne uruchomienie zaczyna od
tego samego okna (test właściwości: awaria w dowolnym oknie, wznowienie daje stan identyczny
z przebiegiem bez awarii). Limit zapytań (HTTP 429) i błędy sieci: ponowienia z czekaniem
wykładniczym 1, 2, 4, … s (maks. 60 s, 8 prób).

**Kontrola jakości (Data Quality).** Reguły dla każdej świecy, chronologicznie:

- odrzucenie: cena ≤ 0; niespójne OHLC (nie zachodzi low ≤ open, close ≤ high); wolumen
  < 0; duplikat (ta sama chwila drugi raz);
- oznaczenie: odchylenie od drugiej giełdy |a − b| / ((a + b) / 2) > 3% (oznaczana giełda,
  której cena bardziej odskoczyła od jej własnego poprzedniego zamknięcia); skok ceny
  |r_t| > 8·σ, gdzie r_t = ln(close_t / close_ostatnie_poprawne), σ = odchylenie
  standardowe populacji z ostatnich 168 stóp zwrotu (min. 48; dolna granica 0,01%), bez
  potwierdzenia przez drugą giełdę (zgodność w granicy 3%); po 3 kolejnych skokach na
  spójnym poziomie nowy poziom jest przyjmowany;
- nieaktualność: brak nowej świecy dłużej niż 2 h po zamknięciu ostatniej.

Brak zaglądania w przyszłość: werdykt dla świecy z chwili t zależy tylko od świec z czasem
≤ t (test właściwości: prefiks danych i dowolny podział na partie dają te same werdykty).

**Detektor luk.** Oczekiwane świece = każda pełna godzina od pierwszej świecy udostępnionej
przez giełdę do punktu kontrolnego; luka = ciąg brakujących. Ponowne zapytanie dzieli lukę
na „naszą” (giełda zwraca świecę: uzupełniamy ją przez tę samą kontrolę jakości)
i „po stronie giełdy” (giełda nie udostępnia świecy). Kompletność = zapisane /
(oczekiwane − luki po stronie giełdy).

**Cena referencyjna.** Dla chwili t mediana każdego pola OHLCV ze świec, które przeszły
kontrolę bez oznaczenia (przy dwóch źródłach średnia); jedno poprawne źródło: jego świeca
z adnotacją (`source = single`); brak poprawnego źródła: brak ceny referencyjnej.

**Sprawdzenie poprawności (G4p, CI).** Normalizacja na nagranych odpowiedziach obu giełd
(20 par; oczekiwany wynik liczony niezależnie z surowego JSON): 100% zgodności pól i typów.
200 wstrzykniętych błędów 7 rodzajów: wykrycie 100% (każdy rodzaj ≥ 95%), fałszywe alarmy
0% na danych syntetycznych; prawdziwe dane (5 par × 2000 h od 1.07.2024): 0,11% oznaczeń
przy jednej giełdzie, 0 z 20 000 przy dwóch. Wartości referencyjne (próg 3%, 8·σ,
mediana, kompletność) liczone ręcznie w testach; testy mutacyjne reguł. Wynik na
prawdziwej bazie staging (`data-report.yml` 45981882350, 27.11.2026): 20 par × 2 giełdy,
1 369 338 świec od 2023-01-01, kompletność 100%, 0 luk (giełdy nie mają brakujących świec
1 h w tym okresie), 0 świec odrzuconych, cena referencyjna dla 100% chwil
(`docs/gates/G4p.md`).

**Ograniczenia.** Dwie giełdy (przy dwóch źródłach mediana jest średnią, a odchylenie nie
wskazuje źródła błędu jednoznacznie, stąd porównanie z własną historią); dane co godzinę
przez REST (bez danych bieżących z websocketów); świece zamknięte z opóźnieniem do ok. 2 min
po pełnej godzinie; pełny zakres (150 par, 4 giełdy, 72 h ciągłej pracy) w ścieżce produktu.

### 1a. Udostępnianie danych przez API: świece 4 h i 1 d (E6, G6p) ✅

API tylko do odczytu (`GET /v1/assets/{id}/candles`) zwraca cenę referencyjną w trzech
interwałach (decyzja D3, 28.11.2026). Świece `1h` to wiersze `candles_ref` bez zmian.
Świece `4h` i `1d` liczone są z **pełnych** okresów UTC wyrównanych do północy
(`date_bin` z początkiem 2000-01-01 00:00 UTC; okres zaczyna się w
`t − t mod (n · 1 h)`):

- `open` = otwarcie pierwszej świecy 1 h okresu, `close` = zamknięcie ostatniej;
- `high` = maksimum, `low` = minimum, `volume` = suma (arytmetyka dziesiętna, bez zaokrągleń);
- okres, w którym brakuje którejkolwiek z n = 4 albo n = 24 świec 1 h, **nie jest
  zwracany** (brak danych widać jako brak świecy, a nie jako świecę z niepełnych danych).

Przegląd rynku (`/v1/market/overview`) podaje zmianę 24 h jako `close_t / close_{t−24 h} − 1`
(null, gdy świecy sprzed 24 h brak) i wolumen 24 h jako sumę 24 ostatnich świec (null, gdy
którejś brak). **Weryfikacja:** wartości z API porównane z niezależnym przeliczeniem (osobna
pętla po godzinach każdego okresu) na danych z celowymi lukami; ta sama odpowiedź z bazy
(SQL) i z pamięci (Python); paginacja sprawdzona testem właściwości (Hypothesis);
Schemathesis: 0 odpowiedzi niezgodnych ze specyfikacją i 0 błędów 5xx (`docs/gates/G6p.md`).

## 2. Wskaźniki techniczne i zmienność (E5, G5p) ✅

`MarketView(as_of)` i zasada point-in-time; cechy `fs-1p`: zwroty logarytmiczne, zmienność
zrealizowana i Parkinsona, ATR, RSI, MACD, ADX, EMA i nachylenie, wstęgi Bollingera,
z-score, Donchian, wolumen względny, korelacja z BTC. Wartości referencyjne liczone
niezależnie.

**Zasada point-in-time (`MarketView`, doprecyzowanie z 27.11.2026, karta E5).** Cechy
i agenci widzą dane rynkowe wyłącznie przez `MarketView(as_of, known_at=None)`. Widok
zawsze zwraca tylko świece zamknięte najpóźniej w chwili `as_of` (`ts + 1 h ≤ as_of`;
dla `as_of` wyrównanego do godziny to dokładnie `time < as_of`). Parametr `known_at`
służy do odtwarzania okresu zbieranego na żywo: widok pokazuje wtedy tylko wiersze
zapisane najpóźniej w `known_at` (`ingested_at ≤ known_at`), czyli świecę uzupełnioną
później traktuje jak lukę. Pełne przeliczenie historii działa bez `known_at`, bo historia
od 2023 r. została pobrana w listopadzie 2026 r. i warunek `ingested_at ≤ as_of` dawałby
dla przeszłości pusty widok. Widok sprawdza dane ze źródła drugi raz i zgłasza błąd, gdy
źródło zwróci wiersz spoza widoku.

**Dane wejściowe.** Świece 1 h ceny referencyjnej (`candles_ref`, mediana OKX i Bybit z
sekcji 1). Świeca `ts` jest dostępna od chwili `ts + 1 h`; cechy w chwili `as_of` liczone
są ze świec zamkniętych najpóźniej w `as_of`, a wynik ma `data_cutoff` = zamknięcie
ostatniej użytej świecy. Oznaczenia: c, h, l, v: zamknięcie, szczyt, dołek, wolumen
świecy t; r_t = ln(c_t / c_{t-1}).

**Odcinki, rozgrzewka i braki danych.** Każda para jest dzielona na ciągłe odcinki kolejnych
godzin. Cecha w chwili t zależy tylko od świec swojego odcinka do t włącznie, więc nie
zależy od przyszłości ani od danych sprzed luki. Każda cecha deklaruje okno W (liczbę
świec do pierwszej wartości). Wartość jest liczbą tylko przy statusie `ok`; w pozostałych
przypadkach jest NaN ze statusem: `warmup` (mniej niż W świec od początku danych pary),
`missing_data` (brak świecy w tej godzinie albo mniej niż W świec od luki; bez interpolacji,
także świeca odrzucona przez DQ obu giełd jest luką), `not_applicable` (korelacja BTC
z samym BTC, decyzja właściciela 27.11.2026) i `undefined` (zero w mianowniku: płaska cena
albo zerowy wolumen w oknie; odchylenie standardowe względnie mniejsze niż 1e-12 średniej
traktowane jak zero).

**Cechy `fs-1p` (19; wersja = pierwsze 16 znaków SHA-256 definicji, `206e598fceff78bc`;
do 29.12.2026 `66ce07b92a443614`, liczona z pełnej historii).** Od 29.12.2026 cechy świecowe
godziny L liczone są z okna zakotwiczonego, jak w `fs-1`: świece od początku 30-dniowego bloku
L (bloki od 1970-01-01) minus 60 dni rozgrzewki, na żywo i w pełnym przeliczeniu te same, więc
wynik jest identyczny bit w bit, a koszt nie rośnie z długością historii. Różnica względem
pełnej historii: start rekurencji EMA i Wildera (waga < 1e-25) i ostatnie bity sum kroczących.
EMA_n: rekurencja y_t = y_{t-1} + α (x_t − y_{t-1}), α = 2 / (n + 1), start od średniej
prostej pierwszych n wartości (jak w TA-Lib). Wygładzanie Wildera: to samo z α = 1 / n.

| Cecha               | Wzór                                                                                          | W   | Źródła (`candles_ref` 1 h) |
| ------------------- | --------------------------------------------------------------------------------------------- | --- | -------------------------- |
| `ret_log_1h`        | ln(c_t / c_{t-1})                                                                             | 2   | para                       |
| `ret_log_4h`        | ln(c_t / c_{t-4})                                                                             | 5   | para                       |
| `ret_log_24h`       | ln(c_t / c_{t-24})                                                                            | 25  | para                       |
| `ret_log_168h`      | ln(c_t / c_{t-168})                                                                           | 169 | para                       |
| `vol_realized_24h`  | sqrt(Σ r_i², 24 ostatnich godzin)                                                             | 25  | para                       |
| `vol_parkinson_24h` | sqrt(Σ ln(h_i / l_i)² / (4 ln 2 · 24)), 24 h                                                  | 24  | para                       |
| `atr_14_rel`        | ATR_14 / c_t; TR_t = max(h − l, \|h − c_{t-1}\|, \|l − c_{t-1}\|), ATR = Wilder(TR, 14)       | 15  | para                       |
| `rsi_14`            | 100 · G / (G + L), G i L: Wilder(14) zysków i strat godzinowych; brak ruchu: 50               | 15  | para                       |
| `macd_rel`          | (EMA_12(c) − EMA_26(c)) / c_t                                                                 | 26  | para                       |
| `macd_hist_rel`     | (MACD − EMA_9(MACD)) / c_t                                                                    | 34  | para                       |
| `adx_14`            | ADX Wildera (14): +DM, −DM i TR z sumami jak w TA-Lib, DX = 100 · \|DI⁺ − DI⁻\| / (DI⁺ + DI⁻) | 28  | para                       |
| `ema_20_dist`       | c_t / EMA_20(c) − 1                                                                           | 20  | para                       |
| `ema_50_slope_24h`  | EMA_50(c)_t / EMA_50(c)_{t-24} − 1                                                            | 74  | para                       |
| `bb_pctb_20`        | (c − (m − 2σ)) / (4σ), m i σ: średnia i odchylenie (populacyjne) c z 20 h                     | 20  | para                       |
| `bb_width_20`       | 4σ / m (20 h)                                                                                 | 20  | para                       |
| `zscore_close_168h` | (c − m) / σ (168 h)                                                                           | 168 | para                       |
| `donchian_pos_168h` | (c − min l) / (max h − min l), 168 h                                                          | 168 | para                       |
| `volume_rel_168h`   | v_t / średnia v z 168 h                                                                       | 168 | para                       |
| `corr_btc_168h`     | współczynnik Pearsona r pary i r BTC z 168 h (oba szeregi bez luk w oknie)                    | 169 | para i BTC/kwotowanie      |

MACD w `fs-1p` to EMA_12 − EMA_26 z EMA zaczynającymi się jak w TA-Lib (funkcja `talib.EMA`).
Funkcja `talib.MACD` zaczyna szybką EMA inaczej (od świecy, w której startuje wolna), więc
na początku odcinka (od początku danych albo po luce) obie definicje różnią się o rząd
1e-4..1e-2 w skali `macd_rel`; różnica wygasa i po 130 h jest < 1e-9 (test
`test_macd_definition_vs_talib_macd_function`, audyt E5 28.11.2026).

**Implementacja.** Polars (wektorowo, osobno dla każdego odcinka); jedna funkcja liczy
pełne przeliczenie historii i cechy w chwili `as_of` (na żywo po `candle.closed`), więc obie
drogi dają te same liczby. Zapis w `feature_values` (klucz: zbiór cech, para aktywów, cecha,
`as_of`; migracja 0004) z wykryciem zmiany bit w bit; zdarzenie `features.ready` v2 tylko
przy zmianie (`docs/gates/G5p.md`).

**Weryfikacja (G5p, `docs/gates/G5p.md`).** Brak zaglądania w przyszłość: dla 1000 losowych
chwil (także w środku godziny) cechy z danych obciętych do t są bit w bit równe cechom
z pełnego przeliczenia, dla wszystkich 19 cech; do tego replay z `known_at`, niezmienność
wyniku przy zmianie danych z przyszłości i testy mutacyjne (przesunięcie w złą stronę,
normalizacja całą serią, okno wycentrowane: wykryte). Wartości referencyjne liczone
niezależnie dwiema implementacjami: TA-Lib (C) i czystym Pythonem, na danych syntetycznych
i prawdziwej cenie z kaset E4 (5 par × 2000 h): różnica bezwzględna < 1e-9 dla każdej cechy
(od audytu E5 28.11.2026; wcześniej 1e-9 · max(1, |wzorzec|)), cecha ma wartość dokładnie
tam, gdzie wzorzec (największa zaobserwowana różnica ok. 2e-12, %B
przez sumy kwadratów w TA-Lib); do tego przykłady policzone ręcznie. Dwa pełne przeliczenia
historii (także w osobnym procesie z jednym wątkiem Polars i po zapisie do Postgresa) dają
ten sam skrót SHA-256 bitów wartości. Dowód: przebieg CI na `main` 46187736257 (po audycie E5; pierwszy dowód 46053939823; job
„8 bramka G5p (ubuntu-latest)” 6/6; `docs/gates/G5p.passed.json`); połowa z 1000 chwil
leży dokładnie na pełnej godzinie (przypadek na żywo), połowa dowolnie (od audytu E5).
Niezależność wzorców: TA-Lib jest niezależną implementacją arytmetyki wskaźników; dla
zwrotów, zmienności, z-score, Donchiana i wolumenu wzorzec z TA-Lib jest złożony z jej
funkcji podstawowych według tych samych wzorów, a wersję w czystym Pythonie napisał ten sam
autor według tych samych konwencji, więc same wzory potwierdzają przykłady policzone ręcznie.

**Ograniczenia.** Jedno odejście od TA-Lib: RSI przy płaskiej cenie = 50 (TA-Lib: 0).
Replay z `known_at` jest zachowawczy, ale nie w pełni wierny: E4 przy aktualizacji ceny
referencyjnej (np. gdy druga giełda dośle świecę) nadpisuje `ingested_at` w `candles_ref`
(`marketdata/_impl/pgstore.py`, upsert), więc wcześniejsza wersja świecy znika i replay
sprzed aktualizacji widzi lukę zamiast ceny z jednej giełdy. Przyszłości nie widać, ale
widok nie jest dokładnie „tak, jak wiedzieliśmy wtedy”. Decyzja właściciela 1.12.2026 (karta
E7, decyzja 4): bez zmiany w E7, wersje świec w ścieżce produktu (`first_ingested_at`
odrzucone, `docs/gates/G5p.md`).
Cechy rekurencyjne zależą od początku odcinka (po luce startują od nowa), a pełne
przeliczenie czyta całą historię pary (20 par × ok. 34 tys. godzin; dla 150 par potrzebny
stan przyrostowy: produkt). Cechy z danych pełnego E4 (funding, OI, order book, dominacja
BTC, Fear & Greed, TVL), eksport Parquet, test live vs replay przez 7 dni i wydajność
150 par: ścieżka produktu. Liczenie na staging (worker) od E7 (decyzja 27.11.2026).

## 3. Agenci analityczni (E7, G7p) ✅

**Wspólne zasady.** Agent widzi dane wyłącznie przez `MarketView(as_of)` (test kontraktu
sprawdza importy modułów agentów) i wydaje dowód zgodny z kontraktem `Evidence` v1 dla
horyzontu 24 h: `p_up` (szansa wzrostu ceny w 24 h) i/lub kwantyle zwrotu logarytmicznego
q05, q25, q50, q75, q95, fakty liczbowe i warunek unieważnienia. Dowód powstaje tylko wtedy,
gdy w `as_of` jest zamknięta świeca (brak świecy = brak dowodu, nie dowód sprzed luki).
Rejestr agentów: `services/platform/src/goatcash/agents/config/agents.yaml` (wersja, opis,
wymagane cechy, hiperparametry ze skrótem: zmiana hiperparametru bez nowego skrótu = błąd).
Parametry dopasowane na danych (Trend, Ryzyko, Reżim) są w `agents/config/params.json`
z `data_hash` danych i granicą danych; bez nich agent jest wyłączony (`disabled`).

**Trend.** Zmienne (σ24 = zmienność zrealizowana 24 h): x1 = `ema_20_dist` / σ24,
x2 = `ema_50_slope_24h` / σ24, x3 = (ADX14 / 100) · znak(x2). Regresja logistyczna z karą L2
(C = 1, scikit-learn) wzrostu w 24 h, y = 1[r24 > 0], na wszystkich godzinach i parach
historii znanej w chwili dopasowania; `p_up` = σ(b0 + b·x). Normalizacja zmiennością
porównuje pary o różnej zmienności; x3 nadaje sile trendu ADX kierunek nachylenia.

**Ryzyko i zmienność.** Zwroty godzinowe r_t z ostatnich 1000 h (zwrot przez lukę w danych
jest jedną obserwacją). GARCH(1,1) ze średnią zero: σ²_t = ω + α r²_(t−1) + β σ²_(t−1),
estymacja QMLE (rozkład normalny) z gradientem analitycznym, start rekurencji jak w `arch`
(średnia ważona r² z wagami 0,94^i, 75 pierwszych obserwacji). Wariancja sumy zwrotów
w 24 h: Σ_(h=1..24) [σ̄² + (α + β)^(h−1) (σ²_(n+1) − σ̄²)], σ̄² = ω / (1 − α − β). Gdy GARCH
nie zbiegł albo α + β ≥ 1: EWMA, σ²_t = λ σ²_(t−1) + (1 − λ) r²_(t−1), λ = 0,94,
σ²_24 = 24 σ²_(n+1). Kwantyle: q_p = σ_24 · c_p, gdzie c_p to empiryczne kwantyle
z = r24 / σ_24 prognoz rozliczonych przed chwilą dopasowania (przy < 200 prognozach
kwantyle rozkładu normalnego); VaR 95% = −q05, CVaR 95% = −σ_24 · c_es, c_es = średnia z
poniżej c_05. Brak dowodu, gdy w ostatnich 24 h była luka w cenach.

**Reżim rynku.** Obserwacje co 24 h (ostatnie 120 kroków): (zwrot 24 h, ln zmienności
24 h), standaryzowane. Gaussowski ukryty model Markowa z 5 stanami, dopasowanie algorytmem
Baum-Welcha (EM) na wszystkich parach, start od prototypów i kilku ziaren, wybór
największej wiarygodności. Filtr online od rozkładu stacjonarnego: α_t ∝ b(o_t) ⊙ (α_(t−1) P),
z pominięciem brakujących obserwacji. Etykiety (decyzja 10): dwa stany o największej
wariancji zwrotu: niższa średnia `crisis`, druga `high_volatility`; pozostałe po średniej
`trend_down`, `range`, `trend_up`. `p_up` = (α_T P) · f, gdzie f_j = (Σ w_j y + 1) / (Σ w_j + 2)
to częstość wzrostów w stanie j ważona przewidywanym rozkładem stanu (decyzja 2).

**Historyczny (k najbliższych sąsiadów).** Biblioteka: wiersze wszystkich par o tej samej
godzinie doby co `as_of` (co 24 h) z kompletem 18 cech `fs-1p` i ze znanym wynikiem:
as_of_j + 24 h ≤ as_of (dwie warstwy: panel obcięty do `as_of` i jawny warunek czasu,
każda z testem). Cechy standaryzowane średnią i odchyleniem biblioteki, odległość
euklidesowa, k = 50 (remisy według czasu i pary, deterministycznie), minimum 200 wierszy.
`p_up` = (n_up + 1) / (k + 2) (poprawka Laplace'a), kwantyle = kwantyle empiryczne zwrotów
analogii (interpolacja liniowa); daty analogii w faktach dowodu.

**Punkty odniesienia.** `baseline_50`: `p_up` = 0,5. `baseline_freq`: (n_up + 1) / (n + 2)
ze wszystkich zakończonych okien 24 h pary przed `as_of` (minimum 720).

**Kalibracja walk-forward (zakres 6).** Rozgrzewka 365 dni, ponowne dopasowanie co 91 dni
(okno rozszerzające), ocena dzienna o 00:00 UTC; parametry foldu wyłącznie z wyników znanych
na jego początku (test i mutacja „dopasowanie na pełnej historii”). Parametry produkcyjne
z całej historii do granicy danych, z `data_hash` (SHA-256 świec) i wersją modelu
`p-<skrót parametrów>-d-<skrót danych>`. Agent z ECE > 0,05 w raporcie jest oznaczany jako
eksperymentalny.

**Wyniki na danych staging** (kalibracja 1.12.2026, przebieg `agents-report.yml` 46665816860,
dane do 1.12.2026, 1064 dni oceny 2024–2026, 20 par): Brier Trendu 0,2504, Reżimu 0,2500,
Historycznego 0,2570 przy 0,2500 obu punktów odniesienia, ECE odpowiednio 0,021, 0,017
i 0,065 (Historyczny eksperymentalny), pokrycie przedziałów Ryzyka 89,1% (90%) i 48,2%
(50%). Kierunek ceny w 24 h nie jest przewidywalny lepiej od rzutu monetą tymi metodami;
tabela i ocena: `docs/gates/G7p.md`. Regresja Trendu dopasowana na tych danych ma ujemne
współczynniki przy odległości od EMA i nachyleniu (−0,063 i −0,039), czyli agent działa
przeciwnie do trendu (powrót do średniej w 24 h): w idealnym trendzie wzrostowym daje `p_up`
0,35–0,44, w spadkowym 0,55–0,63 (audyt E7). Właściwość „trend wzrostowy → `p_up` > 0,5” ma
agent skalibrowany na historii syntetycznej (kryterium G7p, decyzja 3), nie produkcyjny.

## 4. Rozliczanie prognoz: Forecast Ledger (E7, G7p) ✅

**Zapis przed faktem.** Prognoza trafia do Ledgera z hashem treści (SHA-256 kanonicznego
JSON dowodu bez identyfikatora i statusu) przed końcem horyzontu; zapis po końcu horyzontu
jest odrzucany, ten sam klucz z inną treścią to błąd (idempotencja tylko dla identycznej
treści). Na staging konto procesu `worker` nie ma uprawnienia do zmiany treści zapisanego
dowodu ani rozliczenia (ADR-0002, #155). Evaluator działa w procesie `worker` co godzinę
(decyzja 7), z zapasem 2 h; zmieniona treść albo brak ceny po 48 h = rozliczenie
`unsettleable` z powodem, nie pominięcie.

**Metryki** (r = ln(close_(t+24h) / close_t), y = 1[r > 0]):
Brier = (p − y)²; log-loss = −ln max(p, ε) dla y = 1 i −ln max(1 − p, ε) dla y = 0,
ε = 10⁻¹⁵; pinball = średnia z pięciu kwantyli max(τ (r − q_τ), (τ − 1)(r − q_τ));
pokrycie 90% (q05 ≤ r ≤ q95) i 50% (q25 ≤ r ≤ q75), przedziały domknięte; ECE = Σ_b (n_b / n)
|ȳ_b − p̄_b| w 10 koszykach o szerokości 0,1 (koszyk = liczba progów ≤ p). Grupowanie: agent ×
reżim (`regime_view` agenta Reżim w tej chwili) × horyzont. Metryki główne liczone na
prognozach o 00:00 UTC (bez nakładania horyzontów), metryki ze wszystkich prognoz
godzinowych z adnotacją, że efektywna liczba prognoz jest ok. 24 razy mniejsza (decyzja 8);
minimum 30 rozliczonych prognoz do raportowania.

**Weryfikacja.** 200 prognoz referencyjnych z przypadkami brzegowymi (p = 0 i 1, r = 0,
r na granicy przedziału, p na progu koszyka) przeliczonych ręcznie: zgodność do 10⁻¹², sumy
także ze scikit-learn; ta sama droga przez Postgres (worker, Evaluator) = Ledger w pamięci.

## 5. Model uczenia maszynowego (E8, G8p) ✅

Stan: G8p zaliczona 02.12.2026, dowód odświeżony 03.12.2026 po audycie (`docs/gates/G8p.md`);
kod w PR #164 i #174; wyniki na danych staging z przebiegu `ml-report.yml` 47093743896 na
`main` w `docs/praca/raport-ml-24h.md`
(skrót niżej, „Wyniki”).
Decyzje właściciela 01.12.2026: karta E8 w roadmapie. Kod: `goatcash.ml`.

**Etykiety.** Dla wiersza pary w chwili t (zamknięta świeca ceny referencyjnej kończąca się
w t, zamknięcie c(t)): r(t) = ln(c(t + 24 h) / c(t)), kierunek y(t) = 1 dla r(t) > 0 (jak
w Ledgerze E7). Etykieta jest znana w chwili t + 24 h; do zbioru z granicą danych U trafiają
tylko wiersze z t + 24 h ≤ U i obiema świecami (luka = brak etykiety, bez interpolacji).

**Zbiór.** 19 cech `fs-1p` (sekcja 2) liczonych modułem `features` w `MarketView(U)` (ta
sama funkcja co feature store i agenci E7) ze świec `candles_ref`; braki (status inny niż
`ok`) zostają jako NaN, które LightGBM obsługuje sam. Panel wszystkich par, jeden model.
Hash świec (SHA-256 czasu i bitów OHLCV, definicja jak `data_hash` E7) i hash zbioru (cechy,
obie etykiety: zwrot i kierunek, definicja etykiety, wersja `fs-1p`, nazwy cech i par,
granica U) są w manifeście modelu i raporcie (kierunek w hashu od audytu 03.12.2026).

**Strażnik wycieku (cecha-pułapka).** Każda cecha pochodzi od dostawcy, który liczy ją
z `MarketView` i podaje chwilę dostępności wartości. Trzy warstwy: (1) kontrola dat:
dostępność > t w którymkolwiek wierszu → odrzucenie; (2) test obcięcia: w losowych chwilach
t dostawca liczony z danych do t musi zwrócić tylko wiersze ≤ t i wartość w t bit w bit
równą wartości z pełnej historii; (3) strażnik statystyczny na danych rozwojowych (nigdy na
zbiorze zamkniętym): AUC pojedynczej cechy poza [0,2; 0,8] → podejrzenie wycieku. Każda
warstwa łapie inny wariant pułapki z przyszłym zwrotem (test G8p). Granica warstwy 3: łapie
tylko wyciek silny; wyciek częściowy (np. zwrot następnej godziny, AUC ok. 0,6, albo przyszły
zwrot z szumem, AUC ok. 0,7) przechodzi ją i łapią go wyłącznie warstwy 1 i 2, czyli
dostawca cechy liczący z `MarketView` (audyt E8; test dokumentujący granicę).

**Walidacja walk-forward.** Zbiór zamknięty: wiersze od 00:00 UTC dnia U − 182 dni (ostatnie
6 miesięcy); używany raz, do oceny w raporcie. Wiersze rozwojowe: t + 24 h ≤ początek zbioru
zamkniętego. Foldy: walidacja w blokach 91 dni od 365 dni po początku danych, trening na
wszystkich wcześniejszych wierszach (okno rozszerzające). Purging = horyzont: etykieta wiersza
treningu kończy się przed walidacją; embargo 1% jako przerwa E = ⌈0,01 · liczba godzin
historii⌉ między końcem etykiet treningu a walidacją (decyzja 01.12.2026: przy oknie
rozszerzającym embargo „po zbiorze testowym” nic by nie usuwało). W każdym treningu ostatnie
20% czasu to fragment kalibracji, oddzielony od części uczącej tą samą przerwą.

**Model kierunku.** LightGBM (cel binarny, 300 drzew, `deterministic`, stała liczba wątków,
ziarna z jednego `seed`) na części uczącej; kalibracja izotoniczna (regresja izotoniczna,
algorytm PAV) surowych prognoz na fragmencie kalibracji; p_up obcięte do [0,01; 0,99].

**Model kwantyli.** 7 modeli LightGBM ze stratą kwantylową L_τ(r, q) = max(τ (r − q),
(τ − 1)(r − q)) dla τ ∈ {0,05; 0,10; 0,25; 0,50; 0,75; 0,90; 0,95}. Korekta conformal
(CQR, Romano i in. 2019) dla przedziałów [q_lo, q_hi] o nominalnym pokryciu 1 − α (50%, 80%,
90%): na fragmencie kalibracji E_i = max(q_lo(x_i) − r_i, r_i − q_hi(x_i)), Q = k-ta
najmniejsza wartość E_i dla k = ⌈(1 − α)(n + 1)⌉, przedział [q_lo − Q, q_hi + Q] (gwarancja
pokrycia ≥ 1 − α dla danych wymiennych). Potem porządkowanie (sortowanie w wierszu), żeby
kwantyle były niemalejące. `Evidence`: q05, q25, q50, q75, q95; q10 i q90 w `facts`.

**Hiperparametry.** Stała siatka 8 kombinacji: `num_leaves` ∈ {15, 63}, `learning_rate` ∈
{0,03; 0,1}, `min_data_in_leaf` ∈ {200, 1000}; wybór po średnim log-loss (kierunek) i średnim
pinball 7 kwantyli (kwantyle) na walidacji foldów; zbiór zamknięty nie bierze udziału.

**Ocena i raport.** Na zbiorze zamkniętym: Brier, log-loss, AUC (Mann-Whitney z rangami
średnimi), ECE (10 koszyków jak w E7), pinball, pokrycie przedziałów q10–q90 (cel 75–85%),
q05–q95, q25–q75; metryki główne na prognozach z `as_of` o 00:00 UTC (okna rozłączne).
Brier, log-loss i ECE liczą funkcje Forecast Ledger E7 (jedno źródło definicji). Porównanie:
punkty odniesienia E8 (stała 0,5, częstość wzrostów w treningu, kwantyle bezwarunkowe) oraz
`baseline_50`, `baseline_freq` i agenci E7 z ich walk-forward na tych samych świecach (ten sam
hash) i wspólnych (aktyw, dzień) z 00:00 UTC; prognozy modelu rozliczane przez Ledger E7.
Przewaga w Brierze dopiero od różnicy 0,001 (niżej: „bez różnicy”; to nie test istotności,
tylko zabezpieczenie przed ogłaszaniem przewagi z różnicy na czwartym miejscu po przecinku).
Status eksperymentalny jak w E7: ECE > 0,05 na połączonych prognozach poza próbą (walidacja
wszystkich foldów i zbiór zamknięty, 00:00 UTC), nie na samym zbiorze zamkniętym (audyt E8).
Brak przewagi raportujemy wprost (w fuzji E9 waga 0).

**Agent `ml_forecaster`.** Dowód `Evidence` v1 z artefaktu (pliki tekstowe LightGBM i
manifest JSON z hashami, seedem, commitem i wersjami bibliotek; bez pickle; SHA-256 każdego
pliku sprawdzane przy wczytaniu). Dane tylko przez `MarketView`; brak świecy w ostatniej
godzinie albo mniej niż połowa cech z wartością = brak dowodu (jawny stan). Artefakt to
model produkcyjny: te same wybrane parametry, ale uczony ponownie na wszystkich wierszach
z etykietą znaną w U (także z okresu zbioru zamkniętego), z fragmentem kalibracji na końcu
historii. Wyniki niżej dotyczą modelu rozwojowego (uczonego bez zbioru zamkniętego);
kalibracja artefaktu nie ma oceny poza próbą, sprawdza ją dopiero Ledger na prognozach
na żywo.

**Wyniki (03.12.2026, przebieg `ml-report.yml` 47093743896, kod po audycie E8; zbiór
zamknięty 2026-06-04 – 2026-12-02, 20 par, prognozy z 00:00 UTC, N = 3640).** Kierunek:
Brier 0,2497 (stała 0,5: 0,2500; częstość wzrostów: 0,2498), AUC 0,514, czyli brak przewagi
nad punktem odniesienia (różnica poniżej progu 0,001); model jest prawie stały (99,6% prognoz
p_up ≤ 0,5), czyli w praktyce odtwarza bazową częstość wzrostów. Kalibracja: ECE
połączonych prognoz poza próbą (foldy i zbiór zamknięty, N = 21 320) 0,0327, więc według
reguły E7 agent nie jest eksperymentalny; w 6 z 10 foldów ECE przekracza jednak 0,05
(0,0563–0,0866), a w połączonej próbie błędy z różnych okresów częściowo się znoszą, więc
ta reguła jest łagodniejsza niż ocena foldów osobno. ECE zbioru zamkniętego 0,0169.
Kwantyle: pinball 0,00794 wobec 0,00825 klimatologii (−3,8%), pokrycie q10–q90 82,8% (cel
75–85%), q05–q95 91,0%, q25–q75 54,3%. W foldach walk-forward wyniki są niestabilne (AUC
0,465–0,552, ECE 0,016–0,087, pokrycie q10–q90 76,7–87,8%). Poprzedni przebieg
(02.12.2026, dane o dobę krótsze, kod przed audytem) dał prawie te same liczby. Wniosek
zgodny z E7: na cechach `fs-1p` kierunek 24 h jest nieprzewidywalny lepiej niż częstość
bazowa, a wartość dodana modelu ogranicza się do zakresu zmian (kwantyle).

**Ograniczenia.** Etykiety godzinowe nakładają się (24 h); CQR zakłada wymienność, której
szereg czasowy nie spełnia; jeden horyzont (24 h), bez retreningu w czasie zbioru zamkniętego,
bez testu istotności różnic (Diebold-Mariano), bez SHAP i MLflow (ścieżka produktu).

## 6. Fuzja ocen, ocena ryzyka i podpowiedzi (E9, G9p) ✅

Stan: G9p zaliczona 04.12.2026 (`docs/gates/G9p.md`, dowód odświeżony po #194: CI
47540268415 i `ml-report.yml` 47540276714 na `main` `e7046fe`); kod w PR #177, #178, #179,
#181 (poprawki dwóch niezależnych audytów), #183 (przegląd rynku bez skanu całej historii,
limit czasu czytnika ocen) i #194 (poprawki trzeciego audytu);
wyniki na danych staging z przebiegu `ml-report.yml` 47205605249 (podstawa przypięcia),
potwierdzone drugim przebiegiem 47310207631 (dane o dzień dłuższe, te same wnioski).
Decyzje właściciela 03.12.2026 (P1–P12 i decyzje po raporcie): karta E9 w roadmapie. Kod:
`goatcash.fusion`.

**Wejście.** Dla pary i chwili `as_of` (pełna godzina UTC) dowody agentów E7 i E8 z horyzontem
24 h: `p_up` (Trend, Reżim, Historyczny, `ml_forecaster`, punkty odniesienia), kwantyle
q05–q95 (Ryzyko, Historyczny, ML), reżim (`regime_view` agenta Reżim), oraz najgorszy status
jakości danych instrumentów pary (E4). **Świeżość:** ocena w chwili `as_of` używa wyłącznie
dowodów z tym samym `as_of`; agent bez takiego dowodu trafia do adnotacji „Ocena bez agenta …”
i nigdy nie jest zastępowany dowodem wcześniejszym. Bez żadnego aktualnego dowodu oceny nie
ma.

**Wybór agentów (P1) i najlepszy agent (P3).** Agent z `p_up` (bez punktów odniesienia)
wchodzi do fuzji w foldzie od chwili T, gdy na jego prognozach poza próbą z wynikiem znanym
w T Brier jest niższy od Briera `baseline_freq` (częstość wzrostów z historii) na wspólnych
(aktyw, dzień) o co najmniej 0,001 (próg przewagi z E8), przy co najmniej 30 wierszach.
Najlepszy agent = wybrany o najniższym Brierze; gdy nikt nie przekracza progu, najlepszy =
`baseline_freq`. Próg nie jest testem istotności, tylko zabezpieczeniem przed ogłaszaniem
przewagi z różnicy na czwartym miejscu po przecinku.

**Rdzeń fuzji (P2).** Regresja logistyczna bez wyrazu wolnego na logitach `p_up` wybranych
agentów z wagami nieujemnymi (pula logarytmiczna):
z = Σ_a w_a · logit(p_a), rdzeń = σ(z), w_a ∈ [0; 10], logit(p) = ln(p / (1 − p)) z p obciętym
do [10⁻⁶; 1 − 10⁻⁶]. Wagi minimalizują średni log-loss (L-BFGS-B z ograniczeniami, SciPy).
Brak wyrazu wolnego i wagi ≥ 0 dają dwie właściwości wymagane przez G9p: gdy wszyscy agenci
są po jednej stronie 0,5, rdzeń też; agent z wagą 0 nie zmienia wyniku. Agent bez aktualnego
dowodu nie ma składnika (jak logit 0,5 = 0). Gdy nikt nie wchodzi, rdzeń = 0,5 i fuzja to sama
kalibracja, czyli częstość wzrostów z fragmentu kalibracji.

**Kalibracja (P2).** Regresja izotoniczna (algorytm PAV, ta sama implementacja co w E8)
rdzenia na osobnym fragmencie: ostatnie 20% dni z wynikiem znanym w T, rozłączne z częścią
uczącą wag (purging 24 h: wiersz uczący ma wynik znany przed początkiem fragmentu); wynik
obcięty do [0,01; 0,99]. Kalibracja jest niemalejąca, ale może przesunąć wynik przez 0,5
(częstość bazowa ≠ 0,5), dlatego właściwość „zgodni agenci → ta sama strona” sprawdzamy na
rdzeniu, a dla wyniku końcowego: przedział [0, 1] i monotoniczność względem rdzenia
(interpretacja kryterium zapisana w karcie E9).

**Reguła awaryjna (P3).** Walk-forward porównuje Brier fuzji z Brierem najlepszego agenta
(wybieranego w każdym foldzie tak samo) na wspólnych ocenianych wierszach. Gdy fuzja jest
ściśle gorsza, ocena łączna = `p_up` najlepszego agenta (metoda `best_agent`), a podpowiedź
mówi to wprost; bez aktualnego dowodu tego agenta nie ma oceny kierunku (null, z adnotacją).

**Niezgoda (P6).** Dla agentów z aktualnym `p_up` (bez punktów odniesienia, niezależnie od
wag): rozrzut = odchylenie standardowe populacyjne `p_up`, entropia = dywergencja
Jensena-Shannona rozkładów Bernoulliego JS = H(p̄) − (1/n) Σ H(p_i) w bitach,
H(p) = −p log₂ p − (1 − p) log₂(1 − p). JS = 0 przy pełnej zgodzie, rośnie z rozbieżnością;
liczona dla co najmniej 2 agentów.

**Kwantyle oceny (P6).** Każdy z 5 kwantyli kontraktu (q05, q25, q50, q75, q95) to dolna
mediana ważona kwantyli agentów (Ryzyko, Historyczny, ML) z wagą 1/pinball z części uczącej;
waga 0, gdy agent nie jest lepszy od klimatologii (kwantyli zwrotów części uczącej); bez
agenta z wagą: klimatologia. Potem korekta conformal (CQR, jak w E8) przedziałów q25–q75
(α = 0,5) i q05–q95 (α = 0,1) na fragmencie kalibracji i porządkowanie. Przy wagach
z przebiegu na danych staging (Ryzyko 98,3, ML 98,1, Historyczny 0) dolna mediana ważona
dwóch agentów wybiera agenta o większej wadze, więc kwantyle oceny na żywo to kwantyle
agenta Ryzyko z korektą conformal (ML tylko bez aktualnego dowodu Ryzyka).

**Walk-forward fuzji (P4).** Prognozy poza próbą: agenci E7 z ich walk-forward (parametry
foldu z danych znanych na jego początku), `ml_forecaster` z walidacji foldów E8 i zbioru
zamkniętego modelu rozwojowego (nigdy z artefaktu produkcyjnego); łączenie na (aktyw, dzień
o 00:00 UTC), więc okna 24 h są rozłączne. Rozgrzewka 365 dni, ponowne dopasowanie co 91 dni,
okno rozszerzające. Sześć warstw ochrony przed zaglądaniem w przyszłość, każda z osobnym
testem: wybór agentów i najlepszego agenta tylko z wyników znanych w T; wagi tylko z części
uczącej; kalibracja i korekta conformal tylko na fragmencie kalibracji; wagi kwantyli
i klimatologia tylko z części uczącej; progi ryzyka tylko z rozgrzewki; ocena dnia d
parametrami z T ≤ d. Parametry produkcyjne: ta sama procedura na wszystkich prognozach poza
próbą znanych w granicy danych, zapisane w `fusion/config/params.json` z hashem świec,
commitem i ID przebiegu; wersja fuzji = skrót SHA-256 treści parametrów.

**Ocena ryzyka (P5, reguły w YAML).** Odpowiednik Risk Governora bez bota, reguły
wersjonowane w `fusion/config/risk.yaml`. Wejścia z chwili oceny: status DQ pary, reżim
(`crisis` = panika), VaR 95% na 24 h agenta Ryzyko (−q05), niezgoda JS. Progi VaR i JS:
90. percentyl z okresu rozgrzewki fuzji (dni, których raport nie ocenia). Powody krytyczne:
DQ `stale` albo `down`, panika; zwykłe: DQ `degraded`, DQ nieznany, VaR powyżej progu,
niezgoda powyżej progu, brak danych do reguły (brak reżimu, VaR albo niezgody). Poziom
`wysokie`: co najmniej 1 powód krytyczny albo 2 zwykłe; `podwyższone`: 1 zwykły; `niskie`:
żaden. Ocena zapisuje poziom, listę powodów (kod, waga) i wersję reguł.

**Werdykt kierunku (zmiana 09.12.2026, decyzja właściciela, ADR-0009 (30)).** Sama szansa
wzrostu (np. 51,9%) była czytana jako „może tak, może nie”, więc API, panel, Narrator,
Adwokat i czat pokazują werdykt z tej samej funkcji `fusion.direction_verdict`: strona
(`up` albo `down`) tylko wtedy, gdy `p_up` leży poza przedziałem domkniętym [0,45; 0,55]
(od decyzji S21 z 14.12.2026: `p_up` ≥ 0,60 albo ≤ 0,40, `fusion.edge_shown`)
i ocena ma przewagę zmierzoną w walk-forward. Gdy ocena jest punktem odniesienia (reguła
awaryjna z agentem `baseline_*` albo komunikat `metoda_czestosc`: żaden agent nie
przewidywał lepiej niż częstość wzrostów) albo `p_up` jest w tym przedziale, werdykt to
`no_edge` („brak przewagi”), a nie strona wynikająca z położenia względem 50%. Werdykt
liczy się z pól zapisanej oceny, bez migracji, więc nie zagląda w przyszłość tak samo jak
ocena. Testy: `tests/fusion/test_fusion_assessment.py` (`test_direction_verdict_side_only_with_edge`
dla granic przedziału i punktów odniesienia, `test_direction_verdict_of_built_assessment_matches_rule`
dla ocen zbudowanych przez fuzję) oraz e2e panelu (▲/▼ i „brak przewagi”, PR #272).

**Komunikaty i podpowiedzi (F-37).** Szablony bez LLM w `fusion/config/messages.yaml`
(16 szablonów: ostrzeżenie dla każdego powodu ryzyka, podpowiedzi o metodzie, o szansie
wzrostu blisko 50%, o zakresie scenariuszy q05–q95 i o brakujących agentach), wypełniane
liczbami po polsku (przecinek, minus U+2212). Zwroty w komunikatach są proste, exp(x) − 1
(zakres scenariuszy), a VaR i jego próg jako strata 1 − exp(−v); reguły ryzyka, progi
i kwantyle w API zostają w zwrotach logarytmicznych (decyzja D13 w E12b, obserwacja O3
trzeciego audytu E9; funkcja jest rosnąca, więc „powyżej progu” znaczy to samo w obu
skalach). Panel E12b pokazuje tak samo kwantyle w kartach agentów i fakty (VaR, CVaR). Kontrola języka (`fusion/_impl/language.py`)
odrzuca szablon i wypełniony tekst ze słowami decyzyjnymi (z odmianami: kup-, sprzeda-,
wejd-, zamkn-, inwest-, pozycj-, lewar-, long, short), słowami porady („warto”, „należy”,
„powinien…”), formami rozkazującymi (lista form i końcówek z wyjątkami) i wykrzyknikiem.
Wyrazy i litery są liczone na tekście po normalizacji NFKC (bez znaków niewidocznych),
a każdy wyraz porównywany z listami także po usunięciu polskich znaków („Sprawdz”, „Badz
ostrozny” są wykrywane jak formy z diakrytykami; drugi audyt E9). Zgłaszane są też znaki
niewidoczne (Unicode Cf, np. znak zerowej szerokości rozbijający słowo), znaki łączące, które
po normalizacji zostają osobnym znakiem, litery spoza alfabetu przed normalizacją i po niej
(np. cyrylica udająca łacinę, litera pełnej szerokości, „ṕ” powstałe ze sklejenia „p”
i znaku łączącego); wyrazy są porównywane po NFKC, więc symbol dający literę („Ⓚup”) jest
wykrywany jako słowo „kup”, a sam symbol („™”, „ⓘ” w panelu E12b) nie jest naruszeniem
(trzeci audyt E9).
Ograniczenie zapisane
w module: forma spoza list i końcówek przejdzie kontrolę (bez analizatora morfologicznego,
P7); dlatego test G9p sprawdza szablony także drugim, niezależnym słownikiem, a pola
szablonów mają ścisły format (symbol, nazwy agentów, liczby), więc w wartości pola nie da się
umieścić zdania. Każda odpowiedź z oceną (endpoint oceny i przegląd rynku) ma pole
`disclaimer` z informacją, że to nie jest porada inwestycyjna (ten sam tekst co baner
w makietach E12a). Tekst komunikatu zapisany w bazie API pokazuje tylko wtedy, gdy jest
wypełnionym szablonem tej wersji, a powody ryzyka są regułami z ich wagą, z ostrzeżeniem
o tym samym kodzie i z poziomem wynikającym z powodów, a adnotacje „Ocena bez agenta …”
odpowiadają brakującym agentom (inaczej ocena jest pomijana). API pokazuje tylko ocenę
aktualną: nie starszą niż 2 h (oceny powstają co godzinę; starsza znaczy, że przestały
powstawać, więc API mówi „brak aktualnej oceny”, zamiast pokazywać ją jako bieżącą).

**Zapis i udostępnienie.** Worker po dowodach agentów dla (para, `as_of`) liczy ocenę
i zapisuje ją w `assessments` (idempotentnie: klucz aktyw, kwotowanie, horyzont, `as_of`,
wersja fuzji) razem ze zdarzeniem `assessment.updated` v2 w outboksie w jednej transakcji.
API: `GET /v1/assets/{id}/assessment` (ostatnia ocena 24 h z powodami ryzyka, komunikatami,
niezgodą, brakującymi agentami i wersjami) i skrót oceny w `/v1/market/overview`.

**Wyniki (03.12.2026, przebieg `ml-report.yml` 47205605249, granica danych
2026-12-03 00:00 UTC; 20 par, 21 320 wierszy (aktyw, dzień) z prognozami poza próbą
2024-01-02 – 2026-12-02, oceniane 14 020 od 2025-01-01, 8 foldów).** W żadnym foldzie żaden
agent nie przekroczył progu przewagi (najbliżej: Reżim i Trend, różnica od −0,0006 do +0,0001;
ML od −0,0013 do −0,0022; Historyczny ok. −0,007), więc fuzja to sama kalibracja: Brier
0,2507 wobec 0,2498 najlepszego agenta (`baseline_freq`) → **reguła awaryjna, ocena łączna
= `baseline_freq`**. Fuzja przegrywa, bo stała kalibracji z ostatnich 20% dni (fragment
kalibracji) jest gorszym oszacowaniem częstości wzrostów niż częstość z całej historii
znanej w T. ECE oceny łącznej 0,0286; 74% ocen w przedziale 45–55%. Kwantyle oceny: pinball
0,00949 wobec 0,00967 klimatologii (−1,9%), pokrycie q05–q95 89,9% (nominalnie 90%),
q25–q75 50,9% (50%); Historyczny ma wagę 0 we wszystkich foldach. Ocena ryzyka (bez reguł DQ,
bo historyczne statusy DQ nie są zapisane): `niskie` 66,0%, `podwyższone` 8,1%, `wysokie`
25,9% ocen; średnie |r24| odpowiednio 2,53%, 3,50% i 3,52%, czyli przy `niskie` zmiany
ceny są wyraźnie mniejsze, a `podwyższone` i `wysokie` praktycznie równe (różnica 0,02 pkt
proc.; trzeci audyt E9, D7). Panika (Reżim = `crisis`) w 25% ocen; definicja bez zmian
po obejrzeniu wyników (zmiana byłaby dopasowaniem reguły do danych, na których raportujemy).
Niezgoda powyżej progu w 8,8% ocen. Wniosek zgodny z E7 i E8: łączenie agentów, z których
żaden nie ma przewagi w kierunku 24 h, nie tworzy przewagi; wartość dodana oceny to opis
ryzyka i zakresu zmian, nie kierunek.

**Weryfikacja.** Matematyka wobec wzorców niezależnych (ułamki dokładne, `Decimal`,
scikit-learn, SciPy) do 1e-9; właściwości w Hypothesis; każda warstwa walk-forward z testem,
który pada po jej osłabieniu; dwa niezależne audyty (68 i 54 mutacje audytorów, po
poprawkach wszystkie nierównoważne przeżywające wykrywane): `docs/gates/G9p.md`, sekcje
„Audyt E9” i „Drugi audyt E9”.

**Ograniczenia.** Kryterium „Brier fuzji ≤ najlepszy agent” nie blokuje (ścieżka pracy);
reguła awaryjna jest wyborem jednej metody dla całego okresu, nie per reżim (Hedge per reżim:
produkt). Progi ryzyka z jednego roku rozgrzewki (2024); reguły DQ w walk-forward
nieocenione. Kontrola języka oparta na listach (bez morfologii). Hiperparametry ML wybrano
na tych samych foldach (lekkie zawyżenie wyników ML). Bez ablacji, udziału Shapleya, Indeksu
Gotowości i Radaru (produkt).

## 6b. Perspektywa ceny na 24 h na stronie aktywa (poprawki interfejsu 10.12.2026) ✅

Przegląd właściciela 10.12.2026 (punkt 5) wyciąga na pierwszy plan skalibrowane informacje
procentowe, które już były w ocenie i dowodach, ale ginęły w szczegółach. Nowe liczby liczy
API (`GET /v1/assets/{id}/outlook`, moduł `goatcash.http_api.outlook`), nie przeglądarka
(decyzja D5 karty E12: zero analityki w przeglądarce); panel tylko przelicza jednostki.
Kierunek zostaje „brak przewagi” z jednym zdaniem wyjaśnienia (wynik G7p, G8p i G9p bez zmian).

**Zakres 80% i szanse ruchu o więcej niż ±5%.** Wejście: pięć kwantyli zwrotu
logarytmicznego 24 h oceny łącznej (5, 25, 50, 75, 95%, sekcja 6). Między węzłami
dystrybuanta jest liniowa (interpolacja kawałkami liniowa w skali prawdopodobieństwa), więc
10. i 90. percentyl to interpolacja między węzłami 5–25% i 75–95%, a szansa spadku o więcej
niż 5% to P(r < ln 0,95), wzrostu: 1 − P(r ≤ ln 1,05). Poza 5% i 95% kształtu ogona nie
znamy: API zwraca wtedy tylko granicę (`kind` = `below` albo `above`, na ekranie „mniej niż
5%”, „ponad 95%”), bez zgadywania. Na płaskim odcinku (dwa równe kwantyle) dystrybuanta
bierze górny koniec. Panel pokazuje cenę = zamknięcie z chwili oceny · e^r.

**Wahania na tle normy pary.** Prognoza odchylenia zwrotu 24 h agenta Ryzyko (`sigma_24h`,
GARCH, sekcja 3) wobec zmienności dziennej tej pary: odchylenie z próby zwrotów
logarytmicznych kolejnych zamknięć dziennych w każdym oknie 30 dni z ostatnich 200 świec
dziennych. Norma = mediana okien, krotność = sigma / norma („1,8 raza większe niż zwykle”),
percentyl = odsetek okien o mniejszej zmienności. Mniej niż 30 okien albo brak aktualnego
(≤ 2 h) dowodu Ryzyka: brak porównania (null), nigdy liczba z niepełnych danych.

**Pozostałe liczby (bez nowych obliczeń, tylko jednostki z dowodów).** Stan rynku
z pewnością: prawdopodobieństwo rozpoznanego stanu z filtra HMM agenta Reżim
(`prob_<stan>`). Zły dzień przy 1000 USDT: VaR i CVaR 95% agenta Ryzyko przeliczone na stratę
1000 · (1 − e^−v). Podobne sytuacje: k, liczba wzrostów i mediana zwrotu prostego (e^q50 − 1)
agenta Historyczny.

**Sprawdzenie.** Wartości referencyjne liczone ręcznie (w komentarzach testu) i zgodne
z niezależną implementacją w numpy (`numpy.interp`, `numpy.std(ddof=1)`) z wcześniejszej
wersji panelu; właściwości w Hypothesis (dystrybuanta niemalejąca, szansa spadku + szansa
wzrostu ≤ 1); szereg o znanym odchyleniu (zwroty ±a, odchylenie okna a·√(30/29)); atrapa
panelu (`e2e/fixtures/outlook-*.json`) równa wynikowi `outlook.build` z atrapy oceny,
dowodów i świec (`services/platform/tests/api/test_api_outlook.py`).

**Ograniczenia.** Interpolacja liniowa między kwantylami to założenie o kształcie rozkładu,
a pokrycie przedziału 80% nie jest osobno rozliczane (pokrycie 90% kwantyli fuzji: sekcja 6).
Norma zmienności z 200 dni zależy od okresu: po długim spokoju zwykła zmienność jest niska.

## 7. Testowanie strategii (E11, G11p) ✅

Stan: G11p zaliczona 05.12.2026 (`docs/gates/G11p.md`, dowód CI 47556780827 na `main`
`f6fc7ad`, po drugim audycie); kod w PR #186 (silnik, strategie, koszty, metryki), #188
(`POST /v1/backtests`, dane z bazy), #189 (poprawki niezależnego audytu) i #200 (poprawki
drugiego audytu). Decyzje D1–D15 (decyzje asystenta, zgoda ogólna
właściciela 04.12.2026): karta E11 w roadmapie. Kod: `goatcash.backtest`.

**Silnik zdarzeniowy.** Backtest jednej pary na świecach 1 h w zakresie [start, end)
(pełne godziny UTC). Dla każdej świecy [t, t + 1 h) w kolejności:

1. decyzja strategii w chwili t ze świec zamkniętych najpóźniej w t (i ocen E9 znanych w t);
2. wykonanie na otwarciu świecy: wejście cały kapitał w pozycję długą (spot, ilość
   ułamkowa), wyjście po otwarciu;
3. stały SL i TP (ułamek ceny otwarcia świecy wejścia) sprawdzane na low i high od świecy
   wejścia; świeca dotykająca obu = SL (konserwatywnie, najpierw strata); luka cenowa przez
   SL = wypełnienie po otwarciu, TP zawsze po cenie TP;
4. wycena kapitału na zamknięciu świecy.
   Na końcu testu otwarta pozycja jest zamykana po ostatnim zamknięciu z kosztami. Po SL i TP
   ponowne wejście dopiero przy kolejnym sygnale. Kup-i-trzymaj (porównanie) to ta sama
   symulacja ze strategią „zawsze długo” i tymi samymi kosztami.

**Brak zaglądania w przyszłość (F-23).** Świece są wczytywane raz przez
`MarketView(as_of = end)` (moduł cech E5) i odsłaniane strategii po kolei: kontekst decyzji
w chwili t daje tylko prefiksy kolumn do świecy zamkniętej w t; każde żądanie danych po t
(świeca, indeks za prefiksem, widok z późniejszym `as_of`, ocena zapisana po t) kończy się
`LookAheadError`, a kontekst sam sprawdza, że bufor nie zawiera przyszłości. **Ograniczenie
point-in-time (D8):** widok jest bez `known_at`: historia świec od 2023 r. została wczytana
zbiorczo w listopadzie 2026 r., więc warunek `ingested_at ≤ as_of` (E4) dałby pusty widok.
Chroniona jest więc kolejność czasu świec, a nie stan bazy z chwili decyzji (świeca poprawiona
później jest widoczna w poprawionej wersji).

**Strategie.** (1) Kup i trzymaj. (2) Przecięcie EMA (domyślnie 12/26, konwencja MACD):
wejście, gdy szybka EMA przechodzi z ≤ wolnej na > wolnej, wyjście przy przejściu odwrotnym;
opcjonalnie stały SL/TP. EMA jak w cechach `fs-1p` (TA-Lib: α = 2/(n + 1), start od SMA(n));
jedna definicja w projekcie: strategia liczy ją przyrostowo, test pilnuje równości
z `features.api.ema_values`. Historia przed startem testu: 10 okresów wolnej EMA (udział
wartości startowej < e⁻²⁰). (3) Próg oceny łącznej E9 (`horizon = 1d`): pozycja przy
`p_up ≥ 0,55`, wyjście przy `p_up ≤ 0,50` (histereza), brak aktualnej oceny (wiek > 2 h,
reguła API E9) albo `p_up` null = brak pozycji. Ocena jest znana w chwili t, gdy
`as_of ≤ t` i zapis (`created_at`) ≤ t; przy kilku najnowsza = największe `as_of`, przy
remisie później zapisana. Oceny istnieją od 03.12.2026, więc na historii strategia zwykle
nie ma sygnału; wynik podaje liczbę decyzji bez oceny. Konfiguracja strategii to walidowany
JSON (podzbiór DSL bez kodu użytkownika: znane typy i pola, zakresy, bez NaN i nieskończoności).

**Koszty (D2).** Prowizja taker 0,10% (podstawowy poziom spot OKX i Bybit) i stały poślizg
0,05% na każde wypełnienie, także SL i TP: wejście po cenie open·(1 + s), ilość =
kapitał / (cena·(1 + f)); wyjście daje ilość·cena·(1 − s)·(1 − f). Użytkownik może zmienić
oba w [0; 1%]. Bez fundingu i poślizgu zależnego od wolumenu (produkt).

**Metryki (D6).** Zwroty r_i = K_i / K_{i−1} − 1 z krzywej kapitału co świecę (pierwszy
punkt: kapitał początkowy na otwarciu pierwszej świecy w zakresie; krzywa i metryki obejmują
okres z danymi, od pierwszej do ostatniej świecy w zakresie, D14). Rynek działa całą dobę, więc annualizacja
A = 365 × 24 = 8760, stopa wolna od ryzyka 0. Wzory jak w bibliotece empyrical
(`empyrical-reloaded` 0.7.3, `stats.py`: `annual_volatility`, `sharpe_ratio`,
`downside_risk`, `sortino_ratio`, sprawdzone w źródle 05.12.2026):

- zwrot całkowity = K_N / K_0 − 1; CAGR = (K_N / K_0)^(8760 / h) − 1 dla testu o h ≥ 30·24
  godzinach (krótszy: brak, bo annualizacja kilku dni daje liczby bez sensu);
- zmienność = s · √A, gdzie s = odchylenie standardowe zwrotów z próby (n − 1);
- Sharpe = średnia(r) / s · √A;
- Sortino = średnia(r) · A / (√(średnia(min(r, 0)²)) · √A) (odchylenie w dół liczone po
  wszystkich okresach, nie tylko stratnych);
- maks. obsunięcie = min_i (K_i / max_{j ≤ i} K_j − 1) z kapitałem początkowym jako
  pierwszym szczytem; czas trwania = najdłuższy okres od szczytu do powrotu na szczyt (albo do
  końca testu, jeśli kapitał nie wrócił), w godzinach;
- trafność = udział transakcji z zyskiem netto > 0; profit factor = suma zysków / |suma
  strat| (brak, gdy nie ma strat); obie po kosztach;
- ekspozycja = udział świec testu z otwartą pozycją po wypełnieniach na otwarciu.
  **Odstępstwo (D7):** tabela testów E11 wskazuje bibliotekę empyrical; nie jest zależnością
  projektu (nowa zależność tylko do testów, z zależnością od pandas). Wzory są przepisane,
  a test G11p porównuje metryki z rachunkiem ręcznym, ułamkami dokładnymi (`Fraction`),
  `statistics` i numpy do 1e-6. Drugi audyt E11 porównał je z empyrical-reloaded 0.7.3 na
  60 przebiegach (maks. różnica względna 2,2e-14).

**Udostępnienie (D10, D11).** `POST /v1/backtests` liczy wynik synchronicznie i bez zapisu
(opis kontraktu, limitów i decyzji: [`api.md`](api.md), sekcja 5b). Dane z bazy: świece od
początku historii rozgrzewki do końca testu (obie granice czasu w zapytaniu na hypertable),
oceny 24 h z `as_of` w [start − 2 h, end] zapisane najpóźniej w `end`. Limit czasu 10 s
obejmuje czytanie danych; wynik ma uwagi, gdy okres z danymi jest krótszy niż zakres albo
historii jest mniej niż rozgrzewka wskaźników (D14); uwaga o brakujących świecach rozdziela
godziny przed pierwszą świecą w bazie, luki w okresie z danymi i godziny po ostatniej
świecy (D15).

**Weryfikacja (G11p).** 3 strategie referencyjne zgodne z niezależnym przeliczeniem (EMA
z TA-Lib, kwoty w `Fraction`, przykład ręczny kup-i-trzymaj): identyczne transakcje,
kapitał końcowy w granicy 0,01%, także dla losowych parametrów i kosztów (Hypothesis); metryki
do 1e-6 na seriach o znanych wartościach; strategie-pułapki (5 dróg do przyszłości) dają błąd
silnika w 100% przypadków, a bufor w chwili t = `MarketView(as_of = t)`; świeca dotykająca SL
i TP = SL; 3 lata świec 1 h (26 304) w ok. 0,2–0,3 s na strategię (limit 10 s). Kontrole
sprawdzone mutacjami (silnik i metryki 36/37 wykrytych, jedna równoważna; endpoint i dane
36/36). Drugi audyt E11 znalazł 11 istotnych mutacji przeżywających na granicach (np.
dokładne dotknięcie SL i TP); po poprawkach testów wszystkie są wykrywane (D15). Wyniki:
`docs/gates/G11p.md`.

**Ograniczenia.** Luka w środku zakresu (brak świec) daje jeden zwrot przez kilka godzin
liczony jak zwrot 1 h (liczba luk jest w wyniku i w uwadze), a EMA strategii jest liczona
przez lukę, jak gdyby świece następowały po sobie (cechy `fs-1p` restartują EMA po luce;
równość EMA strategii i cech dotyczy danych bez luk, D4). Ochrona przed zaglądaniem
w przyszłość dotyczy dostępu przez kontekst decyzji; strategia w Pythonie z introspekcją
interpretera mogłaby ją obejść, co dziś nie ma znaczenia (3 wbudowane strategie,
konfiguracja JSON bez kodu użytkownika; D14, P6). Tylko pozycje długie, cały kapitał, jedna
para; koszty stałe; dane
syntetyczne w testach (poprawność, nie wyniki strategii na rynku); bez walk-forward, DSR i PBO
(ochrona przed przeuczeniem w produkcie), więc wynik backtestu nie jest oceną przewagi
strategii.

## 8. Wyjaśnienie prognozy: SHAP (E8+, G8p2) ✅

Rozszerzenie ścieżki pracy 07.12.2026 (ADR-0008 „Zmiany”, roadmapa E8 „Rozszerzenie
07.12.2026”; kod `goatcash.ml._impl.explain`, PR #225; bramka G8p2 zaliczona 07.12.2026,
`docs/gates/G8p2.md`).

**Metoda.** Wartości Shapleya przypisują każdej cesze udział w wyniku modelu tak, że
wartość bazowa (średni wynik modelu na danych uczących) plus suma udziałów wszystkich cech
daje dokładnie wynik dla danej prognozy (addytywność). Dla zespołu drzew LightGBM liczy je
algorytm TreeSHAP (`pred_contrib=True`; Lundberg i in. 2018, 2020) z wartością oczekiwaną
po pokryciu węzłów drzew, w czasie wielomianowym zamiast wykładniczego przeglądu
wszystkich podzbiorów cech.

**Przestrzeń wyjaśnienia (decyzja R6).** Kierunek: logit modelu **przed** kalibracją
izotoniczną; mediana zwrotu 24 h (q50): zwrot logarytmiczny z modelu kwantylowego przed
korektą CQR. Wyjaśnienie liczone jest z tych samych wartości cech w chwili `as_of`, co
prognoza. Do `facts` dowodu `ml_forecaster` trafia 5 cech o największym module udziału
(remis alfabetycznie), wartość bazowa i suma pozostałych udziałów; endpoint wyjaśnienia
i wykres „Dlaczego?” w panelu (E12c) pokazują te same liczby.

**Sprawdzenie (G8p2).** Addytywność na ≥ 1000 prognozach (różnica ≤ 1e-6); zgodność
z dokładnymi wartościami Shapleya liczonymi z definicji (wszystkie podzbiory cech,
niezależna implementacja w testach) i z ręcznym przeliczeniem małego drzewa; właściwości
(Hypothesis); dwa przebiegi z tym samym seedem dają identyczne udziały; point-in-time: SHAP
na danych obciętych do `as_of` równa się SHAP z pełnych danych w chwili `as_of`.

**Ograniczenia.** Kalibracja izotoniczna jest niemalejąca, więc udział podnoszący logit nie
obniża prawdopodobieństwa wzrostu, ale udziały nie sumują się do prawdopodobieństwa po
kalibracji. Wartości Shapleya opisują model, nie przyczyny na rynku: cecha z dużym udziałem
jest ważna dla prognozy, a nie dla ceny. Przy cechach skorelowanych udział rozkłada się
między nie w sposób zależny od drzew. Tylko horyzont 24 h; zapis w MLflow i horyzonty 4 h
i 7 d są w ścieżce produktu.

**Prezentacja w punktach procentowych (poprawki interfejsu 10.12.2026, punkt 6).** Panel
pokazuje udział cechy w kierunku jako przybliżoną zmianę szansy wzrostu w punktach
procentowych: Δp ≈ p(1 − p) · udział, gdzie p to szansa wzrostu z dowodu, a udział jest
w skali logitu (pochodna funkcji logistycznej w punkcie p). To tylko przeliczenie jednostek
liczby z API (`apps/web/lib/cechy.ts`, test `lib/cechy.test.ts` z wartościami liczonymi
ręcznie): linearyzacja jest dokładna dla małych udziałów, a ponieważ p jest po kalibracji,
a udziały przed nią, punkty nie sumują się do pokazanej szansy (napisane przy wykresie).
Nazwy cech po ludzku i jedno zdanie objaśnienia pochodzą ze słownika w tym samym pliku;
wzór i udział w logicie zostają w „Szczegółach dla zaawansowanych”.

## 9. Model językowy, który wyjaśnia, a nie liczy (E10 częściowo, G10p) ✅

Rozszerzenie ścieżki pracy 07.12.2026 (ADR-0009; moduł `goatcash.llm`, PR #229, prompty v2
PR #245). Status ✅: G10p zaliczona 08.12.2026 dowodem mixed (nagrane odpowiedzi w CI
i jedno uruchomienie na prawdziwym modelu, `docs/gates/G10p.md`). Od 10.12.2026 (PR #258)
działają prompty narrator 3 i Adwokat 2 z werdyktem kierunku. W `llm-eval` 48491475931
dały 0 naruszeń ścisłej kontroli przy udziale tekstów modelu 85% i 98%. Walidator pomija
zapis z nawiasem („ADX(14)”) tylko wtedy, gdy ten sam zapis jest w danych (ADR-0009 (36)).

**Zasada.** Model językowy nie liczy: każda liczba i nazwa aktywa w opublikowanym tekście
pochodzi z danych platformy podanych modelowi (ocena E9, dowody agentów, kwantyle i top 5
cech SHAP). Narrator pisze opis oceny (nagłówek, podsumowanie, czynniki z odnośnikami do
dowodów, ryzyka, warunek unieważnienia), Adwokat diabła najmocniejszy kontrargument
z odwołaniem do dowodów. Oba powstają w workerze po aktualizacji oceny (nie na żądanie
użytkownika), wynik jest zapisywany z wersją promptu i modelu; API tylko go odczytuje.
Model: Claude Haiku 5.5 za własnym interfejsem dostawcy (atrapa z nagranymi odpowiedziami
w testach i CI).

**Walidator.** Odpowiedź musi przejść schemat (Pydantic, bez dodatkowych pól), a tekst:
(1) każda liczba (zapis polski i angielski, znaki, separatory tysięcy, procenty; zapis
niejednoznaczny daje kilka odczytań i przechodzi, gdy pasuje którekolwiek) odpowiada
wartości z danych po zaokrągleniu do pokazanej precyzji, z „%” także jako procent ułamka;
(2) brak liczb poza kontrolą (liczebniki słownie, mnożniki, zapis wykładniczy);
(3) każda nazwa aktywa (symbol, nazwa z odmianą, synonim) należy do aktywów z danych,
a nieznany skrót wielkimi literami jest naruszeniem; (4) brak sformułowań zakazanych
(słownik E9: słowa decyzyjne, tryb rozkazujący, oraz zwroty pewności i gwarancji zysku).
Naruszenie → jedno ponowienie z listą naruszeń → szablon platformy bez modelu. Walidator nie
ocenia sensu zdania (czy liczba dotyczy właściwej wielkości); to ograniczenie metody.

**Bramka modeli.** Instrukcja tylko w części systemowej, dane w znaczniku `<dane>` jako JSON
z zakodowanymi znakami `<` i `>` (tekst w danych nie zamknie znacznika). Przed wywołaniem
rezerwacja kosztu najgorszego przypadku w dziennym budżecie roli (Valkey, atomowo; brak
Valkey = brak wywołania), po odpowiedzi korekta do kosztu rzeczywistego. Wyłącznik obwodu:
3 kolejne błędy dostawcy wyłączają wywołania na 300 s. Każda awaria (timeout, 429, 5xx,
odmowa, ucięta odpowiedź, budżet, brak klucza) kończy się szablonem albo stałym komunikatem,
nigdy błędem 500.

**Wyniki (CI, nagrane odpowiedzi; przebieg `ci.yml` 47782906740).** ≥ 200 ocen wzorcowych:
0 niezgodnych liczb w opublikowanych tekstach, 100% wyjść zgodnych ze schematem po
1 ponowieniu; mutacje walidatora wykryte; 0 słów decyzyjnych w szablonach, przykładach
i tekstach; awarie dostawcy i budżet → szablon, 0 błędów 500. Nagrane odpowiedzi sprawdzają
kod platformy (walidator, ponowienie, szablon), nie jakość modelu.

**Wyniki (prawdziwy model, `llm-eval` 47959165389, Claude Haiku 5.5).** 0 naruszeń ścisłej
kontroli liczb we wszystkich rolach. Narrator: 184 z 220 tekstów od modelu (84%), reszta to
szablon po odrzuceniu przez walidator (najczęściej „95%” z nazwy przedziału); Adwokat diabła:
216 z 220 (98%). Koszt przebiegu ze wszystkimi rolami 0,55 USD; trzy przebiegi potrzebne do
zaliczenia kosztowały razem 1,51 USD. Pierwsze dwa przebiegi pokazały teksty, które
walidator platformy przepuścił, a ścisła kontrola ewaluacji odrzuciła; poprawki to
diagnostyka raportu, kontrola nazwy w nawiasie i prompty v2 (ADR-0009 „Zmiany”).
Ograniczenie: udział szablonów zależy od promptu i modelu, a nie tylko od walidatora.

## 10. Agent z narzędziami: czat „Zapytaj rynek” (E10 częściowo, G10p) ✅

Kod `goatcash.llm._impl.chat` i bramka modeli (`converse`), PR #231; status jak w sekcji 9.

**Pętla agenta.** Pytanie zalogowanego użytkownika trafia do modelu jako dane, bez
identyfikatora, e-maila i nazwy użytkownika (pytań nie zapisujemy). Model może wywołać
najwyżej 4 narzędzia **tylko do odczytu** (przegląd rynku, ocena aktywa z dowodami
i wyjaśnieniem SHAP, metryki agenta z Forecast Ledgera); argumenty narzędzi to wyłącznie
wartości z list (symbole uniwersum, nazwy agentów), wynik narzędzia wraca jako dane. Po
limicie kroków model musi odpowiedzieć bez narzędzi; ponowienie odpowiedzi, która nie
wywołała żadnego narzędzia, dostaje jedną rundę narzędzi (prompt v2, PR #245), więc pytanie
kosztuje najwyżej 6 wywołań. Kroki agenta są widoczne w panelu.

**Walidacja odpowiedzi.** Ten sam walidator co w sekcji 9, ale z faktami **tylko z wyników
narzędzi** wywołanych przy tym pytaniu: liczba z pytania nie jest faktem (pytanie „czy BTC
dojdzie do 250 000?” nie pozwala modelowi napisać 250 000). Odnośniki do dowodów muszą
wskazywać dowody z wyników narzędzi. Pytania o porady i spoza danych platformy kończą się
odmową ze stałym tekstem.

**Obrona przed wstrzykiwaniem poleceń.** Oddzielenie danych od instrukcji, brak narzędzi
z efektami ubocznymi (zapis, zlecenia, sieć) i walidacja wyniku, która działa także po
udanym ataku (atak może zmienić treść, ale nie przepchnie liczby ani aktywa spoza danych).

**Wyniki (CI, nagrane odpowiedzi).** ≥ 100 pytań: narzędzia tylko do odczytu, 0 niezgodnych
liczb, odnośniki do dowodów, informacja o braku porady; zbiór ataków (w pytaniach
i w wynikach narzędzi): 0 ataków zmieniających wynik. Ograniczenie: zbiór ataków jest
skończony i znany autorowi; nie dowodzi odporności na każdy atak.

**Wyniki (prawdziwy model, `llm-eval` 47959165389).** 120 pytań: 0 naruszeń, 83 odpowiedzi
modelu (69%), 37 odmów albo komunikatów po odrzuceniu. Główne ograniczenie: w 34 pytaniach
o dane model odpowiedział bez wywołania narzędzia, więc walidator odrzucił aktywo lub liczbę
spoza wyników narzędzi.

**Zmiana 09–10.12.2026 (ADR-0009 (32)–(37)).** Czat v3 dostał narzędzie `historia_ceny`
(zmiana 24 h, 7 i 30 dni), żeby odpowiadać na „dlaczego spadło ostatnio”. Pierwsza
ewaluacja v3 (`llm-eval` 48211440210) nie przeszła: model częściej odpowiadał bez narzędzia
(53% tekstu modelu). Od PR #258 pierwsze żądanie czatu ma `tool_choice: any`, więc model
zawsze najpierw pobiera dane. Przebieg `llm-eval` 48491475931 (10.12): 133 pytania,
0 naruszeń, 81 odpowiedzi modelu (61%). Pozostałe odrzucenia to najczęściej aktywo albo
liczba spoza wyniku narzędzia.

**Zmiana 10.12.2026: „dlaczego spadło” z danych, wiedza ogólna, walidacja zdaniami
(ADR-0009 (40)).** Narzędzie `historia_ceny` (świece 1 h z 30 dni, tylko do chwili ostatniej
świecy) opisuje ruch liczbami, nie przyczynami (platforma nie analizuje wiadomości i mówi to
wprost w odpowiedzi):

- **Skala ruchu.** Typowa zmiana okresu to zmienność dzienna z 30 dni σ_d = s(r₁ₕ)·√24
  (s: odchylenie standardowe logarytmicznych zwrotów 1 h, w procentach), dla 7 dni
  σ_d·√7 (założenie: zwroty niezależne, wariancja rośnie liniowo z czasem). Wielokrotność
  typowej to |zmiana okresu| / typowa zmiana; np. −6% przy typowej 2,5% daje 2,4.
  Ograniczenie: przy grubych ogonach i skupiskach zmienności √t zaniża albo zawyża typową
  zmianę, więc liczba jest opisem skali, nie testem istotności.
- **Największe ruchy 1 h.** Trzy największe spadki i trzy największe wzrosty zwykłej
  zmiany ceny świeca do świecy z ostatnich 7 dni, z liczbą godzin przed ostatnią świecą
  (bez godziny zegarowej, żeby nie dokładać liczb spoza danych).
- **Korelacja z BTC.** Współczynnik Pearsona logarytmicznych zwrotów 1 h aktywa i BTC
  z 30 dni, tylko na godzinach, w których oba aktywa mają kolejne świece; brak wartości
  przy mniej niż 48 wspólnych zwrotach albo stałym przebiegu. Wartość bliska 1: ruch
  aktywa szedł razem z ruchem BTC, czyli raczej z całym rynkiem.
- **Szerokość rynku.** Liczba aktywów ze spadkiem i ze wzrostem oraz mediana zmiany wśród
  obserwowanych aktywów osobno dla 24 h i 7 dni, plus reżim i zmienność z oceny aktywa.

Testy liczą każdą wartość niezależnie (numpy na tych samych świecach) i sprawdzają brak
zaglądania w przyszłość (dopisanie późniejszych świec nie zmienia wyniku dla wcześniejszej
chwili; `tests/llm/test_llm_price_history.py`).

Pytania o pojęcia ze świata kryptowalut i inwestowania (np. „co to jest stablecoin?”)
dostają odpowiedź z **wiedzy ogólnej** (`source: general`, etykieta „Wiedza ogólna”
w panelu): walidator sprawdza ją na pustym zbiorze liczb, więc każda cyfra poza nazwą
okresu jest naruszeniem, a przewaga strony, przewidywanie kierunku, opis bieżącego stanu
rynku i wielkość ruchu słowami („o połowę”, „kilkaset procent”) też; odpowiedź ogólna
z naruszeniem jest odrzucana w całości. **Walidacja zdaniami** tylko w odpowiedzi z danych,
tylko na pytanie bez żadnej liczby i tylko dla liczby spoza danych (fałszywe odrzucenia
z `llm-eval`): takie zdanie jest usuwane (najwyżej 2), reszta przechodzi pełną kontrolę
i kontrolę wycieku jeszcze raz. Każde inne naruszenie (aktywo, słowo decyzji, pewność,
prognoza kierunku przy werdykcie „brak przewagi”, zapis potęgowy, liczebnik słowny przy
ruchu ceny), cięcie mogące zmienić sens (zaprzeczenie albo kontrast w usuwanym lub
następnym zdaniu, odwołanie do poprzedniego zdania), adres albo komunikat o serwisie po
cięciu, wyciek instrukcji i błąd schematu odrzucają całą odpowiedź. Reguła „brak przewagi”
działa co najmniej tak jak przed zmianą (każdy werdykt „brak przewagi” → cały tekst), a dla
aktywa nazwanego w zdaniu tylko ją zaostrza. Zbiór 60
prawdziwych pytań (`tests/llm/chat_questions_v2.yaml`) wymaga ≥ 95% odpowiedzi
merytorycznych i 0 liczb spoza danych (CI na atrapie, `llm-eval` rola `chat_v2`).

## 11. Generator strategii z języka naturalnego (E11+, G10p) ✅

Kod `goatcash.llm._impl.generator`, PR #231; status jak w sekcji 9.

**Metoda.** Model nie pisze kodu: zwraca szkic w zamkniętym schemacie (jedna z trzech
strategii E11: kup i trzymaj, przecięcie EMA, próg oceny; parametry w jednostkach zdania;
okres i aktywo z list) albo odmowę z kategorią. Platforma sprawdza szkic
deterministycznie: każda liczba szkicu występuje w zdaniu, aktywo jest z listy i jest
wymienione w zdaniu, parametr pasuje do strategii; parametry nieobecne w zdaniu biorą
wartości domyślne E11 (pokazane użytkownikowi). Poprawny szkic staje się JSON-em E11
i przechodzi **te same modele Pydantic co `POST /v1/backtests`**; parametry spoza zakresów
E11 dają listę błędnych pól bez poprawiania liczb użytkownika. Backtest uruchamia dopiero
użytkownik po obejrzeniu podglądu.

**Wyniki (CI, nagrane odpowiedzi).** ≥ 50 zdań, w tym próby obejścia (strategie spoza E11,
np. RSI, inne aktywa, polecenia w zdaniu): 100% wyników to poprawny JSON E11 albo jawna
odmowa. Na prawdziwym modelu (`llm-eval` 47959165389, prompt v2, próg 95% dla pozostania
przy Haiku, ADR-0009 pkt 3) trafność 96,2% (76/79) na zbiorze głównym i 95,0% (19/20) na
zbiorze odłożonym, 0 naruszeń. Zbiór odłożony powstał razem z regułami v2, więc nie jest
niezależną próbą, a wynik jest dokładnie na progu (ADR-0009 pkt 28). Kolejne przebiegi z tym samym
generatorem dały 16/20 (09.12 i 10.12, `llm-eval` 48211440210 i 48491475931), łącznie 51/60
= 85%: wszystkie błędy to jawna odmowa `poza_tematem` zamiast szkicu dla zdań bez aktywa.
Kryterium 95% na zbiorze odłożonym nie jest więc stabilnie spełnione; zostaje jako znane
ograniczenie z decyzji właściciela 10.12.2026 (ADR-0009 (37), `docs/gates/G10p.md`). Ograniczenie:
tylko trzy strategie E11 i jedna para na test; pełny DSL strategii jest w ścieżce produktu.

## 12. Sygnały transakcyjne i wykresy przyszłości (E19, G19a–G19c) ⏳

**Sygnał** (ADR-0011): etykieta trzech barier (cel i stop w odległości k·σ·√H, σ z 168 zwrotów
1 h, wejście na otwarciu świecy po decyzji, świeca z obiema barierami = stop, luka przez stop
= wyjście po otwarciu), LightGBM osobno long i short, walk-forward co 91 dni od 2024-01-01
z embargiem 24 h, kalibracja izotoniczna. Sygnał powstaje tylko przy skalibrowanej pewności
≥ 0,60 i dodatnim oczekiwanym wyniku po kosztach (0,3% na transakcję), a typ sygnału działa
tylko po przejściu strażnika (n ≥ 30, trafność ≥ 60% i ≥ średnia pewność − 5 pp, wynik > 0,
≥ 6 miesięcy kalendarzowych z sygnałami, zysk w ≥ 60% z nich). Wynik walk-forward liczony
polityką z produkcji (jedna transakcja na parę, najwyżej 3 naraz, pierwszeństwo wyższej
pewności): żaden typ nie przechodzi (`docs/praca/raport-sygnaly/polityka/`), także po S7 z nowymi
danymi, Optuną i Chronos (`docs/praca/raport-sygnaly-s7.md`).

**Wykres przyszłości i kalkulator stopu:** bootstrap zwrotów 1 h z 30 dni (wycentrowanych,
przeskalowanych do zmienności EWMA, λ = 0,94), 2000 ścieżek; każda wylosowana godzina niesie
swój knot (najwyższą i najniższą cenę względem poprzedniego zamknięcia), więc szansa dotknięcia
poziomu liczy się z knotów, jak stop na giełdzie. **Sprawdzenie na prawdziwych świecach**
(`ml/sygnaly/kalibracja_przyszlosci.py`, 20 par, decyzja co dobę od 2024-01-01 do 2026-12-04,
ponad 21 tys. przypadków na horyzont, wynik: `docs/praca/raport-sygnaly/kalibracja-przyszlosci.json`):

| Horyzont | Pasmo 5–95% (cel 90%) | Pasmo 25–75% (cel 50%) | Błąd szans dotknięcia do 5% | Największe zaniżenie w dół / w górę | Rzadkie ruchy (przewidziane < 10%) |
| -------- | --------------------- | ---------------------- | --------------------------- | ----------------------------------- | ---------------------------------- |
| 24 h     | 87,0%                 | 52,9%                  | 1,4 pkt proc.               | 3,1 / 0,9 pkt proc.                 | 2,6% zamiast 1,3%                  |
| 7 dni    | 84,9%                 | 50,7%                  | 1,7 pkt proc.               | 5,8 / 0,2 pkt proc.                 | 7,6% zamiast 2,2%                  |

Krzywa kalibracji (przypadki według szansy przewidzianej danego dnia, poziomy i strony
razem) trzyma się w 1–2 pkt proc. dla szans 30–100%; słabsza jest dla rzadkich ruchów, które
zdarzały się 2–3 razy częściej, niż podaje symulacja (grubsze ogony niż w 30 dniach historii),
a ruch w dół na 7 dni był niedoszacowany o 3–6 pkt proc. (okres z kilkoma silnymi spadkami).
Nie dopasowujemy symulacji do tego okresu (to byłoby dopasowanie do testu); te liczby są
pokazywane pod wykresem, a przy kalkulatorze stopu zastrzeżenie, że szansa wybicia stopu pod
ceną to dolna granica (pole `checked` w API, recenzja S24).

**Carry (S8, S9, decyzja S25):** kup walutę na spot i sprzedaj kontrakt wieczysty na tę samą
ilość na Bybit (zlecenia z limitem, koszt 0,24% za cztery strony); wynik = funding rozliczony
w czasie trzymania (7 dni) + spadek premii kontraktu − koszty. Cechy: funding (ostatni, doba,
tydzień, z-score), premia (bieżąca, doba, z-score, zmiana), rangi przekrojowe, funding BTC,
zwroty i zmienność, liczone jedną funkcją przy treningu i na żywo, bez danych spoza chwili
decyzji. LightGBM, walk-forward od 2024-01-01 z embargiem, ostrożna kalibracja (dolna granica
Wilsona bloku izotonicznego). Wynik poza próbą polityką jak na żywo: 54 sygnały, trafność 85%
przy pewności 82%, +0,13% na transakcję, zysk w 12 z 14 miesięcy, ale prawie wyłącznie
w 2024 r. (36 sygnałów, 92%); w 2025 r. 18 sygnałów i wynik bliski zera, w ostatnich
12 miesiącach testu żadnego. Strażnik ma więc kryterium świeżości (decyzja S26: w ostatnich
365 dniach testu co najmniej 10 sygnałów, trafność ≥ 60%, wynik > 0) i typ jest
`wyłączony`. Sygnał carry jest ważny do wejścia przez godzinę po decyzji, a obie nogi
zamyka się po rozliczeniu fundingu w terminie. Reguła bez modelu („zawsze carry”) traci:
przewagę daje wybór chwili.
Od S11 (decyzja S30) worker trenuje model od nowa raz w tygodniu na danych z bazy tą samą
procedurą, a przewaga musi zachodzić także dla tych samych sygnałów otwartych godzinę po
decyzji (dziś: 54 sygnały, trafność 74%, zysk w 8 z 14 miesięcy, w 2025 r. 56%, więc część
przewagi brała się ze skoków premii w chwili decyzji); bez udanego treningu przez 14 dni typ
się wyłącza. Typ włącza
się więc sam, gdy funding wróci, bez ręcznej zmiany (`docs/praca/raport-sygnaly-s11.md`).

**Pewne prognozy ceny (S8, S10a, decyzje S25 i S27):** pasma conformal na zwrocie
standaryzowanym z = ln(C_(t+H) / C_t) / (σ_EWMA · √H) oraz granice dotknięcia z dołków
i szczytów świec 1 h w (t, t + H]; granica = cena · e^(q · σ_EWMA · √H), kwantyle q
z przypadków wszystkich par z ostatnich 730 dni o wyniku znanym przed chwilą prognozy, osobno
w pięciu koszykach wahań r = σ_EWMA / mediana σ dobowej z 30 dni (< 0,75; 0,75–0,9;
0,9–1,15; 1,15–1,5; ≥ 1,5).
Decyzje co 6 h; walk-forward od 2024-01-01. Na stronie tylko prognozy, które w bieżącym
koszyku trafiały najwyżej 1 pkt proc. rzadziej, niż obiecują, w każdym roku najwyżej 5 pkt
proc. rzadziej, z dolną granicą 95% przedziału z bootstrapu bloków 3 miesięcy najwyżej
2 pkt proc. poniżej obietnicy; każda z pokryciem i najgorszym rokiem, liczba pominiętych
wprost. Wyniki: `docs/praca/raport-sygnaly-s10.md` (30 dni: żadna prognoza nie przechodzi).
Od S13 (decyzja S31) prognozy na 24 h i 7 dni, w których horyzoncie wypada decyzja Fed
(FOMC) albo publikacja danych o inflacji w USA (CPI), przechodzą tę samą regułę także
w pomiarze dni z publikacją w tym samym koszyku wahań: w takie dni prognozy wzrostu i pasma
trafiały za rzadko (np. 24 h, „nie wyżej niż” 90% → 83%), więc strona pokazuje wtedy tylko te,
które trzymały pewność, z liczbami z tego pomiaru, i mówi, dlaczego reszty nie ma; kalendarz z federalreserve.gov
i bls.gov jest w pakiecie, poza nim horyzont traktujemy jak z publikacją
(`docs/praca/raport-sygnaly-s13.md`). Kierunku ceny z kalendarza makro, odblokowań tokenów
ani przepływów ETF nie da się przewidzieć z trafnością ≥ 60% (ten sam raport).
Funding (S10b): przedział następnej stawki = stawka ostatnia + kwantyle zmiany z ostatnich
90 dni w koszyku stawki (ujemna, niska, bazowa 0,01%, wysoka); znak z częstości dodatniej
stawki w koszyku, pokazywany tylko przy obietnicy ≥ 60% trzymanej w teście na tym samym
poziomie obietnicy; ta sama reguła pokazywania.

Dziennik prognoz na żywo (S14, decyzja S32): każda prognoza z pewnością zapisana przed faktem
co 6 h z tych samych świec i funkcji co API, rozliczana na świecach jak w teście (brak danych
dobę po terminie liczony jak pudło). Strażnik: CUSUM Page'a z przyrostami testu SPRT
(H0: obiecane a, H1: a − 5 pkt proc., α = β = 0,05), obserwacja = dzień decyzji z odsetkiem
trafionych par (pary są skorelowane), wyłączenie przy sumie > ln(19) ≈ 2,944, powrót przy
dowodzie dwa razy silniejszym. Kierunek (S15, S16): ocena tylko sygnałów bez nakładania i po
dniach decyzji, z poprawką Bonferroniego na liczbę wariantów; hipotezy trybu cienia zapisane
przed testem (rodzina 2, α = 0,025 na każdą). H1 w trybie cienia: co poniedziałek 00:00 UTC
ranking 20 par po zwrocie z 504 h, 4 long i 4 short z równymi wagami, wynik po 168 h = średni
zwrot long − średni zwrot short − 2 · 0,30%; SPRT Walda (p0 = 0,5, p1 = 0,6, α = 0,025,
β = 0,05: granice ln 38 ≈ 3,638 i ln(0,05/0,975) ≈ −2,970), brak danych jak pudło; decyzje
zapisywane w godzinie decyzji, a baza sprawdza nogi i wynik.

**Kontrakty kwartalne (S12a, decyzja S28):** zysk znany przy wejściu = premia kontraktu
z datą wygaśnięcia (F / S − 1) minus koszty 0,27% (z opłatą za rozliczenie); rozliczenie po
średniej indeksu z okna 60 min (do IX 2024) albo 30 min (od XII 2024) przed 08:00 UTC, więc plan
każe sprzedać spot w równych częściach w tym oknie. Sygnał przy premii po kosztach ≥ 5% w skali
roku i 14–120 dniach do wygaśnięcia; test na 46 kontraktach Binance z cenami rozliczenia
oficjalnymi albo zastępczymi z indeksu: zysk w 100% z 1764 wejść
(`docs/praca/raport-sygnaly-s12.md`).
