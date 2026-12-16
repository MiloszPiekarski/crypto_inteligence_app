# Niezależna recenzja kroku M1, część a2-0: zbieranie danych bez bazy (16.12.2026)

- **Co recenzowano:** commit 96f34c9 w PR #350: `services/platform/src/goatcash/stream/_impl/archive.py`
  (archiwum surowe), `_impl/runner.py` (proces `python -m goatcash.stream run`), CLI `run`,
  `services/platform/Dockerfile` (`/data/stream`), usługa `stream` w
  `infra/compose/staging/compose.yaml`, testy `test_stream_runner.py` i test statyczny usługi.
- **Dlaczego:** proces działa bez nadzoru całą dobę i jest jedynym źródłem danych, których nie
  da się pobrać wstecz (decyzja M30); recenzja z własnej inicjatywy asystenta (zgoda ogólna
  właściciela 13.12.2026), żeby nie tracić dni zbierania przez ciche awarie.
- **Kto:** osobny agent, tylko odczyt; tezę o uciętym członie gzip odtworzył skryptem.
- **Wynik:** 5 ważnych, 6 drobnych, bezpieczeństwo bez uwag istotnych. Wszystkie poprawione
  w tym samym PR, z testami (57 testów modułu, wcześniej 46).

## Ustalenia i poprawki

| Nr  | Waga   | Ustalenie                                                                                                          | Poprawka                                                                                                                                                                            |
| --- | ------ | ------------------------------------------------------------------------------------------------------------------ | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| 1   | WAŻNE  | Wyjątek w zadaniu połączenia albo zegara: proces żyje, healthcheck zielony, dane nie płyną; bufor rośnie do OOM    | `run` czeka na `stop` albo koniec dowolnego zadania; wtedy zapis buforów i kod wyjścia 1 (Docker uruchamia ponownie); 6 nieudanych zapisów z rzędu kończy proces; testy obu ścieżek |
| 2   | WAŻNE  | Ucięty człon gzip (awaria w trakcie zapisu) psuje odczyt całej reszty pliku po restarcie w tej samej godzinie      | plik na uruchomienie procesu (`<GG>.<start>.jsonl.gz`), `fsync` po zapisie, `iter_archive` zwraca wszystko przed uszkodzonym członem bez wyjątku; test                              |
| 3   | WAŻNE  | Nieudany zapis jednej ścieżki gubił bufory wszystkich                                                              | bufor ścieżki usuwany dopiero po udanym zapisie; `ArchiveWriteError` po próbie wszystkich; limit bufora 128 MB z licznikiem odrzuceń zamiast OOM; testy                             |
| 4   | WAŻNE  | Po zerwaniu połączenia zamrożony arkusz zapisywany co sekundę z bieżącym czasem odbioru (dane wyglądają na świeże) | `on_disconnect` w transporcie unieważnia arkusze giełdy od razu; test                                                                                                               |
| 5   | WAŻNE  | Healthcheck mówi tylko, że pętla żyje, nie że dane płyną                                                           | heartbeat odświeżany tylko, gdy każda giełda przysłała dane w ostatnich 90 s; test                                                                                                  |
| 6   | DROBNE | Ostatnie sekundy przed zatrzymaniem nie zapisywane; czekanie 40 s dłuższe niż czas Dockera na zatrzymanie (10 s)   | zapis buforów na końcu `run` po zakończeniu zadań, anulowanie połączeń po 2 s, `stop_grace_period: 30s`                                                                             |
| 7   | DROBNE | Kompresja na poziomie 9 blokuje pętlę zdarzeń (przesuwa `received_at`)                                             | poziom 6                                                                                                                                                                            |
| 8   | DROBNE | Potwierdzenia i błędy subskrypcji arkusza OKX wypadały z archiwum                                                  | jako arkusz traktowane tylko wiadomości z `action`; test                                                                                                                            |
| 9   | DROBNE | Stare prośby o ponowną subskrypcję wysyłane po nowym połączeniu (zbędna luka)                                      | `on_connect` czyści kolejkę wysyłki połączenia arkusza; test                                                                                                                        |
| 10  | DROBNE | `tmpfs` i liczba procesów bez limitu                                                                               | `/tmp:size=16m`, `pids_limit: 64`; test statyczny                                                                                                                                   |
| 11  | DROBNE | `run` łączył się ze wszystkimi giełdami bez względu na `Feed.exchanges`; flagi wstrzymania w CLI bez testu         | `feed.connections(feed.exchanges)`; test flag `GOATCASH_STREAM_PAUSED` i `GOATCASH_INGEST_PAUSED`                                                                                   |

## Świadomie bez zmian

- **Surowe zmiany arkusza nie są archiwizowane, tylko migawki co 1 s** (decyzja M30, rozmiar
  ok. 20 GB dziennie). Błąd w `LocalBook` nie da się więc naprawić wstecz w archiwum; ochroną
  są kasety z surowymi zmianami (`stream-record.yml`) i testy arkusza na nich w PR a2.
- **Wolumen nazwany i prawa zapisu:** Docker kopiuje właściciela punktu montowania z obrazu do
  nowego, pustego wolumenu (`chown` w Dockerfile); wolumen `streamdata` jest nowy.
