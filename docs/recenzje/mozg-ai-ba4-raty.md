# Recenzja: wyjście na raty (BA4, BA-18)

- **Data:** 24.12.2026. **Recenzent:** osobny agent, bez udziału w pisaniu kodu.
- **Zakres:** etykieta laboratorium, biurko papierowe, wyniki, dziennik, badanie (`labels.py`,
  `desk.py`, `results.py`, `journal.py`, `study.py`, `cli.py`).
- **Wniosek:** można scalić. Błędu w pieniądzach ani zaglądania w przyszłość nie znaleziono.

## Co sprawdził

- Trzy transakcje policzone ręcznie (long, short, funding poznany po pierwszym celu): zgodne.
- Własny model na ułamkach, bez kodu projektu: 6500 losowych historii z ratami, zgodne powód wyjścia,
  wynik, koszty, R i gotówka.
- Jeden cel przed zmianą i po niej: 5500 historii na biurku i 20 000 etykiet, wyniki identyczne.
- Strażnik w krachach z kartami na dwa cele: 171 transakcji z ratą, 0 naruszeń.

## Uwagi i co z nimi

| Uwaga                                                                                                          | Waga    | Co zrobione                                                                                                                                                   |
| -------------------------------------------------------------------------------------------------------------- | ------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Po zużytej próbie na zamrożonym okresie dało się spróbować jeszcze raz z ratami                                | średnia | Blokada obejmuje oba plany wyjścia; test w obie strony, dla pary i łącznie                                                                                    |
| Zasada wyboru planu niejednoznaczna: granica zależna od innych rodzin, różne transakcje, wybór na oknie dowodu | średnia | Osobne polecenie `plans`: te same transakcje, stały próg, tylko dane sprzed okna dowodu, jedno porównanie na giełdę. Zastąpiło planowany `brain-study-scaled` |
| `brain-frozen` mierzy wejście po rynku, a karty wystawiają limit                                               | średnia | Zapisane w BA-18: uzgodnić przed próbą G20c                                                                                                                   |
| Horyzont i wejście nadal mają osobne próby na zamrożonym okresie                                               | średnia | Bez zmian (M60, M61), zapisane w BA-18                                                                                                                        |
| Nowy silnik nie czyta starszego dziennika                                                                      | niska   | Zapisane w BA-18: zwykła zmiana reguł według BA-17                                                                                                            |
| Test nie pilnował wartości pozycji po racie                                                                    | niska   | Asercja dodana                                                                                                                                                |
| Krachy w testach mają tylko karty z jednym celem                                                               | niska   | Dług: sprawdzić przed włączeniem rat na żywo                                                                                                                  |
| Karta pisze „połowa”, gdy po zaokrągleniu wychodzi zero                                                        | drobna  | Karta mówi o zaokrągleniu w dół                                                                                                                               |

## Czego nie sprawdzono

- Prawdziwej historii. Polecenie `plans` powstało po recenzji.
- Porównanie `plans` ma testy asystenta: wartości policzone ręcznie, 400 losowych układów bez różnicy
  i 20 z prawdziwą, 9 z 9 wstrzykniętych usterek wykrytych.
