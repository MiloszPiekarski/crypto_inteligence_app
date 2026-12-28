# Niezależna recenzja definicji bramki G4 (rozmowa 03), 21.12.2026

Recenzent: osobny agent (dostał kod i zasady bramek, bez wniosków autora). Zakres: `gates/G4.yaml`,
cele w `Makefile`, bramka „4” w `gate-next`. Odpowiedź autora: na końcu.

Uwaga: w trakcie recenzji drzewo robocze repo zostało przełączone przez inną sesję na
`claude/E4-binance-coinbase`, więc 06f93a1 sprawdzałem w kopii z `git archive`
((kopia robocza recenzenta)).

## Sprawdzone uruchomieniem

- `gate.load_gate(gates/G4.yaml)`: wczytuje się, 7 sprawdzeń, `reports: [docs/gates/G4.md]`; `skip_on_ci_os` z `reason` poprawne.
- `pytest scripts/tests` na 06f93a1: **pada `test_workflows.py::test_evidence_workflow_cannot_pass_by_accident[G4:marketdata-contract]`** (brak `.github/workflows/marketdata-contract.yml`, jest dopiero w #431). Dwa inne błędy to artefakt kopii bez `.git`.
- Uniwersum na 06f93a1: 20 par, `Universe.exchanges` to sztywno `(primary, secondary)`, `SOURCES` = okx, bybit, więc `marketdata-universe-g4` dziś pada (zgodnie z zamiarem).

## Blokery

1. **72 h bez interwencji i lag ≤ 60 s nie są sprawdzane nigdzie** (gates/G4.yaml, blok `evidence`). Komentarz w nagłówku twierdzi, że bramka nie przejdzie bez raportu 72 h, ale nie ma ani workflow, ani `local`-raportu, który to wymusza. Scenariusz: po rozszerzeniu uniwersum zielone CI + jeden zielony `data-report` + jeden `contract` dają dowód mixed bez 72 h. Poprawka: dowód (workflow albo raport lokalny z nagłówkiem gate_guard) liczący ciągłość heartbeat/cykli ≥ 72 h, brak restartów/ręcznych akcji, 0 luk bez opisu w oknie 72 h i lag p100 ≤ 60 s, z kodem ≠ 0 przy niespełnieniu.
2. **Test kontraktowy przechodzi przy `blocked` dla wszystkich giełd poza jedną** (#431, `contract.py` `exit_code`: zielono, gdy brak `changed/unreachable` i ≥ 1 `ok`). Bybit (giełda uniwersum) z runnera w USA zwykle `blocked`, więc dowód „każdej giełdy” = tylko OKX. Do tego gate_guard sprawdza jeden przebieg, a kryterium mówi „codzienny”. Poprawka: dla dowodu G4 wymagać `ok` dla każdej giełdy z uniwersum (np. przebieg z serwera staging dla blokowanych regionów albo flaga `--require-all`), i N kolejnych zielonych dób (np. 7) albo raport serii.
3. **Kolejność scalania**: sam 06f93a1 psuje CI (test_workflows, pkt wyżej), a `marketdata-g4-test` odwołuje się do `test_contract.py` (#431) i `test_macro.py` (#435), których na main nie ma (#437 i #430 już są). PR G4 scalać dopiero po #431 i #435 z rebase albo bez wpisu `marketdata-contract` i bez tych plików w celu Makefile.

## Ostrzeżenia

4. **Weryfikacja 500 świec (#437, `verify.py` `VerifyResult.ok`)**: `missing_at_source` nie obniża wyniku, a `sampled` nie musi wynosić 500. 500 wylosowanych „już niedostępnych” albo baza z 10 świecami daje OK. Poprawka: `sampled >= 500 and matched == sampled - len(missing)` z limitem `missing` (np. 0 albo ≤ 1% jawnie). Agregaty: `agg_periods > 0` wystarcza, tylko 4 pierwsze pary i 4 h z 1 h zamiast 1 h z 1 min (odstępstwo od karty E4: trzeba je zapisać jawnie w dokumentacji, nie tylko w docstringu); okresy bez odpowiednika na giełdzie pomijane po cichu.
5. **`marketdata-universe-g4` da się spełnić duplikatami** (Makefile:80): `len(u.exchanges)` liczy krotkę, nie zbiór, nie sprawdza `⊆ SOURCES` ani „pary na ≥ 2 giełdach”. Raport `print_report` też liczy `len*len`, więc duplikaty giełd przechodzą oba sprawdzenia. Poprawka: `len(set(u.exchanges)) >= 4 and set(u.exchanges) <= set(SOURCES)`, unikalne symbole (już jest) i n ≥ 150.
6. **Raport staging nie wiąże obrazu z uniwersum** (data-report.yml): raport liczy się z `load_universe()` obrazu `.image-tag`, który może być starszy niż commit CI. Zielony raport dla 20 par + zielone CI z 150 parami = dowód. Poprawka: raport wypisuje i sprawdza liczbę par/giełd (≥ 150/4) i commit obrazu = commit ≥ CI.
7. **Toxiproxy (E4-12) i „4 giełdy” w normalizacji** pominięte bez jawnej decyzji: `marketdata-resilience-test` to atrapy (bez zerwania połączenia i przerwy 10 min), `test_normalization.py::fixtures_complete` wymaga tylko okx/bybit. Albo dodać, albo zapisać odstępstwo w testy.md/ADR.
8. `data-report` ma `timeout-minutes: 30`; 150 par x 4 giełdy od 2023 + 500 zapytań weryfikacji może się nie zmieścić (przypuszczenie, niezmierzone).

## Drobne

9. `data-report.yml` na origin/main ma już `report --verify` (#437 scalony, sprawdzone `git show origin/main`); `VerifyResult.ok` na main bez zmian, więc ustalenie 4 obowiązuje.
10. Komentarz w ci.yml poprawny; macierz `gate-next` ["20a", "4"] nie koliduje z `gate` (tam "4p"), nazwa joba = `ci_job_name("G4")`.

## Zgodność z mechanizmem (OK)

Format pól (`gate`, `stage`, `criteria`, `checks`, `evidence.workflows.*.{workflow,job,events}`, `reports`) zgodny z gate.py/gate_guard; `reports` wymaga docs/gates/G4.md (dziś brak, więc bramka czerwona również z tego powodu).

## Odpowiedź autora (21.12.2026)

| Ustalenie                                 | Decyzja                                                                                                                                                                                                                                                             |
| ----------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| 1. 72 h i lag nie sprawdzane              | poprawione: raport liczy brakujące świece w ostatnich 72 h (problem przy każdej poza lukami giełdy), dowód `data-report-g4.yml` na stagingu; opóźnienie ≤ 60 s dotyczy strumienia na żywo i mierzy je raport M1 (G20a, p99 < 5 s), zapis jawny w `gates/G4.yaml`    |
| 2. kontrakt zielony przy samych `blocked` | poprawione: `contract --require-all` (każda giełda `ok`) uruchamiany z serwera w `data-report-g4.yml`; codzienny cron z runnera zostaje jako alarm i drugi dowód                                                                                                    |
| 3. kolejność scalania                     | PR bramki otwierany po scaleniu #431 (workflow i test kontraktowy) i #435 (test danych makro), z aktualizacją do `main`                                                                                                                                             |
| 4. weryfikacja słabsza niż kryterium      | poprawione w #443: pełna próbka 500, niedostępne na giełdzie ≤ 1%, agregaty ≥ 99% oczekiwanych okresów 4 h (8 par); odstępstwo „4 h z 1 h zamiast 1 h z 1 min” zapisane w `verify.py` i w stanie rozmowy (świece 1 min w bazie: po zapisie M1 do bazy, decyzja M41) |
| 5. uniwersum duplikatami                  | poprawione: unikalne pary i giełdy, giełdy muszą być w `SOURCES` (cel make i `report --g4`)                                                                                                                                                                         |
| 6. raport niepowiązany z uniwersum CI     | poprawione w #443: `report --g4` wypisuje uniwersum i wersję obrazu i pada przy < 150 par albo 4 giełdach                                                                                                                                                           |
| 7. Toxiproxy, normalizacja 4 giełd        | otwarte i jawne: E4-12 (Toxiproxy) w kolejce rozmowy; kasety Binance i Coinbase nagrywa sonda z serwera po rozszerzeniu uniwersum (`fixtures_complete` dla 4 giełd); bramka nie przejdzie bez nich (uniwersum)                                                      |
| 8. limit 30 min                           | do pomiaru przy pierwszym przebiegu `data-report-g4.yml`; limit podniosę na podstawie zmierzonego czasu                                                                                                                                                             |
| 9. macierz gate-next                      | bez uwag                                                                                                                                                                                                                                                            |
