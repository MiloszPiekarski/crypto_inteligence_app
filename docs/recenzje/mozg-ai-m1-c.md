# Niezależna recenzja kroku M1, część c: raport 7 dni dla G20a (17.12.2026)

- **Co recenzowano:** `services/platform/src/goatcash/stream/_impl/report.py` (raport z wolumenu
  `streamdata`), `_impl/sysmeter.py` (CPU procesu i serwera, pamięć), zapis statystyk minutowych
  do archiwum (`runner.py`), polecenie `python -m goatcash.stream report`,
  `.github/workflows/stream-report.yml` i testy.
- **Dlaczego obowiązkowo:** workflow używa klucza SSH wdrożeń (obsługa sekretów, `CLAUDE.md`,
  „Tryb ścieżki produktu”, pkt 5), a raport jest dowodem bramki G20a.
- **Kto:** osobny agent, tylko odczyt; zużycie pamięci zmierzył `tracemalloc`.
- **Wynik:** workflow bez blokerów; raport z 2 blokerami (fałszywe zaliczenie) i 6 ważnymi
  uwagami. Wszystkie poprawione z testami (84 testy modułu).

## Ustalenia i poprawki

| Nr  | Waga   | Ustalenie                                                                                                                   | Poprawka                                                                                                                                                                |
| --- | ------ | --------------------------------------------------------------------------------------------------------------------------- | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| 1   | BLOKER | Seria bez historii REST (stablecoiny) albo z zatrzymaną historią: dziury na zawsze „czekają na REST”, werdykt zielony       | „czeka” tylko, gdy historia żyje (pobranie nie starsze niż 7 h) i REST nie mógł jeszcze mieć tej minuty; brak historii = nieuzupełnione; stablecoiny w `stream-history` |
| 2   | BLOKER | Okno dziur od pierwszej do ostatniej świecy serii: para urwana w połowie tygodnia albo bez żadnej świecy bez dziur          | oczekiwane serie z konfiguracji (pary i stablecoiny × giełdy), okno całego raportu; brak serii = same dziury                                                            |
| 3   | WAŻNE  | „WebSocket = REST” zaliczone bez porównania (0 wspólnych minut)                                                             | wymagane porównanie ≥ 90% minut, które REST już miał, i 0 niezgodności                                                                                                  |
| 4   | WAŻNE  | Prognoza 12 miesięcy bez miejsca już zajętego na wolumenie (archiwum, Postgres, obrazy)                                     | (zajęte + przyrost dzienny × 365) / pojemność                                                                                                                           |
| 5   | WAŻNE  | Uszkodzony człon gzip w środku pliku i zły wiersz ukryte albo przerywające raport                                           | `iter_archive` ze statusem (uszkodzony człon, złe wiersze), werdykt „archiwum czytelne”; plik bieżącej godziny wyłączony                                                |
| 6   | WAŻNE  | Opóźnienie p99 z próbki pomija arkusz (nie jest archiwizowany dosłownie) i świece OKX (bez czasu giełdy)                    | p99 = większa z próbki i z p99 minutowych całego potoku ze statystyk                                                                                                    |
| 7   | DROBNE | Przyrost dzienny liczony także z dni z przerwą w pracy                                                                      | tylko dni z ≥ 95% minut statystyk                                                                                                                                       |
| 8   | WAŻNE  | Ryzyko przekroczenia 768 MB: świece w `Decimal` (ok. 295 MB), cała historia od 2020 r. na serię, cały plik godziny w liście | świece jako `float` (pomiar 118 MB dla 44 serii × 7 dni), tylko miesiące okna z historii (`scan_parquet` z filtrem), odczyt człon po członie                            |
| 9   | DROBNE | Przerwany job może zostawić kontener na serwerze                                                                            | stała nazwa kontenera, `timeout 8400` w kontenerze, `--pids-limit 64`, `--pull never`                                                                                   |
| 10  | DROBNE | Test workflow nie łapie dodatkowego montażu z zapisem                                                                       | jeden `-v` i brak `--mount` w teście                                                                                                                                    |
