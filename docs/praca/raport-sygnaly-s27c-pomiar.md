# S27c: pomiar kalibracji poza próbą i propozycje rekalibracji (20.12.2026)

Analiza ilościowa na zlecenie rozmowy S27 (decyzja S47, `docs/praca/plan-75.md`, pkt 1.2).
Repozytorium tylko czytane, nic w nim nie zmieniłem. Skrypty, dane pośrednie i wyniki leżą
w `/private/tmp/claude-503/s/013632541819/scratchpad/s27c/`.

## 0. Dane, metoda, wiarygodność odtworzenia

- **Dane:** świece 1 h Binance spot dla 20 par (BTC, ETH, SOL, XRP, DOGE, ADA, LTC, LINK, DOT,
  AVAX, TRX, BCH, ATOM, XLM, UNI, ETC, FIL, NEAR, AAVE, APT) z publicznego
  `data-api.binance.vision/api/v3/klines`. Pobrał je krok S27b (`scratchpad/s27b/dane/bn_*.json`),
  ja je tylko przepisałem do `s27c/dane/*.npz` (`dane.py`). Okres od 2019-01-01 do
  2026-12-19 22:00 UTC, w każdej parze od 1 do 20 luk.
- **Decyzja:** codziennie o 00:00 UTC (świeca zamknięta w chwili t), tak samo jak
  `ml/sygnaly/kalibracja_przyszlosci.py` i walk-forward agentów. Wynik liczę wyłącznie ze świec
  po t.
- **Kod aplikacji użyty wprost** (import z `services/platform/src`, bez zmian):
  `signals/_impl/paths.py` (`_hour_moves`, `ewma_sigma`, a funkcja `simulate` służy do kontroli
  zgodności) i `agents/_impl/garch.py` (`fit_garch`, `ewma_next_variance`). Moja kopia logiki
  `simulate` (`sciezki.py`, `sim_full`) zwraca też pełne rozkłady, potrzebne do PIT. Assert
  sprawdza jej zgodność z `simulate` z repo na pierwszych przypadkach każdej pary: kwantyle
  i szanse dotknięcia są identyczne.
- **Okresy:** dopasowanie rekalibracji na decyzjach 2021-01-01 – 2023-12-31 (wynik znany przed
  2024-01-01), test na 2024-01-01 – 2026-12 (24 h: 21 660 przypadków, 1 083 dni; 7 dni:
  21 540 przypadków, 1 077 dni).
- **Niezależne obserwacje:** liczę dni, nie pary (przypadki z jednego dnia są silnie zależne:
  przekroczenia VaR skupiają się średnio po ~5 par na dzień przekroczenia). Przy 7 dniach okna
  się nakładają, więc niezależnych obserwacji jest około dni/7 ≈ 154. Przedziały 95% liczę
  bootstrapem blokowym po dniach: bloki 7 dni dla 24 h i 21 dni dla 7 dni.
- **Kryterium ±3 pkt:** estymata punktowa w każdym koszyku (od 30 dni wzwyż) najwyżej
  3 pkt proc. od obietnicy. Osobno podaję, czy przedział 95% wyklucza okno ±3, czyli czy
  rozjazd jest istotny.
- **Warunki:** koszyk wahań taki jak na stronie sygnałów (`bucket_of`: r = σ_EWMA 1 h / mediana
  σ dobowej z 30 dni, progi z `conformal.json` 0,75 / 0,9 / 1,15 / 1,5), stan rynku agenta Reżim
  (HMM, patrz zastrzeżenie niżej), dni z publikacją FOMC/CPI w horyzoncie
  (`config/macro_calendar.json`, kalendarz od 2023) i rok.
- **Zgodność z liczbami aplikacji** (inne świece: Binance zamiast OKX ze stagingu):

  | Liczba                                       | aplikacja (`future_check.json`) | ten pomiar |
  | -------------------------------------------- | ------------------------------- | ---------- |
  | wachlarz 90%, 24 h                           | 87,04%                          | 87,0%      |
  | wachlarz 90%, 7 dni                          | 84,94%                          | 84,7%      |
  | największe zaniżenie dotknięcia w dół, 7 dni | 5,81 pkt                        | 5,9 pkt    |

  Odtworzenie jest więc wierne.
- **Zastrzeżenie, stan HMM:** stan liczę filtrem `RegimeAgent.evaluate` (120 kroków co 24 h)
  z **produkcyjnymi** parametrami `agents/config/params.json`, dopasowanymi na historii do
  2026-12-03. Etykieta nie jest prognozą wyniku, ale parametry znają okres testu. W tych
  etykietach „skrajne wahania” (`crisis`) to 26,5% przypadków testu. Weryfikacja podawała
  n = 85 dla „kryzysu”, bo jej etykiety pochodziły z HMM dopasowywanych na nowo w każdym foldzie.
  **Wyników warunkowych na stan nie da się więc porównać 1:1 z weryfikacją.** Przed wdrożeniem
  trzeba je powtórzyć na etykietach z dziennika walk-forward aplikacji.

## 1. Wachlarz ścieżek „w 9 na 10 symulacji” (24 h i 7 dni)

**(a) Jak liczy kod dziś.** `services/platform/src/goatcash/signals/_impl/paths.py:101–161`,
`simulate`: zwroty 1 h z ostatnich 720 h (`WINDOW_H`, l. 36) są wycentrowane (l. 123–124)
i przeskalowane stałym ilorazem σ_EWMA / σ_okna (l. 128–130) **na cały horyzont**. Potem
bootstrap 2000 ścieżek (l. 133–139), a pasmo to `np.quantile(prices, LEVELS)` z poziomami 5,
25, 50, 75 i 95% (l. 40, 142). Strona to pasmo 5–95% opisuje jako „w 9 na 10 symulacji”
(`apps/web/components/WykresPrzyszlosci.tsx:247`). Ten sam opis podaje sprawdzenie
z `future_check.json` (`kalibracja_przyszlosci.py`).

**(b) Pomiar (test 2024–2026).**

| Grupa                                   | 24 h: pokrycie 90%     | 7 dni: pokrycie 90%    |
| --------------------------------------- | ---------------------- | ---------------------- |
| wszystko                                | **87,0%** [85,8; 88,1] | **84,7%** [82,3; 87,0] |
| poniżej q05 / powyżej q95 (cel 5%)      | 6,6% / 6,4%            | 8,1% / 7,2%            |
| pasmo 50% (cel 50%)                     | 53,0%                  | 50,6%                  |
| koszyk bardzo niskie wahania            | **76,4%**              | **70,6%**              |
| koszyk niskie                           | 84,2%                  | 78,7%                  |
| koszyk zwykłe                           | 88,0%                  | 86,1%                  |
| koszyk wysokie                          | 91,6%                  | 91,2%                  |
| koszyk bardzo wysokie                   | **93,7%**              | **95,8%**              |
| stan trend wzrostowy / boczny           | 76,6% / 81,4%          | 67,5% / 75,4%          |
| stan wysoka zmienność / skrajne wahania | 95,6% / 91,4%          | 97,6% / 93,8%          |
| dni z FOMC/CPI (58 / 393 dni)           | 87,0%                  | 84,5%                  |
| połowa horyzontu (12 h / 84 h)          | 90,8%                  | 86,4%                  |

**Przyczyna:** symulacja trzyma σ_EWMA stałą przez cały horyzont, a zmienność wraca do średniej.
Przy spokoju pasmo wychodzi za wąskie, przy burzy za szerokie. Do tego bootstrap z 30 dni ma za
cienkie ogony: nawet w koszyku „zwykłe” pokrycie wynosi 88% / 86%.

**(c) ±3 pkt:** **nie.** Całość daje −3,0 pkt (24 h, na granicy) i −5,3 pkt (7 dni). W koszykach
rozjazd sięga od −13,6 do +3,7 pkt (24 h) i od −19,4 do +5,8 pkt (7 dni), a w stanach od −22,5
do +7,6 pkt. Rozjazdy są istotne, przedziały nie obejmują okna ±3.

**(d) Rekalibracja: mapa PIT, czyli conformal na kwantylach symulacji.** Dla każdego przypadku
liczę u = odsetek symulowanych cen końcowych ≤ prawdziwa cena (PIT). Na okresie 2021–2023 biorę
kwantyle u na poziomach 5, 25, 50, 75 i 95%; to są nowe poziomy, na których czyta się kwantyle
z tych samych 2000 ścieżek. Przykład: 24 h w koszyku „bardzo niskie” czyta 1,3% i 98,3% zamiast
5% i 95%. Sprawdziłem warianty:

| Wariant (dopasowanie 2021–2023, test 2024–2026)                                       | 24 h: całość          | 24 h: koszyki | 24 h: stany                            | 7 dni: całość         | 7 dni: koszyki | 7 dni: stany                           |
| ------------------------------------------------------------------------------------- | --------------------- | ------------- | -------------------------------------- | --------------------- | -------------- | -------------------------------------- |
| R1: jedna mapa globalna                                                               | 89,7                  | 80,4–95,4 ✗   | —                                      | 90,9                  | 81,4–97,5 ✗    | —                                      |
| R3: ACI (Gibbs–Candès), krok dzienny, γ = 0,01                                        | 89,9                  | 80,5–95,7 ✗   | —                                      | 88,7                  | 76,2–97,4 ✗    | —                                      |
| **R2: mapa w koszyku wahań**                                                          | **89,7** [88,6; 90,9] | 87,1–90,6 ✓   | 83,1–93,6 ✗                            | **90,5** [88,2; 92,9] | 87,9–91,7 ✓    | 81,2–96,2 ✗                            |
| **R2bs: mapa w komórce koszyk × stan HMM** (odwrót do koszyka przy < 300 przypadkach) | **90,2** [89,1; 91,4] | 88,0–91,2 ✓   | 86,5–92,8 (trend wzrostowy −3,5, n.s.) | **90,9** [88,5; 93,1] | 88,8–92,5 ✓    | 85,6–93,7 (trend wzrostowy −4,4, n.s.) |
| Strukturalnie: σ wraca do mediany 30 dni (T½ = 48 h), bez mapy                        | 87,6                  | 80,4–92,9 ✗   | —                                      | 86,3                  | 83,1–91,2 ✗    | —                                      |
| σ wraca (T½ = 48 h) + mapa w koszyku                                                  | 89,7                  | 87,2–90,5 ✓   | —                                      | 90,3                  | 87,9–92,2 ✓    | —                                      |

Po R2 ogony też się zgadzają: poniżej / powyżej to 5,0 / 5,3% (24 h) i 5,0 / 4,5% (7 dni).
Lata: 89,5–89,9% (24 h) i 89,3–92,8% (7 dni). Dni FOMC/CPI: 90,2% (24 h, 58 dni, przedział
85,5–93,6) i 90,6% (7 dni). Pasmo 50%: 50,6% (24 h) i 47,7% (7 dni). W połowie horyzontu mapa
z końca daje pasmo za szerokie: 92,9% (12 h) i 91,9% (84 h). Mieści się w ±3, ale na granicy.

**(e) Czego rekalibracja nie wystarcza:**

- przy 7 dniach w komórkach „bardzo niskie” i „niskie × trend wzrostowy” poziomy z mapy
  wypadają na 0,0 i 1,0. Ponad 5% prawdziwych wyników leży poza wszystkimi 2000 ścieżkami, więc
  pasmo 90% nie istnieje. W samym koszyku „bardzo niskie” mapa daje 0,15% i 99,75%, czyli 3–5
  ścieżek, co jest niestabilne. W tych komórkach **nie pokazywać pasma „9 na 10”** albo
  najpierw wdrożyć zmianę strukturalną (σ wracająca do średniej): z nią poziomy mapy w tym
  koszyku wynoszą 1,6% i 97,4%;
- stan „trend wzrostowy” (5,7% przypadków testu) zostaje 3,5–4,4 pkt pod obietnicą, choć
  nieistotnie. Do czasu pomiaru na etykietach walk-forward w tym stanie zostawić tylko pasmo
  z pomiarem albo ukryć.

## 2. Kalkulator stopu i szanse dotknięcia (`TOUCH_GRID`)

**(a) Kod.** `paths.py:143–148`: najniższa i najwyższa cena ścieżki z knotami, a szansa to odsetek
ścieżek dotykających poziomu z siatki `TOUCH_GRID` (l. 41). Strona podaje, że szansa jest
zaniżona o X pkt i że należy ją „traktować jako dolną granicę” (`apps/web/lib/sygnaly.ts:302`).

**(b) Pomiar (test 2024–2026).** Kosze przewidzianej szansy (0–2, 2–5, 5–10, 10–20, …, 90–100%),
obie strony i poziomy razem.

| Grupa                                              | 24 h: największy błąd          | 7 dni: największy błąd                        |
| -------------------------------------------------- | ------------------------------ | --------------------------------------------- |
| wszystko (kosze)                                   | 2,6 pkt (istotny: [1,9; 3,4])  | **7,2 pkt** (kosz 2–5%, istotny)              |
| poziomy stopu, średnio                             | dół 3%: +2,9 pkt; dół 5%: +1,5 | **dół 5%: +5,9**; dół 10%: +5,3; dół 3%: +4,5 |
| koszyk bardzo niskie                               | **+13,8**                      | **+19,2**                                     |
| koszyk bardzo wysokie                              | **−12,3**                      | **−18,2**                                     |
| stan trend wzrostowy                               | +13,2                          | +20,1                                         |
| stan wysoka zmienność                              | −12,9                          | −25,0                                         |
| dni FOMC/CPI                                       | 3,6 (n.s.)                     | 7,7 (istotny)                                 |
| rzadkie ruchy (< 10%): przewidziane / zrealizowane | 1,3% / 2,6%                    | 2,2% / 7,7%                                   |

**(c) ±3 pkt:** średnio dla 24 h na granicy. **Warunkowo nie spełnia** dla żadnego horyzontu:
spokój zaniża szansę dotknięcia o 14–19 pkt, burza zawyża ją o 12–25 pkt. Na stronie widać
z tego tylko średnią.

**(d) Rekalibracja.** T1 to mapa PIT p → G(p) = P_fit(U ≤ p), gdzie U_min = P_sim(min ≤
zrealizowane minimum), osobno dla dołu i góry. Działa to jak monotoniczna kalibracja wyuczona
na wszystkich przypadkach 2021–2023, nie tylko na 10 poziomach. T2 to regresja izotoniczna
(p, trafienie).

| Wariant                       | 24 h: całość | 24 h: koszyki    | 24 h: stany                                                                   | 7 dni: całość | 7 dni: koszyki   | 7 dni: stany                                                       |
| ----------------------------- | ------------ | ---------------- | ----------------------------------------------------------------------------- | ------------- | ---------------- | ------------------------------------------------------------------ |
| T1: mapa globalna             | 1,8          | do 11,8 ✗        | —                                                                             | 1,2           | do 16,9 ✗        | —                                                                  |
| T2: izotoniczna globalna      | 1,5          | do 12,9 ✗        | —                                                                             | 1,3           | do 16,6 ✗        | —                                                                  |
| **T1b: mapa w koszyku wahań** | **1,5**      | **≤ 3,5** (n.s.) | do 6,3 ✗                                                                      | **1,0**       | **≤ 3,2** (n.s.) | do 9,7 ✗ (istotne: trend wzrostowy, wysoka zmienność)              |
| **T1bs: koszyk × stan HMM**   | **1,6**      | ≤ 4,2 (n.s.)     | ≤ 3,0, poza „boczny” kosz 90–100% −8,0 (istotny) i trend wzrostowy 6,1 (n.s.) | **1,3**       | ≤ 4,3 (n.s.)     | ≤ 2,7, poza trendem wzrostowym 5,8 i wysoką zmiennością 6,2 (n.s.) |

Poziomy stopu po T1b: przy 24 h wszystkie poziomy 1–20% w ±2 pkt. Przy 7 dniach dół 5% wychodzi
+3,8 [−0,8; 7,7] i dół 10% +3,6 [−1,1; 8,2], czyli nieistotnie (~154 niezależnych tygodni nie
wystarcza, żeby potwierdzić ±3 na pojedynczym poziomie). Rzadkie ruchy po T1b: 24 h przewidziane
2,8% wobec zrealizowanych 2,0%, 7 dni 5,3% wobec 5,1%. Zaniżenia 2× i 3,4× znikają.

**(e)** Po T1b, a lepiej T1bs, sformułowanie „traktuj jako dolną granicę” przestaje być
potrzebne. Dla 7 dni na poziomach 3–10% w dół podawać liczbę z dopiskiem o liczbie tygodni
i przedziale albo zaokrąglać do 5 pkt, aż dziennik na żywo da więcej danych. W komórkach
z istotnym błędem (24 h stan „boczny”, kosz 90–100%) nie pokazywać liczby powyżej 90%.

## 3. Panel „Co może się stać w ciągu 24 h” (`/v1/assets/{id}/outlook`)

**(a) Kod.** `http_api/outlook.py:150–180`, `build`: kwantyle oceny łącznej (5 węzłów). Zakres
„8 na 10” to `quantile_at(q, 0,1)` i `(q, 0,9)`, czyli liniowo między q05 a q25 oraz q75 a q95
(l. 62–71, 158–164). Szansa ruchu > 5% to `cdf` kawałkami liniowa, a poza q05 i q95 tylko
granica „mniej niż 5%” (l. 74–89, 166–167). **Ustalenie ważne dla wszystkich kroków:** kwantyle
oceny łącznej to mediana ważona (`fusion/_impl/core.py:156–179`) z wagami `risk` 98,257 i
`ml_forecaster` 98,111 (`fusion/config/params.json`). Przy dwóch agentach waga Ryzyka
przekracza połowę sumy, więc **mediana ważona zawsze zwraca kwantyl agenta Ryzyko**; ML się nie
liczy, dopóki Ryzyko ma świeży dowód. Do tego dochodzi przesunięcie conformal
(`apply_offsets`: +0,0013 dla q05–q95, −0,00046 dla q25–q75). Pomiar panelu jest więc pomiarem
kwantyli agenta Ryzyko (pkt 4) z tymi przesunięciami. Gdy dowodu Ryzyka brak, panel pokazuje
kwantyle ML, których nie mierzyłem.

**(b) Pomiar (test 2024–2026, 1 083 dni).**

| Liczba                                     | obietnica    | zmierzone                                                  |
| ------------------------------------------ | ------------ | ---------------------------------------------------------- |
| zakres „8 na 10”                           | 80%          | **86,2%** [84,8; 87,5]; koszyki 85,5–87,2; stany 82,0–89,1 |
| szansa spadku > 5%, kosz 5–10%             | 7,8%         | 6,1% (−1,7)                                                |
| szansa spadku > 5%, kosz 10–20%            | 14,4%        | **10,0%** (−4,5 [−6,0; −2,8])                              |
| szansa spadku > 5%, kosz 20–30%            | 22,6%        | **16,4%** (−6,2)                                           |
| szansa wzrostu > 5%, kosze 10–20% / 20–30% | 14,7 / 22,6% | **9,9 / 17,6%** (−4,8 / −5,0)                              |
| „mniej niż 5%” (spadek / wzrost)           | < 5%         | 3,0% / 3,1% ✓                                              |
| warunkowo (koszyki, stany, FOMC/CPI)       | ±3           | błędy do −10,8 pkt; 16 komórek istotnie poza ±3            |

**(c) ±3 pkt:** **nie.** Liniowa interpolacja między q05 a q25 przesuwa q10 za daleko w ogon,
więc zakres jest za szeroki, a szanse zawyżone.

**(d) Rekalibracja: gęste mnożniki z.** Kwantyle z = r_24h / σ_24h na siatce 0,5–99,5%
z walk-forward (co 91 dni, okno rozszerzające). Zakres 80% to kwantyle 10 i 90%, a szansa
ruchu > 5% to dystrybuanta empiryczna z(ln 0,95 / σ).

| Wariant                         | zakres 80% (całość)    | zakres: koszyki / stany                       | szanse: istotnie poza ±3                                                              |
| ------------------------------- | ---------------------- | --------------------------------------------- | ------------------------------------------------------------------------------------- |
| K3g: gęste z globalnie          | 80,5%                  | 79,3–81,8 / 75,5–84,2                         | FOMC/CPI (−4,7), skrajne wahania kosz 20–30% (−12,7)                                  |
| **K3: gęste z w koszyku wahań** | **80,4%** [78,8; 81,9] | **79,1–81,0** / 75,5 (trend wzrostowy) – 83,4 | FOMC/CPI kosz 5–10% spadek (−4,8; 57 dni), wysoka zmienność kosz 5–10% (−5,4; 44 dni) |
| K4: gęste z w stanie HMM        | 80,8%                  | 79,7–81,9 / 78,2–82,6                         | FOMC/CPI, skrajne wahania 20–30% (−12,9)                                              |
| K5: gęste z w kwintylu σ_24h    | 81,5%                  | 79,9–82,5 / 79,7–83,1                         | FOMC/CPI, koszyk wysokie 20–30% (−7,8)                                                |
| K6: K3 + izotoniczna            | 80,4%                  | jak K3                                        | 7 komórek (gorzej, przeuczenie)                                                       |
| K7: gęste z w koszyk × stan     | 80,5%                  | 79,8–81,2 / 77,7–82,5                         | FOMC/CPI, skrajne wahania 20–30% (−10,7)                                              |

W K3 kosze szans w całości mieszczą się w ±2,5 pkt (np. spadek 10–20%: 13,5% wobec 11,5%).
Wyjątkiem są kosze powyżej 30% (n ≤ 84 dni, przedziały ±10 pkt), których nie da się potwierdzić.

**(e)** W dni FOMC/CPI szanse ruchu > 5% były w teście wyraźnie niższe od każdej prognozy
(spadek: przewidywane 7,7%, zrealizowane 1,3–1,8%; tylko 57 dni). Rekomendacja: w te dni
**nie pokazywać szans ruchu**, tylko zakres (78,5% w K3, w ±3). Szansy powyżej 30% też nie
pokazywać, tylko „ponad 30%” (za mało danych). Bez świeżego dowodu Ryzyka panel ukryć,
zamiast pokazywać niezmierzone kwantyle ML.

## 4. VaR 95% „zły dzień 1 na 20” agenta Ryzyko (i CVaR „średnio w takich dniach”)

**(a) Kod.** `agents/_impl/agents.py:219–248`, `risk_forecast`: GARCH(1,1) na 1000 h zwrotów,
a gdy się nie zbiega albo jest niestacjonarny, EWMA. W teście GARCH liczy 93,4% przypadków.
`RiskAgent.evaluate` (l. 263–290) wyznacza kwantyle jako mnożnik · σ_24h, VaR = −q05 (l. 277),
CVaR = es_multiplier · σ (l. 278). Mnożniki dopasowuje `agents/_impl/calibrate.py:61–74`
(`risk_params`, kwantyle empiryczne z), w walk-forward co 91 dni
(`agents/_impl/walkforward.py:58`, `:142`). Tekst na stronie:
`apps/web/components/PerspektywaCeny.tsx:118–126`.

**(b) Pomiar (test, 21 660 przypadków, 1 083 dni).** Przekroczenia (zwrot 24 h < q05): **4,8%**
[3,8; 5,7]; w latach 4,5 / 4,8 / 5,0%; w koszykach 4,3–5,3%. Test Kupca na każdej parze
osobno (ok. 1 080 dni) odrzuca H0 (p = 5%) w 1 z 20 par, czyli tyle, ile oczekiwanych odrzuceń.
Christoffersen: niezależność odrzucona w 2 z 20 par, pokrycie warunkowe w 1 z 20. Wspólne
przekroczenia: w 4,2% dni co najmniej połowa par przekracza VaR naraz, więc portfel wielu par
ma silne skupienia. CVaR: średni stosunek zrealizowanej straty w dniach przekroczenia do
przewidzianej to **0,98** [0,91; 1,06] (199 dni z przekroczeniem). Warunkowo: trend wzrostowy
6,3% [4,5; 8,0], **wysoka zmienność 2,0%** [0,7; 3,7] (za ostrożnie), dni FOMC/CPI 2,0%
(58 dni).

**(c) ±3 pkt:** **tak** w całości, w latach i w koszykach wahań. W stanach na granicy: wysoka
zmienność −3,0 pkt, przedział wyklucza 5%, więc VaR jest istotnie za ostrożny.

**(d)** K2 (mnożniki w stanie HMM, walk-forward): VaR w stanach 3,3–5,0%, Christoffersen
(pokrycie warunkowe) odrzucony w 1 z 20 par. Poprawka jest opcjonalna (P2).

**(e)** Nie trzeba ukrywać. Zdanie „1 dzień na 20” jest zgodne z pomiarem; warto dopisać
„w teście 2024–2026: 4,8% dni”.

## 5. Zakres 90% agentów Ryzyko i Model ML w stanach „skrajne wahania” i „wysoka zmienność”

**(a) Kod.** Ryzyko jak w pkt 4 (q05–q95). ML: `ml/_impl/forecaster.py:36–56` (kwantyle
z artefaktu modelu `ml_forecaster.json`, artefakt poza repo).

**(b) Pomiar, agent Ryzyko (test):** całość **90,3%** [89,1; 91,5]; skrajne wahania **90,0%**
[88,3; 91,5] (930 dni); wysoka zmienność 92,6% [89,4; 95,2] (347 dni); boczny 90,5%; trend
spadkowy 90,5%; **trend wzrostowy 86,3%** [83,8; 88,7] (720 dni, istotnie pod 87%). Koszyki
wahań 89,7–90,8%, lata 89,9–90,5%, FOMC/CPI 91,2%. **Rozjazdu z weryfikacji (78,8% w „kryzysie”,
n = 85) nie odtworzyłem.** Moje etykiety (parametry produkcyjne) dają „skrajne wahania” w 26,5%
przypadków, a wynik w tym stanie jest dobry. Liczba z weryfikacji wynika z innych etykiet
(HMM dopasowywany w każdym foldzie) i małej próby (85 przypadków, kilkanaście niezależnych dni).
**Model ML: niezmierzony** (wymaga artefaktu modelu i cech fs-1p; tego nie odtwarzałem).

**(c) ±3 pkt:** Ryzyko **tak**, poza stanem „trend wzrostowy” (−3,7 pkt, istotnie). ML nie wiem.

**(d)** K2, czyli mnożniki q05–q95 osobno w stanie HMM (conformal per stan, walk-forward):
stany 89,9–91,3%, koszyki 89,3–91,3%, lata 90,2–90,8%. Spełnia ±3 wszędzie. Dla ML
proponuję to samo (conformal per stan na rezyduach kwantylowych), z pomiarem na dzienniku
walk-forward ML (`agents/config/ml_walkforward.json`); tego nie sprawdziłem.

## 6. Podsumowanie

| Wynik                       | Obietnica | Zmierzone dziś (test 2024–26)                       | ±3 pkt                    | Propozycja                                                  | Po rekalibracji (test)                                                         |
| --------------------------- | --------- | --------------------------------------------------- | ------------------------- | ----------------------------------------------------------- | ------------------------------------------------------------------------------ |
| Wachlarz 24 h               | 90%       | 87,0%; koszyki 76–94; stany 77–96                   | ✗                         | mapa PIT w koszyk × stan (R2bs)                             | 90,2%; koszyki 88,0–91,2; stany 86,5–92,8 (tr. wzrostowy n.s.)                 |
| Wachlarz 7 dni              | 90%       | 84,7%; koszyki 71–96; stany 68–98                   | ✗                         | R2bs + σ wracająca do średniej; ukryć w komórkach bez pasma | 90,9%; koszyki 88,8–92,5; stany 85,6–93,7                                      |
| Szanse dotknięcia 24 h      | p         | kosze ≤ 2,6; koszyki do 13,8; stany do 13,2         | ✗ warunkowo               | mapa PIT dotknięć w koszyk × stan (T1bs)                    | ≤ 1,6; koszyki ≤ 4,2 (n.s.); stany ≤ 3, poza „boczny” 90–100%                  |
| Szanse dotknięcia 7 dni     | p         | kosze do 7,2; koszyki do 19,2; stany do 25          | ✗                         | T1bs                                                        | ≤ 1,3; koszyki ≤ 4,3 (n.s.); stany ≤ 6,2 (n.s.)                                |
| Outlook „8 na 10”           | 80%       | 86,2%                                               | ✗                         | gęste mnożniki z w koszyku (K3)                             | 80,4%; koszyki 79,1–81,0; stany 75,5–83,4                                      |
| Outlook „szansa ruchu > 5%” | p         | 10–30%: zawyżone o 4,5–6,2                          | ✗                         | K3 + ukrycie w dni FOMC/CPI i > 30%                         | kosze ≤ 2,5 (poza > 30%); 2 komórki istotne (FOMC/CPI, wysoka zmienność 5–10%) |
| VaR 95% „1 na 20”           | 5%        | 4,8%; Kupiec 1/20, Christoffersen 2/20; CVaR 0,98   | ✓ (wys. zmienność 2,0%)   | bez zmian; opcjonalnie K2                                   | stany 3,3–5,0%                                                                 |
| Ryzyko zakres 90%           | 90%       | 90,3%; skrajne wahania 90,0%; trend wzrostowy 86,3% | ✓ poza trendem wzrostowym | K2 (per stan)                                               | stany 89,9–91,3%                                                               |
| ML zakres 90%               | 90%       | niezmierzone                                        | ?                         | conformal per stan (do pomiaru)                             | —                                                                              |

## 7. Zmiany w kodzie i konfiguracji

**P1 (zrobić)**

1. `services/platform/src/goatcash/signals/_impl/paths.py`
   - `simulate`: nowy argument `regime: str | None` (stan agenta Reżim; wywołujący:
     `http_api/signals.py:898` i `signals/_impl/forecast_ledger.py:366`). Funkcja wyznacza
     koszyk `bucket_of(sigma, vol_median, edges)` i komórkę `"{koszyk}|{stan}"` z odwrotem do
     samego koszyka (plik `future_recal.json`, próg 300 przypadków).
   - Kwantyle pasma: `np.quantile(prices[:, idx], levels_cell, axis=0)` zamiast `LEVELS` (l. 142).
     Komórka bez pasma, czyli poziom 0 albo 1 (7 dni, „bardzo niskie | trend wzrostowy”,
     „niskie | trend wzrostowy”), daje `quantiles=None` i strona pokazuje „bez pasma 90%”.
   - Szanse dotknięcia: `np.interp(raw, knots_p, knots_down|up)` po l. 147–148. Nowe pola
     `FuturePaths.calibration_cell` i `raw_touch_*` (diagnostyka).
   - `FutureCheck` / `load_future_check`: pokrycie i największy błąd po rekalibracji w każdej
     komórce (do pokazania na stronie).
2. Nowy plik `services/platform/src/goatcash/signals/config/future_recal.json`. Propozycja
   liczb (dopasowanie na całości 2021–2026):
   `scratchpad/s27c/propozycja_future_recal.json`. Przykład poziomów PIT (5, 25, 50, 75, 95%)
   dla samych koszyków:
   - 24 h: bardzo niskie (0,0095; 0,170; 0,459; 0,773; 0,9865), niskie (0,0215; 0,226; 0,489;
     0,749; 0,977), zwykłe (0,0395; 0,259; 0,495; 0,734; 0,961), wysokie (0,058; 0,278; 0,493;
     0,706; 0,937), bardzo wysokie (0,090; 0,321; 0,510; 0,695; 0,9285);
   - 7 dni: bardzo niskie (0,0015; 0,126; 0,424; 0,797; 0,9975), niskie (0,011; 0,178; 0,447;
     0,756; 0,9905), zwykłe (0,0315; 0,237; 0,469; 0,722; 0,9745), wysokie (0,059; 0,285;
     0,482; 0,688; 0,950), bardzo wysokie (0,135; 0,347; 0,497; 0,659; 0,908).
     Węzły dotknięć (p = 0; 0,01; 0,02; 0,05; 0,1; 0,2; …; 0,9; 0,95; 0,98; 1) też są w tym pliku.
     Przykład 24 h „bardzo niskie”, dół: surowe 0,10 → 0,2415, a surowe 0,50 → 0,611.
3. `ml/sygnaly/kalibracja_przyszlosci.py`: zapis PIT (u końca, U_min, U_max), koszyka, stanu
   i dnia FOMC/CPI; generowanie `future_recal.json` walk-forward (co 91 dni, okno rozszerzające)
   i raport w komórkach z bootstrapem blokowym po dniach. Wzór: `scratchpad/s27c/sciezki.py`,
   `ocena_sciezek2.py`, `ocena_sciezek3.py`. Reguła pokazywania: pasmo i szansa tylko w komórce,
   w której test trzyma ±3 pkt (analogicznie do `reliable`).
4. `agents/_impl/calibrate.py::risk_params` i `agents/_impl/params.py::RiskParams`: gęste
   mnożniki z (siatka 0,5–99,5%) w koszyku wahań. Propozycja:
   `scratchpad/s27c/propozycja_risk_dense.json`, np. „zwykłe”: z05 −1,533, z10 −1,105,
   z90 1,118, z95 1,574 (n = 12 938). `agents/_impl/agents.py::RiskAgent.evaluate`: koszyk
   z σ_EWMA 1 h i mediany σ dobowej z 30 dni (z `hist.close`) i nowe fakty `q10`, `q90`,
   `p_drop_5`, `p_rise_5` (dystrybuanta z).
5. `http_api/outlook.py::build`: zakres 80% i szanse z tych faktów zamiast `quantile_at` i `cdf`
   (l. 157–167). W dni z publikacją (`macro_event_in(now, 24)`) bez szans ruchu; szansa powyżej
   0,30 podawana jako „ponad 30%”. Bez świeżego dowodu Ryzyka bez liczb (dziś wpadłyby
   niezmierzone kwantyle ML).
6. Strona: `WykresPrzyszlosci.tsx:247` z liczbą z testu w komórce zamiast „w 9 na 10
   symulacji”; `lib/sygnaly.ts:302` bez „traktuj jako dolną granicę” po T1bs;
   `PerspektywaCeny.tsx:62` „8 na 10” dopiero po K3.

**P2 (warto)**

7. `paths.py::simulate`: σ wracająca do mediany z 30 dni (v_k = v̄ + φ^k (v_0 − v̄),
   T½ = 48 h). Sama nie wystarcza (87,6% / 86,3%), ale z mapą odsuwa poziomy od skraju 2000
   ścieżek (7 dni, „bardzo niskie”: 1,6–97,4% zamiast 0,15–99,75%). Alternatywa: N_SIMS =
   10 000 dla 168 h.
8. Mapa PIT osobno dla kroków pośrednich wachlarza (dziś w połowie horyzontu 92,9% i 91,9%).
9. Agent Ryzyko K2 (mnożniki q05–q95 i ES w stanie HMM: trend wzrostowy −1,760 / 1,804;
   wysoka zmienność −1,329 / 1,568; skrajne wahania −1,562 / 1,559), plus Kupiec i Christoffersen
   w raporcie walk-forward (`agents/_impl/walkforward.py`, metryki przy `group_metrics`).
10. Ten sam pomiar dla zakresu ML (z dziennika walk-forward ML) i conformal per stan.

**P3 (później)**

11. ACI jako strażnik na żywo nad mapą (sam ACI nie naprawia koszyków).
12. Osobna kalibracja dni FOMC/CPI, gdy będzie ≥ 100 dni z publikacją w teście.
13. Mediana ważona w fuzji (wagi 98,26 i 98,11): opisać wprost, że ocena łączna = Ryzyko,
    albo zmienić regułę.

## 8. Co zmierzone, a czego nie

Zmierzone (Binance spot 1 h, decyzja 00:00 UTC, test 2024–2026): wszystko w tabeli 6 poza
wierszem ML.

Niesprawdzone:

- świece OKX/Bybit z bazy aplikacji. Zgodność ogólnych liczb jest dobra (87,0 wobec 87,04),
  ale komórki mogą się różnić;
- decyzje o innej godzinie niż 00:00 UTC (aplikacja liczy co godzinę);
- etykiety stanu z walk-forward (użyłem parametrów produkcyjnych HMM, które znają test);
- Model ML i agent Historyczny;
- kroki wachlarza poza 50% i 100% horyzontu;
- pasma conformal S8/S10 (`confident`), które mają własny pomiar;
- poprawka na wielokrotne porównania. Około 15 grup × 12 koszy na wariant, więc pojedyncze
  „istotne” komórki mogą być przypadkowe;
- rekalibracje dobierałem, patrząc na wynik testu (kilka wariantów). Test 2024–2026 jest więc
  częściowo „oglądany”: przed nazwaniem tego „pewnością” potrzebny jest dziennik na żywo
  (S46: 30 dni).

Pliki: `dane.py`, `sciezki.py` (→ `sciezki.npz`), `ryzyko.py` (→ `ryzyko.npz`), `stan.py`
(→ `stan.npz`), `ocena_sciezek.py`, `ocena_sciezek2.py`, `ocena_sciezek3.py`, `sciezki_mr.py`,
`ocena_mr.py`, `ocena_ryzyka.py`, `ocena_outlook2.py`, `es.py`, `propozycja_konfiguracji.py`;
wyniki w `ocena_*.json` i `propozycja_*.json`. Wszystko w
`/private/tmp/claude-503/s/013632541819/scratchpad/s27c/`.
