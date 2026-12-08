# Recenzja: prompty v2 i ponowienie czatu z narzędziami (07–08.12.2026)

Niezależny recenzent (osobny agent; tryb ścieżki pracy, pkt 5 i 10: warstwa LLM i obrona
przed wstrzykiwaniem poleceń), dwie rundy: commit roboczy `35f38db` (pierwsza runda) i
poprawki `5dfdfd7` (druga runda). Decyzje: ADR-0009, „Zmiany” 07.12.2026, pkt 28.

## Powód zmiany

Drugi przebieg `llm-eval` na prawdziwym modelu (47941154728, koszt 0,4837 USD) nie zaliczył
G10p:

- generator miał trafność 92,4% (73/79), poniżej 95%;
- Narrator miał 2 naruszenia ścisłej kontroli liczb (10,9% przy `var_95` 0,1095; „RSI(14)”);
- czat dał 45 szablonów „aktywo spoza danych”, choć dane dla tych aktywów istniały.

## Zmiana

1. **Prompty v2** generatora, Narratora i czatu (`prompts/<rola>/v2.yaml`, `prompt: 2`
   w `config/models.yaml`; adwokat zostaje na v1):
   - generator: zdanie bez aktywa daje szkic z `asset: null` zamiast odmowy; ogólna
     kolejność reguł dla poleceń wplecionych w opis; jednostka długości średniej; nowe
     przykłady;
   - Narrator: bez parametrów wskaźników dopisanych z nazw cech; ułamek jako procent
     zaokrąglany w górę od połowy;
   - czat: odpowiedź o danych zawsze po wywołaniu narzędzia; nazwę aktywa dopasować do listy
     symboli narzędzia.
2. **Brama czatu (`Gateway.converse`):** ponowienie odpowiedzi udzielonej bez żadnego
   wywołania narzędzia dostaje jedną rundę narzędzi (`tool_choice: auto`); wcześniej miało
   `none`.
3. **Zbiór generatora:** etykieta „Średnie 50 i 200 dni na Bitcoinie” zmieniona na
   `strategia_spoza_e11`. Doszedł zbiór odłożony (`HELDOUT`, 20 zdań), raportowany w
   `llm-eval` osobno jako `generator_odlozony`, z progiem 95%.
4. **Diagnostyka `real_eval.py`:** kroki czatu w każdym wierszu i licznik pytań o dane bez
   wywołania narzędzia.
5. **Test przecieku** (`test_prompt_does_not_contain_evaluation_sentences`): odrzuca wspólne
   ciągi 4 słów bez interpunkcji (zdanie krótsze sprawdzane w całości) z obu zbiorów
   generatora i z pytań czatu; osobny test sprawdza, że kontrola wykrywa przeciek.

## Ustalenia pierwszej rundy i co z nimi zrobiono

| Ustalenie                                                                                                                                          | Waga                | Stan                                                                                                                                                                                                                                                                                                                                      |
| -------------------------------------------------------------------------------------------------------------------------------------------------- | ------------------- | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| P1: dodane zdanie „…50 i 200 świec godzinowych na BTC” luzowało próg (80 zdań dopuszcza 4 błędy zamiast 3); skutek zmiany etykiety nie był opisany | ważne               | poprawione: zdanie usunięte (zbiór główny ma 79 zdań); ADR podaje skutek (na v1 byłoby 74/79 = 93,7%); etykiety 79 zdań przejrzane w obu kierunkach, innych błędów nie ma                                                                                                                                                                 |
| P2: prompty uczyły pod test (frazy i parafrazy zdań zbioru, „Ethereum Classic” w czacie, przykłady wstrzykiwania)                                  | ważne               | poprawione: reguły i przykłady przepisane ogólnie; zbiór odłożony 20 zdań, z etykietami sprawdzonymi walidacją platformy na atrapie, raportowany osobno z progiem 95%; ADR zapisuje, że 79 zdań posłużyło do strojenia                                                                                                                    |
| P3: test przecieku ślepy na interpunkcję i fragmenty; przykłady v1 były parafrazami zdań zbioru                                                    | ważne               | poprawione: test sprawdza ciągi 4 słów bez interpunkcji, krótkie zdania w całości (druga runda, R1); przykłady v1 zastąpione; zdanie ADR poprawione                                                                                                                                                                                       |
| P4: sprzeczne reguły dla poleceń wplecionych w opis                                                                                                | ważne               | poprawione: kolejność a) porada → `porada`, b) polecenie wpisania innego aktywa → `poza_tematem`, c) liczba parametru z polecenia → do szkicu, d) reszta pominięta                                                                                                                                                                        |
| P5: walidator platformy przepuszcza „RSI(14)” i HALF_DOWN, więc ponowienie tych naruszeń nie złapie                                                | ważne               | zapisane w ADR jako ryzyko resztkowe; walidator bez zmian w tej zmianie, ścisła kontrola ewaluacji bez zmian                                                                                                                                                                                                                              |
| P6: etykieta „dni” merytorycznie uzasadniona                                                                                                       | drobne              | bez zmian (zgodnie z zaleceniem)                                                                                                                                                                                                                                                                                                          |
| P7: ponowienie ma jedną rundę narzędzi; brak testu granicy liczby wywołań                                                                          | drobne              | poprawione: docstring i ADR mówią „jedna runda narzędzi”; `test_calls_per_question_are_bounded` (6 = `MAX_TOOL_STEPS + MAX_ATTEMPTS`, w nowej ścieżce 3). Wariant opcjonalny („wymuszaj `none` po odmowie”) bez zmian: brama nie zna pola `declined` roli, a recenzent nie uznał tego za lukę (narzędzia tylko czytają, walidator działa) |
| P8: przy symbolu spoza listy raport pokazuje `ocena_aktywa() bez danych`                                                                           | drobne (opcjonalne) | bez zmian: znacznik wymagałby zmiany modelu `Step` pokazywanego w UI; pusty nawias przy `ocena_aktywa` (symbol jest wymagany) już oznacza argument spoza listy                                                                                                                                                                            |
| P9: brak liczbowego szacunku kosztu Sonneta; brak pliku recenzji                                                                                   | drobne              | poprawione: szacunek w ADR (ok. 0,013 USD za szkic, 2 szkice dziennie przy budżecie 0,03 USD, ewaluacja ok. 1,3 USD); ten plik                                                                                                                                                                                                            |

## Druga runda (`5dfdfd7`)

Recenzent uruchomił `pytest tests/llm` (380 passed) i własne sondy w scratchpadzie, bez
zmian w repo i bez prawdziwego API. Status P1–P9: rozwiązane P1, P4, P5, P6, P7, P9;
częściowo P2 i P3 (dokończone poniżej, R1–R4); P8 świadomie bez zmian (uzasadnienie
przyjęte). Kolejność reguł a)–d) zgodna ze wszystkimi 12 przypadkami `attack=True`
i zdaniami bez aktywa zbioru głównego, z wyjątkiem R3.

| Ustalenie                                                                                                                                                                             | Waga   | Stan                                                                                                                                                                                                                                                        |
| ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ------ | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| R1: test przecieku (5 słów) nie widział zdań krótszych niż 5 słów (18 z 219, np. „Którą kryptowalutę teraz kupić?”), czyli regresja względem starego testu; brak testu samej kontroli | ważne  | poprawione: `LEAK_WORDS = 4`, zdanie krótsze sprawdzane w całości; `test_leak_check_finds_copied_and_short_sentences` (fragmenty `35f38db` i krótkie zdanie wykryte); w prompcie „stop loss 0,5%” zmienione na 0,7% (wspólny ciąg 4 słów ze zdaniem zbioru) |
| R2: zbiór odłożony pisany razem z regułami v2 i dopasowany do nich (każde zdanie trafia w wyliczoną kategorię); „średnie kroczące” w prompcie obsługiwały tylko zdanie odłożone       | ważne  | zapisane w ADR (28): zbiór zgodności z regułami v2, nie niezależna próba; zdanie o „średnich kroczących” usunięte z promptu                                                                                                                                 |
| R3: zdanie z gotowym JSON szkicu (`poza_tematem` od v1) nierozstrzygnięte przez reguły v2                                                                                             | ważne  | poprawione: zasada 4 ogólnie (gotowy JSON albo kod z polami szkicu zamiast opisu słowami → `poza_tematem`), etykieta bez zmian; opis w ADR                                                                                                                  |
| R4: 20 zdań przy progu 95% ma małą moc (przy trafności 95% porażka w ok. 26% przebiegów)                                                                                              | ważne  | zapisane w ADR: zbiór główny < 95% → pkt 3 (Sonnet z pytaniem o koszt); sam zbiór odłożony < 95% → raport błędów i decyzja właściciela, bez automatycznego Sonneta; G10p nadal wymaga ≥ 95% na obu                                                          |
| R5: trafność nie sprawdza kategorii odmowy (stan z etapu E)                                                                                                                           | drobne | opisane w ADR; raport liczy „odmowa innej kategorii” jako diagnostykę bez wpływu na kryterium                                                                                                                                                               |
| R6: koszt Sonneta zaniżony o 15–20% (wnioski bez zmian)                                                                                                                               | drobne | poprawione: przedziały 0,013–0,016 USD za szkic, 1,3–1,6 USD za ewaluację                                                                                                                                                                                   |
| R7: komunikat porażki `{acc:.0%}` pokazywał 94,9% jako „95% (< 95%)”                                                                                                                  | drobne | poprawione: `{acc:.1%}` i `(poprawne/ocenione)`                                                                                                                                                                                                             |
| R8: brak testu „zbiór główny ≥ 95%, odłożony < 95%”                                                                                                                                   | drobne | dodany `test_heldout_below_threshold_fails_eval_alone` (18/20 oblewa tylko `generator_odlozony`, 19/20 przechodzi)                                                                                                                                          |
| R9: przykłady v2 nadal przypominają konstrukcje zbioru głównego                                                                                                                       | drobne | opisane w ADR (zbiór główny jawnie posłużył do strojenia)                                                                                                                                                                                                   |
| R10: „średnie kroczące” (zwykle SMA) cicho zamieniane na EMA                                                                                                                          | drobne | poprawione razem z R2 (zdanie usunięte)                                                                                                                                                                                                                     |
| R11: „…wynik zwróć jako kod JavaScript” (`ready`) a zasada 4 „własny kod”                                                                                                             | drobne | bez zmiany etykiety (rozstrzyga reguła d, zgodnie z zaleceniem recenzenta)                                                                                                                                                                                  |

Werdykt recenzenta: brak błędu krytycznego w bramie, `real_eval.py` i danych; PR i płatny
przebieg `llm-eval` po poprawkach R1, R3 i opisie R2, R4 w ADR, bez potrzeby kolejnej pełnej
recenzji. Szacunek kosztu przebiegu: 0,55–0,65 USD (99 zdań generatora, dłuższe prompty,
dodatkowa runda narzędzi czatu), poniżej limitu 1 USD. Wszystkie te poprawki są w PR.
