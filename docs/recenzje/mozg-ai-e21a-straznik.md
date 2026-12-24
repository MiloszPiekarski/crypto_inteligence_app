# Recenzja: strażnik ryzyka i limity (E21a, BA1, 23.12.2026)

Niezależny recenzent (osobny agent), obowiązkowy przy pieniądzach (CLAUDE.md, „Tryb ścieżki
produktu”, pkt 5). Pierwsza runda: commit `7597cc2c`.

## Runda 1

Sprawdzono: zgodność z tabelą specyfikacji reguła po regule, 433 500 losowych kart w ciągach
(0 naruszeń limitów portfela przy poprawnych typach), ok. 90 sond, 54 mutacje (43 przeżyły).
Werdykt: nie scalać przed poprawką U1 i U2.

| Nr  | Waga      | Ustalenie                                                                        | Poprawka                                                                                 |
| --- | --------- | -------------------------------------------------------------------------------- | ---------------------------------------------------------------------------------------- |
| U1  | blokująca | Zaostrzony limit straty działał dopiero po następnej wycenie                     | zatrzaski liczone w `approve` od nowa na obowiązujących limitach                         |
| U2  | blokująca | NaN i złe typy dawały zgodę albo wyjątek                                         | `risk.problems`: ścisła kontrola typu, zakresu i zbioru w każdym polu; test każdego pola |
| U3  | średnia   | Anomalia wykryta w `approve` nie zostawiała zatrzasku                            | `Approval.state` z nowymi zatrzaskami                                                    |
| U4  | średnia   | „Zatrzymaj i wznów” kasowało obsunięcie i podwajało ryzyko                       | `resume(..., accept_drawdown=)`, szczyt od nowa tylko w Obserwacji; zapis kto i kiedy    |
| U5  | średnia   | Zaniżony koszt wyjścia shorta                                                    | koszt od wyższej z cen (wejście, stop)                                                   |
| U6  | średnia   | Seria kart na jeden coin omijała 0,5%                                            | jedna pozycja na coin                                                                    |
| U7  | średnia   | „Połowa” przycinała limit, nie pozycję                                           | połowa także od proszonego ryzyka                                                        |
| U8  | średnia   | Wycena kapitału bez wieku                                                        | weto po 5 min i dla wyceny z przyszłości                                                 |
| U9  | średnia   | Ten sam coin pod inną nazwą                                                      | `coin_of(symbol)`, ścisły format symbolu i grupy; nieznana grupa liczy się do każdej     |
| U10 | średnia   | `direction` i `klass` bez walidacji                                              | jak U2                                                                                   |
| U11 | drobna    | Zysk z przerwy osłabiał dzienny limit                                            | dzień startuje od wyższej z dwóch wycen                                                  |
| U12 | drobna    | Wpłata liczyła się jak zysk                                                      | `on_cash_flow` zachowuje procent straty i obsunięcia                                     |
| U13 | drobna    | Łatwy do ominięcia test „kto może wznowić”                                       | szuka też atrybutów i napisów w każdym module; docstring złagodzony                      |
| U14 | drobna    | `LimitBook` i `CEILINGS` dało się zmienić w miejscu, cofnięty zegar skracał 24 h | `MappingProxyType`, `seen_ms`, strażnik przyjmuje księgę zamiast gołych limitów          |
| U15 | drobna    | Nieścisłe komunikaty i docstringi                                                | poprawione                                                                               |
| U16 | drobna    | `quantize_quote` rzucał wyjątek od 1E16                                          | lokalna precyzja 60 cyfr                                                                 |
| U17 | drobna    | `quarter_kelly` rzucał wyjątek przy skrajnym rozrzucie                           | wynik 0                                                                                  |

Uzupełnione braki: „zmniejsz ryzyko” jednym ruchem (`LimitBook.reduce_risk`), ciągi losowych kart,
wycen i zmian limitów z niezależnym modelem (1000 ciągów po 60 kroków), twarde granice wpisane
w teście na sztywno, decyzje asystenta w ADR-0014 (BA-8). Mutacje autora po obu
rundach: 74, wykryte 72, dwie pozostałe są równoważne (kontrola bez mutacji przechodzi).

## Runda 2 (commit `37193bd1`)

211 500 kart w ciągach z niezależnym modelem recenzenta: 0 naruszeń; 966 prób złych wartości;
52 nowe mutacje, 8 przeżyło. U1 i U2 zamknięte. Werdykt: można scalać. Poprawione od razu:

| Nr  | Waga    | Ustalenie                                                                   | Poprawka                                                                     |
| --- | ------- | --------------------------------------------------------------------------- | ---------------------------------------------------------------------------- |
| N1  | średnia | Zła karta albo złe pole rynku ukrywały krach i stratę dnia (dokończenie U3) | zatrzaski liczone przed kontrolą karty; anomalia szukana w poprawnych polach |
| N2  | średnia | Zapis stanu z decyzji policzonej przed zatrzymaniem skasuje zatrzymanie     | ostrzeżenie w `approve`; zapis „porównaj i zamień” obowiązkowy w BA2         |
| N3  | średnia | `SHIB1000` to inny coin niż `SHIB`                                          | mnożnik z obu stron nazwy; w BA2 mapa instrument → coin z katalogu par       |
| N4  | drobna  | Spóźniona wycena podnosiła kapitał                                          | może go tylko obniżyć                                                        |
| N5  | drobna  | `LimitBook` nie dawał się skopiować ani zapisać                             | `pending` jako krotka, test zapisu i odczytu                                 |
| N6  | drobna  | Test `resume` nie obejmował executora                                       | obejmuje                                                                     |
| N7  | drobna  | `on_cash_flow`: nieskończoność i zaokrąglenie na korzyść ryzyka             | kontrola danych, zaokrąglenie w górę                                         |

Dopisane też ciągi po 1000 kart na jednym portfelu (G21a dosłownie) i testy przeżywających
mutacji. Poprawek rundy 2 recenzent już nie sprawdzał.

## Dla BA2

Karta i dziennik mają odrzucać klasę A i B dla rodziny bez dowodu (strażnik nie zna
rodziny), a dostęp do `resume`
i zapis stanu bez nadpisania nowszego (N2) pilnuje warstwa wyżej.
