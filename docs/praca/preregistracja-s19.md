# Preregistracja fabryki kandydatów (krok S19, decyzja S37)

Zapisane 17.12.2026, **przed** policzeniem jakiegokolwiek wyniku tej rodziny na naszych
danych. Dowodem chwili zapisu jest commit z tym plikiem, który poprzedza commit z kodem
`ml/sygnaly/s19_fabryka.py` i commit z raportem. Po zobaczeniu wyników nie zmieniamy
parametrów, okien, kosztów ani kryteriów. Każda zmiana to nowa rodzina z nową datą,
a obecna liczy się w rejestrze prób.

Prośba właściciela 16–17.12.2026: „masz znaleźć takie rozwiązanie i je utworzyć, aby to
działało należycie”, „dalej, rób S19”. Podstawa: badanie S15 (`docs/praca/badanie-kierunek-ai.md`)
i decyzja M31 (droga do przewagi): rodziny z przyczyną ekonomiczną, fabryka z korektą na
liczbę prób, portfel kilku słabych przewag. S19 to wersja tej fabryki na danych, które już
mamy (świece 1 h od 2019 r., dane dzienne, funding i premia od 2022 r.). Fabryka Mózgu AI
(E21) powtórzy to na danych minutowych i arkuszu.

## Dane i chwila decyzji

- **Świece:** `bn_<PARA>USDT.json` z katalogu S15 (`ml/sygnaly/dane_s15.py`), Binance spot,
  1 h, 20 par z `marketdata`, wiersz `[czas, open, high, low, close, volume, taker_buy]`, do
  16.12.2026 11:00 UTC. Świece układamy na siatce godzinowej. Brak świecy oznacza brak
  wartości: cecha albo cena z brakiem wyklucza parę z danej decyzji.
- **Funding i premia:** Bybit, kontrakty liniowe, od 2022 r. (`funding.parquet`
  i `premium.parquet` z danych S7).
- **Dane dzienne:**
  - strach i chciwość (alternative.me);
  - podaż stablecoinów (DefiLlama, `totalCirculatingUSD.peggedUSD`);
  - napływ i odpływ z giełd z Coin Metrics Community (`FlowInExNtv`, `FlowOutExNtv`, BTC i ETH);
  - świece 1 h Coinbase BTC-USD i ETH-USD.
- **Decyzja** zapada o pełnej godzinie T i korzysta tylko ze świec zamkniętych do T.
- **Wejście** po otwarciu świecy T+1 h (godzina opóźnienia jak w H2), **wyjście** po
  zamknięciu świecy kończącej się T+1 h+H. Zwrot nogi = zamknięcie wyjścia / otwarcie
  wejścia − 1.
- **Funding:** tylko rozliczenia o czasie ≤ T − 1 h.
- **Premia:** tylko świece zamknięte do T.
- **Dane dzienne przy decyzji w dniu D:**
  - strach i chciwość: wartość z dnia D − 1;
  - stablecoiny i Coin Metrics: wartości z dnia ≤ D − 2, bo o 00:00 UTC dzień D − 1 bywa
    jeszcze niepełny.
- **Koszt:** 0,30% na nogę za całą transakcję (wejście i wyjście), jak w trybie cienia.
- **Wynik obserwacji:** średnia z nóg (kierunek × zwrot − 0,003). Pary long i short mają równe
  wagi, a wynik jest liczony na kapitał jednej nogi.
- **Trafienie:** wynik obserwacji > 0.
- **Obserwacje bez nakładania:**
  - Kolejna decyzja danej konfiguracji jest dopiero po wyjściu z poprzedniej: T' ≥ T + H.
  - Rodziny okresowe decydują co H.
  - Rodziny zdarzeń sprawdzają warunek co godzinę (albo raz dziennie o 00:00, jeśli tak
    podano niżej) i po decyzji czekają do wyjścia.
  - Kilka par spełniających warunek w tej samej godzinie to jedna obserwacja (portfel).

## Okna

- **Wybór:** decyzje od 2019-07-01 (F5, F6: od 2022-01-08) z wyjściem przed 2024-01-01.
- **Test:** decyzje od 2024-01-01 z wyjściem nie później niż 2026-12-16 00:00 UTC.
- **Embargo:** obserwacja wyboru, której wyjście przypada w teście, jest odrzucana.
- **Ujawnienie (uczciwie):** okno testu nie jest dziewicze. S7 i S15 liczyły kierunek na
  2025–2026. Ranking tygodniowy H1 (21 dni, 7 dni trzymania) policzyłem 16.12.2026 informacyjnie
  na całej historii. W teście wyszło 41,5% tygodni trafionych w 2024 r., 50,0% w 2025 r.
  i 40,8% w 2026 r. Konfiguracja F1 z L = 28 d, H = 7 d jest do niej podobna. Znany wynik
  jest słaby, więc działa przeciw F1, nie na jego korzyść. Prawdziwym testem pozostaje
  tryb cienia na żywo.

## Rodzina: 13 rodzin, 226 konfiguracji

Konfiguracji jest razem 226. Kierunek „podąża” oznacza kup tam, gdzie wynik jest
wysoki; kierunek „przeciw” odwraca znak. Uniwersum rankingów to pary z pełnymi danymi
w chwili decyzji (co najmniej 8 par, inaczej brak decyzji), k = 4 pary na stronę.

| Rodzina                        | Przyczyna (źródło)                                                       | Siatka parametrów                                                                                                                                                                                    | Konf. |
| ------------------------------ | ------------------------------------------------------------------------ | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ----- |
| F1 ranking zwrotu              | momentum i odwrócenie przekrojowe (Liu, Tsyvinski, Wu 2022; CTREND 2025) | L ∈ {1, 3, 7, 14, 28} dni, H ∈ {1, 3, 7} dni, kierunek ∈ {podąża, przeciw}; decyzje o 00:00 UTC                                                                                                      | 30    |
| F2 trend jednej pary           | momentum czasowe (Moskowitz, Ooi, Pedersen 2012; Liu i Tsyvinski 2021)   | L ∈ {7, 14, 28, 56} dni, H ∈ {1, 7} dni, wariant ∈ {long i short według znaku zwrotu L, tylko long przy zwrocie > 0}; wszystkie pary; 00:00                                                          | 16    |
| F3 BTC prowadzi alty           | powolna dyfuzja informacji (Guo i in., JEDC 2024)                        | ruch BTC z L ∈ {1, 4, 24} h, próg z ∈ {1,5; 2,5} odchyleń z 30 dni (zwroty L h co godzinę), H ∈ {4, 24} h, kierunek ∈ {podąża, przeciw}; koszyk 19 altów, równe wagi; co godzinę                     | 24    |
| F4 przesadny ruch pary         | przereagowanie i wymuszone zamknięcia (kaskady likwidacji)               | zwrot 24 h ≤ −z·σ (σ zwrotów 24 h z 30 dni) i wolumen 24 h ≥ v × mediana dobowego z 30 dni → long, albo zwrot ≥ +z·σ i ten sam wolumen → short; z ∈ {2, 3}, v ∈ {1,5; 3}, H ∈ {24, 72} h; co godzinę | 16    |
| F5 ranking fundingu            | zatłoczone pozycje z dźwignią (Schmeling, Schrimpf, Todorov, BIS 2023)   | średni funding z L ∈ {1, 3, 7} dni, H ∈ {1, 3, 7} dni, kierunek ∈ {przeciw: short najwyższego, podąża}; 00:00                                                                                        | 18    |
| F6 ranking premii kontraktu    | ta sama przyczyna, premia kontraktu wobec spot                           | średnia premia z L ∈ {1, 3, 7} dni, reszta jak F5                                                                                                                                                    | 18    |
| F7 ranking przewagi kupujących | przepływ zleceń agresywnych (Easley i in.; badanie S15)                  | udział wolumenu agresorów kupna z L ∈ {1, 3, 7} dni, H ∈ {1, 3, 7} dni, kierunek ∈ {podąża, przeciw}; 00:00                                                                                          | 18    |
| F8 wybicie z zakresu           | trend po wybiciu (reguły Donchiana; Hudson i Urquhart 2021)              | zamknięcie powyżej maksimum (long) albo poniżej minimum (short) z N ∈ {20, 55} dni, wariant ∈ {tylko long, tylko short, oba}, H ∈ {3, 7} dni; 00:00; wszystkie pary                                  | 12    |
| F9 dzień tygodnia              | sezonowość (rozliczenia, otwarcie CME; Caporale i Plastun 2019)          | dzień ∈ {pon … niedz}, kierunek ∈ {long, short}; BTC i ETH, decyzja 00:00 tego dnia, H = 24 h                                                                                                        | 14    |
| F10 strach i chciwość          | skrajności nastrojów (Finance Research Letters 2023)                     | long przy wskaźniku ≤ x (x ∈ {10, 20, 25}) albo short przy ≥ y (y ∈ {75, 80, 90}), kierunek ∈ {przeciw (jak opisano), podąża (odwrotnie)}, H ∈ {1, 7} dni; BTC i ETH; 00:00                          | 24    |
| F11 podaż stablecoinów         | napływ płynności (Chi, Chu, Hao 2024)                                    | wzrost podaży z L ∈ {7, 30} dni w górnym kwintylu z 365 dni → long, w dolnym → short, wariant ∈ {tylko long, tylko short, oba}, H ∈ {1, 7} dni; BTC i ETH; 00:00                                     | 12    |
| F12 premia Coinbase            | popyt z USA (premia Coinbase wobec Binance)                              | średnia premia z L ∈ {1, 24} h, z-score wobec 30 dni ≥ z albo ≤ −z, z ∈ {1,5; 2,5}, kierunek ∈ {podąża, przeciw}, H ∈ {24, 72} h; dla BTC i ETH osobno, warunek dla aktywa; co godzinę               | 16    |
| F13 napływ na giełdy           | podaż do sprzedaży (Coin Metrics)                                        | napływ netto (In − Out) z dnia D − 2, z-score wobec 90 dni ≥ z → short, ≤ −z → long, z ∈ {1,5; 2,5}, kierunek ∈ {przeciw napływowi (jak opisano), odwrotnie}, H ∈ {1, 7} dni; BTC i ETH; 00:00       | 8     |
| **Razem**                      |                                                                          |                                                                                                                                                                                                      | 226   |

Szczegóły, które ustalam przed liczeniem:

- **F3:** σ to odchylenie standardowe zwrotów L h z ostatnich 720 h, liczonych co godzinę.
- **F4:** σ to odchylenie standardowe zwrotów 24 h z ostatnich 720 h. Wolumen jest w USDT
  (volume × close).
- **F8:** maksimum i minimum liczymy ze świec przed bieżącym dniem.
- **F12:** z-score ≥ z: „podąża” = long, „przeciw” = short; z-score ≤ −z: „podąża” = short,
  „przeciw” = long (oba warunki działają w każdej konfiguracji).
- **F10–F13:** gdy w tej samej chwili spełnione są warunki long i short (dla różnych
  aktywów), to są to dwie nogi jednej obserwacji.

Dodatkowy kandydat **P (portfel słabych przewag, dźwignia 4 z M31):** równe wagi dziennych
wyników zwycięzców wszystkich rodzin, które mają kandydata. Obserwacja to dzień kalendarzowy
testu, a jej wynik to średnia wyników transakcji zamkniętych tego dnia. Dzień bez zamkniętej
transakcji nie jest obserwacją. P to jeden kandydat więcej w korekcie Holma.

## Wybór (okno wyboru)

W każdej rodzinie wygrywa konfiguracja z najwyższą statystyką t średniego wyniku:
średnia / (odchylenie / √n) z obserwacji bez nakładania. Liczą się tylko konfiguracje
z n ≥ 30. Przy remisie wygrywa niższy numer konfiguracji w kolejności siatki z kodu. Rodzina,
której najlepsze t ≤ 0, nie ma kandydata, ale jej konfiguracje zostają w rejestrze prób.

## Test i kryteria kandydata (okno testu)

Liczba kandydatów m to rodziny z kandydatem plus P. Kandydat przechodzi, gdy spełnia
wszystkie cztery warunki:

1. **Korekta Holma:** jednostronna p-wartość dla średniego wyniku > 0 z bootstrapu
   stacjonarnego (Politis i Romano; średnia długość bloku 5 obserwacji, 10 000 losowań,
   ziarno 19). Do p-wartości bootstrap rozkładu średniej wycentrowany na zero. Po korekcie
   Holma na m kandydatów p < 0,05.
2. **Zasada W1:** 5. percentyl bootstrapu średniej (bez centrowania) > 0, czyli pewność
   przewagi ≥ 95%.
3. **Każdy rok testu:** średni wynik > 0 w każdym roku 2024, 2025 i 2026 (lekcja S9).
4. **Liczność:** n ≥ 30 obserwacji w teście.

Raport podaje dla każdej rodziny:

- zwycięzcę;
- n, trafność z przedziałem Wilsona, średni wynik, średnią wygraną i stratę;
- p przed korektą i po niej;
- 5. percentyl;
- wynik według lat;
- liczbę wszystkich prób (226 + P).

Liczby podajemy bez względu na wynik, także gdy żaden kandydat nie przejdzie.

## Co dalej z wynikiem

- **Kandydat, który przeszedł:** trafia do trybu cienia jako nowa hipoteza (H3, H4, …) z tymi
  samymi parametrami i kosztem (osobny krok i osobna preregistracja przed pierwszą decyzją
  na żywo). Strona pokaże go jako sygnał „kup / sprzedaj” dopiero wtedy, gdy spełni warunek
  właściciela na żywo: skalibrowana pewność ≥ 60% (SPRT jak w S16) i wynik po kosztach > 0.
- **Trafność testu < 60% przy dodatnim wyniku:** raport mówi to wprost. To przewaga typu
  „mało trafień, duże wygrane”. Taki kandydat może być kartą Mózgu AI według zasady W1,
  ale nie sygnałem E19.
- **Żaden kandydat nie przeszedł:** raport z liczbami. Następna dźwignia z M31 to własne dane
  od teraz (M1) i rodziny na danych minutowych w E21. Strona dalej mówi „Brak sygnału”.

Rejestr prób (wszystkie 226 konfiguracji z wynikiem w oknie wyboru) zapisuje skrypt do
pliku JSON obok raportu.
