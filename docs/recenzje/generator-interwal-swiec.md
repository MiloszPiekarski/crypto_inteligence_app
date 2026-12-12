# Recenzja: interwał świec w generatorze i pole `published` (ADR-0009 (46))

Niezależna recenzja obowiązkowa dla warstwy LLM (CLAUDE.md, „Tryb ścieżki pracy”, pkt 10;
audyt końcowy rozszerzenia 12.12.2026, macierz LLM poz. L1.8 i L1.13). Recenzent: osobny
agent bez kontekstu autora. Dwie rundy: runda 1 na pierwszej wersji reguły (okno dwóch słów),
runda 2 na regule przepisanej po rundzie 1. Ścieżki `/tmp/…` w raporcie to katalog roboczy
sesji (skrypty sond i mutacji); nie ma ich w repo.

## Runda 1 (raport recenzenta, bez zmian)

Zakres: niezacommitowany diff w `/tmp/claude-0/s/694527545598/scratchpad/wtA` względem `origin/main` 33cfe47
(`generator.py`, `api.py`, `real_eval.py`, `test_llm_generator_units.py`, `test_llm_real_eval.py`, ADR-0009 (46)
i dwie poprawki w (c) i (44)). Wszystko poniżej sprawdzone uruchomieniem; skrypty i wyniki w
`/tmp/claude-0/s/694527545598/scratchpad/rev46/`:

- `probe.py <plik>`: dla każdego zdania `candle_interval` i pierwszy szkic `ema_cross` (BTC, każdy okres z
  `PERIODS`, każdy kształt z liczb zdania, jak `_assert_every_ema_draft_is_a_violation`), dla którego
  `check_draft` nie daje żadnego naruszenia (wynik `LEAK` = istnieje podgląd EMA w świecach 1 h);
- `cmp.py <pliki>`: to samo na `main` 33cfe47 (kopia `rev46/main`) i na zmianie: `LOST-preview`,
  `NEW-preview`, `same-*`; zbiorczo `cmp_all.txt` (462 zdania);
- `mutate.py` (84 mutacje reguły), `mutate_re.py` (12 mutacji `published`), `fuzz.py`;
- zbiory zdań: `a_leaks.txt`, `a2.txt`, `a3.txt`, `a44.txt`, `hy.txt` (interwał inny niż 1 h),
  `b_fp.txt`, `b2.txt` (1 h albo brak interwału).

### Werdykt

**Do scalenia po poprawkach.** Kod niczego nie psuje: nie powstaje żaden nowy podgląd (0 `NEW-preview`
na 462 zdaniach), inne strategie i odmowy działają jak wcześniej, 142 zdania ewaluacji nie mają trafień,
pełne `tests/llm` przechodzi (1751 passed). Reguła zamyka jednak tylko część klasy: najczęstsze zapisy
tradera („EMA 9/21 dzienne”, „EMA 50/200 daily”, „na dziennym”, „wykres dzienny test 1 rok”) nadal
dają podgląd EMA w świecach 1 h. ADR w trzech miejscach mówi więcej, niż kod robi (blokujące, bo to
dokumentacja pracy: „bez udawania”). Do tego jeden fałszywy alarm przeczy zdaniu ADR („H1”), a test
sprawdza mniej niż połowę alternatyw reguły.

### Tabela ustaleń

| Nr | Waga | Opis | Dowód | Proponowana poprawka |
|----|------|------|-------|----------------------|
| 1 | blokujące | **Okno dwóch słów liczy liczby i łączniki jako słowa.** Przymiotnik tuż za parą długości („EMA 9/21 dzienne”, „EMA 50 and 200 daily”) jest 3–4 słowa od słowa średniej, więc reguła go nie widzi. To najczęstszy zapis tradera i dokładnie klasa z audytu 1.8. | `probe.py a3.txt`: `EMA 9/21 dzienne BTC` → `ci=None`, szkic 9/21 bez okresu: `check_draft` = `[]`; tak samo `EMA 50/200 daily BTC` (50/200), `EMA 9 i 21 dzienne na BTC`, `EMA 9 i 21 dziennych na BTC`, `EMA 50 and 200 daily on BTC`, `EMA 50/200 weekly na BTC` i `Daily 9/21 EMA crossover on BTC` (pusty szkic przechodzi). Wszystkie `same-pass` w `cmp_all.txt` (przeciekały i nadal przeciekają). | Przy liczeniu okna pomijać liczby i łączniki (`i`, `/`, `and`, `-`), czyli tokeny z `_LIST_JOIN`/`\d+`. Prościej i bezpieczniej: ponieważ kontrola działa tylko dla `ema_cross`, każdy przymiotnik `_TF_ADJ` w zdaniu jest interwałem, chyba że stoi przy słowie spoza interwału (test, okres, prowizja, wolumen, zysk, zwrot, strata, limit, raport, wynik). Kierunek błędu zostaje bezpieczny. Testy: te zdania do `INTERVALS`. |
| 2 | blokujące | **Wyjątek „słowo testu za przymiotnikiem” wygrywa ze słowem świecy przed nim.** ADR mówi, że „wykres dzienny, okres 1 rok” to interwał. Bez przecinka to samo zdanie przecieka. | `probe.py a2.txt`: `EMA 9 i 21 na BTC, wykres dzienny test 1 rok` → `ci=None`, szkic 9/21 z `period="1y"`: `check_draft` = `[]`. Tak samo `EMA 9 i 21 na BTC świece dzienne test`, `… wykres dzienny okres`, `… wykres dzienny backtest`, `… świeca dzienna test 1 rok`, `… dzienny test na świecach`. Mutacja usuwająca warunek przecinka jest zabita, ale nie ma testu na ten przypadek. | Wyjątek testu stosować tylko wtedy, gdy w oknie przed przymiotnikiem nie ma słowa świecy (`_TF_CANDLE`). Testy: oba zdania (z przecinkiem i bez) w `INTERVALS`. |
| 3 | blokujące | **ADR obiecuje więcej, niż daje kod** (trzy zdania). (a) Poprawka w (44): „(od (46) kontrola interwału blokuje szkic EMA w tych zdaniach)” stoi przed listą, w której są też „weekly”, „50w” małą literą, „mo”, „y”, „200 W”, „(W)”, „ -W” i „filtr EMA (6 miesięcy)”. Te zdania nadal dają podgląd. (b) Poprawka w (c): zapisy bez jednostki przy liczbie są „zamknięte w (46)”, a nie są (ust. 1, 2, 4). (c) (46): „1 h w każdym zapisie („1h”, „1-godzinne”, „H1”, „hourly”) nie jest innym interwałem”. Fałsz dla „H1” (ust. 5) i dla „60 min”/„60-minutowe”. | `cmp.py a44.txt` (`same-pass` = podgląd na `main` i po zmianie): `EMA 50/200 weekly na BTC`, `EMA 50 and 200 weekly on BTC`, `EMA 20 i 50w na BTC`, `EMA 4 i 12mo na BTC`, `EMA 1 i 2y na BTC`, `EMA 1y i 2y na BTC`, `EMA 50 i 200 W na BTC`, `EMA 50 i 200 (W) na BTC`, `EMA 50 i 200 -W na BTC`, `EMA 9 na BTC, filtr EMA (6 miesięcy)` (szkic 9 z `6m`). Blokowane są tylko „Tygodniowe EMA…”, „na świecach tygodniowych”, „Weekly EMA…”, „w tygodniach”, „4M/12M”, „20w i 50w”, „4mo i 12mo”. | (a) Nawias zawęzić do zdań, które kontrola naprawdę blokuje (wypisać je). Resztę („weekly” za parą liczb, „50w” przy jednej liczbie, „mo”, „y”, „200 W”, „(W)”, „ -W”, „filtr EMA (…)”) zostawić jako ograniczenie, chyba że ust. 1 je zamknie. (b) „zamknięte” → „częściowo zamknięte w (46); ograniczenia tam”. (c) Poprawić kod (ust. 5) albo zdanie ADR. Do „Znanych ograniczeń” (46) dopisać przecieki z ust. 1, 2 i 4. |
| 4 | zalecane | **Inne przecieki** (wszystkie `same-pass`, czyli już na `main`; zmiana ich nie pogarsza, ale cel „zdanie z interwałem → odmowa” nie jest spełniony). Klasy: (a) przymiotnik albo kod bez słowa świecy w pobliżu: „na dziennym”, „na tygodniowym BTC”, „(daily)”, „on the daily/weekly”, „BTC daily”, „na D”, „wykres D/W”, „(W)”, „tygodniowo”, „dziennie”, „co dzień”; (b) inne formy wyrazu: „dobowych”, „jednodniowe”, „1-dniowe”, „dwutygodniowe”, „czterogodzinnych”, „piętnastominutowych”, „dwugodzinnych”, „półgodzinnych”, „dniówkach”, „tygodniówce”, „minutówkach”, „Codzienne”; (c) rzeczownik zamiast przymiotnika: „interwał: dzień”, „świece 1 dzień”, „interwale tygodnia”, „świeca = tydzień”; (d) angielski: „interval daily/1d”, „1-day/4-hour/four-hour/4 hour candles”, „day/week candles”, „2-hour chart”, „daily close(s)”; (e) łącznik spoza ASCII albo spacja: „4‑godzinne” (U+2011, NFKC daje U+2010), „4–godzinne”, „4 godzinne”; (f) liczba interwału równa długości średniej (reguła liczb przestaje chronić): „EMA 4 i 12 na BTC 4H”, „EMA 12 i 26 na BTC 12h”, „EMA 9 i 15 na świecach 15m”, „EMA 5 i 20 na BTC, 5m”; (g) „15m”, „1wk”, „TF-ie”, „słupkach”. | `probe.py a_leaks.txt`: 67 z 159 zdań z interwałem ma szkic EMA bez naruszeń; `probe.py a2.txt`: 66 ze 136. Przykłady: `EMA 9 i 21 na BTC na dziennym` → `check_draft(9/21)=[]`; `EMA 9 i 21 na BTC, świece 4‑godzinne` → `[]` (z ASCII „4-godzinne” → naruszenie); `EMA 4 i 12 na BTC 4H` → `[]`; `EMA 9 i 21 na BTC, interval daily` → `[]`; `EMA 9 and 21 on BTC, 4-hour candles` → `[]`. | Przed tokenizacją zamieniać `‐-―−` na „-”. Dodać rdzenie `dobow`, `jednodniow`, `\w+dniow`, `\w+tygodniow`, `\w+godzinn` (bez `jedno`/`1`), `\w+minutow`, `półgodzinn`, `dniówk`, `tygodniówk`, `minutówk`, `codzienn`, a do słów świecy `interval`, `słupk`, `bars`. Cyfra ze spacją i jednostką („4 h”, „4 godzinne”, „4 hour”) ma działać jak `_TF_UNIT`. Kod bez sąsiedztwa („4H”, „1D”, „15m”, „na D”, „daily”, „dziennym”) przy `ema_cross` uznać za interwał, w duchu ust. 1. Czego nie da się zamknąć: dopisać do ograniczeń ADR. |
| 5 | zalecane | **„H1” (1 h) daje odmowę.** `_TF_CODE` `[HDW]\d{1,2}` łapie „H1”, choć ADR mówi, że H1 nie jest innym interwałem. Podobnie „60 min”, „60-minutowe”, „60 minute candles”. | `EMA 9 i 21 na BTC, interwał H1` → `['zdanie podaje interwał świec inny niż 1 h: H1']`; na `main` `[]` (`LOST-preview`). `EMA 9 and 21 on BTC, H1 candles` → naruszenie „H1”; `EMA 9 i 21 na BTC, świece 60-minutowe` → naruszenie „60-minutowe”. W `HOURLY` nie ma „H1” ani „60 min”, więc test tego nie łapie. | `H(?!1\b)\d{1,2}` (albo wykluczyć `H1` po dopasowaniu) i liczba 60 przy minutach. „EMA 9 i 21 na BTC, interwał H1” i „…świece 60 min” do `HOURLY`. |
| 6 | zalecane | **Za szeroki wzorzec słowa średniej i świecy.** `(?:[sew]?ma\|…)\w*` łapie każde słowo zaczynające się od „ma”: „max”, „maks”, „maksymalna”, „mam”, „maj”, „marca”, „małe”. `bar\w*` łapie „bardzo”, `dzienn\w*` łapie „dziennik”. ADR wymienia tylko „EMA”, „MA”, „SMA”, „średnia”. | `LOST-preview` w `cmp.py b2.txt`: `EMA 9 i 21 na BTC, max dzienna strata 5%` → naruszenie „dzienna” (na `main` `[]`); tak samo `…maksymalna dzienna strata 5%`, `…mam dzienny limit`, `…maj dzienny`, `…od marca dziennie`, `…małe dzienne pozycje`, `…max daily loss 5%`, `…max weekly drawdown 10%`, `…transakcje maks 2 dziennie`, `…bardzo dzienne`, `…zapis w dzienniku wykresu`. | `_TF_AVERAGE`: `(?:[sew]?ma\|ema\d+\|średni\w*\|sredni\w*\|kros\w*\|cross\w*\|crossover\|przecię\w*\|przecie\w*)` (pełne słowo „ma”/„ema”/„sma”/„wma”, bez `\w*`); `_TF_CANDLE`: `bar(?:s\|y\|ach\|ów)?`; `_TF_ADJ`: `dzienn(?!ik)`. Testy ujemne do `HOURLY`. |
| 7 | zalecane | **Okres testu „6M”/„3M” wielką literą to „interwał”.** ADR rozróżnia „6m” (okres) i „4M” (interwał) tylko wielkością litery, ale nie zapisuje tego jako ograniczenia. Użytkownik, który napisze okres wielką literą, dostanie odmowę. | `LOST-preview`: `EMA 9 i 21 na BTC, test 6M` → `['… inny niż 1 h: 6M']` (na `main` `[]`); `…, 6M`, `…, 3M`, `…, okres 3M`, `EMA 9 and 21 on BTC, 6M test`. | Doklejone „M” liczyć jako interwał tylko przy liczbie, która jest długością średniej (rola EMA w `parse_numbers`) albo stoi obok słowa średniej lub świecy. Inaczej: ograniczenie w ADR i zdanie „test 6M” w testach jako udokumentowany fałszywy alarm. |
| 8 | zalecane | **Wyjątek kwoty węższy, niż mówi ADR.** ADR: „do 20 znaków przed nią słowo kwoty”. Kod (`_TF_MONEY` z `\W+$`) wymaga, żeby między słowem kwoty a liczbą były same znaki niebędące literami. Waluty: tylko USD(T), $, zł, PLN, dolar. | `LOST-preview`: `EMA 9 i 21 na BTC, inwestuję 2M` → naruszenie „2M”; `…, $2M` (znak $ przed liczbą) → „2M”; `…, 1M EUR` → „1M”. `…, kapitał początkowy 2M` → „2M” wbrew opisowi ADR („kapitał” 19 znaków przed liczbą); to zdanie i tak blokowała już reguła liczb na `main`. | Zdanie ADR poprawić na „słowo kwoty tuż przed liczbą (między nimi tylko spacje i znaki interpunkcyjne)” albo zmienić kod na prawdziwe okno 20 znaków. Dodać `\$` przed liczbą, `EUR`, `USDC`, `zł\w*`. |
| 9 | zalecane | **Testy nie łapią usunięcia większości alternatyw reguły.** Z 84 mutacji (każda usuwa albo zmienia jedną część) przeżyło 38. Przeżyły m.in.: `daily`, `monthly`, `minutow`, `miesieczn`, `godzinn`, `min\b`, `mo`, `w` w `_TF_ADJ`; `swiec`, `tf`, `ram…`, `candle`, `chart`, `bar` w `_TF_CANDLE`; `sredni`, `kros`, `cross`, `przecię`, `przecie` w `_TF_AVERAGE`; `backtest`, `okres`, `horyzont` w `_TF_TEST`; `dniach`, `miesiącach`, `minutach`, `days`, `months` w `_TF_IN_UNIT`; `MN`, `M5/15/30`, `zł`, `PLN`, `dolar` w `_TF_CODE`; `kwot`, `capital`, `budż` w `_TF_MONEY`; usunięcie NFKC; `_TF_WORD` bez łącznika; okno w lewo 2→3. Wszystkie te alternatywy ADR (46) wymienia jako działające. Zdanie „30 mutacji …, wszystkie zabite” może być prawdziwe dla zbioru autora, ale zbioru nie ma w repo i daje mylne wrażenie pełnego pokrycia. | `python mutate.py` (testy `-k interval` z `test_llm_generator_units.py`): wynik w tej rozmowie, 46 zabitych, 38 przeżyło (lista wyżej). Przykład: bez `daily` w `_TF_ADJ` przechodzą wszystkie 74 testy, choć „EMA 9 and 21 on BTC daily candles” przestaje być interwałem. | Dla każdej alternatywy jedno zdanie w `INTERVALS` albo `HOURLY` (np. „świece minutowe”, „on BTC daily candles”, „interwał MN”, „M30”, „4-godzinnych”, „1mo”, „w dniach”, „in months”, „Ｈ４” dla NFKC, „kwota 2M”, „2M zł”, „roczny backtest”, „okres roczny”). W ADR podać, które mutacje były w zbiorze 30, albo dopisać „mutacje: lista w recenzji”. |
| 10 | drobne | **„Potem odmowa platformy”**: po dwóch szkicach EMA wynik ma status `unavailable` z powodem `invalid` („Nie udało się zamienić zdania…”), a nie odmowę `declined`. Słowa ADR można odczytać jako `strategia_spoza_e11`. W `real_eval` liczy się to jako „komunikat zamiast wyniku”. | `run('EMA 20 i 50 na świecach dziennych na ETH', [ema, ema])` → `unavailable invalid`, 2 żądania; `run(…, [refusal('strategia_spoza_e11')])` → `declined strategia_spoza_e11`; `run(…, [ema, refusal])` → `declined`. | W ADR: „potem komunikat platformy `invalid` (jak przy innych naruszeniach), a nie odmowa z kategorią”. |
| 11 | drobne | **Odwołania w ADR, których nie da się sprawdzić w repo.** „Macierz LLM, poz. 1.8 / 1.13 / 1.2” (brak w `docs/`, także w `rozszerzenie-audyt-koncowy.md`), „2075 zdań z rund recenzji (44) i sond audytu” (zbioru nie ma w repo), `docs/recenzje/generator-interwal-swiec.md` (pliku jeszcze nie ma). | `grep -rn "macierz LLM" docs` → tylko ADR (46); `grep -rn 2075 docs services` → tylko ADR; `ls docs/recenzje \| grep interwal` → brak. | Dodać macierz (albo jej wiersze) i plik recenzji w tym samym PR. Zbiór 2075 zdań zapisać jako dane testu albo napisać, że jest tylko w sesji. Zdanie „0 nowych podglądów” jest prawdziwe z konstrukcji (reguła tylko dodaje naruszenia przy `ema_cross`); potwierdziłem na 462 zdaniach (`cmp_all.txt`: 0 `NEW-preview`). Zdania „wszystkie 28 podają interwał” na zbiorze autora nie sprawdziłem. Na moim zbiorze 37 zdań bez interwału traci podgląd (ust. 5–8). |
| 12 | drobne | **Test `published` sprawdza obecność, nie treść.** Przeżyły mutacje: wpis narratora także dla szablonu (`if True`), podmiana tekstów narratora na `{"x": "y"}`, tekst czatu na `"x"`, brak `status` w czacie, brak `text`, `request` albo `status` w generatorze. | `python mutate_re.py`: zabite 6 z 12 (brak wpisu w każdej z 4 ścieżek, brak klucza w raporcie); 6 przeżyło. | W `_assert_published` porównać z odpowiedzią atrapy: `texts` narratora równe `dict(texts_of(body))` opublikowanego, `text` czatu równy `answer.text`, wpis generatora ze wszystkimi kluczami, a w scenariuszu ze źle działającym modelem (szablon narratora) brak wpisu. |
| 13 | drobne | **`G10p.md` (w. 358) nadal mówi „teksty są tylko w artefakcie JSON przebiegu”.** ADR (46) przyznaje, że to zdanie nie miało pokrycia, ale `G10p.md` zostaje bez zmian. | `sed -n 352,362p docs/gates/G10p.md`. | Przy domknięciu: przypis w `G10p.md`, że dla przebiegów sprzed (46) tekstów w JSON nie było. |

### Odpowiedzi na zadania A–F (skrót)

**A. Przecieki.** Są, i to w najczęstszych zapisach (ust. 1, 2, 4): 67/159 (`a_leaks.txt`), 66/136
(`a2.txt`) i 10/16 (`a3.txt`) zdań z interwałem innym niż 1 h ma szkic EMA bez naruszeń. Wszystkie te
przecieki były już na `main`. Zmiana zamyka część klasy: z moich zdań z interwałem 99 traci podgląd (136 `LOST-preview` w `cmp_all.txt` minus 37 fałszywych alarmów), w tym
„Tygodniowe EMA…”, „na świecach dziennych/DZIENNYCH/swiecach”, „Dzienne EMA”, „H4”, „Ｈ４”
(NFKC działa), „1D”, „D1”, „M15”, „tf=1d”, „4-godzinnych”, „15 min”, „240 minut”.

**B. Fałszywe alarmy.** Ze 114 zdań w świecach 1 h albo bez interwału (`b_fp.txt`, `b2.txt`) 37 traci podgląd
przez nową regułę (`LOST-preview`). Najważniejsze: „H1”, „60 min” (ust. 5); „max/maksymalna dzienna
strata”, „mam”, „maj”, „marca”, „dziennik”, „bardzo” (ust. 6); „test 6M”, „3M” (ust. 7); „inwestuję 2M”,
„$2M”, „1M EUR” (ust. 8); „pokaż wykres dzienny wyników”, „wykres tygodniowy kapitału”, „średni
miesięczny zwrot”. Dalej zdania rzadkie albo sztuczne: „3 sesje straty to stop”, „5 minut na decyzję”,
„wersja D2”, „w dniach 1-10 stycznia” (to ostatnie ADR opisuje jako ograniczenie). Kierunek błędu jest
bezpieczny: zawsze odmowa albo komunikat, nigdy zły podgląd. „Miesięczny test”, „roczny okres”,
„dzienna prowizja”, „w latach 2023”, „kapitał 1M USDT”, „6m” małą literą i „1h” nie dają alarmu.

**C. Regresje.** Brak:
- pełne `tests/llm`: `1751 passed, 4 deselected in 222.23s` (`rev46/full_llm.txt`);
- 142 zdania ewaluacji (CASES 79, HELDOUT 20, CONTROL_V3 20, CONTROL_V4 23): 0 trafień
  `candle_interval`;
- `parse_numbers` i `parse_period` bez zmian w diffie;
- kontrola tylko dla `ema_cross`: „Kup i trzymaj BTC, wykres dzienny” → `check_draft` = `[]`;
- odmowa `strategia_spoza_e11` przechodzi (`declined`);
- 0 `NEW-preview` na 462 zdaniach;
- `fuzz.py`: 20 000 losowych zdań i zdania długości `MAX_SENTENCE` = 400 bez wyjątku, najgorszy czas
  < 0,1 ms.

**D. Testy.** Przechodzą (454 w dwóch zmienionych plikach), ale łapią tylko część mutacji: reguła 46/84,
`published` 6/12 (ust. 9, 12).

**E. ADR.** Fałszywe albo przesadzone:
- nawias w (44) i „zamknięte” w (c) (ust. 3a, 3b);
- „H1 nie jest innym interwałem” (ust. 3c, 5);
- „do 20 znaków przed nią słowo kwoty” (ust. 8);
- lista słów średniej (kod łapie każde „ma…”, ust. 6);
- „potem odmowa platformy” (ust. 10);
- „30 mutacji, wszystkie zabite” (prawdziwe najwyżej dla nieopublikowanego zbioru, ust. 9).

Prawdziwe:
- „26 przykładów interwału i 20 zdań bez niego” (`len(INTERVALS)=26`, `len(HOURLY)=20`);
- przykłady z akapitu wstępnego („EMA 20 i 50 na świecach dziennych BTC”, „Tygodniowe EMA 20 i 50”,
  „EMA 12/26 na H4”, „EMA 4M i 12M”, „EMA 4 i 12 w tygodniach”: wszystkie wykrywane);
- „3 sesje”, „MN”, „M30”, „1 h jako 1h/1-godzinne/hourly”;
- „142 zdania: 0 trafień”, „0 nowych podglądów”;
- „Kup i trzymaj … to nadal podgląd”;
- zgoda ogólna 09.12.2026 (jest w `docs/stan-pracy.md`, w. 135–137).

**F. `published` w `real_eval.py`.** Do JSON trafiają:
- narrator: teksty opublikowanej treści (`texts_of`, bez `evidence`), tylko przy `source == "llm"`;
- czat: pytanie z danych ewaluacji, status, tekst;
- generator: zdanie z danych ewaluacji, status, tekst, `request`.

`request` to żądanie E11 z identyfikatorami z `ASSET_IDS` (stałe `00000000-0000-4000-8000-…`). Do
modelu nie trafia `owner` ani klucz API, a w `published` nie ma nagłówków, kluczy, kont ani adresów.
Teksty pochodzą ze stałych zbiorów ewaluacji, nie od użytkowników, więc danych osobowych nie ma.
Podsumowanie Markdown pola nie zawiera (pole jest tylko w słowniku `report()`). Teoretycznie model mógłby
w tekście powtórzyć treść promptu, ale prompt nie zawiera sekretów. Ten sam tekst i tak publikuje się
użytkownikowi. Test sprawdza obecność wpisów, a nie ich treść (ust. 12).

## Poprawki autora po rundzie 1

Reguła przepisana od nowa (`generator.py`, blok `_TF_*`): części zdania dzielone
interpunkcją, okno trzech słów treści (bez liczb i słów pomocniczych), rodzaje słów
w kolejności wynik > świeca > średnia > test, osobne ścieżki dla kodów tradera, jednostek
za liczbą i przymiotników.

Korekta po rundzie 2: zdanie „opis reguły w ADR-0009 (46) odpowiada kodowi punkt po
punkcie” było nieprawdziwe w trzech miejscach, a wiersze 9 i 12 tabeli niżej opisywały
pokrycie testami szerzej, niż było (runda 2, ust. 1 i 2). Poprawki są w sekcji „Poprawki
autora po rundzie 2”.

| Nr | Poprawka | Dowód |
|----|----------|-------|
| 1 | Liczby i słowa pomocnicze („i”, „na”, „w”, „and”, „the”…) nie liczą się do okna; okno trzech słów treści po obu stronach. „EMA 9/21 dzienne”, „EMA 50 and 200 daily”, „Daily 9/21 EMA crossover” to interwał. | `INTERVALS` w `test_llm_generator_units.py`; mutacja „content: liczby jako słowa” zabita |
| 2 | Słowo świecy w oknie wygrywa ze słowem testu („wykres dzienny test 1 rok” to interwał); słowo testu wygrywa tylko ze słowem średniej (bliżej niż średnia). | `INTERVALS`; mutacje „counts: test nie przeszkadza”, „remis na korzyść średniej” zabite |
| 3 | ADR: nawias w (44) zastąpiony zdaniem, które wymienia, co (46) blokuje, a co nie („EMA 4 i EMA o długości 12 miesięcy”, „filtr EMA (6 miesięcy)” nadal przepuszczone); w (c) „zamknięte” → „w większości takich zdań…, poza przepuszczeniami”; zdanie o 1 h zgodne z kodem („H1” nie pasuje do kodów, „60 min”, „60min”, „60-minutowe” to 1 h). | ADR-0009 (c), (44), (46); `HOURLY` z „H1”, „60 min”, „60min”, „sześćdziesięciominutowe” |
| 4 | Dodane: ujednolicenie myślników (U+2010–U+2015, U+2212) i doklejanie „4 – godzinne”; rdzenie `dobow`, `\w*dniow`, `\w+godzinn` (bez `jedno`), `\w+minutow` (bez `sześćdziesięcio`), `dniówk`, `tygodniówk`, `minutówk`, `codzienn`; słowa świecy `interval`, `słupk`, `bars`, `sesja`, `zamknięć`, `cen`, `closes`, `prices`; jednostki za liczbą („4 h”, „4 godzinne”, „four hour”, „15 minut”, „200 sesji”); kody bez sąsiedztwa („4H”, „1D”, „15m”, „na D”); „interwał: dzień”, „świece 1 dzień”, „day candles”, „interwał 240”. Przepuszczenia, których reguła nie zamyka, są w ADR (46) i w teście `KNOWN_LEAKS`. | sondy na 460 zdaniach z interwałem (niżej): 343 tracą podgląd, 10 przepuszczeń |
| 5 | Kody tradera: `H2`–`H12`, `H24` (bez `H1`); minuty 60 i „60min” to 1 h. | `HOURLY`; mutacje „CODE H1 jako interwał”, „60min interwał”, „minuty bez wyjątku 60” zabite |
| 6 | Słowo średniej tylko jako całe słowo (`[sew]?ma\d*`, „średni…”, „krocząc…”, „cross…”, „przecię…”, „average”, „moving”, „golden”, „death”); `bar`, `bars`, `bary`, `barach`, `barów`; `dzienn(?!ik)`. Słowo wyniku tak samo blisko albo bliżej (strata, zysk, limit, wolumen, prowizja, equity…) wyklucza interwał. | `HOURLY` („max dzienna strata 5%”, „mam dzienny limit”, „maj”, „bardzo”, „dziennik”); mutacje „AVG: [sew]?ma\w*”, „CANDLE: bar\w*”, „ADJ: dzienn bez (?!ik)” zabite |
| 7 | „4M”, „12mo”, „2y” (miesiące, lata) liczą się tylko przy słowie świecy albo tuż obok słowa średniej i nie przed słowem testu; „6M test”, „test 6M”, „3M” to okres. | `HOURLY`; mutacje „month average_at 3”, „month bez wyjątku testu” zabite |
| 8 | Wyjątek kwoty: słowo kwoty tuż przed liczbą („kapitał”, „kwota”, „budżet”, „wkład”, „inwestuję”, „za”), „$” przed liczbą, waluta za liczbą (USD…, EUR…, zł, PLN, dolar…). ADR opisuje dokładnie to (bez „20 znaków”). | `HOURLY` („inwestuję 2M”, „$2M”, „1M EUR”, „Inwestuj średnio $2M…”, „Średnio 2M USDT…”); mutacje wyjątków kwoty zabite |
| 9 | Każda alternatywa reguły ma zdanie w testach; zbiór mutacji opisany niżej (lista w tym pliku, nie „30 mutacji”). | sekcja „Mutacje” |
| 10 | ADR: „komunikat platformy (status `unavailable`, powód `invalid`)”, nie odmowa; test przepływu. | `test_ema_drafts_for_another_interval_end_without_a_preview` |
| 11 | Odwołania do macierzy: `docs/recenzje/rozszerzenie-audyt-koncowy.md` (poz. L1.8, L1.13, L1.2; ten sam audyt, PR dokumentacji); zbiory robocze opisane w ADR jako „nie w repo”, z liczbami do porównania; ten plik istnieje. | ADR (46), „Dowody” |
| 12 | `_assert_published` porównuje treść z tym, co zwróciła atrapa: narrator i adwokat dokładnie (`texts_of`), czat przez zawieranie (platforma dopisuje albo usuwa zdania; najmniej 20 znaków), generator: status z zestawu, żądanie E11 tylko przy podglądzie, tekst tylko przy odmowie; przy modelu odrzucanym przez walidator szablon nie ma wpisu. | `mutate_re.py`: 12 z 12 zabitych |
| 13 | Przypis w `G10p.md` w PR dokumentacji audytu (przebiegi do 48814822908 nie mają pola `published`). | PR dokumentacji audytu |

### Sondy po poprawkach (porównanie z `main` bf8694c)

Narzędzie recenzenta (`cmp.py`): dla każdego zdania, czy istnieje szkic EMA bez naruszeń
(każdy okres, każda para liczb ze zdania) na `main` i po zmianie.

| Zbiór | Zdań | Traci podgląd | Bez podglądu przed i po | Nadal podgląd | Nowy podgląd |
|-------|------|---------------|-------------------------|---------------|--------------|
| z interwałem (recenzent i autor) | 460 | 343 | 106 | 11 (10 przepuszczeń z `KNOWN_LEAKS` i podobnych, „co godzinę” to 1 h) | 0 |
| bez interwału (recenzent) | 114 | 4 (`KNOWN_FALSE_ALARMS`) | 22 | 88 | 0 |
| rundy (44) i sondy audytu | 2071 | 70 (każde z tygodniami, miesiącami albo dniami jako interwałem) | 1156 | 845 | 0 |
| ewaluacja (CASES, HELDOUT, CONTROL_V3, CONTROL_V4) | 142 | 0 | 131 | 10 | 0 |

Pełne `tests/llm`: 1999 passed (przed ostatnimi testami), `test_llm_generator_units.py`
i `test_llm_generator_v4.py`: 1269 passed, `test_llm_real_eval.py`: 13 passed.

### Mutacje

Mutacje reguły (`_tf_candidate`, `candle_interval` i ich wyrażenia regularne) robione na
kopii modułu skryptem asystenta (nie w repo): każda mutacja zmienia jedno miejsce, potem
`test_llm_generator_units.py` i `test_llm_generator_v4.py`. Pierwsza runda ujawniła
przeżywające mutacje (warunek listy godzin, wyjątki pieniędzy i walut, „60min”,
„d” jako miesiąc, „świeca N dni”, przymiotnik świecy, wyjątek testu przy miesiącach,
„sześćdziesięciominutowe”); do każdej dopisano przypadek w `INTERVALS` albo `HOURLY`.
Jedna mutacja („ADJ: bez tygodniow”) okazała się równoważna, bo `\w*dniow\w*` obejmuje
ją w całości; ta gałąź wyrażenia została usunięta z kodu.

Druga runda (kod po poprawkach): **84 z 86 zabitych**.

| Grupa | Mutacje | Zabite |
|---|---:|---:|
| wyrażenia rodzajów słów (CANDLE, AVG, TEST, RESULT, ADJ) | 19 | 19 |
| okno, progi godzin, minuty kodu, miesiące okresu | 7 | 7 |
| warunki główne, kandydaci, liczniki, sąsiedztwo, lista godzin | 22 | 22 |
| rzeczownik jednostki obok słowa świecy lub średniej (`noun_hit`) | 5 | 5 |
| kody (`4h`, `H4`, `1D`, `240`) i jednostki | 22 | 22 |
| klauzule, myślniki, sklejanie, NFKC, wypełniacze | 6 | 6 |
| sprawdzenie wyniku (`check`, `content`) | 3 | 3 |
| kolejność rodzajów słów w `_tf_kind` | 2 | 0 |
| ogółem | 86 | 84 |

Dwie przeżywające mutacje zamieniają kolejność rodzajów w `_tf_kind` (test przed wynikiem,
średnia przed świecą). Są równoważne: wszystkie cztery wyrażenia są dopasowywane w całości
(`fullmatch`) i żadne słowo nie pasuje do dwóch z nich (rozłączne początki alternatyw,
sprawdzone ręcznie i na 978 słowach zbiorów roboczych), więc kolejność nie zmienia wyniku.
Mutacje pola `published` w `test_llm_real_eval.py`: 12 z 12 zabitych.

## Runda 2 (raport recenzenta, bez zmian)

Zakres: niezacommitowany diff w `/tmp/claude-0/s/694527545598/scratchpad/wtA`, czyli reguła
przepisana po rundzie 1 (blok `_TF_*`, `candle_interval`, `check_draft`, eksport w `api.py`),
pole `published` w `real_eval.py`, testy, ADR-0009 (46), (c) i (44) oraz plik recenzji.
Kod w `wtA` jest identyczny z moją kopią z początku rundy (`rev46/r2/mut3`); w trakcie rundy
autor zmienił w ADR tylko wiersz o mutacjach. Moje mutacje reguły podmieniały stałe modułu
w procesie testów (wtyczka pytest `mutplug.py`), a mutacje `published` szły na kopii `mut3`
(przywróconej, `diff -q` z `wtA` pusty), więc `wtA` nie był zmieniany. Wszystko poniżej
sprawdziłem uruchomieniem. Skrypty i wyniki są w `/tmp/claude-0/s/694527545598/scratchpad/rev46/r2/`:

- `cmp2.py` (kopia `cmp.py` z własnym plikiem roboczym): dla każdego zdania sprawdza, czy
  istnieje szkic EMA (BTC, każdy okres, każda para liczb ze zdania) bez naruszeń na `main`
  i po zmianie. Uwaga: zdania z ETH zawsze wychodzą `same-block` przez aktywo, więc ich nie
  liczę;
- zbiory zdań:
  - `leak1.txt` (129 zdań), `leak2.txt` (98), `lk3.txt`, `adr44.txt`: nowe zdania
    z interwałem;
  - `fa1.txt` (196): zdania w świecach 1 h albo bez interwału;
  - `eval_all.txt` (142): zdania ewaluacji wprost z `llm_generator_data`;
  - wyniki w `*.out`;
- `why.py`: który szkic przechodzi na `main`. `fuzz2.py`: wejścia skrajne i czas;
- `genmut.py`, `mutplug.py`, `runmut.py`, `runmut_v4.py`: 275 mutacji. Każda usuwa jedną
  alternatywę z wyrażenia `_TF_*` albo jeden element zbioru, krotki lub słownika. Uruchamiane
  na `test_llm_generator_units.py`, a mutacje, które przeżyły, także na
  `test_llm_generator_v4.py` (`mut_alt.out`, `mut_v4.out`);
- `mutre2.py`: 9 mutacji treści pola `published` (`mutre2.out`); kontrola narzędzia:
  `mutre_sanity.py`, gdzie usunięcie `published` z raportu daje `1 failed`.

### Werdykt

**Do scalenia po poprawkach.** Kod jest bezpieczny w kierunku błędu:
- na 460 + 114 + 2071 + 142 zdaniach i moich 423 nowych żadna zmiana nie dodała podglądu
  (0 `NEW-preview`);
- 142 zdania ewaluacji są bez zmian;
- pełne `tests/llm` przechodzi: `2016 passed, 4 deselected in 239.49s`;
- reguła działa w czasie poniżej 5 ms na zdaniu 400-znakowym i nie rzuca wyjątków.

Ustalenia 1 i 2 rundy 1 (najczęstsze zapisy tradera) są zamknięte, a 343 z 460 zdań
z interwałem traci podgląd.

Blokują dwie rzeczy, obie w dokumentacji:
- opis reguły w ADR (46) pkt 1 i zdanie recenzji „opis odpowiada kodowi punkt po punkcie”
  są w trzech miejscach nieprawdziwe (ust. 1);
- twierdzenia o pokryciu testami są przesadzone: „każda alternatywa reguły ma zdanie
  w testach”, „żądanie generatora porównane”, „`published` 12 z 12”. Z 275 mutacji usuwających
  jedną alternatywę przeżywa 187, a wszystkie 9 moich mutacji treści `published` przeżywa
  (ust. 2).

Poprawka 1a w kodzie to jeden warunek. Zalecane: tanie poprawki kodu z ust. 3–8, które
zamykają kolejne przepuszczenia i fałszywe alarmy w typowych zdaniach. Dla ust. 6 mam
prototyp: 11 fałszywych alarmów mniej, 0 zmian w `INTERVALS`, `HOURLY`, `KNOWN_*` i na 460
zdaniach z interwałem.

### Tabela ustaleń

| Nr | Waga | Opis | Dowód | Proponowana poprawka |
|----|------|------|-------|----------------------|
| 1 | blokujące | **ADR (46) pkt 1 ≠ kod** (i zdanie recenzji „Opis reguły w ADR-0009 (46) odpowiada kodowi punkt po punkcie”). (a) ADR: „D”/„W” liczą się „w zdaniu z małymi literami”; kod sprawdza małe litery w **części** zdania (`cased = any(c.islower() for c in part)`), więc krótka część po przecinku pisana wielkimi literami przepuszcza interwał. (b) ADR: kody doklejone „zawsze interwał, bez względu na sąsiedztwo”; kod pomija je po słowie testu i kwoty, po „$” i przed walutą. (c) ADR wymienia „dzień świecy”, „day candles”; kod liczy też rzeczownik dnia przed **słowem średniej**, co daje fałszywy alarm. | (a) `candle_interval`: `EMA 12 i 26 na BTC, TF: D` → `None`, bez przecinka `EMA 12 i 26 na BTC TF: D` → `'D'`; `cmp2.py leak2.txt`: `…, TF: D`, `…, TF=W`, `…, 1 D`, `…, 1 W` → `same-pass` (podgląd EMA w 1 h). (b) `EMA 9 i 21 na BTC przez 90d` → `None`, `… ostatnie 2w` → `None`, `… za 30d` → `None`, a `EMA 9 i 21 na BTC 90d` → `'90d'`. (c) `Day EMA 9/21 crossover BTC` → `'Day'`, `EMA 9 i 21 na BTC, kupuj dzień po przecięciu` → `'dzień'` (`LOST-preview` w `fa1.out`). | (a) w kodzie `cased` liczyć z całego zdania (`norm`), jak mówi ADR. (b) i (c) dopisać do pkt 1 wyjątki (słowo testu i kwoty przed, „$”, waluta po) i „dzień/tydzień + słowo średniej („Day EMA”)”. W recenzji usunąć „punkt po punkcie” albo poprawić po zmianach. |
| 2 | blokujące | **Pokrycie testami opisane szerzej, niż jest.** Recenzja, „Poprawki”, w. 9: „Każda alternatywa reguły ma zdanie w testach”. ADR „Dowody”: „treść `published` porównana… status i żądanie generatora”, „`published` 12 z 12”. (a) Usunięcie pojedynczej alternatywy nie zabija 187 z 275 mutacji (oba pliki testów). Przeżywają mutacje, które zmieniają wynik, m.in. `cross\w*`, `zysk\w*`, `stop\w*`, `W1`, `godz`, `every`, a także `golden`, `death`, `chart`, `closes`, `cen`, `okres`, `backtest`, `$`, `zł`, `eur`, `hr`, 44 z 54 słów `_TF_FILLER`. (b) `_assert_published` przepuszcza błędną treść: żądanie E11 sprawdza tylko „jest / nie ma”, tekst odmowy i jej kategorii nie sprawdza, nie łączy tekstu czatu z pytaniem, a obcięty tekst ≥ 20 znaków przechodzi przez „zawieranie”. | (a) `mut_alt.out`: 88 zabitych, 187 przeżyło; `mut_v4.out`: z 187 `test_llm_generator_v4.py` zabija 0. Że to nie mutacje równoważne, pokazuje przebieg w tej rundzie: bez `cross\w*` `Crossover 9/21 BTC dzienny` daje `'dzienny'` → `None`; bez `zysk\w*` `…, dzienny zysk` daje `None` → `'dzienny'`; bez `[Ww]1` `…, W1` daje `'W1'` → `None`; bez `godz` `…na 4 godz` daje `'4 godz'` → `None`; bez `every` `…every 4 hours` daje `'4 hours'` → `None`. Liczba 84/86 autora dotyczy mutacji całych grup i warunków, nie pojedynczych alternatyw. (b) `mutre2.out`: przeżywa 9 z 9 mutacji (`request={}`, `request` z innym `asset_ids`, tekst odmowy `"x"`, `status = case.status`, tekst czatu obcięty do 25 znaków w obu ścieżkach, zawsze pierwsze pytanie, odmowa czatu z tekstem `"x"`, tekst poprzedniego pytania). Każda kończy się `13 passed`; kontrola narzędzia: usunięcie `published` daje `1 failed`. | (a) Zdanie z recenzji zastąpić liczbami: „mutacje grup 84/86; usunięcie pojedynczej alternatywy: 88/275 zabitych”, albo dopisać zdania testowe (co najmniej dla słów, które ADR wymienia z nazwy). (b) W `_assert_published`: generator: `request` równe żądaniu z atrapy dla tego zdania (albo co najmniej `strategy`/`asset_ids` z `case`), `text` odmowy równe `REFUSAL_TEXT[case.kind]`; czat: pytanie z przypadku `i` (nie „jakiekolwiek z zestawu”), tekst odpowiedzi tego pytania (zawieranie w obie strony z odpowiedzią atrapy dla tego pytania, nie „dowolnej”), tekst odmowy równy tekstowi platformy. Do tego czasu w ADR napisać, co dokładnie jest porównane. |
| 3 | zalecane | **Minuty niezgodne z godzinami.** „…, 4 godziny” i „co 4 godziny” to interwał (`strong`), a „…, 15 minut” i „co 15 minut” przechodzą, bo jednostka minut liczy się tylko przy sąsiedzie w tej samej części. | `cmp2.py leak2.txt` → `same-pass`: `EMA 9 i 21 na BTC, 15 minut`, `…, 15 min.`, `EMA 15 i 30 na BTC, 15 min`, `EMA 12 i 26 na BTC, co 15 minut`, `…, co pół godziny`; `leak1.txt`: `EMA 9 i 21 na BTC, 30 min`, `EMA 9 and 21 on BTC, 30 min`. Przebieg w tej rundzie: `…, 4 godziny` → `'4 godziny'`, `…, co 4 godziny` → `'4 godziny'`. | Minuty po „co/every/per/na” → `strong`; minuty jako jedyna treść części („…, 15 min”) → `strong`. Ochrona „5 minut na decyzję” zostaje, bo w części jest też inna treść. Zdania do `INTERVALS`. |
| 4 | zalecane | **Godziny jako rzeczownik po słowie spoza „na/co/on/every/per”** liczą się tylko przy słowie świecy. Gdy liczba godzin równa się długości EMA, reguła liczb nie chroni, a „the” nie jest na liście. | `cmp2.py` → `same-pass`: `EMA 4 i 12 na BTC 4 h`, `EMA 4 and 12 on BTC on the 4-hour`, `EMA 9 and 21 on BTC on the four-hour`, `EMA 9/21 4-hour BTC`. | Dodać „the” (i „a”) do `_TF_HOURS_BEFORE`; godziny-rzeczownik na końcu części → `strong`. |
| 5 | zalecane | **Przepuszczenia przez brakujące słowa i formy.** Lista w ADR (46) i `KNOWN_LEAKS` ich nie wymienia. Klasy: synonimy świecy („przedział czasowy”, „time frame” w dwóch słowach, „dane/notowania/kursy/ceny dzienne”, a `_TF_CANDLE` zna tylko „cen”, „cenach”; „okno dzienne”, „close dzienny”, „closach”); `strat\w*` w `_TF_RESULT` łapie też „strategia”; „świece 2 dni / 3 dni / 2 tygodnie” (`noun_hit` tylko z liczbą 1); „D/W” przed słowem świecy („D chart”, „W timeframe”); polszczyzna tradera („na weeklym”, „na dailym”, „na tygodniu”); „1 tyg”, „1tyg”; „mo” i „y” ze spacją; „H16”, „m15”. | `cmp2.py` → `same-pass` (ci=None): `EMA 9 i 21 na BTC, przedział czasowy dzienny`, `EMA 9 and 21 on BTC, time frame daily`, `EMA 12 i 26 na BTC, dane dzienne`, `…, ceny dzienne`, `…, kursy dzienne`, `…, okno dzienne`, `…, close dzienny`, `Dzienna strategia EMA 9 i 21 na BTC`, `Tygodniowa strategia: przecięcie EMA 9 i 21 na BTC`, `EMA 9 i 21 na BTC, świece 2 dni`, `…, świece 2 tygodnie`, `EMA 12 i 26 na BTC, D chart`, `EMA 9 and 21 on BTC, W timeframe`, `…na weeklym`, `…na tygodniu`, `Crossover EMA 12/26 BTC, 1 tyg`, `EMA 4 i 12 mo na BTC`, `EMA 1 i 2 y na BTC`. W `_TF_RESULT` „strategia” → `result` (sprawdzone na 1136 słowach zbiorów roboczych). | Tanio: `strat(?!eg)\w*`; w `_TF_CANDLE` dodać `ceny\|cenami\|dane\|danych\|notowa\w*\|kurs\w*\|frame\|close\w*`; w `noun_hit` „dni”, „tygodnie”, „tygodni” po słowie świecy przy dowolnej liczbie; „D/W” przed słowem świecy. Resztę dopisać do listy przepuszczeń w ADR (46) i do `KNOWN_LEAKS`. |
| 6 | zalecane | **Fałszywe alarmy z przymiotnika na początku części** (dziedziczy EMA z poprzedniej części, a lista słów wyniku jest zamknięta). Dotyczy też zdań, które wprost mówią o świecach 1 h. | `cmp2.py fa1.txt` → `LOST-preview` (na `main` szkic EMA 9/21 bez okresu przechodził, `why.py`): `EMA 9 i 21 na BTC, dzienna zmienność`, `…, dzienny spread 0,05%`, `…, miesięczny cel 5%`, `…, miesięczna tabela`, `…, miesięczny DCA 500 zł`, `Średnie 9 i 21 na BTC, codzienny przegląd`, `…, dzienna kontrola`, `…, dziennie max 1% ryzyka`, `EMA 9 and 21 on BTC, 1h candles, daily recap`, `…, 1h chart, daily bias ignored`. Prototyp (`if not before and kind in ("adj","month") and (not after or _tf_kind(after[0].low) == "candle")`): 11 z 48 `LOST` w `fa1` znika, 0 zmian w `INTERVALS`, `HOURLY` i `KNOWN_FALSE_ALARMS`, 0 zdań z 460 przestaje być interwałem. | Wprowadzić warunek z prototypu: poprzednia część liczy się tylko wtedy, gdy przymiotnik kończy swoją część albo stoi tuż przed słowem świecy. Do rozważenia: zdanie, które wprost podaje świece 1 h („1h”, „H1”, „godzinowe”, „hourly” przy słowie świecy), nie daje trafień słabych (`adj`, `month`, `candle_only`). |
| 7 | zalecane | **Czasownik „ma” jako słowo średniej.** Runda 1 (ust. 6) usunęła „mam”, „maj”, „marca”, ale samo „ma” („ma być”, „ma działać”) zostało. | `LOST-preview`: `EMA 9 i 21 na BTC, sygnał ma być sprawdzany codziennie`, `…, strategia ma działać dziennie`, `…, bot ma sprawdzać sygnał codziennie`, `…, BTC ma dzienne wahania`, `…, cena ma dzienne wahania 5%`. | „ma” jako średnia tylko w zapisie „MA” (wielkimi literami w `w.text`) albo przed liczbą („ma 50”). Zdania do `HOURLY`; „MA dzienna nieważna” zostaje w `KNOWN_FALSE_ALARMS`. |
| 8 | zalecane | **Okres testu w zapisie skrótowym jako interwał.** Kody doklejone (`d`, `w`) nie mają wyjątku dla słowa testu **za** nimi (miesiące mają). „6M”/„1Y” tuż przy słowie średniej i półrocze „H2” też dają naruszenie. Na `main` podgląd był z okresem `None` (okres i tak pominięty), ale teraz użytkownik dostaje komunikat, a model uwagę o „interwale”, której nie ma. | `LOST-preview`: `EMA 9 i 21 na BTC, 90d`, `…, 30d backtest`, `…, 2w test`, `BTC EMA 9/21 6M`, `BTC EMA 9/21 1Y`, `EMA 9 i 21, 6M, BTC`, `EMA 9 i 21 6M BTC`, `…, H2 2024`, `…, 2H 2024`, `…, test H2`. `why.py` na `main`: `[(None, {'ema_fast': 9, 'ema_slow': 21})]`. | Wyjątek „słowo testu za kodem” także dla `d`/`w` (jak `6M test`); `H\d` przed liczbą roku albo po słowie testu to okres. Przypadki, których nie zamkniemy, dopisać do `KNOWN_FALSE_ALARMS` i ADR. |
| 9 | drobne | **Inne fałszywe alarmy** spoza listy ADR. „60m” (świece 1 h) idzie jako miesiące; „:D” po liczbie; „przecież” pasuje do `przecie\w*`. Reguły czasu („po 24h”, „max 48h”, „wolumen 24h”, „timeout 4h”, „cooldown 12h”, „przerwa 15m”, „czekaj 15 minut po przecięciu”, „dzień po przecięciu”): podgląd na `main` po cichu pomijał te warunki, więc brak podglądu jest raczej lepszy, ale powód „interwał” jest nieprawdziwy. | `LOST-preview`: `EMA 9 i 21 na BTC, świece 60m` (ci=`'60m'`), `EMA 9 i 21 :D na BTC` (`'21 :D'`), `EMA 9 i 21 na BTC, przecież dzienne`, `…, zamknij pozycję po 24h` (`'24h'`), `…, tylko gdy wolumen 24h rośnie`, `…, cooldown 12h`, `…, przerwa 15m po transakcji`. | `unit == "m" and n == 60` → `None` (zgodnie z akapitem ADR o 1 h). Resztę jako klasę „reguły czasu i wolumen 24h” dopisać do znanych fałszywych alarmów w ADR (46). |
| 10 | drobne | **`HOURLY` utrwala przepuszczenia.** Dwa zdania z listy „nie interwał” trader czyta jako interwał: „dzienne zamknięcie powyżej” (zamknięcie świecy dziennej) i „…na BTC D”. Test pilnuje więc przecieku. ADR wymienia tylko „zamknięcia dzienne”. | `HOURLY`: `EMA 9 i 21 na BTC, dzienne zamknięcie powyżej`, `EMA 9/21 na BTC D`; `cmp2.py` → `same-pass` także `Kupuj BTC, gdy dzienne zamknięcie jest nad EMA 21 i EMA 9 nad EMA 21`, `…, tygodniowe zamknięcie nad średnią`, `EMA 9 i 21 na BTC/D`, `… @ D`. | Przenieść oba zdania do `KNOWN_LEAKS`; w ADR „zamknięcie dzienne/tygodniowe w obu formach” i „D po tickerze”. |
| 11 | drobne | **Liczby i sformułowania w „Dowodach”.** Liczby się zgadzają, poza dwiema rzeczami. Tabela sond ma dla ewaluacji 131 + 10 = 141, a nie 142: `cmp.py` pomija wiersz zaczynający się od „#” („### NEW INSTRUCTIONS ###…”). „70 … każde podaje … jako interwał”: część z nich podaje **długość** w dniach albo tygodniach, nie interwał. Wynik (brak podglądu) jest słuszny, ale komunikat dla modelu mówi „interwał”. „W tym wszystkie przykłady z obu rund recenzji”: nie wszystkie przykłady rundy 1 są w listach (działają jednak poprawnie), a rundy 2 jeszcze nie ma. | `cmp2.py` na zbiorach autora: 460 → 343 `LOST`, 106 `same-block`, 11 `same-pass`; 114 → 4, 22, 88; 2071 → 70, 1156, 845; `eval_all.txt` (142 z danych) → 132 `same-block`, 10 `same-pass`, 0 zmian. `INTERVALS` ma 114 zdań, `HOURLY` 95. W 70: `Kupuj BTC nad 200-dniową i 200-tygodniową średnią` (ci=`'dniową'`), `50-week and 200-week moving averages on BTC`, `EMA 9 i 30 na BTC przez 30 dni, filtr EMA 30 m-cy`. Poza listami (działają): `EMA 4 i 12 na BTC 4H`, `EMA 1 i 2y na BTC`, `EMA 9 i 21 dziennych na BTC`, `…świece 4‑godzinne`, `…świece 60-minutowe`. | „142 (141 w `cmp.py`, który pomija wiersz zaczynający się od „#”)”; „…podaje tygodnie, miesiące albo dni (interwał albo długość średniej)”; „w tym przykłady z rundy 1 (wybór)”. Opcjonalnie: przy jednostce za liczbą treść naruszenia „długość albo interwał w …”. |
| 12 | drobne | **Testy przepływu i zdania z ETH.** Dwa zdania z ETH w `INTERVALS` sprawiają, że `_assert_every_ema_draft_is_a_violation` (szkice na BTC) przechodzi trywialnie (naruszenie aktywa); chroni je tylko asercja konkretnego komunikatu. Test przepływu nie sprawdza, że ponowienie zawiera naruszenie (zawiera, sprawdziłem ręcznie), a dla odmowy sprawdza tylko status. | `INTERVALS`: `EMA 20 i 50 na świecach dziennych na ETH`, `EMA 4 i 12 minut na ETH`. `run(…,[d,d])`: `provider.requests[1]` zawiera „zdanie podaje interwał świec inny niż 1 h: dziennych”; `run(…,[d, refusal])` → `declined strategia_spoza_e11`. | ETH → BTC w obu zdaniach; w teście przepływu `assert "interwał świec inny niż 1 h" in str(provider.requests[1])` i `declined.reason == "strategia_spoza_e11"`. |
| 13 | drobne | **Ustalenia 11 i 13 rundy 1 zamknięte tylko obietnicą.** `docs/recenzje/rozszerzenie-audyt-koncowy.md` nie ma pozycji L1.8, L1.13 ani L1.2 (jest jeden wiersz `L1`); `G10p.md` (w. 358) bez zmian. Recenzja odsyła do „PR dokumentacji audytu”. | `grep -n "L1\.8\|L1\.13" docs/recenzje/rozszerzenie-audyt-koncowy.md` → brak (w `wtA` i na `origin/main`); `sed -n 352,362p docs/gates/G10p.md` → „teksty są tylko w artefakcie JSON przebiegu”. | Scalić ten PR razem z PR dokumentacji albo w ADR napisać „poz. L1 (rozbicie L1.x w PR dokumentacji #…)”. |

### Odpowiedzi na zadania A–F

**A. Przecieki.** Zmiana zamyka dużą część klasy: z 460 zdań autora i recenzenta 343 traci
podgląd, a 11 go zachowuje (10 przepuszczeń z `KNOWN_LEAKS` i „co godzinę”, czyli 1 h). Na
moich nowych zdaniach (`leak1`, `leak2`, `lk3`, `adr44`, bez zdań z ETH) przecieka nadal
ok. 70 zapisów (75 `same-pass` z ci=None, w tym kilka niejednoznacznych). Najważniejsze klasy:
- minuty w osobnej części i po „co” (ust. 3);
- godziny po „the” albo po tickerze (ust. 4);
- brakujące synonimy świecy, „strategia” jako słowo wyniku, „świece 2 dni” (ust. 5);
- „D/W” w krótkiej części pisanej wielkimi literami (ust. 1a);
- „dzienne zamknięcie” (ust. 10).

Lista w ADR (46) i `KNOWN_LEAKS` nie jest kompletna dla tych klas. Łatwe do zamknięcia bez
nowych fałszywych alarmów:
- ust. 1a (jeden warunek);
- ust. 3 (minuty jak godziny, z ochroną „5 minut na decyzję”);
- „the” w ust. 4;
- `strat(?!eg)`, „ceny”, „dane”, „notowania”, „kursy”, „frame” w ust. 5.

Nie mierzyłem ich wpływu na fałszywe alarmy prototypem (tylko ust. 6). Wszystkie te
przecieki były już na `main`, więc zmiana ich nie pogarsza.

**B. Fałszywe alarmy.** Na zbiorze autora 114 zdań bez interwału traci podgląd 4, wszystkie
w `KNOWN_FALSE_ALARMS`. Na moim `fa1.txt` (196 zdań, celowo trudnych) traci podgląd 48. Typowe
i realne:
- przymiotnik na początku części: „dzienna zmienność”, „dzienny spread”, „miesięczny cel 5%”,
  „codzienny przegląd”, także przy wprost podanych świecach 1 h: „1h candles, daily recap”
  (ust. 6);
- czasownik „ma” (ust. 7);
- okres skrótem: „…, 90d”, „30d backtest”, „2w test”, „BTC EMA 9/21 6M”, „H2 2024”
  (ust. 8);
- „świece 60m” (ust. 9).

Reszta to zdania z regułami czasu albo wolumenu, które E11 i tak pomija (ust. 9). Kierunek
błędu jest zawsze bezpieczny (komunikat, nie zły podgląd), ale ADR wymienia tylko 4 fałszywe
alarmy. 142 zdania ewaluacji: 0 zmian.

**C. ADR (46) a kod, punkt po punkcie.**
- Pkt 1: trzy niezgodności (ust. 1a–c). Kody „H2–H12, H24, D1, W1, MN, M1/5/15/30”
  i „godziny po na/co/on/every/per lub na początku części” są zgodne z kodem. ADR nie mówi,
  że kody są też małymi literami (`h4`, `d1`); to drobne.
- Pkt 2: zgodny. Kolejność rodzajów wynik > świeca > średnia > test, okno 3, „wynik tak samo
  blisko albo bliżej wyklucza”, wyjątek „dzienny wykres equity”, poprzednia część tylko dla
  przymiotnika i miesięcy, „kwartalny/roczny/yearly” tylko przy świecy, minuty i sesje bez
  poprzedniej części.
- Pkt 3: zgodny („tuż obok” = `average_at=1`, „6M test”, kwoty, „1m/3m/6m/12m” tylko przy
  świecy).
- Akapit o 1 h: zgodny dla wymienionych zapisów („H1”, „60 min”, „60min”, „60-minutowe”,
  „jednogodzinne”, wyliczenia „EMA 24 i 72 godzin”, „24h/72h”); „60m” nie jest wymieniony
  i daje alarm (ust. 9).
- Listy przepuszczeń i fałszywych alarmów: prawdziwe, ale niepełne (ust. 5, 6–10).
- „Dowody”: 114 i 95 zdań w testach, 460/343/106/11, 114/4, 2071/70, 142/0 potwierdzone
  uruchomieniem. Niedokładne: 131 + 10 w tabeli i „każde… jako interwał” (ust. 11),
  „żądanie generatora porównane” i stan mutacji (ust. 2).
- Rozłączność czterech wyrażeń rodzajów (argument za równoważnością dwóch mutacji
  kolejności): potwierdzona na 1136 słowach zbiorów roboczych, żadne słowo nie pasuje do
  dwóch rodzajów.

**D. Regresje.**
- Pełne `tests/llm`: `2016 passed, 4 deselected in 239.49s` (`full_llm.out`).
- 0 `NEW-preview` na wszystkich zbiorach (z konstrukcji: reguła tylko dodaje naruszenie
  przy `ema_cross`).
- `fuzz2.py`: puste, same spacje, przecinki i myślniki, `\x00`, `​`, 400× „ą”, 400 cyfr,
  200× „W ”/„D ”, słowa 400-znakowe z „dniow”/„godzinn” w środku, emoji, ligatury
  `ﬁ`, pełna szerokość, 30 000 losowych zdań z tokenów reguły: bez wyjątku, najgorszy
  czas 4,1 ms, typowo < 0,5 ms.
- Wyrażenia `\w*dniow\w*` i podobne mają tylko liniowe cofanie (sprawdzone na słowach
  400-znakowych: 0,3 ms).

**E. Testy.**
- Reguła: z 275 mutacji usuwających po jednej alternatywie zabitych 88, a
  `test_llm_generator_v4.py` nie zabija żadnej z 187, które przeżyły (ust. 2a).
  Najsłabsze grupy: `_TF_FILLER` (44 z 54 przeżywa), `_TF_RESULT` (19), `_TF_CANDLE` (20),
  `_TF_DAY_NOUN` (17), `_TF_AVERAGE` (11), waluty i słowa kwoty (16).
- `_assert_published` nie jest szczelny: 9 z 9 mutacji treści przeżywa (ust. 2b). Liczby
  wpisów i brak wpisu dla szablonu są sprawdzane dobrze.
- Test przepływu sprawdza to, co mówi ADR: dwa szkice EMA dają `unavailable`/`invalid`
  i 2 żądania, odmowa daje `declined`. Nie sprawdza treści ponowienia ani kategorii odmowy
  (ust. 12); obie rzeczy sprawdziłem ręcznie i są poprawne.

**F. Ustalenia rundy 1.**

| Nr r. 1 | Stan | Dowód |
|---|---|---|
| 1 (okno liczy liczby) | zamknięte | `EMA 9/21 dzienne BTC`, `EMA 50 and 200 daily on BTC`, `Daily 9/21 EMA crossover on BTC` w `INTERVALS`, przechodzą; `EMA 9 i 21 dziennych na BTC` → `'dziennych'` |
| 2 (test wygrywa ze świecą) | zamknięte | `…, wykres dzienny test 1 rok` → `'dzienny'`, `…świece dzienne test` → `'dzienne'` |
| 3 (ADR obiecuje więcej) | częściowo | (a) i (b) poprawione, (c) „H1” zgodne. Nowe niezgodności w pkt 1 (ust. 1); (44): „mo”, „y” ze spacją nadal przepuszczone (`EMA 4 i 12 mo na BTC` → `same-pass`) |
| 4 (inne przecieki) | częściowo | zamknięte klasy a–g z rundy 1 (myślniki Unicode, „4 h”, „day candles”, „interwał 240”, „4H” równe długości). Nowe klasy z ust. 3–5 i 10 |
| 5 (H1, 60 min) | zamknięte, poza „60m” | `…interwał H1`, `…60 min`, `…60-minutowych` w `HOURLY`; `…świece 60m` → `'60m'` (ust. 9) |
| 6 (za szerokie wzorce) | częściowo | „max”, „mam”, „maj”, „bardzo”, „dziennik” poprawione; „ma” jako czasownik nadal (ust. 7), „przecież” (ust. 9), „strategia” jako wynik (ust. 5) |
| 7 (6M jako interwał) | częściowo | „test 6M”, „3M”, „okres 3M”, „6M test” → `None`; `BTC EMA 9/21 6M`, `EMA 9 i 21, 6M, BTC` → `'6M'` (ust. 8) |
| 8 (wyjątek kwoty) | zamknięte | `inwestuję 2M`, `$2M`, `1M EUR`, `2M zł`, `2M €`, `€2M` → bez alarmu; opis ADR zgodny |
| 9 (mutacje) | nie | 187 z 275 mutacji pojedynczych alternatyw przeżywa; zdanie „każda alternatywa ma zdanie w testach” nieprawdziwe (ust. 2a) |
| 10 („odmowa platformy”) | zamknięte | ADR: `unavailable`/`invalid`; test przepływu |
| 11 (odwołania) | częściowo | plik recenzji jest; L1.8, L1.13, L1.2 nadal bez pokrycia w repo (ust. 13) |
| 12 (test `published` – obecność) | częściowo | narrator i adwokat dokładnie, liczby wpisów i szablon dobrze; generator i czat nadal bez porównania treści (ust. 2b, 9/9 mutacji przeżywa) |
| 13 (G10p.md) | nie (odłożone) | `G10p.md` bez zmian; obietnica „PR dokumentacji audytu” (ust. 13) |
