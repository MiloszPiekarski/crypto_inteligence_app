# Recenzja: retencja archiwum surowego 30 dni (Mózg AI, M1, decyzja M42)

Data: 18.12.2026. Recenzent: niezależny agent (osobna sesja, tylko odczyt i testy mutacyjne
na kopiach). Zakres:

- `prune_raw` i pętla usługi `stream-compact` (`stream/_impl/compact.py`);
- opcje CLI `--raw-keep-days` i `--raw-prune-dry-run`;
- prognoza 12 mies. w raporcie G20a (`stream/_impl/report.py`);
- Compose (`streamdata` z zapisem w `stream-compact`, `--raw-keep-days 30`) i testy.

Powód recenzji: usuwanie danych na serwerze jest nieodwracalne. Decyzja właściciela
18.12.2026: „30 dni”.

## Uwagi i poprawki

| #   | Waga          | Uwaga                                                                                                                          | Poprawka                                                                                                                                                                 |
| --- | ------------- | ------------------------------------------------------------------------------------------------------------------------------ | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| 1   | poważna       | Po podbiciu `VERSION` dni bez archiwum surowego znikają z `read_table` i `done_days`, bo nie ma ich z czego przeliczyć.        | Przed usunięciem znacznik dnia dostaje `raw_pruned: true`, a `is_done` uznaje taki dzień w jego wersji („zamrożony”). Komentarz przy `VERSION`. Test z podbiciem wersji. |
| 2   | średnia       | Usunięcie D, gdy D+1 nie ma jeszcze tabel. D+1 czyta z D rozgrzewkę i głowę: przerwa usługi, `_failed`, retencja po `OSError`. | D zostaje, dopóki D+1 (jeśli istnieje na którejś giełdzie) nie ma gotowych tabel. Test.                                                                                  |
| 3   | średnia       | Przy pełnym dysku zapis polityki przed usuwaniem rzucał `OSError`, więc retencja nie zwalniała miejsca.                        | Najpierw usuwanie, potem zapis polityki w osobnym `try`. Test z polityką, której nie da się zapisać.                                                                     |
| 4   | średnia       | Pliki dopisane do dnia po kompaktacji (zaległy bufor, skok zegara) przepadłyby bez śladu w Parquet.                            | Dzień z plikiem nowszym niż jego znacznik `_done` zostaje, z ostrzeżeniem w logu. Test.                                                                                  |
| 5   | średnia       | Skok zegara w przód o ponad 30 dni usunąłby całe okno naraz.                                                                   | Usuwamy tylko wtedy, gdy giełda ma co najmniej `keep_days` nowszych katalogów dni. Test.                                                                                 |
| 6   | średnia       | Stary plik polityki (usługa zatrzymana albo wstrzymana) skracał prognozę G20a.                                                 | `written_at_ms` w polityce. Raport bierze ją tylko, gdy jest świeża (3 h) i nie pochodzi z trybu próby. Test.                                                            |
| 7   | drobna        | `--raw-keep-days 1` zapisywał politykę i wywracał usługę w pętli restartów.                                                    | Walidacja w argparse i w `prune_raw` przed zapisem. Test CLI.                                                                                                            |
| 8   | drobna        | Typy w JSON: `true` jako 1 dzień, `[1]` wywracało raport.                                                                      | `type(keep) is int`, ≥ 2, `dry_run is False`, `isinstance(policy, dict)`. Test (także `30.0`).                                                                           |
| 9   | drobna        | Prognoza liczyła statystyki i newsy jak dni usuwane i brała `keep` zamiast `keep + 1` dni.                                     | Statystyki i newsy liczone osobno, przez cały rok, oraz `keep + 1` dni giełd. Test z niezależnie policzonymi bajtami.                                                    |
| 10  | drobna        | `date.fromisoformat` przyjmuje `20261201` i `2026-W49-2`.                                                                      | Tylko nazwy równe `day.isoformat()`. Test.                                                                                                                               |
| 11  | drobna        | Przy procesie `stream` działającym ponad 30 dni usunięcie pierwszego pliku uruchomienia gubiło nagłówek z parami.              | Nagłówki uruchomień kopiowane do `out/_runs` przed usunięciem. `day_feed` czyta kopię. Test.                                                                             |
| 12  | drobna        | Brak testu połączenia opcji z pętlą usługi.                                                                                    | Przebieg usługi wydzielony do `compact_and_prune`. Testy: CLI przekazuje opcje, przebieg przekazuje retencję.                                                            |
| 13  | informacyjnie | Usuwane są też dni z `complete: false` albo uszkodzonymi plikami, więc po poprawce parsera nie da się ich przeliczyć.          | Zgodne z ceną przyjętą przez właściciela. Zapisane w decyzji M42.                                                                                                        |

## Testy mutacyjne po poprawkach

Każde zabezpieczenie wyłączone osobno (kopie plików, przywrócone po każdej mutacji) wywraca
co najmniej jeden test:

- D+1;
- mtime;
- liczba nowszych dni;
- nagłówki uruchomień;
- dni zamrożone;
- ścisła nazwa katalogu;
- dowiązanie;
- typ liczby dni;
- świeżość polityki;
- `keep + 1`;
- retencja przekazywana w przebiegu usługi.

Wynik: 135 testów `tests/stream` przechodzi, a do tego ruff, pyright i import-linter
(16 kontraktów).
