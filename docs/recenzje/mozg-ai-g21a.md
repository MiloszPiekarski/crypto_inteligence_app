# Recenzja: definicja bramki G21a (E21a, Mózg AI krok M4)

Data: 29.12.2026. Niezależny recenzent (osobny agent), na kopii kodu, z mutacjami. Werdykt pierwszej rundy:
**nie można scalić w tej postaci**; po uwadze 1 (konieczna) i uwagach 2–5 definicja będzie wiarygodna.

| Nr  | Waga      | Uwaga                                                                          | Co zrobiono                                                                                                                                                                                                 |
| --- | --------- | ------------------------------------------------------------------------------ | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| 1   | krytyczna | `brain-regime` zielony także przy niespełnionych warunkach detektora           | Kod 1, gdy jest choć jeden niespełniony warunek. Test obu wyników. Zaliczenie detektora z 26.12 zostaje: opierało się na treści raportu                                                                     |
| 2   | średnia   | Dowód wskazuje commit, a pomiar liczy obraz z serwera, być może starszy        | `scripts/ci/measured-code.sh` porównuje kod modułów mózgu z obrazem i przerywa przy różnicy. Oba krachy idą w jednym kontenerze, bo wdrożenie w trakcie usuwa stare obrazy                                  |
| 3   | średnia   | Krachy całego mózgu mogły być zielone bez jednej transakcji                    | Kod 1, gdy zgód we wszystkich pięciu oknach jest 0                                                                                                                                                          |
| 4   | średnia   | Zgubienie kursu stablecoina między giełdą a strażnikiem niewidoczne dla testów | Test od odpowiedzi giełdy (0,98) do odmowy `depeg` w tym samym cyklu                                                                                                                                        |
| 5   | średnia   | Kryterium mówi o statusie giełdy, a mózg go nie czytał                         | Mózg co minutę czyta ogłoszone przerwy OKX (ADR-0014 BA-22), testy od odpowiedzi giełdy do odmowy                                                                                                           |
| 6   | niska     | Próg 15% i ruch BTC niesprawdzone tuż przy granicy                             | Przypadki 8500,01 USD i 5,0001%                                                                                                                                                                             |
| 7   | niska     | „5 pozycji na początku krachu” niesprawdzane dosłownie                         | Raport podaje ich liczbę na szczycie BTC przed spadkiem, kryterium doprecyzowane jawnie (BA-22)                                                                                                             |
| 8   | niska     | Próba 100 decyzji jednostajna                                                  | W próbie są też krach BTC, odklejony stablecoin, przerwa giełdy, stare dane, wstrzymania po newsach, zatrzymanie, czekające limity, oceny modeli i oba horyzonty; każdy z głównych przypadków jest wymagany |

Do tego ¼ Kelly liczona niezależnie ułamkami zwykłymi na 300 losowych parach (do 1e-9).

## Druga runda (29.12.2026, commit 4b9b7fcf)

Uwagi 1–4 i 6–8 zamknięte, mutacje z pierwszej rundy wykryte. Wersja silnika bez zmian, dziennik z 831 wpisami
zapisany starym kodem sprawdza się bez różnic. Werdykt: **można scalić po usunięciu „99” z listy niegroźnych
usług**. Poprawek po drugiej rundzie recenzent już nie oglądał.

| Nr  | Waga    | Uwaga                                                                                     | Co zrobiono                                                                   |
| --- | ------- | ----------------------------------------------------------------------------------------- | ----------------------------------------------------------------------------- |
| 1   | średnia | Typ 99 uznany za niegroźny, a pod nim OKX ogłosiło przenosiny serwera handlu (04.08.2026) | Usunięty z listy; test na prawdziwych ogłoszeniach z repo; cała lista w BA-22 |
| 2   | niska   | Panel podawał zły powód przy ogłoszonej przerwie i przy braku samego statusu              | Teksty obejmują oba przypadki                                                 |
| 3   | niska   | Typ 9 bez testu                                                                           | Test porównuje całą listę usług                                               |
| 4   | niska   | Porównanie kodu z serwerem nie widziało zmiany bibliotek                                  | Porównywany jest też `uv.lock`                                                |

Niesprawdzone przez recenzenta: prawdziwe przebiegi `brain-regime` i `brain-crash`, macOS, krachy na prawdziwej
historii.
