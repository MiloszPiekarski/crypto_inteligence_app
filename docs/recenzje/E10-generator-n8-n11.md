# Recenzja: słowa, które nie są aktywem (#295 N8), i pytania o pojęcia (#295 N11)

Niezależny recenzent (osobny agent), 23.12.2026, rozmowa 05. Zakres: commit `7bb2f37f` na gałęzi
`claude/E10-generator-n8-n11` (`llm/_impl/generator.py`: `_not_asset`, `_coin_name`,
`off_list_asset`, `concept_question`, `_refusal_doubts`; testy
`tests/llm/test_llm_generator_n8_n11.py`). Recenzja obowiązkowa: warstwa LLM i obrona przed
wstrzykiwaniem poleceń.

Wstrzykiwanie poleceń: bez ustaleń. `concept_question` tylko usuwa wątpliwość przy odmowie
`poza_tematem`; odmowa zostaje ostateczna, do promptu nie trafia żadna nowa treść.

## Ustalenia i poprawki

| Nr  | Waga   | Ustalenie                                                                                                                                                                                                         | Poprawka                                                                                                                                                                                                                      |
| --- | ------ | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| 1   | błąd   | N11: prośby o test w formie pytania traciły wątpliwość („Jaka jest skuteczność EMA na BTC?”, „Jak działałaby strategia kup i trzymaj na BTC?”, „What is the ROI of buy and hold on BTC?”, „…od stycznia”).       | Zdanie z aktywem (z listy albo nieznany skrót) nigdy nie jest pytaniem o pojęcie; do słów wyniku doszły tryb przypuszczający, miary wyniku, polecenie w drugim członie („pokaż”, „run”), kwartał, „od …”, „since” i miesiące. |
| 2   | ryzyko | N8: prawdziwe aktywa spoza listy przestały dawać odmowę („Fasttoken”, „Lossless”, „Slowmist”, „Enterprise coin”): wzorce z `\w*`.                                                                                 | Słowa angielskie i te, od których zaczynają się nazwy aktywów, tylko w formach dokładnych (`_PARAM_WORDS`); wzorce ról i kierunku nie są już używane do tej kontroli.                                                         |
| 3   | ryzyko | N8: fałszywe odmowy z „coin” („krypto coin”, „coin na Binance”, „coin w euro”) i brakujące formy („tokenach”, „coinami”, „monecie”).                                                                              | Nazwa z „coin” tylko ze słowem tuż przed „coin”, które nie jest nazwą ogólną ani słowem funkcyjnym, i bez słowa parametru w tekście; formy odmiany uzupełnione.                                                                |
| 4   | drobne | `_coin_name` zwracał listę używaną jako wartość logiczna (mutacja równoważna); komentarz wskazywał nie tę stałą; słowa wyniku bez granic słów.                                                                    | `_coin_name` zwraca `bool`; komentarz poprawiony; miesiące z granicą słowa (pozostałe słowa wyniku bez granic: kierunek bezpieczny, wątpliwość zostaje).                                                                      |
| 5   | drobne | Mutacje, które przeżyły: dopasowanie wzorca parametru do części słowa (M7), `_COIN_WORD` bez form (M9), `_CONCEPT_QUESTION` bez `^` (M13).                                                                        | Testy: słowa zaczynające się od słowa parametru („pośredni”, „Stopify”, „Entryway”), „coiny”, „coinach”, pytanie nie na początku zdania; M7 znika razem ze wzorcami ról w tej kontroli.                                       |

Mutacje po poprawkach (wszystkie wykryte): `_COIN_WORD` bez form odmiany, `_CONCEPT_QUESTION`
bez `^`, bez warunku aktywa z listy, bez warunku nieznanego skrótu, nazwa z „coin” bez wymogu
słowa przed „coin”, bez wykluczenia nazw ogólnych, bez wykluczenia „coin” przed „coin”, bez
wykluczenia słowa parametru, bez trybu przypuszczającego, bez polecenia w drugim członie.

## Znane ograniczenia

„Threshold” (prawdziwe aktywo) zostaje słowem strategii, bo nazwa strategii progu oceny po
angielsku jest ważniejsza; zdanie z nim daje komunikat, nie odmowę `aktywo_spoza_listy`. Pytanie
o pojęcie z nazwą aktywa spoza listy pisaną małymi literami i bez słowa wyniku („Co to jest
kup i trzymaj na arbitrum?”) może dostać słuszną albo niesłuszną odmowę bez drugiej próby;
model nadal widzi pełne zdanie.
