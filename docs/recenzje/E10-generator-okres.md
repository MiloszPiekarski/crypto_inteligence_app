# Recenzja: pole `period_skipped` generatora strategii (#291 pkt 1–2)

Niezależny recenzent (osobny agent), 23.12.2026, rozmowa 05. Zakres: commit `c8c0c9d5` na
gałęzi `claude/E10-stan-05`: `SentencePeriod.other_texts`, `parse_period`, `period_skipped`,
`BacktestDraft.period_skipped` (`llm/_impl/generator.py`), `StrategyDraftAnswer.period_skipped`
(`http_api/schemas.py`, `http_api/generator.py`), atrapy panelu i kontrakt OpenAPI. Kształt pola
uzgodniony z rozmową 07 (panel). Recenzja obowiązkowa: warstwa LLM.

## Ustalenia i poprawki

| Nr  | Waga   | Ustalenie                                                                                                                     | Poprawka                                                                                                                                          |
| --- | ------ | ----------------------------------------------------------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------- |
| 1   | ważne  | Ułamki i liczby ze spacją dawały zły tekst („1,5 roku” → „5 roku”, „1 000 dni” → „000 dni”).                                  | Tekst od pierwszej cyfry całej liczby (`_NUMBER_BACK`).                                                                                           |
| 2   | ważne  | Ciche pominięcia mimo pola: „przez tydzień”, „przez dzień” (bez liczby), okres równy długości EMA („EMA 12/26 przez 26 dni”). | Tekst także bez liczby (poza samym „dni”); okres równy długości EMA ze słowem okresu zgłaszany, gdy nie ma go na liście (30 dni = 1 miesiąc nie). |
| 3   | ważne  | Fałszywe wypełnienie, gdy liczba z jednostką czasu nie jest okresem testu („trzymaj pozycję 5 dni”, „RSI 14 dni”).            | Tylko okres ze słowem okresu przed nim (`_PERIOD_WORD`: przez, w ciągu, ostatni…, over, for, last, past).                                         |
| 4   | drobne | Daty jako „okres” („w 2024 roku”), zakres ucięty do pierwszej daty.                                                           | Daty nie trafiają do pola (to nie długość okresu); zakresy dat: znane ograniczenie.                                                               |
| 5   | drobne | Brak granicy długości i postaci (300 cyfr, tabulator, cyfry spoza ASCII).                                                     | Stała postać (pojedyncze spacje, cyfry ASCII), najwyżej `MAX_SKIPPED` = 32 znaki z jednostką na końcu.                                            |
| 6   | drobne | Luki w testach (pierwszy z kilku okresów, strażnik `checked` w HTTP).                                                         | Test kilku okresów; strażnik `checked` w HTTP to mutacja równoważna (szkic nie-`ready` ma pustą krotkę `defaults`, więc pole jest już None).      |
| 7   | drobne | Atrapa `draft-period-skipped.json` bez odbiorcy w `apps/web`.                                                                 | Zgodnie z ustaleniem: odbiorcą będzie panel rozmowy 07 (zapisane w stanie 05).                                                                    |

Mutacje po poprawkach (wszystkie wykryte): bez słowa okresu, bez cofnięcia do pierwszej cyfry,
ostatni zamiast pierwszego okresu, bez limitu długości, bez cyfr ASCII, bez zgłaszania okresu
równego długości EMA.

## Znane ograniczenia (pole zostaje null)

Liczebniki słownie spoza listy generatora („pięćdziesiąt dni”), zapis bez odstępu albo skrót
(„50dni”, „2 tyg.”), zakres dat („od 2024 do 2025”) i okres bez słowa okresu przed nim
(„…albo 5 lat”). W tych zdaniach podgląd liczy okres domyślny jak przed zmianą.

## Co recenzent sprawdził bez uwag

Wsteczna zgodność kontraktu (pole opcjonalne, `period_skipped?: string | null`), zgodność
atrap i kontraktu z kodem, odmowa i komunikat z null, zdania EN z latami, miesiącami i
tygodniami odrzucane przez `check_draft` (bez cichego pominięcia), brak możliwości wstrzyknięcia
znaczników (tekst to liczba i jednostka). Płatnych wywołań nie było.
