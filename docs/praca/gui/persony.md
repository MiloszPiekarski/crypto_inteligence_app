# Persony (E12a, ścieżka pracy)

Dwie persony z zakresu ścieżki pracy (roadmapa E12, „Ścieżka pracy inżynierskiej”, punkt 1).
Persona quant (dostęp do surowych dowodów, eksport, API) przechodzi do produktu. Persony
wynikają z zakresu pracy: aplikacja **wspiera** analizę i **nie podejmuje decyzji
inwestycyjnych**, więc obie persony dostają wyniki w formie informacyjnej: wskaźniki,
oceny ryzyka, wykresy i komunikaty ostrzegawcze. Persony są hipotezą projektową; w ścieżce
pracy nie są sprawdzone z prawdziwymi osobami: test z 3 osobami przeszedł do ścieżki
produktu (decyzja właściciela 05.12.2026, ADR-0008; `docs/praca/test-uzytkownikow.md`).

## P1: Początkujący

**Kto:** Ania, 24 lata, studentka ekonomii, od pół roku ma niewielką kwotę w BTC i ETH
kupioną na giełdzie. Zna pojęcia „cena”, „wzrost”, „spadek”; nie zna ADX, GARCH ani VaR.

**Cel:** zrozumieć, co się dzieje na rynku, zanim przeczyta kolejny wpis w mediach
społecznościowych, i wiedzieć, kiedy sytuacja jest wyjątkowo ryzykowna.

**Pytania, z którymi przychodzi:** „Czy dziś rynek rośnie, czy spada?”, „Czy coś jest
nietypowe?”, „Dlaczego ta ocena, a nie inna?”.

**Frustracje:** żargon, wykresy bez wyjaśnienia, sprzeczne opinie, aplikacje, które
„każą” kupić albo sprzedać.

**Czego potrzebuje od interfejsu:**

- odpowiedź w jednym zdaniu na górze widoku (np. „Szansa wzrostu w 24 h: 58%”), szczegóły
  niżej i na żądanie;
- objaśnienie każdego wskaźnika w podpowiedzi (ikona ⓘ) prostym językiem;
- wyraźne poziomy ryzyka słowem (niskie, podwyższone, wysokie) i powody w punktach;
- jasna informacja, że to nie jest porada inwestycyjna, i brak słów decyzyjnych.

**Miara sukcesu w teście (E12b):** wykonuje Z1–Z3 bez pomocy; w Z4 uruchamia gotową
strategię „kup i trzymaj” i odczytuje wynik.

## P2: Średniozaawansowany

**Kto:** Marek, 31 lat, programista, od trzech lat handluje kilkoma parami, zna EMA, RSI,
Bollingera, stop-loss; pisał proste strategie w arkuszu.

**Cel:** zweryfikować własną intuicję na danych i dowodach: co mówi każdy agent, jak
trafne były jego wcześniejsze prognozy, jak wypadłaby prosta strategia na historii.

**Pytania, z którymi przychodzi:** „Na jakich danych to policzono i na kiedy?”, „Jaki jest
rozrzut scenariuszy, nie tylko mediana?”, „Czy agent bije prosty punkt odniesienia?”,
„Jaki był maksymalny spadek kapitału strategii?”.

**Frustracje:** „czarne skrzynki” bez metryk trafności, wyniki backtestów bez kosztów,
wykresy bez osi i jednostek.

**Czego potrzebuje od interfejsu:**

- przy każdej ocenie: czas (`as_of`), granica danych (`data_cutoff`), wersja agenta,
  warunek unieważnienia;
- fakty agenta (`facts`) i historia trafień z Forecast Ledgera (Brier względem punktów
  odniesienia);
- stożek scenariuszy z kwantylami, wykres kalibracji;
- w Laboratorium parametry strategii, koszty i pełne metryki, z porównaniem do
  „kup i trzymaj”.

**Miara sukcesu w teście (E12b):** wykonuje Z1–Z4 bez pomocy, w Z4 zmienia parametry
przecięcia EMA i porównuje z „kup i trzymaj”.

## Jak persony wpływają na projekt

| Decyzja projektowa                                                        | P1  | P2  |
| ------------------------------------------------------------------------- | --- | --- |
| Na górze każdego widoku zdanie-odpowiedź, liczby pod nim                  | ✔   |     |
| Szczegóły (fakty, kwantyle, `as_of`) na żądanie, w rozwijanych sekcjach   |     | ✔   |
| Podpowiedź ⓘ z prostym objaśnieniem przy każdym wskaźniku                 | ✔   |     |
| Historia trafień i porównanie z punktem odniesienia przy każdym agencie   |     | ✔   |
| Ryzyko słowem + pozycją na pasku + kolorem (nigdy samym kolorem)          | ✔   | ✔   |
| Stała informacja „to nie jest porada inwestycyjna”, brak słów decyzyjnych | ✔   | ✔   |
