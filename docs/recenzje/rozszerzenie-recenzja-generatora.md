# Recenzja: generator strategii (rozszerzenie 07.12.2026, G10p, część E)

- **Data:** 2026-12-07
- **Zakres:** gałąź robocza E (`wip-E`, commity `55c94dd` i `17c3375`) względem części D
  (`8af7e65`): generator (`llm/_impl/generator.py`, prompt `generator/v1`), endpoint
  `POST /v1/strategy-drafts` (`http_api/generator.py`), ewaluacja na ≥ 50 zdaniach, testy
  właściwości, ataki i skrypt `real_eval.py`.
- **Recenzent:** niezależny agent (osobna sesja, bez wiedzy o intencjach autora poza kodem
  i ADR-0009); obowiązkowy dla warstwy LLM i obrony przed wstrzykiwaniem poleceń (CLAUDE.md,
  „Tryb ścieżki pracy”, pkt 10). Każde ustalenie recenzent potwierdził skryptem na atrapie
  dostawcy. Testy mutacyjne: 15 mutantów kontroli szkicu na kopii kodu.
- **Werdykt recenzenta:** 7 ważnych, 2 drobne. Wszystkie obsłużone przed PR części E
  (tabela niżej). Decyzje: ADR-0009, „Zmiany”, pkt 21–27.

## Ustalenia i obsługa

| Nr  | Waga   | Ustalenie (skrót)                                                                                                                                                            | Obsługa                                                                                                                                                                                                                                  |
| --- | ------ | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| E1  | ważne  | każda liczba n ze zdania pozwalała ustawić parametr procentowy na 100·n, także przy znaku „%” („stop loss 0,5%” → 50%); ten sam błąd usunięto wcześniej z walidatora tekstów | ułamek ×100 tylko bez „%” i poniżej 1 (`_matches`); testy z przykładami recenzji (`test_review_drafts_are_violations`), mutacja atrapy „×100”; ADR pkt 23                                                                                |
| E2  | ważne  | mnożnik „k/tys./mln” działał na każdą liczbę zdania („5k” → 21 mln), a „5 tysięcy” i „2 miliony” były odrzucane                                                              | mnożnik tylko tuż za liczbą i tylko dla kapitału, także „tysięcy” i „miliony”; nowe zdania ewaluacji; ADR pkt 23                                                                                                                         |
| E3  | ważne  | liczba ze zdania mogła trafić do dowolnego parametru (zamiana ról, rok jako kapitał, „1 rok” jako prowizja); model mógł zgubić parametry i zwrócić inną strategię            | rola liczby ze słowa kluczowego w członie zdania, liczba okresu i daty bez roli parametru, kompletność (każda liczba z rolą w szkicu), kolejność EMA, strategia ze zdania; mutacje „zamiana” i „zgubione parametry”; ADR pkt 22 i 27     |
| E4  | ważne  | okres testu nie był sprawdzany: model mógł wymyślić zakres do 3 lat, a podgląd pokazywał go jako wartość ze zdania                                                           | deterministyczny okres ze zdania (`parse_period`): okres szkicu musi być okresem zdania, okres zdania musi być w szkicu; test tabelaryczny i mutacja „okres”; ADR pkt 24                                                                 |
| E5  | ważne  | zdanie z aktywem spoza listy zapisanym małymi literami („pepe”, „Shiba Inu”, „tether”) dawało podgląd na BTC (aktywo domyślne); „na sol” odrzucane                           | bez aktywa domyślnego: zdanie bez aktywa z listy = `invalid` z polem „aktywo” i stałym komunikatem; SOL/LINK małymi literami, gdy model sam je wskazał; nowe zdania i test API; ADR pkt 25                                               |
| E6  | ważne  | testy nie wykrywały poluzowania kontroli liczb: 7 z 15 mutantów przeżyło (m.in. n±1, ×100, mnożnik zawsze, parametr innej strategii, `refusal` przy szkicu)                  | niezależna ściślejsza kontrola `strict_values` w danych ewaluacji, `assume` w teście właściwości tym parserem, aktywo z danych przypadku, mutacje atrapy n+1, ×100, ×1000, zamiana, okres, zgubione parametry, `refusal`; testy M3 i M13 |
| E7  | ważne  | `real_eval.py` był zielony, gdy model zamieniał odmowy w podgląd (trafność ok. 62%), bez progu z ADR-0009 pkt 3                                                              | trafność generatora w raporcie i błąd ewaluacji poniżej 95%, podgląd zamiast odmowy = naruszenie, niezależna kontrola aktywa, czytelne powody; test `test_generator_preview_instead_of_refusal_fails_eval`; ADR pkt 26                   |
| E8  | drobne | „ETHUSDT” dawał komunikat zamiast podglądu, „-5%” jako 5%, „ETH-PERP z dźwignią” odrzuca tylko model                                                                         | ograniczenia jawne (ADR pkt 27, raport G10p); podgląd i tak zawiera jedną z trzech strategii E11                                                                                                                                         |
| E9  | drobne | limit kosztu konta (1/5 budżetu roli) kończy się po ok. 7 zdaniach z ponowieniem, przed limitem 10 zdań                                                                      | zapisane jako ograniczenie (ADR pkt 27): zwiększenie budżetu przekroczyłoby 10 USD/mies. dla wszystkich ról; po wyczerpaniu stały komunikat                                                                                              |

## Co recenzent sprawdził bez ustaleń

- równoważność `e11_problems` i `BacktestRequest` (Hypothesis, 400 przykładów); endpoint
  jeszcze raz waliduje `BacktestRequest`, więc podgląd `ready` zawsze jest ciałem
  przyjmowanym przez `POST /v1/backtests` (jedyny możliwy błąd przy potwierdzeniu: brak świec);
- liczby ujemne, NaN i nieskończoność: odrzucone albo złapane w kontroli, bez błędu 500;
- cyfry pełnej szerokości (NFKC), zapis wykładniczy, „0” tylko przy zerze w zdaniu;
- czas kontroli zdania 400 znaków: ok. 4 ms;
- treść modelu nie trafia do użytkownika (stałe teksty, etykiety pól), logi bez zdania;
- wstrzykiwanie poleceń: dane w `<dane>` z zastąpionymi `<` i `>`, wyjście z zamkniętego
  schematu (`extra="forbid"`, `strict`), nic ze szkicu nie jest wykonywane;
- błędy dostawcy i limity: komunikat zamiast 500, 429 tylko dla zalogowanych, `owner` tylko
  w kluczu budżetu (skrót SHA-256), bez e-maila i tokenu w żądaniu do modelu.

## Sprawdzenie poprawek

Testy generatora po poprawkach: `make llm-generator-eval-test`, `llm-injection-test`,
`llm-language-test`; cała ewaluacja LLM (`tests/llm`) i API generatora zielone. Przykłady
recenzji E1–E5 są w `tests/llm/test_llm_generator_props.py` (`REVIEW_BAD`, `REVIEW_GOOD`).
