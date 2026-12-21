# Recenzja: decyzja M51, wpisy przejściowe E20b i E20c (20.12.2026)

Niezależny recenzent (osobny agent), obowiązkowy przy zmianie `gates/requirements.yaml`
(CLAUDE.md, „Tryb ścieżki produktu”, pkt 5). Zakres: `gates/requirements.yaml`,
`scripts/tests/test_gate_guard.py`, decyzja M51 w `docs/dokumentacja/roadmapa.md`.

## Co sprawdzono

- Mapy wczytane z HEAD i ze zmiany różnią się tylko w E20b ([G20a] → [G19a]) i E20c
  ([G20b] → [G19a]), w obu mapach; `sciezka: produkt` bez zmian; E20a, E21a–c i pozostałe
  etykiety bez zmian. E21a nadal wymaga G20c, więc praca nad kartami A/B jest zablokowana.
- `gate_guard` (SafeLoader bez powtórzonych kluczy) ignoruje komentarze na końcu linii;
  symulacja `--labels E20b E20c --ref origin/main`: G19a zaliczona.
- Testy: 211 passed (gate_guard, check_requirements), 602 passed (`scripts/tests`).
- Mutacje wykryte: E20b=[] (produkt, praca), przedwczesny E20c=[G20b], brak E20b w mapie,
  E21a=[G19a], brak E20b w TARGET, dowód G20a przy wpisie nadal przejściowym.

## Ustalenia

| Nr  | Waga    | Ustalenie                                                                                     | Poprawka                                                                             |
| --- | ------- | --------------------------------------------------------------------------------------------- | ------------------------------------------------------------------------------------ |
| 1   | średnia | Mutacja `TARGET["E20c"] = ["G19a"]` przeżywa: wpis przejściowy na zawsze                      | test: TARGET E20b/E20c = kolumna „Zależności” tabeli Mózgu AI; TARGET ≠ TRANSITIONAL |
| 2   | średnia | Kolejność zaliczania G20a → G20b → G20c nie jest już pilnowana                                | test kolejności `recorded_at` w `docs/gates/G20*.passed.json`                        |
| 3   | średnia | Tabela i karta E20 w roadmapie, koordynacja.md, ADR-0012, CLAUDE.md bez odnośnika do M51      | dopisać „przejściowo G19a, decyzja M51”                                              |
| 4   | drobna  | `biome-check` dopełnia wiersz M51 tabeli                                                      | `pre-commit` przed commitem                                                          |
| 5   | drobna  | Linia 63 nagłówka YAML 176 znaków; „jak E20a” myli (wpis pełny)                               | przełamać; „ten sam wpis co E20a”                                                    |
| 6   | drobna  | PR z etykietą E20b/E20c byłby czerwony (gate-guard czyta mapę z `main`)                       | etykieta E20a                                                                        |
| 7   | drobna  | Test „bramka przejściowa po bramkach pracy” trywialny dla E20b/E20c; brak wzmianki o powrocie | komentarz w teście; w M51: powrót z symulacją i recenzentem                          |

## Uczciwość dokumentacji

M51 zapisuje odstępstwo jawnie: krok jest zaliczony dopiero, gdy jego bramka ma dowód, karty
A/B nie powstają przed G20a i G20b, a bot dopiero po pełnej ścieżce. Mapa egzekwuje to
pośrednio przez E21a: [G20c]; ustalenie 2 dokłada kontrolę kolejności dowodów.

## Werdykt

Zmiana poprawna i ograniczona do deklarowanego zakresu. Do scalenia po poprawkach 1–3.

## Poprawki (asystent, 20.12.2026)

1. `test_targets_differ_from_transitional_entries` i `test_mozg_ai_full_entries_follow_roadmap_table`
   (pełne wpisy E20a–E21c, w mapie albo docelowe, równe kolumnie „Zależności” tabeli; bramki
   przed nawiasem i plusem). Mutacje `TARGET["E20c"] = ["G19a"]` i `TARGET["E20b"] = ["G20b"]`
   teraz padają.
2. `test_mozg_ai_gate_proofs_follow_step_order`: dowód bramki z łańcucha G19a → G20a → G20b →
   G20c → G21a → G21b → G21c wymaga dowodu poprzedniej, zapisanego nie później (sprawdzone
   sztucznym `G20b.passed.json`: test pada).
3. Odnośniki do M51: akapit i kolumna „Zależności” M2/M3 tabeli „Ścieżka Mózgu AI”, karta E20
   („Zależności”), `docs/produkt/koordynacja.md`, ADR-0012 (nowa sekcja „Zmiany”), `CLAUDE.md`.
4. `pre-commit` uruchomiony na zmienionych plikach przed commitem.
5. Nagłówek YAML przełamany (≤ 102 znaki), „ten sam wpis co E20a”.
6. PR z etykietą `E20a` (i `macos`, bo zmienia `gates/`).
7. Komentarz w teście bramek pracy; w M51 dopisany sposób powrotu (symulacja `gate_guard`
   dla otwartych PR-ów i niezależny recenzent, ADR-0013 pkt 4) i test kolejności.
