# Recenzja: warunek roczny detektora po drugim pomiarze (BA2, BA-19)

- **Data:** 25.12.2026. **Recenzent:** osobny agent, bez udziału w pisaniu kodu.
- **Zakres:** `brain/_impl/regime_cli.py`, wpis w ADR-0014 i opis pomiaru.
- **Wniosek o pierwszej wersji:** nie scalać. Po poprawieniu uwag 1–3 można.

## Uwagi i co z nimi

| Uwaga                                                                                               | Waga    | Co zrobione                                                                                                                                                          |
| --------------------------------------------------------------------------------------------------- | ------- | -------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Kod mówił „warunki spełnione” także wtedy, gdy powód braków był inny niż funding                    | poważna | Każda godzina sprawdzana osobno; liczy się tylko ta, której do nazwy brakuje wyłącznie stawki                                                                        |
| Rok 2020 i osiem miesięcy 2021 r. wypadały z warunku; zgubione stare pliki fundingu też by przeszły | poważna | Mianownikiem są znowu wszystkie godziny roku; data początku fundingu jest stała i sprawdzana                                                                         |
| Testy nie pilnowały sprawdzenia powodu (6 mutacji przeżyło)                                         | poważna | Test z godzinami policzonymi ręcznie i lata, z których jeden nie spełnia progu. Z 14 mutacji zabite 13; ostatnia zmienia tylko podpis jednej godziny na granicy daty |
| Warunek „zmiana upada” zbyt łatwy                                                                   | średnia | Zapisane przed trzecim pomiarem: wynik 70–80% wymaga osobnego wyjaśnienia                                                                                            |
| Opis pomijał dobę po krachu                                                                         | średnia | Dopisane; raport podaje te godziny w każdym roku i nie odejmuje ich                                                                                                  |
| Dwie przerwy w stawkach OKX po 31.08.2021, razem ok. 108 dni                                        | średnia | Raport poda ich daty; przerwę naprawiamy danymi, nie warunkiem                                                                                                       |
| Nieprecyzyjne zdania w dokumentach                                                                  | niska   | Poprawione                                                                                                                                                           |

Propozycja na później: sprawdzić nazwy wzrostu na stawkach Bybit od 12.2020 do 08.2021. To byłyby dane, których
detektor jeszcze nie widział.

Poprawionej wersji recenzent jeszcze nie oglądał.

## Czego nie sprawdzono

Prawdziwej historii (jest tylko na serwerze), dat przerw w stawkach i czasu trzeciego pomiaru.
