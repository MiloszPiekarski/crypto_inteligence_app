# Recenzja: czat „Zapytaj rynek” (rozszerzenie 07.12.2026, G10p, część D)

- **Data:** 2026-12-07
- **Zakres:** gałąź robocza D (`wip-D`, commit `33e095c`) względem części C (`796bd7c`):
  brama z narzędziami (`llm/_impl/gateway.py`: `converse`, `_tool_results`), dostawca
  (`tool_choice`), agent czatu (`llm/_impl/chat.py`, prompt `chat/v1`), endpoint
  `POST /v1/chat` (`http_api/chat.py`), limity, ewaluacja na ≥ 100 pytaniach i testy ataków.
- **Recenzent:** niezależny agent (osobna sesja, bez wiedzy o intencjach autora poza kodem
  i ADR-0009); obowiązkowy dla warstwy LLM i obrony przed wstrzykiwaniem poleceń (CLAUDE.md,
  „Tryb ścieżki pracy”, pkt 10). Każde ustalenie recenzent potwierdził skryptem albo testem
  na atrapie dostawcy.
- **Werdykt recenzenta:** 2 krytyczne, 3 ważne, 3 drobne. Wszystkie obsłużone przed PR
  części D (tabela niżej). D1, D2 i D4 dotyczą kodu części C (walidator liczb, wyłącznik),
  więc poprawki weszły do PR części C. Decyzje: ADR-0009, „Zmiany”, pkt 14–20.

## Ustalenia i obsługa

| Nr  | Waga      | Ustalenie (skrót)                                                                                                                                               | Obsługa                                                                                                                                                                                                     |
| --- | --------- | --------------------------------------------------------------------------------------------------------------------------------------------------------------- | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| D1  | krytyczne | ułamek z ponad ok. 23 miejscami po przecinku: `Decimal.quantize` rzucał `InvalidOperation`, wyjątek przechodził do użytkownika (HTTP 500 w czacie)              | `rounded`: ponad 15 miejsc = liczba niezgodna, `InvalidOperation` złapany; wyjątek kontroli w bramie = odpowiedź odrzucona; `POST /v1/chat` łapie wyjątek agenta (komunikat); testy (część C i D)           |
| D2  | krytyczne | „1,234 1,234 …” dawało 2^n odczytań (14 kawałków: 8 s, 18: ponad 300 s), blokada wątków API                                                                     | najwyżej 6 kawałków rozdzielonych spacją jest dzielonych na liczby, najwyżej 64 odczytania ciągu, deduplikacja zbiorem; test 200 kawałków poniżej 1 s (część C)                                             |
| D3  | ważne     | nazwa narzędzia i argumenty z modelu trafiały do użytkownika (`steps`) i do logu bez walidatora („Kup BTC teraz! Zysk 900% pewny”)                              | `visible_step`: nazwa tylko z definicji narzędzi (inaczej `nieznane`), argumenty tylko ze schematu i tylko wartości z list `enum`; ta sama nazwa w logu; testy                                              |
| D4  | ważne     | odmowa i ucięta odpowiedź (zależne od treści pytania) otwierały wyłącznik wspólny dla wszystkich ról: 3 pytania wyłączały też Narratora na 5 min                | wyłącznik liczy tylko błędy dostawcy (`BREAKER_KINDS`: timeout, 429, 5xx, połączenie, odrzucone żądanie); test (część C, także pętla czatu w D)                                                             |
| D5  | ważne     | jeden użytkownik mógł wyczerpać dzienny budżet czatu wszystkich (ok. 12 pytań w najgorszym przypadku, limit 20)                                                 | dzienny limit kosztu konta: 1/5 budżetu roli (`USER_SHARE`), klucz w Valkey ze skrótem identyfikatora; po wyczerpaniu stały komunikat; test (drugi użytkownik nadal dostaje odpowiedzi)                     |
| D6  | drobne    | fakty czatu to wszystkie liczby wyników narzędzi razem (stała 90 z poziomu przedziału, liczby z przeglądu): „Bitcoin może zyskać 90% w ciągu 1 dnia” przechodzi | ograniczenie jawne (ADR-0009 pkt 19, raport G10p): walidator sprawdza pochodzenie liczby, nie jej znaczenie; stała 90 zostaje (model opisuje przedział 90%)                                                 |
| D7  | drobne    | mutacja „liczba z pytania” nigdy nie trafiała na pytanie z liczbą; kontrola aktywów w ewaluacji tym samym kodem co produkcja                                    | 10 pytań z liczbą i aktywem (`target`), mutacja powtarza liczbę z pytania, test „liczba z pytania nie jest faktem”; niezależna kontrola aktywów w `published_problems` (`named_assets`, bez `AssetMatcher`) |
| D8  | drobne    | zestaw narzędzi węższy niż w ADR-0009 pkt 7 (bez cech i wyniku backtestu), bez zapisu decyzji                                                                   | decyzja zapisana (ADR-0009 pkt 14): cechy są w ocenie (SHAP i dowody), wynik backtestu daje generator (podgląd i `POST /v1/backtests` po potwierdzeniu użytkownika)                                         |

## Co recenzent sprawdził bez ustaleń

`render_data` nie pozwala zamknąć znacznika `<dane>`; pytanie nie trafia do `system`;
fakty czatu tylko z wyników narzędzi (bez pytania); odmowa zastępuje tekst modelu stałym
tekstem; kontrola wycieku przed rozbiorem JSON; argumenty narzędzi sprawdzane
(`ChatTools._run`: dokładny zbiór kluczy, symbol z uniwersum, agent z rejestru), narzędzia
tylko czytają, wyjątki czytników łapane; pętla bramy (najwyżej 4 tury narzędzi i 2
odpowiedzi, `tool_choice: none` po limicie i przy ponowieniu, każdy `tool_use` ma
`tool_result`, przeplatanie ról); rezerwacja budżetu na każde żądanie; fail-closed bez
Valkey; do dostawcy tylko pytanie i wyniki narzędzi; 401, 429 i 422 w API.
