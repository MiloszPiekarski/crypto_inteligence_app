# Recenzja: rola liczby za nią i przyimek kierunku za liczbą w generatorze (#293, #295 N10)

Niezależny recenzent (osobny agent), 23.12.2026, rozmowa 05. Zakres: commit `e308ea0d` na
gałęzi `claude/E10-generator-zgloszenia`, deterministyczny parser zdań generatora
(`llm/_impl/generator.py`: `_role_after`, `_before_is_foreign`, `_direction_after`, zmiany
w `parse_numbers`) i testy `tests/llm/test_llm_generator_roles.py`. Recenzja obowiązkowa:
warstwa LLM (tryb ścieżki produktu, pkt 5). Recenzent porównywał starą i nową wersję
na tych samych zdaniach przez `check_draft`.

## Ustalenia i poprawki

| Nr  | Waga   | Ustalenie                                                                                                                                                                                      | Poprawka                                                                                                                                                                              |
| --- | ------ | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| 1   | ważne  | Etykieta z „:” i nowa linia („Fee: 0.1% slippage: 0.05%”, „SL: 3% TP: 6%”, „Stop loss\n3%”): liczba brała etykietę następnej liczby; poprawny szkic dostawał naruszenie, zamiana przechodziła. | Fraza roli, za którą (po „:”, „=” albo przyimku) stoi liczba bez własnej frazy za sobą, nie jest rolą zza liczby (`_NUMBER_AFTER`); odstęp tylko w wierszu (`_GAP`, bez nowej linii). |
| 2   | ważne  | Próg EN bez przecinka („exit below 45% fee 0.1%”): 45% brało rolę kosztu.                                                                                                                      | Liczba z własnym kierunkiem progu i bez roli albo z rolą progu nie bierze roli zza siebie.                                                                                            |
| 3   | ważne  | „N% <rola> M%” bez spójnika („risk 2% take profit 6%”, „ryzyko 2% stop loss 1%”): liczba bez roli brała frazę następnej liczby.                                                                | Jak w 1, plus fraza obejmuje „loss”/„profit” (`_PHRASE_TAIL`), więc liczba za „stop loss” jest widoczna.                                                                              |
| 4   | ważne  | Dawny błąd: „obce” słowo przed liczbą i brak słowa za nią („enter above 60% with a 0.1% fee and exit below 45%”) dawało 45% rolę kosztu.                                                       | Liczba procentowa z obcym słowem przed sobą i bez frazy za sobą: bez roli.                                                                                                            |
| 5   | drobne | Przyimek za liczbą pomijał przeczenie („nie wchodź przy 60% lub powyżej”).                                                                                                                     | `_direction_after` bez kierunku przy przeczeniu w członie przed liczbą.                                                                                                               |
| 6   | drobne | „and below that” dawało kierunek poprzedniej liczbie.                                                                                                                                          | Lookahead: zaimek za przyimkiem (that, it, tego, niej, niego) albo liczba = przyimek nie dotyczy liczby przed nim.                                                                    |
| 7   | drobne | Luki w testach: brak przypadków negatywnych, mutacje spójnika „and” i odstępu bez spacji przeżywały, test właściwości tylko w jednym szyku.                                                    | Nowe przypadki dla ustaleń 1–6 i test właściwości: w każdym szyku (przed, za, mieszany) zamieniony szkic pary stop/take albo fee/slip ma naruszenie, a poprawny go nie ma.            |

Mutacje po poprawkach (wszystkie wykryte): bez kontroli liczby za frazą, bez warunku
własnego kierunku, bez roli None przy obcym słowie, bez przeczenia, bez zaimka, spójniki bez
„and”/„i”, odstęp z nową linią albo bez spacji, bez „loss”/„profit” we frazie. Kontrola „:”
za frazą okazała się zbędna (te przypadki łapie kontrola liczby za frazą) i została usunięta.

## Co recenzent sprawdził bez uwag

Pozycje po NFKC (ligatury, „％”, twarda spacja), „%” ze spacją, brak katastrofalnego
nawracania (regexy zakotwiczone), brak konfliktu z regułami EMA, okresu, kapitału i roku
(rola zza liczby tylko dla liczb procentowych), zdania PL z rolą przed liczbą bez zmian,
zamiana stop/take ze słowami za liczbami wykrywana, przyimek przed następną liczbą przy niej.

## Poza zakresem

#291 pkt 1–2 (okres spoza listy pominięty po cichu) wymaga nowego pola w API i zmiany panelu
(rozmowa 07); #295 N8, N11, N12 osobno. Płatnych wywołań modeli nie było.
