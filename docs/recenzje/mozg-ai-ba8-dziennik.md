# Recenzja: stan systemu, pogoda rynkowa i dziennik (BA8, część 4)

- **Kto:** niezależny agent (nie pisał kodu), 25.12.2026, commit `746273ac`.
- **Runda 1:** „nie scalać jeszcze”: w trzech miejscach ekran podawał nieprawdę. Luki w dostępie, wycieku
  identyfikatora konta ani zapisu przy odtwarzaniu nie znalazł. 88 testów przeszło, z 16 mutacji
  testy złapały 11.

| Nr  | Waga    | Uwaga                                                                                        | Co zrobiono                                                                                                                                                   |
| --- | ------- | -------------------------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| 1   | średnia | Cztery zielone światła, gdy strażnik odmawia każdej okazji (nieświeża wycena, brak kapitału) | światło „ryzyko” pyta samego strażnika próbną okazją bez wad i podaje jego powody; test każdej odmowy ze stanu; limit równy 0 i za stary stan rynku też widać |
| 2   | średnia | Zaraz po pełnej godzinie pogoda pokazuje przerwę, której nie było                            | godzina, która dopiero się zaczęła, ma stan z ostatniej decyzji, jeśli mózg działa; test 5 s po pełnej godzinie                                               |
| 3   | średnia | „Wynik jest ten sam” po zmianie wpisu                                                        | przed odtworzeniem sprawdzana jest suma wpisu w łańcuchu; test trzech podanych zmian                                                                          |
| 4   | średnia | Jeden zepsuty wpis zabiera cały dzień, a nieznana nazwa stanu cały ekran z przyciskami       | wiersz „nieczytelny wpis”, nieznana nazwa = „stan nieznany”; poprawność JSON sprawdza już baza, bo samo zapytanie też się wywracało                           |
| 5   | średnia | Kilka szukań naraz zajmuje połączenia przycisku „Zatrzymaj”                                  | szukanie pojedynczo, następne po 3 s dostaje „poprzednie szukanie jeszcze trwa”; test: osiem szukań naraz i udane zatrzymanie                                 |
| 6   | mała    | Kolejność po czasie, a kursor po numerze                                                     | kolejność i kursor po numerze wpisu; test z cofniętym zegarem                                                                                                 |
| 7   | mała    | Ciche minuty sklejane także przez przerwę w pracy                                            | przerwa dłuższa niż 5 min dzieli wiersz                                                                                                                       |
| 8   | testy   | Pięć mutacji przeżyło                                                                        | testy: limity po 24 h, wpis z północy, dziennik od nowa; wstrzymanie strażnika wykrywa teraz uwaga 1; filtr powtórek w SQL to tylko oszczędność               |
| —   | opis    | Panel dziennika bez zdania, że pieniądze są wirtualne                                        | dopisane w nagłówku                                                                                                                                           |

Recenzent nie sprawdził: vitest, testów w przeglądarce, pełnego CI ani zachowania na serwerze.

## Runda 2 (commit `5513d545`)

„Scalić po poprawce uwagi 1.” Uwagi 1–3 z pierwszej rundy potwierdzone jako naprawione; koszt szukania
jest ograniczony także przy cofniętym zegarze (300 tys. wpisów: 0,02 s). Poniższych poprawek recenzent już
nie oglądał; pilnują ich testy, sprawdzone siedmioma mutacjami (wszystkie zabite).

| Nr  | Waga     | Uwaga                                                                              | Co zrobiono                                                             |
| --- | -------- | ---------------------------------------------------------------------------------- | ----------------------------------------------------------------------- |
| 1   | średnia  | Zepsuty ostatni wpis minionej godziny nadal zabiera ekran (historia pogody)        | taka godzina to „stan nieznany”; test ucięcia, braku nazwy i złego typu |
| 2   | mała     | Test cofniętego zegara przechodzi mimo zdublowanych wierszy                        | test wymaga malejących, niepowtarzalnych numerów                        |
| 3   | mała     | Sprawdzanie JSON w bazie podwaja koszt odświeżania ekranu                          | sprawdzanie dopiero wtedy, gdy zwykłe zapytanie trafi na zepsuty wpis   |
| 4   | mała     | Lista i odtworzenie pytane naraz mogą odmówić sobie nawzajem                       | panel pyta po kolei                                                     |
| 5   | testy    | Niepilnowane: blokada przy jednym wpisie, pomijanie zepsutych, 422, kierunek short | testy każdego przypadku                                                 |
| 6   | drobiazg | „Brak ceny otwartej pozycji” także bez pozycji                                     | osobny tekst: kapitał nie jest jeszcze dziś wyceniony                   |

## Runda 3 (commit `c4dd90e5`)

„Scalić po poprawce uwagi 1”, uwaga 2 zalecana w tym samym PR; obie starsze niż poprawki z rundy 2,
żadna nie jest regresją. Wszystkie uwagi z rundy 2 potwierdzone jako naprawione. Pytanie do strażnika
nie zmienia stanu ani decyzji i nie może oddać zgody. 335 testów przeszło, 13 z 13 mutacji złapanych.

| Nr  | Waga    | Uwaga                                                                                                | Co zrobiono                                                                                                                                                    |
| --- | ------- | ---------------------------------------------------------------------------------------------------- | -------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| 1   | średnia | Zielone światło ryzyka, gdy limit jest zajęty w 99,96% i żadna prawdziwa okazja się w nim nie mieści | limit, który przyciął próbną okazję, zapala „uwaga”; zajęcie od 99% liczy się jako wyczerpane (także limit grupy); testy obu przypadków                        |
| 2   | średnia | Zepsuty wpis z wynikiem albo z ostatnią decyzją zabiera ekran z przyciskami, pierwszy aż do restartu | brak wyniku zamiast niepełnej sumy i światła „nie wiadomo”; kapitał, pozycje i przyciski zostają; po naprawie wpisu wynik wraca sam; testy na bazie i w panelu |

Zostaje jawnie: gdy zepsuty jest **ostatni** wpis dziennika, ekran odpowiada 503, bo nie ma z czego
odczytać stanu. Mózg też wtedy nie handluje: odmawia pracy na dzienniku z niezgodną sumą.

## Potwierdzenie poprawek (commity `680e9ffd` i `7776a8b5`)

„Można scalać.” Uwagi 1 i 2 z rundy 3 są zamknięte. Konta bazy `learning`, `brain` i `desk` po
połączeniu gałęzi mają dokładnie te uprawnienia i limity co przed nim (porównanie skryptem, suma 91).
404 testy przeszły. Drobne uwagi, wszystkie poprawione:

- **Fałszywa „uwaga” przy jednej pełnej pozycji:** limit jednego coina nie liczy się jako wyczerpany,
  bo okazji na innych coinach nie zatrzymuje.
- **Błąd w kodzie ekranu nie zostawiał śladu:** log dostaje nazwę klasy błędu, bez treści wpisu.
- **Dwie mutacje przeżyły:** dopisane testy limitu grupy na ekranie i tekstu przy połowie ryzyka.

Tych ostatnich poprawek recenzent nie oglądał; pilnują ich cztery mutacje (wszystkie zabite).
