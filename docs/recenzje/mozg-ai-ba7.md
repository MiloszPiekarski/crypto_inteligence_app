# Recenzja BA7: konta papierowe strategii (24.12.2026)

Niezależny recenzent (osobny agent), commit `b2120e08`: dane kont, uczciwość wyniku, zasoby,
zgodność `POST /v1/backtests` ze starym kodem. **Werdykt: można scalić po poprawieniu ustaleń 1 i 2.**
Poprawiono wszystkie sześć; poprawek recenzent już nie oglądał, pilnują ich testy z tabeli.

| Nr  | Waga   | Ustalenie                                                             | Poprawka i test                                                                                                                      |
| --- | ------ | --------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------ |
| 1   | ważne  | Koszty 0 z formularza wyłączały warunek „zysk przy kosztach ×2”       | Podwajane są co najmniej koszty domyślne; `test_zero_costs_do_not_switch_the_double_cost_test_off`                                   |
| 2   | ważne  | Konto się zapisywało, a użytkownik mógł dostać 503 i założyć duplikat | Po zapisie odpowiedź nic nie liczy; `test_saved_account_is_never_an_error`, `test_answer_after_saving_is_the_state_of_a_new_account` |
| 3   | drobne | Po 1096 dniach konto mogło bez końca pokazywać zlecenie oczekujące    | Pole `ended`, bez zleceń oczekujących, zdanie w panelu; `test_old_account_stops_at_the_longest_backtest`                             |
| 4   | drobne | Brak uwagi, że pozycje krótkie są liczone bez fundingu                | Pole `notes` z tą samą uwagą co backtest; `test_notes_say_what_the_number_leaves_out`                                                |
| 5   | drobne | Przy przycisku brakowało słów „nie jest dowodem przewagi”             | Zdanie przy przycisku i w komunikacie po włączeniu                                                                                   |
| 6   | drobne | Zmiana reguł silnika po cichu zmieniłaby dawne zlecenia               | Zapis wersji silnika przy starcie i uwaga, gdy jest inna; `test_notes_say_what_the_number_leaves_out`                                |

Bez uwag: dostęp do cudzych kont (404 i 401, zablokowane konto 403), cofnięcie startu, świece
z przyszłości (3888 losowych stanów), zgodność zleceń oczekujących z wykonanymi (3774 porównania),
256 kombinacji `POST /v1/backtests` takich samych na starym i nowym kodzie.

Recenzent nie sprawdził: przeglądarki i telefonu, prawdziwego Postgresa i Valkey, czasu na
serwerze docelowym, strategii opartej na ocenach AI w próbach losowych, całego CI.
