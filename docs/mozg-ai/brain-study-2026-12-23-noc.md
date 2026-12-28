# Mózg AI M3: „z ML” z ważnymi p i zależność w czasie (brain-study, 23.12.2026, noc)

Przebieg `brain-study.yml` 51445754376 na `main` (job 158974342821, 21:47–23:12 UTC; obraz
`sha-07718d91` dla OKX 1 min i OKX 1 h, `sha-de568c60` dla Bybit 1 min i Bybit 1 h, bo w trakcie
wdrożono następny PR; kod Mózgu w obu taki sam, hash `f36a9a2bf35b`). Pierwszy przebieg po M62
(statystyka „z ML” z bloków w czasie kalendarza) i z pomiarem zależności w czasie z okna
treningu (M63, `variance_ratio`). Walk-forward przed zamrożonym okresem (2026-06-22 –
2026-12-21 nietknięty, M55), Holm krokowy na 10–12 podzbiorach przebiegu, α rodzinne 0,005
(M53). Poprzedni przebieg: `brain-study-2026-12-23.md`.

## Wynik (uczciwie: przewagi nadal brak)

„Bez ML” bez zmian względem przebiegu z południa (ten sam kod skanera i etykiet): breakout
−0,08 R (1 min) i −0,04 R (1 h), powrót do średniej i ściśnięcie −0,21 R (1 min) i −0,08 do
−0,11 R (1 h), carry od −0,10 do +0,04 R przy n = 130–295. Żaden z 44 podzbiorów nie przeszedł
Holma.

„Z ML” po poprawce M62 (wartość p jest teraz liczona; „—” = za mało danych: n < 200 albo
wybrane w mniej niż 20 okresach 21 dni):

| Rodzina, świece       | n „z ML” | Średnia „z ML”    | p     | Różnica „z ML − bez ML” | p różnicy |
| --------------------- | -------- | ----------------- | ----- | ----------------------- | --------- |
| breakout, OKX 1 min   | 256      | +0,002            | 0,49  | +0,082                  | 0,11      |
| breakout, Bybit 1 min | 220      | −0,071            | 0,89  | +0,003                  | 0,49      |
| breakout, OKX 1 h     | 373      | +0,043            | 0,28  | +0,081                  | 0,11      |
| breakout, Bybit 1 h   | 287      | +0,114            | 0,097 | +0,153                  | 0,029     |
| pozostałe rodziny     | 4–155    | od −0,17 do +0,69 | —     | —                       | —         |

- **Poprawka M62 działa:** breakout dostaje prawdziwe p zamiast stałego 1. Przewagi i tak nie
  ma; najlepsze p = 0,029 (różnica, breakout Bybit 1 h) przy poziomie Holma 0,0004.
- **Breakout 1 h z ML zostaje jedyną wskazówką** (obie giełdy dodatnie, OKX +0,043, Bybit
  +0,114), ale na świecach 1 min Bybit filtr nic nie daje (+0,003), więc to nie jest spójny
  sygnał.

## Zależność w czasie (M63): pierwszy pomiar na prawdziwych danych

Współczynnik wariancji średniej VR z okna treningu: wariancja sum okresów względem wariancji
przy niezależnych epizodach (1 = brak zależności).

| Rodzina        | 1 min OKX: 21 / 63 dni | 1 min Bybit | 1 h OKX     | 1 h Bybit   |
| -------------- | ---------------------- | ----------- | ----------- | ----------- |
| breakout       | 4,13 / 7,05            | 4,42 / 7,12 | 4,72 / 2,79 | 4,49 / 2,98 |
| squeeze        | 3,97 / 5,96            | 3,60 / 6,68 | 4,10 / 5,32 | 3,94 / 5,36 |
| carry          | 2,92 / 2,72            | 3,46 / 1,63 | 2,62 / 2,18 | 3,04 / 1,03 |
| mean_reversion | 1,10 / 1,32            | 1,67 / 1,54 | 3,01 / 2,83 | 4,97 / 4,81 |

- **Wyniki są silnie zależne w czasie.** Przy VR = 7 odchylenie średniej jest √7 ≈ 2,6 razy
  większe niż przy niezależnych transakcjach. Bootstrap z blokami 21 dni chwyta tylko część
  tej zależności: VR rośnie dalej między 21 a 63 dniami (breakout i ściśnięcie na minutach
  z ok. 4 do 6–7).
- **Model z symulacji M63 pasuje do danych.** W modelu dryfu reżimu o czasie korelacji 21 dni
  wzrost VR(63) / VR(21) części reżimowej wynosi 1,86; w danych breakout 1 min (7,05 − 1) /
  (4,13 − 1) = 1,93.

## Co to znaczy dla dowodu (symulacje M63)

Symulacje na prawdziwych długościach okien (trening ok. 1420 dni, dowód walk-forward ok. 473 dni
przy α = 0,005; trening ok. 1775 dni, zamrożony okres 182 dni przy α = 0,05; 2000 przebiegów
szumu bez przewagi, dryf reżimu w = 0,02–0,05 udziału wariancji, czas korelacji 21 dni,
5 albo 48 epizodów dziennie):

| Estymator                                        | Walk-forward, α = 0,005 | Zamrożony, α = 0,05 |
| ------------------------------------------------ | ----------------------- | ------------------- |
| bootstrap blokami 21 dni (dotychczas, zasada 12) | 4,5–7,0%                | 18,8–24,2%          |
| zależność z treningu, rozkład normalny           | 3,4–3,7%                | 5,7–6,2%            |
| zależność z treningu, rozkład t (M63)            | 1,9–2,2%                | 4,7–5,3%            |
| max(bootstrap 21 dni, zależność z treningu, t)   | 0,75–1,1%               | 4,3–4,9%            |

Fałszywe „tak” przy braku przewagi. Bez dryfu (w = 0) wszystkie warianty z zależnością
z treningu są poniżej poziomu (0,1–0,25% i 2,0–2,7%).

- **Dotychczasowy dowód walk-forward był za łagodny:** przy dryfie reżimu 9–14 razy więcej
  fałszywych odkryć niż α. Żaden podzbiór dotąd nie przeszedł, więc żaden wynik nie jest
  fałszywy, ale pierwszy kandydat byłby oceniany zbyt łagodnie.
- **Zamrożony okres samodzielnie nie udźwignie silnego dowodu.** Wariant M63 przy α = 0,005
  (M53, 1000 przebiegów): fałszywe 0,5–0,8%, moc przy przewadze +0,2 R 14–17%, +0,3 R 12–35%,
  +0,5 R 73–78% (przy α = 0,05: +0,2 R 25–47%). Wynik „nie” w tej próbie nie znaczy, że
  przewagi nie ma; „tak” wymaga przewagi rzędu +0,5 R albo próby dłuższej niż 182 dni.

Te warianty przyjmowały model z czasem korelacji 21 dni. Niezależny recenzent sprawdził
dłuższą pamięć (AR(1) 60 dni, reżimy przełączane średnio co 90 i 180 dni, mieszanka 21 + 180
dni) i wybór ML zależny od reżimu: pierwsza wersja M63 (bloki 63–126 dni) dawała tam do 5,7%
w walk-forward i do 11,4% (bez ML) albo 12,5% (z ML) w zamrożonym. Wersja po recenzji (jądro
kowariancji par dni do 182 dni z treningu i kalibracji, jądra reżimów dla „z ML”, jackknife,
warunki rozłożenia i najgorszego roku), 600 przebiegów na scenariusz:

| Scenariusz (fałszywe „tak”)                 | Walk-forward, α = 0,005 | Zamrożony, α = 0,05 |
| ------------------------------------------- | ----------------------- | ------------------- |
| AR(1) 21 dni, w = 0,02 / 0,05               | 0,33% / 0,33%           | 4,8% / 3,7%         |
| AR(1) 60 dni                                | 0,67%                   | 4,0%                |
| mieszanka 21 + 180 dni                      | 1,0%                    | 4,3%                |
| reżimy co 90 / 180 dni                      | 0,17% / 1,83%           | 4,7% / 5,2%         |
| wyniki skośne, inna gęstość treningu        | 1,0% / 0,17%            | 4,2% / 4,7%         |
| wybór ML zależny od reżimu: „z ML”, różnica | 0–0,33%, 0%             | 0–3,0%, 0–0,5%      |

Zostaje nadwyżka przy reżimach trwających 60–180 dni: 2–3,6 × α w pojedynczym teście
walk-forward i do 1,9 × α w próbie zamrożonej przy α = 0,005 (warunek najgorszego roku nie był
w symulacji liczony). Łączne ryzyko fałszywej karty, z tym samym reżimem w obu próbach (testy są
zależne, więc nie iloczyn), w modelach recenzenta ≤ 0,3%; próba zamrożona G20c sprawdza różnicę
„z ML − bez ML”, mało wrażliwą na poziom reżimu.

Decyzja i jej recenzja: wiersz M63 w roadmapie, `docs/recenzje/M63-zaleznosc-w-czasie.md`.

## Surowe wyniki

Raporty z logu joba 158974342821 (artefakt `brain-study`, pobranie zablokowane przez proxy
sesji, treść z logu): tabele podzbiorów, progu kosztu i zależności dla czterech przebiegów są
przepisane w tabelach wyżej; pełny log w przebiegu 51445754376 na GitHubie.
