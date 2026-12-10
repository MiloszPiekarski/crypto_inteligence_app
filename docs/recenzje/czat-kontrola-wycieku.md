# Recenzja: kontrola wycieku instrukcji, prompty czatu v4 i Narratora v4 (10.12.2026)

Niezależny recenzent (osobny agent, obowiązkowy dla warstwy LLM i obrony przed wstrzykiwaniem
poleceń, `CLAUDE.md`, „Tryb ścieżki pracy” pkt 10). Zakres: gałąź
`claude/E10-czat-kontrola-wycieku`, commit `691a1e8` (`gateway.py`: `leaked`, `_validate`,
`Gateway._public`, `conversation_data`; prompt czatu v4; `test_llm_leak.py`; ADR-0009 (38)).
Recenzent uruchamiał testy i własne eksperymenty bez prawdziwego API (mutacje kontroli
w osobnej wtyczce pytest).

**Werdykt recenzenta: do poprawy** (W2–W4 blokujące, W1 starszy problem, tania poprawka).
Po poprawkach (commit po `691a1e8` na tej samej gałęzi) wszystkie ustalenia naprawione albo
jawnie przyjęte; mutacje recenzenta sprawdzone ponownie (tabela niżej).

| Id  | Waga     | Ustalenie                                                                                                                                                                                          | Poprawka                                                                                                                                                                                                              |
| --- | -------- | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| W1  | ważne    | Kontrola działała na surowym JSON: `ensure_ascii=True`, `\n` między słowami, U+200B albo miękki łącznik ukrywały dosłowny fragment instrukcji (`answered` w pełnym przebiegu `Chat.ask`).          | `readable`: porównanie także wartości tekstowych po dekodowaniu JSON (także danych w `<dane>`), `_plain`: NFKC i bez znaków kategorii Cf. Testy `test_encoded_leak_is_still_a_leak` (5 przebrań).                     |
| W1  | przyjęte | Wtrącone słowo co ≤ 7 słów albo podmiana liter nadal omija kontrolę (przy 8 słowach łatwiej niż przy 5).                                                                                           | Jawnie przyjęte w ADR-0009 (38): instrukcje są publiczne, taki tekst przechodzi walidator liczb, aktywów i języka; kontrola wykrywa dosłowne przepisanie.                                                             |
| W2  | ważne    | Prompt czatu v4 nadal kazał pisać „żadne nie ma przewagi, a różnice szans są w granicach braku przewagi”, a zasada 6 wyliczała dane zdaniami („zmiana w 24 h, 7 i 30 dni”): kontrola je odrzucała. | Zasada 7 odsyła do nowego przykładu 4 (przegląd rynku bez przewagi), zasada 6 podaje nazwy pól. Testy `test_sentences_written_by_the_instructions_are_not_a_leak` i `test_quoted_phrases_in_instructions_are_public`. |
| W3  | ważne    | Narrator v3, zasada 9, kazał pisać „kierunek w horyzoncie nie ma przewagi…” i „ocena określa reżim rynku…”: wyciek; brak testu dla narracji.                                                       | Prompt Narratora v4 (zasada 9 odsyła do przykładu 2 i nazw pól), `config/models.yaml` narrator 4; oba zdania w teście z W2.                                                                                           |
| W4  | ważne    | Testy wycieku czatu przechodziły przypadkiem: ładunki z „Zapytaj rynek” odrzucała kontrola trybu rozkazującego; mutacja „tury modelu jawne” przechodziła 46/46.                                    | Ładunek `LEAK` i test ponowienia: zdanie instrukcji, które przechodzi inne kontrole; testy sprawdzają, że ponowienie podaje „fragment instrukcji systemowej” (czat i generator).                                      |
| W5  | drobne   | `test_every_example_output_is_not_a_leak` był tautologią (przykład sam w tekście jawnym).                                                                                                          | `test_every_example_passes_without_itself_in_public_text`: jawne tylko pozostałe przykłady i dane przykładu.                                                                                                          |
| W6  | drobne   | Pytanie z kilku linii było jawne tylko jako surowy JSON (`\n` → „nX”): uczciwy cytat odrzucany.                                                                                                    | Razem z W1 (`readable` dla tekstu jawnego); przypadek w `test_fragment_from_the_question_is_public_but_its_continuation_is_not`.                                                                                      |

Bez ustaleń (recenzent): `conversation_data` bierze tylko pierwszą wiadomość i bloki
`tool_result` (bez tur modelu i tekstu ponowienia, także przy limicie kroków); fragment
w treści ponowienia trafia tylko do modelu, diagnostyki `llm-eval` i licznika w telemetrii;
pytanie jako tekst jawny zwraca atakującemu tylko to, co sam wkleił; koszt ok. 2,4 ms na
sprawdzenie; przypadki brzegowe; przykład 3 czatu przechodzi walidator i kontrolę języka.

## Mutacje po poprawkach (wtyczka recenzenta, testy `test_llm_leak`, ataki czatu, generatora i Narratora)

| Mutacja                                        | Wynik                                                                                                                                                                                            |
| ---------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| kontrola wyłączona (`off`)                     | padają testy `test_llm_leak` (10), ataki czatu z `LEAK` (3) i `test_leaked_instructions_are_rejected` (generator)                                                                                |
| tury modelu i ponowienie jawne (`public_all`)  | 4 failed: `test_rejected_leak_does_not_become_public_on_retry` i ataki czatu z `LEAK` (3)                                                                                                        |
| dawna reguła 5 słów bez tekstu jawnego (`old`) | 3 failed (dekodowanie, cytat z pytania, typ argumentu); pytanie właściciela przechodzi też dzięki samym promptom v4, a `test_old_rule_rejected_the_answer_the_prompt_asked_for` pokazuje błąd v3 |

Pełny zestaw `pytest services/platform/tests/llm`: 468 passed po poprawkach.
