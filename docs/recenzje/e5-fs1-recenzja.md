# Recenzja PR #451 (E5-1, zbiór fs-1), gałąź claude/E5-cechy-fs1 @ c881557

Uruchomione: 81 testów `tests/features` przechodzi (88 s; testów `-m db` nie uruchamiałem, Docker niesprawdzony). Sondy w `scratchpad/rev/probe.py`.

## Bloker

**B1. Opóźnienie publikacji DTWEXBGS (dxy) = 2 dni jest za krótkie.** `exogenous.py:74`. Szeroki indeks dolara Fed (H.10) wychodzi raz w tygodniu (w poniedziałek, z dziennymi wartościami za poprzedni tydzień). Wartość z wtorku pojawia się w FRED po ok. 6 dniach, a cecha dostaje ją po 2 dniach. Historia będzie dociągana wstecz (`seen_at` = chwila dociągnięcia), więc jedyną ochroną jest `lag_ms`, a ta tu zagląda w przyszłość do ok. 5 dni. _Przypuszczenie z wiedzy o harmonogramie H.10, bez sprawdzenia w sieci._ Poprawka: dostępność = najbliższy poniedziałek po D, 22:00 UTC (z zapasem na święta), albo usunięcie `dxy_chg_5d` z fs-1.

**B2. Parametry punktowości nie wchodzą do skrótu wersji.** `lag_ms`, `max_age_ms` (`:69-79`), `FUNDING_MAX_AGE_MS`, `OI_MAX_AGE_MS` i przesunięcie OI +1 h (`pgstore.py`, `HOUR_MS` w `open_interest`) nie trafiają do `as_json`. Sprawdzone uruchomieniem: `fs1_version()` jest taki sam przy lag dxy 2 d i 9 d. Skutek: poprawka B1 albo B3 zmieni wartości pod tą samą wersją `fs-1` w `feature_values`. Poprawka: dopisać te liczby do `params` (`lag_h`, `max_age_h`, `delay_h`) albo do `fs1_definition()`.

## Ostrzeżenia

**O1. Poprawki wartości dziennych w pełnym przeliczeniu bez `known_at`.** `exogenous.py:199-208`. Wszystkie wersje dnia mają ten sam `available_ms`, a `bisect_right` bierze ostatnią, czyli najnowszą poprawkę, bez względu na `seen_ms`. Sprawdzone uruchomieniem: poprawka widziana 5 dni po dacie dostępności jest używana już w chwili dostępności (`(99.0,'ok')`, przy `known_at=t` wychodzi `40.0`). To samo dzieje się z `known_at` ustawionym globalnie w `recompute_history`. Skutek: trening na wartościach poprawionych, a na żywo widać pierwszą wersję (rozjazd trening/produkcja, przeciek poprawek DefiLlama i FRED). Poprawka: dla każdego t brać wersję z `seen_ms ≤ max(t, available_ms)`, a przy `known_at=None` pierwszą wersję (`first_value`). Dodać test z poprawką; `test_no_look_ahead` ma jedną wersję na dzień.

**O2. FRED: dane z piątku dostępne w niedzielę.** `:73,75,76`. DGS10, T10Y2Y i VIXCLS pojawiają się w FRED w następnym dniu roboczym (piątek → poniedziałek, ok. 21-22 UTC; dodatkowo święta w USA). Docstring `:16-18` twierdzi, że reguła jest zachowawcza, a nie jest: w każdy weekend zagląda do przodu o ok. 40-46 h. To raczej rozjazd z produkcją niż informacja niepubliczna. Poprawka: następny dzień roboczy USA + 22 h UTC.

**O3. Funding: mieszane interwały rozliczeń.** `_funding` `:245-261`. Bybit i OKX zmieniają interwał (1/2/4/8 h) dla zmiennych kontraktów. Sprawdzone uruchomieniem: przy tej samej stopie godzinowej (8 h po 0,0008 i 1 h po 0,0001) wychodzi średnia 0,00045. Przy krótszym interwale 90 rozliczeń to też nie jest 30 dni. Poprawka: normalizować do stopy na godzinę (różnica `ts`) i brać okno z-score po czasie (30 dni), a nie po liczbie rozliczeń.

**O4. Sześć z 12 cech jest zawsze NaN.** Nie ma pobierania FRED ani `tvl_total`, a `ext_daily.source` CHECK (`v0017`) nie dopuszcza `'fred'`. Wersja `fs-1` zamraża definicję, zanim powstanie kolektor. Trzeba to jawnie zapisać w stanie 03 (jest tylko „E4-7 ⬜”). Inna możliwość: wejść z fs-1 dopiero razem z kolektorem.

## Drobne

- `test_no_look_ahead` jest tautologią: obcięcie po `available_ms` = ta sama reguła co w kodzie. Nie sprawdza samych opóźnień (te sprawdza tylko `test_reference_values` dla FRED 2 d).
- Średnia giełd zmienia skład, gdy jedna giełda jest nieaktualna (skoki cechy). Z-score nie sprawdza, czy okno 90 punktów obejmuje około 30 dni, choć w danych mogą być luki.
- Na żywo każde wywołanie czyta całą historię: 7 zapytań dziennych powtarzanych dla każdej pary i `_PERP` bez dolnej granicy `ts`. Warto cache'ować serie dzienne na cykl i ograniczyć okres do `as_of - 31 d`.

## Sprawdzone, bez uwag

- Grant `open_interest=SELECT` jest minimalny i zgodny z `EXPECTED_TABLES` i `REWRITES`.
- `_PERP.format` dostaje tylko stałe `LiteralString` z kodu, wartości idą parametrami: nie ma wstrzyknięcia.
- Funding Bybit i OKX ma znacznik rozliczenia (`fundingRateTimestamp`/`fundingTime`). OI dostaje +1 h od chwili pomiaru, czyli zachowawczo.
- Wzory z-score (populacyjny), ln zmiany, `max_age` w obu punktach i `missing_data` są poprawne.
- Wydajność (uruchomione): pełne przeliczenie 34 tys. godzin dla 1 pary trwa ok. 1,0 s (20 par ok. 20 s). `last_only` bez I/O trwa 5 ms.

## Co poprawiono (decyzja asystenta, zgoda ogólna właściciela 16.12.2026)

| Uwaga                     | Poprawka                                                                                                                                                             | Test                                                                                      |
| ------------------------- | -------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ----------------------------------------------------------------------------------------- |
| B1, indeks dolara         | reguła `us_weekly_h10_22h`: pierwszy dzień roboczy USA po piątku tygodnia dnia D, 22:00 UTC; `max_age` 9 dni                                                         | `test_availability_follows_publication_calendar` (daty z kalendarza H.10 wpisane ręcznie) |
| B2, wersja                | `fs1_definition()["point_in_time"]`: reguły serii, godzina publikacji, progi wieku, funding (podstawa 8 h, minimum rozliczeń, zasada poprawek), opóźnienie OI        | `test_point_in_time_rules_are_part_of_the_version`                                        |
| O1, poprawki              | `_at`: wersja widziana do `t`, a gdy żadnej jeszcze nie widziano, pierwsza zobaczona                                                                                 | `test_revision_is_not_used_before_it_was_seen`                                            |
| O2, weekend FRED          | reguła `us_next_business_22h`: następny dzień roboczy USA (święta rezerwy federalnej) o 22:00 UTC                                                                    | test kalendarza i `test_federal_reserve_holidays_2024`                                    |
| O3, interwały funding     | stopa przeliczona na 8 h według odstępu od poprzedniego rozliczenia; z-score z okna 30 dni po czasie (≥ 30 rozliczeń, okno pokryte)                                  | `test_funding_with_mixed_intervals_is_per_8h`, wartości referencyjne                      |
| O4, 6 cech NaN            | pobieranie FRED i `tvl_total` daje PR #435 (migracja 0026 dopuszcza `fred`); do jego scalenia te cechy mają status `missing_data`, zapis w `docs/produkt/stan/03.md` | —                                                                                         |
| drobne: tautologia        | test właściwości zostaje (sprawdza spójność obcięcia), a opóźnienia sprawdzają niezależne daty z kalendarza                                                          | jak wyżej                                                                                 |
| drobne: zapytania na żywo | bez zmiany w tym PR: worker przechodzi na `fs-1` po 24.12, wtedy ograniczenie dolne czasu w `_PERP` i pamięć serii dziennych (zapis w stanie 03)                     | —                                                                                         |
