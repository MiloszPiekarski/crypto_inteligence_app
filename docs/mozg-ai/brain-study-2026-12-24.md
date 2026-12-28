# Mózg AI M3: kontekst reżimu w cechach zespołu (fc-1, M64), brain-study 24.12.2026

Przebieg [`brain-study.yml` 51670883191](https://github.com/MiloszPiekarski/crypto_inteligence_app/actions/runs/51670883191)
na `main`, okno 21:34–23:05 UTC. Wszystkie cztery części liczył obraz `sha-f8791f7e`
(#516), hash kodu Mózgu `2ff1eebb2ca6`. Wdrożenie #452 w trakcie przebiegu nie zmieniło obrazu
żadnej części. To pierwszy przebieg z zestawem cech `fm-1+fc-1` (M64: 9 cech kontekstu reżimu
znanych w chwili decyzji) i z pełnym estymatorem M63 (dolna granica odchylenia z jądra
z treningu, rozkład t, warunek najgorszego roku). Pozostałe ustawienia bez zmian: walk-forward
przed zamrożonym okresem 2026-06-22 – 2026-12-21, który pozostał nietknięty (M55); Holm krokowy
na 10–12 podzbiorach przebiegu; α rodzinne 0,005 (M53). Poprzedni przebieg, jeszcze z samym
`fm-1`: `brain-study-2026-12-23-noc.md`.

## Wynik: przewagi nadal brak, a hipoteza M64 się nie potwierdziła

Żaden z 44 podzbiorów nie przeszedł Holma. Najlepsze p wynosi 0,079 (różnica „z ML − bez ML”,
breakout OKX 1 h) przy poziomie Holma 0,0004.

Kontrola spójności: wartości „bez ML” są takie same jak w przebiegu z 23.12, bo skaner, etykiety
i koszty się nie zmieniły. Breakout wynosi −0,080 R (OKX 1 min) i −0,074 R (Bybit 1 min),
powrót do średniej −0,21 R na minutach. VR 21/63/126 dni też jest identyczne. Zmieniła się więc
tylko część z ML, czyli dokładnie to, co miało zmienić M64.

„Z ML”: przed M64 (`fm-1`, przebieg 51445754376) i po M64 (`fm-1+fc-1`). Znak „—” oznacza, że
podzbiór nie spełnił warunku wnioskowania, więc p = 1: n < 200, wybrane w mniej niż
20 okresach 21 dni albo ujemny rok z ≥ 30 epizodami (zasada 12, M63).

| Breakout, świece | n przed → po | Średnia „z ML” przed → po | p po | Różnica przed → po | p różnicy po |
| ---------------- | ------------ | ------------------------- | ---- | ------------------ | ------------ |
| OKX 1 min        | 256 → 177    | +0,002 → −0,110           | —    | +0,082 → −0,031    | —            |
| Bybit 1 min      | 220 → 167    | −0,071 → −0,165           | —    | +0,003 → −0,092    | —            |
| OKX 1 h          | 373 → 363    | +0,043 → +0,115           | 0,17 | +0,081 → +0,153    | 0,079        |
| Bybit 1 h        | 287 → 263    | +0,114 → +0,072           | —    | +0,153 → +0,111    | 0,17         |

Pozostałe rodziny „z ML” (n od 1 do 182, czyli za mało na wnioskowanie):

- powrót do średniej, Bybit 1 min: n = 182, +0,34 R, różnica +0,55 R. Brakuje 18 epizodów do
  progu 200. Na OKX 1 min ta sama rodzina daje −0,11 R przy n = 171, a na świecach 1 h n = 1–4.
- carry, Bybit 1 h: „bez ML” +0,044 R przy n = 141, „z ML” +0,076 R przy n = 63.
- ściśnięcie „z ML” na świecach 1 h: n = 12 i 25, wynik w obie strony.

Wnioski:

- **Kontekst reżimu nie dał zespołowi przewagi.** Na świecach 1 min filtr ML jest teraz gorszy
  niż bez kontekstu: obie giełdy mają ujemną różnicę, a liczba wybranych spadła poniżej 200.
  Na świecach 1 h OKX się poprawiło (różnica +0,153, p = 0,079), a Bybit pogorszył (+0,111,
  p = 0,17). Kierunek zmian między giełdami i świecami jest niespójny, więc wygląda to na szum
  wyboru, a nie na warunkową przewagę.
- **Breakout 1 h z ML zostaje jedyną wskazówką.** Różnica jest dodatnia na obu giełdach
  w obu przebiegach (+0,08 do +0,15 R), ale p jest 200 razy za duże na poziom Holma. Przy
  VR około 3 dla 63 dni potrzebna byłaby przewaga rzędu kilku dziesiątych R albo kilka razy
  więcej wybranych transakcji.
- **Powrót do średniej Bybit 1 min (+0,34 R przy n = 182) nie jest kandydatem.** To jedna
  liczba z 44, bez pary na OKX, której nie wolno wybierać po fakcie. Rodzina jest ta sama
  (zasada jednej próby, M55). Jeśli w następnym przebiegu przekroczy n = 200 i przejdzie Holma,
  test sam ją pokaże.

## Co dalej

Do kart A/B nadal daleko. Każda rodzina „bez ML” traci po kosztach od −0,04 do −0,21 R,
a zespół wybiera za mało epizodów (n = 170–360 z 10–110 tys.), żeby nawet przewaga +0,15 R
przeszła α = 0,005 przy tej zależności w czasie. Kolejne kroki według roadmapy:

1. **Mikrostruktura (M43):** czas odbioru, nierównowaga arkusza i znikające zlecenia z archiwum
   na żywo. Archiwum Parquet ma ok. 8 dni (od 17.12), więc na walk-forward brakuje danych.
   Trzeba zbierać dalej, a badanie zrobić, gdy będzie ≥ 6 miesięcy, albo od razu potraktować
   je jako cechę M4 w trybie cienia.
2. **Okno dowodu:** dalej bez poluzowania progów (M53, M63). Przewaga +0,2 R i więcej to warunek
   właściciela, nie parametr do strojenia.
3. **Zamrożony okres (G20c):** tylko dla kandydata, który najpierw przejdzie walk-forward.
   Dziś takiego nie ma, więc próby nie zużywamy.

## Surowe wyniki

Pełne raporty czterech części są w logu joba przebiegu 51670883191 (artefakt `brain-study`;
proxy sesji blokuje pobieranie, więc treść pochodzi z logu): tabele podzbiorów, progu kosztu
i zależności. Kolejność części: OKX 1 min, OKX 1 h, Bybit 1 min, Bybit 1 h.

Zależność w czasie: VR 21/63/126 dni, stopnie swobody t z jackknife i mnożnik odchylenia
„bez ML”:

| Rodzina        | OKX 1 min                  | OKX 1 h                     | Bybit 1 min                 | Bybit 1 h                   |
| -------------- | -------------------------- | --------------------------- | --------------------------- | --------------------------- |
| breakout       | 4,13/7,05/9,76, t 8, ×4,33 | 4,72/2,79/3,08, t 30, ×2,32 | 4,42/7,12/9,06, t 7, ×4,40  | 4,49/2,98/3,13, t 30, ×2,33 |
| mean_reversion | 1,10/1,32/1,65, t 5, ×1,55 | 3,01/2,83/2,00, t 30, ×2,14 | 1,67/1,54/1,27, t 14, ×1,40 | 4,97/4,81/2,65, t 30, ×2,25 |
| squeeze        | 3,97/5,96/7,88, t 5, ×3,29 | 4,10/5,32/6,53, t 4, ×2,49  | 3,60/6,68/5,89, t 3, ×2,50  | 3,94/5,36/5,89, t 5, ×2,28  |
| carry          | 2,92/2,72/—, —             | 2,62/2,18/—, —              | 3,46/1,63/2,66, t 30, ×1,16 | 3,04/1,03/1,71, t 30, ×1,34 |

Mnożnik odchylenia od 1,2 do 4,4 oznacza, że klasyczne odchylenie (przy niezależnych
transakcjach) zaniżało niepewność średniej od 1,2 do 4,4 razy. Na świecach 1 min breakout
i ściśnięcie mają tylko 3–8 stopni swobody, więc dolna granica jest tam bardzo ostrożna.
