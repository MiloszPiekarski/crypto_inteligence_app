# Niezależna recenzja kontroli bramki G20a (krok M1, 17.12.2026)

- **Co recenzowano:** `gates/G20a.yaml` (typ mixed: część CI i dowód z `stream-report.yml`),
  nowe cele `make` (`stream-*-test`, `brain-status-test`), job `gate-next` w `ci.yml`,
  `--require-pass` w `stream-report.yml` i `report.py`, testy workflow.
- **Dlaczego obowiązkowo:** zmiana kontroli bramek (`CLAUDE.md`, „Tryb ścieżki produktu”, pkt 5).
- **Kto:** osobny agent, tylko odczyt; uruchomił testy kontroli bramek (308), testy modułu
  stream i `make gate G=20a`; odtworzył błąd testu referencyjnego arkusza.
- **Wynik:** mechanizm dowodu bez obejścia (przebieg na gałęzi, zamaskowany kod wyjścia,
  stary obraz, przerwany kontener: wszystko kończy się porażką albo odrzuceniem przez
  `gate_guard`); 4 ważne i 8 drobnych uwag, poprawione z testami.

## Ustalenia i poprawki

| Nr  | Waga   | Ustalenie                                                                                                                                              | Poprawka                                                                                                                               |
| --- | ------ | ------------------------------------------------------------------------------------------------------------------------------------------------------ | -------------------------------------------------------------------------------------------------------------------------------------- |
| 1   | WAŻNE  | `test_ci_zmiany.py` wymagał starego `os` joba `gate-next` (job `test` czerwony, a z nim zabezpieczenie „bramka nie jest naraz w `gate` i `gate-next`”) | asercja `["ubuntu-latest"]` jak dla `gate`; nowa asercja: bramki z `gate-next` nie są w grupach `gate-macos`                           |
| 2   | WAŻNE  | Test referencyjny arkusza liczył we float i mylił się na granicy pasma (losowo czerwony)                                                               | referencja dokładna (`Fraction`), przykład z granicą, `derandomize=True, database=None` (także 250 przypadków DQ)                      |
| 3   | WAŻNE  | Próbkowanie likwidacji i historia 3–5 lat nie były w werdykcie (zielony przebieg przy 0 likwidacjach i pustej historii)                                | klucze `liquidations_on_both_exchanges` i `history_3y` (BTC i ETH spot na obu giełdach od ≥ 3 lat i do poprzedniego miesiąca)          |
| 4   | WAŻNE  | Zielony raport przy martwym WebSocket uzupełnionym z REST i przy stratach zapisu archiwum                                                              | `ws_coverage_99` (≥ 99% minut z WebSocket na serię) i `archive_no_drops` (liczniki strat zapisu = 0); decyzja M40                      |
| 5   | DROBNE | `passed()` nie sprawdzał zbioru kluczy                                                                                                                 | `VERDICT_KEYS`: brak klucza = niezaliczone; test                                                                                       |
| 6   | DROBNE | Minuty statystyk liczone jako wiersze (dwa procesy naraz zawyżają)                                                                                     | różne minuty; test                                                                                                                     |
| 7   | DROBNE | `--require-pass` bez wymuszenia 7 dni                                                                                                                  | inny `--days` odrzucany; test                                                                                                          |
| 8   | DROBNE | Obraz raportu nie jest powiązany z commitem dowodu                                                                                                     | przy zamknięciu: tag obrazu z logu w `docs/gates/G20a.md`, wdrożenie scalenia przed raportem (stary obraz bez flagi kończy się błędem) |
| 9   | DROBNE | Brak jawnej asercji „100% rekordów z `exchange_ts` i `received_at`”                                                                                    | test na kasecie: każdy rekord z czasem odbioru, z czasem giełdy poza świecami OKX (wyjątek M25)                                        |
| 10  | DROBNE | Skrócony opis kryteriów w `G20a.yaml`                                                                                                                  | pełniejszy opis i odwołanie do `testy.md` 3c                                                                                           |
| 11  | DROBNE | Długi status przepisywał całą tabelę 3c `testy.md`                                                                                                     | krótki status (`⏳`), szczegóły w roadmapie i stanie pracy                                                                             |
| 12  | DROBNE | PR zmieniający `Makefile`, `gates/` i joby bramek wymaga etykiety `macos`                                                                              | etykieta przed pushem                                                                                                                  |
