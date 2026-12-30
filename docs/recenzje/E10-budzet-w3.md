# Recenzja: twardy limit budżetu LLM W3 (5 USD miesięcznie)

Niezależny recenzent (osobny agent), 29.12.2026, rozmowa 05. Zakres: gałąź `claude/E10-budzet-w3`:
`llm/_impl/config.py` (`MONTH_USD_DEFAULT`, `RoleConfig.month_micro_usd`,
`budget_usd_per_month`), `llm/_impl/guard.py` (`MONTH_GROUP`, `MONTH_TTL_S`), `llm/_impl/gateway.py`
(`_reserve`, `_settle`), `llm/config/models.yaml`, `tests/llm/real_eval.py`
(`EVAL_CAP_MAX_USD`), testy `tests/llm/test_llm_month_budget.py`. Recenzja obowiązkowa: warstwa
LLM i pieniądze. Decyzja właściciela 29.12.2026: „Budżet 5 USD tak” (W3).

Werdykt: brak drogi wydania ponad 3,5 USD w miesiącu przez bramkę na stagingu i w produkcji.
Lua `RESERVE` jest atomowy dla jednego klucza; klucze roli, konta i miesiąca są rezerwowane po
kolei, więc brak atomowości między nimi daje najwyżej chwilową fałszywą odmowę, nigdy
przekroczenie. Wszystkie wywołania prawdziwych modeli idą przez `Gateway._call`, każdy model
w łańcuchu rezerwuje osobno. Brak Valkey = brak wywołania. Żadna wartość
`budget_usd_per_month` w YAML (`null`, `.inf`, `.nan`, ujemna, ponad 3,5) nie omija limitu.
Regresje: 4067 testów `tests/llm` i `tests/brain` zielone; 19 z 19 mutacji wykrytych.

## Ustalenia i poprawki

| Nr  | Waga   | Ustalenie                                                                                                                                                     | Poprawka                                                                                                                                                    |
| --- | ------ | ------------------------------------------------------------------------------------------------------------------------------------------------------------- | ----------------------------------------------------------------------------------------------------------------------------------------------------------- |
| 1   | ryzyko | Ewaluacja przez północ UTC dostawała drugi limit dzienny (i nowy miesiąc 1 stycznia): do 3 USD zamiast 1,5.                                                   | `eval_config`: limit miesięczny = limit przebiegu; bramka ewaluacji ma stały zegar z chwili startu. Test przebiegu przez północ i koniec miesiąca.          |
| 2   | ryzyko | Kod pilnował 1,5 USD na przebieg, nie na miesiąc: każde ręczne uruchomienie `llm-eval` to kolejne 1,5 USD.                                                    | Krok „limit W3” w `llm-eval.yml` (tylko `actions: read`): kończy się błędem, jeśli w miesiącu UTC był przebieg, w którym ruszył płatny krok; test workflow. |
| 3   | drobne | Rozliczenie (`settle`) może podnieść licznik ponad limit, gdy tokeny wejścia przekroczą szacunek ponad trzykrotnie.                                           | Bez zmian (praktycznie nierealne; rezerwacja obejmuje 3 próby); opisane.                                                                                    |
| 4   | drobne | Rozmowa czatu zaczęta ok. 23:59 ostatniego dnia obciąża stary miesiąc.                                                                                        | Bez zmian (kilka wywołań).                                                                                                                                  |
| 5   | drobne | Odmowa miesiąca ma powód `budget` jak odmowa dnia; limity dzienne razem to do 4,65 USD w 31 dni, więc przy pełnym zużyciu miesiąc wyczerpie się ok. 23. dnia. | Powód bez zmian (schemat i telemetria); informacja dla właściciela w `docs/produkt/stan/05.md`.                                                             |
| 6   | drobne | Limit pilnowany tylko w `parse_config` (`replace(rc, month_micro_usd=…)` przechodził).                                                                        | `RoleConfig.__post_init__` odrzuca wartość spoza [0, 3,5 USD]; test.                                                                                        |
| 7   | drobne | Dwie mutacje `real_eval.py` wykryte tylko przez limit czasu testu (ewaluacja ruszała na atrapie).                                                             | Test z dostawcą, który od razu kończy się błędem, gdy ewaluacja ruszy.                                                                                      |

## Znane ograniczenia

Licznik miesiąca jest wspólny tylko przy `ValkeyGuard` (staging, produkcja); proces zbudowany
z `MemoryGuard` i prawdziwym dostawcą miałby licznik w pamięci (dziś takiego nie ma; analityk
newsów Mózgu AI nie jest podłączony). `scripts/doctor.sh` wysyła jedno zapytanie do dostawcy
poza bramką (`max_tokens` 10, poniżej 0,0001 USD). Druga, niezależna blokada: limit 5 USD
w konsoli dostawcy (krok właściciela).
