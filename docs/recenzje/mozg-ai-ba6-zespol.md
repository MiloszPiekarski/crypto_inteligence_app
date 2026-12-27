# Recenzja: zespół agentów, część 1 (BA6) i alarm o zatrzymanym mózgu

- **Data:** 25.12.2026. **Recenzent:** osobny agent, bez udziału w pisaniu kodu.
- **Zakres:** 12 agentów liczonych z danych (`brain/_impl/team.py`), plik minutowy ze zbierania
  (`stream/_impl/tape.py`, `brain/_impl/tape.py`), zapis głosów (migracja 0032), metryka i alarm.
- **Wniosek:** można scalić. Nie znaleziono drogi, którą głos agenta zmienia decyzję albo dziennik, ani
  błędu wzoru, znaku czy jednostki o dużym skutku.

## Co sprawdził

- 45 mutacji (celowych błędów w kodzie): testy wykryły 41. Trzy z czterech pozostałych to uwagi niżej, czwarta
  dziś niczego nie zmienia.
- Dziennik jest identyczny bez zespołu, z zespołem i z zespołem, który się psuje.
- Jednostki i źródła: funding przy odstępie 1, 8 i 16 godzin, otwarte pozycje w monecie bazowej,
  likwidacje tylko z Bybit wobec obrotu Bybit.
- Obciążenie: 20 par na dwóch giełdach to najwyżej 0,16 s na minutę w zbieraniu i 0,02 s odczytu w mózgu.

## Uwagi i co z nimi

| Uwaga                                                                                     | Waga    | Co zrobione                                                                                |
| ----------------------------------------------------------------------------------------- | ------- | ------------------------------------------------------------------------------------------ |
| Przejęty mózg mógłby podrobić metrykę kopii zapasowej i uciszyć jej alarm                 | średnia | Osobny eksporter mózgu; kolektor bierze z niego dokładnie jedną nazwę; testy w obie strony |
| Nic nie pilnowało, że plik dla agentów powstaje w pracy ciągłej                           | średnia | Test przez prawdziwą pętlę procesu                                                         |
| Jedna wiadomość giełdy z przyszłą chwilą wyciszała siedmiu agentów dla wszystkich par     | średnia | Zbieranie usuwa minuty z przyszłości                                                       |
| Zapis głosów bez łącznego limitu czasu                                                    | niska   | Jedno polecenie na tabelę i limit 5 s na polecenie, czyli najwyżej ok. 10 s                |
| Ta sama okazja dostawała komplet głosów co minutę przez godzinę                           | niska   | Spóźnione powtórki nie dostają głosów. Czas przechowywania głosów do ustalenia (dług)      |
| Średnia cena ważona obrotem stale zawyżona przy dwóch giełdach                            | niska   | Odległość liczona na każdej giełdzie osobno; test ze stałymi, różnymi cenami               |
| Dwie luki w testach (kolejność kart, transakcja zapisu)                                   | niska   | Oba testy dodane                                                                           |
| Minuta, w której zbieranie wstało, liczy się jako pełna; migracja 0032 bez limitu blokady | drobna  | Bez zmian. Tabela jest pusta, dopóki mózg nie działa na serwerze                           |

Własne testy wykryły jeszcze jeden błąd: przy cenie indeksu bliskiej zeru agent podawał liczbę bez sensu.
Teraz wynik poza rozsądnym zakresem to brak danych z powodem.

## Czego nie sprawdzono

Grafany i `terraform plan`, pełnego testu stagingu, czasu migracji na dużym dzienniku, pamięci całego mózgu wobec
limitu 768 MB i dłuższej pracy na żywych danych.
