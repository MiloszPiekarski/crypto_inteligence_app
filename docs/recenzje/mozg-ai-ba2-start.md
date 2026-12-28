# Niezależna recenzja startu Mózgu AI (BA2, ADR-0014 BA-17 i BA-19, 26.12.2026)

- **Co recenzowano:** wpis `MEASURED` po trzecim pomiarze detektora, włączenie reguły alarmu, opis pomiaru.
- **Dlaczego:** po tym wpisie mózg zaczyna dziennik i handluje wirtualnym portfelem na serwerze.
- **Kto:** osobny agent, tylko odczyt, próby na własnej kopii. Warunki przeliczył sam z surowego logu przebiegu
  51945354287.
- **Wynik:** można scalać po PR zespołu agentów. Wszystkie warunki BA-19 spełnione, wyjaśnienie 2021 r. uczciwe,
  odczyt na żywo zgodny z pomiarem (498 porównań bez różnic), brak drogi do prawdziwego zlecenia i do karty A/B.
- **Czego nie sprawdził:** serwera (arm64, prawdziwa giełda, obecne p95), `compose_staging_test.sh`, testów z bazą,
  `terraform plan`, surowej historii.

## Ustalenia i poprawki

| Nr  | Waga    | Ustalenie                                                                            | Poprawka                                                                                             |
| --- | ------- | ------------------------------------------------------------------------------------ | ---------------------------------------------------------------------------------------------------- |
| 1   | ŚREDNIA | Plan „powyżej 70% zatrzymamy” bez miernika, a `stop` działał do następnego wdrożenia | `stream load` (doba po dobie), trwały wyłącznik `.brain-off`, workflow `brain-switch`, zapis w BA-17 |
| 2   | NISKA   | Nowe pole wpisu nie wymusza drugiego portfela                                        | poprawione uzasadnienie kolejności w BA-19                                                           |
| 3   | NISKA   | BA-19 mówiło „dziś pole jest puste”                                                  | poprawione zdanie                                                                                    |
| 4   | NISKA   | Bez stawek mózg nie nazywa tylko wzrostu; inne stany zostają                         | poprawione zdanie w `regime-2026-12-24.md`                                                           |
| 5   | NISKA   | Druga przerwa w stawkach to najpewniej jedno rozliczenie                             | dopisany rachunek i brak hossy 2020–2021 w pomiarze „wzrostu”                                        |
| 6   | DROBNA  | Literówka w `MEASURED` przechodzi testy                                              | bez zmian: skutek jest bezpieczny (mózg nie rusza), a przebieg wdrożenia mówi, że czeka              |

## Druga runda (poprawki)

**Wynik:** można scalać. Na prawdziwym Dockerze wyłącznik przetrwał trzy wdrożenia z czyszczeniem obrazów,
a `wlacz` po zmianie silnika sprawdził dziennik starym obrazem. p95 z `stream load` zgodne z raportem G20a.

| Nr  | Waga          | Ustalenie                                                                         | Poprawka                                     |
| --- | ------------- | --------------------------------------------------------------------------------- | -------------------------------------------- |
| 1   | NISKA/ŚREDNIA | „Doba po i przed” tylko przy uruchomieniu 24 h po starcie                         | dopisane w runbooku i BA-17                  |
| 2   | NISKA         | Zatrzymanie w chwili startu i zerwane ssh wdrożenia: mózg działał mimo wyłącznika | drugie zatrzymanie pod blokadą `brain-up.sh` |
| 3   | NISKA         | Zatrzymanie czekało w kolejce za pomiarem albo startem                            | osobna grupa `concurrency` na akcję          |
| 4   | NISKA         | Testy nie pilnowały, że błąd daje czerwony przebieg                               | zakaz `\|\|` i `;` w poleceniach zdalnych    |
| 5   | NISKA         | Nieścisłe zdania o panice, stawkach, formacie wpisu, W4 i `wlacz`                 | poprawione                                   |
| 6   | DROBNA        | `stream load` kończył się wyjątkiem na wpisie, który nie jest obiektem JSON       | taki wpis jest pomijany, test                |

## Dopisek 28.12.2026: fałszywa awaria giełdy w pierwszym cyklu

Niezależny recenzent, tylko odczyt i próby na kopii. **Wniosek: można scalić.** Pierwszy start na
stagingu (28.12.2026, 01:13 UTC) dał w pierwszym cyklu odmowę `exchange` i godzinę wyciszenia: całe
okna 20 par to 500 zapytań, przy 8 na sekundę ok. 62 s, a termin ponowień to 20 s.

| Uwaga                                                                                                      | Waga                   | Co zrobiono                                                                                                                           |
| ---------------------------------------------------------------------------------------------------------- | ---------------------- | ------------------------------------------------------------------------------------------------------------------------------------- |
| Sieci nie ma przy starcie: długie pobranie wypada w drugiej minucie i fałszywa awaria wraca                | średnia/niska          | poprawione jak w propozycji: nowy termin po każdym pobraniu dłuższym niż 20 s, raz na minutę; test w obu wariantach pada bez poprawki |
| Restart w ciągu godziny po dużym ruchu BTC liczy ten ruch jeszcze raz i przedłuża wyciszenie (`_btc_move`) | niska, sprzed poprawki | dług: działa w stronę ostrożności                                                                                                     |
| Zatrzymanie nie przerywa trwającego pobrania; Docker kończy proces po 30 s                                 | niska, sprzed poprawki | dług: wpis nie powstaje, dziennik bezpieczny                                                                                          |

Recenzent sprawdził na atrapie, że prawdziwa awaria połowy par i krach w trakcie pobierania nadal
włączają wyciszenie, a format dziennika i wersja silnika się nie zmieniają. Nie sprawdzał prawdziwej
giełdy ani serwera. Ostatecznej wersji testu już nie oglądał.
