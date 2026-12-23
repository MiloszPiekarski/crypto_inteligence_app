# Mózg AI M3: drugie badanie rodzin po M57 i M58 (brain-study, 22.12.2026 wieczór)

Przebieg `brain-study.yml` 51150732844 na `main` `59a59c56` (job 158038337643, 21:08–22:34 UTC;
obraz `sha-59a59c56` dla OKX, `sha-9922872e` dla Bybit, bo w trakcie wdrożono #482; kod Mózgu
w obu taki sam, hash `f94276363ee4`). Pierwszy przebieg z fundingiem w etykietach i progiem
kosztu ≤ 0,25 R (M57) oraz stopem carry na horyzoncie pozycji (M58). Walk-forward na historii
przed zamrożonym okresem (2026-06-22 – 2026-12-21 nietknięty, M55), 20 par na giełdę (w raporcie
z 22.12 rano „40 par” oznaczało 20 par × 2 giełdy), Holm krokowy na 161 podzbiorach na giełdę,
α rodzinne 0,005 (M53). Poprzednie badanie: `brain-study-2026-12-22.md` (przebieg 50970230729).

## Wynik (uczciwie: przewagi nadal brak)

Średnia R po kosztach w oknie dowodu, podzbiór „bez ML” (wszystkie epizody rodziny), min / mediana
/ max po parach; w nawiasie mediana z badania 22.12 rano (bez progu kosztu i fundingu).

| Rodzina        | OKX: pary, min / mediana / max                | Bybit: pary, min / mediana / max | Dodatnich | Odrzuconych |
| -------------- | --------------------------------------------- | -------------------------------- | --------- | ----------- |
| breakout       | 20: −0,115 / −0,084 / −0,036 (−0,083)         | 20: −0,124 / −0,076 / −0,045     | 0         | 0           |
| mean_reversion | 20: −0,363 / −0,209 / −0,155 (−0,414)         | 20: −0,347 / −0,219 / −0,120     | 0         | 0           |
| squeeze        | 19: −0,367 / −0,216 / −0,105 (−0,427)         | 19: −0,422 / −0,226 / −0,077     | 0         | 0           |
| carry          | 0 (wszystkie pary: za mało epizodów w oknach) | 0 (jak OKX)                      | —         | —           |

- **Próg kosztu działa, ale nie tworzy przewagi.** Powrót do średniej i ściśnięcie straciły
  połowę straty (mediana z ok. −0,42 R do ok. −0,22 R), bo odpadły transakcje z wąskim stopem
  (47–57% kandydatów, tabela niżej). Wybicie bez zmian (−0,08 R): próg odrzuca tylko 2–3%
  kandydatów, bo stop jest szeroki. Żadna para, rodzina ani giełda nie ma dodatniej średniej;
  żaden z 322 podzbiorów nie przeszedł Holma.
- **Carry nie da się już ocenić na jednej parze.** Po M58 stop obejmuje zmienność 8 h, więc
  epizod trwa zwykle do limitu czasu, a kandydaci są tylko przy stawce fundingu poza ±0,05%.
  Para ma 51–768 epizodów w 6 latach (rano 1447–18 373, z wąskim stopem), a okna wymagają
  ≥ 200 / 50 / 50. To skutek budowy rodziny (rzadkie zdarzenie, długa pozycja), nie błąd.
- **Filtr ML nadal bez dowodu w żadną stronę.** Podzbiory „z ML” (zgodność ≥ 14/20
  i mediana > 0) mają łącznie 1311 (OKX) i 1275 (Bybit) epizodów rozsianych po 51 podzbiorach,
  zwykle n < 100 na podzbiór (< `MIN_N` = 200). Wśród podzbiorów z n ≥ 30 dodatnią średnią
  ma 3 z 16 (OKX) i 4 z 16 (Bybit), wszystkie przy breakout i bez istotności.
- TRX: ściśnięcie ma za mało epizodów w oknach na obu giełdach (stąd 19 par).

Próg kosztu (M57), kandydaci wszystkich par:

| Rodzina        | OKX: przed / po / odrzucone   | Bybit: przed / po / odrzucone |
| -------------- | ----------------------------- | ----------------------------- |
| breakout       | 1 208 760 / 1 180 422 / 2,3%  | 1 043 400 / 1 015 521 / 2,7%  |
| carry          | 1 387 152 / 1 369 319 / 1,3%  | 2 805 360 / 2 753 625 / 1,8%  |
| mean_reversion | 3 937 455 / 2 087 555 / 47,0% | 3 317 866 / 1 660 850 / 49,9% |
| squeeze        | 1 017 339 / 481 258 / 52,7%   | 859 043 / 371 276 / 56,8%     |

## Decyzja M59 (decyzja asystenta, zgoda ogólna właściciela 16.12.2026)

**Badanie łączne: jeden zespół na rodzinę ze wszystkich par giełdy** (`study --pooled`,
`brain-study.yml` uruchamia je zamiast badania par; wynik par z tym kodem jest w tym raporcie). Specyfikacja (`mozg-ai.md`, moduł 5) mówi
o „zespole 20 modeli z jego rodziny setupów”, nie o modelu na parę; badanie na parze było
uproszczeniem, które przy 20 parach dzieli dane na 20 części. Łączenie:

- daje carry ok. 20 × 50–770 epizodów (wystarczy na okna) i filtrowi ML podzbiory „z ML”
  rzędu setek, czyli powyżej `MIN_N`;
- liczy okna na **wspólnym kalendarzu** (od najwcześniejszej świecy par do granicy zamrożenia,
  te same proporcje 60/80%), więc trening żadnej pary nie widzi okresu dowodu innej; ruchy
  rynku są wspólne dla par, więc okna na parę przeciekałyby przez korelację;
- sortuje epizody po chwili decyzji, więc bloki bootstrapu (3 tygodnie) idą po czasie, nie po
  parach;
- testuje na giełdę tylko 4 rodziny × do 3 podzbiorów (Holm na podzbiorach łącznych; pary nie
  mają w tym trybie własnych prób, bo ich wynik przy tym kodzie już znamy, a każdy zbędny test
  zaostrza próg dla wszystkich), a w rejestrze to nowa próba `m3-<rodzina>` pod nazwą
  `<giełda>-perp-pooled`;
- na zamrożonym okresie podlega tym samym zasadom co para: jedna próba i tylko po próbie
  walk-forward łącznej z ≥ 300 epizodami (M55, M56); walk-forward pary nie otwiera próby
  łącznej.

Decyzja wynika z budowy badania (liczność, spójność ze specyfikacją), nie z wyniku: dla wszystkich
rodzin raport par jest ujemny i łączenie nie może zmienić znaku średniej „bez ML”. Może tylko
pokazać, czy filtr ML na większej próbie wybiera podzbiór z dodatnią dolną granicą, i ocenić
carry. `brain-frozen.yml` nadal nie jest uruchamiany (M56): brak kandydata.

## Decyzja M60 (decyzja asystenta, zgoda ogólna właściciela 16.12.2026)

**Horyzont godzinowy w tym samym przebiegu** (`study --pooled --bar-minutes 60`): skaner liczy
rodziny na świecach 1 h złożonych z minut, a etykieta, koszt, funding i cechy zostają na
świecach 1 min (dokładna kolejność stopu i celu). Specyfikacja dopuszcza „horyzont od minut do
dni”; na świecach 1 min koszt 0,16% był dużą częścią ryzyka, na 1 h stopy są kilka razy
szersze, więc koszt to mały ułamek R. Parametry ustalone przed badaniem w tych samych
proporcjach co wariant minutowy (`HOURLY`): okno 48 h, trend 240 h, trzymanie wybicia
i ściśnięcia 72 h, powrotu 48 h, carry 24 h ze stopem z ATR(24 h) × √24. Świeca 1 h jest znana
dopiero po swojej ostatniej minucie (także przy brakujących minutach), więc decyzja nie
wyprzedza danych. W rejestrze to osobne rodziny prób `m3-<rodzina>-1h`: walk-forward minutowy
nie otwiera zamrożonego okresu godzinowego i odwrotnie. Testy: złożenie świec niezależnie
(Hypothesis, z dziurami), decyzja po końcu godziny, prefiks bez zaglądania w przyszłość, stop
carry z ATR godzin liczonym niezależnie, osobna rodzina prób; 3 mutacje złapane.

Dalej:

1. Wejście zleceniem z limitem (prowizja maker 0,02% zamiast taker 0,05% i bez poślizgu)
   z modelem wypełnień z M2, z karą za niewypełnione wejścia: decyzja M61 (roadmapa),
   `study --entry limit`, workflow `brain-study-limit.yml` (ten sam kontener, osobne rodziny
   prób `…-limit`), uruchamiany po `brain-study` w tym samym PR.
2. Cechy z M43 (czas odbioru, przepływ arkusza, znikające zlecenia), gdy archiwum minutowe
   będzie miało dość dni.

## Surowy raport z przebiegu

```text
obraz: sha-59a59c56e66fb9fcab99c903ab8005b89bd47782
# Mózg AI M3: badanie rodzin, walk-forward przed zamrożeniem

Kod f94276363ee4; zamrożony okres 2026-06-22 – 2026-12-21. Wynik w R po kosztach w oknie dowodu; „z ML” = zgodność ≥ 14/20 i mediana > 0. Holm krokowy na 161 podzbiorach przebiegu (α rodzinne 0,005, M53), dolne granice z poprawką Cornisha-Fishera.

| Para | Rodzina | Epizody | Pokrycie 80% | Podzbiór | n | Średnia R | Odch. | p | Poziom | Odrzucona | Dolna granica |
| ---- | ------- | ------- | ------------ | -------- | - | --------- | ----- | - | ------ | --------- | ------------- |
| AAVE-USDT | breakout | 5086 | 0.7979 | bez ML | 1024 | -0.0824 | 0.0343 | 1.0000 | 0.0000 | nie | — |
| AAVE-USDT | breakout | 5086 | 0.7979 | z ML | 48 | -0.0797 | 0.1096 | 1.0000 | 0.0000 | nie | — |
| AAVE-USDT | breakout | 5086 | 0.7979 | z ML − bez ML | 48 | 0.0026 | 0.0829 | 1.0000 | 0.0000 | nie | — |
| AAVE-USDT | mean_reversion | 12648 | 0.7982 | bez ML | 2057 | -0.2707 | 0.0723 | 1.0000 | 0.0000 | nie | — |
| AAVE-USDT | mean_reversion | 12648 | 0.7982 | z ML | 8 | -0.6996 | 0.2987 | 1.0000 | 0.0000 | nie | — |
| AAVE-USDT | mean_reversion | 12648 | 0.7982 | z ML − bez ML | 8 | -0.4289 | 0.2205 | 1.0000 | 0.0000 | nie | — |
| AAVE-USDT | squeeze | 3255 | 0.7968 | bez ML | 556 | -0.2247 | 0.0711 | 1.0000 | 0.0000 | nie | — |
| AAVE-USDT | squeeze | 3255 | 0.7968 | z ML | 2 | -1.2149 | 0.0058 | 1.0000 | 0.0000 | nie | — |
| AAVE-USDT | squeeze | 3255 | 0.7968 | z ML − bez ML | 2 | -0.9903 | 0.0703 | 1.0000 | 0.0000 | nie | — |
| AAVE-USDT | carry | 141 | za mało epizodów w oknach | | | | | | | | |
| ADA-USDT | breakout | 5614 | 0.8033 | bez ML | 1139 | -0.0963 | 0.0321 | 0.9978 | 0.0000 | nie | -0.2153 |
| ADA-USDT | breakout | 5614 | 0.8033 | z ML | 93 | -0.0580 | 0.0847 | 1.0000 | 0.0000 | nie | — |
| ADA-USDT | breakout | 5614 | 0.8033 | z ML − bez ML | 93 | 0.0382 | 0.0766 | 1.0000 | 0.0000 | nie | — |
| ADA-USDT | mean_reversion | 12432 | 0.7978 | bez ML | 2146 | -0.2754 | 0.0580 | 1.0000 | 0.0000 | nie | -0.5890 |
| ADA-USDT | mean_reversion | 12432 | 0.7978 | z ML | 12 | 0.6839 | 0.6186 | 1.0000 | 0.0000 | nie | — |
| ADA-USDT | mean_reversion | 12432 | 0.7978 | z ML − bez ML | 12 | 0.9594 | 0.3242 | 1.0000 | 0.0000 | nie | — |
| ADA-USDT | squeeze | 3108 | 0.802 | bez ML | 510 | -0.3035 | 0.0727 | 1.0000 | 0.0000 | nie | -0.5975 |
| ADA-USDT | squeeze | 3108 | 0.802 | z ML | 4 | -1.2193 | 0.0212 | 1.0000 | 0.0000 | nie | — |
| ADA-USDT | squeeze | 3108 | 0.802 | z ML − bez ML | 4 | -0.9158 | 0.0797 | 1.0000 | 0.0000 | nie | — |
| ADA-USDT | carry | 124 | za mało epizodów w oknach | | | | | | | | |
| APT-USDT | breakout | 3396 | 0.8042 | bez ML | 674 | -0.0944 | 0.0415 | 1.0000 | 0.0000 | nie | — |
| APT-USDT | breakout | 3396 | 0.8042 | z ML | 20 | 0.0460 | 0.2466 | 1.0000 | 0.0000 | nie | — |
| APT-USDT | breakout | 3396 | 0.8042 | z ML − bez ML | 20 | 0.1403 | 0.2336 | 1.0000 | 0.0000 | nie | — |
| APT-USDT | mean_reversion | 8279 | 0.7987 | bez ML | 1555 | -0.2098 | 0.0411 | 1.0000 | 0.0000 | nie | — |
| APT-USDT | mean_reversion | 8279 | 0.7987 | z ML | 14 | 0.2191 | 0.4021 | 1.0000 | 0.0000 | nie | — |
| APT-USDT | mean_reversion | 8279 | 0.7987 | z ML − bez ML | 14 | 0.4289 | 0.2506 | 1.0000 | 0.0000 | nie | — |
| APT-USDT | squeeze | 2091 | 0.799 | bez ML | 408 | -0.2975 | 0.0768 | 1.0000 | 0.0000 | nie | — |
| APT-USDT | squeeze | 2091 | 0.799 | z ML | 3 | -0.0092 | 1.1809 | 1.0000 | 0.0000 | nie | — |
| APT-USDT | squeeze | 2091 | 0.799 | z ML − bez ML | 3 | 0.2883 | 1.1176 | 1.0000 | 0.0000 | nie | — |
| APT-USDT | carry | 340 | za mało epizodów w oknach | | | | | | | | |
| ATOM-USDT | breakout | 5558 | 0.805 | bez ML | 1123 | -0.0812 | 0.0324 | 0.9946 | 0.0000 | nie | -0.2148 |
| ATOM-USDT | breakout | 5558 | 0.805 | z ML | 67 | -0.3546 | 0.0816 | 1.0000 | 0.0000 | nie | — |
| ATOM-USDT | breakout | 5558 | 0.805 | z ML − bez ML | 67 | -0.2735 | 0.0877 | 1.0000 | 0.0000 | nie | — |
| ATOM-USDT | mean_reversion | 12721 | 0.7972 | bez ML | 1770 | -0.2020 | 0.0312 | 1.0000 | 0.0000 | nie | -0.3272 |
| ATOM-USDT | mean_reversion | 12721 | 0.7972 | z ML | 16 | 0.2738 | 0.4341 | 1.0000 | 0.0000 | nie | — |
| ATOM-USDT | mean_reversion | 12721 | 0.7972 | z ML − bez ML | 16 | 0.4758 | 0.2952 | 1.0000 | 0.0000 | nie | — |
| ATOM-USDT | squeeze | 3124 | 0.8045 | bez ML | 440 | -0.1779 | 0.0754 | 0.9897 | 0.0000 | nie | -0.4690 |
| ATOM-USDT | carry | 231 | za mało epizodów w oknach | | | | | | | | |
| AVAX-USDT | breakout | 5268 | 0.8019 | bez ML | 1060 | -0.0360 | 0.0346 | 1.0000 | 0.0000 | nie | — |
| AVAX-USDT | breakout | 5268 | 0.8019 | z ML | 51 | 0.0169 | 0.1387 | 1.0000 | 0.0000 | nie | — |
| AVAX-USDT | breakout | 5268 | 0.8019 | z ML − bez ML | 51 | 0.0529 | 0.1209 | 1.0000 | 0.0000 | nie | — |
| AVAX-USDT | mean_reversion | 13177 | 0.7963 | bez ML | 1885 | -0.2059 | 0.0307 | 1.0000 | 0.0000 | nie | — |
| AVAX-USDT | mean_reversion | 13177 | 0.7963 | z ML | 21 | 0.3677 | 0.3311 | 1.0000 | 0.0000 | nie | — |
| AVAX-USDT | mean_reversion | 13177 | 0.7963 | z ML − bez ML | 21 | 0.5736 | 0.2611 | 1.0000 | 0.0000 | nie | — |
| AVAX-USDT | squeeze | 3283 | 0.789 | bez ML | 455 | -0.1491 | 0.0761 | 1.0000 | 0.0000 | nie | — |
| AVAX-USDT | carry | 219 | za mało epizodów w oknach | | | | | | | | |
| BCH-USDT | breakout | 5949 | 0.7979 | bez ML | 1168 | -0.1148 | 0.0318 | 0.9998 | 0.0000 | nie | -0.2405 |
| BCH-USDT | breakout | 5949 | 0.7979 | z ML | 48 | -0.0732 | 0.1057 | 1.0000 | 0.0000 | nie | — |
| BCH-USDT | breakout | 5949 | 0.7979 | z ML − bez ML | 48 | 0.0417 | 0.0957 | 1.0000 | 0.0000 | nie | — |
| BCH-USDT | mean_reversion | 11577 | 0.7961 | bez ML | 1658 | -0.1868 | 0.0380 | 1.0000 | 0.0000 | nie | -0.3368 |
| BCH-USDT | mean_reversion | 11577 | 0.7961 | z ML | 8 | 0.1035 | 0.4814 | 1.0000 | 0.0000 | nie | — |
| BCH-USDT | mean_reversion | 11577 | 0.7961 | z ML − bez ML | 8 | 0.2903 | 0.2921 | 1.0000 | 0.0000 | nie | — |
| BCH-USDT | squeeze | 2801 | 0.8031 | bez ML | 391 | -0.1451 | 0.0889 | 0.9461 | 0.0000 | nie | -0.4819 |
| BCH-USDT | carry | 186 | za mało epizodów w oknach | | | | | | | | |
| BTC-USDT | breakout | 5574 | 0.8025 | bez ML | 1048 | -0.0949 | 0.0335 | 0.9972 | 0.0000 | nie | -0.2246 |
| BTC-USDT | breakout | 5574 | 0.8025 | z ML | 21 | -0.2214 | 0.1441 | 1.0000 | 0.0000 | nie | — |
| BTC-USDT | breakout | 5574 | 0.8025 | z ML − bez ML | 21 | -0.1265 | 0.1464 | 1.0000 | 0.0000 | nie | — |
| BTC-USDT | mean_reversion | 6269 | 0.8023 | bez ML | 683 | -0.2193 | 0.0473 | 1.0000 | 0.0000 | nie | -0.4098 |
| BTC-USDT | mean_reversion | 6269 | 0.8023 | z ML | 5 | 1.3781 | 0.3767 | 1.0000 | 0.0000 | nie | — |
| BTC-USDT | mean_reversion | 6269 | 0.8023 | z ML − bez ML | 5 | 1.5973 | 0.4202 | 1.0000 | 0.0000 | nie | — |
| BTC-USDT | squeeze | 1209 | 0.7826 | bez ML | 92 | -0.3668 | 0.1571 | 1.0000 | 0.0000 | nie | — |
| BTC-USDT | carry | 59 | za mało epizodów w oknach | | | | | | | | |
| DOGE-USDT | breakout | 5463 | 0.8038 | bez ML | 1106 | -0.0673 | 0.0335 | 0.9795 | 0.0000 | nie | -0.2067 |
| DOGE-USDT | breakout | 5463 | 0.8038 | z ML | 28 | -0.0845 | 0.1575 | 1.0000 | 0.0000 | nie | — |
| DOGE-USDT | breakout | 5463 | 0.8038 | z ML − bez ML | 28 | -0.0172 | 0.1322 | 1.0000 | 0.0000 | nie | — |
| DOGE-USDT | mean_reversion | 12282 | 0.7978 | bez ML | 2003 | -0.2088 | 0.0330 | 1.0000 | 0.0000 | nie | -0.3403 |
| DOGE-USDT | mean_reversion | 12282 | 0.7978 | z ML | 16 | -0.1800 | 0.2591 | 1.0000 | 0.0000 | nie | — |
| DOGE-USDT | mean_reversion | 12282 | 0.7978 | z ML − bez ML | 16 | 0.0288 | 0.1858 | 1.0000 | 0.0000 | nie | — |
| DOGE-USDT | squeeze | 2910 | 0.8025 | bez ML | 476 | -0.1634 | 0.0741 | 0.9878 | 0.0000 | nie | -0.4725 |
| DOGE-USDT | squeeze | 2910 | 0.8025 | z ML | 5 | 0.2206 | 0.8618 | 1.0000 | 0.0000 | nie | — |
| DOGE-USDT | squeeze | 2910 | 0.8025 | z ML − bez ML | 5 | 0.3840 | 0.8306 | 1.0000 | 0.0000 | nie | — |
| DOGE-USDT | carry | 133 | za mało epizodów w oknach | | | | | | | | |
| DOT-USDT | breakout | 5239 | 0.8006 | bez ML | 1043 | -0.0634 | 0.0342 | 0.9696 | 0.0000 | nie | -0.2045 |
| DOT-USDT | breakout | 5239 | 0.8006 | z ML | 88 | -0.1808 | 0.0939 | 1.0000 | 0.0000 | nie | — |
| DOT-USDT | breakout | 5239 | 0.8006 | z ML − bez ML | 88 | -0.1173 | 0.0775 | 1.0000 | 0.0000 | nie | — |
| DOT-USDT | mean_reversion | 12097 | 0.7985 | bez ML | 1990 | -0.2453 | 0.0678 | 1.0000 | 0.0000 | nie | -0.6348 |
| DOT-USDT | mean_reversion | 12097 | 0.7985 | z ML | 15 | -6.0392 | 6.2830 | 1.0000 | 0.0000 | nie | — |
| DOT-USDT | mean_reversion | 12097 | 0.7985 | z ML − bez ML | 15 | -5.7939 | 4.6586 | 1.0000 | 0.0000 | nie | — |
| DOT-USDT | squeeze | 2972 | 0.8104 | bez ML | 501 | -0.1418 | 0.0725 | 0.9760 | 0.0000 | nie | -0.4394 |
| DOT-USDT | squeeze | 2972 | 0.8104 | z ML | 1 | -1.2604 | 0.0000 | 1.0000 | 0.0000 | nie | — |
| DOT-USDT | squeeze | 2972 | 0.8104 | z ML − bez ML | 1 | -1.1186 | 0.0624 | 1.0000 | 0.0000 | nie | — |
| DOT-USDT | carry | 171 | za mało epizodów w oknach | | | | | | | | |
| ETC-USDT | breakout | 5924 | 0.807 | bez ML | 1166 | -0.0865 | 0.0321 | 0.9956 | 0.0000 | nie | -0.2089 |
| ETC-USDT | breakout | 5924 | 0.807 | z ML | 50 | -0.2562 | 0.1197 | 1.0000 | 0.0000 | nie | — |
| ETC-USDT | breakout | 5924 | 0.807 | z ML − bez ML | 50 | -0.1697 | 0.1398 | 1.0000 | 0.0000 | nie | — |
| ETC-USDT | mean_reversion | 12722 | 0.7974 | bez ML | 1802 | -0.2254 | 0.0314 | 1.0000 | 0.0000 | nie | -0.3631 |
| ETC-USDT | mean_reversion | 12722 | 0.7974 | z ML | 10 | 0.9816 | 0.7097 | 1.0000 | 0.0000 | nie | — |
| ETC-USDT | mean_reversion | 12722 | 0.7974 | z ML − bez ML | 10 | 1.2069 | 0.6227 | 1.0000 | 0.0000 | nie | — |
| ETC-USDT | squeeze | 2940 | 0.8054 | bez ML | 411 | -0.2556 | 0.0800 | 0.9989 | 0.0000 | nie | -0.5569 |
| ETC-USDT | carry | 294 | za mało epizodów w oknach | | | | | | | | |
| ETH-USDT | breakout | 5769 | 0.8003 | bez ML | 1162 | -0.0580 | 0.0329 | 0.9590 | 0.0000 | nie | -0.1839 |
| ETH-USDT | breakout | 5769 | 0.8003 | z ML | 71 | -0.0524 | 0.1065 | 1.0000 | 0.0000 | nie | — |
| ETH-USDT | breakout | 5769 | 0.8003 | z ML − bez ML | 71 | 0.0057 | 0.0911 | 1.0000 | 0.0000 | nie | — |
| ETH-USDT | mean_reversion | 9892 | 0.799 | bez ML | 1662 | -0.2546 | 0.0326 | 1.0000 | 0.0000 | nie | -0.3844 |
| ETH-USDT | mean_reversion | 9892 | 0.799 | z ML | 13 | -0.0207 | 0.4152 | 1.0000 | 0.0000 | nie | — |
| ETH-USDT | mean_reversion | 9892 | 0.799 | z ML − bez ML | 13 | 0.2339 | 0.2713 | 1.0000 | 0.0000 | nie | — |
| ETH-USDT | squeeze | 2154 | 0.8121 | bez ML | 346 | -0.3298 | 0.0827 | 0.9999 | 0.0000 | nie | -0.6462 |
| ETH-USDT | squeeze | 2154 | 0.8121 | z ML | 16 | -0.5868 | 0.3610 | 1.0000 | 0.0000 | nie | — |
| ETH-USDT | squeeze | 2154 | 0.8121 | z ML − bez ML | 16 | -0.2571 | 0.2895 | 1.0000 | 0.0000 | nie | — |
| ETH-USDT | carry | 82 | za mało epizodów w oknach | | | | | | | | |
| FIL-USDT | breakout | 5441 | 0.8097 | bez ML | 1067 | -0.0836 | 0.0339 | 0.9943 | 0.0000 | nie | -0.2255 |
| FIL-USDT | breakout | 5441 | 0.8097 | z ML | 24 | -0.0427 | 0.2081 | 1.0000 | 0.0000 | nie | — |
| FIL-USDT | breakout | 5441 | 0.8097 | z ML − bez ML | 24 | 0.0409 | 0.1911 | 1.0000 | 0.0000 | nie | — |
| FIL-USDT | mean_reversion | 13213 | 0.801 | bez ML | 2387 | -0.1795 | 0.0275 | 1.0000 | 0.0000 | nie | -0.2934 |
| FIL-USDT | mean_reversion | 13213 | 0.801 | z ML | 11 | 0.1481 | 0.6711 | 1.0000 | 0.0000 | nie | — |
| FIL-USDT | mean_reversion | 13213 | 0.801 | z ML − bez ML | 11 | 0.3276 | 0.6404 | 1.0000 | 0.0000 | nie | — |
| FIL-USDT | squeeze | 3246 | 0.8037 | bez ML | 596 | -0.1051 | 0.0732 | 0.9308 | 0.0000 | nie | -0.4405 |
| FIL-USDT | carry | 174 | za mało epizodów w oknach | | | | | | | | |
| LINK-USDT | breakout | 5739 | 0.7967 | bez ML | 1156 | -0.0837 | 0.0358 | 0.9899 | 0.0000 | nie | -0.2258 |
| LINK-USDT | breakout | 5739 | 0.7967 | z ML | 104 | -0.1470 | 0.0781 | 1.0000 | 0.0000 | nie | — |
| LINK-USDT | breakout | 5739 | 0.7967 | z ML − bez ML | 104 | -0.0633 | 0.0730 | 1.0000 | 0.0000 | nie | — |
| LINK-USDT | mean_reversion | 13876 | 0.801 | bez ML | 2095 | -0.2221 | 0.0299 | 1.0000 | 0.0000 | nie | -0.3473 |
| LINK-USDT | mean_reversion | 13876 | 0.801 | z ML | 14 | 0.1751 | 0.4837 | 1.0000 | 0.0000 | nie | — |
| LINK-USDT | mean_reversion | 13876 | 0.801 | z ML − bez ML | 14 | 0.3972 | 0.2773 | 1.0000 | 0.0000 | nie | — |
| LINK-USDT | squeeze | 3545 | 0.816 | bez ML | 511 | -0.2918 | 0.0698 | 1.0000 | 0.0000 | nie | -0.5693 |
| LINK-USDT | squeeze | 3545 | 0.816 | z ML | 1 | -1.2104 | 0.0000 | 1.0000 | 0.0000 | nie | — |
| LINK-USDT | squeeze | 3545 | 0.816 | z ML − bez ML | 1 | -0.9186 | 0.0580 | 1.0000 | 0.0000 | nie | — |
| LINK-USDT | carry | 104 | za mało epizodów w oknach | | | | | | | | |
| LTC-USDT | breakout | 5967 | 0.8029 | bez ML | 1167 | -0.1060 | 0.0316 | 0.9997 | 0.0000 | nie | -0.2368 |
| LTC-USDT | breakout | 5967 | 0.8029 | z ML | 41 | -0.1632 | 0.1390 | 1.0000 | 0.0000 | nie | — |
| LTC-USDT | breakout | 5967 | 0.8029 | z ML − bez ML | 41 | -0.0572 | 0.1122 | 1.0000 | 0.0000 | nie | — |
| LTC-USDT | mean_reversion | 11581 | 0.7971 | bez ML | 1612 | -0.1934 | 0.0327 | 1.0000 | 0.0000 | nie | -0.3188 |
| LTC-USDT | mean_reversion | 11581 | 0.7971 | z ML | 8 | -0.0862 | 0.3093 | 1.0000 | 0.0000 | nie | — |
| LTC-USDT | mean_reversion | 11581 | 0.7971 | z ML − bez ML | 8 | 0.1072 | 0.1835 | 1.0000 | 0.0000 | nie | — |
| LTC-USDT | squeeze | 2792 | 0.8209 | bez ML | 363 | -0.2222 | 0.0833 | 0.9945 | 0.0000 | nie | -0.5266 |
| LTC-USDT | carry | 103 | za mało epizodów w oknach | | | | | | | | |
| NEAR-USDT | breakout | 5002 | 0.7996 | bez ML | 988 | -0.0855 | 0.0365 | 1.0000 | 0.0000 | nie | — |
| NEAR-USDT | breakout | 5002 | 0.7996 | z ML | 55 | -0.1238 | 0.0994 | 1.0000 | 0.0000 | nie | — |
| NEAR-USDT | breakout | 5002 | 0.7996 | z ML − bez ML | 55 | -0.0383 | 0.0777 | 1.0000 | 0.0000 | nie | — |
| NEAR-USDT | mean_reversion | 14070 | 0.8013 | bez ML | 2315 | -0.1555 | 0.0282 | 1.0000 | 0.0000 | nie | — |
| NEAR-USDT | mean_reversion | 14070 | 0.8013 | z ML | 14 | 0.1801 | 0.4508 | 1.0000 | 0.0000 | nie | — |
| NEAR-USDT | mean_reversion | 14070 | 0.8013 | z ML − bez ML | 14 | 0.3355 | 0.2713 | 1.0000 | 0.0000 | nie | — |
| NEAR-USDT | squeeze | 3553 | 0.7972 | bez ML | 636 | -0.2141 | 0.0756 | 1.0000 | 0.0000 | nie | — |
| NEAR-USDT | carry | 249 | za mało epizodów w oknach | | | | | | | | |
| SOL-USDT | breakout | 4933 | 0.795 | bez ML | 1010 | -0.0901 | 0.0346 | 1.0000 | 0.0000 | nie | — |
| SOL-USDT | breakout | 4933 | 0.795 | z ML | 53 | 0.0330 | 0.1320 | 1.0000 | 0.0000 | nie | — |
| SOL-USDT | breakout | 4933 | 0.795 | z ML − bez ML | 53 | 0.1231 | 0.1219 | 1.0000 | 0.0000 | nie | — |
| SOL-USDT | mean_reversion | 12298 | 0.7994 | bez ML | 1610 | -0.2481 | 0.0338 | 1.0000 | 0.0000 | nie | — |
| SOL-USDT | mean_reversion | 12298 | 0.7994 | z ML | 7 | 0.2196 | 0.7332 | 1.0000 | 0.0000 | nie | — |
| SOL-USDT | mean_reversion | 12298 | 0.7994 | z ML − bez ML | 7 | 0.4677 | 0.3365 | 1.0000 | 0.0000 | nie | — |
| SOL-USDT | squeeze | 2961 | 0.8044 | bez ML | 363 | -0.2083 | 0.0910 | 1.0000 | 0.0000 | nie | — |
| SOL-USDT | squeeze | 2961 | 0.8044 | z ML | 4 | -0.3073 | 0.8796 | 1.0000 | 0.0000 | nie | — |
| SOL-USDT | squeeze | 2961 | 0.8044 | z ML − bez ML | 4 | -0.0990 | 0.7343 | 1.0000 | 0.0000 | nie | — |
| SOL-USDT | carry | 324 | za mało epizodów w oknach | | | | | | | | |
| TRX-USDT | breakout | 5335 | 0.803 | bez ML | 919 | -0.0865 | 0.0345 | 0.9958 | 0.0000 | nie | -0.2356 |
| TRX-USDT | breakout | 5335 | 0.803 | z ML | 9 | 0.0831 | 0.2582 | 1.0000 | 0.0000 | nie | — |
| TRX-USDT | breakout | 5335 | 0.803 | z ML − bez ML | 9 | 0.1696 | 0.2025 | 1.0000 | 0.0000 | nie | — |
| TRX-USDT | mean_reversion | 6711 | 0.7971 | bez ML | 276 | -0.3626 | 0.0710 | 1.0000 | 0.0000 | nie | -0.6496 |
| TRX-USDT | mean_reversion | 6711 | 0.7971 | z ML | 43 | -0.3183 | 0.1616 | 1.0000 | 0.0000 | nie | — |
| TRX-USDT | mean_reversion | 6711 | 0.7971 | z ML − bez ML | 43 | 0.0443 | 0.1652 | 1.0000 | 0.0000 | nie | — |
| TRX-USDT | squeeze | 1518 | za mało epizodów w oknach | | | | | | | | |
| TRX-USDT | carry | 295 | za mało epizodów w oknach | | | | | | | | |
| UNI-USDT | breakout | 5245 | 0.7987 | bez ML | 1058 | -0.0764 | 0.0341 | 1.0000 | 0.0000 | nie | — |
| UNI-USDT | breakout | 5245 | 0.7987 | z ML | 47 | -0.0664 | 0.1341 | 1.0000 | 0.0000 | nie | — |
| UNI-USDT | breakout | 5245 | 0.7987 | z ML − bez ML | 47 | 0.0100 | 0.1327 | 1.0000 | 0.0000 | nie | — |
| UNI-USDT | mean_reversion | 13366 | 0.7963 | bez ML | 2327 | -0.1911 | 0.0293 | 1.0000 | 0.0000 | nie | -0.2985 |
| UNI-USDT | mean_reversion | 13366 | 0.7963 | z ML | 8 | 1.2555 | 0.6762 | 1.0000 | 0.0000 | nie | — |
| UNI-USDT | mean_reversion | 13366 | 0.7963 | z ML − bez ML | 8 | 1.4466 | 0.7364 | 1.0000 | 0.0000 | nie | — |
| UNI-USDT | squeeze | 3417 | 0.8116 | bez ML | 621 | -0.2163 | 0.0636 | 1.0000 | 0.0000 | nie | — |
| UNI-USDT | squeeze | 3417 | 0.8116 | z ML | 8 | -1.2280 | 0.0125 | 1.0000 | 0.0000 | nie | — |
| UNI-USDT | squeeze | 3417 | 0.8116 | z ML − bez ML | 8 | -1.0117 | 0.0659 | 1.0000 | 0.0000 | nie | — |
| UNI-USDT | carry | 146 | za mało epizodów w oknach | | | | | | | | |
| XLM-USDT | breakout | 5538 | 0.8059 | bez ML | 1118 | -0.0842 | 0.0326 | 0.9953 | 0.0000 | nie | -0.2154 |
| XLM-USDT | breakout | 5538 | 0.8059 | z ML | 48 | -0.0356 | 0.1036 | 1.0000 | 0.0000 | nie | — |
| XLM-USDT | breakout | 5538 | 0.8059 | z ML − bez ML | 48 | 0.0486 | 0.0788 | 1.0000 | 0.0000 | nie | — |
| XLM-USDT | mean_reversion | 10372 | 0.8008 | bez ML | 1857 | -0.1941 | 0.0311 | 1.0000 | 0.0000 | nie | -0.3109 |
| XLM-USDT | mean_reversion | 10372 | 0.8008 | z ML | 8 | -0.0875 | 0.4708 | 1.0000 | 0.0000 | nie | — |
| XLM-USDT | mean_reversion | 10372 | 0.8008 | z ML − bez ML | 8 | 0.1066 | 0.3941 | 1.0000 | 0.0000 | nie | — |
| XLM-USDT | squeeze | 2649 | 0.7927 | bez ML | 468 | -0.1621 | 0.0735 | 0.9827 | 0.0000 | nie | -0.4278 |
| XLM-USDT | squeeze | 2649 | 0.7927 | z ML | 3 | 0.0121 | 1.1842 | 1.0000 | 0.0000 | nie | — |
| XLM-USDT | squeeze | 2649 | 0.7927 | z ML − bez ML | 3 | 0.1742 | 1.1278 | 1.0000 | 0.0000 | nie | — |
| XLM-USDT | carry | 260 | za mało epizodów w oknach | | | | | | | | |
| XRP-USDT | breakout | 5870 | 0.799 | bez ML | 1144 | -0.0505 | 0.0327 | 0.9428 | 0.0000 | nie | -0.1921 |
| XRP-USDT | breakout | 5870 | 0.799 | z ML | 31 | 0.0702 | 0.1510 | 1.0000 | 0.0000 | nie | — |
| XRP-USDT | breakout | 5870 | 0.799 | z ML − bez ML | 31 | 0.1207 | 0.1426 | 1.0000 | 0.0000 | nie | — |
| XRP-USDT | mean_reversion | 11259 | 0.7989 | bez ML | 1676 | -0.2086 | 0.0321 | 1.0000 | 0.0000 | nie | -0.3463 |
| XRP-USDT | mean_reversion | 11259 | 0.7989 | z ML | 15 | -0.1578 | 0.2965 | 1.0000 | 0.0000 | nie | — |
| XRP-USDT | mean_reversion | 11259 | 0.7989 | z ML − bez ML | 15 | 0.0508 | 0.2105 | 1.0000 | 0.0000 | nie | — |
| XRP-USDT | squeeze | 2551 | 0.8098 | bez ML | 347 | -0.3263 | 0.0824 | 0.9999 | 0.0000 | nie | -0.6499 |
| XRP-USDT | squeeze | 2551 | 0.8098 | z ML | 1 | -1.1549 | 0.0000 | 1.0000 | 0.0000 | nie | — |
| XRP-USDT | squeeze | 2551 | 0.8098 | z ML − bez ML | 1 | -0.8286 | 0.0667 | 1.0000 | 0.0000 | nie | — |
| XRP-USDT | carry | 131 | za mało epizodów w oknach | | | | | | | | |

Próg kosztu (M57: koszt wejścia i wyjścia ≤ 0,25 R), kandydaci wszystkich par:

| Rodzina | Przed progiem | Po progu | Odrzucone |
| ------- | ------------- | -------- | --------- |
| breakout | 1208760 | 1180422 | 28338 (2.3%) |
| carry | 1387152 | 1369319 | 17833 (1.3%) |
| mean_reversion | 3937455 | 2087555 | 1849900 (47.0%) |
| squeeze | 1017339 | 481258 | 536081 (52.7%) |

Brak przewagi raportujemy tak samo jak przewagę; karty A/B tylko dla rodziny, która przejdzie część ekonomiczną G20c na zamrożonym okresie (jedna próba). Lata i reżimy zmienności z pokryciem warunkowym: wersja JSON (`--json`) i plik w `--out-dir`.
obraz: sha-9922872e63b3c75dd4ef9472150efc5525b59675
# Mózg AI M3: badanie rodzin, walk-forward przed zamrożeniem

Kod f94276363ee4; zamrożony okres 2026-06-22 – 2026-12-21. Wynik w R po kosztach w oknie dowodu; „z ML” = zgodność ≥ 14/20 i mediana > 0. Holm krokowy na 161 podzbiorach przebiegu (α rodzinne 0,005, M53), dolne granice z poprawką Cornisha-Fishera.

| Para | Rodzina | Epizody | Pokrycie 80% | Podzbiór | n | Średnia R | Odch. | p | Poziom | Odrzucona | Dolna granica |
| ---- | ------- | ------- | ------------ | -------- | - | --------- | ----- | - | ------ | --------- | ------------- |
| AAVE-USDT | breakout | 4680 | 0.7998 | bez ML | 939 | -0.0759 | 0.0353 | 1.0000 | 0.0000 | nie | — |
| AAVE-USDT | breakout | 4680 | 0.7998 | z ML | 12 | -0.0427 | 0.2540 | 1.0000 | 0.0000 | nie | — |
| AAVE-USDT | breakout | 4680 | 0.7998 | z ML − bez ML | 12 | 0.0332 | 0.2633 | 1.0000 | 0.0000 | nie | — |
| AAVE-USDT | mean_reversion | 11331 | 0.7971 | bez ML | 1873 | -0.2084 | 0.0310 | 1.0000 | 0.0000 | nie | — |
| AAVE-USDT | mean_reversion | 11331 | 0.7971 | z ML | 4 | -0.6242 | 0.2896 | 1.0000 | 0.0000 | nie | — |
| AAVE-USDT | mean_reversion | 11331 | 0.7971 | z ML − bez ML | 4 | -0.4157 | 0.2429 | 1.0000 | 0.0000 | nie | — |
| AAVE-USDT | squeeze | 2924 | 0.8025 | bez ML | 486 | -0.2206 | 0.0831 | 1.0000 | 0.0000 | nie | — |
| AAVE-USDT | squeeze | 2924 | 0.8025 | z ML | 6 | -0.6317 | 0.6041 | 1.0000 | 0.0000 | nie | — |
| AAVE-USDT | squeeze | 2924 | 0.8025 | z ML − bez ML | 6 | -0.4112 | 0.4676 | 1.0000 | 0.0000 | nie | — |
| AAVE-USDT | carry | 306 | za mało epizodów w oknach | | | | | | | | |
| ADA-USDT | breakout | 4822 | 0.7996 | bez ML | 963 | -0.1049 | 0.0351 | 1.0000 | 0.0000 | nie | — |
| ADA-USDT | breakout | 4822 | 0.7996 | z ML | 51 | -0.2048 | 0.1162 | 1.0000 | 0.0000 | nie | — |
| ADA-USDT | breakout | 4822 | 0.7996 | z ML − bez ML | 51 | -0.0998 | 0.1044 | 1.0000 | 0.0000 | nie | — |
| ADA-USDT | mean_reversion | 10049 | 0.7984 | bez ML | 1736 | -0.2414 | 0.0438 | 1.0000 | 0.0000 | nie | — |
| ADA-USDT | squeeze | 2498 | 0.8107 | bez ML | 412 | -0.4006 | 0.0784 | 1.0000 | 0.0000 | nie | — |
| ADA-USDT | squeeze | 2498 | 0.8107 | z ML | 3 | -1.1686 | 0.0101 | 1.0000 | 0.0000 | nie | — |
| ADA-USDT | squeeze | 2498 | 0.8107 | z ML − bez ML | 3 | -0.7680 | 0.0784 | 1.0000 | 0.0000 | nie | — |
| ADA-USDT | carry | 551 | za mało epizodów w oknach | | | | | | | | |
| APT-USDT | breakout | 3388 | 0.8018 | bez ML | 671 | -0.0924 | 0.0414 | 1.0000 | 0.0000 | nie | — |
| APT-USDT | breakout | 3388 | 0.8018 | z ML | 25 | -0.0109 | 0.1693 | 1.0000 | 0.0000 | nie | — |
| APT-USDT | breakout | 3388 | 0.8018 | z ML − bez ML | 25 | 0.0815 | 0.1602 | 1.0000 | 0.0000 | nie | — |
| APT-USDT | mean_reversion | 8310 | 0.7973 | bez ML | 1564 | -0.2288 | 0.0655 | 1.0000 | 0.0000 | nie | — |
| APT-USDT | mean_reversion | 8310 | 0.7973 | z ML | 12 | 0.0671 | 0.3973 | 1.0000 | 0.0000 | nie | — |
| APT-USDT | mean_reversion | 8310 | 0.7973 | z ML − bez ML | 12 | 0.2958 | 0.4212 | 1.0000 | 0.0000 | nie | — |
| APT-USDT | squeeze | 2111 | 0.8053 | bez ML | 416 | -0.3020 | 0.0757 | 1.0000 | 0.0000 | nie | — |
| APT-USDT | carry | 316 | za mało epizodów w oknach | | | | | | | | |
| ATOM-USDT | breakout | 4275 | 0.8049 | bez ML | 856 | -0.0699 | 0.0370 | 1.0000 | 0.0000 | nie | — |
| ATOM-USDT | breakout | 4275 | 0.8049 | z ML | 58 | -0.1561 | 0.1069 | 1.0000 | 0.0000 | nie | — |
| ATOM-USDT | breakout | 4275 | 0.8049 | z ML − bez ML | 58 | -0.0862 | 0.0876 | 1.0000 | 0.0000 | nie | — |
| ATOM-USDT | mean_reversion | 8636 | 0.7935 | bez ML | 1351 | -0.2007 | 0.0378 | 1.0000 | 0.0000 | nie | — |
| ATOM-USDT | mean_reversion | 8636 | 0.7935 | z ML | 9 | -0.2042 | 0.4525 | 1.0000 | 0.0000 | nie | — |
| ATOM-USDT | mean_reversion | 8636 | 0.7935 | z ML − bez ML | 9 | -0.0036 | 0.2593 | 1.0000 | 0.0000 | nie | — |
| ATOM-USDT | squeeze | 2141 | 0.7943 | bez ML | 350 | -0.2044 | 0.0907 | 1.0000 | 0.0000 | nie | — |
| ATOM-USDT | squeeze | 2141 | 0.7943 | z ML | 3 | -0.0131 | 1.1859 | 1.0000 | 0.0000 | nie | — |
| ATOM-USDT | squeeze | 2141 | 0.7943 | z ML − bez ML | 3 | 0.1913 | 1.0046 | 1.0000 | 0.0000 | nie | — |
| ATOM-USDT | carry | 274 | za mało epizodów w oknach | | | | | | | | |
| AVAX-USDT | breakout | 4365 | 0.8005 | bez ML | 877 | -0.0602 | 0.0376 | 1.0000 | 0.0000 | nie | — |
| AVAX-USDT | breakout | 4365 | 0.8005 | z ML | 108 | -0.1094 | 0.0837 | 1.0000 | 0.0000 | nie | — |
| AVAX-USDT | breakout | 4365 | 0.8005 | z ML − bez ML | 108 | -0.0492 | 0.0659 | 1.0000 | 0.0000 | nie | — |
| AVAX-USDT | mean_reversion | 10008 | 0.7953 | bez ML | 1529 | -0.1968 | 0.0343 | 1.0000 | 0.0000 | nie | — |
| AVAX-USDT | mean_reversion | 10008 | 0.7953 | z ML | 17 | -0.0797 | 0.3904 | 1.0000 | 0.0000 | nie | — |
| AVAX-USDT | mean_reversion | 10008 | 0.7953 | z ML − bez ML | 17 | 0.1171 | 0.3130 | 1.0000 | 0.0000 | nie | — |
| AVAX-USDT | squeeze | 2481 | 0.7784 | bez ML | 352 | -0.1903 | 0.0869 | 1.0000 | 0.0000 | nie | — |
| AVAX-USDT | squeeze | 2481 | 0.7784 | z ML | 5 | 0.9535 | 0.8691 | 1.0000 | 0.0000 | nie | — |
| AVAX-USDT | squeeze | 2481 | 0.7784 | z ML − bez ML | 5 | 1.1438 | 0.8189 | 1.0000 | 0.0000 | nie | — |
| AVAX-USDT | carry | 286 | za mało epizodów w oknach | | | | | | | | |
| BCH-USDT | breakout | 5106 | 0.8004 | bez ML | 1007 | -0.1244 | 0.0343 | 1.0000 | 0.0000 | nie | — |
| BCH-USDT | breakout | 5106 | 0.8004 | z ML | 24 | -0.1872 | 0.1762 | 1.0000 | 0.0000 | nie | — |
| BCH-USDT | breakout | 5106 | 0.8004 | z ML − bez ML | 24 | -0.0627 | 0.2091 | 1.0000 | 0.0000 | nie | — |
| BCH-USDT | mean_reversion | 9662 | 0.7941 | bez ML | 1316 | -0.3406 | 0.1331 | 1.0000 | 0.0000 | nie | — |
| BCH-USDT | mean_reversion | 9662 | 0.7941 | z ML | 10 | 0.3125 | 0.4082 | 1.0000 | 0.0000 | nie | — |
| BCH-USDT | mean_reversion | 9662 | 0.7941 | z ML − bez ML | 10 | 0.6531 | 0.2808 | 1.0000 | 0.0000 | nie | — |
| BCH-USDT | squeeze | 2323 | 0.8056 | bez ML | 319 | -0.2002 | 0.1024 | 1.0000 | 0.0000 | nie | — |
| BCH-USDT | carry | 694 | za mało epizodów w oknach | | | | | | | | |
| BTC-USDT | breakout | 5362 | 0.8006 | bez ML | 1018 | -0.0980 | 0.0340 | 0.9974 | 0.0000 | nie | -0.2274 |
| BTC-USDT | breakout | 5362 | 0.8006 | z ML | 27 | -0.0661 | 0.1819 | 1.0000 | 0.0000 | nie | — |
| BTC-USDT | breakout | 5362 | 0.8006 | z ML − bez ML | 27 | 0.0319 | 0.1505 | 1.0000 | 0.0000 | nie | — |
| BTC-USDT | mean_reversion | 5854 | 0.8031 | bez ML | 645 | -0.2044 | 0.0491 | 1.0000 | 0.0000 | nie | -0.4072 |
| BTC-USDT | mean_reversion | 5854 | 0.8031 | z ML | 6 | 0.1087 | 0.8374 | 1.0000 | 0.0000 | nie | — |
| BTC-USDT | mean_reversion | 5854 | 0.8031 | z ML − bez ML | 6 | 0.3131 | 0.5585 | 1.0000 | 0.0000 | nie | — |
| BTC-USDT | squeeze | 1129 | 0.8023 | bez ML | 86 | -0.3179 | 0.1639 | 1.0000 | 0.0000 | nie | — |
| BTC-USDT | carry | 589 | za mało epizodów w oknach | | | | | | | | |
| DOGE-USDT | breakout | 4622 | 0.8006 | bez ML | 943 | -0.0759 | 0.0362 | 1.0000 | 0.0000 | nie | — |
| DOGE-USDT | breakout | 4622 | 0.8006 | z ML | 70 | -0.0609 | 0.1121 | 1.0000 | 0.0000 | nie | — |
| DOGE-USDT | breakout | 4622 | 0.8006 | z ML − bez ML | 70 | 0.0150 | 0.1105 | 1.0000 | 0.0000 | nie | — |
| DOGE-USDT | mean_reversion | 10081 | 0.7987 | bez ML | 1639 | -0.2198 | 0.0352 | 1.0000 | 0.0000 | nie | — |
| DOGE-USDT | mean_reversion | 10081 | 0.7987 | z ML | 21 | -0.0849 | 0.2373 | 1.0000 | 0.0000 | nie | — |
| DOGE-USDT | mean_reversion | 10081 | 0.7987 | z ML − bez ML | 21 | 0.1349 | 0.2734 | 1.0000 | 0.0000 | nie | — |
| DOGE-USDT | squeeze | 2388 | 0.8032 | bez ML | 376 | -0.2283 | 0.0818 | 1.0000 | 0.0000 | nie | — |
| DOGE-USDT | squeeze | 2388 | 0.8032 | z ML | 16 | 0.1978 | 0.4354 | 1.0000 | 0.0000 | nie | — |
| DOGE-USDT | squeeze | 2388 | 0.8032 | z ML − bez ML | 16 | 0.4261 | 0.5043 | 1.0000 | 0.0000 | nie | — |
| DOGE-USDT | carry | 372 | za mało epizodów w oknach | | | | | | | | |
| DOT-USDT | breakout | 4775 | 0.8043 | bez ML | 976 | -0.0496 | 0.0357 | 1.0000 | 0.0000 | nie | — |
| DOT-USDT | breakout | 4775 | 0.8043 | z ML | 75 | 0.0133 | 0.1019 | 1.0000 | 0.0000 | nie | — |
| DOT-USDT | breakout | 4775 | 0.8043 | z ML − bez ML | 75 | 0.0629 | 0.1114 | 1.0000 | 0.0000 | nie | — |
| DOT-USDT | mean_reversion | 10303 | 0.7993 | bez ML | 1764 | -0.1797 | 0.0328 | 1.0000 | 0.0000 | nie | — |
| DOT-USDT | mean_reversion | 10303 | 0.7993 | z ML | 5 | -0.6177 | 0.6754 | 1.0000 | 0.0000 | nie | — |
| DOT-USDT | mean_reversion | 10303 | 0.7993 | z ML − bez ML | 5 | -0.4381 | 0.6490 | 1.0000 | 0.0000 | nie | — |
| DOT-USDT | squeeze | 2558 | 0.8114 | bez ML | 456 | -0.1606 | 0.0752 | 1.0000 | 0.0000 | nie | — |
| DOT-USDT | carry | 447 | za mało epizodów w oknach | | | | | | | | |
| ETC-USDT | breakout | 4666 | 0.8022 | bez ML | 920 | -0.0677 | 0.0365 | 1.0000 | 0.0000 | nie | — |
| ETC-USDT | breakout | 4666 | 0.8022 | z ML | 41 | -0.0910 | 0.1535 | 1.0000 | 0.0000 | nie | — |
| ETC-USDT | breakout | 4666 | 0.8022 | z ML − bez ML | 41 | -0.0234 | 0.1224 | 1.0000 | 0.0000 | nie | — |
| ETC-USDT | mean_reversion | 8972 | 0.7998 | bez ML | 1329 | -0.2181 | 0.0361 | 1.0000 | 0.0000 | nie | — |
| ETC-USDT | mean_reversion | 8972 | 0.7998 | z ML | 13 | 0.4757 | 0.6393 | 1.0000 | 0.0000 | nie | — |
| ETC-USDT | mean_reversion | 8972 | 0.7998 | z ML − bez ML | 13 | 0.6938 | 0.2998 | 1.0000 | 0.0000 | nie | — |
| ETC-USDT | squeeze | 2084 | 0.8014 | bez ML | 287 | -0.2277 | 0.0926 | 1.0000 | 0.0000 | nie | — |
| ETC-USDT | squeeze | 2084 | 0.8014 | z ML | 2 | -1.2349 | 0.0201 | 1.0000 | 0.0000 | nie | — |
| ETC-USDT | squeeze | 2084 | 0.8014 | z ML − bez ML | 2 | -1.0073 | 0.0785 | 1.0000 | 0.0000 | nie | — |
| ETC-USDT | carry | 421 | za mało epizodów w oknach | | | | | | | | |
| ETH-USDT | breakout | 4709 | 0.8025 | bez ML | 942 | -0.0718 | 0.0362 | 1.0000 | 0.0000 | nie | — |
| ETH-USDT | breakout | 4709 | 0.8025 | z ML | 50 | -0.0281 | 0.1100 | 1.0000 | 0.0000 | nie | — |
| ETH-USDT | breakout | 4709 | 0.8025 | z ML − bez ML | 50 | 0.0437 | 0.1010 | 1.0000 | 0.0000 | nie | — |
| ETH-USDT | mean_reversion | 7455 | 0.7972 | bez ML | 1282 | -0.2463 | 0.0367 | 1.0000 | 0.0000 | nie | — |
| ETH-USDT | mean_reversion | 7455 | 0.7972 | z ML | 14 | 0.0006 | 0.4372 | 1.0000 | 0.0000 | nie | — |
| ETH-USDT | mean_reversion | 7455 | 0.7972 | z ML − bez ML | 14 | 0.2469 | 0.3308 | 1.0000 | 0.0000 | nie | — |
| ETH-USDT | squeeze | 1624 | 0.8431 | bez ML | 255 | -0.4218 | 0.0927 | 1.0000 | 0.0000 | nie | — |
| ETH-USDT | squeeze | 1624 | 0.8431 | z ML | 2 | 1.3056 | 1.0734 | 1.0000 | 0.0000 | nie | — |
| ETH-USDT | squeeze | 1624 | 0.8431 | z ML − bez ML | 2 | 1.7274 | 0.7963 | 1.0000 | 0.0000 | nie | — |
| ETH-USDT | carry | 222 | za mało epizodów w oknach | | | | | | | | |
| FIL-USDT | breakout | 4602 | 0.8057 | bez ML | 911 | -0.0773 | 0.0367 | 1.0000 | 0.0000 | nie | — |
| FIL-USDT | breakout | 4602 | 0.8057 | z ML | 56 | -0.1166 | 0.1201 | 1.0000 | 0.0000 | nie | — |
| FIL-USDT | breakout | 4602 | 0.8057 | z ML − bez ML | 56 | -0.0394 | 0.1325 | 1.0000 | 0.0000 | nie | — |
| FIL-USDT | mean_reversion | 10702 | 0.7995 | bez ML | 1995 | -0.1813 | 0.0303 | 1.0000 | 0.0000 | nie | — |
| FIL-USDT | mean_reversion | 10702 | 0.7995 | z ML | 20 | -0.1899 | 0.3143 | 1.0000 | 0.0000 | nie | — |
| FIL-USDT | mean_reversion | 10702 | 0.7995 | z ML − bez ML | 20 | -0.0086 | 0.1985 | 1.0000 | 0.0000 | nie | — |
| FIL-USDT | squeeze | 2676 | 0.797 | bez ML | 473 | -0.0771 | 0.0836 | 1.0000 | 0.0000 | nie | — |
| FIL-USDT | carry | 395 | za mało epizodów w oknach | | | | | | | | |
| LINK-USDT | breakout | 5199 | 0.799 | bez ML | 1040 | -0.0686 | 0.0406 | 1.0000 | 0.0000 | nie | — |
| LINK-USDT | breakout | 5199 | 0.799 | z ML | 66 | -0.0068 | 0.1030 | 1.0000 | 0.0000 | nie | — |
| LINK-USDT | breakout | 5199 | 0.799 | z ML − bez ML | 66 | 0.0618 | 0.0960 | 1.0000 | 0.0000 | nie | — |
| LINK-USDT | mean_reversion | 12090 | 0.7987 | bez ML | 1853 | -0.2268 | 0.0306 | 1.0000 | 0.0000 | nie | — |
| LINK-USDT | mean_reversion | 12090 | 0.7987 | z ML | 14 | 0.0611 | 0.4119 | 1.0000 | 0.0000 | nie | — |
| LINK-USDT | mean_reversion | 12090 | 0.7987 | z ML − bez ML | 14 | 0.2879 | 0.2389 | 1.0000 | 0.0000 | nie | — |
| LINK-USDT | squeeze | 3074 | 0.8138 | bez ML | 435 | -0.2548 | 0.0754 | 1.0000 | 0.0000 | nie | — |
| LINK-USDT | squeeze | 3074 | 0.8138 | z ML | 8 | -0.3418 | 0.5851 | 1.0000 | 0.0000 | nie | — |
| LINK-USDT | squeeze | 3074 | 0.8138 | z ML − bez ML | 8 | -0.0870 | 0.6110 | 1.0000 | 0.0000 | nie | — |
| LINK-USDT | carry | 768 | za mało epizodów w oknach | | | | | | | | |
| LTC-USDT | breakout | 5247 | 0.8006 | bez ML | 1018 | -0.0973 | 0.0338 | 1.0000 | 0.0000 | nie | — |
| LTC-USDT | breakout | 5247 | 0.8006 | z ML | 21 | -0.0979 | 0.1580 | 1.0000 | 0.0000 | nie | — |
| LTC-USDT | breakout | 5247 | 0.8006 | z ML − bez ML | 21 | -0.0006 | 0.1026 | 1.0000 | 0.0000 | nie | — |
| LTC-USDT | mean_reversion | 10021 | 0.8003 | bez ML | 1342 | -0.2129 | 0.0356 | 1.0000 | 0.0000 | nie | — |
| LTC-USDT | mean_reversion | 10021 | 0.8003 | z ML | 11 | 0.0359 | 0.3836 | 1.0000 | 0.0000 | nie | — |
| LTC-USDT | mean_reversion | 10021 | 0.8003 | z ML − bez ML | 11 | 0.2488 | 0.3759 | 1.0000 | 0.0000 | nie | — |
| LTC-USDT | squeeze | 2386 | 0.8076 | bez ML | 291 | -0.1845 | 0.0940 | 1.0000 | 0.0000 | nie | — |
| LTC-USDT | carry | 763 | za mało epizodów w oknach | | | | | | | | |
| NEAR-USDT | breakout | 4258 | 0.8054 | bez ML | 853 | -0.1193 | 0.0377 | 1.0000 | 0.0000 | nie | — |
| NEAR-USDT | breakout | 4258 | 0.8054 | z ML | 49 | -0.0782 | 0.1290 | 1.0000 | 0.0000 | nie | — |
| NEAR-USDT | breakout | 4258 | 0.8054 | z ML − bez ML | 49 | 0.0411 | 0.0990 | 1.0000 | 0.0000 | nie | — |
| NEAR-USDT | mean_reversion | 11354 | 0.8025 | bez ML | 1990 | -0.1201 | 0.0308 | 1.0000 | 0.0000 | nie | — |
| NEAR-USDT | mean_reversion | 11354 | 0.8025 | z ML | 9 | -0.4503 | 0.3902 | 1.0000 | 0.0000 | nie | — |
| NEAR-USDT | mean_reversion | 11354 | 0.8025 | z ML − bez ML | 9 | -0.3302 | 0.2849 | 1.0000 | 0.0000 | nie | — |
| NEAR-USDT | squeeze | 2937 | 0.7922 | bez ML | 515 | -0.1423 | 0.0840 | 1.0000 | 0.0000 | nie | — |
| NEAR-USDT | carry | 275 | za mało epizodów w oknach | | | | | | | | |
| SOL-USDT | breakout | 4239 | 0.7966 | bez ML | 870 | -0.1008 | 0.0370 | 1.0000 | 0.0000 | nie | — |
| SOL-USDT | breakout | 4239 | 0.7966 | z ML | 82 | 0.0557 | 0.1053 | 1.0000 | 0.0000 | nie | — |
| SOL-USDT | breakout | 4239 | 0.7966 | z ML − bez ML | 82 | 0.1565 | 0.1122 | 1.0000 | 0.0000 | nie | — |
| SOL-USDT | mean_reversion | 10005 | 0.7992 | bez ML | 1424 | -0.2385 | 0.0350 | 1.0000 | 0.0000 | nie | — |
| SOL-USDT | mean_reversion | 10005 | 0.7992 | z ML | 4 | -0.6387 | 0.3984 | 1.0000 | 0.0000 | nie | — |
| SOL-USDT | mean_reversion | 10005 | 0.7992 | z ML − bez ML | 4 | -0.4002 | 0.3849 | 1.0000 | 0.0000 | nie | — |
| SOL-USDT | squeeze | 2439 | 0.7955 | bez ML | 313 | -0.2259 | 0.0981 | 1.0000 | 0.0000 | nie | — |
| SOL-USDT | squeeze | 2439 | 0.7955 | z ML | 1 | 2.4297 | 0.0000 | 1.0000 | 0.0000 | nie | — |
| SOL-USDT | squeeze | 2439 | 0.7955 | z ML − bez ML | 1 | 2.6556 | 0.0963 | 1.0000 | 0.0000 | nie | — |
| SOL-USDT | carry | 284 | za mało epizodów w oknach | | | | | | | | |
| TRX-USDT | breakout | 3852 | 0.8141 | bez ML | 640 | -0.0447 | 0.0411 | 1.0000 | 0.0000 | nie | — |
| TRX-USDT | breakout | 3852 | 0.8141 | z ML | 53 | 0.1315 | 0.1487 | 1.0000 | 0.0000 | nie | — |
| TRX-USDT | breakout | 3852 | 0.8141 | z ML − bez ML | 53 | 0.1762 | 0.1282 | 1.0000 | 0.0000 | nie | — |
| TRX-USDT | mean_reversion | 2974 | 0.8188 | bez ML | 149 | -0.3468 | 0.0889 | 1.0000 | 0.0000 | nie | — |
| TRX-USDT | mean_reversion | 2974 | 0.8188 | z ML | 9 | -0.4769 | 0.3379 | 1.0000 | 0.0000 | nie | — |
| TRX-USDT | mean_reversion | 2974 | 0.8188 | z ML − bez ML | 9 | -0.1301 | 0.2649 | 1.0000 | 0.0000 | nie | — |
| TRX-USDT | squeeze | 606 | za mało epizodów w oknach | | | | | | | | |
| TRX-USDT | carry | 459 | za mało epizodów w oknach | | | | | | | | |
| UNI-USDT | breakout | 4231 | 0.7995 | bez ML | 828 | -0.0879 | 0.0384 | 1.0000 | 0.0000 | nie | — |
| UNI-USDT | breakout | 4231 | 0.7995 | z ML | 32 | -0.1179 | 0.1667 | 1.0000 | 0.0000 | nie | — |
| UNI-USDT | breakout | 4231 | 0.7995 | z ML − bez ML | 32 | -0.0300 | 0.1061 | 1.0000 | 0.0000 | nie | — |
| UNI-USDT | mean_reversion | 9555 | 0.7983 | bez ML | 1656 | -0.2378 | 0.0496 | 1.0000 | 0.0000 | nie | — |
| UNI-USDT | mean_reversion | 9555 | 0.7983 | z ML | 11 | 0.4203 | 0.5878 | 1.0000 | 0.0000 | nie | — |
| UNI-USDT | mean_reversion | 9555 | 0.7983 | z ML − bez ML | 11 | 0.6581 | 0.6077 | 1.0000 | 0.0000 | nie | — |
| UNI-USDT | squeeze | 2462 | 0.8054 | bez ML | 447 | -0.3163 | 0.0724 | 1.0000 | 0.0000 | nie | — |
| UNI-USDT | squeeze | 2462 | 0.8054 | z ML | 10 | -0.4936 | 0.4780 | 1.0000 | 0.0000 | nie | — |
| UNI-USDT | squeeze | 2462 | 0.8054 | z ML − bez ML | 10 | -0.1773 | 0.5301 | 1.0000 | 0.0000 | nie | — |
| UNI-USDT | carry | 51 | za mało epizodów w oknach | | | | | | | | |
| XLM-USDT | breakout | 4365 | 0.8009 | bez ML | 874 | -0.0635 | 0.0367 | 1.0000 | 0.0000 | nie | — |
| XLM-USDT | breakout | 4365 | 0.8009 | z ML | 39 | -0.1121 | 0.1344 | 1.0000 | 0.0000 | nie | — |
| XLM-USDT | breakout | 4365 | 0.8009 | z ML − bez ML | 39 | -0.0486 | 0.1084 | 1.0000 | 0.0000 | nie | — |
| XLM-USDT | mean_reversion | 7091 | 0.8 | bez ML | 1520 | -0.2165 | 0.0344 | 1.0000 | 0.0000 | nie | — |
| XLM-USDT | mean_reversion | 7091 | 0.8 | z ML | 11 | 0.2837 | 0.5025 | 1.0000 | 0.0000 | nie | — |
| XLM-USDT | mean_reversion | 7091 | 0.8 | z ML − bez ML | 11 | 0.5002 | 0.5717 | 1.0000 | 0.0000 | nie | — |
| XLM-USDT | squeeze | 1817 | 0.7975 | bez ML | 395 | -0.1312 | 0.0811 | 1.0000 | 0.0000 | nie | — |
| XLM-USDT | squeeze | 1817 | 0.7975 | z ML | 16 | -0.1640 | 0.4069 | 1.0000 | 0.0000 | nie | — |
| XLM-USDT | squeeze | 1817 | 0.7975 | z ML − bez ML | 16 | -0.0328 | 0.4558 | 1.0000 | 0.0000 | nie | — |
| XLM-USDT | carry | 295 | za mało epizodów w oknach | | | | | | | | |
| XRP-USDT | breakout | 4616 | 0.8067 | bez ML | 931 | -0.0686 | 0.0363 | 1.0000 | 0.0000 | nie | — |
| XRP-USDT | breakout | 4616 | 0.8067 | z ML | 33 | 0.1038 | 0.2003 | 1.0000 | 0.0000 | nie | — |
| XRP-USDT | breakout | 4616 | 0.8067 | z ML − bez ML | 33 | 0.1724 | 0.1682 | 1.0000 | 0.0000 | nie | — |
| XRP-USDT | mean_reversion | 8136 | 0.7987 | bez ML | 1232 | -0.2394 | 0.0371 | 1.0000 | 0.0000 | nie | — |
| XRP-USDT | mean_reversion | 8136 | 0.7987 | z ML | 30 | -0.1150 | 0.2003 | 1.0000 | 0.0000 | nie | — |
| XRP-USDT | mean_reversion | 8136 | 0.7987 | z ML − bez ML | 30 | 0.1243 | 0.1862 | 1.0000 | 0.0000 | nie | — |
| XRP-USDT | squeeze | 1834 | 0.7882 | bez ML | 255 | -0.2912 | 0.0976 | 1.0000 | 0.0000 | nie | — |
| XRP-USDT | squeeze | 1834 | 0.7882 | z ML | 1 | 2.3737 | 0.0000 | 1.0000 | 0.0000 | nie | — |
| XRP-USDT | squeeze | 1834 | 0.7882 | z ML − bez ML | 1 | 2.6649 | 0.0723 | 1.0000 | 0.0000 | nie | — |
| XRP-USDT | carry | 350 | za mało epizodów w oknach | | | | | | | | |

Próg kosztu (M57: koszt wejścia i wyjścia ≤ 0,25 R), kandydaci wszystkich par:

| Rodzina | Przed progiem | Po progu | Odrzucone |
| ------- | ------------- | -------- | --------- |
| breakout | 1043400 | 1015521 | 27879 (2.7%) |
| carry | 2805360 | 2753625 | 51735 (1.8%) |
| mean_reversion | 3317866 | 1660850 | 1657016 (49.9%) |
| squeeze | 859043 | 371276 | 487767 (56.8%) |

Brak przewagi raportujemy tak samo jak przewagę; karty A/B tylko dla rodziny, która przejdzie część ekonomiczną G20c na zamrożonym okresie (jedna próba). Lata i reżimy zmienności z pokryciem warunkowym: wersja JSON (`--json`) i plik w `--out-dir`.
```
