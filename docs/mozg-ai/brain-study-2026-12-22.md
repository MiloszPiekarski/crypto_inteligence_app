# Mózg AI M3: pierwsze badanie rodzin na historii (brain-study, 22.12.2026)

Przebieg `brain-study.yml` 50970230729 na `main` (obraz `sha-6debeed6` dla OKX, `sha-a40c797c`
dla Bybit, bo w trakcie wdrożono #472; kod Mózgu w obu taki sam, hash kodu `21137ad6e7a5`).
Walk-forward na historii przed zamrożonym okresem (2026-06-22 – 2026-12-21 nietknięty, M55),
40 par na giełdę, rodziny: wybicie, powrót do średniej, ściśnięcie, carry. Wynik w R po kosztach;
Holm krokowy na wszystkich podzbiorach przebiegu (164 OKX, 157 Bybit), α rodzinne 0,005 (M53).

## Wynik (uczciwie: przewagi brak)

| Rodzina | Pary z wynikiem | Średnia R „bez ML”: min / mediana / max | Dodatnich | Odrzuconych hipotez |
| ------- | --------------- | --------------------------------------- | --------- | ------------------- |
| breakout | 40 | −0,144 / −0,083 / −0,037 | 0 | 0 |
| mean_reversion | 40 | −1,254 / −0,414 / −0,277 | 0 | 0 |
| squeeze | 40 | −0,760 / −0,427 / −0,217 | 0 | 0 |
| carry | 17 (reszta: za mało epizodów) | −5,525 / −0,740 / −0,075 | 0 | 0 |

- Żaden z 321 podzbiorów nie przeszedł Holma; żadna surowa rodzina nie ma dodatniej średniej.
- Podzbiory „z ML” (zgodność ≥ 14/20 i mediana > 0) mają n od kilku do kilkudziesięciu
  (< `MIN_N` = 200), więc nie dają dowodu ani w jedną, ani w drugą stronę.
- Pokrycie przedziałów 80% w oknach dowodu 0,78–0,80 (kalibracja przedziałów działa).

## Decyzja M56 (decyzja asystenta, zgoda ogólna właściciela 16.12.2026)

**`brain-frozen.yml` nie jest uruchamiany na tych rodzinach.** Zamrożony okres to jedna próba
(M55); użycie jej, gdy walk-forward nie ma żadnego kandydata, spaliłoby test bez szansy na kartę
A/B (W1). G20c w części ekonomicznej pozostaje niezaliczona; część CI (4/4) przechodzi.
Następne kroki przed jakąkolwiek próbą zamrożoną:

1. Rodzina carry (diagnoza z kodu, bez nowego przebiegu): strata do −5,5 R to nie błąd
   rachunku, tylko źle postawiony układ. Stop 2 × ATR(60) liczony na świecach 1-minutowych
   wynosi dla spokojnych par ok. 0,03–0,1% ceny, a koszt wejścia i wyjścia (taker 0,05% +
   poślizg 0,03% na stronę, `Costs`) to ok. 0,16% ceny, czyli 1,6–5 R samego kosztu na
   transakcję. Do tego etykieta `label_r` nie dolicza fundingu, a to jedyne źródło zysku
   tej rodziny. Poprawka przed kolejnym badaniem: funding w etykiecie (stawki znane w chwili
   rozliczenia) i stop z ATR na świecach godzinowych albo dolny próg ryzyka względem kosztu
   (np. koszt ≤ 0,25 R). Ten sam mechanizm (wąski stop wobec kosztu) obciąża powrót do
   średniej i ściśnięcie; wybicie, z szerszym stopem, jest najbliżej zera (mediana −0,08 R).
2. Filtr ML daje za mało transakcji (n < 200): zbadać próg zgodności i mediany na oknach
   walk-forward (bez zaglądania w zamrożony okres), rejestrując każdą próbę w rejestrze.
3. Nowe rodziny i cechy z M43 (czas odbioru, przepływ arkusza, znikające zlecenia), gdy
   archiwum minutowe będzie miało dość dni.

## Surowy raport z przebiegu

obraz: sha-6debeed69c340e2c5499176c6ced03118c2f24f3
# Mózg AI M3: badanie rodzin, walk-forward przed zamrożeniem
Kod 21137ad6e7a5; zamrożony okres 2026-06-22 – 2026-12-21. Wynik w R po kosztach w oknie dowodu; „z ML” = zgodność ≥ 14/20 i mediana > 0. Holm krokowy na 164 podzbiorach przebiegu (α rodzinne 0,005, M53), dolne granice z poprawką Cornisha-Fishera.
| Para | Rodzina | Epizody | Pokrycie 80% | Podzbiór | n | Średnia R | Odch. | p | Poziom | Odrzucona | Dolna granica |
| ---- | ------- | ------- | ------------ | -------- | - | --------- | ----- | - | ------ | --------- | ------------- |
| AAVE-USDT | breakout | 5096 | 0.7988 | bez ML | 1024 | -0.0816 | 0.0343 | 1.0000 | 0.0000 | nie | — |
| AAVE-USDT | breakout | 5096 | 0.7988 | z ML | 56 | 0.1041 | 0.1065 | 1.0000 | 0.0000 | nie | — |
| AAVE-USDT | breakout | 5096 | 0.7988 | z ML − bez ML | 56 | 0.1857 | 0.1230 | 1.0000 | 0.0000 | nie | — |
| AAVE-USDT | mean_reversion | 20027 | 0.8007 | bez ML | 3924 | -0.3435 | 0.0265 | 1.0000 | 0.0000 | nie | — |
| AAVE-USDT | mean_reversion | 20027 | 0.8007 | z ML | 4 | -0.9158 | 0.3230 | 1.0000 | 0.0000 | nie | — |
| AAVE-USDT | mean_reversion | 20027 | 0.8007 | z ML − bez ML | 4 | -0.5723 | 0.3115 | 1.0000 | 0.0000 | nie | — |
| AAVE-USDT | squeeze | 4551 | 0.796 | bez ML | 941 | -0.3063 | 0.0532 | 1.0000 | 0.0000 | nie | — |
| AAVE-USDT | squeeze | 4551 | 0.796 | z ML | 1 | -1.2091 | 0.0000 | 1.0000 | 0.0000 | nie | — |
| AAVE-USDT | squeeze | 4551 | 0.796 | z ML − bez ML | 1 | -0.9028 | 0.0521 | 1.0000 | 0.0000 | nie | — |
| AAVE-USDT | carry | 3431 | za mało epizodów w oknach | | | | | | | | |
| ADA-USDT | breakout | 5638 | 0.8028 | bez ML | 1141 | -0.0941 | 0.0322 | 0.9979 | 0.0000 | nie | -0.2187 |
| ADA-USDT | breakout | 5638 | 0.8028 | z ML | 89 | -0.0434 | 0.0876 | 1.0000 | 0.0000 | nie | — |
| ADA-USDT | breakout | 5638 | 0.8028 | z ML − bez ML | 89 | 0.0507 | 0.0731 | 1.0000 | 0.0000 | nie | — |
| ADA-USDT | mean_reversion | 23099 | 0.8019 | bez ML | 4648 | -0.3816 | 0.0429 | 1.0000 | 0.0000 | nie | -0.5892 |
| ADA-USDT | mean_reversion | 23099 | 0.8019 | z ML | 5 | 1.2712 | 1.3919 | 1.0000 | 0.0000 | nie | — |
| ADA-USDT | mean_reversion | 23099 | 0.8019 | z ML − bez ML | 5 | 1.6529 | 0.3451 | 1.0000 | 0.0000 | nie | — |
| ADA-USDT | squeeze | 5163 | 0.8014 | bez ML | 1037 | -0.4258 | 0.0496 | 1.0000 | 0.0000 | nie | -0.6290 |
| ADA-USDT | carry | 2967 | za mało epizodów w oknach | | | | | | | | |
| APT-USDT | breakout | 3401 | 0.8047 | bez ML | 676 | -0.0925 | 0.0416 | 1.0000 | 0.0000 | nie | — |
| APT-USDT | breakout | 3401 | 0.8047 | z ML | 24 | 0.1358 | 0.2081 | 1.0000 | 0.0000 | nie | — |
| APT-USDT | breakout | 3401 | 0.8047 | z ML − bez ML | 24 | 0.2283 | 0.1853 | 1.0000 | 0.0000 | nie | — |
| APT-USDT | mean_reversion | 13755 | 0.7998 | bez ML | 2682 | -0.3225 | 0.0313 | 1.0000 | 0.0000 | nie | — |
| APT-USDT | mean_reversion | 13755 | 0.7998 | z ML | 8 | 0.4589 | 0.5493 | 1.0000 | 0.0000 | nie | — |
| APT-USDT | mean_reversion | 13755 | 0.7998 | z ML − bez ML | 8 | 0.7814 | 0.2774 | 1.0000 | 0.0000 | nie | — |
| APT-USDT | squeeze | 3061 | 0.805 | bez ML | 600 | -0.2864 | 0.0658 | 1.0000 | 0.0000 | nie | — |
| APT-USDT | carry | 7510 | 0.7984 | bez ML | 2564 | -0.8382 | 0.0809 | 1.0000 | 0.0000 | nie | — |
| APT-USDT | carry | 7510 | 0.7984 | z ML | 13 | -1.0864 | 0.3419 | 1.0000 | 0.0000 | nie | — |
| APT-USDT | carry | 7510 | 0.7984 | z ML − bez ML | 13 | -0.2482 | 0.3902 | 1.0000 | 0.0000 | nie | — |
| ATOM-USDT | breakout | 5584 | 0.8041 | bez ML | 1123 | -0.0783 | 0.0324 | 0.9932 | 0.0000 | nie | -0.2136 |
| ATOM-USDT | breakout | 5584 | 0.8041 | z ML | 72 | -0.2458 | 0.0930 | 1.0000 | 0.0000 | nie | — |
| ATOM-USDT | breakout | 5584 | 0.8041 | z ML − bez ML | 72 | -0.1675 | 0.0865 | 1.0000 | 0.0000 | nie | — |
| ATOM-USDT | mean_reversion | 21501 | 0.8011 | bez ML | 4177 | -0.4483 | 0.0695 | 1.0000 | 0.0000 | nie | -0.8212 |
| ATOM-USDT | mean_reversion | 21501 | 0.8011 | z ML | 9 | 0.5264 | 0.5529 | 1.0000 | 0.0000 | nie | — |
| ATOM-USDT | mean_reversion | 21501 | 0.8011 | z ML − bez ML | 9 | 0.9747 | 0.6601 | 1.0000 | 0.0000 | nie | — |
| ATOM-USDT | squeeze | 4807 | 0.7961 | bez ML | 971 | -0.3338 | 0.0599 | 1.0000 | 0.0000 | nie | -0.5775 |
| ATOM-USDT | carry | 5356 | 0.8027 | bez ML | 958 | -0.9872 | 0.1338 | 1.0000 | 0.0000 | nie | — |
| ATOM-USDT | carry | 5356 | 0.8027 | z ML | 2 | -1.3328 | 0.0252 | 1.0000 | 0.0000 | nie | — |
| ATOM-USDT | carry | 5356 | 0.8027 | z ML − bez ML | 2 | -0.3456 | 0.0930 | 1.0000 | 0.0000 | nie | — |
| AVAX-USDT | breakout | 5292 | 0.8004 | bez ML | 1067 | -0.0371 | 0.0346 | 1.0000 | 0.0000 | nie | — |
| AVAX-USDT | breakout | 5292 | 0.8004 | z ML | 55 | 0.0734 | 0.1373 | 1.0000 | 0.0000 | nie | — |
| AVAX-USDT | breakout | 5292 | 0.8004 | z ML − bez ML | 55 | 0.1105 | 0.1446 | 1.0000 | 0.0000 | nie | — |
| AVAX-USDT | mean_reversion | 21373 | 0.7992 | bez ML | 4199 | -0.4232 | 0.0311 | 1.0000 | 0.0000 | nie | — |
| AVAX-USDT | mean_reversion | 21373 | 0.7992 | z ML | 4 | 1.4903 | 0.9661 | 1.0000 | 0.0000 | nie | — |
| AVAX-USDT | mean_reversion | 21373 | 0.7992 | z ML − bez ML | 4 | 1.9135 | 0.4988 | 1.0000 | 0.0000 | nie | — |
| AVAX-USDT | squeeze | 4832 | 0.7878 | bez ML | 947 | -0.3118 | 0.0716 | 1.0000 | 0.0000 | nie | — |
| AVAX-USDT | carry | 5088 | za mało epizodów w oknach | | | | | | | | |
| BCH-USDT | breakout | 6006 | 0.7958 | bez ML | 1185 | -0.1274 | 0.0317 | 0.9999 | 0.0000 | nie | -0.2480 |
| BCH-USDT | breakout | 6006 | 0.7958 | z ML | 46 | -0.1122 | 0.1012 | 1.0000 | 0.0000 | nie | — |
| BCH-USDT | breakout | 6006 | 0.7958 | z ML − bez ML | 46 | 0.0152 | 0.0803 | 1.0000 | 0.0000 | nie | — |
| BCH-USDT | mean_reversion | 25252 | 0.7996 | bez ML | 4745 | -0.4608 | 0.0414 | 1.0000 | 0.0000 | nie | -0.6514 |
| BCH-USDT | mean_reversion | 25252 | 0.7996 | z ML | 3 | -0.1892 | 0.8549 | 1.0000 | 0.0000 | nie | — |
| BCH-USDT | mean_reversion | 25252 | 0.7996 | z ML − bez ML | 3 | 0.2716 | 0.4968 | 1.0000 | 0.0000 | nie | — |
| BCH-USDT | squeeze | 5549 | 0.7962 | bez ML | 1060 | -0.4683 | 0.0761 | 1.0000 | 0.0000 | nie | -0.8185 |
| BCH-USDT | carry | 3762 | 0.8222 | bez ML | 180 | -0.7326 | 0.1454 | 1.0000 | 0.0000 | nie | — |
| BCH-USDT | carry | 3762 | 0.8222 | z ML | 2 | -1.2684 | 0.0571 | 1.0000 | 0.0000 | nie | — |
| BCH-USDT | carry | 3762 | 0.8222 | z ML − bez ML | 2 | -0.5358 | 0.1420 | 1.0000 | 0.0000 | nie | — |
| BTC-USDT | breakout | 6109 | 0.7983 | bez ML | 1205 | -0.1376 | 0.0329 | 1.0000 | 0.0000 | nie | -0.2720 |
| BTC-USDT | breakout | 6109 | 0.7983 | z ML | 13 | -0.0414 | 0.1614 | 1.0000 | 0.0000 | nie | — |
| BTC-USDT | breakout | 6109 | 0.7983 | z ML − bez ML | 13 | 0.0963 | 0.1707 | 1.0000 | 0.0000 | nie | — |
| BTC-USDT | mean_reversion | 26043 | 0.8013 | bez ML | 4836 | -0.9131 | 0.0916 | 1.0000 | 0.0000 | nie | -1.3735 |
| BTC-USDT | squeeze | 5403 | 0.7978 | bez ML | 1068 | -0.6701 | 0.0762 | 1.0000 | 0.0000 | nie | -0.9671 |
| BTC-USDT | carry | 1447 | za mało epizodów w oknach | | | | | | | | |
| DOGE-USDT | breakout | 5523 | 0.8013 | bez ML | 1112 | -0.0713 | 0.0335 | 0.9840 | 0.0000 | nie | -0.2077 |
| DOGE-USDT | breakout | 5523 | 0.8013 | z ML | 39 | -0.1128 | 0.1200 | 1.0000 | 0.0000 | nie | — |
| DOGE-USDT | breakout | 5523 | 0.8013 | z ML − bez ML | 39 | -0.0415 | 0.1156 | 1.0000 | 0.0000 | nie | — |
| DOGE-USDT | mean_reversion | 23851 | 0.8001 | bez ML | 4707 | -0.4145 | 0.0346 | 1.0000 | 0.0000 | nie | -0.5676 |
| DOGE-USDT | mean_reversion | 23851 | 0.8001 | z ML | 2 | 0.6579 | 0.5523 | 1.0000 | 0.0000 | nie | — |
| DOGE-USDT | mean_reversion | 23851 | 0.8001 | z ML − bez ML | 2 | 1.0724 | 0.3414 | 1.0000 | 0.0000 | nie | — |
| DOGE-USDT | squeeze | 5217 | 0.806 | bez ML | 1031 | -0.4515 | 0.1041 | 1.0000 | 0.0000 | nie | -0.9986 |
| DOGE-USDT | carry | 2980 | za mało epizodów w oknach | | | | | | | | |
| DOT-USDT | breakout | 5275 | 0.7998 | bez ML | 1044 | -0.0602 | 0.0342 | 0.9625 | 0.0000 | nie | -0.2028 |
| DOT-USDT | breakout | 5275 | 0.7998 | z ML | 84 | -0.1446 | 0.0907 | 1.0000 | 0.0000 | nie | — |
| DOT-USDT | breakout | 5275 | 0.7998 | z ML − bez ML | 84 | -0.0844 | 0.0764 | 1.0000 | 0.0000 | nie | — |
| DOT-USDT | mean_reversion | 21890 | 0.8029 | bez ML | 4195 | -0.3914 | 0.0384 | 1.0000 | 0.0000 | nie | -0.5601 |
| DOT-USDT | mean_reversion | 21890 | 0.8029 | z ML | 8 | -11.2586 | 11.8060 | 1.0000 | 0.0000 | nie | — |
| DOT-USDT | mean_reversion | 21890 | 0.8029 | z ML − bez ML | 8 | -10.8672 | 7.4798 | 1.0000 | 0.0000 | nie | — |
| DOT-USDT | squeeze | 4847 | 0.7968 | bez ML | 945 | -0.2742 | 0.0540 | 1.0000 | 0.0000 | nie | -0.4749 |
| DOT-USDT | squeeze | 4847 | 0.7968 | z ML | 1 | 2.2347 | 0.0000 | 1.0000 | 0.0000 | nie | — |
| DOT-USDT | squeeze | 4847 | 0.7968 | z ML − bez ML | 1 | 2.5089 | 0.0418 | 1.0000 | 0.0000 | nie | — |
| DOT-USDT | carry | 3889 | 0.8112 | bez ML | 535 | -0.6061 | 0.0634 | 1.0000 | 0.0000 | nie | — |
| DOT-USDT | carry | 3889 | 0.8112 | z ML | 14 | -0.6596 | 0.3237 | 1.0000 | 0.0000 | nie | — |
| DOT-USDT | carry | 3889 | 0.8112 | z ML − bez ML | 14 | -0.0535 | 0.2324 | 1.0000 | 0.0000 | nie | — |
| ETC-USDT | breakout | 5968 | 0.807 | bez ML | 1166 | -0.0886 | 0.0321 | 0.9965 | 0.0000 | nie | -0.2127 |
| ETC-USDT | breakout | 5968 | 0.807 | z ML | 54 | -0.2300 | 0.1137 | 1.0000 | 0.0000 | nie | — |
| ETC-USDT | breakout | 5968 | 0.807 | z ML − bez ML | 54 | -0.1414 | 0.1272 | 1.0000 | 0.0000 | nie | — |
| ETC-USDT | mean_reversion | 25705 | 0.8 | bez ML | 4886 | -0.4171 | 0.0235 | 1.0000 | 0.0000 | nie | -0.5153 |
| ETC-USDT | mean_reversion | 25705 | 0.8 | z ML | 6 | 1.5503 | 1.1642 | 1.0000 | 0.0000 | nie | — |
| ETC-USDT | mean_reversion | 25705 | 0.8 | z ML − bez ML | 6 | 1.9674 | 0.9271 | 1.0000 | 0.0000 | nie | — |
| ETC-USDT | squeeze | 5546 | 0.7927 | bez ML | 1095 | -0.4619 | 0.0810 | 1.0000 | 0.0000 | nie | -0.8467 |
| ETC-USDT | carry | 6639 | za mało epizodów w oknach | | | | | | | | |
| ETH-USDT | breakout | 5977 | 0.7985 | bez ML | 1196 | -0.0748 | 0.0327 | 0.9867 | 0.0000 | nie | -0.1970 |
| ETH-USDT | breakout | 5977 | 0.7985 | z ML | 57 | -0.2626 | 0.1031 | 1.0000 | 0.0000 | nie | — |
| ETH-USDT | breakout | 5977 | 0.7985 | z ML − bez ML | 57 | -0.1878 | 0.0992 | 1.0000 | 0.0000 | nie | — |
| ETH-USDT | mean_reversion | 27001 | 0.8006 | bez ML | 5225 | -1.0163 | 0.4292 | 1.0000 | 0.0000 | nie | -3.5818 |
| ETH-USDT | squeeze | 5553 | 0.7958 | bez ML | 1097 | -0.5307 | 0.0610 | 1.0000 | 0.0000 | nie | -0.7610 |
| ETH-USDT | carry | 1748 | za mało epizodów w oknach | | | | | | | | |
| FIL-USDT | breakout | 5460 | 0.8079 | bez ML | 1067 | -0.0857 | 0.0339 | 0.9951 | 0.0000 | nie | -0.2269 |
| FIL-USDT | breakout | 5460 | 0.8079 | z ML | 30 | 0.0900 | 0.1917 | 1.0000 | 0.0000 | nie | — |
| FIL-USDT | breakout | 5460 | 0.8079 | z ML − bez ML | 30 | 0.1757 | 0.1767 | 1.0000 | 0.0000 | nie | — |
| FIL-USDT | mean_reversion | 22814 | 0.8015 | bez ML | 4528 | -0.3277 | 0.0238 | 1.0000 | 0.0000 | nie | -0.4254 |
| FIL-USDT | mean_reversion | 22814 | 0.8015 | z ML | 7 | 0.7482 | 0.7184 | 1.0000 | 0.0000 | nie | — |
| FIL-USDT | mean_reversion | 22814 | 0.8015 | z ML − bez ML | 7 | 1.0759 | 0.4570 | 1.0000 | 0.0000 | nie | — |
| FIL-USDT | squeeze | 5012 | 0.803 | bez ML | 995 | -0.2427 | 0.0542 | 1.0000 | 0.0000 | nie | -0.4598 |
| FIL-USDT | carry | 3793 | 0.8 | bez ML | 170 | -0.0750 | 0.1118 | 1.0000 | 0.0000 | nie | — |
| FIL-USDT | carry | 3793 | 0.8 | z ML | 1 | 1.3422 | 0.0000 | 1.0000 | 0.0000 | nie | — |
| FIL-USDT | carry | 3793 | 0.8 | z ML − bez ML | 1 | 1.4172 | 0.1060 | 1.0000 | 0.0000 | nie | — |
| LINK-USDT | breakout | 5756 | 0.7974 | bez ML | 1165 | -0.0872 | 0.0383 | 0.9898 | 0.0000 | nie | -0.2459 |
| LINK-USDT | breakout | 5756 | 0.7974 | z ML | 93 | -0.1964 | 0.0785 | 1.0000 | 0.0000 | nie | — |
| LINK-USDT | breakout | 5756 | 0.7974 | z ML − bez ML | 93 | -0.1092 | 0.0781 | 1.0000 | 0.0000 | nie | — |
| LINK-USDT | mean_reversion | 23264 | 0.8008 | bez ML | 4519 | -0.4026 | 0.0644 | 1.0000 | 0.0000 | nie | -0.7636 |
| LINK-USDT | mean_reversion | 23264 | 0.8008 | z ML | 10 | 0.0379 | 0.5287 | 1.0000 | 0.0000 | nie | — |
| LINK-USDT | mean_reversion | 23264 | 0.8008 | z ML − bez ML | 10 | 0.4405 | 0.3451 | 1.0000 | 0.0000 | nie | — |
| LINK-USDT | squeeze | 5289 | 0.7998 | bez ML | 1039 | -0.4412 | 0.0494 | 1.0000 | 0.0000 | nie | -0.6330 |
| LINK-USDT | carry | 2585 | za mało epizodów w oknach | | | | | | | | |
| LTC-USDT | breakout | 6033 | 0.8041 | bez ML | 1179 | -0.1073 | 0.0316 | 0.9998 | 0.0000 | nie | -0.2412 |
| LTC-USDT | breakout | 6033 | 0.8041 | z ML | 48 | -0.0830 | 0.1299 | 1.0000 | 0.0000 | nie | — |
| LTC-USDT | breakout | 6033 | 0.8041 | z ML − bez ML | 48 | 0.0244 | 0.1064 | 1.0000 | 0.0000 | nie | — |
| LTC-USDT | mean_reversion | 25158 | 0.8 | bez ML | 4681 | -0.6721 | 0.2693 | 1.0000 | 0.0000 | nie | -2.3617 |
| LTC-USDT | mean_reversion | 25158 | 0.8 | z ML | 1 | -1.0870 | 0.0000 | 1.0000 | 0.0000 | nie | — |
| LTC-USDT | mean_reversion | 25158 | 0.8 | z ML − bez ML | 1 | -0.4149 | 0.2698 | 1.0000 | 0.0000 | nie | — |
| LTC-USDT | squeeze | 5616 | 0.8073 | bez ML | 1090 | -0.4929 | 0.0596 | 1.0000 | 0.0000 | nie | -0.7135 |
| LTC-USDT | carry | 2168 | za mało epizodów w oknach | | | | | | | | |
| NEAR-USDT | breakout | 5010 | 0.8016 | bez ML | 988 | -0.0853 | 0.0365 | 1.0000 | 0.0000 | nie | — |
| NEAR-USDT | breakout | 5010 | 0.8016 | z ML | 52 | -0.1783 | 0.0972 | 1.0000 | 0.0000 | nie | — |
| NEAR-USDT | breakout | 5010 | 0.8016 | z ML − bez ML | 52 | -0.0930 | 0.0889 | 1.0000 | 0.0000 | nie | — |
| NEAR-USDT | mean_reversion | 19953 | 0.8005 | bez ML | 3870 | -0.2765 | 0.0375 | 1.0000 | 0.0000 | nie | — |
| NEAR-USDT | mean_reversion | 19953 | 0.8005 | z ML | 12 | 0.2816 | 0.5103 | 1.0000 | 0.0000 | nie | — |
| NEAR-USDT | mean_reversion | 19953 | 0.8005 | z ML − bez ML | 12 | 0.5581 | 0.2969 | 1.0000 | 0.0000 | nie | — |
| NEAR-USDT | squeeze | 4522 | 0.7974 | bez ML | 928 | -0.3068 | 0.0590 | 1.0000 | 0.0000 | nie | — |
| NEAR-USDT | squeeze | 4522 | 0.7974 | z ML | 1 | -1.6954 | 0.0000 | 1.0000 | 0.0000 | nie | — |
| NEAR-USDT | squeeze | 4522 | 0.7974 | z ML − bez ML | 1 | -1.3886 | 0.0583 | 1.0000 | 0.0000 | nie | — |
| NEAR-USDT | carry | 5969 | 0.7593 | bez ML | 54 | -0.2083 | 0.1851 | 1.0000 | 0.0000 | nie | — |
| SOL-USDT | breakout | 4949 | 0.7969 | bez ML | 1019 | -0.0925 | 0.0346 | 1.0000 | 0.0000 | nie | — |
| SOL-USDT | breakout | 4949 | 0.7969 | z ML | 59 | 0.1258 | 0.1314 | 1.0000 | 0.0000 | nie | — |
| SOL-USDT | breakout | 4949 | 0.7969 | z ML − bez ML | 59 | 0.2183 | 0.1095 | 1.0000 | 0.0000 | nie | — |
| SOL-USDT | mean_reversion | 20744 | 0.8005 | bez ML | 4185 | -0.5057 | 0.0668 | 1.0000 | 0.0000 | nie | — |
| SOL-USDT | mean_reversion | 20744 | 0.8005 | z ML | 2 | -1.4685 | 0.4139 | 1.0000 | 0.0000 | nie | — |
| SOL-USDT | mean_reversion | 20744 | 0.8005 | z ML − bez ML | 2 | -0.9628 | 0.0730 | 1.0000 | 0.0000 | nie | — |
| SOL-USDT | squeeze | 4415 | 0.7889 | bez ML | 886 | -0.4414 | 0.0587 | 1.0000 | 0.0000 | nie | — |
| SOL-USDT | squeeze | 4415 | 0.7889 | z ML | 1 | -1.1994 | 0.0000 | 1.0000 | 0.0000 | nie | — |
| SOL-USDT | squeeze | 4415 | 0.7889 | z ML − bez ML | 1 | -0.7579 | 0.0576 | 1.0000 | 0.0000 | nie | — |
| SOL-USDT | carry | 7115 | 0.7977 | bez ML | 173 | -0.7401 | 0.3089 | 1.0000 | 0.0000 | nie | — |
| TRX-USDT | breakout | 5917 | 0.7955 | bez ML | 1159 | -0.0971 | 0.0341 | 0.9974 | 0.0000 | nie | -0.2302 |
| TRX-USDT | breakout | 5917 | 0.7955 | z ML | 8 | 0.1611 | 0.2734 | 1.0000 | 0.0000 | nie | — |
| TRX-USDT | breakout | 5917 | 0.7955 | z ML − bez ML | 8 | 0.2582 | 0.2626 | 1.0000 | 0.0000 | nie | — |
| TRX-USDT | mean_reversion | 22554 | 0.7997 | bez ML | 4358 | -1.0352 | 0.0566 | 1.0000 | 0.0000 | nie | -1.2755 |
| TRX-USDT | squeeze | 5154 | 0.7963 | bez ML | 982 | -0.7043 | 0.0826 | 1.0000 | 0.0000 | nie | -1.0280 |
| TRX-USDT | squeeze | 5154 | 0.7963 | z ML | 3 | -0.1893 | 0.5949 | 1.0000 | 0.0000 | nie | — |
| TRX-USDT | squeeze | 5154 | 0.7963 | z ML − bez ML | 3 | 0.5150 | 0.5227 | 1.0000 | 0.0000 | nie | — |
| TRX-USDT | carry | 7028 | 0.79 | bez ML | 981 | -3.5687 | 0.6078 | 1.0000 | 0.0000 | nie | -6.5330 |
| TRX-USDT | carry | 7028 | 0.79 | z ML | 8 | -1.2888 | 0.5028 | 1.0000 | 0.0000 | nie | — |
| TRX-USDT | carry | 7028 | 0.79 | z ML − bez ML | 8 | 2.2799 | 0.8563 | 1.0000 | 0.0000 | nie | — |
| UNI-USDT | breakout | 5257 | 0.7979 | bez ML | 1059 | -0.0748 | 0.0342 | 1.0000 | 0.0000 | nie | — |
| UNI-USDT | breakout | 5257 | 0.7979 | z ML | 49 | -0.1059 | 0.1253 | 1.0000 | 0.0000 | nie | — |
| UNI-USDT | breakout | 5257 | 0.7979 | z ML − bez ML | 49 | -0.0311 | 0.0902 | 1.0000 | 0.0000 | nie | — |
| UNI-USDT | mean_reversion | 21599 | 0.799 | bez ML | 4223 | -0.3390 | 0.0358 | 1.0000 | 0.0000 | nie | -0.5159 |
| UNI-USDT | squeeze | 4835 | 0.7958 | bez ML | 950 | -0.2889 | 0.0703 | 1.0000 | 0.0000 | nie | — |
| UNI-USDT | squeeze | 4835 | 0.7958 | z ML | 1 | 2.3341 | 0.0000 | 1.0000 | 0.0000 | nie | — |
| UNI-USDT | squeeze | 4835 | 0.7958 | z ML − bez ML | 1 | 2.6229 | 0.0691 | 1.0000 | 0.0000 | nie | — |
| UNI-USDT | carry | 3296 | za mało epizodów w oknach | | | | | | | | |
| XLM-USDT | breakout | 5593 | 0.808 | bez ML | 1120 | -0.0832 | 0.0326 | 0.9950 | 0.0000 | nie | -0.2158 |
| XLM-USDT | breakout | 5593 | 0.808 | z ML | 53 | -0.1454 | 0.1075 | 1.0000 | 0.0000 | nie | — |
| XLM-USDT | breakout | 5593 | 0.808 | z ML − bez ML | 53 | -0.0623 | 0.1189 | 1.0000 | 0.0000 | nie | — |
| XLM-USDT | mean_reversion | 21118 | 0.8012 | bez ML | 4160 | -0.3426 | 0.0280 | 1.0000 | 0.0000 | nie | -0.4698 |
| XLM-USDT | mean_reversion | 21118 | 0.8012 | z ML | 1 | -1.1580 | 0.0000 | 1.0000 | 0.0000 | nie | — |
| XLM-USDT | mean_reversion | 21118 | 0.8012 | z ML − bez ML | 1 | -0.8155 | 0.0273 | 1.0000 | 0.0000 | nie | — |
| XLM-USDT | squeeze | 4917 | 0.8097 | bez ML | 972 | -0.3903 | 0.0562 | 1.0000 | 0.0000 | nie | -0.6096 |
| XLM-USDT | carry | 6159 | za mało epizodów w oknach | | | | | | | | |
| XRP-USDT | breakout | 5954 | 0.796 | bez ML | 1162 | -0.0639 | 0.0325 | 0.9765 | 0.0000 | nie | -0.1979 |
| XRP-USDT | breakout | 5954 | 0.796 | z ML | 28 | 0.0872 | 0.1723 | 1.0000 | 0.0000 | nie | — |
| XRP-USDT | breakout | 5954 | 0.796 | z ML − bez ML | 28 | 0.1511 | 0.1542 | 1.0000 | 0.0000 | nie | — |
| XRP-USDT | mean_reversion | 24989 | 0.7996 | bez ML | 4791 | -0.4157 | 0.0318 | 1.0000 | 0.0000 | nie | -0.5509 |
| XRP-USDT | mean_reversion | 24989 | 0.7996 | z ML | 7 | -0.0872 | 0.5367 | 1.0000 | 0.0000 | nie | — |
| XRP-USDT | mean_reversion | 24989 | 0.7996 | z ML − bez ML | 7 | 0.3286 | 0.3435 | 1.0000 | 0.0000 | nie | — |
| XRP-USDT | squeeze | 5445 | 0.7775 | bez ML | 1074 | -0.5369 | 0.0689 | 1.0000 | 0.0000 | nie | -0.8612 |
| XRP-USDT | carry | 2866 | za mało epizodów w oknach | | | | | | | | |
Brak przewagi raportujemy tak samo jak przewagę; karty A/B tylko dla rodziny, która przejdzie część ekonomiczną G20c na zamrożonym okresie (jedna próba). Lata i reżimy zmienności z pokryciem warunkowym: wersja JSON (`--json`) i plik w `--out-dir`.
obraz: sha-a40c797c9d82cca5b39c0621b27d85aecd6b9520
# Mózg AI M3: badanie rodzin, walk-forward przed zamrożeniem
Kod 21137ad6e7a5; zamrożony okres 2026-06-22 – 2026-12-21. Wynik w R po kosztach w oknie dowodu; „z ML” = zgodność ≥ 14/20 i mediana > 0. Holm krokowy na 157 podzbiorach przebiegu (α rodzinne 0,005, M53), dolne granice z poprawką Cornisha-Fishera.
| Para | Rodzina | Epizody | Pokrycie 80% | Podzbiór | n | Średnia R | Odch. | p | Poziom | Odrzucona | Dolna granica |
| ---- | ------- | ------- | ------------ | -------- | - | --------- | ----- | - | ------ | --------- | ------------- |
| AAVE-USDT | breakout | 4689 | 0.7998 | bez ML | 939 | -0.0758 | 0.0353 | 1.0000 | 0.0000 | nie | — |
| AAVE-USDT | breakout | 4689 | 0.7998 | z ML | 14 | 0.0823 | 0.2685 | 1.0000 | 0.0000 | nie | — |
| AAVE-USDT | breakout | 4689 | 0.7998 | z ML − bez ML | 14 | 0.1581 | 0.2600 | 1.0000 | 0.0000 | nie | — |
| AAVE-USDT | mean_reversion | 18399 | 0.8006 | bez ML | 3626 | -0.3372 | 0.0257 | 1.0000 | 0.0000 | nie | — |
| AAVE-USDT | squeeze | 4215 | 0.7963 | bez ML | 859 | -0.3058 | 0.0608 | 1.0000 | 0.0000 | nie | — |
| AAVE-USDT | carry | 8549 | za mało epizodów w oknach | | | | | | | | |
| ADA-USDT | breakout | 4847 | 0.8019 | bez ML | 964 | -0.1025 | 0.0351 | 1.0000 | 0.0000 | nie | — |
| ADA-USDT | breakout | 4847 | 0.8019 | z ML | 52 | -0.0005 | 0.1254 | 1.0000 | 0.0000 | nie | — |
| ADA-USDT | breakout | 4847 | 0.8019 | z ML − bez ML | 52 | 0.1020 | 0.1225 | 1.0000 | 0.0000 | nie | — |
| ADA-USDT | mean_reversion | 19806 | 0.801 | bez ML | 3935 | -0.3938 | 0.0408 | 1.0000 | 0.0000 | nie | — |
| ADA-USDT | squeeze | 4460 | 0.8067 | bez ML | 890 | -0.4266 | 0.0536 | 1.0000 | 0.0000 | nie | — |
| ADA-USDT | carry | 14683 | za mało epizodów w oknach | | | | | | | | |
| APT-USDT | breakout | 3388 | 0.8003 | bez ML | 671 | -0.0911 | 0.0413 | 1.0000 | 0.0000 | nie | — |
| APT-USDT | breakout | 3388 | 0.8003 | z ML | 24 | 0.0536 | 0.1786 | 1.0000 | 0.0000 | nie | — |
| APT-USDT | breakout | 3388 | 0.8003 | z ML − bez ML | 24 | 0.1447 | 0.1364 | 1.0000 | 0.0000 | nie | — |
| APT-USDT | mean_reversion | 13705 | 0.7992 | bez ML | 2665 | -0.3234 | 0.0431 | 1.0000 | 0.0000 | nie | — |
| APT-USDT | mean_reversion | 13705 | 0.7992 | z ML | 7 | 0.1725 | 0.5525 | 1.0000 | 0.0000 | nie | — |
| APT-USDT | mean_reversion | 13705 | 0.7992 | z ML − bez ML | 7 | 0.4959 | 0.4921 | 1.0000 | 0.0000 | nie | — |
| APT-USDT | squeeze | 3044 | 0.7993 | bez ML | 583 | -0.3093 | 0.0659 | 1.0000 | 0.0000 | nie | — |
| APT-USDT | carry | 7410 | 0.7994 | bez ML | 2901 | -0.9582 | 0.1537 | 1.0000 | 0.0000 | nie | — |
| APT-USDT | carry | 7410 | 0.7994 | z ML | 10 | -0.7917 | 0.3692 | 1.0000 | 0.0000 | nie | — |
| APT-USDT | carry | 7410 | 0.7994 | z ML − bez ML | 10 | 0.1665 | 0.3181 | 1.0000 | 0.0000 | nie | — |
| ATOM-USDT | breakout | 4299 | 0.8042 | bez ML | 858 | -0.0698 | 0.0370 | 1.0000 | 0.0000 | nie | — |
| ATOM-USDT | breakout | 4299 | 0.8042 | z ML | 52 | -0.2910 | 0.1155 | 1.0000 | 0.0000 | nie | — |
| ATOM-USDT | breakout | 4299 | 0.8042 | z ML − bez ML | 52 | -0.2212 | 0.1170 | 1.0000 | 0.0000 | nie | — |
| ATOM-USDT | mean_reversion | 16659 | 0.8005 | bez ML | 3278 | -0.3896 | 0.0501 | 1.0000 | 0.0000 | nie | — |
| ATOM-USDT | mean_reversion | 16659 | 0.8005 | z ML | 7 | -0.1914 | 0.5933 | 1.0000 | 0.0000 | nie | — |
| ATOM-USDT | mean_reversion | 16659 | 0.8005 | z ML − bez ML | 7 | 0.1982 | 0.6348 | 1.0000 | 0.0000 | nie | — |
| ATOM-USDT | squeeze | 3732 | 0.8005 | bez ML | 747 | -0.3117 | 0.0808 | 1.0000 | 0.0000 | nie | — |
| ATOM-USDT | carry | 7098 | 0.8029 | bez ML | 1243 | -0.9928 | 0.0886 | 1.0000 | 0.0000 | nie | — |
| AVAX-USDT | breakout | 4396 | 0.7986 | bez ML | 884 | -0.0680 | 0.0376 | 1.0000 | 0.0000 | nie | — |
| AVAX-USDT | breakout | 4396 | 0.7986 | z ML | 103 | -0.0266 | 0.0859 | 1.0000 | 0.0000 | nie | — |
| AVAX-USDT | breakout | 4396 | 0.7986 | z ML − bez ML | 103 | 0.0415 | 0.0850 | 1.0000 | 0.0000 | nie | — |
| AVAX-USDT | mean_reversion | 17892 | 0.7992 | bez ML | 3511 | -0.4117 | 0.0298 | 1.0000 | 0.0000 | nie | — |
| AVAX-USDT | mean_reversion | 17892 | 0.7992 | z ML | 9 | 0.3925 | 0.6246 | 1.0000 | 0.0000 | nie | — |
| AVAX-USDT | mean_reversion | 17892 | 0.7992 | z ML − bez ML | 9 | 0.8042 | 0.5147 | 1.0000 | 0.0000 | nie | — |
| AVAX-USDT | squeeze | 3973 | 0.7913 | bez ML | 786 | -0.3816 | 0.0774 | 1.0000 | 0.0000 | nie | — |
| AVAX-USDT | squeeze | 3973 | 0.7913 | z ML | 6 | 0.2823 | 0.7131 | 1.0000 | 0.0000 | nie | — |
| AVAX-USDT | squeeze | 3973 | 0.7913 | z ML − bez ML | 6 | 0.6640 | 0.6774 | 1.0000 | 0.0000 | nie | — |
| AVAX-USDT | carry | 7009 | za mało epizodów w oknach | | | | | | | | |
| BCH-USDT | breakout | 5165 | 0.7955 | bez ML | 1027 | -0.1258 | 0.0343 | 1.0000 | 0.0000 | nie | — |
| BCH-USDT | breakout | 5165 | 0.7955 | z ML | 25 | -0.1600 | 0.1730 | 1.0000 | 0.0000 | nie | — |
| BCH-USDT | breakout | 5165 | 0.7955 | z ML − bez ML | 25 | -0.0342 | 0.1410 | 1.0000 | 0.0000 | nie | — |
| BCH-USDT | mean_reversion | 20973 | 0.7988 | bez ML | 3976 | -0.4507 | 0.0355 | 1.0000 | 0.0000 | nie | — |
| BCH-USDT | mean_reversion | 20973 | 0.7988 | z ML | 2 | -0.0203 | 1.0392 | 1.0000 | 0.0000 | nie | — |
| BCH-USDT | mean_reversion | 20973 | 0.7988 | z ML − bez ML | 2 | 0.4303 | 0.5479 | 1.0000 | 0.0000 | nie | — |
| BCH-USDT | squeeze | 4615 | 0.802 | bez ML | 884 | -0.4856 | 0.0816 | 1.0000 | 0.0000 | nie | — |
| BCH-USDT | squeeze | 4615 | 0.802 | z ML | 2 | -1.3358 | 0.0318 | 1.0000 | 0.0000 | nie | — |
| BCH-USDT | squeeze | 4615 | 0.802 | z ML − bez ML | 2 | -0.8502 | 0.0822 | 1.0000 | 0.0000 | nie | — |
| BCH-USDT | carry | 18373 | 0.8333 | bez ML | 204 | -0.6931 | 0.1467 | 1.0000 | 0.0000 | nie | — |
| BTC-USDT | breakout | 5918 | 0.8007 | bez ML | 1169 | -0.1438 | 0.0333 | 1.0000 | 0.0000 | nie | -0.2752 |
| BTC-USDT | breakout | 5918 | 0.8007 | z ML | 25 | -0.0068 | 0.1725 | 1.0000 | 0.0000 | nie | — |
| BTC-USDT | breakout | 5918 | 0.8007 | z ML − bez ML | 25 | 0.1370 | 0.1520 | 1.0000 | 0.0000 | nie | — |
| BTC-USDT | mean_reversion | 24813 | 0.8006 | bez ML | 4700 | -1.0080 | 0.1624 | 1.0000 | 0.0000 | nie | -1.9700 |
| BTC-USDT | mean_reversion | 24813 | 0.8006 | z ML | 2 | 2.7326 | 0.4077 | 1.0000 | 0.0000 | nie | — |
| BTC-USDT | mean_reversion | 24813 | 0.8006 | z ML − bez ML | 2 | 3.7405 | 0.3378 | 1.0000 | 0.0000 | nie | — |
| BTC-USDT | squeeze | 5074 | 0.7996 | bez ML | 1038 | -0.6816 | 0.0694 | 1.0000 | 0.0000 | nie | -0.9587 |
| BTC-USDT | carry | 15523 | za mało epizodów w oknach | | | | | | | | |
| DOGE-USDT | breakout | 4678 | 0.8017 | bez ML | 948 | -0.0826 | 0.0362 | 1.0000 | 0.0000 | nie | — |
| DOGE-USDT | breakout | 4678 | 0.8017 | z ML | 75 | -0.1338 | 0.1087 | 1.0000 | 0.0000 | nie | — |
| DOGE-USDT | breakout | 4678 | 0.8017 | z ML − bez ML | 75 | -0.0512 | 0.1196 | 1.0000 | 0.0000 | nie | — |
| DOGE-USDT | mean_reversion | 20292 | 0.7996 | bez ML | 3998 | -0.4188 | 0.0321 | 1.0000 | 0.0000 | nie | — |
| DOGE-USDT | mean_reversion | 20292 | 0.7996 | z ML | 6 | -0.0564 | 0.3641 | 1.0000 | 0.0000 | nie | — |
| DOGE-USDT | mean_reversion | 20292 | 0.7996 | z ML − bez ML | 6 | 0.3624 | 0.4260 | 1.0000 | 0.0000 | nie | — |
| DOGE-USDT | squeeze | 4397 | 0.7959 | bez ML | 872 | -0.4380 | 0.0589 | 1.0000 | 0.0000 | nie | — |
| DOGE-USDT | squeeze | 4397 | 0.7959 | z ML | 7 | 1.3090 | 0.6500 | 1.0000 | 0.0000 | nie | — |
| DOGE-USDT | squeeze | 4397 | 0.7959 | z ML − bez ML | 7 | 1.7470 | 0.6685 | 1.0000 | 0.0000 | nie | — |
| DOGE-USDT | carry | 8403 | za mało epizodów w oknach | | | | | | | | |
| DOT-USDT | breakout | 4812 | 0.8018 | bez ML | 979 | -0.0416 | 0.0358 | 1.0000 | 0.0000 | nie | — |
| DOT-USDT | breakout | 4812 | 0.8018 | z ML | 78 | 0.0248 | 0.1029 | 1.0000 | 0.0000 | nie | — |
| DOT-USDT | breakout | 4812 | 0.8018 | z ML − bez ML | 78 | 0.0664 | 0.0962 | 1.0000 | 0.0000 | nie | — |
| DOT-USDT | mean_reversion | 19427 | 0.8014 | bez ML | 3772 | -0.3799 | 0.0294 | 1.0000 | 0.0000 | nie | — |
| DOT-USDT | mean_reversion | 19427 | 0.8014 | z ML | 1 | -2.2341 | 0.0000 | 1.0000 | 0.0000 | nie | — |
| DOT-USDT | mean_reversion | 19427 | 0.8014 | z ML − bez ML | 1 | -1.8543 | 0.0286 | 1.0000 | 0.0000 | nie | — |
| DOT-USDT | squeeze | 4340 | 0.8007 | bez ML | 858 | -0.2547 | 0.0566 | 1.0000 | 0.0000 | nie | — |
| DOT-USDT | squeeze | 4340 | 0.8007 | z ML | 2 | 0.4829 | 1.8499 | 1.0000 | 0.0000 | nie | — |
| DOT-USDT | squeeze | 4340 | 0.8007 | z ML − bez ML | 2 | 0.7376 | 1.4082 | 1.0000 | 0.0000 | nie | — |
| DOT-USDT | carry | 11849 | 0.8003 | bez ML | 786 | -1.0053 | 0.1336 | 1.0000 | 0.0000 | nie | — |
| ETC-USDT | breakout | 4716 | 0.8039 | bez ML | 923 | -0.0703 | 0.0365 | 1.0000 | 0.0000 | nie | — |
| ETC-USDT | breakout | 4716 | 0.8039 | z ML | 44 | 0.1475 | 0.1609 | 1.0000 | 0.0000 | nie | — |
| ETC-USDT | breakout | 4716 | 0.8039 | z ML − bez ML | 44 | 0.2178 | 0.1579 | 1.0000 | 0.0000 | nie | — |
| ETC-USDT | mean_reversion | 19527 | 0.8011 | bez ML | 3686 | -0.4275 | 0.0348 | 1.0000 | 0.0000 | nie | — |
| ETC-USDT | mean_reversion | 19527 | 0.8011 | z ML | 6 | 1.5958 | 1.1836 | 1.0000 | 0.0000 | nie | — |
| ETC-USDT | mean_reversion | 19527 | 0.8011 | z ML − bez ML | 6 | 2.0234 | 0.5953 | 1.0000 | 0.0000 | nie | — |
| ETC-USDT | squeeze | 4239 | 0.7923 | bez ML | 833 | -0.4655 | 0.0571 | 1.0000 | 0.0000 | nie | — |
| ETC-USDT | carry | 10311 | 0.8298 | bez ML | 94 | -0.2494 | 0.1449 | 1.0000 | 0.0000 | nie | — |
| ETC-USDT | carry | 10311 | 0.8298 | z ML | 1 | -1.0938 | 0.0000 | 1.0000 | 0.0000 | nie | — |
| ETC-USDT | carry | 10311 | 0.8298 | z ML − bez ML | 1 | -0.8443 | 0.1182 | 1.0000 | 0.0000 | nie | — |
| ETH-USDT | breakout | 4915 | 0.7988 | bez ML | 974 | -0.0931 | 0.0366 | 1.0000 | 0.0000 | nie | — |
| ETH-USDT | breakout | 4915 | 0.7988 | z ML | 44 | 0.0181 | 0.1194 | 1.0000 | 0.0000 | nie | — |
| ETH-USDT | breakout | 4915 | 0.7988 | z ML − bez ML | 44 | 0.1112 | 0.1342 | 1.0000 | 0.0000 | nie | — |
| ETH-USDT | mean_reversion | 21865 | 0.7999 | bez ML | 4248 | -0.5531 | 0.0390 | 1.0000 | 0.0000 | nie | — |
| ETH-USDT | squeeze | 4465 | 0.8002 | bez ML | 886 | -0.5000 | 0.0618 | 1.0000 | 0.0000 | nie | — |
| ETH-USDT | carry | 5693 | za mało epizodów w oknach | | | | | | | | |
| FIL-USDT | breakout | 4615 | 0.8083 | bez ML | 913 | -0.0785 | 0.0366 | 1.0000 | 0.0000 | nie | — |
| FIL-USDT | breakout | 4615 | 0.8083 | z ML | 56 | -0.0972 | 0.1309 | 1.0000 | 0.0000 | nie | — |
| FIL-USDT | breakout | 4615 | 0.8083 | z ML − bez ML | 56 | -0.0187 | 0.1395 | 1.0000 | 0.0000 | nie | — |
| FIL-USDT | mean_reversion | 18928 | 0.801 | bez ML | 3768 | -0.3253 | 0.0313 | 1.0000 | 0.0000 | nie | — |
| FIL-USDT | mean_reversion | 18928 | 0.801 | z ML | 13 | 0.2486 | 0.4367 | 1.0000 | 0.0000 | nie | — |
| FIL-USDT | mean_reversion | 18928 | 0.801 | z ML − bez ML | 13 | 0.5739 | 0.2531 | 1.0000 | 0.0000 | nie | — |
| FIL-USDT | squeeze | 4205 | 0.8081 | bez ML | 813 | -0.2172 | 0.0584 | 1.0000 | 0.0000 | nie | — |
| FIL-USDT | squeeze | 4205 | 0.8081 | z ML | 3 | 1.1239 | 1.2129 | 1.0000 | 0.0000 | nie | — |
| FIL-USDT | squeeze | 4205 | 0.8081 | z ML − bez ML | 3 | 1.3411 | 1.0690 | 1.0000 | 0.0000 | nie | — |
| FIL-USDT | carry | 9700 | 0.7719 | bez ML | 263 | -0.5043 | 0.2567 | 1.0000 | 0.0000 | nie | — |
| LINK-USDT | breakout | 5218 | 0.7987 | bez ML | 1048 | -0.0745 | 0.0421 | 1.0000 | 0.0000 | nie | — |
| LINK-USDT | breakout | 5218 | 0.7987 | z ML | 66 | -0.0104 | 0.1007 | 1.0000 | 0.0000 | nie | — |
| LINK-USDT | breakout | 5218 | 0.7987 | z ML − bez ML | 66 | 0.0641 | 0.0969 | 1.0000 | 0.0000 | nie | — |
| LINK-USDT | mean_reversion | 20713 | 0.8023 | bez ML | 4082 | -0.3633 | 0.0288 | 1.0000 | 0.0000 | nie | — |
| LINK-USDT | mean_reversion | 20713 | 0.8023 | z ML | 14 | 0.0557 | 0.4103 | 1.0000 | 0.0000 | nie | — |
| LINK-USDT | mean_reversion | 20713 | 0.8023 | z ML − bez ML | 14 | 0.4190 | 0.2856 | 1.0000 | 0.0000 | nie | — |
| LINK-USDT | squeeze | 4669 | 0.7943 | bez ML | 909 | -0.4079 | 0.0531 | 1.0000 | 0.0000 | nie | — |
| LINK-USDT | carry | 21220 | za mało epizodów w oknach | | | | | | | | |
| LTC-USDT | breakout | 5320 | 0.799 | bez ML | 1035 | -0.1046 | 0.0338 | 1.0000 | 0.0000 | nie | — |
| LTC-USDT | breakout | 5320 | 0.799 | z ML | 15 | -0.1705 | 0.1417 | 1.0000 | 0.0000 | nie | — |
| LTC-USDT | breakout | 5320 | 0.799 | z ML − bez ML | 15 | -0.0659 | 0.1449 | 1.0000 | 0.0000 | nie | — |
| LTC-USDT | mean_reversion | 21545 | 0.8003 | bez ML | 4082 | -0.4366 | 0.0361 | 1.0000 | 0.0000 | nie | — |
| LTC-USDT | mean_reversion | 21545 | 0.8003 | z ML | 5 | 0.4362 | 0.7809 | 1.0000 | 0.0000 | nie | — |
| LTC-USDT | mean_reversion | 21545 | 0.8003 | z ML − bez ML | 5 | 0.8727 | 0.7638 | 1.0000 | 0.0000 | nie | — |
| LTC-USDT | squeeze | 4820 | 0.8032 | bez ML | 945 | -0.4907 | 0.0653 | 1.0000 | 0.0000 | nie | — |
| LTC-USDT | carry | 19960 | za mało epizodów w oknach | | | | | | | | |
| NEAR-USDT | breakout | 4261 | 0.8077 | bez ML | 853 | -0.1189 | 0.0377 | 1.0000 | 0.0000 | nie | — |
| NEAR-USDT | breakout | 4261 | 0.8077 | z ML | 48 | -0.1844 | 0.1241 | 1.0000 | 0.0000 | nie | — |
| NEAR-USDT | breakout | 4261 | 0.8077 | z ML − bez ML | 48 | -0.0656 | 0.0939 | 1.0000 | 0.0000 | nie | — |
| NEAR-USDT | mean_reversion | 17139 | 0.7991 | bez ML | 3365 | -1.2475 | 0.9254 | 1.0000 | 0.0000 | nie | — |
| NEAR-USDT | mean_reversion | 17139 | 0.7991 | z ML | 2 | 1.2581 | 1.0440 | 1.0000 | 0.0000 | nie | — |
| NEAR-USDT | mean_reversion | 17139 | 0.7991 | z ML − bez ML | 2 | 2.5056 | 1.1829 | 1.0000 | 0.0000 | nie | — |
| NEAR-USDT | squeeze | 3907 | 0.8023 | bez ML | 769 | -0.2307 | 0.0707 | 1.0000 | 0.0000 | nie | — |
| NEAR-USDT | carry | 6988 | za mało epizodów w oknach | | | | | | | | |
| SOL-USDT | breakout | 4259 | 0.7959 | bez ML | 882 | -0.0964 | 0.0369 | 1.0000 | 0.0000 | nie | — |
| SOL-USDT | breakout | 4259 | 0.7959 | z ML | 76 | 0.0247 | 0.1078 | 1.0000 | 0.0000 | nie | — |
| SOL-USDT | breakout | 4259 | 0.7959 | z ML − bez ML | 76 | 0.1211 | 0.1157 | 1.0000 | 0.0000 | nie | — |
| SOL-USDT | mean_reversion | 18179 | 0.801 | bez ML | 3638 | -0.4225 | 0.0391 | 1.0000 | 0.0000 | nie | — |
| SOL-USDT | squeeze | 3844 | 0.7929 | bez ML | 763 | -0.4833 | 0.0617 | 1.0000 | 0.0000 | nie | — |
| SOL-USDT | squeeze | 3844 | 0.7929 | z ML | 1 | -1.2031 | 0.0000 | 1.0000 | 0.0000 | nie | — |
| SOL-USDT | squeeze | 3844 | 0.7929 | z ML − bez ML | 1 | -0.7199 | 0.0601 | 1.0000 | 0.0000 | nie | — |
| SOL-USDT | carry | 6638 | 0.8267 | bez ML | 150 | -0.3447 | 0.1151 | 1.0000 | 0.0000 | nie | — |
| TRX-USDT | breakout | 4438 | 0.8011 | bez ML | 870 | -0.0687 | 0.0402 | 1.0000 | 0.0000 | nie | — |
| TRX-USDT | breakout | 4438 | 0.8011 | z ML | 29 | 0.0334 | 0.1956 | 1.0000 | 0.0000 | nie | — |
| TRX-USDT | breakout | 4438 | 0.8011 | z ML − bez ML | 29 | 0.1020 | 0.1685 | 1.0000 | 0.0000 | nie | — |
| TRX-USDT | mean_reversion | 16300 | 0.7963 | bez ML | 3210 | -1.2544 | 0.0655 | 1.0000 | 0.0000 | nie | — |
| TRX-USDT | squeeze | 3790 | 0.8079 | bez ML | 734 | -0.7601 | 0.0957 | 1.0000 | 0.0000 | nie | — |
| TRX-USDT | carry | 11737 | 0.7921 | bez ML | 1010 | -5.5251 | 1.0285 | 1.0000 | 0.0000 | nie | — |
| UNI-USDT | breakout | 4242 | 0.8007 | bez ML | 828 | -0.0875 | 0.0385 | 1.0000 | 0.0000 | nie | — |
| UNI-USDT | breakout | 4242 | 0.8007 | z ML | 30 | -0.0069 | 0.1608 | 1.0000 | 0.0000 | nie | — |
| UNI-USDT | breakout | 4242 | 0.8007 | z ML − bez ML | 30 | 0.0806 | 0.1411 | 1.0000 | 0.0000 | nie | — |
| UNI-USDT | mean_reversion | 16874 | 0.7985 | bez ML | 3306 | -0.3198 | 0.0263 | 1.0000 | 0.0000 | nie | — |
| UNI-USDT | squeeze | 3783 | 0.8011 | bez ML | 759 | -0.6089 | 0.2392 | 1.0000 | 0.0000 | nie | — |
| UNI-USDT | squeeze | 3783 | 0.8011 | z ML | 14 | -0.7691 | 0.3514 | 1.0000 | 0.0000 | nie | — |
| UNI-USDT | squeeze | 3783 | 0.8011 | z ML − bez ML | 14 | -0.1602 | 0.4290 | 1.0000 | 0.0000 | nie | — |
| UNI-USDT | carry | 1237 | za mało epizodów w oknach | | | | | | | | |
| XLM-USDT | breakout | 4410 | 0.8005 | bez ML | 877 | -0.0602 | 0.0367 | 1.0000 | 0.0000 | nie | — |
| XLM-USDT | breakout | 4410 | 0.8005 | z ML | 39 | -0.1934 | 0.1387 | 1.0000 | 0.0000 | nie | — |
| XLM-USDT | breakout | 4410 | 0.8005 | z ML − bez ML | 39 | -0.1333 | 0.1327 | 1.0000 | 0.0000 | nie | — |
| XLM-USDT | mean_reversion | 16498 | 0.8005 | bez ML | 3304 | -0.3475 | 0.0319 | 1.0000 | 0.0000 | nie | — |
| XLM-USDT | mean_reversion | 16498 | 0.8005 | z ML | 2 | -1.0999 | 0.0409 | 1.0000 | 0.0000 | nie | — |
| XLM-USDT | mean_reversion | 16498 | 0.8005 | z ML − bez ML | 2 | -0.7523 | 0.0310 | 1.0000 | 0.0000 | nie | — |
| XLM-USDT | squeeze | 3795 | 0.7958 | bez ML | 764 | -0.3513 | 0.0620 | 1.0000 | 0.0000 | nie | — |
| XLM-USDT | carry | 7622 | 0.8676 | bez ML | 68 | -1.8753 | 0.7664 | 1.0000 | 0.0000 | nie | — |
| XRP-USDT | breakout | 4688 | 0.8049 | bez ML | 948 | -0.0727 | 0.0363 | 1.0000 | 0.0000 | nie | — |
| XRP-USDT | breakout | 4688 | 0.8049 | z ML | 44 | 0.1443 | 0.1860 | 1.0000 | 0.0000 | nie | — |
| XRP-USDT | breakout | 4688 | 0.8049 | z ML − bez ML | 44 | 0.2170 | 0.1385 | 1.0000 | 0.0000 | nie | — |
| XRP-USDT | mean_reversion | 19715 | 0.8014 | bez ML | 3792 | -0.5012 | 0.0390 | 1.0000 | 0.0000 | nie | — |
| XRP-USDT | mean_reversion | 19715 | 0.8014 | z ML | 5 | -0.2991 | 0.4275 | 1.0000 | 0.0000 | nie | — |
| XRP-USDT | mean_reversion | 19715 | 0.8014 | z ML − bez ML | 5 | 0.2021 | 0.3440 | 1.0000 | 0.0000 | nie | — |
| XRP-USDT | squeeze | 4282 | 0.8054 | bez ML | 822 | -0.5369 | 0.0654 | 1.0000 | 0.0000 | nie | — |
| XRP-USDT | squeeze | 4282 | 0.8054 | z ML | 1 | -1.7930 | 0.0000 | 1.0000 | 0.0000 | nie | — |
| XRP-USDT | squeeze | 4282 | 0.8054 | z ML − bez ML | 1 | -1.2561 | 0.0637 | 1.0000 | 0.0000 | nie | — |
| XRP-USDT | carry | 8254 | za mało epizodów w oknach | | | | | | | | |
Brak przewagi raportujemy tak samo jak przewagę; karty A/B tylko dla rodziny, która przejdzie część ekonomiczną G20c na zamrożonym okresie (jedna próba). Lata i reżimy zmienności z pokryciem warunkowym: wersja JSON (`--json`) i plik w `--out-dir`.
with:
  name: brain-study
  path: out/
  retention-days: 90
  if-no-files-found: warn
  compression-level: 6
  overwrite: false
  include-hidden-files: false
  archive: true
With the provided path, there will be 2 files uploaded
Artifact name is valid!
Root directory input is valid!
Uploading artifact: brain-study.zip
Beginning upload of artifact content to blob storage
Uploaded bytes 7454
Finished uploading artifact content to blob storage!
SHA256 digest of uploaded artifact is b1afd413c84bd6301894672fc5780a3445c9b94bee97e52cee67f871dc0df857
Finalizing artifact upload
Artifact brain-study successfully finalized. Artifact ID 17517787648
Artifact brain-study has been successfully uploaded! Final size is 7454 bytes. Artifact ID is 17517787648
Artifact download URL: https://github.com/MiloszPiekarski/crypto_inteligence_app/actions/runs/50970230729/artifacts/17517787648
[36;1mrm -f ~/.ssh/id_ed25519[0m
shell: /usr/bin/bash -e {0}

