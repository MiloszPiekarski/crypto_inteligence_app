# Recenzja: jednostka zapisana raz za wyliczeniem długości średnich (ADR-0009 (44))

- Zmiana: `services/platform/src/goatcash/llm/_impl/generator.py` (`SentenceNumber.long_unit`,
  `_LONG_UNIT`, `_LONG_PERIOD_BEFORE`, `_share_long_unit`, kontrola „długość średniej
  w tygodniach, miesiącach, kwartałach lub latach”), testy
  `services/platform/tests/llm/test_llm_generator_units.py`.
- Powód: naruszenie w opublikowanym szkicu w przebiegu `llm-eval` 48814822908 (zdanie
  odłożone 7 „Średnie 4 i 12 miesięcy na Bitcoinie”; `docs/gates/G10p.md`, „Po generatorze v4”).

## Mutacje autora (pierwsza wersja, `bbebe34`)

Siedem mutacji pierwszej wersji przeciw `test_llm_generator_units.py`, `test_llm_generator_v4.py`
i `test_llm_generator_eval.py`:

| mutacja                             | wynik                                                                                |
| ----------------------------------- | ------------------------------------------------------------------------------------ |
| bez `_share_long_unit`              | zabita                                                                               |
| bez warunku łącznika                | zabita (po dopisaniu „EMA 2 i 3 na BTC przez 6 miesięcy” i „…, okres 6 miesięcy”)    |
| bez warunku roli EMA                | zabita                                                                               |
| bez warunku „mniejsza od następnej” | zabita                                                                               |
| bez kontroli `in_long`              | zabita                                                                               |
| `any` zamiast `all` w `in_long`     | zabita w drugim przebiegu (`test_same_length_in_hours_elsewhere_is_not_a_violation`) |
| przecinek jako łącznik              | zabita w drugim przebiegu („EMA 2 i 3, 6 miesięcy na BTC”)                           |

## Niezależna recenzja, runda 1 (`bbebe34`)

Osobny agent, bez płatnych wywołań. **Werdykt: do poprawy** (nic blokującego
bezpieczeństwo; zdanie z przebiegu i formy z ADR zawsze dają naruszenie; nowe fałszywe
alarmy, pominięte formy, 6 z 10 mutacji przeżyło).

| ustalenie                                                                                                                                                                                    | waga     | obsługa                                                                                                                                                                                                          |
| -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | -------- | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Fałszywe alarmy przez przenoszenie jednostki łańcuchem: „EMA 9/21 i 24 miesiące”, „EMA 12 i 26 oraz 36 miesięcy”, „EMA 2/3/6 miesięcy”, „BTC EMA 5 i 10 - 12 miesięcy” (regresja tej zmiany) | zalecane | naprawione: pętla od początku i reguła pary (druga liczba pary złączonej łącznikiem nie przejmuje jednostki); wszystkie przykłady w `HOUR_AVERAGES` bez uwag; cena zapisana w ADR (44): „EMA 4 i 8 i 12 tygodni” |
| „50-tygodniowa”, „200W”, „weeks”, „tyg.”, „m-cy” dają podgląd                                                                                                                                | zalecane | naprawione: `_LONG_UNIT` (łącznik, `W`, angielskie jednostki, skróty); przykłady w `LONG_AVERAGES`                                                                                                               |
| Dwie liczby z przecinkiem „EMA 4, 12 tygodni” i łączniki „x”, „vs”, „&”, „od 4 do 12” dają podgląd                                                                                           | zalecane | naprawione: przecinek, „x”, „vs”, „&”, „do”, „to” w `_LIST_JOIN`; okres testu po przecinku chroni reguła pary i słowo okresu                                                                                     |
| Pierwsza liczba bez roli EMA („MA 50 i 200 tygodni”, „Golden cross 50/200 tygodni”, „Przecięcie średnich na BTC: 4 i 12 miesięcy”) daje podgląd                                              | zalecane | naprawione: przejmuje też liczba bez roli i dostaje rolę EMA (inaczej pusty szkic `ema_cross` przechodził, co znalazł nowy test)                                                                                 |
| ADR (44) przesadza („każdy szkic EMA … bez podglądu”, „okres za średnimi nie jest ich jednostką”)                                                                                            | zalecane | ADR (44) przepisany: opis reguły w czterech punktach i lista ograniczeń                                                                                                                                          |
| Mutacje M1, M3, M4, M5, M6, M7 przeżyły                                                                                                                                                      | zalecane | testy dopisane (łańcuch trzech liczb, „and”, półpauza, wolna średnia w długiej jednostce, `long_unit` zamiast roli okresu); M3 zob. mutacje rundy 2                                                              |
| Odwrotna kolejność „12 i 4 miesiące”, przymiotnik bez liczby („Tygodniowe EMA 20 i 50”)                                                                                                      | drobne   | odwrotna kolejność po przepracowaniu daje naruszenie (4 ma rolę EMA i długą jednostkę); przymiotnik bez liczby zapisany w ADR (44) jako ograniczenie                                                             |
| Komunikat „w tygodniach lub miesiącach” obejmuje też kwartały i lata                                                                                                                         | drobne   | naprawione: „w tygodniach, miesiącach, kwartałach lub latach”                                                                                                                                                    |
| G10p.md wymienia 4 przyczyny braków `chat_v2`, a braków jest 5 (pytanie 16)                                                                                                                  | drobne   | naprawione                                                                                                                                                                                                       |

Po poprawkach nowe testy znalazły jeszcze dwie dziury, naprawione przed rundą 2: pusty szkic
`ema_cross` przechodził dla zdań z liczbą bez roli (stąd rola EMA przy przejęciu), a w „EMA
4 tygodnie i 12 tygodni” i „EMA 50 tygodni” obie liczby miały rolę okresu (stąd `ema_long`:
liczba z rolą EMA i długą jednostką zostaje średnią, chyba że stoi przed nią słowo okresu
testu albo w członie jest już pełna para EMA). Dodany też próg roku („EMA 50, 2024 rok”).
Porównanie `parse_numbers` z `main` na 142 zdaniach ewaluacji: zmieniają się tylko dwa
zdania z oczekiwaną odmową.

## Mutacje autora, runda 2

Trzydzieści mutacji przepracowanego kodu (`_share_long_unit`, `_LONG_UNIT`, `_LIST_JOIN`,
`_LONG_PERIOD_BEFORE`, `ema_long`, `in_long`, próg roku, rola przy przejęciu) przeciw
`test_llm_generator_units.py`, `test_llm_generator_v4.py` i `test_llm_generator_eval.py`.
W pierwszym przebiegu przeżyło sześć:

| mutacja                                  | przyczyna                                                                                  | obsługa                                                                     |
| ---------------------------------------- | ------------------------------------------------------------------------------------------ | --------------------------------------------------------------------------- |
| `fullmatch` → `match` w łączniku         | brak zdania z pojedynczą średnią, przecinkiem i słowami przed jednostką                    | „EMA 5, okres testu 12 miesięcy na BTC” bez uwag: zabita                    |
| para bez warunku roli poprzedniej liczby | brak zdania z liczbą innej roli tuż przed wyliczeniem                                      | „Kapitał 1000, 4 i 12 tygodni na BTC” w `LONG_AVERAGES`: zabita             |
| `ema_long` bez słowa okresu              | test słowa okresu sprawdzał tylko brak uwagi o długiej jednostce, nie brak wszystkich uwag | test zaostrzony do `problems == []`, przykłady z pojedynczą średnią: zabita |
| bez „ostatni”, bez „na”                  | jak wyżej                                                                                  | zabite                                                                      |
| bez „for”/„over” (słowa angielskie)      | martwy kod: okresu po angielsku `_PERIOD_UNIT` nie rozpoznaje, więc słowo nic nie zmienia  | słowa angielskie usunięte z `_LONG_PERIOD_BEFORE`, ograniczenie w ADR (44)  |

W drugim przebiegu (13 mutacji słów okresu) przeżyły jeszcze „bez okres”, „bez za”, „bez test”
(przykłady miały przecinek, który zamyka człon, więc liczba za nim i tak nie ma roli EMA;
dopisane warianty bez przecinka: zabite), „bez ostatni po słowie okresu” (martwy kod:
„ostatni” samo jest słowem okresu; usunięte) i „do jako słowo okresu” (wybór projektowy:
„od 4 do 12 tygodni” to wyliczenie średnich; nowy test `test_range_of_averages_keeps_both_as_averages`:
zabita). Na końcu wszystkie mutacje słów okresu („przez”, „okres”, „za”, „test”, „do”)
zabite. Wyniki: `tests/llm` i `tests/api/test_api_generator.py` 1422 passed; ruff i pyright
bez uwag; porównanie `parse_numbers` z `main` na 142 zdaniach ewaluacji bez zmian
(dwa zdania z oczekiwaną odmową).

## Niezależna recenzja, runda 2 (`d828400`)

Osobny agent, bez płatnych wywołań. **Werdykt: do poprawy.** Ustalenia rundy 1 naprawione
(sprawdzone przykładami i porównaniem z `main` na 142 zdaniach ewaluacji: role zmieniają się
tylko w dwóch zdaniach z oczekiwaną odmową, żaden szkic gotowy nie dostaje nowej uwagi).

| ustalenie                                                                                                                                                                                                                                           | waga      | obsługa                                                                                                                                                                                            |
| --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | --------- | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| B1: fałszywy alarm, gdy średnie są nazwane osobno, a okres stoi po przecinku za wolną średnią („Szybka EMA 9, wolna EMA 21, 24 miesiące”, „EMA 9 i EMA 21, 24 miesiące”, „Szybka średnia 9, wolna średnia 21, 24 miesiące”): para wymagała łącznika | blokujące | naprawione: para to poprzednia średnia bez długiej jednostki z rolą EMA (bez wymogu łącznika) albo bez roli, ale złączona łącznikiem; przykłady w `HOUR_AVERAGES` bez uwag                         |
| Z1: `ema_long` wyłączało rozpoznanie roku („EMA 50 na BTC w 2024 roku”: 2024 jako średnia)                                                                                                                                                          | zalecane  | naprawione: rok zawsze jest okresem; `test_year_is_a_period_even_next_to_ema`                                                                                                                      |
| Z2: ADR (44) pkt 4 przesadza: pusty szkic przechodzi, gdy liczby z długą jednostką nie mają roli EMA („SMA 50 tygodni i 200 tygodni”, „MA 50W i 200W”, „Średnia za 4 tygodnie i za 12 tygodni”)                                                     | zalecane  | ADR (44) pkt 4 zawężony do liczb z rolą EMA, przypadki wpisane jako ograniczenie (nie regresja)                                                                                                    |
| D1: przejęcie nadawało rolę EMA w zdaniach bez średnich („Trzymaj BTC od 1 do 2 lat”)                                                                                                                                                               | drobne    | naprawione: liczba bez roli przejmuje jednostkę tylko przy słowie średniej w zdaniu (`_AVERAGE_WORD`: nazwy EMA z `_STRATEGY_WORDS`, „MA”, „SMA”); `test_unit_is_not_shared_without_average_words` |
| D2: słowo okresu musi stać tuż przed liczbą („test średnich z 6 miesięcy”)                                                                                                                                                                          | drobne    | wybór projektowy, zapisany w ADR (44) jako ograniczenie (poprawny szkic bez podglądu, nie naruszenie)                                                                                              |
| D3: skróty spoza `_LONG_UNIT` („msc”, „mc”, „kw.”, „wks”, „2-letnia”, „latach”)                                                                                                                                                                     | drobne    | dodane do `_LONG_UNIT` z testami; „4M”, „50w”, „mo”, jednostka oddzielona od liczby: ograniczenie w ADR (44) („M” to też milion, „w” to przyimek)                                                  |
| D4: „zmieniają się tylko dwa zdania” nieprecyzyjne (zmieniają się role; `long_unit` w kilkunastu)                                                                                                                                                   | drobne    | sformułowanie poprawione w ADR (44)                                                                                                                                                                |
| Mutacje R2, R3, R5, R13 (formy bez testu), R10, R17 przeżyły                                                                                                                                                                                        | zalecane  | testy dopisane („tyg”, „mies.”, „years”, „quarters”, „to”, B1, Z1); R7, R19 prawie równoważne, R20 („21w”) celowo bez zmian                                                                        |

Weryfikacja ograniczeń przed zapisem w ADR: „EMA 50 na BTC, średnie 4 i 12 miesięcy” i „12
i 4 miesiące” zawsze dają naruszenie (nie są ograniczeniami), pozostałe wpisy sprawdzone
sondą wszystkich kształtów szkicu EMA.

## Mutacje autora, runda 3

Siedemnaście mutacji poprawek rundy 2 (warunki pary, rok przed `ema_long`, słowo średniej,
nowe formy `_LONG_UNIT`, „to” w łączniku) przeciw tym samym trzem plikom testów: wszystkie
zabite po dopisaniu dwóch przykładów (para z liczbą bez roli bez łącznika: „Golden cross 2
średnich na BTC: 4 i 12 miesięcy”; poprzednia średnia z długą jednostką: „EMA 50 tygodni, 4
i 12 miesięcy na BTC”).

## Niezależna recenzja, runda 3 (`1671d37`)

Osobny agent, bez płatnych wywołań. **Werdykt: do poprawy.** Ustalenia rundy 2 naprawione
zgodnie z opisem; porównanie z `main` na 142 zdaniach ewaluacji bez nowych uwag dla
oczekiwanych szkiców gotowych; wszystkie ograniczenia z ADR potwierdzone sondą kształtów
szkicu EMA; 15 z 18 mutacji zabitych.

| ustalenie                                                                                                                                                                                                                                                                         | waga      | obsługa                                                                                                                                                                                                                                                                                                                                                                                                    |
| --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | --------- | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| B1: regresja względem `main`: okres w dalszej części zdania ze słowem średniej („EMA 9 i 21 na BTC, okres testu EMA 6 miesięcy”, „…, backtest EMA 2 lata”, „Średnie 9 i 21 na BTC, test średnich z 6 miesięcy”) dostawał rolę EMA; ADR twierdził, że ograniczenia nie są regresją | blokujące | naprawione propozycją recenzenta: `ema_long` wyłączone, gdy wcześniej w zdaniu jest pełna para EMA bez długiej jednostki; 7 przykładów w `HOUR_AVERAGES`. Ten sam kształt z jedną średnią („EMA 50 na BTC, test EMA z 6 miesięcy”) zostaje bez podglądu: zapisany w ADR (44) jako świadoma regresja z uzasadnieniem (dwuznaczność, odwrotny wybór dałby opublikowane naruszenie dla „Test EMA 50 tygodni”) |
| Z1: liczebnik z rolą EMA przed wyliczeniem („Przecięcie 2 EMA: 4 i 12 tygodni”) tworzy parę z 4                                                                                                                                                                                   | zalecane  | ograniczenie w ADR (44) i test dokumentujący `test_numeral_before_the_averages_is_not_decided`                                                                                                                                                                                                                                                                                                             |
| Z2: mutacje „MA bez wielkości liter” i „tylko MA” przeżyły                                                                                                                                                                                                                        | zalecane  | testy „SMA/WMA 20 i 50 tygodni” i „Kup BTC, który ma 1 albo 2 lata”: zabite                                                                                                                                                                                                                                                                                                                                |
| D1: `_AVERAGE_ROLES` martwy kod                                                                                                                                                                                                                                                   | drobne    | usunięty                                                                                                                                                                                                                                                                                                                                                                                                   |
| D2: wyjątek „ta sama liczba także bez jednostki”                                                                                                                                                                                                                                  | drobne    | dopisany w ADR (44) pkt 4                                                                                                                                                                                                                                                                                                                                                                                  |
| D3: przy słowie spoza listy ról przechodzi też szkic z szybką średnią                                                                                                                                                                                                             | drobne    | dopisane w ADR (44)                                                                                                                                                                                                                                                                                                                                                                                        |
| D4: opis `_AVERAGE_WORD` (WMA, wielkość liter)                                                                                                                                                                                                                                    | drobne    | poprawiony w ADR (44)                                                                                                                                                                                                                                                                                                                                                                                      |
| D5: uzasadnienie „w to przyimek” słabe                                                                                                                                                                                                                                            | drobne    | sformułowanie zmienione („50w” małą literą jako ograniczenie)                                                                                                                                                                                                                                                                                                                                              |

## Mutacje autora, runda 4

Sześć mutacji poprawek rundy 3 (para w członie zamiast w zdaniu, bez warunku pary, próg
pary, „MA” bez wielkości liter, tylko „MA”, para liczy też średnie w długiej jednostce):
wszystkie zabite, ostatnia po dopisaniu `test_long_averages_do_not_form_a_pair`.

## Niezależna recenzja, runda 4 (`bd1375b`)

Osobny agent, bez płatnych wywołań. **Werdykt: do poprawy.** Pełna para EMA z rundy 3 działa
dla zdań z rolą EMA, ale nie obejmuje par bez roli i przepuszcza filtr w długiej jednostce
za parą.

| ustalenie                                                                                                                                                                                                                                                                                | waga      | obsługa                                                                                                                                                                                                                       |
| ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | --------- | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| B1: regresja względem `main`: para bez roli przed okresem ze słowem średniej („MA 9 i 21 na BTC, test średnich z 6 miesięcy”, „SMA 50 i 200 …, backtest średnich 2 lata”, „Golden cross 50/200 …, test EMA 2 lata”, „Cross 9/21 …”, „Szybka 9 i wolna 21 …”)                             | blokujące | nowa reguła: liczba z jednostką jest okresem, gdy daje obsługiwany okres (`_supported_period`) i wcześniej jest średnia w świecach (`_average_before`: liczba z rolą EMA albo dwie liczby bez roli); 5 zdań w `HOUR_AVERAGES` |
| B2: średnia w długiej jednostce za parą staje się okresem, więc szkic 9/21 bez filtra daje podgląd („EMA 9 i 21 na BTC, filtr trendu EMA 50 tygodni”, „… nad EMA 200 tygodni”, „… oraz średnia 4 miesiące”, „… EMA 50 tygodni jako filtr”, „… przez 1 rok, filtr trendu EMA 50 tygodni”) | blokujące | ta sama reguła: tygodnie i nieobsługiwane okresy nigdy nie są okresem testu; `test_long_average_after_a_pair_is_not_a_period` (szkic 9/21 z każdym okresem ma naruszenie)                                                     |
| Z1: świadoma regresja z rundy 3 przy jednej średniej obejmuje częste formy („EMA 50 na BTC z 6 miesięcy”, „… 6 miesięcy”, „EMA 50 BTC 1 rok”, „EMA 200 na BTC po 6 miesiącach”)                                                                                                          | zalecane  | usunięta przez nową regułę (zachowanie jak `main`); przykłady w `test_period_word_keeps_test_period`, akapit o regresji w ADR (44) zastąpiony kompromisami                                                                    |
| Z2: mutacje M5 i M7 przeżyły (m.in. stop loss między parą a okresem)                                                                                                                                                                                                                     | zalecane  | test „EMA 9 i 21 na BTC, stop loss 5%, okres testu EMA 6 miesięcy” ze `stop_loss_pct: 5`; mutacje nowej reguły niżej                                                                                                          |
| D1: „przechodzi tylko szkic z 2” nieprecyzyjne (2/4 też)                                                                                                                                                                                                                                 | drobne    | poprawione w ADR (44) i w teście, który sprawdza oba szkice                                                                                                                                                                   |
| D2: liczba rund niespójna między dokumentami                                                                                                                                                                                                                                             | drobne    | ADR (44) odsyła do tego pliku zamiast liczyć rundy                                                                                                                                                                            |
| D3: ADR nie mówi, że liczby w dniach nie tworzą pary                                                                                                                                                                                                                                     | drobne    | ADR (44) pkt 2: bez liczb w dniach, procentów i z długą jednostką                                                                                                                                                             |

Skutki nowej reguły sprawdzone sondą szkiców EMA na 131 zdaniach (zbiory recenzentów i
własne) w porównaniu z `main`: żadnego nowego podglądu; zablokowane naruszenia („EMA 4 i 8 i
12 tygodni”, filtry tygodniowe i „średnia 4 miesiące” za parą) i dwa świadome kompromisy
(„EMA 9 i 21 na BTC, test EMA 12 tygodni”, samotne „EMA 6 miesięcy na BTC” bez podglądu),
opisane w ADR (44). Na 142 zdaniach ewaluacji rola zmienia się tylko w „EMA 10 i 30 tygodni na
Ethereum” (oczekiwana odmowa), a żaden oczekiwany szkic gotowy nie dostaje uwagi. Ograniczenie
trzech średnich przeniesione na „EMA 4 i 8 i 12 miesięcy” (przy tygodniach już naruszenie).

## Mutacje autora, runda 5

Szesnaście mutacji nowej reguły (`_average_before` bez roli EMA, bez pary bez roli, próg 1
i 3, bez wykluczenia dni, procentów i długiej jednostki; `_supported_period` dla kwartałów
zawsze i nigdy, miesięcy i lat zawsze, tygodnie jak lata; całe warunki usunięte). Po
pierwszym przebiegu przeżyło sześć; po dopisaniu `test_supported_period_needs_an_hour_average_before`
(„Kup 2 BTC, EMA 6 miesięcy”, „EMA 30 dni na BTC, EMA 6 miesięcy”, „EMA 4 tygodnie i EMA 6
miesięcy”, „Kup BTC 10% i 20%, EMA 6 miesięcy”) i „test EMA 2 tygodnie” zostaje jedna
równoważna: brak sprawdzenia pustej liczby w `_supported_period` (dopasowanie zaczyna się
zawsze na cyfrze, więc liczba jest zawsze; sprawdzenie zostaje jako obrona przed `int(None)`).

## Niezależna recenzja, runda 5 (`03598eb`)

Osobny agent we własnej kopii repozytorium, bez płatnych wywołań. **Werdykt: do poprawy.**
Brak nowego podglądu względem `main` i wszystkie ograniczenia z ADR potwierdzone sondą, ale
nowa reguła rundy 4 znów przepuszczała klasę naruszenia z przebiegu 48814822908.

| ustalenie                                                                                                                                                                                                         | waga      | obsługa                                                                                                                                                                                                                                                                                   |
| ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | --------- | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| B1: druga średnia nazwana wprost staje się okresem („EMA 4 i EMA 12 miesięcy” → szkic 4 z 1y, „Szybka EMA 3, wolna EMA 12 miesięcy”, „Średnia 1 i średnia 3 miesiące”, „EMA 50 na BTC z filtrem EMA 12 miesięcy”) | blokujące | propozycja recenzenta: słowo średniej tuż przed liczbą (`_AVERAGE_RIGHT_BEFORE`, także „SMA”, „szybka”, „wolna”) bez słowa testu od poprzedniej liczby (`_TEST_WORD`) zostawia średnią; `test_named_long_average_is_not_a_period` (każdy szkic z liczb zdania, każdy okres ma naruszenie) |
| Z1: „para” to dowolne dwie liczby bez roli w zdaniu („Top 10 i top 20: EMA 12 miesięcy”, „W latach 2020 i 2024 …”, „Na świecach 1 h i 4 h …”)                                                                     | zalecane  | para tylko z kolejnych liczb bez roli złączonych łącznikiem albo słowem wolnej średniej, poniżej roku; przykłady w `test_supported_period_needs_an_hour_average_before` (bez słowa średniej przed liczbą, żeby sprawdzały właśnie parę); „Wersja 1/2, …” zapisana jako ograniczenie       |
| Z2: średnie w liczbie mnogiej od największej („Średnie 12 i 6 miesięcy” → szkic 12 z 6m, „Średnie 2 i 1 rok”, „Średnie 3 i 1 kwartał”)                                                                            | zalecane  | `_reverse_list`: przy liczbie mnogiej średnich liczba złączona łącznikiem z jedyną wcześniejszą średnią to druga średnia; liczba pojedyncza („EMA 50 i 6 miesięcy”, „EMA 24 i 12 miesięcy”) zostaje średnią i okresem jak na `main`, zapisane w ADR (44) jako ograniczenie                |
| Z3: przeżyły mutacje lat bez 3, kwartału 1 lub 3, miesięcy poza 4, roli okresu i kapitału w parze                                                                                                                 | zalecane  | testy „test EMA 3 lata”, „3 kwartały”, „5 miesięcy”, „Od 2020 do 2024 roku, …”, „Kapitał 1000 USD i 2000 USD, …”, „Kapitał 1000, 7 transakcji, …”                                                                                                                                         |
| D1: ADR podaje zmianę ról w dwóch zdaniach ewaluacji, a po rundzie 4 zmieniała się jedna                                                                                                                          | drobne    | po `_reverse_list` „Średnie 4 i 12 miesięcy” znów zmienia rolę 12 (okres → średnia), więc zdanie w ADR jest prawdziwe; sprawdzone porównaniem na 142 zdaniach                                                                                                                             |
| D2: komentarz `ema_long` z przykładem „MA 9 i 21, 24 miesiące”, który nie przechodzi przez nową regułę                                                                                                            | drobne    | komentarz przepisany                                                                                                                                                                                                                                                                      |

Cena (świadomy kompromis w ADR (44)): „EMA 9 i 21 na BTC, filtr EMA 6 miesięcy”, „…, EMA 1
rok” i „… oraz średnia 6 miesięcy” tracą podgląd, który dawał `main`. Sonda wszystkich
kształtów szkicu EMA na 384 zdaniach (recenzenci rund 1–5, własne, 142 zdania ewaluacji):
żaden szkic nie przechodzi, jeśli nie przechodził na `main`; w ewaluacji role zmieniają się
tylko w dwóch zdaniach z oczekiwaną odmową.

## Mutacje autora, runda 6

Trzydzieści pięć mutacji reguły rundy 5 (słowo średniej przed liczbą, słowo testu, liczba
mnoga, łącznik, para, wykluczenia, obsługiwane okresy). Po pierwszym przebiegu przeżyło
szesnaście:

- równoważne albo martwe, więc usunięte z kodu: porównanie wielkości i sprawdzenia roli oraz
  świecy w `_reverse_list` (bez nich wynik ten sam, bo `_average_before` bez poprzedniej
  liczby i tak rozstrzyga), angielskie słowa liczby mnogiej (okresu po angielsku i tak nie
  ma), sprawdzenie świecy w parze bez roli (procent i jednostka stoją między liczbami);
  wielkość liter „MA” ujednolicona (czasownik „ma” przed liczbą daje najwyżej brak
  podglądu);
- zabite nowymi testami: „SMA”, liczba pojedyncza „EMA 50 i 6 miesięcy”, para przed
  liczbą mnogą „Średnie 9 i 21 i 24 miesiące”, wykluczenia dni, procentu i długiej jednostki
  w przykładach bez słowa średniej przed liczbą, para z kapitałem.

Drugi przebieg (13 mutacji po zmianach i jedna dodatkowa): wszystkie zabite.

## Niezależna recenzja, runda 6 (`87f189e`)

Osobny agent we własnej kopii, bez płatnych wywołań, sonda wszystkich kształtów szkicu EMA na
615 zdaniach (w tym ok. 230 nowych). **Werdykt: do poprawy.** Twierdzenie autora o zbiorze 384
zdań potwierdzone, ale nowe zdania pokazały przepuszczenia względem `main`.

| ustalenie                                                                                                                                                                                        | waga      | obsługa                                                                                                                                                                                                                                                        |
| ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ | --------- | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| B1: ta sama liczba w dniach i w długiej jednostce wyłącza obie kontrole („Kupuj BTC, gdy cena jest nad średnią 200 dni i średnią 200 tygodni” → szkic 200 bez uwag; `main` zgłaszał dni)         | blokujące | propozycja recenzenta: naruszenie, gdy żadne trafienie nie jest w świecach 1 h (dni albo długa jednostka), komunikaty osobno dla dni i długiej jednostki; `test_same_length_in_days_and_long_unit_is_a_violation` (6 zdań, także „200D i 200W”)                |
| B2: ADR (44) pkt 4 („każdy szkic … bez podglądu; wyjątek: liczba bez jednostki”) nieprawdziwy                                                                                                    | blokujące | pkt 4 przepisany: warunek „żadne trafienie w świecach 1 h”, wyjątek z liczbą bez roli zapisany jako ograniczenie; liczba zdań sondy poprawiona                                                                                                                 |
| Z1: trafienie w długiej jednostce maskuje kontrolę kolejności („EMA 21 i 9 na BTC, filtr trendu EMA 21 tygodni” → 9/21 bez uwag; z dniami także na `main`)                                       | zalecane  | kolejność porównywana wśród trafień w świecach 1 h (`_hour_hits`, bez nich wszystkie); `test_order_is_checked_on_hour_averages`                                                                                                                                |
| Z2: druga średnia słowem spoza listy („Krótka średnia 4 i długa 12 miesięcy”, „dłuższa”, „druga”, „powolna”) albo łącznikiem spoza listy („kontra”, „versus”, „czy”, „bądź”, „a”, „+”, „—”, „×”) | zalecane  | słowa dopisane do `_AVERAGE_RIGHT_BEFORE` („woln” bez granicy słowa, więc także „powolna”), łączniki do `_LIST_JOIN`; testy i test właściwości z nowymi łącznikami; „z” celowo poza łącznikiem (ograniczenie w ADR)                                            |
| Z3: ta sama liczba bez roli otwiera wyjątek („Średnia 6 miesięcy na BTC, maksymalnie 6 transakcji”; także `main`)                                                                                | zalecane  | ograniczenie w ADR (44): zawężenie dałoby fałszywe alarmy dla średnich bez roli („MA 50 … i średnia 50 tygodni”)                                                                                                                                               |
| Z4: liczba mnoga, gdy koniec członu odcina rolę („Średnie 12 oraz 6 miesięcy”, „Średnie: 12 i 6 miesięcy”; także `main`)                                                                         | zalecane  | ograniczenie w ADR (44) (klasa liczb bez roli EMA)                                                                                                                                                                                                             |
| D1: skróty „mcy”, „mscy” (i rzadsze „r.”, „miechów”, „1Y”)                                                                                                                                       | drobne    | „mcy” i „mscy” dopisane do `_LONG_UNIT` z testami; reszta w klasie „skróty spoza `_LONG_UNIT`”                                                                                                                                                                 |
| D2: przeżyłe mutacje recenzenta (`[\s:=-]*`, liczba mnoga „ch”, łącznik pary „a”, `_reverse_list` z samą rolą EMA)                                                                               | drobne    | `[\s:=-]*` uproszczone do `\s*` (dwukropek kończy człon); testy „Przecięcie średnich 12 i 6 miesięcy”, „Szybka 9 a wolna 21 …”; ostatnia mutacja wymaga sztucznego zdania (para bez roli i liczba mnoga w jednym członie), pozostawiona jako prawie równoważna |
| D3: liczba zdań sondy różna w ADR i recenzji                                                                                                                                                     | drobne    | ujednolicone (624 zdania po tej rundzie)                                                                                                                                                                                                                       |

Sonda po poprawkach na 624 zdaniach (zbiór recenzenta rundy 6, poprzednie zbiory, ewaluacja):
żaden szkic nie przechodzi, jeśli nie przechodził na `main`; względem `87f189e` podgląd tracą
tylko 44 zdania, wszystkie z naruszeniem (B1, Z1, Z2, D1); w ewaluacji bez zmian (role zmieniają
się tylko w dwóch zdaniach z oczekiwaną odmową). Sprostowanie po rundzie 7 (D2): sonda
recenzenta pokazała 46 strat i 2 zyski względem `87f189e`; zyski to „EMA 4 i EMA-12 miesięcy”
i „EMA-4 i EMA-12 miesięcy” z naruszeniem, które uproszczenie D2 znów przepuszczało (runda 7,
B2). Porównanie liczyło tylko straty.

## Mutacje autora, runda 7

Dwadzieścia cztery mutacje poprawek rundy 6 (warunek „żadne trafienie w świecach 1 h”,
filtry komunikatów o dniach i długiej jednostce, `_hour_hits` z powrotem do wszystkich
trafień, nowe słowa średniej, łączniki i skróty). Po pierwszym przebiegu przeżyło pięć; po
dopisaniu „EMA 4 i 9 na BTC, porównaj z EMA 4 tygodnie” (ta sama liczba w świecach), braku
komunikatu o dniach przy samej długiej jednostce i odwrotnie, „EMA 26 i 12 dni na BTC”
(kolejność bez trafień w świecach) oraz „Długa EMA 12 i krótka 3 miesiące”: wszystkie zabite.

## Niezależna recenzja, runda 7 (`a09fa34`)

Osobny agent we własnej kopii, bez płatnych wywołań, sonda wszystkich kształtów szkicu EMA na
957 zdaniach (w tym ok. 330 nowych), 37 mutacji. **Werdykt: do poprawy.** Twierdzenie autora
o 624 zdaniach potwierdzone, ale nowe zdania pokazały cztery przepuszczenia względem `main`
z jedną przyczyną.

| ustalenie                                                                                                                                                                                                                              | waga                        | obsługa                                                                                                                                                                                                                      |
| -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | --------------------------- | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| B1: średnia w długiej jednostce liczy się do pełnej pary EMA, więc „przez N dni” za nią staje się okresem („Na BTC EMA 20 i EMA 50 tygodni przez ostatnie 90 dni, maksymalnie 50 transakcji” → 20/50 z 3m bez uwag; `main`: 0 szkiców) | blokujące                   | `_ema_pair_before` bez liczb z długą jednostką (jak `main`); `test_days_after_a_long_average_are_not_a_period` (4 zdania, każdy kształt szkicu)                                                                              |
| B2: uproszczenie D2 z rundy 6 (`[\s:=-]*` → `\s*`) cofnęło poprawkę rundy 5 dla „EMA-12”, „EMA=12”                                                                                                                                     | zalecane (wysoki priorytet) | `[\s=-]*$`; 7 zdań w `test_named_long_average_is_not_a_period`, 1 w `test_long_average_after_a_pair_is_not_a_period`                                                                                                         |
| B3: „średnia krocząca”, „średnia ruchoma” omijają regułę słowa średniej, a ADR (44) twierdził, że każdy szkic z drugą średnią nazwaną wprost ma naruszenie                                                                             | blokujące (twierdzenie ADR) | „krocząca”, „kroczaca”, „ruchoma” w `_AVERAGE_RIGHT_BEFORE` (bez szerszego „krocz”); 6 zdań w testach; ADR mówi o słowach z listy, słowo spoza listy to ograniczenie; kompromis: „w oknie kroczącym 6 miesięcy” bez podglądu |
| Z1: słowo testu albo okresu w dowolnym miejscu między liczbami robi z filtra okres („EMA 9 i 21 na BTC (backtest), filtr EMA 12 miesięcy”, „okresowo”, „w okresach”; także `main`)                                                     | zalecane                    | `_TEST_RIGHT_BEFORE`: słowo testu albo okresu tuż przed słowem średniej (także z „średnich”: „test średnich EMA 1 rok”); 5 zdań filtra i 2 zdania z okresem w testach                                                        |
| Z2: rozszerzenie `_LIST_JOIN` w rundzie 6 poszerzyło też `_PAIR_JOIN`                                                                                                                                                                  | drobne                      | zapisane w ADR (44) przy klasie „para liczb bez roli niebędąca średnimi”                                                                                                                                                     |
| Z3: nawias i cudzysłów oddzielają jednostkę („EMA (4 i 12) tygodni”, „Średnie 4 i 12 (miesięcy)”, „EMA „4” i „12” tygodni”; także `main`)                                                                                              | zalecane                    | `_LONG_UNIT` dopuszcza zamknięcie i otwarcie nawiasu albo cudzysłów przed jednostką, `_LIST_JOIN` cudzysłów wokół łącznika; 9 zdań w `LONG_AVERAGES`; okres w nawiasie („EMA 9 i 21 na BTC (6 miesięcy)”) dalej okresem      |
| Z4: „mths”, „mth”, „mos”, „yrs”, „yr”, „200 W” ze spacją                                                                                                                                                                               | drobne                      | dopisane do `_LONG_UNIT`; „W” razem z innymi jednostkami (spacja i łącznik jak przy reszcie); testy w `LONG_AVERAGES` i „200 D i 200 W”; „mo”, „y” zostają ograniczeniem                                                     |
| D1: 10 przeżyłych mutacji (komunikat o dniach, `_hour_hits` dla szybkiej, słowa bez polskich znaków, „krótsza”, „long”, „short”, C13)                                                                                                  | drobne                      | testy: oba komunikaty przy „200 dni i 200 tygodni”, „Filtr EMA 9 tygodni; EMA 21 i 9”, 7 zdań bez polskich znaków i ze słowami angielskimi; wszystkie zabite (runda mutacji 8)                                               |
| D2: ADR i docstringi („krótsza”, kolejność bez trafień w świecach, twierdzenie o sondzie, „nie są regresją”, 44 straty bez 2 zysków)                                                                                                   | drobne                      | ADR (44) i docstring `_ema_pair_before` poprawione; twierdzenie o sondzie opisane jako własność zbioru; sprostowanie w rundzie 6 wyżej                                                                                       |

Sonda po poprawkach na 981 zdaniach (zbiór recenzenta rundy 7, 24 własne, ewaluacja): żaden
szkic nie przechodzi, jeśli nie przechodził na `main` ani na `87f189e`; względem `a09fa34`
podgląd traci 63 zdania, wszystkie z naruszeniem poza kompromisem „w oknie kroczącym
6 miesięcy”, i żadne nie zyskuje. W ewaluacji role zmieniają się względem `main` tylko
w dwóch zdaniach z oczekiwaną odmową, bez nowych szkiców bez uwag. 47 nowych przypadków
testowych pada na `a09fa34` (55 razem z ośmioma dopisanymi w mutacjach rundy 8; sprostowanie
po rundzie 8, D2). Wśród 63 strat jest dwuznaczne „EMA 50 W BTC” (runda 8, Z2).

## Mutacje autora, runda 8

Czterdzieści sześć mutacji poprawek rundy 7 i przeżyłych mutacji recenzenta: warunek długiej
jednostki w parze, `[\s=-]*` (bez „=”, bez „-”, `\s*`), każde nowe słowo średniej, słowo testu
(bez „średnich”, bez „sredni”, bez „okres”, w dowolnym miejscu, tuż przed liczbą), każdy znak
nawiasu i cudzysłowu w `_LONG_UNIT` i po obu stronach `_LIST_JOIN`, każdy skrót, „W” poza
grupą, oraz A2, B6, C3–C5, C7, C9, C11, C12 z rundy 7. Po pierwszym przebiegu przeżyły dwie
(„sredni” bez polskich znaków, nawias kwadratowy); po dopisaniu „test srednich EMA 1 rok”,
„EMA [4 i 12] miesięcy” oraz zdań z „«»”, „‘’” i „''”: wszystkie zabite. Po zapisaniu
„‘” i „’” w wyrażeniach kodem `\u2018`, `\u2019` (ruff RUF001) trzy mutacje tych znaków
powtórzone: zabite.

## Niezależna recenzja, runda 8 (`c1789bb`)

Osobny agent we własnej kopii, bez płatnych wywołań, sonda wszystkich kształtów szkicu EMA na
1491 zdaniach (510 nowych, w tym 162 poprawne), 55 mutacji. **Werdykt: do poprawy.** Poprawki
rundy 7 działają; liczby autora (981 zdań, 63 straty, ewaluacja) potwierdzone. Analiza kodu:
role i naruszenia są na gałęzi takie same albo ostrzejsze niż na `main`, z jednym wyjątkiem
(`parse_period`).

| ustalenie                                                                                                                                                                                                                                                                            | waga                      | obsługa                                                                                                                                                                                                                                                                                                                                                                                                                                                                   |
| ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ | ------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| B1: `parse_period` pomija „N dni” przy każdej liczbie EMA tej wartości, a liczba z długą jednostką ma teraz rolę EMA: „Cross 9/30 na BTC przez 30 dni, filtr EMA 30 tygodni” → 9/30 bez okresu bez uwag (`main`: „zdanie podaje okres: 1m”); 32 zdania, też na `a09fa34` i `87f189e` | blokujące                 | `SentenceNumber.plain_ema`: rola EMA liczona jak przed regułami długiej jednostki (z parą jak na `main`, `_ema_pair_before(plain=True)`); `test_days_period_is_read_as_before_long_units` (5 zdań z „W”, „tyg.”, „weeks”); `parse_period` pomija dni tylko przy niej; `test_long_average_does_not_hide_the_days_period` (6 zdań: uwaga przy szkicu bez okresu, brak uwagi o okresie przy poprawnym okresie); prostsze `not n.long_unit` dawało 7 przepuszczeń (recenzent) |
| Z1: półpauza i pauza po słowie średniej („EMA 4 i EMA – 12 miesięcy”; także `main`)                                                                                                                                                                                                  | zalecane                  | `[\s=–—-]*$`; 3 zdania w testach                                                                                                                                                                                                                                                                                                                                                                                                                                          |
| Z2: „W” ze spacją (Z4 rundy 7) czyta przyimek jako tygodnie („EMA 9 I 21 W BTC PRZEZ 6 MIESIĘCY”, także po nowej linii)                                                                                                                                                              | zalecane (fałszywy alarm) | „W” tylko doklejone albo z łącznikiem („200W”, „200-W”), jak przed rundą 7; „200 W” to ograniczenie w ADR; 3 zdania z poprawnym okresem w testach, testy z „W” zmienione na „21W”, „21-W”, „200-W”                                                                                                                                                                                                                                                                        |
| Z3: cudzysłowy „“, »«, «» (także `main`)                                                                                                                                                                                                                                             | zalecane                  | jedna stała `_QUOTES` (" „ “ ” « » ‘ ’ ') na obu miejscach przed jednostką w `_LONG_UNIT` (razem z nawiasami) i po obu stronach `_LIST_JOIN`, bo osobne klasy znaków się nakładały i mutacje pojedynczych znaków przeżywały; 3 zdania w `LONG_AVERAGES`                                                                                                                                                                                                                   |
| D1: przeżyłe mutacje: oba `\s?` w nawiasie, „W” bez `\b`; sześć prawie równoważnych (`search` od 0, `\s+`→`\s*`, `\b` przed „krocząc”, „ruchom”)                                                                                                                                     | drobne                    | „EMA ( 4 i 12 ) tygodni”, „EMA (4 i 12) (tygodni)”, `test_glued_w_needs_a_word_boundary`; prawie równoważne zostawione                                                                                                                                                                                                                                                                                                                                                    |
| D2: 55, nie 47, porażek na `a09fa34`; „EMA 50 W BTC” w 63 stratach                                                                                                                                                                                                                   | drobne                    | sprostowanie w rundzie 7 wyżej                                                                                                                                                                                                                                                                                                                                                                                                                                            |
| D3: fałszywe alarmy na 162 poprawnych zdaniach: 10 strat (5 kompromis z ADR, 4 „W”, 1 nawias „(rok temu)”); `woln\w*` łapało „dowolne”                                                                                                                                               | informacja                | „W” jak w Z2; `\b(?:po)?woln\w*` w `_AVERAGE_RIGHT_BEFORE` (`_PAIR_JOIN` bez zmian: dopasowuje cały odstęp, więc „dowolne” i tak nie jest łącznikiem pary, a „powolna” poszerzyłoby parę); „przez dowolne 6 miesięcy” w testach; nawias „(rok temu)” jako kompromis w ADR                                                                                                                                                                                                 |

Sonda po poprawkach na 1491 zdaniach (zbiór recenzenta rundy 8 i wszystkie poprzednie): żaden
szkic nie przechodzi, jeśli nie przechodził na `main`; względem `c1789bb` podgląd traci 42
zdania, wszystkie poza jednym z naruszeniem (B1, Z1, Z3; także „EMA 4 i 12 ("miesięcy")”),
a zyskuje 55, wszystkie przechodzące też na `main` (poprawny okres w zdaniach B1, „W” ze
spacją, „dowolne”). Sprostowanie po rundzie 9 (B2, D2): jedna z 42 strat to poprawne
„EMA 9 i 21 ("tydzień" testowy) na BTC” (nawias przed cudzysłowem, nowy fałszywy alarm,
kompromis w ADR), a około 10 zysków to szkice z naruszeniem, które wróciły do poziomu
`main` („W” ze spacją, „(W)”, „ -W”). W ewaluacji role zmieniają się
względem `main` tylko w dwóch zdaniach z oczekiwaną odmową. 21 nowych przypadków testowych
pada na `c1789bb`.

## Mutacje autora, runda 9

Pierwszy przebieg (28 mutacji: `ema_days`, para i dni „jak przed zmianą”, „W”, półpauza
i pauza, „powolna”, „dowolne”, każdy znak cudzysłowu i nawiasu): przeżyło 13. Przyczyny
i zmiany:

- rola „kapitał” w roli „jak przed zmianą” nie wpływa na `ema_days` (mutacja równoważna):
  pole uproszczone do `plain_ema: bool`;
- `ema_days` bez długiej jednostki i para „jak na gałęzi” (7 przepuszczeń recenzenta przy
  „30W”, „30 tyg.”, „30 weeks”): `test_days_period_is_read_as_before_long_units` (5 zdań);
- `_PAIR_JOIN` bez `\b` przed „woln”: równoważna (dopasowanie całego odstępu), a zmiana na
  `\b(?:po)?woln` poszerzała parę o „powolna”, więc wycofana;
- osobne klasy znaków przed jednostką nakładały się (ten sam znak w zamknięciu i otwarciu):
  jedna stała `_QUOTES` i jedno miejsce `(?:[()\[\]…]\s?){0,2}`.

Drugi przebieg (38 mutacji: każdy znak `_QUOTES`, każdy nawias, powtórzenie `{0,1}`, odstęp
w powtórzeniu, obie strony łącznika, `plain_ema`, para bez dni): po dopisaniu „EMA 50 dni
i EMA 200 dni na BTC przez 30 dni” przeżyła tylko jedna: rok w roli „jak przed zmianą”.
Opis „prawie równoważna (tylko przy „2024 dni”)” był fałszywy: rok bez słowa „roku” wchodzi
wtedy do pary i „przez 30 dni” staje się okresem („EMA 9 na BTC od 2024 przez 30 dni,
MA 30” → szkic 9/30/1m przechodzi), co wykazał recenzent rundy 9 (B1); test dopisany niżej.

## Runda 9 (niezależny recenzent, commit `c73b01a`)

Werdykt: do poprawy (dokumentacja i testy), bez nowego przepuszczenia w kodzie. Recenzent
potwierdził liczby autora (1491 zdań: 0 nowych szkiców bez naruszeń względem `main`,
604 mniej podglądów; względem `c1789bb` 42 straty i 55 zysków; 21 testów pada na `c1789bb`),
sprawdził 646 nowych zdań (584 spoza rund 1–8, w tym 113 poprawnych), a niezmienniki
(`plain_ema` równe roli EMA na `main`, te same `days` i mapa ról) na 120 000 zdaniach
losowych: 0 nowych przepuszczeń i 0 naruszeń niezmienników.

| ustalenie                                                                                                                                                                                                      | waga                                 | obsługa                                                                                                                                                                                                  |
| -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ------------------------------------ | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| B1: opis przeżyłej mutacji „rok w roli jak przed zmianą” fałszywy; mutacja daje przepuszczenie („EMA 9 na BTC od 2024 przez 30 dni, MA 30” → 9/30/1m)                                                          | blokujące (dokumentacja, brak testu) | sprostowanie w „Mutacje autora, runda 9”; 2 zdania w `test_days_period_is_read_as_before_long_units`                                                                                                     |
| B2: „42 straty, wszystkie z naruszeniem” fałszywe: „EMA 9 i 21 ("tydzień" testowy) na BTC” to poprawne zdanie (nawias przed cudzysłowem w `{0,2}`)                                                             | blokujące (dokumentacja)             | sprostowanie w rundzie 8; kompromis w ADR (44)                                                                                                                                                           |
| B3: ADR (44) twierdził ogólnie, że średnia w długiej jednostce nie zabiera okresu „N dni”; dla „30W”, „30 tyg.”, „30 weeks”, „30 m-cy”, „„30” tygodni”, „30 (tygodni)”, „30-tygodniowa” zabiera, jak na `main` | blokujące (dokumentacja)             | zdanie zawężone do jednostek `_PERIOD_UNIT`, reszta wymieniona; sprawdzone na gałęzi i `main` (te same okresy)                                                                                           |
| Z1: przeżyłe mutacje P04, P13, P16 (przepuszczenie względem `main`), P09, P15 (zmiana okresu albo roli)                                                                                                        | zalecane                             | 7 zdań w `test_days_period_is_read_as_before_long_units` i `test_days_after_a_pair_with_a_long_unit_stay_an_average` (2 zdania); mutanty recenzenta uruchomione na nowych testach: wszystkie pięć zabite |
| Z2: „W” ze spacją, „(W)”, „ -W” nie są tygodniami                                                                                                                                                              | zalecane (poziom `main`)             | ograniczenie w ADR rozszerzone o „(W)” i „ -W”; prototyp reguły recenzenta nie wdrożony (nowa dwuznaczność „EMA 9 i 21 W, BTC”, a zysk tylko do poziomu `main`)                                          |
| Z3: 5 poprawnych zdań z cudzysłowem albo formą pojedynczą jednostki traci podgląd                                                                                                                              | zalecane (fałszywy alarm)            | kompromis w ADR (brak podglądu bezpieczny)                                                                                                                                                               |
| D1: przeżyłe P14 (równoważna), J03, L02, W03 (tylko zaostrzają)                                                                                                                                                | drobne                               | bez zmian; „50w” małą literą jest ograniczeniem w ADR                                                                                                                                                    |
| D2: opis 55 zysków niepełny                                                                                                                                                                                    | drobne                               | sprostowanie w rundzie 8                                                                                                                                                                                 |
| D3: „przez wolne 6 miesięcy” czytane jako „wolna” średnia (także `c1789bb`)                                                                                                                                    | drobne                               | kompromis w ADR                                                                                                                                                                                          |

Runda 10 (ten sam recenzent, commit `58e19d0`): werdykt do scalenia. Wszystkie ustalenia
rundy 9 zamknięte; 1078 testów przechodzi; 46 mutacji na testach autora: 42 zabite (w tym
P04, P09, P13, P15, P16), przeżyły P14 (równoważna), L02, W03, J03 (tylko zaostrzają);
B3 sprawdzone na 18 zdaniach (gałąź i `main` z tymi samymi okresami). Dwie drobne
nieścisłości opisu (N1: 120 000 zdań to niezmienniki, nie sonda; N2: 113 poprawnych zdań
w 646) poprawione.
