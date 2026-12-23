# Recenzja: Mózg AI M3, bramka G20c, workflow brain-study i brain-frozen

Niezależny recenzent (osobny agent), 21.12.2026. Recenzja obowiązkowa według CLAUDE.md, bo zmiana dotyczy kontroli bramek (`gates/G20c.yaml`, `ci.yml`, `test_workflows.py`) i workflow z kluczem SSH do serwera.

## Zakres

- `families_evidence`, Holm i zasada 8 (GARCH-t), decyzja M53.
- `study.py`, `difference_lower_bound`, `label_episodes`.
- `cli.py` (`python -m goatcash.brain study`), `brain-study.yml`.
- `G20c.yaml`, cele `brain-*-test`, gate-next 20c, `brain-frozen.yml`, `--frozen`.
- SC2029 w workflow, gate-next wiersz po wierszu.

## Co sprawdzono

- `CI=true make -s gate G=20c`: 4 części PASS, FAIL tylko z powodu braku `docs/gates/G20c.md` (oczekiwane przed dowodem). `uv run pytest -q scripts/tests`: 611 passed.
- Pokrycie wiersza G20c, tabeli wartości referencyjnych i zasad 1–10 (`testy.md` 3c).
- Mutacje na kopiach:
  - wykryte: brak embarga dowodu, trening po chwili decyzji, brak deduplikacji, brak blokady powtórki;
  - przeżyły: `join_asof` „forward”, tercyle reżimu z okna dowodu, `frame = full` bez `--frozen`.
- Symulacje:
  - Holm krokowy wobec `families_evidence`;
  - szum z kosztem i bez;
  - fałszywe dolne granice przy skośności i małym n;
  - odchylenie z bootstrapu wobec iid.
- Bezpieczeństwo workflow, `gate_pass.py`, zależności testowe.

## Ustalenia

| #   | Waga    | Ustalenie                                                                                                                                                             | Poprawka                                                                                                                                  |
| --- | ------- | --------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ----------------------------------------------------------------------------------------------------------------------------------------- |
| 1   | poważna | `--frozen` zwraca 0 przy „odrzucone” i „za mało epizodów”. Raport dopiero na końcu, a przy błędzie liczby zużytych prób przepadają. Artefakt bez `if: always()`       | kod ≠ 0 bez `ok`, wynik z rejestru przy odrzuceniu, zapis po każdej parze, `if: always()`, dowód z pierwszego przebiegu z hashem rejestru |
| 2   | poważna | Holm bez zatrzymania kroków (p 0,00264 i 0,00477: dolna granica +0,0006 bez odrzucenia), m ≤ 2 na parę × rodzinę, różnica bez korekty, brak p i odchylenia w raporcie | jeden Holm krokowy na wszystkie podzbiory przebiegu, p i odchylenie w raporcie, test                                                      |
| 3   | poważna | Ruchoma granica zamrożenia, dane za granicą czytane, test „nietknięty” tautologiczny                                                                                  | stałe granice, filtr przy odczycie, test zmiany cen                                                                                       |
| 4   | poważna | Przybliżenie normalne przy skośności i małym n: 4,2% / 1,3% / 1,0% fałszywych przy n = 60 / 200 / 500 (nominalnie 0,5%), blok 10 zamiast 2–4 tygodni                  | Cornish-Fisher albo bootstrap-t, minimalne n i liczba bloków, test                                                                        |
| 5   | średnia | Brak szumu z przetasowanymi etykietami                                                                                                                                | implementacja albo decyzja                                                                                                                |
| 6   | średnia | Test szumu przechodzi dzięki kosztowi 0,05 R (bez kosztu 8/1000)                                                                                                      | zapis w M53, koszty z etykiet                                                                                                             |
| 7   | średnia | Mutanty `forward` i tercyli z dowodu przeżywają                                                                                                                       | testy                                                                                                                                     |
| 8   | średnia | „Bez ML” = epizody skanera, a nie strategie M2                                                                                                                        | decyzja                                                                                                                                   |
| 9   | średnia | `crepes` nieużywany w testach                                                                                                                                         | test albo decyzja                                                                                                                         |
| 10  | średnia | Wspólny rejestr bez blokady i wspólnej grupy współbieżności                                                                                                           | `flock`, wspólna grupa                                                                                                                    |
| 11  | drobna  | Odchylenie 0 daje p = 0 i dolną granicę równą średniej                                                                                                                | minimalne n, brak granicy przy odchyleniu 0                                                                                               |
| 12  | drobna  | `--frozen` nie wymaga ≥ 300 epizodów na walk-forward                                                                                                                  | warunek                                                                                                                                   |
| 13  | drobna  | Docstringi, brak asercji liczby wierszy w `features_at`, plik `.md` z JSON                                                                                            | ujednolicić                                                                                                                               |

## Werdykt recenzenta

Część techniczna jest zielona. Etykiety, okna z embargiem, ACI, klasy (W1) i bezpieczeństwo workflow są poprawne. Ustalenia 1–4 trzeba poprawić przed scaleniem i przed pierwszym `brain-frozen`. Ustalenia 5–10 trzeba poprawić albo zapisać jako decyzje przed dowodem G20c.

## Poprawki (asystent, 21.12.2026)

1. **P1:**
   - `study_from_args --frozen` zwraca 1, gdy któraś rodzina nie ma świeżego `ok`;
   - przy odrzuceniu pokazuje `first_result` z rejestru (pełny wynik zapisany w metrykach próby: lata, reżimy, podzbiory);
   - wynik trafia do pliku w `--out-dir` po każdej parze;
   - `upload-artifact` ma `if: always()`;
   - raport `.json` zawiera `registry_head` i `data_hash`.

   Testy: `test_frozen_requires_walk_forward_and_is_single_trial`, `test_cli_fails_without_history`.
2. **P2:** `holm_decisions` to Holm krokowy z zatrzymaniem; dolna granica nieodrzuconej hipotezy nie jest dodatnia. `apply_global_holm` stosuje jeden Holm na wszystkich podzbiorach przebiegu (bez ML, z ML, różnica). Raport podaje n, średnią, odchylenie, p, poziom i decyzję. Testy: przypadek z recenzji oraz `test_global_holm_covers_all_subsets`.
3. **P3:** stałe `FROZEN_FROM_MS` i `FROZEN_TO_MS` (22.06–21.12.2026, decyzja M55) oraz filtr przy odczycie Parquet. Test: zmiana cen w zamrożonym okresie nie zmienia badania (mutant `frame = full` pada).
4. **P4:**
   - kwantyl z poprawką Cornisha-Fishera;
   - odchylenie = max(bootstrap, s/√n);
   - minimum 200 epizodów i 20 bloków;
   - blok = epizody z 3 tygodni.

   Fałszywe granice przy celu 0,3 R: ok. 0,85% (1300 przebiegów) zamiast 1,3–4,2%. Test w zasadzie 8.
5. **Ś5, Ś8:** decyzja M55.
6. **Ś6:** zapis w M53.
7. **Ś7:** test decyzji między chwilami poznania i `regime_labels` (granice tylko z treningu).
8. **Ś9:** ACI z gamma = 0 równe `crepes.ConformalRegressor`.
9. **Ś10:** `flock` w `TrialRegistry.record`, wspólna grupa `labdata`.
10. **Drobne:**
    - odchylenie 0 i małe n dają brak granicy (NaN);
    - warunek ≥ 300 epizodów przed `--frozen`;
    - asercja liczby wierszy w teście `features_at`;
    - raport zamrożony jako `.json`.
