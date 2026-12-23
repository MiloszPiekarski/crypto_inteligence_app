# Recenzja E10-3: dostawcy zapasowi w bramce LLM (rozmowa 05, PR 1)

Niezależny recenzent (osobny agent), 20–21.12.2026, obowiązkowy przy warstwie LLM („Tryb ścieżki
produktu”, pkt 5). Zakres: `git diff origin/main...HEAD` gałęzi `claude/E10-dostawcy-zapasowe`
(bramka `gateway.py`, `guard.py`, `config.py`, nowy `openai_compat.py`, `api.py`, podłączenie
w `http_api/chat.py` i `agents/__main__.py`, testy, `gates/G10.yaml`). Recenzent uruchamiał
testy i własne skrypty próbne (prawdziwe serwery HTTP na 127.0.0.x), niczego nie zmieniał.
Przebieg przerwał raz limit API; dokończony 21.12.2026.

## Ustalenia i co z nimi zrobiono

| Nr  | Waga                                                                             | Ustalenie                                                                                                                                                                        | Poprawka                                                                                                 | Test                                                                                                                                    |
| --- | -------------------------------------------------------------------------------- | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | -------------------------------------------------------------------------------------------------------- | --------------------------------------------------------------------------------------------------------------------------------------- |
| 0   | ważne (znalezione przez autora przed recenzją, potwierdzone skryptem recenzenta) | `urllib` przy 301/302/303 przechodzi pod nowy adres z nagłówkiem `Authorization` (także na inny host i na `http://`): wyciek klucza dostawcy zapasowego                          | `_NoRedirect` + własny `_OPENER`: 3xx = błąd HTTP (`rejected`)                                           | `test_urllib_transport_does_not_follow_redirects` (301, 302, 303, 307, 308; szpieg na POST i GET); mutacja (opener bez blokady) wykryta |
| 1   | ważne                                                                            | ujemne `usage` od zapasu obniża licznik budżetu (`settle(actual - reserved)`) i zdejmuje dzienny limit (dowód recenzenta: budżet −199 992 254 µUSD po jednej narracji)           | `from_body`: tokeny tylko nieujemne `int` (bez `bool`), inaczej `rejected`; bramka: `actual = max(0, …)` | `test_usage_must_be_non_negative_int`, `test_negative_tokens_cannot_lower_budget`; mutacja (bez `max`) wykryta                          |
| 2   | ważne                                                                            | z łańcuchem pytanie czatu to do `(MAX_TOOL_STEPS + MAX_ATTEMPTS) × len(chain)` wywołań, a docstring i test pokazywały granicę bez zapasu; opóźnienie przy awarii głównego rośnie | docstring bramki z granicą i uwagą o opóźnieniu                                                          | `test_chat_calls_bounded_with_chain` (główny zawodzi albo nie)                                                                          |
| 3   | drobne                                                                           | złe typy w odpowiedzi (`message` jako tekst, `tool_calls` jako słownik) dają `AttributeError` (bramka i tak łapie, ale powód `server`)                                           | jawne sprawdzenia typów → `rejected`                                                                     | `test_malformed_types_are_rejected`                                                                                                     |
| 4   | drobne                                                                           | timeout gniazda nie ogranicza całego odczytu (serwer „po bajcie” trzyma wątek)                                                                                                   | `_read`: kawałki 64 KiB z łącznym limitem czasu                                                          | `test_slow_body_read_hits_total_deadline`                                                                                               |
| 5   | drobne                                                                           | nieznany `finish_reason` (np. `error` u pośredników) przyjmowany jak zwykła odpowiedź                                                                                            | nieznany → `rejected`                                                                                    | `test_unknown_finish_reason_is_rejected`                                                                                                |
| 6   | drobne                                                                           | wynik z wątpliwości z modelu zapasowego raportowany jako model główny                                                                                                            | model zapisany razem z `doubted`                                                                         | `test_doubted_answer_reports_backup_model`                                                                                              |
| 7   | drobne                                                                           | zapas u tego samego dostawcy liczy wyłącznik głównego dwa razy na żądanie                                                                                                        | zamierzone (awaria dotyczy dostawcy); opisane w docstringu bramki                                        | `test_same_provider_fallback_shares_primary_breaker`                                                                                    |
| 8   | drobne                                                                           | literówka w nazwie dostawcy = model zawsze pomijany bez ostrzeżenia                                                                                                              | `parse_config`: dostawca z listy `PROVIDERS`                                                             | `test_config_rejects_unknown_provider`                                                                                                  |
| 9   | drobne                                                                           | `HTTPError` niezamykany (gniazdo do GC)                                                                                                                                          | `e.close()`                                                                                              | —                                                                                                                                       |

## Sprawdzone bez uwag (z raportu recenzenta)

- Bez dostawcy zapasowego zachowanie identyczne jak na `origin/main`: powody szablonu, liczba
  prób, koszty, `disabled`.
- Budżet: rezerwacja przed każdym modelem po jego cenie, zwrot rezerwacji roli przy odmowie
  budżetu konta, korekta roli i konta dla modelu, który odpowiedział; odmowa i ucięta
  odpowiedź nie przełączają i nie są ponawiane.
- Wyłącznik per dostawca: klucze głównego bez zmian, zapas z przyrostkiem; sukces zapasu nie
  zeruje licznika głównego.
- Separacja instrukcji i danych w adapterze: `system` tylko w pierwszej wiadomości, role
  wyłącznie z bramki, wyniki narzędzi jako `tool`.
- Klucz tylko w nagłówku; `repr`, wyjątki i logi bez klucza; `https://` wymuszone; limit 4 MiB.

## Ocena recenzenta

„Logika łańcucha w bramce jest poprawna i zgodna wstecz, a testy dobrze pokrywają
przełączanie, wyłączniki i budżet. Blokada przekierowań usuwa wyciek klucza i jest
wystarczająca. Przed scaleniem trzeba naprawić ustalenie 1 … i uzupełnić ustalenie 2.”
Oba naprawione wyżej.
