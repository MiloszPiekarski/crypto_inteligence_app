# Niezależna recenzja planu Mózgu AI (krok M0, 16.12.2026)

- **Co recenzowano:** plan w PR #347 (gałąź `claude/tender-ptolemy-9g3dfb`): specyfikacja
  `docs/dokumentacja/mozg-ai.md`, ADR-0012, sekcja „Ścieżka Mózgu AI” i karty E20, E21
  w roadmapie, `testy.md` sekcja 3c, wymagania F-48–F-53, `fundamenty.md` 0.6.
- **Kto:** osobny agent (tylko odczyt), bez wglądu w rozumowanie autora planu; dostał
  stan kodu, lekcje E19 i decyzję właściciela W1.
- **Dlaczego:** właściciel 16.12.2026: „zrób tak, żeby było jak najlepiej, ma być OGIEŃ”.
  Plan ustala bramki i progi na kilka miesięcy pracy, więc błąd w kryterium kosztuje
  więcej niż recenzja.
- **Wynik:** 4 blokery, 12 ważnych, 4 drobne. Wszystkie poprawione w tym samym PR;
  arytmetyka recenzenta sprawdzona niezależnie (niżej).

## Sprawdzenie arytmetyki recenzenta

| Twierdzenie                                                                   | Przeliczenie                                                            | Wynik      |
| ----------------------------------------------------------------------------- | ----------------------------------------------------------------------- | ---------- |
| PSR ≥ 95% z dziennych zmian po 8 tygodniach wymaga rocznego Sharpe ≈ 4,2      | 1,645 / √55 · √365 = 4,24; po 4 tygodniach 1,645 / √27 · √365 = 6,05    | potwierdz. |
| Poprawny przedział 80% wypada poza 77–83% przy n = 300 w ok. 19%              | 2 · (1 − Φ(0,03 / √(0,16/300))) = 0,194; n = 100: 0,453; n = 700: 0,047 | potwierdz. |
| „0 kart w ≥ 99% z 200 przebiegów” przechodzi przy 2% fałszywych alarmów w 23% | P(X ≤ 2), X ~ Bin(200; 0,02) = 0,235                                    | potwierdz. |
| 0 z 300 przebiegów daje górną granicę ≤ 1% przy 95%                           | reguła trzech: 3 / 300 = 0,01                                           | potwierdz. |

## Ustalenia i poprawki

| Nr  | Waga   | Ustalenie (skrót)                                                                                                                                                                     | Poprawka                                                                                                  |
| --- | ------ | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | --------------------------------------------------------------------------------------------------------- |
| 1   | BLOKER | Zamrożone 6 miesięcy zjada wszystkie własne dane z WebSocketu; squeeze bez historii                                                                                                   | M15: M3 tylko na cechach archiwalnych; cechy „tylko od M1” jako pretendent w M6                           |
| 2   | BLOKER | „95% pewności przewagi” zawyżone (wybór progu na tych samych danych, wiele podzbiorów); P(EV>0) nic nie mówi                                                                          | M17 (trzy rozłączne okna), korekta Holma, W1 pkt 2 w ADR-0012: poziom ufności i dolna granica w R         |
| 3   | BLOKER | Brak definicji „podobnych sygnałów”, kandydaci co minutę się nakładają                                                                                                                | M18: epizody, „podobne” = rodzina × reżim × kwintyl, n efektywne                                          |
| 4   | BLOKER | PSR ≥ 95% w paper niezaliczalne, 100 transakcji w 4–8 tyg. sprzeczne z arytmetyką specyfikacji                                                                                        | M24: PSR na wynikach w R, Sharpe roczny informacyjnie, do 100 transakcji / 12 tygodni                     |
| 5   | WAŻNE  | Ścisła kolejność blokuje strażnika, dziennik i panel przy braku przewagi                                                                                                              | M16: G20c techniczna + ekonomiczna (jawne odstępstwo, właściciel może cofnąć)                             |
| 6   | WAŻNE  | Karta mózgu zastąpi E19 i może wyłączyć działające sygnały                                                                                                                            | ADR-0012 pkt 7: tylko dla rodzin po części ekonomicznej G20c                                              |
| 7   | WAŻNE  | ≥ 300 transakcji na 6 miesiącach niewykonalne                                                                                                                                         | ≥ 300 zdeduplikowanych na walk-forward, ≥ 100 na zamrożonym; carry i zdarzenia wprost w Obserwacji        |
| 8   | WAŻNE  | Pokrycie 77–83% migocze                                                                                                                                                               | `testy.md` 3c zasada 7: n ≥ 700 albo przedział dwumianowy 99%; pokrycie warunkowe                         |
| 9   | WAŻNE  | Test szumu ma małą moc i szum iid                                                                                                                                                     | M19: przetasowane etykiety i GARCH-t, 0 na ≥ 300, przewaga +0,3R na n = 500                               |
| 10  | WAŻNE  | `received_at` archiwów, dziury z REST, „bit w bit” sprzeczne z F-08, historia z innej giełdy                                                                                          | zasada 3: syntetyczny `received_at`, widok na chwilę t, tolerancja 1e-9, porównanie na tej samej giełdzie |
| 11  | WAŻNE  | Okna conformal i ACI nieopisane                                                                                                                                                       | zasada 4 i M17: ACI tylko na rozliczonych, EnbPI z embargiem                                              |
| 12  | WAŻNE  | Test krachów pusty bez kart, poślizg nierealny, brak par w 2020–2021                                                                                                                  | G21a: wymuszone karty, poślizg ×10, luka po gorszej cenie, lista par na datę                              |
| 13  | WAŻNE  | „Żaden ciąg nie łamie limitów” fałszywe przy lukach                                                                                                                                   | M21 i zasada 13: niezmienniki przed transakcją; strata zrealizowana raportowa                             |
| 14  | WAŻNE  | Rozmiar arkusza zaniżony; brak kanału 20 poziomów; CPU                                                                                                                                | M22 (retencja), ADR-0012 pkt 6 (3 GB/dzień), lokalny arkusz z kanału pełnego, CPU w G20a                  |
| 15  | WAŻNE  | Mapowanie M7 na E14 niespójne                                                                                                                                                         | M20 i notatka w karcie E14                                                                                |
| 16  | WAŻNE  | Pominięte: spoofing i jakość coina, grupy skorelowane, fabryka strategii, przycisk „zmniejsz ryzyko”, Brier i log loss, newsy od pierwszego dnia, dane depeg i „problemu giełdy”, 2FA | M1 pkt 1 i 4a, M2 pkt 1, M4 pkt 1, M5 pkt 3, M6 pkt 2, M7, tabela progów (kalibracja)                     |
| 17  | DROBNE | Zgodność jako „ten sam znak” za słaba                                                                                                                                                 | M23: liczba modeli z wynikiem po kosztach > 0 i rozrzut                                                   |
| 18  | DROBNE | Kwantyle: średnia obciążona, krzyżowanie                                                                                                                                              | M23: osobny model średniej, naprawa krzyżowania                                                           |
| 19  | DROBNE | CUSUM bez wymogu fałszywych alarmów; HMM bez dopasowania etykiet                                                                                                                      | G21c: ARL₀ ≥ 500, spadek +0,2R → −0,2R; G21a: metoda węgierska, separacja ≥ 2σ                            |
| 20  | DROBNE | Douczanie miesza wersje w paper; bloki 3 miesięcy dają za mało bloków                                                                                                                 | M24 (mistrz zamrożony), zasada 12 (bootstrap stacjonarny, ≥ 20 bloków)                                    |

## Czego recenzja nie sprawdzała

Nazw kanałów WebSocket i limitów giełd w ich dokumentacji (recenzent wskazał, że OKX nie
ma publicznego kanału z 20 poziomami, a Bybit ma 1, 50, 200 i 500): do sprawdzenia przed
PR (a) kroku M1, zapisane w karcie E20, M1 pkt 1.
