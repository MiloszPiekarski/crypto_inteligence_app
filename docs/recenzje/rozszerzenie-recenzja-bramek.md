# Recenzja niezależna: bramki rozszerzenia ścieżki pracy (G8p2, G6p2, G10p, G12p2)

- **Data:** 07.12.2026. **Recenzent:** osobny agent (niezależny recenzent; obowiązkowy przy
  zmianie kontroli bramek, `CLAUDE.md`, tryb ścieżki pracy pkt 5).
- **Zakres:** commit `9edc4e9` względem `main`: `scripts/gate_guard.py`, `gate_pass.py`,
  `check_requirements.py`, `gates/requirements.yaml`, `gates/G{8p2,6p2,10p,12p2}.yaml`,
  job `gate-next` w `.github/workflows/ci.yml`, `Makefile`, testy.
- **Werdykt:** DO POPRAWY (ustalenie 1), po poprawce AKCEPTUJĘ. Wszystkie ustalenia
  obsłużone w tym samym PR (tabela niżej).

## Co recenzent sprawdził

- `pytest scripts/tests` (509 zielonych przed poprawkami), `check_requirements.py` OK, sondy
  mutacyjne na `check()` i `check_gate()`, istnienie etykiety `E12c` przez REST.
- Nazwy bramek: wszędzie `fullmatch`; `../`, `G8p1`, `G8p10`, `G8pp2` odrzucane; `gate_pass`
  sprawdza nazwę przed zbudowaniem ścieżki.
- Brak pomylenia G8p ↔ G8p2: `load_proof` porównuje pole `gate` z nazwą pliku, `verify_ci`
  wymaga joba `8 bramka <gate> (ubuntu-latest)`, raport lokalny w katalogu z ukośnikiem,
  nagłówek i podsumowanie raportu z porównaniem grupy; bramka pracy nie przyjmuje dowodu
  `local`.
- Mapa `requirements.yaml`: każdy etap z etykietą ma wpis, bez cykli (G6p2 i G10p nie są
  zależnościami E12c, decyzja R2), mapa `produkt` odrzuca bramki pracy (także `G4p2`);
  etykiety `E10` i `E12c` są dziś zablokowane (brak dowodu G8p2).
- Job `gate-next`: SHA akcji jak w `gate`, `${{ matrix.gate }}` poza `run:` (w `run:` tylko
  `"$GATE"`), uprawnienia `contents: read`, `persist-credentials: false`, poza `ci-ok`
  z `continue-on-error`, macierz rozłączna z `gate` (wymusza
  `test_ci_wires_change_detection`).
- `check_requirements`: wykrywa `work_gate` spoza etapu, nieznaną bramkę, nieużytą bramkę
  pracy i `work_gate` przy NF.

## Ustalenia i obsługa

| #   | Waga    | Ustalenie                                                                                                                                                                    | Obsługa                                                                                                                                                                                                                                                                                     |
| --- | ------- | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| 1   | poważne | `gates/G10p.yaml` bez bloku `evidence`: kryterium staging (uruchomienie na prawdziwym modelu, dowód mixed) dałoby się pominąć dowodem `ci`, gdyby PR C–E zapomniały o bloku. | Naprawione: blok `evidence.workflows.llm-eval` (`.github/workflows/llm-eval.yml`, `workflow_dispatch`, job `llm-eval`) od teraz; `llm-eval.yml` to do PR C zaślepka, która pada („NIE ZROBIONE”). Testy: `test_g10p_requires_mixed_proof`, `test_evidence_rules_cover_g3_and_g4p` (z G10p). |
| 2   | drobne  | `check_requirements.py`: wzorzec nazw bramek luźniejszy niż w `gate_guard` (`G8a2` przechodził).                                                                             | Naprawione: ten sam wzorzec co `gate_guard.GATE_RE`; test `test_loose_gate_names_in_tests_table_are_ignored`.                                                                                                                                                                               |
| 3   | drobne  | Brak testów negatywnych na kolizje G8p ↔ G8p2.                                                                                                                               | Naprawione: `test_second_work_gate_proof_must_name_that_gate`, `test_ci_proof_of_sibling_gate_job_rejected`, `test_gate_pass_local_report_of_sibling_gate_rejected`, `test_second_work_gate_accepted_only_for_its_stage` (przypadki a, b, d, e; c pokrywa d i istniejące testy raportu).    |
| 4   | drobne  | `gate-guard` nie wymusza podziału etykiet (np. generator z samą etykietą `E11` przed G8p2).                                                                                  | Zapisane jako znane ograniczenie w decyzji R2 (roadmapa); zaliczenie G10p i tak wymaga zielonej bramki.                                                                                                                                                                                     |
| 5   | drobne  | `\d` bez `re.ASCII` przyjmuje cyfry Unicode (bez obejścia, bo nazwy plików i jobów porównywane dokładnie).                                                                   | Naprawione: `re.ASCII` w `STAGE_RE`, `GATE_RE`, `WORK_GATE_RE`; test `test_gate_names_are_ascii_only`.                                                                                                                                                                                      |
| 6   | drobne  | `test_readme_status.py` pomija `G<nr>p2.passed.json`.                                                                                                                        | Naprawione: wzorzec `G(\d+)(?:p[2-9]?)?\.passed\.json`.                                                                                                                                                                                                                                     |
