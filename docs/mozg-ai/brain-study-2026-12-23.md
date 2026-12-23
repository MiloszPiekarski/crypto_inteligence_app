# Mózg AI M3: badanie łączne i horyzont godzinowy (brain-study, 23.12.2026)

Przebieg `brain-study.yml` 51343137577 na `main` (job 158619279197, 13:25–14:49 UTC; obraz
`sha-8a7440cb` dla OKX 1 min, OKX 1 h i Bybit 1 min, `sha-a6e94b79` dla Bybit 1 h, bo w trakcie
wdrożono następny PR; kod Mózgu w obu taki sam, hash `f6831ab1d1ca`). Pierwszy przebieg po
M59 (badanie łączne: jeden zespół na rodzinę ze wszystkich 20 par, okna na wspólnym kalendarzu)
i M60 (skaner także na świecach 1 h, etykiety na minutach). Walk-forward na historii przed
zamrożonym okresem (2026-06-22 – 2026-12-21 nietknięty, M55), Holm krokowy na 10–12 podzbiorach
przebiegu, α rodzinne 0,005 (M53). Poprzednie badanie: `brain-study-2026-12-22-wieczor.md`.
Wariant z wejściem zleceniem z limitem (M61, `brain-study-limit.yml`): sekcja niżej.

## Wynik (uczciwie: przewagi nadal brak)

Średnia R po kosztach w oknie dowodu, podzbiór „bez ML” (wszystkie epizody rodziny), wszystkie
pary razem; w nawiasie n.

| Rodzina        | OKX 1 min       | Bybit 1 min     | OKX 1 h        | Bybit 1 h      |
| -------------- | --------------- | --------------- | -------------- | -------------- |
| breakout       | −0,080 (23 169) | −0,074 (22 428) | −0,037 (2 635) | −0,039 (2 553) |
| mean_reversion | −0,209 (39 640) | −0,210 (37 690) | −0,114 (5 407) | −0,113 (5 206) |
| squeeze        | −0,211 (9 710)  | −0,212 (9 198)  | −0,077 (1 339) | −0,095 (1 266) |
| carry          | −0,098 (268)    | −0,078 (295)    | −0,027 (130)   | +0,044 (141)   |

- **Badanie łączne nie zmieniło obrazu par.** Średnie są takie jak mediany par z 22.12
  (breakout −0,08, powrót do średniej i ściśnięcie −0,21), tylko z ciaśniejszym przedziałem.
  Żaden z 44 podzbiorów nie przeszedł Holma.
- **Horyzont godzinowy zmniejsza stratę o połowę, ale jej nie odwraca.** Na świecach 1 h próg
  kosztu M57 prawie nic nie odrzuca (0–3% kandydatów zamiast 47–57% przy powrocie do średniej
  i ściśnięciu na minutach), a strata to −0,04 do −0,11 R. Carry na Bybit 1 h ma +0,044 R przy
  n = 141 (za mało dla `MIN_N` = 200, bez dowodu).
- **Najmocniejsza wskazówka: breakout 1 h z filtrem ML.** „z ML” +0,043 R (OKX, n = 373)
  i +0,114 R (Bybit, n = 287), różnica „z ML − bez ML” +0,081 R (p = 0,11) i +0,153 R
  (p = 0,029). Obie giełdy w tę samą stronę, ale daleko od poziomu Holma (0,0004) i dolnej
  granicy > 0. Wartości p podzbioru „z ML” w tym przebiegu są nieważne (błąd niżej, M62);
  różnica była liczona poprawnie.
- **Duże średnie „z ML” przy powrocie do średniej i ściśnięciu (do +0,69 R) mają n = 4–155**
  i znaki różne na giełdach (OKX 1 min −0,17, Bybit 1 min +0,45): szum małych prób.

Próg kosztu (M57), kandydaci wszystkich par, odrzucone:

| Rodzina        | OKX 1 min | Bybit 1 min | OKX 1 h | Bybit 1 h |
| -------------- | --------- | ----------- | ------- | --------- |
| breakout       | 2,3%      | 2,7%        | 0,0%    | 0,0%      |
| mean_reversion | 47,0%     | 49,9%       | 2,4%    | 2,7%      |
| squeeze        | 52,7%     | 56,8%       | 1,8%    | 2,1%      |
| carry          | 1,3%      | 1,8%        | 0,0%    | 0,0%      |

## Błąd w statystyce podzbioru „z ML” i poprawka (M62)

W raporcie każdy podzbiór „z ML” miał p = 1, także przy dodatniej średniej i n > 200. Przyczyna:
blok bootstrapu stacjonarnego był liczony z gęstości wszystkich epizodów (epizody z 21 dni,
zasada 12), a podzbiór „z ML” to 1–3% epizodów, więc ten sam blok w jego epizodach obejmował
wiele miesięcy. Podzbiór nigdy nie miał 20 bloków (`MIN_BLOCKS`), więc był zawsze „za mało
danych”. Karta A/B z filtrem ML była niemożliwa niezależnie od danych.

Pierwsza poprawka (blok z gęstości samego podzbioru) nie przeszła niezależnej recenzji
(`docs/recenzje/M62-blok-bootstrapu.md`): gdy wybór ML jest skupiony w czasie (np. w okresach
wysokiej zmienności, a zespół wybiera po cechach rynku), blok z gęstości średniej obejmuje kilka
dni zamiast 21, bootstrap tnie wspólny reżim i fałszywych odkryć jest 9,8–15% zamiast 0,5%.
Wersja przyjęta (M62, roadmapa):

- średnia „z ML” z tych samych prób bootstrapu pełnej serii co różnica „z ML − bez ML”, czyli
  z blokami w czasie kalendarza (wybrane skupione w reżimie zostają razem w swoim bloku);
- dodatkowy warunek rozłożenia w czasie: wybrane w ≥ `MIN_BLOCKS` = 20 różnych okresach 21 dni
  okna dowodu (`ml_periods` w raporcie JSON), inaczej „za mało danych”.

Symulacja (prawdziwe `selected_stat`, okno 500 dni, wybór ok. 300 epizodów, brak przewagi,
400 przebiegów na scenariusz), odsetek p ≤ 0,005:

| Scenariusz (w = udział wspólnego dryfu reżimu w wariancji) | Okresy z wybranymi | „z ML” | „bez ML” |
| ---------------------------------------------------------- | ------------------ | ------ | -------- |
| w = 0, wybór losowy                                        | 24                 | 0,3%   | 0,3%     |
| w = 0, wybór tylko w górnych 15% zmienności                | 9,7 (za mało)      | 0%     | 0,3%     |
| w = 0,02, wybór losowy                                     | 24                 | 1,8%   | 6,2%     |
| w = 0,02, wybór skupiony (k = 1,5)                         | 18,0               | 0,8%   | 7,3%     |
| w = 0,02, wybór skupiony (k = 4)                           | 8,6 (za mało)      | 0%     | 9,1%     |
| w = 0,05, wybór losowy                                     | 24                 | 3,0%   | 6,8%     |
| w = 0,05, wybór skupiony (k = 1,5)                         | 18,0               | 1,3%   | 7,9%     |

Skupiony wybór już nie daje fałszywych odkryć. Zostaje problem szerszy (uwaga P2-a recenzji,
poza tą zmianą): **przy wspólnym dryfie reżimu bootstrap z blokiem 21 dni przy ok. 24 blokach
jest za łagodny także dla „bez ML” (6–9% zamiast 0,5%).** Test szumu z M53 (GARCH, epizody bez
wspólnego dryfu) tego nie modelował. Dotąd nie wywołało to fałszywej karty (żaden podzbiór nie
przeszedł Holma, średnie „bez ML” są ujemne), ale zasada pewności przewagi ≥ 95% wymaga
poprawki przed jakimkolwiek kandydatem.

## Wejście zleceniem z limitem (M61, brain-study-limit, 23.12.2026)

Przebieg `brain-study-limit.yml` 51343205270 (job 158678731862, 14:48–16:22 UTC; obraz
`sha-a6e94b79` dla OKX, `sha-e4a400b1` dla Bybit, kod Mózgu ten sam, `f6831ab1d1ca`). Te same
pary, okna i Holm co wyżej, osobne rodziny prób `…-limit`. Zlecenie z limitem po cenie
odniesienia skanera, ważne 60 minut, wypełnienie tylko przy przejściu ceny przez limit,
prowizja maker, bez poślizgu wejścia; próg kosztu z kosztem 0,10% zamiast 0,16%.

| Rodzina        | OKX 1 min       | Bybit 1 min     | OKX 1 h         | Bybit 1 h       |
| -------------- | --------------- | --------------- | --------------- | --------------- |
| breakout       | −0,083 (−0,080) | −0,080 (−0,074) | −0,031 (−0,037) | −0,028 (−0,039) |
| mean_reversion | −0,271 (−0,209) | −0,269 (−0,210) | −0,136 (−0,114) | −0,130 (−0,113) |
| squeeze        | −0,287 (−0,211) | −0,283 (−0,212) | −0,076 (−0,077) | −0,073 (−0,095) |
| carry          | −0,102 (−0,098) | −0,076 (−0,078) | −0,045 (−0,027) | +0,029 (+0,044) |

W nawiasie wynik z wejściem rynkowym (tabela wyżej). Średnia R „bez ML”, wszystkie pary razem.

- **Tańsze wejście nie tworzy przewagi, a na minutach ją pogarsza.** Powrót do średniej
  i ściśnięcie tracą −0,27 do −0,29 R zamiast −0,21. Dwa powody widać w liczbach: niższy koszt
  wpuszcza przez próg kosztu dwa razy więcej transakcji z wąskim stopem (odrzucone 22–25%
  zamiast 47–57%), a te marginalne transakcje tracą; wypełnienie tylko przy przejściu ceny przez
  limit to negatywna selekcja (zlecenie wypełnia się głównie wtedy, gdy ruch idzie dalej
  przeciw pozycji).
- **Na świecach 1 h różnice są w granicach szumu** (breakout −0,03 zamiast −0,04, powrót do
  średniej −0,13 zamiast −0,11). Żaden z 44 podzbiorów nie przeszedł Holma.
- Breakout 1 h z filtrem ML znów w tę samą stronę (różnica „z ML − bez ML” +0,054 R, p = 0,22,
  i +0,103 R, p = 0,092), bez istotności.
- **Wniosek:** M61 zostaje w kodzie jako wariant badania, ale nie jest kierunkiem. Brak
  przewagi nie wynika z kosztu wejścia, tylko z braku przewagi samych reguł wejścia.

Próg kosztu (M57) z kosztem wejścia maker, odrzucone:

| Rodzina        | OKX 1 min | Bybit 1 min | OKX 1 h | Bybit 1 h |
| -------------- | --------- | ----------- | ------- | --------- |
| breakout       | 0,5%      | 0,6%        | 0,0%    | 0,0%      |
| mean_reversion | 22,4%     | 24,1%       | 0,4%    | 0,5%      |
| squeeze        | 22,9%     | 25,0%       | 0,3%    | 0,4%      |
| carry          | 0,3%      | 0,5%        | 0,0%    | 0,0%      |

## Dalej

1. **M63, wnioskowanie odporne na dryf reżimu** (przed kandydatem i próbą `--frozen`): test
   szumu z dryfem reżimu (w ∈ {0,02, 0,05}, korelacja 21 dni) jako warunek, estymator, który
   go spełnia przy rozsądnej mocy, symulacja i niezależna recenzja. Wstępna symulacja (okno
   500 dni, 48 epizodów dziennie, 1000 przebiegów, odsetek p ≤ 0,005 bez przewagi) pokazuje
   kompromis: średnie okresów 21 dni z rozkładem t 5,9–6,2%, 42 dni 2,0–2,8%, 63 dni 1,0–1,7%;
   Newey–West na sumach dziennych z oknem 63 dni 1,3–1,9%, z oknem 126 dni 0,1–0,4% (rozmiar
   trzyma, ale przy ok. 3 stopniach swobody moc jest bliska zera). Wybór zależy od tego, jak
   silna jest zależność w prawdziwych wynikach, więc najpierw pomiar: od tego PR raport
   `brain-study` podaje dla każdej rodziny współczynnik wariancji średniej okresów 21 i 63 dni
   z okna treningu (`variance_ratio`, ok. 1 = brak wspólnego reżimu).
2. **Okno dowodu w próbie `--frozen` (uwaga P2-b recenzji):** zamrożony okres ma ok. 182 dni,
   czyli ok. 8,6 okresu 21 dni < `MIN_BLOCKS` = 20, więc obecnie żaden podzbiór nie może tam
   być „dość danych” i jedyna próba zawsze kończyłaby się „nie”. Decyzja razem z M63, przed
   pierwszą próbą i bez patrzenia na zamrożone dane (M56: próby i tak nie ma bez kandydata).
3. Po M63 nowe źródło przewagi zamiast kolejnych wariantów kosztu: cechy z M43 (czas odbioru,
   przepływ arkusza, znikające zlecenia), gdy archiwum minutowe będzie miało dość dni, oraz
   powtórka `brain-study` z poprawionym „z ML” (breakout 1 h jest jedyną wskazówką).

## Surowy raport z przebiegu

```text
obraz: sha-8a7440cb9af74523dc83ef0c9e5ee3abbec6c7bc
# Mózg AI M3: badanie rodzin, walk-forward przed zamrożeniem
Kod f6831ab1d1ca; zamrożony okres 2026-06-22 – 2026-12-21. Wynik w R po kosztach w oknie dowodu; „z ML” = zgodność ≥ 14/20 i mediana > 0. Holm krokowy na 10 podzbiorach przebiegu (α rodzinne 0,005, M53), dolne granice z poprawką Cornisha-Fishera.
| Para | Rodzina | Epizody | Pokrycie 80% | Podzbiór | n | Średnia R | Odch. | p | Poziom | Odrzucona | Dolna granica |
| ---- | ------- | ------- | ------------ | -------- | - | --------- | ----- | - | ------ | --------- | ------------- |
| **wszystkie (20), badanie łączne** | breakout | 107910 | 0.8003 | bez ML | 23169 | -0.0795 | 0.0150 | 1.0000 | 0.0005 | nie | -0.1312 |
| **wszystkie (20), badanie łączne** | breakout | 107910 | 0.8003 | z ML | 256 | 0.0024 | 0.0439 | 1.0000 | 0.0005 | nie | — |
| **wszystkie (20), badanie łączne** | breakout | 107910 | 0.8003 | z ML − bez ML | 256 | 0.0819 | 0.0679 | 0.1119 | 0.0005 | nie | -0.1254 |
| **wszystkie (20), badanie łączne** | mean_reversion | 230842 | 0.7999 | bez ML | 39640 | -0.2087 | 0.0166 | 1.0000 | 0.0005 | nie | -0.2650 |
| **wszystkie (20), badanie łączne** | mean_reversion | 230842 | 0.7999 | z ML | 151 | -0.1677 | 0.6417 | 1.0000 | 0.0005 | nie | — |
| **wszystkie (20), badanie łączne** | mean_reversion | 230842 | 0.7999 | z ML − bez ML | 151 | 0.0411 | 0.5805 | 1.0000 | 0.0005 | nie | — |
| **wszystkie (20), badanie łączne** | squeeze | 56079 | 0.8003 | bez ML | 9710 | -0.2106 | 0.0266 | 1.0000 | 0.0005 | nie | -0.3005 |
| **wszystkie (20), badanie łączne** | carry | 3766 | 0.8545 | bez ML | 268 | -0.0976 | 0.0439 | 0.9860 | 0.0005 | nie | -0.2395 |
| **wszystkie (20), badanie łączne** | carry | 3766 | 0.8545 | z ML | 63 | -0.0386 | 0.0759 | 1.0000 | 0.0005 | nie | — |
| **wszystkie (20), badanie łączne** | carry | 3766 | 0.8545 | z ML − bez ML | 63 | 0.0590 | 0.0701 | 1.0000 | 0.0005 | nie | — |
Próg kosztu (M57: koszt wejścia i wyjścia ≤ 0,25 R), kandydaci wszystkich par:
| Rodzina | Przed progiem | Po progu | Odrzucone |
| ------- | ------------- | -------- | --------- |
| breakout | 1208760 | 1180422 | 28338 (2.3%) |
| carry | 1387152 | 1369319 | 17833 (1.3%) |
| mean_reversion | 3937455 | 2087555 | 1849900 (47.0%) |
| squeeze | 1017339 | 481258 | 536081 (52.7%) |
Brak przewagi raportujemy tak samo jak przewagę; karty A/B tylko dla rodziny, która przejdzie część ekonomiczną G20c na zamrożonym okresie (jedna próba). Lata i reżimy zmienności z pokryciem warunkowym: wersja JSON (`--json`) i plik w `--out-dir`.
obraz: sha-8a7440cb9af74523dc83ef0c9e5ee3abbec6c7bc
# Mózg AI M3: badanie rodzin, walk-forward przed zamrożeniem, skaner na świecach 1 h (M60)
Kod f6831ab1d1ca; zamrożony okres 2026-06-22 – 2026-12-21. Wynik w R po kosztach w oknie dowodu; „z ML” = zgodność ≥ 14/20 i mediana > 0. Holm krokowy na 12 podzbiorach przebiegu (α rodzinne 0,005, M53), dolne granice z poprawką Cornisha-Fishera.
| Para | Rodzina | Epizody | Pokrycie 80% | Podzbiór | n | Średnia R | Odch. | p | Poziom | Odrzucona | Dolna granica |
| ---- | ------- | ------- | ------------ | -------- | - | --------- | ----- | - | ------ | --------- | ------------- |
| **wszystkie (20), badanie łączne** | breakout | 11995 | 0.7985 | bez ML | 2635 | -0.0371 | 0.0434 | 0.8031 | 0.0004 | nie | -0.1862 |
| **wszystkie (20), badanie łączne** | breakout | 11995 | 0.7985 | z ML | 373 | 0.0433 | 0.0446 | 1.0000 | 0.0004 | nie | — |
| **wszystkie (20), badanie łączne** | breakout | 11995 | 0.7985 | z ML − bez ML | 373 | 0.0805 | 0.0675 | 0.1148 | 0.0004 | nie | -0.1305 |
| **wszystkie (20), badanie łączne** | mean_reversion | 26935 | 0.8028 | bez ML | 5407 | -0.1142 | 0.0450 | 0.9935 | 0.0004 | nie | -0.2600 |
| **wszystkie (20), badanie łączne** | mean_reversion | 26935 | 0.8028 | z ML | 21 | 0.2828 | 0.3149 | 1.0000 | 0.0004 | nie | — |
| **wszystkie (20), badanie łączne** | mean_reversion | 26935 | 0.8028 | z ML − bez ML | 21 | 0.3971 | 0.1779 | 1.0000 | 0.0004 | nie | — |
| **wszystkie (20), badanie łączne** | squeeze | 6208 | 0.8006 | bez ML | 1339 | -0.0767 | 0.0824 | 0.8250 | 0.0004 | nie | -0.3315 |
| **wszystkie (20), badanie łączne** | squeeze | 6208 | 0.8006 | z ML | 17 | 0.2259 | 0.3830 | 1.0000 | 0.0004 | nie | — |
| **wszystkie (20), badanie łączne** | squeeze | 6208 | 0.8006 | z ML − bez ML | 17 | 0.3026 | 0.3469 | 1.0000 | 0.0004 | nie | — |
| **wszystkie (20), badanie łączne** | carry | 1833 | 0.7923 | bez ML | 130 | -0.0273 | 0.0594 | 1.0000 | 0.0004 | nie | — |
| **wszystkie (20), badanie łączne** | carry | 1833 | 0.7923 | z ML | 50 | -0.1235 | 0.1037 | 1.0000 | 0.0004 | nie | — |
| **wszystkie (20), badanie łączne** | carry | 1833 | 0.7923 | z ML − bez ML | 50 | -0.0961 | 0.0830 | 1.0000 | 0.0004 | nie | — |
Próg kosztu (M57: koszt wejścia i wyjścia ≤ 0,25 R), kandydaci wszystkich par:
| Rodzina | Przed progiem | Po progu | Odrzucone |
| ------- | ------------- | -------- | --------- |
| breakout | 45580 | 45579 | 1 (0.0%) |
| carry | 23125 | 23125 | 0 (0.0%) |
| mean_reversion | 61105 | 59658 | 1447 (2.4%) |
| squeeze | 15934 | 15641 | 293 (1.8%) |
Brak przewagi raportujemy tak samo jak przewagę; karty A/B tylko dla rodziny, która przejdzie część ekonomiczną G20c na zamrożonym okresie (jedna próba). Lata i reżimy zmienności z pokryciem warunkowym: wersja JSON (`--json`) i plik w `--out-dir`.
obraz: sha-8a7440cb9af74523dc83ef0c9e5ee3abbec6c7bc
# Mózg AI M3: badanie rodzin, walk-forward przed zamrożeniem
Kod f6831ab1d1ca; zamrożony okres 2026-06-22 – 2026-12-21. Wynik w R po kosztach w oknie dowodu; „z ML” = zgodność ≥ 14/20 i mediana > 0. Holm krokowy na 10 podzbiorach przebiegu (α rodzinne 0,005, M53), dolne granice z poprawką Cornisha-Fishera.
| Para | Rodzina | Epizody | Pokrycie 80% | Podzbiór | n | Średnia R | Odch. | p | Poziom | Odrzucona | Dolna granica |
| ---- | ------- | ------- | ------------ | -------- | - | --------- | ----- | - | ------ | --------- | ------------- |
| **wszystkie (20), badanie łączne** | breakout | 91379 | 0.8003 | bez ML | 22428 | -0.0739 | 0.0152 | 1.0000 | 0.0005 | nie | -0.1235 |
| **wszystkie (20), badanie łączne** | breakout | 91379 | 0.8003 | z ML | 220 | -0.0708 | 0.0439 | 1.0000 | 0.0005 | nie | — |
| **wszystkie (20), badanie łączne** | breakout | 91379 | 0.8003 | z ML − bez ML | 220 | 0.0031 | 0.0568 | 0.4904 | 0.0005 | nie | -0.1668 |
| **wszystkie (20), badanie łączne** | mean_reversion | 182589 | 0.8001 | bez ML | 37690 | -0.2100 | 0.0150 | 1.0000 | 0.0005 | nie | -0.2580 |
| **wszystkie (20), badanie łączne** | mean_reversion | 182589 | 0.8001 | z ML | 155 | 0.4502 | 0.1456 | 1.0000 | 0.0005 | nie | — |
| **wszystkie (20), badanie łączne** | mean_reversion | 182589 | 0.8001 | z ML − bez ML | 155 | 0.6602 | 0.2619 | 1.0000 | 0.0005 | nie | — |
| **wszystkie (20), badanie łączne** | squeeze | 44492 | 0.8005 | bez ML | 9198 | -0.2122 | 0.0300 | 1.0000 | 0.0005 | nie | -0.3078 |
| **wszystkie (20), badanie łączne** | carry | 8118 | 0.8136 | bez ML | 295 | -0.0778 | 0.0460 | 0.9540 | 0.0005 | nie | -0.2272 |
| **wszystkie (20), badanie łączne** | carry | 8118 | 0.8136 | z ML | 64 | -0.1409 | 0.1027 | 1.0000 | 0.0005 | nie | — |
| **wszystkie (20), badanie łączne** | carry | 8118 | 0.8136 | z ML − bez ML | 64 | -0.0631 | 0.0830 | 1.0000 | 0.0005 | nie | — |
Próg kosztu (M57: koszt wejścia i wyjścia ≤ 0,25 R), kandydaci wszystkich par:
| Rodzina | Przed progiem | Po progu | Odrzucone |
| ------- | ------------- | -------- | --------- |
| breakout | 1043400 | 1015521 | 27879 (2.7%) |
| carry | 2805360 | 2753625 | 51735 (1.8%) |
| mean_reversion | 3317866 | 1660850 | 1657016 (49.9%) |
| squeeze | 859043 | 371276 | 487767 (56.8%) |
Brak przewagi raportujemy tak samo jak przewagę; karty A/B tylko dla rodziny, która przejdzie część ekonomiczną G20c na zamrożonym okresie (jedna próba). Lata i reżimy zmienności z pokryciem warunkowym: wersja JSON (`--json`) i plik w `--out-dir`.
obraz: sha-a6e94b799d0da16ee90c14885d459dc591b03862
# Mózg AI M3: badanie rodzin, walk-forward przed zamrożeniem, skaner na świecach 1 h (M60)
Kod f6831ab1d1ca; zamrożony okres 2026-06-22 – 2026-12-21. Wynik w R po kosztach w oknie dowodu; „z ML” = zgodność ≥ 14/20 i mediana > 0. Holm krokowy na 12 podzbiorach przebiegu (α rodzinne 0,005, M53), dolne granice z poprawką Cornisha-Fishera.
| Para | Rodzina | Epizody | Pokrycie 80% | Podzbiór | n | Średnia R | Odch. | p | Poziom | Odrzucona | Dolna granica |
| ---- | ------- | ------- | ------------ | -------- | - | --------- | ----- | - | ------ | --------- | ------------- |
| **wszystkie (20), badanie łączne** | breakout | 10077 | 0.8002 | bez ML | 2553 | -0.0394 | 0.0457 | 0.8053 | 0.0004 | nie | -0.1940 |
| **wszystkie (20), badanie łączne** | breakout | 10077 | 0.8002 | z ML | 287 | 0.1140 | 0.0628 | 1.0000 | 0.0004 | nie | — |
| **wszystkie (20), badanie łączne** | breakout | 10077 | 0.8002 | z ML − bez ML | 287 | 0.1534 | 0.0825 | 0.0291 | 0.0004 | nie | -0.1108 |
| **wszystkie (20), badanie łączne** | mean_reversion | 22277 | 0.8023 | bez ML | 5206 | -0.1128 | 0.0471 | 0.9894 | 0.0004 | nie | -0.2598 |
| **wszystkie (20), badanie łączne** | mean_reversion | 22277 | 0.8023 | z ML | 4 | 0.4902 | 0.9339 | 1.0000 | 0.0004 | nie | — |
| **wszystkie (20), badanie łączne** | mean_reversion | 22277 | 0.8023 | z ML − bez ML | 4 | 0.6030 | 0.2950 | 1.0000 | 0.0004 | nie | — |
| **wszystkie (20), badanie łączne** | squeeze | 5274 | 0.8073 | bez ML | 1266 | -0.0953 | 0.0817 | 0.8774 | 0.0004 | nie | -0.3578 |
| **wszystkie (20), badanie łączne** | squeeze | 5274 | 0.8073 | z ML | 36 | 0.6858 | 0.2696 | 1.0000 | 0.0004 | nie | — |
| **wszystkie (20), badanie łączne** | squeeze | 5274 | 0.8073 | z ML − bez ML | 36 | 0.7811 | 0.2105 | 1.0000 | 0.0004 | nie | — |
| **wszystkie (20), badanie łączne** | carry | 2912 | 0.8298 | bez ML | 141 | 0.0435 | 0.0676 | 1.0000 | 0.0004 | nie | — |
| **wszystkie (20), badanie łączne** | carry | 2912 | 0.8298 | z ML | 37 | 0.1297 | 0.1165 | 1.0000 | 0.0004 | nie | — |
| **wszystkie (20), badanie łączne** | carry | 2912 | 0.8298 | z ML − bez ML | 37 | 0.0861 | 0.1037 | 1.0000 | 0.0004 | nie | — |
Próg kosztu (M57: koszt wejścia i wyjścia ≤ 0,25 R), kandydaci wszystkich par:
| Rodzina | Przed progiem | Po progu | Odrzucone |
| ------- | ------------- | -------- | --------- |
| breakout | 38483 | 38482 | 1 (0.0%) |
| carry | 46675 | 46675 | 0 (0.0%) |
| mean_reversion | 51003 | 49650 | 1353 (2.7%) |
| squeeze | 13527 | 13247 | 280 (2.1%) |
Brak przewagi raportujemy tak samo jak przewagę; karty A/B tylko dla rodziny, która przejdzie część ekonomiczną G20c na zamrożonym okresie (jedna próba). Lata i reżimy zmienności z pokryciem warunkowym: wersja JSON (`--json`) i plik w `--out-dir`.
```

## Surowy raport z przebiegu z wejściem z limitem

```text
obraz: sha-a6e94b799d0da16ee90c14885d459dc591b03862
# Mózg AI M3: badanie rodzin, walk-forward przed zamrożeniem, wejście zleceniem z limitem (M61)
Kod f6831ab1d1ca; zamrożony okres 2026-06-22 – 2026-12-21. Wynik w R po kosztach w oknie dowodu; „z ML” = zgodność ≥ 14/20 i mediana > 0. Holm krokowy na 8 podzbiorach przebiegu (α rodzinne 0,005, M53), dolne granice z poprawką Cornisha-Fishera.
| Para | Rodzina | Epizody | Pokrycie 80% | Podzbiór | n | Średnia R | Odch. | p | Poziom | Odrzucona | Dolna granica |
| ---- | ------- | ------- | ------------ | -------- | - | --------- | ----- | - | ------ | --------- | ------------- |
| **wszystkie (20), badanie łączne** | breakout | 106071 | 0.8002 | bez ML | 22977 | -0.0826 | 0.0143 | 1.0000 | 0.0006 | nie | -0.1277 |
| **wszystkie (20), badanie łączne** | breakout | 106071 | 0.8002 | z ML | 197 | 0.0495 | 0.0485 | 1.0000 | 0.0006 | nie | — |
| **wszystkie (20), badanie łączne** | breakout | 106071 | 0.8002 | z ML − bez ML | 197 | 0.1321 | 0.0756 | 1.0000 | 0.0006 | nie | — |
| **wszystkie (20), badanie łączne** | mean_reversion | 318372 | 0.8001 | bez ML | 62358 | -0.2707 | 0.0130 | 1.0000 | 0.0006 | nie | -0.3140 |
| **wszystkie (20), badanie łączne** | squeeze | 78511 | 0.7997 | bez ML | 16184 | -0.2867 | 0.0234 | 1.0000 | 0.0006 | nie | -0.3628 |
| **wszystkie (20), badanie łączne** | carry | 3736 | 0.8327 | bez ML | 269 | -0.1016 | 0.0433 | 0.9910 | 0.0006 | nie | -0.2428 |
| **wszystkie (20), badanie łączne** | carry | 3736 | 0.8327 | z ML | 73 | -0.0412 | 0.0767 | 1.0000 | 0.0006 | nie | — |
| **wszystkie (20), badanie łączne** | carry | 3736 | 0.8327 | z ML − bez ML | 73 | 0.0604 | 0.0582 | 1.0000 | 0.0006 | nie | — |
Próg kosztu (M57: koszt wejścia i wyjścia ≤ 0,25 R), kandydaci wszystkich par:
| Rodzina | Przed progiem | Po progu | Odrzucone |
| ------- | ------------- | -------- | --------- |
| breakout | 1208760 | 1202919 | 5841 (0.5%) |
| carry | 1387152 | 1383447 | 3705 (0.3%) |
| mean_reversion | 3937455 | 3057220 | 880235 (22.4%) |
| squeeze | 1017339 | 784858 | 232481 (22.9%) |
Brak przewagi raportujemy tak samo jak przewagę; karty A/B tylko dla rodziny, która przejdzie część ekonomiczną G20c na zamrożonym okresie (jedna próba). Lata i reżimy zmienności z pokryciem warunkowym: wersja JSON (`--json`) i plik w `--out-dir`.
obraz: sha-a6e94b799d0da16ee90c14885d459dc591b03862
# Mózg AI M3: badanie rodzin, walk-forward przed zamrożeniem, skaner na świecach 1 h (M60), wejście zleceniem z limitem (M61)
Kod f6831ab1d1ca; zamrożony okres 2026-06-22 – 2026-12-21. Wynik w R po kosztach w oknie dowodu; „z ML” = zgodność ≥ 14/20 i mediana > 0. Holm krokowy na 12 podzbiorach przebiegu (α rodzinne 0,005, M53), dolne granice z poprawką Cornisha-Fishera.
| Para | Rodzina | Epizody | Pokrycie 80% | Podzbiór | n | Średnia R | Odch. | p | Poziom | Odrzucona | Dolna granica |
| ---- | ------- | ------- | ------------ | -------- | - | --------- | ----- | - | ------ | --------- | ------------- |
| **wszystkie (20), badanie łączne** | breakout | 11653 | 0.7981 | bez ML | 2556 | -0.0308 | 0.0411 | 0.7707 | 0.0004 | nie | -0.1760 |
| **wszystkie (20), badanie łączne** | breakout | 11653 | 0.7981 | z ML | 360 | 0.0232 | 0.0499 | 1.0000 | 0.0004 | nie | — |
| **wszystkie (20), badanie łączne** | breakout | 11653 | 0.7981 | z ML − bez ML | 360 | 0.0540 | 0.0708 | 0.2213 | 0.0004 | nie | -0.1933 |
| **wszystkie (20), badanie łączne** | mean_reversion | 26172 | 0.8022 | bez ML | 5242 | -0.1357 | 0.0406 | 0.9995 | 0.0004 | nie | -0.2701 |
| **wszystkie (20), badanie łączne** | mean_reversion | 26172 | 0.8022 | z ML | 12 | 0.7141 | 0.3539 | 1.0000 | 0.0004 | nie | — |
| **wszystkie (20), badanie łączne** | mean_reversion | 26172 | 0.8022 | z ML − bez ML | 12 | 0.8498 | 0.2317 | 1.0000 | 0.0004 | nie | — |
| **wszystkie (20), badanie łączne** | squeeze | 5999 | 0.8026 | bez ML | 1312 | -0.0760 | 0.0742 | 0.8468 | 0.0004 | nie | -0.3009 |
| **wszystkie (20), badanie łączne** | squeeze | 5999 | 0.8026 | z ML | 10 | 0.4811 | 0.5535 | 1.0000 | 0.0004 | nie | — |
| **wszystkie (20), badanie łączne** | squeeze | 5999 | 0.8026 | z ML − bez ML | 10 | 0.5571 | 0.6246 | 1.0000 | 0.0004 | nie | — |
| **wszystkie (20), badanie łączne** | carry | 1827 | 0.8154 | bez ML | 130 | -0.0445 | 0.0562 | 1.0000 | 0.0004 | nie | — |
| **wszystkie (20), badanie łączne** | carry | 1827 | 0.8154 | z ML | 51 | -0.0805 | 0.1052 | 1.0000 | 0.0004 | nie | — |
| **wszystkie (20), badanie łączne** | carry | 1827 | 0.8154 | z ML − bez ML | 51 | -0.0359 | 0.0789 | 1.0000 | 0.0004 | nie | — |
Próg kosztu (M57: koszt wejścia i wyjścia ≤ 0,25 R), kandydaci wszystkich par:
| Rodzina | Przed progiem | Po progu | Odrzucone |
| ------- | ------------- | -------- | --------- |
| breakout | 45580 | 45580 | 0 (0.0%) |
| carry | 23125 | 23125 | 0 (0.0%) |
| mean_reversion | 61105 | 60839 | 266 (0.4%) |
| squeeze | 15934 | 15880 | 54 (0.3%) |
Brak przewagi raportujemy tak samo jak przewagę; karty A/B tylko dla rodziny, która przejdzie część ekonomiczną G20c na zamrożonym okresie (jedna próba). Lata i reżimy zmienności z pokryciem warunkowym: wersja JSON (`--json`) i plik w `--out-dir`.
obraz: sha-e4a400b181a7baceac6206e8640bb71477fc75ab
# Mózg AI M3: badanie rodzin, walk-forward przed zamrożeniem, wejście zleceniem z limitem (M61)
Kod f6831ab1d1ca; zamrożony okres 2026-06-22 – 2026-12-21. Wynik w R po kosztach w oknie dowodu; „z ML” = zgodność ≥ 14/20 i mediana > 0. Holm krokowy na 8 podzbiorach przebiegu (α rodzinne 0,005, M53), dolne granice z poprawką Cornisha-Fishera.
| Para | Rodzina | Epizody | Pokrycie 80% | Podzbiór | n | Średnia R | Odch. | p | Poziom | Odrzucona | Dolna granica |
| ---- | ------- | ------- | ------------ | -------- | - | --------- | ----- | - | ------ | --------- | ------------- |
| **wszystkie (20), badanie łączne** | breakout | 90067 | 0.8005 | bez ML | 22213 | -0.0802 | 0.0154 | 1.0000 | 0.0006 | nie | -0.1275 |
| **wszystkie (20), badanie łączne** | breakout | 90067 | 0.8005 | z ML | 181 | 0.0019 | 0.0463 | 1.0000 | 0.0006 | nie | — |
| **wszystkie (20), badanie łączne** | breakout | 90067 | 0.8005 | z ML − bez ML | 181 | 0.0821 | 0.0452 | 1.0000 | 0.0006 | nie | — |
| **wszystkie (20), badanie łączne** | mean_reversion | 260293 | 0.8 | bez ML | 59605 | -0.2685 | 0.0117 | 1.0000 | 0.0006 | nie | -0.3072 |
| **wszystkie (20), badanie łączne** | squeeze | 64819 | 0.7998 | bez ML | 15371 | -0.2834 | 0.0249 | 1.0000 | 0.0006 | nie | -0.3617 |
| **wszystkie (20), badanie łączne** | carry | 8006 | 0.8027 | bez ML | 299 | -0.0764 | 0.0449 | 0.9550 | 0.0006 | nie | -0.2199 |
| **wszystkie (20), badanie łączne** | carry | 8006 | 0.8027 | z ML | 56 | -0.0771 | 0.0903 | 1.0000 | 0.0006 | nie | — |
| **wszystkie (20), badanie łączne** | carry | 8006 | 0.8027 | z ML − bez ML | 56 | -0.0007 | 0.0671 | 1.0000 | 0.0006 | nie | — |
Próg kosztu (M57: koszt wejścia i wyjścia ≤ 0,25 R), kandydaci wszystkich par:
| Rodzina | Przed progiem | Po progu | Odrzucone |
| ------- | ------------- | -------- | --------- |
| breakout | 1043400 | 1037307 | 6093 (0.6%) |
| carry | 2805360 | 2792694 | 12666 (0.5%) |
| mean_reversion | 3317866 | 2518554 | 799312 (24.1%) |
| squeeze | 859043 | 644346 | 214697 (25.0%) |
Brak przewagi raportujemy tak samo jak przewagę; karty A/B tylko dla rodziny, która przejdzie część ekonomiczną G20c na zamrożonym okresie (jedna próba). Lata i reżimy zmienności z pokryciem warunkowym: wersja JSON (`--json`) i plik w `--out-dir`.
obraz: sha-e4a400b181a7baceac6206e8640bb71477fc75ab
# Mózg AI M3: badanie rodzin, walk-forward przed zamrożeniem, skaner na świecach 1 h (M60), wejście zleceniem z limitem (M61)
Kod f6831ab1d1ca; zamrożony okres 2026-06-22 – 2026-12-21. Wynik w R po kosztach w oknie dowodu; „z ML” = zgodność ≥ 14/20 i mediana > 0. Holm krokowy na 12 podzbiorach przebiegu (α rodzinne 0,005, M53), dolne granice z poprawką Cornisha-Fishera.
| Para | Rodzina | Epizody | Pokrycie 80% | Podzbiór | n | Średnia R | Odch. | p | Poziom | Odrzucona | Dolna granica |
| ---- | ------- | ------- | ------------ | -------- | - | --------- | ----- | - | ------ | --------- | ------------- |
| **wszystkie (20), badanie łączne** | breakout | 9784 | 0.801 | bez ML | 2477 | -0.0279 | 0.0457 | 0.7297 | 0.0004 | nie | -0.1789 |
| **wszystkie (20), badanie łączne** | breakout | 9784 | 0.801 | z ML | 285 | 0.0754 | 0.0658 | 1.0000 | 0.0004 | nie | — |
| **wszystkie (20), badanie łączne** | breakout | 9784 | 0.801 | z ML − bez ML | 285 | 0.1032 | 0.0777 | 0.0918 | 0.0004 | nie | -0.1551 |
| **wszystkie (20), badanie łączne** | mean_reversion | 21837 | 0.8017 | bez ML | 5077 | -0.1303 | 0.0408 | 0.9986 | 0.0004 | nie | -0.2556 |
| **wszystkie (20), badanie łączne** | mean_reversion | 21837 | 0.8017 | z ML | 2 | 0.5217 | 0.6752 | 1.0000 | 0.0004 | nie | — |
| **wszystkie (20), badanie łączne** | mean_reversion | 21837 | 0.8017 | z ML − bez ML | 2 | 0.6520 | 0.5191 | 1.0000 | 0.0004 | nie | — |
| **wszystkie (20), badanie łączne** | squeeze | 5097 | 0.8096 | bez ML | 1245 | -0.0727 | 0.0801 | 0.8185 | 0.0004 | nie | -0.3307 |
| **wszystkie (20), badanie łączne** | squeeze | 5097 | 0.8096 | z ML | 24 | 1.0819 | 0.3347 | 1.0000 | 0.0004 | nie | — |
| **wszystkie (20), badanie łączne** | squeeze | 5097 | 0.8096 | z ML − bez ML | 24 | 1.1546 | 0.2980 | 1.0000 | 0.0004 | nie | — |
| **wszystkie (20), badanie łączne** | carry | 2898 | 0.8227 | bez ML | 141 | 0.0285 | 0.0661 | 1.0000 | 0.0004 | nie | — |
| **wszystkie (20), badanie łączne** | carry | 2898 | 0.8227 | z ML | 37 | 0.0727 | 0.1133 | 1.0000 | 0.0004 | nie | — |
| **wszystkie (20), badanie łączne** | carry | 2898 | 0.8227 | z ML − bez ML | 37 | 0.0442 | 0.0700 | 1.0000 | 0.0004 | nie | — |
Próg kosztu (M57: koszt wejścia i wyjścia ≤ 0,25 R), kandydaci wszystkich par:
| Rodzina | Przed progiem | Po progu | Odrzucone |
| ------- | ------------- | -------- | --------- |
| breakout | 38483 | 38483 | 0 (0.0%) |
| carry | 46675 | 46675 | 0 (0.0%) |
| mean_reversion | 51003 | 50737 | 266 (0.5%) |
| squeeze | 13527 | 13468 | 59 (0.4%) |
Brak przewagi raportujemy tak samo jak przewagę; karty A/B tylko dla rodziny, która przejdzie część ekonomiczną G20c na zamrożonym okresie (jedna próba). Lata i reżimy zmienności z pokryciem warunkowym: wersja JSON (`--json`) i plik w `--out-dir`.
```
