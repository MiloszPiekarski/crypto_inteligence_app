# Recenzja: cały mózg w krachach i szybszy skan na żywo (BA3)

- **Data:** 24.12.2026. **Recenzent:** osobny agent. **Commit:** 4e6f22b8.
- **Werdykt pierwszej rundy:** nie scalać przed naprawą uwag 1 i 2.
- **Werdykt drugiej rundy** (034b239c): można scalić, uwagi 1–6 zamknięte.

## Co potwierdził

- Szybszy skan (tylko ostatnia świeca) daje te same okazje: 260 losowych serii, 0 różnic.
- Zablokowany detektor na żywo dalej milczy.
- W cenach i fundingu nie ma zaglądania w przyszłość.
- Kontroler dostaje kapitał z tej samej minuty i dolicza zlecenia z tego samego cyklu.

## Uwagi

| Nr  | Ocena     | Uwaga                                                                                  | Co zrobiono                                                                                                   |
| --- | --------- | -------------------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------- |
| 1   | blokuje   | Czerwony test odczytu stanu rynku w pętli                                              | Test sprawdza teraz całą domyślną drogę razem z blokadą detektora                                             |
| 2   | blokuje   | Przebieg bez par, świec albo odczytu kończył się sukcesem                              | Okno wymaga 95% minut BTC, co najmniej 5 par i 80% par z kompletem oraz choć jednego odczytu; inaczej kod 1   |
| 3   | poprawić  | Testy nie pilnowały, czy kontroler dostaje kapitał i ruch BTC                          | Test z krachem w oknie porównuje jedno i drugie z danymi                                                      |
| 4   | poprawić  | Po dziurze w minutach powstawały okazje, których na serwerze nie ma                    | Świece tylko po ostatniej dziurze, jak na żywo                                                                |
| 5   | poprawić  | Para z późniejszym debiutem była znana od początku okna                                | Para pojawia się z pierwszą świecą                                                                            |
| 6   | poprawić  | Limity obu poleceń nie mieściły się w limicie zadania                                  | Dwa kroki: 80 minut i 3,5 godziny                                                                             |
| 7   | drobiazgi | Workflow poza testem flag, niepilnowany licznik kupna w spadku, niepełna lista założeń | Dopisane. Po dziurze w świecach BTC kontroler zna tylko bieżące 15 minut: zapisane w raporcie, nie naprawione |

## Druga runda

| Uwaga                                                                                                                   | Co zrobiono                                              |
| ----------------------------------------------------------------------------------------------------------------------- | -------------------------------------------------------- |
| OKX nie ma fundingu przed 31.08.2021, więc w krachach z 2020 i maja 2021 nie będzie odczytu wzrostu ani strategii carry | Zapisane w założeniach i ADR; raport wymienia takie okna |
| Okno bez zgód widać było tylko, gdy zgód nie było nigdzie                                                               | Raport wymienia każde okno bez zgód                      |
| Próg 80% par i wymóg odczytu bez testu                                                                                  | Dopisane testy, także równo na progu                     |
| Próg nie widzi par bez plików                                                                                           | Raport wymienia brakujące pary                           |
| Test poślizgu nie pilnował prowizji                                                                                     | Test sprawdza dokładny koszt wyjścia                     |

Tych ostatnich poprawek recenzent nie oglądał; zmieniają raport i testy, nie decyzje.

## Czego nikt jeszcze nie sprawdził

- Prawdziwej historii: czy pięć okien ma komplet świec i 31 dni wcześniejszych danych.
- Czasu na serwerze (szacunek: 1,5 godziny na szybkim procesorze, limit 3,5 godziny).
