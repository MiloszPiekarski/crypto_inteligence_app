# Recenzja niezależna: reguła przyspieszenia (20.12.2026)

Zmiana kontroli bramek rozmowy 01 (koordynacja) po decyzji właściciela z 20.12.2026: „nie czekamy
az jakies bramki sie zrobia - lecimy dalej z robota i nie czekamy bo nie ma czasu - jest zgoda
odemnie”. Recenzent: osobny agent bez kontekstu rozmowy (`CLAUDE.md`, „Tryb ścieżki produktu”,
pkt 5). Przedmiot: commit `412d639b` na gałęzi `claude/produkt-koord-domkniecie` (PR #432):
`gates/requirements.yaml` (wpisy przejściowe E5–E13 i E15–E18), `scripts/tests/test_gate_guard.py`,
ADR-0013 „Zmiany”, `docs/produkt/koordynacja.md`, prompty 03–11.

## Co recenzent uruchomił

- `uv run pytest -q scripts/tests`: 602 passed; `check_requirements.py`: 0.
- `gate_guard.py --labels <X>` z dowodami z `main`: kod 0 dla E0, E4–E10, E10a, E11, E11a,
  E12a–E12d, E13, E15–E18, E19a–c, E20a; kod 1 dla E14a, E14b, E14c, E20b, E20c, E21a;
  `E5 E14a` razem: 1. Bot i dalsze kroki Mózgu AI zostają zablokowane.
- Kod: `gate_pass.py` i `check_requirements.py` nie czytają map etapów; `gate_guard` traktuje wpis
  wyłącznie jako warunek scalenia PR z etykietą; workflow (`pull_request_target`) bierze YAML
  i skrypt z `main`, więc PR nie zmienia kontroli dla siebie.

## Ustalenia i odpowiedzi

| Nr  | Waga   | Ustalenie (skrót)                                                                                                                                                                       | Odpowiedź                                                                                                                                                                                                                                                                                                                                                                       |
| --- | ------ | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| R1  | ważne  | Kolejność zaliczania pełnych bramek nie jest już wymuszona (dotąd pośrednio przez `gate-guard`), a `gate_pass.py` nie sprawdza zależności.                                              | Poprawione: test `test_stage_gate_not_before_its_targets` (mapa `STAGE_GATE`: dowód bramki etapu wymaga dowodów bramek z jego pełnego wpisu, z `recorded_at` nie późniejszym); sprawdzony mutacją (podrzucony dowód G5 bez G4 → test pada). Zdanie w YAML i ADR.                                                                                                                |
| R2  | ważne  | Notka w promptach unieważniała całą sekcję „Warunek startu”, także W3, kroki Mózgu AI M2/M5, klucze, terraform i koszty.                                                                | Poprawione: nie obowiązują tylko warunki dotyczące pełnych bramek G4–G18; pozostałe wymienione wprost jako obowiązujące.                                                                                                                                                                                                                                                        |
| R3  | ważne  | Prompt 06 kazał przywrócić pełny wpis `E11: [G5, G9]`, co zablokowałoby jego PR-y.                                                                                                      | Poprawione w sekcji 3 i w podziale na PR-y: wpis wraca dopiero po dowodzie G5 i G9.                                                                                                                                                                                                                                                                                             |
| R4  | drobne | Nieaktualne komentarze w YAML (start E12 po G6, G9, G10, G11; powrót E11/E12d w pierwszym PR 06/07).                                                                                    | Poprawione (z datą 20.12.2026). `E12d` zostaje przejściowe (G19b) do dowodu G6, G9, G10, G11; rozmowa 07 używa `E12b`/`E12c`.                                                                                                                                                                                                                                                   |
| R5  | drobne | „Przechodnio poświadczają bramki pracy” jest puste dla etapów bez wpisu w mapie `praca` (E10a, E11a, E13, E15–E18).                                                                     | Poprawione: w YAML i ADR wprost, że dla tych etapów wpis to tylko drzwi otwarte decyzją właściciela.                                                                                                                                                                                                                                                                            |
| R6  | drobne | Test etykiet pomijał część etykiet przejściowych.                                                                                                                                       | Poprawione: pętla po całym `TRANSITIONAL` (przechodzi przy wszystkich bramkach, pada po usunięciu dowolnej).                                                                                                                                                                                                                                                                    |
| R7  | ważne  | Brak pliku recenzji, na który wskazują ADR i `stan-pracy.md`.                                                                                                                           | Ten plik.                                                                                                                                                                                                                                                                                                                                                                       |
| R8  | ważne  | Ryzyka CI (strict, 9+ rozmów, CI ok. godziny) i tygodnia pomiaru G20a nazwane bez środków; brak odwołania do tygodnia pomiaru w promptach; E16 może wdrożyć kod tworzący płatne zasoby. | Poprawione: notka w promptach 03–11 z zasadą tygodnia pomiaru i aktualizacją gałęzi tuż przed scaleniem; zasada „wiele rozmów naraz” w `koordynacja.md` („CI i wdrożenie”) z oknem bez scaleń na prośbę; rekomendacja kolejki scaleń GitHuba dla właściciela (`stan-pracy.md`, sprawy właściciela, pkt 8); prompt 10: workflow i IaC nie tworzą płatnych zasobów automatycznie. |

Werdykt recenzenta: **DO POPRAWY** (bez blokerów: kod kontroli i kryteria zaliczania bramek się
nie zmieniły). Wszystkie ustalenia R1–R8 poprawione w PR #432; testy po poprawkach: 603 passed.

## Runda 2 (21.12.2026, na `main` `d61e967`)

Drugi niezależny recenzent sprawdził R1–R8 na `main`: wszystkie poprawione. Test kolejności
przeszedł dwie mutacje: dowód G5 bez G4 i dowód G4 późniejszy niż G5. Wynik `scripts/tests`:
603 passed. Nowe ustalenia i odpowiedzi:

| Nr  | Waga   | Ustalenie                                                                                                                                               | Odpowiedź                                                                                                                                                |
| --- | ------ | ------------------------------------------------------------------------------------------------------------------------------------------------------- | -------------------------------------------------------------------------------------------------------------------------------------------------------- |
| N1  | ważne  | Prompt 07 nadal kazał przywrócić pełny `E12d` (wiersz etykiet, sekcje 3, 6 i 7); w `koordynacja.md` zdania o starcie etapu dopiero po pełnych bramkach. | Poprawione w PR po audycie końcowym: `E12d` zostaje przejściowe do dowodu G6, G9, G10, G11; zdania w `koordynacja.md` zaktualizowane.                    |
| N2  | ważne  | Rekomendacja kolejki scaleń GitHuba pomijała brak wyzwalacza `merge_group` w `ci.yml` i `gate-guard.yml`; włączenie zatrzymałoby scalenia.              | Poprawione: rekomendacja zmieniona na „jeszcze nie włączać” do PR-a z `merge_group` i rozwiązaniem dla `gate-guard` (`stan-pracy.md`, `koordynacja.md`). |
| N3  | drobne | Prompty przypisywały `koordynacja.md` zasadę „poza pierwszymi 10 minutami godziny”, której tam nie było.                                                | Dopisana w `koordynacja.md` („Tydzień pomiaru G20a”), razem z oknem 00:00–01:30 UTC i zapowiedzią odtworzenia `stream*`.                                 |
| N4  | drobne | Prompt 03: „zaczynasz od razu” i „przed G20a tylko plan”.                                                                                               | Poprawione: G20a (M1) nie blokuje E4 ani E5; nie przejmuje się tylko plików M1 i zbioru M2.                                                              |

Werdykt drugiej rundy: DO POPRAWY w dokumentach (kod kontroli bez uwag); N1–N4 poprawione.
