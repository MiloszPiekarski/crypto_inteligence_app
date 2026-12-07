# Recenzja: diagnostyka `llm-eval` i poprawka ścisłej kontroli liczb (07.12.2026)

Niezależny recenzent (osobny agent, tryb ścieżki pracy pkt 5 i 10: warstwa LLM), commit
roboczy `532f816`, pliki `services/platform/tests/llm/{real_eval,strict_numbers}.py` i testy.

## Powód zmiany

Pierwsze uruchomienie `llm-eval` na prawdziwym modelu (przebieg 47899606645, koszt 0,4778 USD)
nie zaliczyło G10p: Narrator 5 naruszeń ścisłej kontroli („liczba spoza danych: 14 / 168 /
20”; w danych są nazwy cech `rsi_14`, `corr_btc_168h`, `ema_20_dist` itd.), generator
trafność 93,7% (< 95%, ADR-0009 pkt 3). Raport miał same liczniki, bez treści tekstów i zdań,
więc przyczyny nie dało się wskazać.

## Zmiana

1. `strict_numbers.strict_problems`: nazwa z danych jest maskowana jako całe słowo (granice
   `\w`), a nie przez porównanie słów tekstu z regexu `_WORD`, który łapał też nawiasy
   („(corr_btc_168h)” ≠ `corr_btc_168h`, więc 168 liczyło się jako liczba). Zapis modelu
   „RSI(14)” nadal jest liczbą spoza danych (kontrola ostrzejsza niż walidator platformy,
   ustalenie C8 recenzji C).
2. `real_eval.py`: `RecordingGateway` (podklasa `Gateway`, zapamiętuje `Outcome` każdego
   wywołania bez zmiany działania), diagnostyka w raporcie: naruszenie z fragmentem tekstu,
   szablon z powodem i problemami walidatora, wynik generatora inny niż oczekiwany ze zdaniem
   i zbudowanym JSON E11; pole `details` w JSON. Kryterium bramki bez zmian.

## Ustalenia recenzenta i co z nimi zrobiono

| Ustalenie                                                                                                                                                                                                                                                                                                           | Waga   | Stan                                                                                                                            |
| ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ------ | ------------------------------------------------------------------------------------------------------------------------------- |
| Kontrola nie słabnie poza nazwą przy `(`, `)`, `-`: porównanie starej i nowej wersji na 8 przypadkach testu (stara oblewa dokładnie 2 z nawiasem), fuzz 300 tys. tekstów (różnice tylko dla cyfr nazwy z danych przy `-`/`(`/`)`), próby obejścia na danych Narratora („Cel (rsi_14)250000.”: 250000 dalej wykryte) | —      | potwierdzone; przypadki z łącznikiem i obcą liczbą przy nazwie dodane do testu                                                  |
| `RecordingGateway` nie zmienia budżetu, ponowień, telemetrii; brak sekretów w raporcie (klucz nie trafia do danych, instrukcje są w repo, wyciek instrukcji zamieniany na stały komunikat, błędy pydantic bez `input`)                                                                                              | —      | potwierdzone                                                                                                                    |
| W1: wspólny limit 60 wierszy diagnostyki mógł ukryć generator                                                                                                                                                                                                                                                       | ważne  | poprawione: limit 20 wierszy na rolę (`DETAILS_PER_ROLE`), JSON ma wszystko                                                     |
| W2: wynik generatora `ready` zamiast odmowy bez tego, co model zbudował                                                                                                                                                                                                                                             | ważne  | poprawione: aktywo i JSON E11 (bez `asset_id`, `end`) w wierszu                                                                 |
| D1: rola adwokata zgadywana po podciągu wiersza                                                                                                                                                                                                                                                                     | drobne | poprawione: `fallback_details` zwraca `(rola, wiersz)`                                                                          |
| D2: nieaktualny docstring `strict_numbers`                                                                                                                                                                                                                                                                          | drobne | poprawione                                                                                                                      |
| D3: brak asercji dla adwokata, czatu i łącznika                                                                                                                                                                                                                                                                     | drobne | dodane                                                                                                                          |
| D4: tekst modelu jako markdown w podsumowaniu GitHub                                                                                                                                                                                                                                                                | drobne | poprawione: `md()` poprzedza znaki składni ukośnikiem w podsumowaniu, JSON bez zmian                                            |
| D5: ułamek przyklejony do nazwy kropką („var_95,5%” → sprawdzane „5”), słabość sprzed zmiany                                                                                                                                                                                                                        | drobne | bez zmiany w tym PR: ryzyko niskie (wartość ułamkowa i tak przechodzi kontrolę walidatora platformy), poza zakresem diagnostyki |

Werdykt recenzenta: zmiana może iść do PR; ponowna recenzja ścisłej kontroli niepotrzebna.

## Sprawdzenie po poprawkach

- `uv run pytest services/platform/tests/llm/`: 353 passed;
- `uv run pyright` (cały projekt): 0 błędów; `ruff check`, `ruff format --check`: czyste;
- `CI=true make gate G=10p`: 9 PASS, 0 FAIL (z Dockerem: `llm-db`).
