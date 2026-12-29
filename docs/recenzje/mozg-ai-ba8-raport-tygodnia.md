# Recenzja: raport tygodnia Mózgu AI (E21b, BA8, część 5)

Data: 29.12.2026. Niezależny recenzent (osobny agent), na kopii kodu i prawdziwym Postgresie z testów.
Werdykt: **można scalić po poprawkach** (punkty 1 i 2 przed scaleniem). Bez uwag krytycznych i wysokich.
Poprawek po recenzji recenzent nie oglądał drugi raz; sprawdzają je testy z tabeli.

| Nr  | Waga    | Uwaga                                                                                    | Co zrobiono                                                                                                                                                                                  |
| --- | ------- | ---------------------------------------------------------------------------------------- | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| 1   | średnia | Pełny tydzień przy 40 kartach w cyklu liczył się ok. 16 s, dłużej niż czeka panel (15 s) | Wpis rozbiera Python zamiast bazy, odczyt po 4 godziny (limit 5 s dotyczy kawałka), panel czeka na raport 30 s. Ten sam przypadek: 5,5 s. Polecenie odróżnia przekroczony czas od braku bazy |
| 2   | średnia | Raport na serwerze nie mówił o nieczytelnych wpisach ani o poleceniach właściciela       | Oba zdania są w podsumowaniu, więc panel, API i log mówią to samo. Test                                                                                                                      |
| 3   | niska   | Okazja sprzed północy, zauważona dopiero po przerwie, znikała z obu dób                  | Dobę czyta się z zapasem 65 minut, bo tak długo skaner powtarza okazję. Test                                                                                                                 |
| 4   | niska   | „Skanery nie znalazły żadnej okazji”, gdy mózg stał                                      | Wtedy zdanie brzmi „Nie wiadomo, ile było okazji.” Test                                                                                                                                      |
| 5   | niska   | Pamięć dób mogła pokazać dane z innego dziennika                                         | Przed użyciem pamięci sprawdzana jest suma ostatniego znanego wpisu, a zależy ona od całego łańcucha. Test: dziennik z tym samym numerem i inną sumą                                         |
| 6   | niska   | W czasie pierwszego liczenia szukanie w dzienniku dostawało błąd                         | Doba na raz, między dobami blokada wraca. Test                                                                                                                                               |
| 7   | niska   | Nic nie pilnowało, żeby stary tydzień nie zawierał późniejszych transakcji               | Test                                                                                                                                                                                         |

Niesprawdzone przez recenzenta: szybkość na serwerze (arm64) i prawdziwy rozmiar wpisów, workflow
`raport` na prawdziwym stosie, panel w przeglądarce, pamięć procesu API przy pierwszym odczycie.
