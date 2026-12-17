# Niezależna recenzja kroku M1: dzienne archiwum Parquet (decyzja M38, 17.12.2026)

- **Co recenzowano:** `services/platform/src/goatcash/stream/_impl/compact.py` (usługa
  `stream-compact`), `liquidation_sampling` w `_impl/report.py`, usługa w
  `infra/compose/staging/compose.yaml` i testy `tests/stream/test_stream_compact.py`.
- **Dlaczego:** tabele z tej usługi są wejściem cech M2 i dowodem wymogu G20a „historia i dane
  na żywo dają te same cechy”, więc błąd granicy dnia, zaglądanie w przyszłość albo cicha strata
  danych zepsułyby wszystkie kolejne kroki. Recenzja nie była obowiązkowa (bez sekretów i bez
  zmian kontroli bramek); asystent uruchomił ją sam.
- **Kto:** osobny agent, tylko odczyt; odtworzył błąd powtórzonego klucza skryptem, zmierzył CPU
  i pamięć oraz przeprowadził testy mutacyjne `compact.py`.
- **Wynik:** bez błędów krytycznych; 6 ważnych i 7 drobnych uwag. Wszystkie poprawione z testami
  (120 testów modułu stream). Mutacje, które wcześniej przechodziły (czas derywatów, ostatnia
  cena w minucie, flaga jakości, pierwsza minuta dnia, filtr likwidacji, średnie i głębokość
  arkusza, czas giełdy derywatów), teraz zabija co najmniej jeden test. Zabijają je też nowe
  mutacje: brak rozgrzewki, głowy, nagłówka uruchomienia i znacznika błędu dnia.

## Ustalenia i poprawki

| Nr  | Waga   | Ustalenie                                                                                                                     | Poprawka                                                                                                                                                                         |
| --- | ------ | ----------------------------------------------------------------------------------------------------------------------------- | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| 1   | WAŻNE  | Flaga `flagged` różna od procesu na żywo: kontrola świec zaczyna dzień bez historii (0:00–2:00 bez oceny, σ tylko od północy) | rozgrzewka: przed dniem D przez potok idą same świece dnia D−1; test: skok o 00:30 oznaczony tak jak w ciągłym potoku dwóch dni                                                  |
| 2   | WAŻNE  | Powtórzony klucz w `book_1m`: spóźniona próbka otwierała zamkniętą minutę (także na żywo)                                     | `BookMinuteSampler` z `_closed_until` i licznikiem spóźnionych (jak agregator transakcji); unikalność kluczy każdej tabeli sprawdzana przed zapisem i liczona w znaczniku        |
| 3   | WAŻNE  | Pary spoza bieżącego uniwersum znikały ze starych dni po zmianie listy par                                                    | proces `stream` zapisuje nagłówek uruchomienia `meta:run` z parami; pary dnia = uniwersum ∪ pary z nagłówków uruchomień dnia; lista w znaczniku                                  |
| 4   | WAŻNE  | Niepełny dzień (kolektor stał) i straty agregatów niewidoczne                                                                 | znacznik: pokrycie na giełdę (pierwszy i ostatni odbiór, minuty z danymi, uruchomienia, pliki), `complete`, straty (spóźnione i powtórzone transakcje, spóźnione próbki arkusza) |
| 5   | WAŻNE  | Jeden zły dzień blokował następne (pętla restartów)                                                                           | wyjątek dnia → `_failed/<dzień>.json` i następny dzień; błąd zapisu (`OSError`) przerywa przebieg; walidacja typów migawki derywatów, `book_metrics` w obsłudze błędów           |
| 6   | WAŻNE  | `book_1m` z kompaktacji to inna definicja niż minuty arkusza w potoku na żywo                                                 | jawna decyzja (M38): kanoniczne `book_1m` liczymy z migawek 20 poziomów co 1 s (średnie ważone czasem); tabele w bazie (PR a2) biorą je z tej samej ścieżki                      |
| 7   | DROBNE | Derywaty: brak czasu odbioru każdego pola, minuty siatki gubione (migawka co „≥ 60 s”)                                        | czas odbioru pola (`funding_rate`, `open_interest`, `mark_price`) i stanu; migawka na każdej granicy minuty zegara; test z jawnym `ts_ms` i `snapshot_ms`                        |
| 8   | DROBNE | Testy słabo pilnowały wartości (9 przeżywających mutacji)                                                                     | testy: wszystkie pola świec z flagą, głębokość i średnia spreadu z surowych migawek, granica dnia z kompaktacją D+1, ostatnia cena w minucie, czasy derywatów                    |
| 9   | DROBNE | Wiadomość odebrana przed północą z czasem giełdy w D ginęła                                                                   | głowa: ostatnie 2 min dnia D−1 przez cały potok; do tabel tylko minuty dnia D                                                                                                    |
| 10  | DROBNE | `read_table` czytał też dni bez znacznika (mieszanka przebiegów)                                                              | tylko dni z aktualnym znacznikiem                                                                                                                                                |
| 11  | DROBNE | Liczniki w znaczniku obejmowały minuty spoza dnia                                                                             | błędy parsowania i dziury arkusza tylko z wiadomości odebranych w dniu, zdarzenia jakości tylko z minut dnia                                                                     |
| 12  | DROBNE | Usługa mogła pisać do archiwum surowego                                                                                       | archiwum `:ro`, tabele na osobnym wolumenie `streamparquet` (`/data/parquet`); raport G20a montuje oba tylko do odczytu                                                          |
| 13  | DROBNE | Brak `fsync` przed `os.replace`; SIGTERM sprawdzany tylko między dniami                                                       | `fsync` plików tymczasowych; zatrzymanie sprawdzane co 20 000 wiadomości (dzień powtarzany od zera)                                                                              |
| 14  | DROBNE | `liquidation_sampling`: sekunda kalendarzowa zamiast okna wysyłki, powtórzenia po ponownym połączeniu, za mocny opis Bybit    | likwidacje bez powtórzeń (para, czas, cena, ilość), najmniejszy odstęp w parze; opis: Bybit „nie jest próbkowany co 1 s”, nie „nic nie ginie”                                    |

## Zmierzone przez recenzenta

- Koszt: 93–117 µs na wiadomość (głównie migawki arkusza), ok. 8–9 min na dzień na x86,
  szacunek 15–25 min na Oracle A1 z `nice` 10; szczytowa pamięć ok. 400–500 MB dla pełnego
  dnia (limit 1 GB).
- Świece zamknięte przychodzą 0,45–1,25 s po końcu minuty (OKX i Bybit), więc ogon 2 min
  wystarcza.
