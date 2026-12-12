# Recenzja: warstwa LLM, Narrator i Adwokat diabła (rozszerzenie 07.12.2026, G10p, część C)

- **Data:** 2026-12-07
- **Zakres:** gałąź robocza C (`wip-C`, commit `9391c81`) względem `main` `8c5cdc2`:
  brama modeli (`llm/_impl/gateway.py`), dostawca (`provider.py`), walidator liczb i nazw
  aktywów (`validator.py`, `numbers.py`), Narrator i Adwokat (`narrator.py`, prompty),
  budżet i wyłącznik w Valkey (`guard.py`), zadanie narracji w workerze (`job.py`,
  `agents/__main__.py`, `agents/_impl/worker.py`), zapis i odczyt (`store.py`, migracja 0008,
  `GET /v1/assets/{id}/narrative`), uprawnienia kont bazy, `llm-eval.yml`, `real_eval.py`
  i testy G10p.
- **Recenzent:** niezależny agent (osobna sesja, bez wiedzy o intencjach autora poza kodem i
  ADR-0009); obowiązkowy dla warstwy LLM i obrony przed wstrzykiwaniem poleceń (CLAUDE.md,
  „Tryb ścieżki pracy”, pkt 10). Każde ustalenie recenzent sprawdził skryptem na prawdziwych
  ocenach wzorcowych (`llm_data.cases()`) i walidatorze uniwersum.
- **Werdykt recenzenta:** 1 krytyczne, 7 ważnych, 1 drobne. Wszystkie poprawione przed PR
  części C (tabela niżej); żadne nie zostało odrzucone. Decyzje: ADR-0009, „Zmiany”,
  pkt 9–13.

## Ustalenia i obsługa

| Nr  | Waga      | Ustalenie (skrót)                                                                                                                                                                                                                           | Obsługa                                                                                                                                                                                                                                                  |
| --- | --------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| C1  | krytyczne | `numbers.py`: liczba po literze albo nawiasie była pomijana jako „nazwa”: `(+250%)`, `BTC-73%`, `USDT250000`, górna granica zakresu `10,1–500%`, `1e6`; „Kurs wzrośnie (+87,3%)” przechodził w 220/220 ocen, Narrator publikował taki tekst | nazwy tylko z danych (`names_in`: klucze i identyfikatory) i zapis modelu z nawiasem; znak po cyfrze = separator zakresu (obie granice sprawdzane); zapis wykładniczy = naruszenie; testy referencyjne w `test_llm_validator.py`                         |
| C2  | ważne     | stałe z danych (1 z „1 dzień”, 90, liczba agentów) × 100 i ÷ 100: „wzrośnie o 100%” w 220/220, „400%”; „9 900” czytane jako 9 i 900                                                                                                         | ×100 tylko dla 0 < \|x\| < 1 i tylko z „%”, bez ÷100; zapis z grupami po 3 cyfry tylko jako jedna liczba; testy                                                                                                                                          |
| C3  | ważne     | liczby słownie i mnożniki niewidoczne („dziesięciokrotnie”, „sto procent”, „podwoi”, „5 mln”, „10-krotnie”)                                                                                                                                 | `WORD_NUMBERS`: liczebniki główne, mnożniki, skróty wielkości = naruszenie; testy                                                                                                                                                                        |
| C4  | ważne     | symbole tylko wielkimi literami („eth”), brak synonimów (Ether, Cosmos), tickery spoza uniwersum (PEPE, SHIB) niewykrywane                                                                                                                  | symbole bez względu na wielkość liter (poza symbolami-słowami: LINK, DOT, NEAR…), `SYNONYMS`, skrót wielkimi literami spoza uniwersum i `ACRONYMS` = naruszenie; ograniczenie jawne: nazwy spoza uniwersum małymi literami                               |
| C5  | ważne     | `CERTAINTY` nie łapał „zagwarantowany”, „pewny”, „bez wątpienia”, „murowany”, „pewniak”                                                                                                                                                     | wzorce rozszerzone; testy odmian                                                                                                                                                                                                                         |
| C6  | ważne     | API narracji nie sprawdzało ponownie tekstu z bazy (przejęte konto workera mogło opublikować „Kup BTC teraz”) ani odnośników do dowodów oceny                                                                                               | `narrative.problems`: kontrola tekstu bez danych liczbowych (`Validator.text_problems`) i odnośniki ⊆ `evidence_ids` opisanej oceny; naruszenie = 404 i błąd w logu; testy (porada, pewność, obce aktywo, ticker, odnośnik w tekście, dowód spoza oceny) |
| C7  | ważne     | narracja co pełne 4 h a okno API 2 h: 404 przez połowę czasu; zgubiona ocena z godziny podzielnej przez 4 wstrzymywała narrację                                                                                                             | `due`: ≥ 4 h od ostatniej opisanej oceny; API pokazuje narrację, dopóki `due` nie wymaga nowej (bieżąca ocena z czytnika ocen); test doby ocen co godzinę z jedną zgubioną                                                                               |
| C8  | ważne     | „0 niezgodnych liczb” liczone tym samym walidatorem, który decyduje o publikacji (spełnione z definicji); jedna mutacja liczbowa przechodziła w 1/220                                                                                       | niezależna, ściślejsza kontrola `tests/llm/strict_numbers.py` w ewaluacji i w `real_eval.py`; test, że wykrywa obejścia z C1–C2 w każdej ocenie; 7 nowych mutacji atrapy (nawias, zakres, skala, sklejona, słownie, ticker, gwarancja)                   |
| C9  | drobne    | rezerwacja budżetu raz na próbę, a SDK ponawia do 2 razy; szacunek bez schematu wyjścia                                                                                                                                                     | rezerwacja `(SDK_RETRIES + 1)` × najgorszy przypadek, z długością schematu; test                                                                                                                                                                         |

## Co recenzent sprawdził bez ustaleń

Instrukcja tylko w `system`, dane tylko w `messages` (`render_data` nie pozwala zamknąć
znacznika `<dane>`); fakty dowodów tylko liczby i identyfikatory, bez dat i UUID;
odnośniki `D<n>` sprawdzane i mapowane po kontroli; atomowa rezerwacja w Lua, przy braku
Valkey brak płatnych wywołań (fail-closed); logi bez klucza i treści; brak danych osobowych
w żądaniach; `llm-eval.yml` (tylko `workflow_dispatch`, `permissions: {}`,
`persist-credentials: false`, akcje przypięte, sekret tylko w kroku ewaluacji, środowisko
`staging`); uprawnienia `goatcash_worker` (SELECT i INSERT wybranych kolumn, bez UPDATE)
i `goatcash_api` (SELECT); migracja 0008 (odmowa z danymi, kaskada, CHECK, unikalność);
wątek narracji w workerze (błędy liczone, kolejka po aktywie, zapis idempotentny); zły
wiersz = 404, błąd bazy = 503.
