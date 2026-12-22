# Recenzja: Mózg AI M2, bramka G20b i workflow lab-report

Niezależny recenzent (osobny agent), 21.12.2026. Recenzja jest obowiązkowa według CLAUDE.md, bo zmiana dotyczy kontroli bramek (`gates/G20b.yaml`, `ci.yml`) i workflow z kluczem SSH do serwera.

## Zakres

- Commit `4f8b0ec7`: `G20b.yaml`, cele `lab-*-test`, gate-next 20b, `lab-report` bez wejść.
- Commit `f58d1b82`: `lab-report.yml`, punkt montowania `/data/lab` w Dockerfile.
- Commit `0e55c934`: `backtest/_impl/lab.py`.

## Co sprawdzono

- Czy checks w `gates/G20b.yaml` pokrywają kryteria G20b z `testy.md` (3c). Przejrzana treść testów w `tests/bot_core`, `tests/backtest` i `tests/features` (tautologie, siła asercji).
- Wyniki testów:
  - `make -s lab-ledger-test`: 48 passed;
  - `make -s lab-replay-test`: 1 passed;
  - `make -s lab-features-test`: 14 passed;
  - `make -s lab-stats-test`: 20 passed;
  - `uv run pytest -q scripts/tests`: 607 passed.
- Mutacja `lab.py` na kopii (DSR z `n_trials=1` i wariancją 0): przeżywa.
- Krok `ssh … | tee` odtworzony lokalnie w `bash -e` i w `bash -eo pipefail`. CLI `lab` na pustej historii zwraca kod 0 i pusty raport.
- Bezpieczeństwo `lab-report.yml`: wstrzyknięcie poleceń, montaże, izolacja kontenera, klucz, limity czasu. Do tego Dockerfile, zgodność `ci.yml` z `test_workflows.py` i prawdomówność raportu (W1).

## Ustalenia

| #   | Waga    | Ustalenie                                                                                                                            | Poprawka                                                                                   |
| --- | ------- | ------------------------------------------------------------------------------------------------------------------------------------ | ------------------------------------------------------------------------------------------ |
| 1   | poważna | Brak `pipefail`: `ssh … \| tee` ukrywa błąd ssh, dockera, `timeout` (124) i wyjątek Pythona, więc job jest zielony z pustym raportem | `set -o pipefail` w kroku i asercja w `test_workflows.py`                                  |
| 2   | poważna | Pusta historia albo same brakujące pary: kod 0 i pusty raport                                                                        | kod ≠ 0, gdy rodzina nie ma par albo ma `missing`; test CLI                                |
| 3   | średnia | Markdown nie pokazuje `missing`, a dowodem jest właśnie Markdown                                                                     | sekcja „Brak historii” i test `lab_markdown`                                               |
| 4   | średnia | DSR liczony z najlepszej próby całego rejestru (inne giełdy, stary kod), więc N się różni i brak nazwy próby                         | najlepsza para z bieżącego przebiegu; N i wariancja z rodziny; nazwa, N i V[SR] w raporcie |
| 5   | średnia | DSR w raporcie nie ma testu (mutacja przeżywa)                                                                                       | test niezależnego przeliczenia z wpisów rejestru                                           |
| 6   | drobna  | DSR sprawdzony tylko na przykładzie z pracy                                                                                          | Monte Carlo maksimum Sharpe'a z N prób                                                     |
| 7   | drobna  | Hypothesis z niezależnym przeliczeniem jest tylko dla księgi i wypełnień                                                             | właściwość silnika dla losowych zleceń                                                     |
| 8   | drobna  | Nierównowaga arkusza: test liczy tylko średnią z gotowej kolumny                                                                     | sprawdzenie (bd − ad)/(bd + ad) i odwołanie do testu G20a                                  |
| 9   | drobna  | `data_hash` to opis, nie hash treści                                                                                                 | SHA-256 treści plików                                                                      |
| 10  | drobna  | Funding: złączenie `inner` po cichu gubi stawki                                                                                      | liczba pominiętych stawek w metrykach próby                                                |
| 11  | drobna  | `labdata` utworzony z obrazu sprzed `/data/lab` dostanie właściciela root                                                            | uruchamiać po wdrożeniu (komentarz w workflow)                                             |
| 12  | drobna  | Brak objaśnienia PSR i DSR                                                                                                           | zdanie: to diagnostyka, nie pewność przewagi z W1                                          |

Bez uwag:

- brak wstrzyknięcia poleceń (giełda ze stałej listy, bez `${{`);
- dwa montaże: `streamdata` tylko do odczytu, zapis tylko do `labdata`;
- izolacja kontenera: `--network none`, `--read-only`, `--cap-drop ALL`, `no-new-privileges`, limity pamięci, procesów i CPU;
- klucz tylko przez env, usuwany w `always()`;
- limity czasu 2 × 6600 s mieszczą się w 240 min;
- Dockerfile;
- zgodność `ci.yml` z `test_workflows.py`;
- `G20b.yaml` pokrywa wszystkie kryteria;
- testy księgi, wypełnień i PBO nie są tautologiczne.

## Werdykt

Warunkowo pozytywny:

- poprawki 1–3 przed scaleniem jako dowodu bramki;
- poprawki 4–5 przed pierwszym uruchomieniem `lab-report`;
- poprawki 6–12 mogą poczekać do domknięcia M2.

## Poprawki (asystent, 21.12.2026)

1. `set -o pipefail` na początku kroku i asercja w `test_lab_report_is_manual_offline_and_writes_only_registry`.
2. `lab_from_args` zwraca 1, gdy któraś rodzina nie ma par albo ma brakujące. Test: `test_cli_fails_on_missing_or_empty_history` (para spoza historii i pusta historia Bybit).
3. Sekcja „Brak historii” w Markdown. Test: `test_markdown_shows_missing_pairs_and_dsr_trial`.
4. DSR liczony dla najlepszej pary bieżącego przebiegu. N i wariancja Sharpe'a pochodzą z całej rodziny w rejestrze (ostrożniej: większa korekta). Raport podaje parę, N i V[SR].
5. `test_dsr_in_report_equals_independent_recompute_from_registry` (`statistics.variance`, liczba wpisów). Mutacja `n_trials → 1` teraz pada.
6. `test_expected_max_sharpe_matches_monte_carlo_on_synthetic_trials`: średnie maksimum z N prób zgadza się z wzorem (±2% dla N ≥ 100; ±3% dla N = 10, bo wzór jest asymptotyczny). DSR maleje ze wzrostem N.
7. `test_random_market_orders_equal_independent_recompute`: losowe zlecenia market. Cena wypełnienia i kapitał na końcu zgadzają się z przeliczeniem z przepływów gotówki.
8. Test cech sprawdza nierównowagę z głębokości ±1% i odsyła do dokładnego testu G20a.
9. `data_hash` = SHA-256 plików historii pary i fundingu.
10. `funding_events` zwraca liczbę pominiętych stawek, która trafia do metryk próby (`funding_skipped`). Pod uwagę bierze tylko stawki z okresu historii.
11. Komentarz w kroku workflow: uruchamiać po wdrożeniu obrazu z `/data/lab`.
12. Zdanie w raporcie: PSR i DSR to diagnostyka, nie „pewność przewagi” z W1. Strategie odniesienia nie dają kart A/B.
