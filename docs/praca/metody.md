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

**Cechy `fs-1p` (19; wersja = pierwsze 16 znaków SHA-256 definicji, `66ce07b92a443614`).**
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

## 6. Fuzja ocen, ocena ryzyka i podpowiedzi (E9, G9p) ⬜

Regresja logistyczna na prognozach agentów (walk-forward) z regułą awaryjną; niezgoda
agentów (entropia, rozrzut); reguły oceny ryzyka; szablony komunikatów i podpowiedzi
(bez porady inwestycyjnej).

## 7. Testowanie strategii (E11, G11p) ⬜

Silnik zdarzeniowy (decyzja na zamknięciu, wykonanie na otwarciu następnej świecy,
konserwatywna kolejność SL/TP), model kosztów, metryki: zwrot, CAGR, Sharpe, Sortino,
maksymalne obsunięcie, trafność, profit factor.
