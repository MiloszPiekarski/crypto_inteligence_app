# Recenzja: czat zawsze najpierw pobiera dane, okresy i zapisy z nawiasem (09.12.2026)

Zakres: ADR-0009 „Zmiany” (36), gałąź `claude/audyt-rozszerzenia-czat-narzedzie` (commit
`9f51020` i poprawki po tej recenzji). Recenzent: niezależny agent bez kontekstu rozmowy
(obowiązkowy dla warstwy LLM, CLAUDE.md pkt 10). Recenzent uruchomił `tests/llm` (434 zielonych)
i sprawdził na kopii repo z plikami źródłowymi sprzed zmiany, że nowe testy bez poprawek
padają (7 testów, m.in. `test_first_request_forces_a_tool_call`,
`test_model_notation_with_brackets_only_from_data`,
`test_strict_check_accepts_period_inflections_from_data`).

| id  | waga   | uwaga                                                                                                                                                                                                 | rozstrzygnięcie                                                                                                                                                                                                                                       |
| --- | ------ | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| R1  | ważne  | okres jako liczba (`int`) przepuszcza grupę tysięcy i zero wiodące: „Szczyt 1 024 h temu” przy „24 h” i liczniku 1 w danych przechodził walidator i nową ścisłą kontrolę (stara łapała „1 024”)       | naprawione w obu kontrolach: liczba okresu bez zera wiodącego (`[1-9]\d{0,3}`) i bez cyfry ze spacją przed nią; testy `test_period_needs_a_listed_unit_form` i w `test_strict_check_accepts_period_inflections_from_data` („1 024 h”, „1 007 dni”, „0024 h”) |
| R2  | ważne  | jednostka `dni\w*`, `dob\w*`, `godz\w*` łapie „7 dobrych”, „7 dniówek”, „24 godziwe”; ścisła kontrola miała te same luki co walidator                                                                  | naprawione w obu kontrolach: zamknięta lista form (godziny, dni, doby, tygodnie z odmianą, „-godzinny”, „-dniowy”, „dobowy”); testy z „7 dobrych sygnałów” i „7 dniówek”                                                                                  |
| R3  | drobne | procent tuż po jednostce („wzrost o 24-h%”) przechodził                                                                                                                                                | naprawione: `(?!\s?(?:%\|proc))` po jednostce w obu kontrolach; testy                                                                                                                                                                                  |
| R4  | drobne | `tool_choice: any` działa tylko na modelach, które je przyjmują (Haiku 5.5 tak; Opus 5.5, Sonnet 5.5, Fable 5.1+ odpowiadają 400); mapowanie w `provider.py` bez testu                                | test `test_tool_choice_is_passed_as_type` (auto, none, any); komentarz przy roli czatu w `config/models.yaml`: zmiana modelu czatu wymaga sprawdzenia wymuszonego narzędzia                                                                            |
| R5  | drobne | połączenie `any` ze schematem odpowiedzi i `effort: low` niesprawdzone na prawdziwym API                                                                                                               | sprawdzi je przebieg `llm-eval` po scaleniu; w raporcie przebiegu odsetek `rejected` czatu (błąd 400 dałby szablon przy każdym pytaniu i wyraźną porażkę przebiegu)                                                                                    |
| R6  | drobne | zapis z nawiasem dozwolony, gdy jest w dowolnym tekście danych; dziś to tylko teksty platformy (argumenty narzędzi z listy dozwolonych)                                                                 | bez zmian kodu; zdanie w ADR-0009 (36): źródłem zapisów są wyłącznie teksty platformy                                                                                                                                                                  |
| R7  | drobne | ścisła kontrola brała cyfry „GARCH(1,1)” z tekstu danych jako wartości (łagodniej niż walidator dla liczby 1)                                                                                          | naprawione: `allowed()` usuwa zapisy z nawiasem z tekstu danych przed zbieraniem liczb                                                                                                                                                                 |

Bez uwag: warunek `tool_choice: any` tylko w pierwszym żądaniu, ścieżki ponowień (`auto` po
odpowiedzi bez narzędzi, `none` po narzędziach), granica `MAX_TOOL_STEPS + MAX_ATTEMPTS`,
rezerwacja budżetu, wyłącznik obwodu, odmowy po wynikach narzędzia, wstrzykiwanie poleceń,
generator (`find_numbers` bez `models` działa jak przed zmianą).

Werdykt recenzenta: zmiana w bramce i zawężenie zapisów z nawiasem poprawne; R1 i R2 do
poprawy przed scaleniem (poprawione), R3–R7 opcjonalne (R3, R4, R7 poprawione, R5 i R6
opisane).
