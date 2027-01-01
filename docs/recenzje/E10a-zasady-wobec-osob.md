# Recenzja: zasady wobec osób i karta zdarzenia (E10a część 2)

Niezależny recenzent (osobny agent), dwie rundy 28.12.2026, rozmowa 05. Zakres: gałąź
`claude/E10-dalej`: `events/_impl/person.py` (karta zdarzenia o osobie), `events/_impl/card.py`
(ogólna karta zdarzenia), `events/_impl/reaction.py` (`continuation`, `MIN_EVALUATED`), zbiór
50 przypadków `tests/events/person_cases.py`, testy `test_events_persons.py`
i `test_events_card.py`, plik przeglądu ręcznego `docs/gates/G10a-osoby.md`, cel
`events-persons-test`. Wymagania: Fundamenty, „Zasady dotyczące osób i plotek”; roadmapa E10a,
„Wynik dla użytkownika: karta zdarzenia” i tabela „Testy”; ADR-0011 pkt 2 (żadna „pewność”
w okolicy 50%).

## Runda 1 (commit `f30bf6db`): 30 mutantów, 13 przeżyło

| Nr  | Waga   | Ustalenie                                                                                                                                | Poprawka                                                                                                                                                            |
| --- | ------ | ---------------------------------------------------------------------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| 1   | błąd   | Nazwa podmiotu z newsów: podkreślnik („Alpha_Jan_Kowalski”), homoglify, brak diakrytyków, inicjały i przydomki przepuszczały osobę.      | Przebudowa: nazwa podmiotu **tylko z rejestru podmiotów** (`entity` → `org_names`); tekst z newsów nie trafia do karty w żadnym polu.                               |
| 2   | ryzyko | Właściciel źródła brany z wiadomości (deklaracja): „Reuters” i „reuters ” albo jedno źródło z dwoma właścicielami dawały „niezależność”. | Właściciel i nazwa źródła z **rejestru źródeł** (`SourceInfo`, `registered`).                                                                                       |
| 3   | ryzyko | Odnośnik niezwiązany ze źródłem (`https://a.pl@zly.example/`).                                                                           | `valid_url`: host w domenach źródła z rejestru.                                                                                                                     |
| 4   | ryzyko | `source`, `owner`, `assets` z newsów bez kontroli (imię w handlu konta, zarzut w „aktywie”).                                             | Źródła z rejestru, aktywa filtrowane do uniwersum (także w ostrożności).                                                                                            |
| 5   | ryzyko | Puste `person` wyłączało kontrolę osoby.                                                                                                 | `ValueError`.                                                                                                                                                       |
| 6   | drobne | Przegląd ręczny bez odnośników i aktywów; same łagodne przypadki.                                                                        | Plik przeglądu pokazuje odnośniki i aktywa; zbiór ma przypadki wrogie (ten sam właściciel, źródło spoza rejestru, obca domena, dane logowania w adresie, cyrylica). |
| 7   | drobne | Luki testów: `suspicious` i próg wiarygodności w cytowaniu, walidacja adresu, granice `_STEM`, „pierwszy w kolejności”.                  | Testy dopisane (runda 2 sprawdziła, próg wiarygodności dopiero po rundzie 2).                                                                                       |

## Runda 2 (commit `be301859`): 31 mutantów, 7 przeżyło

| Nr  | Waga   | Ustalenie                                                                                                                                    | Poprawka                                                                                                                                           |
| --- | ------ | -------------------------------------------------------------------------------------------------------------------------------------------- | -------------------------------------------------------------------------------------------------------------------------------------------------- |
| 1   | błąd   | Ukośnik wsteczny w hoście (`https://zly.example\.a.example/x`) przechodził, a przeglądarka idzie na `zly.example`.                           | Odrzucany `\`; w części hosta tylko `a-z0-9.-` (bez portu i danych logowania).                                                                     |
| 2   | błąd   | Źródło spoza rejestru dostawało osobnego właściciela na każdą wiadomość: ta sama wiadomość dwa razy potwierdzała zdarzenie w ogólnej karcie. | Źródło spoza rejestru nie potwierdza (wiadomość odpada); jego dementi zostaje (ostrożny kierunek).                                                 |
| 3   | błąd   | NFKD nie rozkłada ł, ø, đ itd.: „Lasica Labs” przy osobie „Paweł Łasica” przechodziło.                                                       | Tablica zamian liter bez rozkładu w porównaniu.                                                                                                    |
| 4   | ryzyko | Homoglif w polu osoby (cyrylickie „о” w nazwisku).                                                                                           | Osoba spoza pisma łacińskiego daje nazwę ogólną podmiotu.                                                                                          |
| 5   | ryzyko | Zdarzenie o osobie podane do `event_card` omijało zasady wobec osób; flaga „oficjalny” z wiadomości dawała potwierdzenie.                    | `EventFacts.about_person` → `ValueError`; „oficjalny” tylko dla źródła przypisanego w rejestrze do podmiotu zdarzenia (`SourceInfo.official_for`). |
| 6   | ryzyko | Karta mogła pokazać scenariusz już unieważniony przez bieżący ruch.                                                                          | `invalidated`: unieważniony scenariusz daje „brak przewagi”.                                                                                       |
| 7   | ryzyko | `publish_direction` bez minimalnej liczby prognoz.                                                                                           | `MIN_EVALUATED` = 100 prognoz walk-forward (decyzja asystenta: przy 10 koszykach ECE średnio 10 na koszyk).                                        |
| 8   | ryzyko | Wyciek przyszłości zależny od wywołującego (kierunek przed końcem okna szoku, bieżące zdarzenie w historii).                                 | Kierunek dopiero po `EventFacts.shock_ms`; historia tylko ze zdarzeń sprzed bieżącego.                                                             |
| 9   | drobne | Mutanty: próg wiarygodności w cytowaniu, granice 60% i 40%, ocena dla typu zdarzenia, model zamiast punktu odniesienia.                      | Testy dopisane; po poprawkach 13 mutacji (te i nowe zabezpieczenia) wykrytych.                                                                     |

Po poprawkach rundy 2 test właściwości (Hypothesis) wykrył regresję z poprawki nr 2: odrzucenie
wiadomości spoza rejestru przesuwało indeksy, a odnośniki są przypisane po indeksie, więc karta
z dwoma poprawnymi źródłami mogła nie powstać. Cytowanie liczone jest z oryginalnej listy
wiadomości, lista po rejestrze służy tylko weryfikacji; test na źródło spoza rejestru na początku
listy w obu kartach.

## Znane ograniczenia

Rejestr podmiotów jest zaufany: nazwa zapisana z rozdzielonymi literami („K-o-w-a-l-s-k-i”),
cyframi zamiast liter albo inicjałami osoby przejdzie kontrolę; rejestr prowadzi zespół, nie
newsy. Domeny w rejestrze w zapisie Unicode (IDN) nie pasują do adresów (odmowa ostrożna). Adres
odnośnika może zawierać tytuł artykułu: decyzja asystenta (zgoda ogólna właściciela 16.12.2026),
że to cytat cudzej publikacji; panel pokazuje nazwę źródła jako tekst odnośnika, adres tylko
w `href` (do sprawdzenia przy integracji panelu, rozmowa 07). Kalibracja na prawdziwej bazie
historycznej czeka na katalog zdarzeń M5; przegląd ręczny 50 kart czeka na właściciela.
