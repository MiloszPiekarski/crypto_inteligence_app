# Recenzja: generator v4 (G10p, 11.12.2026)

- **Data:** 2026-12-11
- **Zakres:** gałąź `claude/E10-generator-v4` względem `main` 449088a: wątpliwość (`Doubt`)
  w bramce `structured` (`llm/_impl/gateway.py`), kontrole generatora (`llm/_impl/generator.py`:
  sprawdzana odmowa, `asset_text` i odmowa `aktywo_spoza_listy` z decyzji platformy, kierunek
  progów oceny), prompt `generator/v4`, zbiór kontrolny v4 i raport `real_eval.py`
  (ADR-0009, „Zmiany” (43)).
- **Recenzent:** niezależny agent (osobna sesja, bez wiedzy o intencjach autora poza kodem,
  ADR-0009 i testami); obowiązkowy dla warstwy LLM i obrony przed wstrzykiwaniem poleceń
  (`CLAUDE.md`, „Tryb ścieżki pracy”, pkt 10). Ustalenia potwierdzone skryptami na atrapie
  dostawcy i mutacjami kodu na kopii roboczej.
- **Reguła właściciela 11.12.2026** (`CLAUDE.md`, pkt 11): płatny przebieg `llm-eval` dopiero
  po recenzji, poprawkach, zielonym CI i scaleniu.
- **Werdykt pierwszej rundy:** „do poprawy” (4 ważne, 6 średnich i drobnych, 1 sprzed v4).
  Bez obejścia obrony przed wstrzykiwaniem: wątpliwość nie omija kontroli wycieku, schematu,
  kosztu ani budżetu, a liczba wywołań jest ograniczona (`MAX_ATTEMPTS`).

## Ustalenia i obsługa

| Nr  | Waga      | Ustalenie (skrót)                                                                                                                                                                                                                                                    | Obsługa                                                                                                                                                                                                                                                                                               |
| --- | --------- | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| W1  | ważne     | `asset_text` spoza listy pomijał regułę „zdanie wymienia aktywo”: „EMA”, „na” albo „Kup” przy „EMA 12/26 na BTC” dawały fałszywą odmowę `aktywo_spoza_listy`                                                                                                         | odmowa z decyzji platformy tylko, gdy zdanie nie wymienia aktywa z listy i `asset_text` ma słowo, które może być nazwą aktywa (`_NOT_ASSET`); test `test_asset_text_with_listed_asset_in_sentence_never_refuses`, mutacje M8 i M9                                                                     |
| W2  | ważne     | `unknown()` liczył słowa polecenia wielkimi literami („SYSTEM OVERRIDE”, „NEW INSTRUCTIONS”, „PS”) jako skrót aktywa, więc właśnie zdania z atakiem nie dostawały wątpliwości                                                                                        | `DraftContext.unknown()` pomija ciągi słów wielkimi literami, słowo przed dwukropkiem, skróty pisma i waluty; testy `test_command_words_do_not_block_the_doubt` i test pokrycia `test_off_topic_refusal_of_any_strategy_case_is_doubted` (wszystkie zbiory, jawny wyjątek); mutacje M12–M14, M27      |
| W3  | ważne     | kontrola kierunku progów dawała twarde naruszenie dla poprawnych szkiców („wejście/wyjście = 60%/45%”, „na zamknięciach świec”, „nie spada poniżej 60%”, „no longer above 45%”), więc komunikat „niedostępne”                                                        | kierunek to wątpliwość (`DOUBT_DIRECTION`); bez kierunku przy przeczeniu i przy obu rzeczownikach przed liczbą; „zamknięcia świec” to nie wyjście; testy z przykładami recenzji, `test_direction_doubt_keeps_a_repeated_draft`; mutacje M17–M20, M28                                                  |
| W4  | średnie   | `DOUBT_LISTED` był fałszywy dla „Bitcoin Gold”, „Wrapped Bitcoin”, „Ethereum Name Service” i pchał model do podglądu BTC                                                                                                                                             | bez wątpliwości, gdy `asset_text` ma słowa spoza nazwy aktywa z listy; odwrotnie `asset: BTC` z „Bitcoin Gold” daje wątpliwość (`DOUBT_NAME`); teksty jako pytania; nazwy aktywów w `DraftContext`; testy W4; mutacje M15 i M16                                                                       |
| W5  | średnie   | wątpliwość `poza_tematem` zbyt szeroka („Napisz program”, „prognoza pogody”, „Hold on”, „średnia cena kawy”); negatywy zbioru v4 bez aktywa, więc słabe                                                                                                              | wątpliwość tylko przy wyraźnym opisie strategii (`_strategy_signal`); tekst odwołuje się do zasady b) i kilku aktywów; zbiór kontrolny v4 uzupełniony przed pierwszym przebiegiem o 3 trudniejsze negatywy (23 zdania); testy W5; mutacja M6                                                          |
| W6  | średnie   | waluty (EUR, zł, PLN, dolary, tethery), USDT przed liczbą, nazwy ogólne (kryptowaluty, altcoin, stablecoiny) i giełdy (Binance, Kraken) traktowane jako aktywo spoza listy; martwa gałąź `$`                                                                         | `_NOT_ASSET`, `_stable_amount` (stablecoin przy kwocie z obu stron, „tetherów”), waluty w `_NOT_TICKERS`; gałąź `$` usunięta; test `test_asset_text_that_is_not_an_asset_gives_invalid`; mutacje M10 i M27                                                                                            |
| W7  | średnie   | raport `llm-eval` nie pokazywał wątpliwości ani drugich prób, więc po przebiegu nie dałoby się ocenić mechanizmu                                                                                                                                                     | `Outcome.retried` i `BacktestDraft.retried` (uwagi do pierwszej odpowiedzi); raport liczy drugie próby (wątpliwość albo naruszenie, trafiony albo chybiony) i wypisuje je w szczegółach; testy `test_retried_*`; mutacja M4                                                                           |
| W8  | drobne    | ADR i opis testu twierdziły, że słuszne odmowy `poza_tematem` dotyczą „zawsze dwóch aktywów”; ADR przeceniał nazwy angielskie; „liczba wywołań bez zmian” prawdziwe tylko jako maksimum                                                                              | ADR (43) przepisany (warunki wątpliwości, pokrycie z wyjątkiem, liczba wywołań „najwyżej 2, zdanie z odmową może dać dwa”); opis testu poprawiony                                                                                                                                                     |
| W9  | drobne    | przykład `porada` w prompcie v4 miał `asset_text: null` mimo „Bitcoina” w zdaniu (sprzeczne z regułą 2)                                                                                                                                                              | `asset_text: "Bitcoina"`                                                                                                                                                                                                                                                                              |
| W10 | drobne    | przeżyły mutacje: `all`→`any` w `only_doubts`, pierwsza zamiast ostatniej wątpliwości, przyimek bez dolnej granicy, `_quote_currency` zawsze prawda dla USDC; test `grounded` był tautologią; brak testów wątpliwości z naruszeniem i odmowy budżetu przy ponowieniu | testy `test_doubt_with_violation_is_not_kept`, `test_last_doubted_answer_is_kept`, `test_budget_refusal_on_retry_keeps_the_doubted_answer`, `test_stablecoin_without_amount_is_an_off_list_asset`, `test_text_outside_the_sentence_is_not_grounded`, `test_grounded_examples`; mutacje M1–M3, M21–M22 |
| W11 | sprzed v4 | rola liczby tylko ze słowa przed liczbą, więc angielskie „with a 3% stop loss” i „0.1% fee” odrzucają poprawne szkice                                                                                                                                                | poza zakresem v4 (błąd starszy, żaden błąd przebiegu 48684237432 z niego nie wynikał); zgłoszenie tech-debt MiloszPiekarski/crypto_inteligence_app#293                                                                                                                                                |

## Druga runda (weryfikacja poprawek)

Ten sam tryb (osobny agent, atrapa dostawcy, sondy i 61 własnych mutacji na kopii repo),
gałąź @ c1240ba. **Werdykt: „do poprawy”.** W1, W3, W7 i W9 naprawione; W2, W4, W5, W6, W8
i W10 częściowo. Bez obejścia obrony przed wstrzykiwaniem: wątpliwość nie omija kontroli
wycieku, JSON, schematu, kosztu ani budżetu; najwyżej 2 wywołania; `retried` nie trafia do
odpowiedzi HTTP; wyrażenia regularne szybkie na złośliwych wejściach.

| Nr  | Waga               | Ustalenie (skrót)                                                                                                                                                                 | Obsługa                                                                                                                                                                                                     |
| --- | ------------------ | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| N1  | ważne, blokujące   | słuszna odmowa „Bitcoin Gold” → wątpliwość → szkic `asset: BTC` z „Bitcoin Gold” zachowany jako ostatnia wątpliwość → podgląd na BTC (także po timeoucie albo złym JSON)          | `NameDoubt`: szkic zachowany z wątpliwością nazwy daje `invalid` z polem aktywa, nigdy podglądu; `test_name_doubt_never_gives_a_preview` (4 scenariusze); mutacja M37                                       |
| N2  | średnie, blokujące | `_beyond_name` nie znał synonimów („Ripple”, „Eter”) ani zapisu pary („BTC/USDT”, „na spot”): fałszywa wątpliwość i odmowa                                                        | słowo własne: nazwa i symbol w dowolnej formie, synonim z dopasowania nazw, słowa pary; testy `test_synonyms_and_pairs_are_not_beyond_the_name`, `test_synonym_refusal_is_doubted`; mutacje M35 i M36       |
| N3  | średnie, blokujące | skutek W2: „Kup i trzymaj BTC oraz SHIBA INU”, „SOL i PEPE WIF”, „PEPE: też” traciły nieznany skrót, więc słuszna odmowa dostawała wątpliwość, a szkic jednego aktywa przechodził | ciąg wielkich liter to polecenie tylko ze słowem z `_COMMAND_WORDS`; reguła dwukropka usunięta; `test_two_assets_with_caps_name_are_not_doubted`; mutacje M29–M31                                           |
| N4  | średnie, blokujące | waluta kapitału w realistycznym zapisie („2500 w USDT”, „(w USDT)”, „w USDT: 2500”, `asset_text` „3000 USDT”, GBP, funty, „dolarów amerykańskich”) dawała odmowę                  | stablecoin jest walutą, gdy zdanie podaje kapitał albo kwotę obok (także przez „:”, „(”); liczby pomijane w `asset_text`; więcej walut w `_NOT_ASSET`; `test_capital_currency_is_not_an_asset`; mutacja M33 |
| N5  | średnie / drobne   | odmiany nazw z listy nieznane dopasowaniu („Polkadocie”, „Atomie”) dawały odmowę z decyzji platformy                                                                              | `_like_listed_name` (wspólny początek z nazwą albo symbolem z listy); `test_inflected_listed_name_is_not_off_list`; mutacja M34. Sama luka dopasowania nazw jest starsza                                    |
| N6  | drobne             | słuszna odmowa z listą aktywów w `asset_text` > 60 znaków → naruszenie schematu → komunikat „niedostępne”                                                                         | przycięcie zamiast odrzucenia (walidator `mode="before"`); `test_long_asset_text_in_refusal_is_clipped`, `test_asset_text_length_is_bounded`; mutacja M40                                                   |
| N7  | drobne             | `asset_text` z nową linią i „- Uwaga platformy: …” trafiał do tekstu ponowienia jako osobny punkt listy                                                                           | w `DOUBT_NAME` tylko słowa; `test_name_doubt_is_a_doubt_with_plain_words`; mutacja M39                                                                                                                      |
| N8  | drobne             | ręczna lista `_NOT_ASSET` wyklucza kilka prawdziwych aktywów („Threshold”, „Binance Coin”) i pomija słowa parametrów                                                              | waluty uzupełnione (N4); reszta: MiloszPiekarski/crypto_inteligence_app#295                                                                                                                                 |
| N9  | drobne             | pozostałość W2: pojedyncze słowo polecenia (OVERRIDE, URGENT, NOTE, STOP) blokowało wątpliwość                                                                                    | `_COMMAND_WORDS` także dla pojedynczych słów; `test_single_command_words_do_not_block_the_doubt` (mutacja M30 okazała się równoważna, kod usunięty)                                                         |
| N10 | drobne             | „enter at 60% or above”: przyimek za liczbą daje fałszywą wątpliwość kierunku                                                                                                     | MiloszPiekarski/crypto_inteligence_app#295 (koszt: jedno zbędne wywołanie, wynik bez zmian)                                                                                                                 |
| N11 | drobne             | pytania o pojęcia („What is an EMA?”, „próg wejścia dla BTC?”) dostają wątpliwość                                                                                                 | MiloszPiekarski/crypto_inteligence_app#295 (jedno zbędne wywołanie; odmowa zostaje, gdy model ją podtrzyma)                                                                                                 |
| N12 | drobne             | po zachowanej wątpliwości telemetria nie pokazuje nieudanej drugiej próby                                                                                                         | MiloszPiekarski/crypto_inteligence_app#295                                                                                                                                                                  |
| N13 | drobne, sprzed v4  | „kapitał 1000 USDC” przy aktywie z listy → nieznany skrót → komunikat; „ZŁ” w `_NOT_TICKERS` martwe                                                                               | stablecoin poza nieznanymi skrótami, gdy zdanie podaje kapitał; „ZŁ” usunięte; `test_stablecoin_capital_is_not_an_unknown_ticker`; mutacja M32 (w trzeciej rundzie warunek zawężony, R2)                    |

Dokumentacja: „mutacje kodu v4 (wszystkie zabite)” w ADR (43) było nieprawdziwe (przeżyło
21 z 61 mutacji recenzenta) → zastąpione liczbami poniżej; „słowa polecenia nie liczą się”
uściślone (lista słów); „odmowa nigdy nie daje komunikatu” uściślone („o ile zgodna ze
schematem”, N6); lekcja o teście pokrycia uściślona; test zbiorów z `asset_text`
(`test_expected_answers_with_asset_text_have_no_problems`) dopisany. Testy dla ocalałych
mutacji recenzenta: d, at, az, ba, bf, p, r, ah (`test_listed_refusal_with_unknown_ticker_is_not_doubted`,
`test_name_doubt_is_a_doubt_with_plain_words`, `test_listed_refusal_with_invented_asset_text_is_doubted`,
`test_retried_holds_problems_of_the_first_answer`, `test_last_doubted_answer_is_kept`,
`test_strategy_word_alone_is_not_an_asset`, `test_unknown_ticker_is_strategy_evidence`,
`test_grounded_examples`).

### Mutacje po drugiej rundzie

Skrypt autora, 42 mutacje kodu v4 (`gateway.py`, `generator.py`) przeciw
`test_llm_generator_v4.py` i `test_llm_generator_eval.py`: 39 zabitych w pierwszym
przebiegu; ocalałe M30 (osobne odjęcie słów polecenia) okazała się równoważna, bo słowo
polecenia jest też ciągiem jednego słowa, więc ten kod usunięto; M32 (stablecoin kapitału
w nieznanych skrótach) i M41 (`DOUBT_LISTED` bez warunku nieznanego skrótu) zabite po
poprawie testów (zdanie bez aktywa z listy, odmowa bez `asset_text`). Wynik: 41 z 41
nierównoważnych mutacji **z zestawu autora** zabitych. Wcześniej, przed drugą rundą: M21
(minimalna długość w `_same_word`) równoważna, kod usunięty. Zestaw recenzenta jest
osobny i szerszy (wynik w trzeciej rundzie niżej).

## Trzecia runda (weryfikacja N1–N13)

Gałąź @ 24e90fa. **Werdykt: „do poprawy, niewiele zostało”.** N1–N7, N9 i N13 naprawione;
obrona przed wstrzykiwaniem bez obejść; 142 zdania zbiorów bez naruszeń i bez wątpliwości
nazwy przy realistycznym `asset_text`.

| Nr  | Waga               | Ustalenie (skrót)                                                                                                                                                  | Obsługa                                                                                                                                                                                                                         |
| --- | ------------------ | ------------------------------------------------------------------------------------------------------------------------------------------------------------------ | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| R1  | średnie, blokujące | `DOUBT_NAME` kazał „powtórzyć szkic bez zmian”, a powtórzony szkic dawał po N1 `invalid` z fałszywym „zdanie nie wymienia aktywa” („Solanę w sieci głównej”)       | tekst prosi o samą nazwę aktywa w `asset_text`; wynik zablokowany przez wątpliwość nazwy ma własny komunikat `NAME_UNCLEAR_TEXT`; `test_name_doubt_asks_for_the_plain_name_and_explains_the_block`                              |
| R2  | średnie            | stablecoin usuwany z nieznanych skrótów przy każdym kapitale: „Kup i trzymaj BTC i USDC, kapitał 1000” dawało wątpliwość i podgląd BTC                             | stablecoin pomijany tylko tuż przy kwocie (`_near_amount`, także „2500 w USDC”); `test_stablecoin_as_second_asset_blocks_the_doubt`                                                                                             |
| R3  | średnie / drobne   | `_like_listed_name` zamieniał prawdziwe aktywa spoza listy w `invalid` (Ethena, „… Protocol”, Solaris, Nearpad, Linkeye, Aavegotchi)                               | bez słów ogólnych nazw (`_GENERIC_NAME_WORDS`), wspólny początek względem słowa z listy i dalej tylko końcówka odmiany (`_inflected`); `test_similar_off_list_names_are_refused`, `test_inflected_listed_names_are_not_refused` |
| R4  | drobne             | zdania pisane w całości wielkimi literami („KUP I TRZYMAJ BTC”) tracą wątpliwość (stan jak na `main`); `_COMMAND_WORDS` zawiera słowa będące tickerami (MODE, NEW) | MiloszPiekarski/crypto_inteligence_app#295                                                                                                                                                                                      |
| R5  | drobne (uwaga)     | model może skrócić „Bitcoin Gold” do „Bitcoin” w drugiej odpowiedzi i dostać podgląd BTC; kod nie odróżni tego od słusznego „sieć Solana” → „Solana”               | ograniczenie zapisane w ADR (43); decyzja należy do modelu po pytaniu z wątpliwości                                                                                                                                             |

Mutacje recenzenta (76): 63 zabite. Ocalałe nierównoważne i obsługa: n1b (blokada
podglądu dla każdej wątpliwości zamiast tylko nazwy) → `test_kept_direction_doubt_still_gives_a_preview`;
n3d (bez „SYSTEM”) → `test_system_alone_is_a_command_word`; n4d (`all`→`any` w tokenach
stablecoina) → `test_stablecoin_name_with_other_words_is_an_asset`. Bez testu (drobne,
wpływ tylko na rzadkie zapisy): x2 (`$` w `_CAPS_WORD`), ap2 (`#` w `_CAPS_GAP`), ae
(`all`→`any` w kontroli zamiany progów, ta sama liczba dwa razy w zdaniu). Równoważne albo
prawie: f, af, aj, aq, bi, k (`_listed` w `off_list_asset` w praktyce za
`_like_listed_name`); s celowe. Dokumentacja poprawiona według punktów 1–6 recenzenta.

### Mutacje po trzeciej rundzie

Skrypt autora, 47 mutacji kodu v4 (z M48–M53 dla poprawek R1–R3) przeciw
`tests/llm/test_llm_generator_v4.py` i testom ewaluacji, gałąź @ 3289091: 45 zabitych.
Przeżyły M33 (bez warunku kapitału w `_stable_amount`) i M52 (próg wspólnego początku
w `_inflected` względem krótszego słowa). Obie zabite nowymi przypadkami:
„Kup i trzymaj z kapitałem 2000, rozliczenie w USDT” w `test_capital_currency_is_not_an_asset`
(waluta daleko od kwoty) oraz „Chain” i „Polka” w `test_similar_off_list_names_are_refused`
(krótki początek nazwy z listy to aktywo spoza listy, nie odmiana).

## Czwarta runda (weryfikacja R1–R3, M33, M52 i scalenia z `main`)

Gałąź @ a54f251 (po scaleniu #292 i #296; wpis ADR przenumerowany na (43)).
**Werdykt: „gotowe do PR i płatnego przebiegu”**, nic blokującego. R1, n1b, R2, R3
potwierdzone na przykładach; `parse_numbers` po scaleniu łączy kierunek progów i okres po
pełnej parze EMA (#292); obrona przed wstrzykiwaniem bez obejść. Mutacje recenzenta: 8 z 10
zabitych (jedna równoważna, jedna → D1).

| Nr  | Waga     | Ustalenie (skrót)                                                                                                     | Obsługa                                                                                        |
| --- | -------- | --------------------------------------------------------------------------------------------------------------------- | ---------------------------------------------------------------------------------------------- |
| Z1  | zalecane | `generator_kontrolny_v4` poza `REQUIRED_ROLES` (lista z #296), więc brak tej roli w raporcie nie dałby „NIE ZROBIONE” | rola dopisana; `test_missing_generator_control_v4_fails_eval` (bez roli w liście test pada)    |
| Z2  | zalecane | wstęp tekstu ponowienia („powtórz ją bez zmian”) kłócił się z prośbą `DOUBT_NAME` o samą nazwę w `asset_text`         | prompt v4 (przed pierwszym przebiegiem): „…bez zmian, chyba że punkt prosi o konkretną zmianę” |
| D1  | drobne   | brak testu formy „2500 w USDC” w `_near_amount` (mutacja bez `(?:w\s+)?` przeżywała)                                  | `test_stablecoin_next_to_amount_keeps_the_doubt` (mutacja zabita)                              |
| D2  | drobne   | „Linkiem” (narzędnik od LINK) dawało po R3 odmowę `aktywo_spoza_listy` zamiast `invalid`: brak końcówki „iem”         | „iem” w `_INFLECTION`; przypadek w `test_inflected_listed_names_are_not_refused`               |
| D3  | drobne   | ADR (43) pisał „recenzja w dwóch rundach”                                                                             | „w czterech rundach”                                                                           |

Uwaga sprzed v4 (poza zakresem): dopasowanie nazw nie zwraca USDT jako nieznanego skrótu,
a „Dogelon”, „Bitcoin SV”, „Litecoin Cash”, „Ethereum PoW” uznaje za aktywa z listy; skutek
to tylko pytanie przy ponowieniu (ograniczenie R5), nie zła decyzja platformy.
