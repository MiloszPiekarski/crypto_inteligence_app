# Recenzja: sonda `restore-point` i bramka G3 (29.12.2026)

Niezależny recenzent (osobny agent, tylko odczyt repo, własny kontener PG 17.12 + TimescaleDB
2.32.1 z prawdziwymi migracjami). Zakres: `goatcash-probe`, `scripts/backup_restore_test.sh`,
testy. **Werdykt: bez uwag blokujących; nie znaleziono scenariusza fałszywej zgodności ani nowych
możliwości klucza sondy.**

| Uwaga | Opis                                                                                                                                                         | Co zrobiono                                                                       |
| ----- | ------------------------------------------------------------------------------------------------------------------------------------------------------------ | --------------------------------------------------------------------------------- |
| W1    | bramka nie wykrywała niezawodnie utraty REPEATABLE READ (4 z 6 prób przechodziły), bo zapisy szły do tabeli liczonej jako pierwsza                           | zapisy do osobnej `z_zapisy`, liczonej na końcu; duża `a_ciezka` bez zapisów      |
| D1    | okno fałszywego alarmu obejmuje fsync zatwierdzenia (13,7% punktów przy 20 zatwierdzeniach/s, 50,3% przy 200/s); na stagingu dziś ułamek procenta (szacunek) | zapisane w opisie funkcji; gdyby zaczęło przeszkadzać: ponowienie z nowym punktem |
| D2    | rekompresja, `drop_chunks` i TRUNCATE w trakcie liczenia nie trzymają się ujęcia (tylko fałszywy alarm)                                                      | zapisane w opisie funkcji                                                         |
| D3    | błąd SQL w sondzie bez komunikatu Postgresa                                                                                                                  | sonda wypisuje komunikat; test                                                    |
| D4    | bramka padała na systemowym Pythonie 3.9 z macOS                                                                                                             | `uv run --frozen python`                                                          |
| D5    | możliwe zawieszenie, gdy sesja zapisów nie wystartuje (przypuszczenie)                                                                                       | jawny błąd zamiast czekania                                                       |
| D6    | nieaktualny nagłówek `restore-test.yml`                                                                                                                      | poprawiony                                                                        |
