# Recenzja: ADR-0014 D1, wpis przejściowy E21a i lista rodzin z dowodem (23.12.2026)

Niezależny recenzent (osobny agent), obowiązkowy przy zmianie `gates/requirements.yaml`
(CLAUDE.md, „Tryb ścieżki produktu”, pkt 5). Recenzowany commit: `0dc90ba2`, osobny worktree.

## Co sprawdzono

- Mapy porównane programem z `origin/main`: jedyna różnica to E21a [G20c] → [G19a], w obu mapach;
  `sciezka`, E21b, E21c i E14a–c bez zmian.
- `gate_guard --ref origin/main` z nową mapą: zielony dla E21a, E20a–c; czerwony dla E21b, E21c, E14a.
- Testy: 216 zielonych; `check_requirements`: 0 błędów.
- 19 mutacji, 16 wykrytych. Przeżyły: M16 (po samym technicznym G20c można było wpisać wszystkie
  rodziny), M18 (zgodna zmiana testu i tabeli roadmapy; łapie ją tylko recenzja), M19 (inna lista
  w `api` niż w `_impl`).
- Nie sprawdzono: pełnego `scripts/tests`, pre-commit, CI tego commitu.

## Ustalenia i poprawki (asystent, 23.12.2026)

| Nr  | Waga    | Ustalenie                                                                 | Poprawka                                                                                                                                                          |
| --- | ------- | ------------------------------------------------------------------------- | ----------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| 1   | średnia | `PROVEN_FAMILIES` nikt nie czytał: `classify` dawało A przy pustej liście | `decide_class(rodzina, ocena)` jako jedyna publiczna droga do klasy; `classify` poza publicznym `api`; testy: każda rodzina, Hypothesis, podmiana listy, test AST |
| 2   | średnia | Test listy sprawdzał tylko techniczny `G20c.passed.json` (M16)            | lista musi wynikać z `docs/gates/G20c-rodziny.json` (dodatnia dolna granica po Holmie, numer przebiegu, stan rejestru)                                            |
| 3   | średnia | BA6 i BA8 nadal stoją: E21b → G21a → G20c, a plan tego nie mówił          | dopisane w `biurko-ai.md` i ADR-0014; wyjątku nie rozszerzono                                                                                                     |
| 4   | średnia | Sprzeczne zapisy w `koordynacja.md`, karcie E21, M51 i `testy.md`         | odnośniki do ADR-0014                                                                                                                                             |
| 5   | średnia | BA4 pod E21a omija część zakresu E14a i M6                                | BA-6 w ADR-0014: co idzie pod E21a, a co zostaje                                                                                                                  |
| 6   | drobna  | Zgoda dotyczyła strażnika i biurka, D1 obejmuje cały M4                   | BA-7 w ADR-0014: wykładnia oddzielona od słów właściciela                                                                                                         |
| 7   | drobna  | „Dowód G20c” dwuznaczny (techniczny albo ekonomiczny)                     | przy kartach A/B: „część ekonomiczna G20c”                                                                                                                        |
| 8   | drobna  | `CLAUDE.md`: biurko „działa”, choć go nie ma                              | „rusza po M4”                                                                                                                                                     |
| 9   | drobna  | Opis PR #498 nieaktualny, brak etykiety `macos`                           | poprawiony opis, etykieta dodana                                                                                                                                  |
| 10  | drobna  | Brak tego pliku w commicie                                                | dodany                                                                                                                                                            |
| 11  | drobna  | `test_proven.py` poza bramką                                              | wejdzie do `gates/G21a.yaml` (BA1)                                                                                                                                |

## Werdykt recenzenta

Do scalenia po poprawkach 1–4; ustaleń blokujących dla tej zmiany brak. Warunek dla BA2: karta,
dziennik i API odrzucają A/B dla rodziny spoza listy, a tryb cienia nie ma klas A i B.
