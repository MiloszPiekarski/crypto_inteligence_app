# Recenzja: jedna kontrola zapisanej narracji przy zapisie i odczycie (08.12.2026)

Niezależny recenzent (osobny agent; obowiązkowy dla warstwy LLM i obrony przed wstrzykiwaniem
poleceń, `CLAUDE.md`, tryb pkt 10). Zakres: poprawka błędu ze staging po wdrożeniu #251.

**Błąd:** worker zapisał narrację TRX (`narrator=llm, advocate=llm`), a API przy każdym odczycie
zwracało 404 („tekst nie przeszedł kontroli (1 naruszeń)”). Przy zapisie `Validator.unknown`
dopuszczał skróty wielkimi literami z danych (`Facts.names`: nazwa „TRON”, `SMA20` z opisu cech
modelu ML). Ponowna kontrola przy odczycie (recenzja C, C6: przejęte konto workera) nie znała
tych nazw. Test ewaluacji Narratora z nową asercją odczytu odtwarza przypadek bez poprawki
(„odczyt: nieznany skrót: TRON”).

**Poprawka:**

1. `llm.api.stored_problems`: jedna kontrola zapisanej treści, wspólna dla odczytu w API
   i ostatniego kroku `narrator.checker` przed zapisem.
2. `AssetMatcher.unknown` nie zgłasza wskaźników z okresem
   (`(ADX|ATR|EMA|RSI|SMA)[0-9]{1,4}`) ani dokładnej nazwy aktywa z uniwersum wielkimi literami.
   Takie aktywo sprawdza `mentioned`, więc obce aktywo dalej jest naruszeniem. Do `ACRONYMS`
   dochodzi „ADX”.
3. Log API podaje listę naruszeń.

Ustalenia (recenzent uruchomił `pytest tests/llm`: 395 zielonych, i `tests/api -k narrat`: 32 zielone):

| id  | waga       | ustalenie                                                                                                                                                                                                             | obsługa                                                                                                                                                   |
| --- | ---------- | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | --------------------------------------------------------------------------------------------------------------------------------------------------------- |
| N1  | średnia    | `_is_name` dopasowywał wzorzec nazwy z odmianą (`\w{0,4}`), więc „TRONPAD”, „TRON2”, „DOGEAI”, „TETHERGOLD” (w każdej narracji, bo USDT jest zawsze dozwolone) przestały być nieznanymi skrótami; dotyczyło też czatu | naprawione: tylko dokładne jednowyrazowe nazwy i synonimy wielkimi literami; testy `TRONPAD`, `TRON2`, `DOGEAI`, `TETHERGOLD` w tekście o BTC, TRX i DOGE |
| N2  | niska      | szablon zapisywany bez kontroli odczytu (spójność pilnowana tylko testem ewaluacji)                                                                                                                                   | naprawione: szablon przechodzi `stored_problems`; przy naruszeniu błąd w logu i brak zapisu (nie zapisujemy tekstu niewidocznego)                         |
| N3  | niska      | lista naruszeń w logu zawiera surowe wartości z bazy (nowa linia z pola `evidence`) → sfałszowany wpis logu przy przejętym workerze                                                                                   | naprawione: `llm.api.safe_log` (znaki niedrukowalne jako `\uXXXX`, najwyżej 500 znaków), test                                                             |
| N4  | informacja | ostatni krok `checker` poprawny (bez `KeyError`; naruszenie odczytu → ponowienie albo szablon); brak testu tej gałęzi                                                                                                 | dodany test `test_checker_ends_with_read_check`                                                                                                           |
| N5  | informacja | `_INDICATOR` nie otwiera luki na liczby (przy zapisie cyfry w `SMA200` nadal są liczbami spoza danych); brak tickerów tej postaci                                                                                     | bez zmian                                                                                                                                                 |
| N6  | informacja | luki sprzed poprawki: `unknown` widzi tylko tokeny złożone w całości z wielkich liter o długości 2–10 („Pepe”, „SHIBAINUTOKEN” przechodzą)                                                                            | poza zakresem; znane ograniczenie (walidator nie rozpoznaje tickerów pisanych normalnie)                                                                  |
| N7  | informacja | innej różnicy zapisu i odczytu nie ma (język, pewność, liczby słownie, `D<n>`, aktywa, dowody); dla tekstu modelu rozbieżność wykluczona konstrukcją                                                                  | —                                                                                                                                                         |

Werdykt recenzenta: scalić po naprawie N1, N2 i N3 zalecane w tym samym PR. Wszystkie trzy
są naprawione, a testy LLM przechodzą (401).
