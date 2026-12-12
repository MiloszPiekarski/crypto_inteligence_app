# Recenzja niezależna: etap E12d i bramka G12p3 (frontend kinowy)

- **Data:** 07.12.2026. **Recenzent:** osobny agent (niezależny recenzent; obowiązkowy przy
  zmianie kontroli bramek, `CLAUDE.md`, tryb ścieżki pracy pkt 5), tylko odczyt i testy.
- **Zakres:** commit `ac6a1c9` względem bazy `51cc489` (gałąź PR #234 przed scaleniem):
  `scripts/gate_guard.py` (`STAGE_RE`), `gates/requirements.yaml`, `gates/G12p3.yaml`,
  `Makefile` (8 czerwonych celów `web-kino-*`), job `gate-next` w `.github/workflows/ci.yml`,
  `scripts/github-setup.sh` (etykieta E12d), `scripts/tests/test_gate_guard.py`,
  `docs/wymagania.yaml` (F-44); dokumentacja: ADR-0010, roadmapa (wiersz 15, K1–K4, karta
  E12d), `testy.md` 3a, `plan-zamiany.md`, `spojnosc.md`, `G12p3.md`, `stan-pracy.md`,
  `CLAUDE.md`.
- **Werdykt:** ZATWIERDZONE Z UWAGAMI. Nie znaleziono sposobu, żeby PR z etykietą E12d
  przeszedł bez dowodów na `main`; ustalenia 1–3 (dokumentacja i jedna zależność) poprawione
  w tym samym PR, 4–8 to procedura PR 1 i PR 2 (tabela „Obsługa ustaleń”).

## Co recenzent sprawdził

1. Testy `test_gate_guard`, `test_check_requirements`, `test_workflows`,
   `test_readme_status`: 238 passed.
2. `make gate G=12p3`: 1 PASS (raport), 8 FAIL („NIE ZROBIONE”), zgodnie z planem.
3. `check_requirements.py`: 44 F, 7 NF, 0 błędów.
4. Mutacje w pamięci (pliki repo nietknięte): stary `STAGE_RE` `[a-c]` (`requirements()`
   rzuca `ValueError`, 4 testy padają); za szeroki `[a-z]` (pada
   `test_stage_label_phases_a_to_d`); usunięty wpis `E12d` z mapy `praca` (4 testy);
   `E12d: [G12p]` (2 testy). Każda mutacja złapana.
5. Próby obejścia `gate_guard.main` z `check_gate` zwracającym „brak dowodu”: `E12D`,
   `E12e`, `E12dd`, cyfry pełnej szerokości i cyrylickie „Е12d” nie są etapem (sama taka
   etykieta: kod 1); `E5d`, `E14d` są teraz etapem „nieznanym” (kod 1); `E12d` i `E12d`
   z `dependencies`: kod 1. `E12D` z `dependencies`: kod 0, tak samo jak przed zmianą
   (zachowanie samej etykiety `dependencies`).
6. Dowody na `origin/main` dla etykiety `E12c` PR 1 (K2): G6p, G8p2, G9p, G11p, G12p są.
7. Inne wzorce: `gate_pass.py` (`E\d+[a-c]?` wystarcza, bo G12p3 ma `stage: E12`, K3),
   `check_requirements.py` i `test_readme_status.py` (`E\d+[a-z]?`); brak kolizji prefiksów
   G12p, G12p2 i G12p3 (`docs/gates/{gate}/`, dokładne nazwy jobów).
8. `ci-ok` nie zależy od `gate-next` (`continue-on-error: true`); G12p, G12p2 i G6p2 są
   w macierzy `gate`, więc w `ci-ok`.

**Czego recenzent nie sprawdził:** API GitHuba (istnienie etykiety `E12d`, prawdziwy
przebieg gate-guard dla PR 1, ważność przebiegów z dowodów), pełna treść `wizja.md`
i `zasoby.md`, kod sceny na gałęzi `claude/frontend-kinowy`.

## Ustalenia

| Nr  | Waga       | Ustalenie                                                                                                                                                                                                                                                                                                                         |
| --- | ---------- | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| 1   | drobne     | Uzasadnienie „G6p2 i G8p2 są zależnością G12p2” nieprawdziwe (R2: G6p2 nie jest zależnością E12c; Playwright logowania `auth-e2e-test` należy do G6p2). Scena przebudowuje nagłówek z logowaniem i Kontem, a gate-guard dla E12d nie wymagał G6p2 (regresję i tak zatrzymuje `ci-ok`). Rekomendacja: `E12d: [G6p2, G12p, G12p2]`. |
| 2   | drobne     | `plan-zamiany.md`: „Postęp” mówi o etykiecie `E12c` dla PR 1 (K2), a sekcja „PR-y” o `E12d`.                                                                                                                                                                                                                                      |
| 3   | drobne     | `CLAUDE.md` i `spojnosc.md` w czasie teraźniejszym: „pilnuje `spojnosc-kina.test.ts`”, a pliku nie ma na `main` (cel w G12p3 czerwony).                                                                                                                                                                                           |
| 4   | obserwacja | `requirements.yaml` z `E12d` przy starym `STAGE_RE` psuje gate-guard dla każdego PR; oba pliki są w jednym commicie (squash atomowy). Nie dzielić PR 1, revert tylko w całości.                                                                                                                                                   |
| 5   | obserwacja | PR 1 z etykietą `E12c` nie sprawdza zależności E12d; ścieżka E12d działa na żywo pierwszy raz w PR 2. PR 1 stoi na nieuzbieranym #234: najpierw scalić #234, potem `git rebase --onto origin/main 51cc489`; przed PR 2 utworzyć etykietę `E12d` i sprawdzić w logu gate-guard linie „E12d wymaga …: zaliczona”.                   |
| 6   | obserwacja | Ryzyko osłabienia asercji danych w e2e G12p i G12p2 w PR 2; nic tego mechanicznie nie pilnuje. Rekomendacja: porównać asercje danych przed i po i opisać w raporcie G12p3.                                                                                                                                                        |
| 7   | obserwacja | Wymóg kroku Chromium dla `12p3` w `gate-next` wykrywa tylko `$(PLAYWRIGHT)` w celu `Makefile`; w PR 2 używać `$(PLAYWRIGHT)` i dodać `12p3` do warunku kroku (inaczej job czerwony, nie przepuszczenie).                                                                                                                          |
| 8   | obserwacja | `[a-d]` czyni `E5d`, `E14d` etapem „nieznanym” (czerwony): zaostrzenie, nie luka; wielkie litery, `E12e`, znaki spoza ASCII pomijane jak dotąd.                                                                                                                                                                                   |
| 9   | obserwacja | Statusy uczciwe: nowe wpisy ⏳, ✅ w diffie to tylko przeformatowanie tabel; odstępstwa Z3 i Z6 jawne w ADR-0010, karcie E12d i `G12p3.md`.                                                                                                                                                                                       |

## Obsługa ustaleń (asystent, w tym samym PR)

| Nr  | Decyzja         | Co zrobiono                                                                                                                                                                                                                                                                                                                                                         |
| --- | --------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| 1   | naprawione      | `requirements.yaml`: `praca: E12d: [G6p2, G12p, G12p2]` z poprawionym uzasadnieniem; testy (`test_repo_requirements_follow_adr_0008`, `test_e12d_label_requires_g6p2_g12p_and_g12p2`); roadmapa (wiersz 15, K1, karta E12d pkt 6), `testy.md`, ADR-0010 pkt 2, `plan-zamiany.md`, `G12p3.md`, `stan-pracy.md`: Playwright logowania z G6p2 też przechodzi ponownie. |
| 2   | naprawione      | `plan-zamiany.md`, sekcja „PR-y”: PR 1 z etykietą `E12c` (decyzja K2).                                                                                                                                                                                                                                                                                              |
| 3   | naprawione      | `CLAUDE.md`, `spojnosc.md`, ADR-0010 pkt 7: „będzie pilnował … od PR zamiany; do tego czasu cel czerwony w G12p3”.                                                                                                                                                                                                                                                  |
| 4   | przyjęte        | PR 1 to jeden commit squash; bez częściowego revertu.                                                                                                                                                                                                                                                                                                               |
| 5   | przyjęte        | PR 1 otwierany po scaleniu #234 i `rebase --onto`; etykieta `E12d` tworzona przed PR 2; log gate-guard PR 2 sprawdzany.                                                                                                                                                                                                                                             |
| 6   | przyjęte (PR 2) | Porównanie asercji danych przed i po w raporcie G12p3 (zapisane w `plan-zamiany.md`, karcie E12d, `G12p3.md`).                                                                                                                                                                                                                                                      |
| 7   | przyjęte (PR 2) | Zapisane w `stan-pracy.md` (PR 2) i w komentarzu `gate-next` w `ci.yml`.                                                                                                                                                                                                                                                                                            |
| 8–9 | bez zmian       | Brak działań.                                                                                                                                                                                                                                                                                                                                                       |
