# Recenzja: detektor stanu rynku z jawnych reguł (BA-19)

24.12.2026, niezależny recenzent (osobny agent), commit `19677ff6` przed poprawkami. Zakres: reguły,
zgodność pomiaru z pętlą na żywo, warunki podłączenia, usunięcie usługi uczenia. Recenzent nie
oglądał wyników na prawdziwej historii, żeby progi nie były do nich dopasowane.

## Wniosek recenzenta

Kod zgadza się z definicjami i nie zagląda w przyszłość, ale drugiego pomiaru nie wolno jeszcze
uruchamiać: warunki podłączenia przechodził nawet detektor zgadujący według kalendarza.

## Uwagi i co z nimi zrobiono

| Nr  | Waga    | Uwaga                                                                                            | Co zrobiono                                                                                                        |
| --- | ------- | ------------------------------------------------------------------------------------------------ | ------------------------------------------------------------------------------------------------------------------ |
| 1   | wysoka  | Warunki nie sprawdzały znaczenia nazw; warunek krachu był pusty, a przerwa ukrywała zmianę nazwy | Kierunek, bok i krach sprawdza niezależnie BTC; doszedł odczyt w każdym roku i nerwowość po przegrzaniu            |
| 1   | wysoka  | „Bok” zależał głównie od korelacji coinów                                                        | Zmienność liczona z mediany rynku, jak ruch                                                                        |
| 2   | wysoka  | Przy dobie −8% nazwa nadal mogła dopuszczać kupno, także dzień po krachu                         | Stałe −5% dla nazw dopuszczających kupno, brak nazwy przez dobę po krachu, bok odpada przy podwyższonych wahaniach |
| 3   | średnia | Dziura w danych: na żywo ok. 20 dni odmów, w pomiarze ok. 7                                      | Świece godzinowe zostają po obu stronach dziury; test porównuje plik historii z prawdziwym `LiveFeed`              |
| 3   | średnia | Wystarczało 5 z 20 coinów                                                                        | Wymagane 80% coinów, na żywo i w pomiarze                                                                          |
| 3   | średnia | Funding co 4 h: brak odczytu na żywo i próg w złej jednostce                                     | Przeliczenie na 8 h; brak starych stawek nie kasuje już obserwacji                                                 |
| 4   | średnia | Kolejność „pomiar, potem podłączenie” była niewykonalna i nikt jej nie pilnował                  | Detektor w osobnym PR przed wdrożeniem mózgu; pętla używa tylko wersji wpisanej w `MEASURED`                       |
| 5   | niska   | Resztki po usuniętej usłudze i martwa gałąź                                                      | Usunięte                                                                                                           |
| 6   | niska   | Trzy luki w testach                                                                              | Dopisane testy; późno notowany coin nie ucina już historii                                                         |

Odstępstwa od propozycji: bok w dół zostaje przy dwóch zwykłych dniach, ale nigdy od −5% w dół.
Warunek „krach to panika” wymaga połowy godzin, bo krach BTC i krach typowego coina to nie to samo.
Bezpieczeństwa pilnuje osobny warunek: nazwa dopuszczająca kupno w najwyżej 2% takich godzin.
Obie liczby ustalone przed pomiarem.

## Druga runda (same poprawki, commit `ec293a22`)

Wniosek recenzenta: **można scalić sam detektor i uruchomić drugi pomiar.** Wszystkie sześć ustaleń
naprawionych, bezwartościowe detektory odpadają, żaden warunek nie jest z góry nieosiągalny.

| Uwaga                                                                              | Co zrobiono                                                                                                        |
| ---------------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------ |
| Próg odczytu 80% miał mały zapas, bo liczył też celową odmowę przez dobę po krachu | Ta doba nie wchodzi do odczytu; warunek dla każdego roku liczy dalej wszystkie godziny. Zdecydowane przed pomiarem |
| Zmiana wzoru bez zmiany progów nie wyłączała detektora                             | Test na stałej serii cen wymaga nowej wersji                                                                       |
| Dwie luki w testach (`range` w krachu BTC, podłączenie przeliczenia fundingu)      | Dopisane testy                                                                                                     |
| Podwójny wpis tego samego rozliczenia zawyżałby funding ośmiokrotnie               | Odstęp poniżej 30 minut nie jest nowym rozliczeniem                                                                |

Zostaje znane ryzyko: gdy inne coiny są słabo związane z BTC, warunek krachu BTC może nie przejść
z powodu rynku, a nie błędu detektora. Tych ostatnich czterech poprawek recenzent już nie oglądał.

## Sprawdzone po poprawkach

Na sztucznych cenach detektor z kalendarza, detektor z zamienionymi nazwami i detektor mówiący
zawsze „bok” nie przechodzą warunków. Prawdziwe reguły przechodzą przy korelacji coinów 0,6 i 0,8,
a przy 0,4 odpadają na krachu. To pokazuje mechanizm, a nie wynik na rynku: ten da dopiero pomiar.
