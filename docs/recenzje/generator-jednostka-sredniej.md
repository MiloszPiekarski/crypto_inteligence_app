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
