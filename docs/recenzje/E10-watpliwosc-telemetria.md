# Recenzja: telemetria szkicu z wątpliwością po nieudanej drugiej próbie (#295 N12)

Niezależny recenzent (osobny agent), 23.12.2026, rozmowa 05. Zakres: commit `295eae1c` na
gałęzi `claude/E10-stan-05`: pole `Outcome.kept_after` w bramce LLM (`llm/_impl/gateway.py`),
`BacktestDraft.kept_after` (`llm/_impl/generator.py`), raport `tests/llm/real_eval.py`, testy
`tests/llm/test_llm_doubt_kept.py`. Recenzja obowiązkowa: warstwa LLM (tryb ścieżki produktu,
pkt 5).

Logika bez błędów: `kept_after` jest ustawiane dokładnie wtedy, gdy po odpowiedzi z samymi
wątpliwościami druga próba nie dała wyniku (dostawca, wyłącznik, budżet, naruszenie), a wynik
dla użytkownika i zapis w bazie się nie zmieniają (`Outcome.reason` zostaje None, więc
ograniczenie `narratives_source` z `v0008_narracje.py` trzyma).

## Ustalenia i poprawki

| Nr  | Waga   | Ustalenie                                                                                                               | Poprawka                                                                                                           |
| --- | ------ | ----------------------------------------------------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------ |
| 1   | ważne  | Brak testu, że bez wątpliwości `kept_after` jest puste (mutacja: powód szablonu jako `kept_after` przeżywała).          | `test_no_kept_reason_without_a_kept_doubt`: błąd w pierwszej próbie i naruszenie, potem błąd → `fallback_timeout`. |
| 2   | ważne  | Brak przypadku „wątpliwość, potem dobra odpowiedź”.                                                                     | Ten sam test z `[DOUBT, GOOD]` → `llm`, bez `kept_after`.                                                          |
| 3   | ważne  | Budżet i wyłącznik w drugiej próbie (inna ścieżka: żądanie nie wychodzi) bez testu.                                     | `test_budget_or_breaker_in_second_attempt_is_recorded` z atrapą strażnika; `attempts == 1`.                        |
| 4   | drobne | Licznik `guard.count` niesprawdzany (testy czytały tylko log).                                                          | Testy sprawdzają `guard.stats`.                                                                                    |
| 5   | drobne | Nowa pozycja raportu `llm-eval` bez testu.                                                                              | `test_eval_report_shows_failed_second_attempt` (`grade_generator`).                                                |
| 6   | drobne | Rozróżnienie opiera się na tym, że `_call` nigdy nie zwraca powodu „invalid”.                                           | Komentarz przy `fallback` (dziś prawda: powody transportu, wyłącznika, budżetu, `server`, `disabled`).             |
| 7   | drobne | Przy `kept_after == "invalid"` pole `problems` to wątpliwości pierwszej odpowiedzi, nie naruszenia drugiej (bez zmian). | Komentarz w kodzie; raport pokazuje osobną pozycję nieudanej drugiej próby.                                        |

Mutacje po poprawkach (wszystkie wykryte): powód szablonu jako `kept_after`, `kept_after` przy
sukcesie po wątpliwości, budżet i wyłącznik traktowane jak zwykły wynik, licznik bez nowej nazwy
wyniku, plus wcześniejsze (bez `only_doubts`, zawsze powód, bez nadpisania wyniku w telemetrii,
bez propagacji do `BacktestDraft`).

## Co recenzent sprawdził bez uwag

Wszystkie wyjścia `_run` przy dwóch próbach; czat (`_converse` ma własny `fallback`) i narrator
(kontrole bez `Doubt`) mają zawsze None; `BacktestDraft.kept_after` nie trafia do odpowiedzi HTTP
(`StrategyDraftAnswer` z jawnych pól); liczniki `llm:stats:*` nikt nie czyta (kod, `infra/`,
`.github/`, `docs/`), nowe klucze mają kilka wartości na rolę i dzień i wygasają po 30 dniach;
`fallback_details` w raporcie nie dubluje przypadku. Płatnych wywołań nie było.
