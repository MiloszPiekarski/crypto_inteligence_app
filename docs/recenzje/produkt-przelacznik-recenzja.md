# Niezależna recenzja: przełącznik na ścieżkę produktu (ADR-0013)

- **Data:** 16.12.2026
- **Zakres:** zmiana kontroli bramek w PR przełącznika: `gates/requirements.yaml`
  (`sciezka: praca` → `produkt`, reguła przejściowa), `scripts/tests/test_gate_guard.py`,
  `scripts/tests/test_readme_status.py`, README i README.pl.
- **Recenzent:** osobny agent bez kontekstu rozmowy, z kodem i diffem (zgoda ogólna
  właściciela 16.12.2026, „Tryb ścieżki produktu”, pkt 5).
- **Werdykt recenzenta:** DO POPRAWY (bez blokera bezpieczeństwa). Po poprawkach niżej:
  ustalenia 1, 3, 4, 5, 6 i 8 poprawione, 7 przyjęte jako ryzyko, 2 odrzucone z uzasadnieniem.

## Co recenzent sprawdził i działa

- `pytest scripts/tests`: 549 zielonych (po poprawkach 551).
- Symulacja `gate_guard` (dowody z API, `origin/main`, mapa z gałęzi): zielone `E11`, `E12d`,
  `E19a`, `E19b`, `E19c`, `dependencies`, `documentation E11`, `E4`, `E6`; czerwone `E5`
  (brak G4) i `E12b` (brak G6, G9, G10, G11); `E20a` czerwone („etap nieznany”, zgodnie
  z komentarzem). Wszystkie otwarte PR-y (#341–#345, #347, #348 z `E11`, Dependabot
  #318–#331 z `dependencies`) zostają zielone.
- Dowody G5p, G9p, G11p, G6p2, G12p, G12p2, G12p3, G19a i G19b przechodzą `check_gate`;
  według `recorded_at` każda bramka pracy była zaliczona przed G19a i G19b (15.12.2026).
- Diff mapy `produkt` zmienia tylko 4 linie (E11, E12d, E19a, E19b); pozostałe wpisy są zgodne
  z „Zależnościami” w roadmapie. `testy.md` bez zmian. PR z `E11` i `E5` naraz jest czerwony.

## Ustalenia i rozstrzygnięcia

| Nr  | Ważność | Ustalenie                                                                                                                                                                                            | Rozstrzygnięcie                                                                                                                                                                                                                                                                                                                                      |
| --- | ------- | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| 1   | ważne   | Wyjątek `E12d` niewymieniony („E4–E18 pełne poza E11”), a prompt rozmowy 07 kazał robić część pełnego E12 (EN, motywy, PWA, przeglądarki) pod `E12d` z samym G19b, przed G6, G9, G10, G11.           | **Poprawione:** komentarz mapy, test i ADR-0013 mówią „poza E11 i E12d”; `E12d` tylko dla poprawek trwającej rozmowy interfejsu; rozmowa 07 startuje po G6, G9, G10, G11 pod `E12b`/`E12c` i jej pierwszy PR przywraca `E12d` do pełnego (prompt 07, `koordynacja.md`).                                                                              |
| 2   | ważne   | Prościej: zmienić etykiety otwartych PR-ów #341–#345, #347, #348 z `E11` na `E19a`/`E19c`, wtedy `E11` od razu pełne.                                                                                | **Odrzucone w tej rozmowie:** zmiana etykiet cudzych PR-ów jest poza zakresem rozmowy koordynacyjnej (właściciel: „nie ruszasz cudzych gałęzi, PR-ów”). Zapisane jako zalecenie dla rozmów E19 i Mózgu AI w `koordynacja.md`; po jego wykonaniu wpis `E11` można przywrócić wcześniej.                                                               |
| 3   | ważne   | Nieprawdziwe zdania: „otwarte PR-y z etykietami E11, E12d i E19a–c” (otwarte mają tylko `E11`); „G19a wymagała G9p…” (mapa wymagała, `gate-guard` tego nie egzekwował, bo praca E19 szła pod `E11`). | **Poprawione** w komentarzu mapy i ADR-0013: otwarte PR-y mają `E11`, pozostałe wpisy są dla kolejnych PR-ów; „zaliczona po G… (dowód na `main`)” zamiast „wymagała”; nowy test `test_transitional_gate_followed_the_work_gates_of_its_stage` sprawdza kolejność `recorded_at`.                                                                      |
| 4   | drobne  | Nieaktualne: „Powrót do produktu = PR właściciela”; „w mapie produkt E19a: G9, G11; E19b: G12, G19a” przeczy wartościom.                                                                             | **Poprawione** (PR asystenta z recenzentem, cofnięcie jednym PR-em; dopisek o przejściowych E19a, E19b).                                                                                                                                                                                                                                             |
| 5   | drobne  | `koordynacja.md`: rozmowa 01 używa `E11`, a „nowe PR-y nie dostają `E11` poza rozmową 06”.                                                                                                           | **Poprawione:** wyjątek dla dwóch PR-ów rozmowy 01 sprzed przełącznika zapisany wprost.                                                                                                                                                                                                                                                              |
| 6   | drobne  | Test nie przypina E0–E3 ani nie automatyzuje warunku powrotu.                                                                                                                                        | **Poprawione:** `FULL_PRODUCT` obejmuje E0–E3; `TARGET` z wpisami docelowymi i `test_transitional_entries_end_when_targets_pass` (pada, gdy pełne bramki wpisu mają dowód, a wpis nadal przejściowy; sprawdzone mutacją: sztuczne G5 i G9 → czerwony z komunikatem dla E11). Mapa `praca` jest przypięta w `test_repo_requirements_follow_adr_0008`. |
| 7   | drobne  | Wpis przejściowy sprawdza tylko dowód G19a/G19b, nie każdą bramkę pracy osobno.                                                                                                                      | **Przyjęte jako ryzyko** (ADR-0013, „Konsekwencje”): usunięcie dowodu bramki pracy wymaga PR do `main`, a test kolejności czyta dowody z repo.                                                                                                                                                                                                       |
| 8   | ważne   | README „etapy E0–E12 zakończone” w ścieżce produktu wprowadza w błąd; test w trybie `produkt` nie wykryje nieaktualnego README po zaliczeniu G4–G18.                                                 | **Poprawione:** status mówi „zakończone w ścieżce pracy” i wymienia pełne bramki z dowodem (G19a–c, z G4–G18 żadna); test w trybie `produkt` wymaga tego dopisku i każdej pełnej bramki od G4 z plikiem dowodu. Kolejność scalania: najpierw #348 (dokumentacja), potem przełącznik.                                                                 |

## Czego recenzent nie sprawdził

Pełnego CI na GitHubie (sprawdza je PR), zachowania rulesetu przy synchronizacji otwartych
PR-ów (sprawdzane po scaleniu: `gate-guard` otwartych PR-ów przy kolejnym przebiegu) i treści
promptów rozmów poza 07 i koordynacją.
