# Plan kroku M2 (E20b): laboratorium. Przygotowanie przed G20a

Stan (24.12.2026): **G20b zaliczona** (`docs/gates/G20b.md`), po G20a; niżej zapis z 21.12.2026: kod M2 powstaje (decyzja M51), opis zrobionego w decyzjach M46–M48 w roadmapie; zostaje przebieg `lab-report` na serwerze, raport, `G20b.yaml` z recenzentem i dowód. Poniżej plan z 18.12.2026 (tryb przygotowania). Krok M2 zaczyna się dopiero po zaliczeniu G20a
(ADR-0012, „każdy krok po bramce poprzedniego”); raport tygodnia G20a 24.12.2026 po 16:00 UTC
(decyzja M41). Do tego czasu powstaje tylko ten dokument: bez kodu kroku, bez PR z etykietą
`E20b` i bez pracy na stagingu (zasada tygodnia pomiaru, `docs/produkt/koordynacja.md`).
Tryb przygotowania przed bramką ma precedens: rozmowa 03 (`docs/produkt/stan/03.md`).

Źródła: karta M2 (`docs/dokumentacja/roadmapa.md`, „M2 / E20b”), bramka G20b
(`docs/dokumentacja/testy.md`, sekcja 3c), moduły 2 i 9 specyfikacji
(`docs/dokumentacja/mozg-ai.md`), decyzje M13, M15, M17, M18 i M38–M42.

## 1. Co ma powstać (karta i bramka)

1. **Zbiór cech minutowych point-in-time** (okna 5 min, 1 h, 4 h, 1 dzień; 150–300 cech;
   wersja = hash definicji jak `fs-1p`), liczony z `MarketView(known_at)` po `received_at`.
   Każda cecha ma znacznik **archiwalna** albo **tylko od M1** (decyzja M15).
2. **Backtester zdarzeniowy minutowy** w `backtest`: long i short, zlecenia limit i market,
   wypełnienie z arkusza, poślizg z głębokości, prowizje maker/taker giełdy, funding co 8 h,
   opóźnienie decyzji, luka przez stop po gorszej z cen, „świeca z obiema barierami = stop”,
   w oknach krachów poślizg ×10 (M13). Strategia dostaje **zdarzenia**, ten sam kod co na
   żywo; rozliczenia w `Decimal` (G20b: wynik co do 0,01 USDT).
3. **Rejestr prób**: każdy przebieg (parametry, okres, wynik, hash kodu i danych); przebieg
   bez wpisu = błąd; DSR i PBO.
4. **Dwie strategie bez ML** (wybicie z konsolidacji zgodne z trendem, powrót do średniej)
   i Monte Carlo (kolejność i bloki transakcji); raport na historii według lat z korektą za
   liczbę prób.

G20b (skrót): ≥ 20 scenariuszy policzonych ręcznie, Hypothesis z niezależnym przeliczeniem,
test odtworzenia (strategia na zapisanym strumieniu = backtest: te same zlecenia), cechy bez
zaglądania w przyszłość i zgodne z referencją do 1e-9, wykrywanie znikających zleceń
≥ 90% przy ≤ 5% fałszywych, DSR i PBO przeliczone niezależnie, raport strategii odniesienia.

## 2. Stan wyjściowy (przegląd kodu 18.12.2026)

| Obszar                         | Jest                                                                                                                                                                                                                                                                                                                                                      | Brakuje dla M2                                                                                                                                                                                                          |
| ------------------------------ | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `backtest` (E11)               | silnik na świecach **1 h**, tylko long, wykonanie na otwarciu, SL/TP z „oba = stop” i luką `min(open, stop)`, stałe koszty 0,10% + 0,05%, `DecisionContext` z kontrolą przyszłości (`LookAheadError`), 62 testy                                                                                                                                           | minuty, short, zlecenia limit, opóźnienie, funding, arkusz, `Decimal`, strategia na zdarzeniach                                                                                                                         |
| `features` (`fs-1p`)           | 19 cech 1 h z `candles_ref`, wersja = hash definicji, `MarketView(as_of, known_at)`                                                                                                                                                                                                                                                                       | źródło minutowe (`RefCandleSource` wymusza 1 h), cechy arkusza, przepływu, derywatów, jakości coina, znacznik archiwalna / tylko od M1                                                                                  |
| `stream` (M1)                  | Parquet: `candles_1m` (z `received_at_ms`), `trades_1m`, `book_1m` (głębokość ±0,5% i ±1%, spread, nierównowaga), `liquidations`, `derivatives_1m` (z czasem odbioru każdego pola), `tickers_1m`; historia REST 1 min spot, perp i kwartalne od 2020; `Event` (Kline, Trade, Book, Liquidation, Derivative) i `Pipeline` „jeden kod dla testów i na żywo” | `trades_1m` i `book_1m` **bez czasu odbioru**; WebSocket świec, transakcji i arkusza **tylko spot** (z kontraktów: funding, OI, mark, index, likwidacje); historia REST bez `received_at` (tylko `fetched_at_ms` pliku) |
| derywaty archiwalne            | w bazie: funding Bybit od początku świec, OKX ok. 120 dni; OI Bybit 30 dni wstecz, OKX od startu; premia Bybit 1 h; skrypty badawcze `ml/sygnaly/dane_s7.py` (data.binance.vision) poza pakietem                                                                                                                                                          | import do Parquet (funding, OI, premia, metryki 5 min Binance) z raportem luk                                                                                                                                           |
| DSR, PBO, Monte Carlo, rejestr | bootstrap stacjonarny i Holm w `ml/sygnaly` (skrypty), Monte Carlo ścieżek ceny w `signals`, purging i embargo w `ml/_impl/splits.py`, nieużywane tabele `backtests`, `backtest_results`                                                                                                                                                                  | wszystko w pakiecie, z testami                                                                                                                                                                                          |
| prowizje                       | stałe w kodzie (`barriers.py`, `carry.py`)                                                                                                                                                                                                                                                                                                                | tabela prowizji maker/taker per giełda i rynek ze źródłem                                                                                                                                                               |
| rozliczenia `Decimal`          | typy zdarzeń `stream` w `Decimal`; `bot_core` pusty                                                                                                                                                                                                                                                                                                       | wspólna księga pozycji i kosztów dla backtestu i (później) bota                                                                                                                                                         |

import-linter pozwala `backtest → stream.api` i `features → stream.api` (zakazane są tylko
`_impl`), więc M2 nie wymaga zmian kontraktów.

## 3. Projekty decyzji (do zapisania jako M43–M48 przy starcie M2)

Decyzje asystenta (zgoda ogólna właściciela 13.12.2026), chyba że zaznaczono inaczej.

- **M43: czas odbioru w `trades_1m` i `book_1m` (zrobione 20.12.2026 razem z przepływem
  arkusza, bez czekania na G20a, decyzja M51; opis: decyzja M43 w roadmapie).** M2 wymaga `known_at` po `received_at`, a obie tabele go nie mają. Dopisujemy
  `last_received_at_ms` (ostatnia transakcja minuty, ostatnia migawka arkusza) i podbijamy
  `VERSION` kompaktacji: przeliczą się wszystkie dni z archiwum surowym. Musi wejść przed
  pierwszym usunięciem retencji (ok. 17.01.2027, decyzja M42), inaczej dni sprzed tej daty
  zostaną „zamrożone” bez tej kolumny. Przeliczenie (ok. 15 min na dzień, `nice` 10) dopiero
  po 24.12, żeby nie obciążyć tygodnia pomiaru.
- **M44: point-in-time dla danych archiwalnych.** Historia REST nie ma czasu odbioru
  pojedynczej świecy. Reguła: świeca minuty `t` jest znana od `t + 60 s + 5 s` (zapas na
  opóźnienie publikacji, zmierzone p99 na żywo < 1 s); funding i OI z archiwum od chwili
  publikacji podanej przez giełdę plus 5 s. Test: dla tej samej chwili z danych na żywo
  (z prawdziwym `received_at`) i z archiwum cechy są równe do 1e-9 (jak w G20a „historia
  i dane na żywo dają te same cechy”).
- **M45: dane derywatów archiwalnych do Parquet.** Rozszerzenie `stream-history` (te same
  zasady co M32: przyrostowo, manifest, raport luk): funding OKX i Bybit od pierwszego
  dostępnego, OI i premia z giełd, a z data.binance.vision `fundingRate`,
  `premiumIndexKlines` i `metrics` 5 min (OI, long/short). Każde źródło z raportem: od kiedy,
  luki, pary w każdym roku. Cechy z tych danych mają znacznik „archiwalna” tylko tam, gdzie
  historia jest pełna; dostęp do hosta data.binance.vision z serwera sprawdzamy przed PR.
- **M46: model wypełnień i kosztów.**
  - Prowizje maker/taker per giełda i rynek (OKX, Bybit; spot i perp) w jednej tabeli
    konfiguracji ze źródłem i datą sprawdzenia (poziom VIP 0; wartości potwierdzamy na
    stronach giełd przy PR, nie z pamięci).
  - Dane z arkuszem (od M1, spot): zlecenie market zjada głębokość pasm ±0,5% i ±1%
    z `book_1m` (poślizg liniowy w paśmie, częściowe wypełnienie, gdy głębokość nie
    wystarcza); limit wypełnia się, gdy cena minuty przejdzie przez limit (dotknięcie nie
    wystarcza: kolejka), z prowizją maker.
  - Dane bez arkusza (historia sprzed M1 i perp): połowa spreadu z mediany `book_1m` danej
    pary (od M1) plus wpływ ceny proporcjonalny do pierwiastka z udziału w wolumenie minuty;
    raport mówi wprost, który model był użyty. W oknach krachów (M13) poślizg ×10.
  - Funding co 8 h z archiwum (M45) na pozycjach perp, znak według strony.
- **M47: strategia na zdarzeniach i księga w `Decimal`.** Interfejs `Strategy.on_event(event,
  ctx) → zlecenia` na typach `Event` ze `stream` (świece, transakcje minuty, arkusz minuty,
  derywaty, likwidacje); te same zdarzenia daje odtwarzacz backtestu i (w M4–M7) proces na
  żywo. Księga pozycji i kosztów w `Decimal` jako osobny moduł bez zależności od backtestu,
  do późniejszego użycia przez bota (E14). Nowe pliki; silnik 1 h z E11 zostaje bez zmian.
- **M48: gdzie liczy laboratorium i gdzie jest rejestr prób.** Dane są na serwerze (historia
  ok. 3 GB, Parquet), a ciężkie przebiegi na serwerze zabierają procesor zbieraniu na żywo.
  Rekomendacja: jednorazowy kontener `lab` na stagingu (jak `stream-report`), uruchamiany
  workflow z parametrem przebiegu, `cpus: 1.0` i `nice` 19 (najwyżej 25% serwera), wolumeny
  danych tylko do odczytu; rejestr prób jako dopisywany plik na osobnym wolumenie `labdata`
  (JSONL: parametry, okres, wynik, hash kodu, hash danych, czas) z kopią w artefakcie
  przebiegu. Bez bazy (M41). Alternatywa: runner GitHuba z kopią danych (minuty Actions
  mogą kosztować w prywatnym repo; wtedy pytanie do właściciela).

## 4. Podział na PR-y (po G20a)

0. **PR M43** (etykieta `E20a`, dane M1): czas odbioru w `trades_1m` i `book_1m`, `VERSION`
   2, przeliczenie dni; od razu po 24.12, przed ok. 17.01.2027.
1. **PR (a) cechy minutowe** (`E20b`): źródło minutowe dla `MarketView` z Parquet i historii
   (M44), definicje cech w grupach (trend i momentum, zmienność, arkusz i przepływ, derywaty,
   kontekst, jakość coina) ze znacznikiem M15, wykrywanie znikających zleceń (z migawek
   20 poziomów; dane syntetyczne do bramki), testy referencyjne do 1e-9 i test braku
   zaglądania w przyszłość. Import derywatów archiwalnych (M45) jako osobny PR przed (a), jeśli
   okaże się duży.
2. **PR (b) silnik minutowy** (`E20b`): księga `Decimal` (M47), model wypełnień i kosztów
   (M46), odtwarzacz zdarzeń, ≥ 20 scenariuszy policzonych ręcznie, Hypothesis z niezależnym
   przeliczeniem, test odtworzenia (zapisany strumień z kasety ze stagingu = backtest).
3. **PR (c) rejestr, DSR, PBO, Monte Carlo, strategie odniesienia** (`E20b`): rejestr (M48),
   PSR i DSR, PBO metodą CSCV, Monte Carlo kolejności i bloków, dwie strategie bez ML, raport
   na historii według lat; dowód bramki G20b.

Bramka G20b: `gates/G20b.yaml` i wpis w `gates/requirements.yaml` z niezależnym recenzentem
(kontrola bramek), jak przy G20a.

## 5. Ryzyka i otwarte sprawy

- **Short wymaga kontraktów:** WebSocket zbiera świece, transakcje i arkusz tylko ze spot.
  Do testów historycznych short wystarczy historia REST perp 1 min; do pracy na żywo (M4–M7)
  trzeba dodać świece 1 min perp z WebSocketu (więcej CPU i miejsca: po G20a, z pomiarem).
- **CPU serwera:** p95 18.12 wynosi 63,5% (cogodzinny przebieg workera ok. 3 min/h, profil
  w raporcie G20a). Laboratorium na serwerze tylko z limitem `cpus` i poza godzinami szczytu
  workera.
- **Arkusz tylko od M1:** model wypełnień z arkuszem działa na danych od 17.12.2026; na
  historii model zastępczy (M46). Wyniki na historii raportujemy z tym zastrzeżeniem.
- **Prowizje:** wartości VIP 0 potwierdzić u źródła przy PR (b), z datą.
- **Retencja (M42):** ostatni dzień na przeliczenie dni z obecnym archiwum surowym to ok.
  17.01.2027 (M43 przed tą datą).
