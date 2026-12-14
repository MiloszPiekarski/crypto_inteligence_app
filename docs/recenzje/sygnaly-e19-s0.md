# Recenzja: ścieżka sygnałów E19, krok S0 i rdzeń S1 (13.12.2026)

Niezależny recenzent (osobny agent, wymóg `CLAUDE.md`, tryb ścieżki pracy pkt 5 i 10: zmiana
`gates/requirements.yaml` i dotknięcie walidatora warstwy LLM), gałąź `claude/E19-sygnaly`,
zakres `git diff origin/main...HEAD` (4 commity przed poprawkami).

## Sprawdzone bez uwag

- **Kontrola bramek:** E19a, E19b i E19c mają niepuste listy bramek; w mapie `produkt` nie
  ma bramki pracy; `STAGE_RE` i `GATE_RE` przyjmują E19a i G19a; PR nie przełączy ścieżki
  sam dla siebie (`gate-guard.yml` na `pull_request_target`, wymagania czytane z `main`).
  Pierwszy PR musi mieć etykietę etapu z `main` (decyzja S3: `E11`).
- **Walidator tekstów LLM:** `recommendation_problems` = dawne `problems` co do treści
  i kolejności zgłoszeń (porównanie z `origin/main`: Hypothesis na 20 000 tekstów ze słowami
  decyzyjnymi, `!`, U+200B, U+200D, cyrylicą, U+0301, pełną szerokością i 5000 dowolnych
  tekstów: równoważne); osłabione `problems()` nie trafiło do ścieżki LLM (walidator,
  narracje z bazy, fikstury AI, testy LLM).
- **Kontrola tekstów strony:** znaki niewidoczne, łączące i litery udające łacinę nadal
  wykrywane; fikstury AI przechodzą pełną kontrolę LLM.
- **Etykieta trzech barier:** bez zaglądania w przyszłość (σ do T włącznie, `known_ms` =
  zamknięcie świecy wyjścia, walk-forward na etykietach znanych ≥ 24 h przed foldem); plan
  z `make_plan` nie ma pewności < 0,60 ani wyniku ≤ 0; kolejność poziomów = CHECK w bazie.
- Testy: skrypty 543, LLM i fuzja 3141, sygnały 30, migracja 0010 14 (Docker),
  `lint-imports` 15 kontraktów.

## Ustalenia i poprawki

| Nr  | Waga   | Ustalenie                                                                                                       | Poprawka                                                                                              |
| --- | ------ | --------------------------------------------------------------------------------------------------------------- | ----------------------------------------------------------------------------------------------------- |
| 1   | ważne  | „Zamknij najpóźniej” = T + H + 1 h, a etykieta modelu kończy się w T + H (rozliczenie mierzyło inną transakcję) | `close_by = as_of + H`; test planu (24 h przy H = 24)                                                 |
| 2   | ważne  | `settle` nie sprawdzał ciągłości świec: luka pomijała stop albo cel, aktywny sygnał był unieważniany            | rozliczenie zatrzymuje się przed luką i czeka; test `test_gap_in_bars_waits_instead_of_skipping`      |
| 3   | drobne | `Plan` sam nie pilnował progu 0,60 i kolejności poziomów                                                        | `Plan.__post_init__` (pewność, wynik > 0, wartości skończone, kolejność); test                        |
| 4   | drobne | CHECK w migracji przepuszczał NaN (w PostgreSQL NaN > każdej liczby)                                            | warunki `< 'Infinity'` i `> '-Infinity'` na kolumnach liczbowych; przypadki NaN i ∞ w teście migracji |
| 5   | drobne | Docstring migracji opisywał nieistniejące uprawnienia workera                                                   | opis: uprawnienia dochodzą z workerem rozliczeń (S1), do tego czasu worker nie ma dostępu             |
| 6   | drobne | Pewność dotyczy wejścia po cenie decyzji, a strefa do d/2 zbliżała stop przy wejściu na jej końcu               | strefa najwyżej 10% odległości do stopu (`ENTRY_ZONE_MAX_SHARE = 0,1`), opis w roadmapie              |
| 7   | drobne | Docstring walidatora LLM wskazywał `problems` zamiast `recommendation_problems`                                 | poprawiony opis (ryzyko cichego osłabienia przy „poprawce” importu)                                   |

Wszystkie ustalenia naprawione w tym samym PR; testy sygnałów 35, migracji 0010 18.
