# Recenzja: jednostka zapisana raz za wyliczeniem długości średnich (ADR-0009 (44))

- Zmiana: `services/platform/src/goatcash/llm/_impl/generator.py` (`SentenceNumber.long_unit`,
  `_share_long_unit`, kontrola „długość średniej w tygodniach lub miesiącach”), testy
  `services/platform/tests/llm/test_llm_generator_units.py`.
- Powód: naruszenie w opublikowanym szkicu w przebiegu `llm-eval` 48814822908 (zdanie
  odłożone 7 „Średnie 4 i 12 miesięcy na Bitcoinie”; `docs/gates/G10p.md`, „Po generatorze v4”).

## Mutacje autora

Siedem mutacji nowego kodu przeciw `test_llm_generator_units.py`, `test_llm_generator_v4.py`
i `test_llm_generator_eval.py`:

| mutacja                             | wynik                                                                                |
| ----------------------------------- | ------------------------------------------------------------------------------------ |
| bez `_share_long_unit`              | zabita                                                                               |
| bez warunku łącznika                | zabita (po dopisaniu „EMA 2 i 3 na BTC przez 6 miesięcy” i „…, okres 6 miesięcy”)    |
| bez warunku roli EMA                | zabita                                                                               |
| bez warunku „mniejsza od następnej” | zabita                                                                               |
| bez kontroli `in_long`              | zabita                                                                               |
| `any` zamiast `all` w `in_long`     | zabita w drugim przebiegu (`test_same_length_in_hours_elsewhere_is_not_a_violation`) |
| przecinek jako łącznik              | zabita w drugim przebiegu („EMA 2 i 3, 6 miesięcy na BTC”)                           |

## Niezależna recenzja

(wynik niżej, po recenzji)
