# Stan pracy (aktualizowany po każdym kroku)

Ten plik pozwala wznowić pracę w nowej rozmowie z asystentem AI bez utraty kontekstu:
na początku rozmowy wystarczy poprosić o przeczytanie `CLAUDE.md` i tego pliku.

**Ostatnia aktualizacja:** 2026-12-29

## Mózg AI: M1 i M2 zaliczone (24.12.2026, G20a i G20b)

Prowadzi rozmowa z gałęzią `claude/tender-ptolemy-9g3dfb`.

- **G20a ✅** (`docs/gates/G20a.passed.json`): CI na `main` 51625586564 (`a5110c1d`, #508, zielony
  job G20a) i `stream-report` 51636111806 z tygodnia do 24.12 17:38 UTC. Wszystkie 12 kryteriów
  spełnione. Najmniejszy zapas ma CPU serwera p95: 66,2% przy progu 70%. Raport:
  `docs/gates/G20a.md`.
- **G20b ✅** (`docs/gates/G20b.passed.json`): dowód zebrany 22.12 (CI 51133479919, `lab-report`
  51150403105), zapisany po G20a, bo test pilnuje kolejności `recorded_at`.
- **Koniec wyjątku M51:** `E20b` i `E20c` wróciły w obu mapach `gates/requirements.yaml` do pełnych
  [G20a] i [G20b]. `G20a` i `G20b` przeszły w `ci.yml` z `gate-next` do macierzy `gate`. Zmianę
  sprawdził niezależny recenzent: `docs/recenzje/G20a-zamkniecie-mapy.md`. `E21a` zostaje
  przy [G19a] (ADR-0014).
- **#516 scalony 19:44 (`f8791f7e`).** `brain-study` 51670883191 na nim
  (`docs/mozg-ai/brain-study-2026-12-24.md`): kontekst reżimu fc-1 (M64) nie dał przewagi.
  0 z 44 podzbiorów przeszło Holma, najlepsze p = 0,079 (różnica breakout OKX 1 h). Na minutach
  filtr ML z kontekstem jest gorszy niż bez niego. Jedyna stała wskazówka to breakout 1 h
  z ML (+0,08 do +0,15 R w obu przebiegach), za słaba na α = 0,005.
- **Kolektor stream (26.12):** #543 naprawił niestabilny test procesu. Przyczyna: archiwum robiło
  `gzip` i `fsync` w pętli zdarzeń. W kolejnym PR zapis przeszedł do wątku (`flush_async`),
  a statystyki minutowe i raport tygodnia pokazują spóźnienie taktu pętli i najdłuższy zapis.
  Porównanie z tygodniem G20a (maks. opóźnienie odbioru 33,8 s) da kolejny `stream-report`.
- **Dalej:** mikrostruktura M43 (archiwum dopiero od 17.12, za krótkie na walk-forward), progi
  bez zmian. Zamrożonego okresu (G20c) nie zużywamy bez kandydata z walk-forward.

## Biurko AI: moc ze zdjęć właściciela (23.12.2026, ADR-0014)

Prośba właściciela: Mózg AI ma działać jak systemy na 12 zdjęciach, a wszystko najpierw ma być
w dokumentacji, z planem i bieżącym postępem. **Plan i postęp: `docs/mozg-ai/biurko-ai.md`**
(mapa funkcji ze zdjęć na kod, kroki BA0–BA9). Specyfikacja przekazana drugi raz jest ta sama co
w `docs/dokumentacja/mozg-ai.md`. Prowadzi rozmowa z gałęzią `claude/tender-cori-nzfjpo`;
M63 i badania rodzin prowadzi dalej rozmowa `claude/tender-ptolemy-9g3dfb`.

- **Znalezione:** M4 (strażnik ryzyka) stoi w pętli: `E21a` → G20c → próba na zamrożonym
  okresie → M56 wymaga kandydata z przewagą, którego nie ma.
- **Zgoda właściciela 23.12.2026 („Zaczynaj oba”):** D1 (M4 bez czekania na G20c, `E21a`
  przejściowo [G19a]) i D2 (biurko papierowe w trybie cienia po M4), ADR-0014. Karty A i B
  nadal tylko po części ekonomicznej G20c (`decide_class`, lista `PROVEN_FAMILIES` pusta). BA1 (strażnik ryzyka i limity,
  `goatcash.bot_core`, `make brain-guard-test`) gotowy po dwóch rundach recenzji, jeszcze
  niepodłączony. **BA2 w toku:** gotowe silnik decyzji, detektor 5 stanów rynku,
  dziennik w bazie z odtwarzaniem (migracja 0031) oraz pobieranie danych i pętla co minutę.
  **Wdrożenie BA2 (ADR-0014 BA-17) scalone 26.12.2026 (PR #535), mózg działa na stagingu od 28.12.2026 01:13 UTC (PR #553):** konto `goatcash_brain`, usługa `brain`,
  `brain-up.sh`, runbook `mozg-ai-staging.md`; recenzja zrobiona. **Trzeci pomiar detektora
  (26.12.2026, przebieg 51945354287) spełnił wszystkie warunki podłączenia** (jawne reguły BA-19,
  `docs/mozg-ai/regime-2026-12-24.md`). Obciążenie po dobie (29.12.2026): p95 CPU 64,85%,
  jak przed startem (63–67%, próg 70%), mózg zostaje. Został `terraform apply` alarmu (właściciel).
- **Zgoda właściciela 24.12.2026 („rob tak zeby porzadnie bylo”), D3 w ADR-0014:** zespół
  agentów (BA6) i ekran biurka (BA8) powstają teraz (`E21b` przejściowo [G19a]), na atrapie
  modelu językowego, bez kosztów i tylko na wirtualnych pieniądzach. Projekt i podział na PR-y:
  `docs/mozg-ai/zespol-i-ekran.md`.
  **Na `main` i na stagingu od 27.12.2026 (PR #549):** piętnastu agentów i sceptyk, ekran biurka z zatrzymaniem, wstrzymanie
  coina po newsie (model tylko na atrapie, budżet 0 USD). Po dwóch rundach recenzji. Prawdziwy
  model czeka na udział newsów w budżecie W3 (5 USD miesięcznie na cały projekt) i „tak” właściciela z podanym
  kosztem. **Usługa analityka newsów (30.12.2026, ADR-0014 BA-23):** na `main` i na stagingu (PR #586), z budżetem 0 USD, więc nie rusza.
  Policzone: 104 newsy o naszych coinach w tygodniu, ok. 0,56 USD miesięcznie (najwyżej 2,47). **Płatna próba**
  (`news-eval`, ADR-0014 BA-26, ok. 0,22 USD, limit 0,50) gotowa po recenzji; najwcześniej 1.01.2027 (grudniowy
  budżet prób zużył `llm-eval`) i po „tak” właściciela z kwotą. Kolejność w styczniu do ustalenia z rozmową 05.
  **Część 4 ekranu na stagingu od 28.12.2026 ok. 18:00 UTC (PR #562):** stan systemu, pogoda rynkowa i dziennik decyzji z liczeniem
  od nowa; po trzech rundach recenzji, uwagi obsłużone (`docs/recenzje/mozg-ai-ba8-dziennik.md`).
  **Część 5, raport tygodnia (29.12.2026):** na `main` i na stagingu (PR #576); odczyt workflow `brain-switch`
  (akcja `raport`). Pierwsze liczby w `biurko-ai.md`: 39 wirtualnych transakcji, −286,88 USD z 10 000.
  **Zgodność z badaniem (BA4, 30.12.2026, ADR-0014 BA-24):** pierwszy sprawdzian na serwerze (przebieg 52848038826):
  **zgodne**, 56 z 56 transakcji, okazje wspólne 99,97%. Wynik mózgu nadal na minusie (−327,82 USD z 48 transakcji).
  **Katalog zdarzeń (M5, 30.12.2026, ADR-0014 BA-25):** pierwszy raport (przebieg 52849728756): 205 newsów
  z 14 dób, po artykule w prasie nie widać przewidywalnego ruchu względem BTC (1 h: −0,02%, 24 h: +0,13%).
  **Bramka G21a (29.12.2026):** `gates/G21a.yaml` w `gate-next`, na `main` od 30.12.2026 (PR #581), ADR-0014 BA-22. Do zaliczenia: `brain-regime`
  i `brain-crash` na serwerze po wdrożeniu (ciężkie, okno od rozmowy 01 albo zgoda właściciela), raport
  `docs/gates/G21a.md` i wcześniej G20c.
  **Krachy (BA3, 02.01.2027, przebieg 53304319531, zgoda właściciela „Uruchom oba testy”):** zero złamanych limitów
  w pięciu prawdziwych krachach, u strażnika i w całym mózgu (`docs/mozg-ai/krachy-2027-01-02.md`). Do G21a zostają
  `brain-regime` na obecnym kodzie, raport i G20c.
  **Wyjście na raty (BA4, 02.01.2027, przebieg 53310686904):** nie jest lepsze w żadnej z ośmiu strategii, zostaje
  jeden cel (`docs/mozg-ai/brain-plans-2027-01-02.md`). Otwarte: czy strategie, które na historii tracą na obu
  giełdach, mają dalej zajmować miejsca biurka (decyzja właściciela).
- Na `main`: BA1 (PR #505); BA2, BA3, część 1 BA4, BA5 i rdzeń BA7 (PR #509); wdrożenie BA2, krachy
  całego mózgu i wyjście na raty (PR #535).
- **Wyjście na raty (BA4, ADR-0014 BA-18)** w tym samym PR co wdrożenie BA2: po recenzji, na żywo
  wyłączone. Porównanie `brain-plans` z 02.01.2027 nie dało podstaw do włączenia.
- **BA3 i BA4 (część 1, po szóstej recenzji: można scalić, bez wdrożenia):** biurko papierowe z wynikiem jak w laboratorium, wynik
  przy kosztach ×2, polecenie `crash`. Krachy na prawdziwej historii i wybór planu wyjścia: wyżej (02.01.2027).
- **Wdrożenie mózgu:** `compose_staging_test.sh` przeszedł 25.12.2026 w całości na lokalnym Dockerze
  (start, powrót, aktualizacja, odtworzenie z kopii), drugi raz z blokadą startu bez zaliczonego
  pomiaru. Serwer (arm64) i prawdziwa giełda: jeszcze nie.
- **BA5 (krytyk):** pierwszy przebieg na prawdziwej historii 25.12.2026: 12 prób, żadna zmiana reguły
  nie przeszła (`docs/mozg-ai/brain-critic-2026-12-25.md`). Powrót do średniej i ściśnięcie nie mają już
  prób na tej historii. Przed następnym przebiegiem zmierzyć pokrycie cech na prawdziwych danych.
- **BA7 gotowy w kodzie, po recenzji, w PR:** strategia z Laboratorium albo generatora trafia
  jednym przyciskiem na konto papierowe (`backtest/_impl/paper.py`, `http_api/paper.py`, ADR-0014
  BA-16, `make brain-idea-test`). Zostały: scalenie i staging.

## Audyt 21.12.2026: PR-y #438 (S27d), #446 (S27e), #453 (S26b), #456 (S27f)

Niezależny audyt (dwa osobne agenty; `docs/recenzje/sygnaly-e19-recenzja-s26b.md`
i `…-s27d-s27e-s27f.md`), wszystkie ustalenia krytyczne i ważne poprawione w tych samych PR-ach:

- **#453 (dziennik kwartalny):** świeca wyjścia (kończąca się w chwili wygaśnięcia) nie
  trafiała do `futures_basis`, więc każdy wpis dostałby `void`. Teraz ingest pamięta kontrakty
  i ponawia ją do 48 h, rozliczenie liczy wyzwalacz bazy z `futures_basis` (`void` dopiero po
  48 h bez cen), Deribit wzorem S24. Scalony 22.12.2026 z migracją **0027** (0026 mają
  alerty E13, #445).
- **#438 (panel 24 h):** zmierzony o każdej godzinie (24 pliki `ryzyko.py … <godzina>`),
  kwantyle z w (godzina, koszyk), mapy spadku i wzrostu w koszyku, liczba szansy tylko
  3–12,5% (każda komórka w ±3 pkt, największy błąd 1,6 pkt), granice w koszyku, dni FOMC/CPI
  bez zakresu.
- **#446 (stany rynku):** `reliable` z obu pomiarów (walk-forward i etykiety produkcji; rynek
  boczny i kryzys bez szans dotknięcia), brak świeżego stanu = bez szans, bez pasma 50%
  w stanie niepotwierdzonym.
- **#456 (model wahań):** dopasowanie czeka na pełny dzień (powtarzalne po restarcie), próg
  30 000 wierszy, wersja pokazanej decyzji w API.

S27d, S27e i S27f wchodzą razem w #438 (22.12.2026, decyzja asystenta, zgoda ogólna
właściciela 13.12.2026: jeden przebieg CI zamiast trzech); #446 i #456 zamykamy po jego
scaleniu. Scala właściciel (squash, auto).

## Kroki S14–S18 (16.12.2026, decyzje S32–S36): dziennik na żywo, badanie AI, tryb cienia

Prośby właściciela: „dalej, rób S14”, „„kup / sprzedaj” … ma być wysoka pewność”, „zrób
research … jak to zrobić, żeby AI śmigało profesjonalnie, następnie wszystko zaimplementuj”.

- **S14 (decyzja S32):** dziennik prognoz na żywo. Każda prognoza z pewnością (pasma,
  granice dotknięcia), która przeszła test, jest zapisywana przed faktem co 6 h, rozliczana na
  świecach, a strażnik (CUSUM z przyrostami SPRT, obserwacja = dzień) ukrywa ją, gdy na żywo
  traci obiecaną pewność; strona pokazuje przy prognozie „na żywo w ostatnich 90 dniach
  trafiło X z N”. Migracja 0015, uprawnienia kont worker i api. Niezależna recenzja
  (`docs/recenzje/sygnaly-e19-recenzja-s14.md`): B1–B2, W1–W6 poprawione. Po wdrożeniu:
  w logach workera „prognozy: … zapisane N” o 00, 06, 12 i 18 UTC, po dobie rozliczenia,
  `live_cases` w `GET /v1/assets/{id}/future`.
- **S15 (decyzja S33):** badanie literatury 2024–2026 (`docs/praca/badanie-kierunek-ai.md`) i
  eksperyment na nowych darmowych źródłach (on-chain Coin Metrics, stablecoiny, strach
  i chciwość, premia Coinbase, 20 par od 2019 r.; LightGBM, Chronos-2): brak sygnału kierunku
  spełniającego warunek (`docs/praca/raport-sygnaly-s15.md`). Modele bazowe i agenci LLM nie
  biją prostych baz w niezależnych testach; TabPFN 2.5+ wymaga konta i licencji (decyzja
  właściciela).
- **S16 (decyzja S34):** preregistracja dwóch hipotez kierunkowych przed testem
  (`docs/praca/preregistracja-s16.md`, commit 5573e40) i dziennik cienia H1 (ranking
  momentum): worker co poniedziałek o 00:00 UTC zapisuje 4 pary long i 4 short (wynik z 21
  dni), po 168 h rozlicza na świecach, test SPRT z preregistracji; API
  `GET /v1/signals/shadow`, panel „Tryb cienia” na `/sygnaly` (tylko rozliczone decyzje, bez
  sygnałów i bez procentów). Migracja 0016 (`shadow_ledger`: zapis w godzinie decyzji,
  wyzwalacz sprawdza nogi i wynik), uprawnienia worker (zapis, rozliczenie) i api (odczyt).
  Niezależna recenzja `docs/recenzje/sygnaly-e19-recenzja-s16.md`: bez B, W1–W5 i D1–D6
  poprawione; erratum przed pierwszą decyzją: koszt 0,30% na każdą stronę portfela (wariant
  surowszy), reguły brakujących danych, spóźnionych świec i remisów zapisane jawnie. Test
  potrwa zwykle 2–3 lata (jedna obserwacja na tydzień). Po wdrożeniu: 21.12.2026 w logu
  workera „tryb cienia: … decyzja zapisana”, 28.12.2026 pierwsze rozliczenie. H2 czeka na
  ingest nowych źródeł (S17).

- **S17 (decyzja S35):** nowe darmowe źródła dla H2 w cyklu ingest: świece 1 h Binance
  z wolumenem agresorów kupna (20 par od 2019 r.), Coinbase BTC-USD i ETH-USD, on-chain
  Coin Metrics Community (BTC, ETH), podaż stablecoinów DefiLlama, strach i chciwość.
  Migracja 0017 (`ext_klines`, `ext_daily` punktowo w czasie: pierwsza wartość i chwila jej
  zobaczenia niezmienne, poprawki osobno z chwilą z bazy), uprawnienia konta ingest. Po
  wdrożeniu: log ingest „nowe źródła: świece …, dzienne …” i kilka godzin uzupełniania
  historii; dostęp serwera do pięciu źródeł do sprawdzenia w logu. Dalej S18: H2 w trybie
  cienia (model w workerze, decyzja 06:00 UTC).

- **S18 (decyzja S36):** H2 w trybie cienia. Worker co miesiąc trenuje model (LightGBM
  z kalibracją izotoniczną, cechy tym samym przepisem co S15: 1 855 964 porównane wartości,
  0 różnic) na danych z bazy i zapisuje go raz (`shadow_models`, migracja 0018), a codziennie
  o 06:00 UTC zapisuje short par z pewnością ≥ 0,55 (wejście 07:00, wyjście po 24 h, wynik
  dnia −średni zwrot − 0,30%). Dane dzienne do decyzji tylko zobaczone przed 06:00. Erratum
  2 preregistracji (wersja H2 `cien-2026-12-16c`) przed pierwszą decyzją. Przebieg kontrolny
  na danych S15 (informacja): test 2025–2026 56,5% dni trafionych (46 dni), wybór 2023–2024
  30,4% (23 dni); rozstrzygnie dziennik na żywo. Uprawnienia worker: odczyt `ext_*`, zapis
  modelu raz. Panel „Tryb cienia” pokazuje H2. Po wdrożeniu: log workera „tryb cienia H2:
  … model N” po uzupełnieniu historii (S17), potem „decyzja zapisana (K par)” w dni z sygnałem.

- **S19 (decyzja S37):** fabryka kandydatów kierunku na danych, które mamy. Preregistracja
  przed kodem i wynikiem (`docs/praca/preregistracja-s19.md`): 13 rodzin z przyczyną
  ekonomiczną, 226 konfiguracji i portfel P; wybór 2019–2023, test 2024–2026 z korektą
  Holma, W1 i dodatnim wynikiem w każdym roku. Wynik (`docs/praca/raport-sygnaly-s19.md`):
  0 z 13 kandydatów przechodzi. W wyborze t > 2 mają 2 z 220 konfiguracji, czyli tyle, ile
  daje przypadek. Najbliżej F11: nagły wzrost podaży stablecoinów → long BTC i ETH na 7 dni;
  w teście 38 razy, 57,9%, +1,82%, każdy rok > 0, ale Holm 0,68. Rekomendacja S20: F11 do
  trybu cienia jako H3 (nowa preregistracja), rodziny minutowe na danych M1 (E21). Gałąź
  `claude/E19-S19-fabryka` (na S18).

- **S20 (decyzja S38):** H3 w trybie cienia. Najbliższy kandydat S19 (F11: nagły wzrost podaży
  stablecoinów → long BTC i ETH na 7 dni) zapisany przed kodem (`docs/praca/preregistracja-s20.md`,
  `cien.json`, wersja `cien-2026-12-17a`, rodzina 3). Worker codziennie o 00:00 UTC liczy
  wzrost z 30 dni do dnia D − 2 z wartości zobaczonych przed decyzją i 80. percentyl z roku;
  od progu long BTC i ETH (wejście 01:00, 168 h, koszt 0,30%, bez nakładania), rozliczenie na
  świecach Binance. Migracja 0019 (kontrole H3 w `shadow_ledger`), API i panel (kolumna Long).
  Test zgodności: worker prowadzony dzień po dniu daje te same decyzje i wyniki co reguła F11
  z fabryki S19. Stan reguły 17.12.2026 (dane DefiLlama do 16.12): wzrost −1,9% przy progu
  +1,3%, więc pierwsza decyzja dopiero po powrocie napływu. Po wdrożeniu: log workera „tryb
  cienia H3: … reguła: wzrost …, próg …”. Niezależna recenzja
  (`docs/recenzje/sygnaly-e19-recenzja-s20.md`): B1 poprawione erratą 3 (α całej rodziny
  0,05 / 3 ≈ 0,0167 dla H1, H2 i H3, granice ≈ 4,043 / −2,979, przed pierwszą decyzją którejkolwiek
  hipotezy), W1 i D1–D4 poprawione. Gałąź `claude/E19-S20-h3-stablecoiny` (na S19).

- **S21 (decyzje S39, S40):** premia za zmienność w opcjach Deribit (sprzedaż put). Wersja 1
  (miesięczne put z łańcucha Tardis 2019–2026) niewykonana: darmowy Tardis zablokował
  pobieranie po 3 plikach (limit transferu, ok. 30 dni). Wersja 2 zapisana przed danymi: put
  tygodniowe z prawdziwych transakcji Deribit „po bidzie”, 107 tygodni (2024-11-22 –
  2026-12-04). Wynik (`docs/praca/raport-sygnaly-s21.md`): 0 z 6 hipotez przechodzi; trafność
  74–94%, ale średnia po kosztach od −0,21% do +0,22% tygodniowo, p po Holmie 1,0, p5 < 0;
  premia jest (mediana dodatnia), ale zjadają ją rzadkie krachy (najgorszy tydzień do −27%).
  Dalej: spread put + wejście tylko przy wysokiej premii, test na danych jeszcze niewidzianych
  (Tardis 2019–2024 po odnowieniu limitu ok. 16.01.2027, tryb cienia na żywo). Gałąź
  `claude/E19-S21-opcje`, PR #365 (stos S14–S20 scalony w #362 17.12.2026; #349, #351, #352,
  #354 i #356 zamknięte jako zawarte).
- **S22 (decyzja S41, 17.12.2026):** kierunek z indeksu zmienności opcji Deribit (DVOL).
  Preregistracja `docs/praca/preregistracja-s22.md` (commit `6ed6525`) przed pobraniem
  wartości i kodem; 4 hipotezy (premia za ryzyko wariancji i skok DVOL w górnym kwintylu →
  long BTC albo ETH na 7 dni). Wynik: 0 z 4, trafność 46–51%, p Holma 0,86–1,0, p5 < 0
  (`docs/praca/raport-sygnaly-s22.md`); wynik idzie za trendem rynku, nie za opcjami. Testy
  `test_signals_s22_research.py` (8, 10 mutacji wykrytych), niezależne przeliczenie zgodne.
  Karta S22 w sekcji „Co sprawdziliśmy” na `/sygnaly` (sekcja z PR #368). Gałąź
  `claude/E19-S22-dvol`.
- **S23 (decyzje S42, S43, 18.12.2026):** plan zakresu z granic dotknięcia S10a (kupno
  z limitem na dolnej granicy 24 h, sprzedaż na górnej, wyjście po powrocie albo po 24 h).
  Preregistracja `docs/praca/preregistracja-s23.md` (commit `0c2c36d`) przed kodem. Formalnie
  R1 i R2 (long) przechodzą, ale niezależna kontrola: miara z preregistracji nie da się
  zrealizować; w mierze 1/N 2026 r. ujemny, przy ostrożnym wypełnieniu p5 < 0, więc „Brak
  sygnału” (`docs/praca/raport-sygnaly-s23.md`). Efekt ocalałych sprawdzony (38 monet z LUNA,
  FTT, XMR): nie tłumaczy wyniku. **Do zrobienia po 01.08.2027:** test potwierdzający R2
  (`docs/praca/preregistracja-s23b.md`): pobrać świece 20 par, `START` 2026-12-17,
  `EXIT_MAX` 2027-08-01, uruchomić `s23_zakres.py` i `s23_dodatkowe.py`. Testy
  `test_signals_s23_research.py` (12, 19 mutacji wykrytych). Gałąź `claude/E19-S23-zakres`.
- **S24 (decyzja S44, 18.12.2026):** reguła carry S12a (premia ≥ 5% rocznie po kosztach,
  14–120 dni) bez zmian na kontraktach z datą wygaśnięcia Deribit (BTC, ETH, kontrakty
  odwrotne). Preregistracja `docs/praca/preregistracja-s24.md` (commit `d051cf1`) przed
  danymi. **D1 przechodzi:** zysk w 100% z 3172 wejść w 96 kontraktach i 54 niezależnych
  datach rozliczenia (arbitraż, nie przewidywanie; audyt 19.12.2026) (najgorsze +0,13%,
  średnio +1,89%), także przy kosztach 0,30%; pierwszy test reguły poza danymi, na których
  ustalono próg (`docs/praca/raport-sygnaly-s24.md`). Deribit dokłada dni z sygnałem (46,0%
  dni na co najmniej jednej giełdzie wobec 40,5% na Binance), ale w 2026 r. 1 dzień z 508.
  Depozyt w BTC na Deribit nie wymaga dopłat. **Następny krok:** typ „kontrakt z datą
  wygaśnięcia” z Deribit w aplikacji (ingest, plan z kontraktem odwrotnym), po niezależnej
  recenzji. Testy `test_signals_s24_research.py` (9, 14 z 15 mutacji wykrytych, jedna
  równoważna). Gałąź `claude/E19-S24-deribit`.
- **S25 (decyzja S45, 19.12.2026):** Deribit w typie „kontrakt z datą wygaśnięcia”: ingest co
  godzinę (miesięczne i kwartalne BTC i ETH, świeca z obrotem, cena = mniejsza z zamknięcia
  i oferty kupna, spot Binance), migracja 0022, konfiguracja z wyniku S24, API z polami
  `contract_type` i `exit_in_window`, plan kontraktu odwrotnego na `/sygnaly` i na stronie waluty.
  Po niezależnej recenzji (`docs/recenzje/sygnaly-e19-recenzja-s25.md`, 2 B poprawione): wyjście
  95% w oknie rozliczenia i 5% po nim (zmierzone: zysk w 100% z 3171 wejść, najgorsze +0,08%;
  całość po rozliczeniu: najgorsze −2,69%). **Przed pierwszym prawdziwym wejściem:** cała
  kolejność na testnecie Deribit. Gałąź `claude/E19-S25-deribit-plan` (na S24).
- **S27 (decyzja S47, 19.12.2026): „prawdziwe w ≥ 75%”.** Właściciel: każdy wynik prawdziwy
  w ≥ 75%, research, niezależny audyt, praca bez pytań. Plan po audycie: `docs/praca/plan-75.md`.
  S27a (gałąź `claude/E19-S27-trafnosc-75`, na S26): naprawa ingestu Deribit (HTTP 429 gubił
  kontrakty ETH i BTC), ukrycie prognoz < 78% (wahania 64–66%, znak fundingu 68%), bez „lepiej
  niż częstość” bez testu, zakres agenta „9 na 10” tylko przy pokryciu 87–93%. S27b: Q1 „jutro
  spokojniej czy burzliwiej” (poglądowo 81% przy pokryciu 55% dni; większość daje reguła
  średnia 30 dni + dzień tygodnia; okres testu już oglądany, więc „potwierdzone” po 100 dniach na
  żywo). S27c: rekalibracja wachlarza, kalkulatora, zakresów w skrajnych wahaniach, strażnika.
  **Wynik S27b (20.12.2026): przechodzi** — 81% w teście 2024–2026 w obu wariantach, każdy rok
  ≥ 78,6%, 13 par (BTC, ETH, SOL, ATOM, AVAX w obu; AAVE, ADA, APT, LINK, TRX, UNI „spokojniej”;
  DOT, NEAR „burzliwiej”). **Na stronie** (gałąź `claude/E19-S27b-wahania-strona`, na #408):
  dziennik `volatility_ledger` (migracja 0025), worker do 00:15 UTC na świecach `ext_klines`,
  `GET /v1/assets/{id}/volatility`, panel „Jutro spokojniej czy burzliwiej?”, strażnik.
  **Odświeżanie modelu (S27f, 21.12.2026):** worker dopasowuje model co 30 dni na świecach z bazy
  (pierwszy raz 18.01.2027, wersja `s27b-20836`), jak w preregistracji; ręczne odświeżanie pliku
  nie jest już potrzebne. Po 21.01.2027 sprawdzić w dzienniku wersję `s27b-20836` (log workera
  i `model_version` w `GET …/volatility`).
  **S27c (20.12.2026): pomiar kalibracji** (`docs/praca/raport-sygnaly-s27c-pomiar.md`, Binance
  1 h, 20 par, wybór 2021–2023, test 2024–2026, bootstrap po dniach): trzymają ±3 pkt VaR 95%
  (4,8%) i zakres 90% agenta Ryzyko (90,3%; „skrajne wahania” 90,0%); nie trzymają: wachlarz
  ścieżek 24 h / 7 dni (87,0% / 84,7%, w koszykach 71–96%), szanse dotknięcia w koszykach (do
  13,8 / 19,2 pkt), panel „Co może się stać” („8 na 10” = 86,2%, szanse ruchu > 5% zawyżone
  o 4,5–6,2 pkt). Rekalibracja (mapa PIT w komórce koszyk wahań × stan rynku) w teście schodzi do
  ±3 pkt (wachlarz 90,2% / 90,9%). **Podział:** wachlarz i dotknięcia (`signals/_impl/paths.py`,
  E19) robi ta ścieżka (gałąź `claude/E19-S27c-kalibracja`); panel „Co może się stać” i gęste
  mnożniki agenta Ryzyko (`http_api/outlook.py`, `agents/`) należą do rozmowy 04 (jeszcze nie
  ruszyła): propozycja liczb w `docs/praca/raport-sygnaly-s27c/propozycja_risk_dense.json`.
  Zastrzeżenia z pomiaru: stan rynku z parametrów HMM znających okres testu (powtórzyć na
  etykietach z walk-forward przed wdrożeniem), wariant wybrany po obejrzeniu testu.
  **Wdrożone na gałęzi S27c:** mapa R2 i T1b tylko w koszyku wahań (bez stanu rynku, więc bez
  etykiet znających okres testu): `signals/config/future_recal.json`, `simulate(…, recalibrate=True)`
  w `GET …/future` (pole `recalibrated`), blok „sprawdzone” liczony `ml/sygnaly/s27c_sprawdzenie.py`
  z pliku pomiaru, teksty „pasmo 90% (skalibrowane)” i błąd szans zamiast „dolnej granicy”.
  Zostaje: warunkowo w stanach rynku przy 7 dniach do 9,7 pkt (pomiar na etykietach z walk-forward).
  **S27d (20.12.2026):** panel „Co może się stać w ciągu 24 h” przejęty od rozmowy 04 (wpis
  w `docs/produkt/koordynacja.md`): kwantyle z w (godzina, koszyk wahań)
  oraz mapy izotoniczne spadku i wzrostu w koszyku (`signals/_impl/outlook_recal.py`,
  `signals/config/outlook_recal.json`), liczba szansy tylko w zakresie 3–12,5% (niżej „mniej niż
  3%”, wyżej „ponad 10%” albo „ponad 5%”), w dni FOMC/CPI bez zakresu i szans z powodem, bez
  świeżego Ryzyka bez liczb. Test 2024–2026 dokładnie tej funkcji o każdej godzinie doby
  (`ml/sygnaly/s27d_panel.py`, po recenzji 21.12.2026): zakres 79,7%, szanse błąd ≤ 1,6 pkt
  w każdej komórce. Raport `docs/praca/raport-sygnaly-s27d.md`.
  **S27e (21.12.2026):** etykiety stanu z walk-forward (`ml/sygnaly/s27e_stany.py`) zgadzają się
  z produkcyjnymi w 48,8%; na nich agent Ryzyko trzyma ±3 pkt (trend wzrostowy 88,5%;
  wyjątek: wysoka zmienność 93,6% na 133 dniach, za ostrożnie; K2 zbędne),
  a wachlarz i dotknięcia tylko w trendzie spadkowym (po recenzji: ±3 pkt na obu rodzajach
  etykiet); mapa koszyk × stan nie przenosi się poza próbę. Strona: pole `regime_check` w
  `GET …/future`, w stanie bez potwierdzenia pokrycie zmierzone w stanie zamiast „90%” i bez szans
  dotknięcia. Raport `docs/praca/raport-sygnaly-s27e.md`.
- **S26 (decyzja S46, 19.12.2026): poprawki po niezależnym audycie planu**
  (`docs/recenzje/sygnaly-e19-audyt-3.md`; S23–S25 scalone: #387, #395, #397). Audyt: sygnały na
  stronie są zgodne z dowodami (0 aktywnych typów, „Brak sygnału”), ale strona miała liczby bez
  dowodu, a „100% z 3172 wejść” carry to mechaniczny arbitraż z kilkudziesięcioma niezależnymi
  rozliczeniami (54 daty rozliczenia w S24). **PR 1** (gałąź `claude/E19-audyt-uczciwe-liczby`):
  stan rynku bez procentu, „skrajne wahania” zamiast „kryzys”, Narrator bez szans agentów bez
  potwierdzonej przewagi, „pewność” dopiero po 30 dniach na żywo, etykieta „typ testowy” nad
  planem, zastrzeżenie przy poziomie ryzyka, staging bez indeksowania, carry: zwrot na całym
  kapitale i akapit ryzyk (giełda, kraj, podatek), zasady preregistracji ze zgłoszeniem GitHub
  (`docs/praca/preregistracja-zasady.md`). **PR 2 (S26b, 21.12.2026):** dziennik sygnałów
  „kontrakt z datą wygaśnięcia” (`quarterly_ledger`, migracja 0027): pierwszy sygnał każdego
  kontraktu zapisany przed faktem (≤ 2 h po cenach, chwila z bazy), rozliczenie po wygaśnięciu na
  świecy kończącej się w chwili wygaśnięcia albo `void` po 48 h bez cen; worker co godzinę,
  powiadomienia (plan w 2 h od cen, wynik po rozliczeniu), `GET /v1/signals/quarterly-ledger`,
  panel „Dziennik: kontrakty z datą wygaśnięcia” na `/sygnaly`. **Czeka na właściciela:** sekret `telegram` w SOPS
  (bez niego powiadomienia nie wychodzą) i decyzja o zaleceniach F9–F12 audytu.

Gałęzie: `claude/E19-S14-prognozy-na-zywo` (S14, S15, preregistracja; PR #349, na S13)
`claude/E19-S16-tryb-cienia` (dziennik cienia, na S14, PR #351), `claude/E19-S17-nowe-zrodla`
(na S16, PR #352) i `claude/E19-S18-h2-cien` (na S17). Scalanie po kolei: #344, #345, #349,
#351, #352, potem S18.

## Krok S13 (16.12.2026, decyzja S31): kierunek tylko z przyczyną

Kalendarz makro (FOMC, CPI), odblokowania tokenów (DefiLlama, APT i AVAX) i przepływy ETF BTC
(Farside) nie dają kierunku z trafnością ≥ 60% (najlepsze reguły w teście 55%, nie bije
częstości bazowej, 46%; `docs/praca/raport-sygnaly-s13.md`). Kalendarz makro znalazł fałsz
w pasmach z S10a: gdy w ciągu 24 h jest decyzja Fed albo CPI, „nie wyżej niż” 90% trafiało
w 83,1%, pasmo 80% w 73,5% (w koszykach wahań za rzadko także prognozy na 7 dni). API pokazuje
wtedy tylko prognozy, które w takie dni w tym samym koszyku trzymały pewność (24 h: 0–4 z 11,
7 dni: 0–2; `macro_event`, `macro_omitted`), strona mówi to wprost. Niezależna recenzja:
`docs/recenzje/sygnaly-e19-recenzja-s13.md` (B1 pomiar w koszykach, W2–W4 poprawione). Kalendarz
`config/macro_calendar.json` ważny do 01.12.2027 (odnowić przed; po tej dacie fail-closed).
Gałąź `claude/E19-S13-przyczyny` (na S11; scalanie po #341, #342, #343, #344).

## Krok S11 (15.12.2026, decyzja S30): carry, który sam wraca

Worker trenuje carry raz w tygodniu na danych z bazy (funding i premia Bybit od 2023-01-01,
uzupełniane wstecz przez ingest; świece `candles_ref`) tą samą procedurą co polecenie
`python -m goatcash.signals carry`; wynik i artefakt w `carry_models` (migracja 0014),
worker i api biorą najnowszy poprawny. Typ włącza się sam, gdy w ostatnim roku testu ma
przewagę także dla tych samych sygnałów otwartych godzinę po decyzji (W3; dziś przy takim
wejściu 74% zamiast 85%, zysk w 8 z 14 miesięcy), wyłącza się, gdy przewaga znika albo od
ostatniego udanego treningu minie 14 dni. Dziś `wyłączony` (0 sygnałów w ostatnim roku).
Niezależna recenzja: `docs/recenzje/sygnaly-e19-recenzja-s11.md` (B1 i W1–W4 poprawione). Gałąź
`claude/E19-S11-trening-carry` (na S12b z dołączonym S10b; scalanie po #341, #342, #343).
Po wdrożeniu: sprawdzić w logach workera „carry: trening … model …” po uzupełnieniu
historii przez ingest (do ok. 6 h po starcie: pierwsza próba zwykle trafia na niepełną
historię, ponowienie co 6 h) i `trained_at` w `GET /v1/signals`.
Następne: S13 (kierunek z przyczyną), gdy właściciel zdecyduje.

## Krok S12b (15.12.2026, decyzja S29): różnica fundingu między giełdami — brak przewagi

Bybit − Binance, 20 par, od 2024 r.: reguła i model nie dają przewagi po kosztach 0,08%
(trafność 38–61%, wynik bliski zera; `docs/praca/raport-sygnaly-s12b.md`). Typ nie trafia na
stronę. OKX bez historii do testu. Gałąź `claude/E19-S12b-funding-gield` (na S12a, tylko
skrypty i dokumentacja). Następne: S11 (automatyczny trening carry) albo S13 (kierunek
z przyczyną: odblokowania tokenów, kalendarz makro).

## Krok S12a (15.12.2026, decyzja S28): kontrakty kwartalne

Kolejność zmieniona na prośbę właściciela („Tak, najpierw S12”); S11 (automatyczny trening
carry) później, a jego eksperyment W3 jest na gałęzi `claude/E19-S11-carry-powrot` (przewaga
carry z 2024 r. prawdziwa także na cenach Bybit i przy wejściu +1 h, od 2025 r. brak;
`docs/praca/raport-sygnaly-s11.md`). S12a (gałąź `claude/E19-S12-kwartalne`): kup spot,
sprzedaj kontrakt kwartalny Binance, trzymaj do wygaśnięcia; po niezależnej recenzji (model
rozliczenia 60/30 min, koszty 0,27% z opłatą za rozliczenie, depozyt ≥ 2,5× albo konto
portfelowe) przy premii po kosztach ≥ 5% rocznie zysk w 100% z 1764 wejść (34 kontrakty,
najgorszy +0,20%). Dziś premia ok. 1,4% rocznie, więc strona pokaże „brak sygnału”. Po
wdrożeniu sprawdzić dostęp serwera do Binance (`quarterly` w `GET /v1/signals`). Migracja 0013, ingest Binance, uprawnienia,
API, panel w `/sygnaly` i plan na stronie BTC/ETH. Raport `docs/praca/raport-sygnaly-s12.md`.
PR-y: #339 (S9) i #340 (S10a) scalone; #341 (S10b) czeka na CI.

## Krok S10a (15.12.2026, decyzja S27): granice dotknięcia, 30 dni, pewność zależna od wahań

Właściciel: „co dalej po S9, jak podnieść pewność?”, „Tak, zaczynaj S10”. Plan S10–S13
w roadmapie (decyzja S27). S10a (gałąź `claude/E19-S10-pewne-prognozy`, na S9): granice
„w ciągu H ani razu nie spadnie poniżej X / nie wzrośnie powyżej Y” i prognozy na 30 dni.
Niezależna recenzja w dwóch rundach (`docs/recenzje/sygnaly-e19-recenzja-s10a.md`) znalazła
2 blokery, także w pasmach z S8: kwantyle z niepełnego wycinka danych i pewność nieprawdziwa
przy wahaniach niższych niż zwykle. Po poprawkach: kalibracja w pięciu koszykach wahań,
decyzje co 6 h, reguła z najgorszym rokiem i przedziałem blokowym. Wynik: 24 h 4–11 z 11
prognoz zależnie od wahań, 7 dni 0–8, 30 dni żadna (strona mówi to wprost). Raport `docs/praca/raport-sygnaly-s10.md`.
PR #340 (S10a). **S10b** (gałąź `claude/E19-S10b-funding`, na S10a): prognoza fundingu Bybit
w kolejnym rozliczeniu na stronie waluty: przedziały 90 i 95% (stany ujemny, niski, bazowy)
i znak tylko na poziomie obietnicy ≥ 60%, który trzymał pewność w teście. Po niezależnej
recenzji (`docs/recenzje/sygnaly-e19-recenzja-s10b.md`) kalibracja liczona na żywo z ostatnich
90 dni `funding_rates`; do czasu, aż baza ma 90 dni rozliczeń (ingest po wdrożeniu uzupełnia
historię do 120 dni), strona mówi, że prognozy nie ma. SELECT na `funding_rates` dla api.

## Mózg AI: M2 i M3 bez czekania na bramki (20.12.2026, decyzja M51)

Polecenie właściciela: „nie czekamy aż jakieś bramki się zrobią – lecimy dalej z robotą …
jest zgoda ode mnie”. Etykiety `E20b` (M2, laboratorium) i `E20c` (M3, modele) mają wpis
przejściowy [G19a] w obu mapach `gates/requirements.yaml`; wracają do [G20a] i [G20b] po
dowodach tych bramek (test końca wpisu przejściowego). Zaliczenie kroku nadal tylko z jego
bramką; nowy test pilnuje kolejności dowodów G19a → G20a → … → G21c i zgodności pełnych
wpisów z tabelą „Ścieżka Mózgu AI”; karty A/B dalej wymagają G20c (od 23.12.2026 sam start `E21a` nie: ADR-0014). Odnośniki do M51:
roadmapa (tabela, karta E20, decyzja M51), ADR-0012 „Zmiany”, `koordynacja.md`, `CLAUDE.md`.
Niezależna recenzja: `docs/recenzje/mozg-ai-m51-bramki.md` (uwagi 1–7 poprawione), PR #434.

**M43 (20.12.2026):** czas odbioru w `trades_1m`, `book_1m` i `tickers_1m` oraz przepływ
arkusza ±1% (ubytek i przyrost głębokości z par migawek ≤ 5 s) w `book_1m`; `VERSION` 2
przelicza dni z archiwum surowym od razu po wdrożeniu (ok. 3 min na dzień więcej, `cpus` 1).
Po wdrożeniu sprawdzić w logach `stream-compact` przeliczenie dni 17.12 i nowszych z wersją 2.
**Kod M2 (20–21.12.2026, decyzje M46–M48):** księga pozycji `Decimal` i prowizje VIP 0 w
`bot_core`; model wypełnień, silnik zdarzeniowy, PSR/DSR/PBO, Monte Carlo, rejestr prób,
dwie strategie odniesienia i laboratorium na historii w `backtest`; cechy minutowe `fm-1`
i detektor znikających zleceń w `features`; workflow `lab-report.yml`. Testy lokalne zielone.
PR po scaleniu #434: najpierw M43 (E20a), potem M2 (E20b). Dalej: przebieg `lab-report` na
serwerze po wdrożeniu, raport, `G20b.yaml` z niezależnym recenzentem. Kontrola nocna 21.12:
bez błędów (stream, derywaty, likwidacje REST, historia do 2020-01, 4 dni Parquet).
**M3 rozpoczęty (21.12.2026, decyzja M52):** moduł `goatcash.brain`: etykiety w R zgodne
z silnikiem M2, skanery czterech rodzin, epizody, dowód historyczny (shrinkage, bootstrap
stacjonarny, Holm), ACI, detektor nowości (Isolation Forest + z-score), zespół 20 modeli
kwantylowych; kalibracja (izotoniczna, Venn-Abers), meta-labeling, klasy A/B/Obserwacja,
okna z embargiem, zasada 8 z rodzinnym α = 0,005 (M53), badanie rodzin na historii
i jedna próba na zamrożonym okresie (M54), `gates/G20c.yaml`. Dalej po scaleniu #459
i kolejnego PR: wdrożenie, `lab-report` (G20b), `brain-study`, potem `brain-frozen` (G20c).
G20a domykamy 24.12.2026 raportem tygodnia.
**22.12.2026:** scalone #459 (M43, M2, M3 kod, `G20b.yaml`, `G20c.yaml`) i #473 (cel shorta
≤ 0 w wybiciu z trendem). `lab-report` 50997858343 na `main` `80e083e5`: obie strategie
odniesienia tracą po kosztach w każdym roku, na obu giełdach i każdej parze (raport
`docs/gates/G20b.md`; dowód `G20b.passed.json` po scaleniu raportu: CI na `main`, potem nowy
`lab-report`). `brain-study` 50970230729: 0 z 321 podzbiorów odrzuconych przez Holma, przyczyna
w koszcie względem stopu 2×ATR(60) na 1 min i w etykiecie carry bez fundingu
(`docs/mozg-ai/brain-study-2026-12-22.md`, decyzja M56: bez `brain-frozen`, dopóki walk-forward
nie da kandydata). Decyzja M57: funding w etykiecie, skaner odrzuca okazje z kosztem > 0,25 R.
Dalej: scalenie, wdrożenie, nowy `brain-study`.
**22.12.2026 wieczór:** scalony #475 (M57, M58, raport G20b). Dowód G20b zebrany: CI
51133479919 na `d0acdcd6` (job „8 bramka G20b”) i `lab-report` 51150403105 na `59a59c56`
(wynik jak w 50997858343: obie strategie odniesienia tracą w każdym roku i na obu giełdach).
`G20b.passed.json` powstanie dopiero po dowodzie G20a (24.12; test kolejności dowodów
Mózgu AI), w tym samym PR co G20a, razem z powrotem E20b i E20c na pełne bramki (niezależny
recenzent). `brain-study` 51150732844 po M57 i M58: próg kosztu zmniejszył stratę powrotu do
średniej i ściśnięcia o połowę (mediana ok. −0,22 R), wybicie bez zmian (−0,08 R), żadna para
dodatnia, 0 z 322 podzbiorów odrzuconych; carry ma za mało epizodów na parę
(`docs/mozg-ai/brain-study-2026-12-22-wieczor.md`). Decyzja M59: badanie łączne, jeden zespół
na rodzinę ze wszystkich par, okna na wspólnym kalendarzu (`study --pooled`); M60: skaner
także na świecach 1 h (etykiety na minutach). PR #484; dalej scalenie, wdrożenie,
`brain-study` (oba horyzonty) i `brain-study-limit` (M61: wejście zleceniem z limitem,
prowizja maker, wypełnienie tylko przy przejściu ceny, osobne rodziny prób); bez kandydata:
cechy M43. Kontrola nocna 23.12 01:00: kompaktacja 22.12 kompletna (wersja 2, 6 dni gotowych,
0 uszkodzeń), stream bez dq_events i błędów giełd, p99 ≤ 221 ms poza minutą startu po
wdrożeniu 00:11 (882 ms) i kompaktacją (556 ms), derywaty i likwidacje REST bez błędów.

**23.12.2026:** scalony #484 (M59 badanie łączne, M60 horyzont 1 h, M61 wejście z limitem).
`brain-study` 51343137577 i `brain-study-limit` 51343205270: przewagi brak
(`docs/mozg-ai/brain-study-2026-12-23.md`). Wszystkie pary razem: breakout −0,08 R na minutach
i −0,04 R na godzinach, powrót do średniej i ściśnięcie −0,21 R (1 h: −0,08 do −0,11), carry
bez dowodu (n ≈ 130–300); 0 z 88 podzbiorów przez Holma. Wejście z limitem pogarsza minuty
(−0,27 R: próg kosztu wpuszcza marginalne transakcje, wypełnienie to negatywna selekcja).
Jedyna wskazówka: breakout 1 h z filtrem ML w tę samą stronę na obu giełdach, bez istotności.
Znaleziony błąd: „z ML” zawsze p = 1 (blok bootstrapu z gęstości wszystkich epizodów);
poprawka M62 po niezależnej recenzji (`docs/recenzje/M62-blok-bootstrapu.md`): średnia „z ML”
z bloków w czasie kalendarza i warunek ≥ 20 okresów 21 dni. Recenzja wykazała też, że przy
dryfie reżimu bootstrap 21 dni daje 6–9% fałszywych odkryć zamiast 0,5%, a próba `--frozen`
(ok. 182 dni) nie może mieć 20 bloków: następny krok M63, przed kandydatem i próbą.

**24.12.2026 (noc):** scalony #495 (M62). `brain-study` 51445754376
(`docs/mozg-ai/brain-study-2026-12-23-noc.md`): „z ML” ma już prawdziwe p, przewagi dalej brak
(najlepsze: różnica breakout Bybit 1 h +0,153 R, p = 0,029, poziom Holma 0,0004). Pierwszy
pomiar zależności w czasie: VR 3–5 (21 dni) i do 7 (63 dni), czyli wyniki silnie zależne od
reżimu. M63 (roadmapa, `docs/recenzje/M63-zaleznosc-w-czasie.md`, dwie rundy niezależnego
recenzenta): dolna granica odchylenia z jądra kowariancji par dni (do 182 dni) z treningu
i kalibracji, rozkład t z jackknife, jądra reżimów dla „z ML”, warunek rozłożenia także dla
różnicy, w próbie zamrożonej wybrane w ≥ 70% okresów 21 dni, warunek najgorszego roku. Dotąd
bootstrap 21 dni miał przy dryfie reżimu 4–22% fałszywych odkryć zamiast 0,5%; teraz
0,17–1,83%. Moc próby zamrożonej przy α = 0,005: +0,2 R 14–17%, +0,5 R 73–78%.

## Mózg AI: krok M0, dokumentacja i plan (16.12.2026, ADR-0012; sesja w chmurze)

Właściciel przekazał specyfikację „Mózg AI do tradingu krypto” (PDF z 13.12.2026) z prośbą:
najpierw wszystko do dokumentacji w odpowiednie miejsca, plan działania w tych dokumentach,
potem sposób testowania. Zrobione w gałęzi `claude/tender-ptolemy-9g3dfb` (tylko
dokumentacja): specyfikacja wiernie w `docs/dokumentacja/mozg-ai.md`, ADR-0012 (decyzje
M1–M10, otwarte sprawy właściciela W1–W5), roadmapa (sekcja „Ścieżka Mózgu AI” z krokami
M0–M7, karty E20 i E21 z mapą „moduł specyfikacji → kod”, zakresem, podziałem na PR-y
i decyzjami M11–M14), `testy.md` sekcja 3c (zasady testów mózgu, bramki G20a–G20c
i G21a–G21c, progi ekonomiczne, wartości referencyjne, protokół „karta bez pytania”),
`fundamenty.md` 0.6 i moduły `brain`, `news`, strażnik w `bot_core`, wymagania F-48–F-53,
`CLAUDE.md`. Ta praca biegnie równolegle do S10b–S13 (druga rozmowa) i nie dotyka jej plików.

- **Decyzje właściciela (ADR-0012):** W1, W2, W5 rozstrzygnięte 16.12.2026 („zrób tak,
  żeby było jak najlepiej, ma być OGIEŃ”): pewność przewagi ≥ 95% zamiast trafności ≥ 60%
  w kartach mózgu, tylko darmowe dane do czasu dowodu potrzeby, 20 par z rozszerzeniem do
  30 po pomiarze. Czekają na „tak” z kwotą: W3 (budżet LLM), W4 (serwer).
- **Niezależna recenzja planu** (`docs/recenzje/mozg-ai-plan.md`): 4 blokery i 16 uwag
  (m.in. zamrożony okres zjadał własne dane, dolna granica zawyżona, PSR w paper
  niezaliczalny, ścisła kolejność blokowała strażnika); wszystkie poprawione w decyzjach
  M15–M24, `testy.md` 3c i ADR-0012.
- **M0 scalony** 16.12.2026 (#347, `e98d6b4`).
- **M1 / E20a, PR (a1)** (właściciel: „Zaczynaj M1”; decyzje M25–M28): moduł
  `goatcash.stream` (parsery OKX i Bybit, lokalny arkusz z kontrolą ciągłości, agregaty
  minutowe, kontrola jakości świec 1 min i świeżości, transport z ponownym łączeniem,
  rejestrator kaset, `python -m goatcash.stream record`), workflow `stream-record.yml`,
  40 testów (Hypothesis: arkusz = niezależne odtworzenie, minuty = grupowanie, brak zaglądania
  w przyszłość). OKX wycofał sumę kontrolną arkusza (M25). Niezależna recenzja
  (`docs/recenzje/mozg-ai-m1-a1.md`): 2 blokery (arkusz po luce nie wracał, błędy aiohttp
  kończyły połączenie) i 15 uwag, wszystkie poprawione z testami (M29). WebSockety nie przechodzą przez
  proxy sesji asystenta, więc kasety nagrywa `stream-record.yml` na serwerze (M28): pierwsze
  uruchomienie czeka na zgodę właściciela.
- **Bramki macOS w PR tylko z etykietą `macos`** (decyzja właściciela 16.12.2026: „zrób
  bramki macOS tylko na main”): 17 zadań macOS w każdym PR obu rozmów blokowało kolejkę
  runnerów; wdrożenia staging `764c5cb` (S10b) i `e98d6b4` (#347) padły przez limit 120 min
  czekania na CI, nie przez kod. Zmiana w `scripts/ci/zmiany.sh` i `ci.yml` (w PR #350).
- **Poprawka testu Ansible (G3)** (właściciel: „zrób poprawkę testu ansible od razu”):
  G3 padało na #350 przez lustra Ubuntu w trakcie synchronizacji i przez wyścig list
  pakietów (drugi przebieg doinstalowywał poprawki wydane w trakcie pierwszego). Rola docker
  nie odświeża już list przy każdym przebiegu i kończy się aktualizacją na ostatnich listach;
  obraz testowy pobiera z ponowieniami (lekcja E20).
- **Zgoda właściciela 16.12.2026** („tak, uruchom po scaleniu”) na pierwsze uruchomienie
  `stream-record.yml` po scaleniu #350 i udanym wdrożeniu.
- **Zbieranie od razu (decyzja M30, właściciel: „zbieraj dane jak najszybciej”):** usługa
  `stream` w Compose zapisuje surowe dane (arkusz jako migawka 20 poziomów co 1 s) do
  archiwum gzip na wolumenie `streamdata`, bez bazy i bez sekretów; tabele w a2 odtworzymy
  z archiwum. Rusza przy pierwszym wdrożeniu po scaleniu #350.
  Niezależna recenzja (`docs/recenzje/mozg-ai-m1-a2-0.md`): 5 ważnych, 6 drobnych, wszystkie
  poprawione z testami (57 testów modułu).
- **Historia 1 min od 01.2020 (decyzja M32, PR b1 w #350):** usługa `stream-history` pobiera
  świece 1 min OKX i Bybit (spot i kontrakty wieczyste, 20 par) do Parquet na wolumenie
  `streamdata`, od najnowszych miesięcy; braki liczone w manifeście, bez uzupełniania.
- **Zbieranie działa na serwerze (17.12.2026, decyzja M33):** #350 scalony i wdrożony
  (37f319f), `stream` i `stream-history` zdrowe; kaseta z serwera bez błędów parsowania
  i bez luk w arkuszach, opóźnienie p50 118 ms. PR #355: OKX na porcie 443 (giełda wycofuje
  8443), test na prawdziwej kasecie, równoległa historia, odporny `apt`, logi `stream`
  w `staging-logs.yml`.
- **Kontrakty kwartalne OKX w historii (decyzja M34):** `stream-history` pobiera świece 1 min
  24 notowanych kontraktów z datą wygaśnięcia (BTC, ETH, SOL), zanim OKX schowa historię
  po rozliczeniu (BTC-USD-261225 rozlicza się 25.12.2026). Premia dziś poniżej progu S12a.
- **Raport 7 dni G20a (decyzja M35, lokalnie, PR po #355):** `stream report` i
  `stream-report.yml`; CPU i pamięć procesu w archiwum; funding i OI z WebSocketów; po
  niezależnej recenzji (2 blokery fałszywego zaliczenia poprawione). Pierwszy pełny tydzień
  danych: 24.12.2026.
- **#355 scalony (17.12.2026, 2628614):** raport G20a, funding i OI na żywo, kontrakty
  kwartalne OKX, port 443, odporny `apt`, diagnostyka alertu w `staging-logs.yml`.
- **Newsy i etykiety E20a–E21c (decyzja M36, PR w toku):** RSS i ogłoszenia OKX i Bybit co
  5 min do archiwum; od tego PR Mózg AI używa etykiet `E20a`… zamiast przejściowego `E11`.
- **Alert Grafany „Kontener bazy lub Valkey niedostępny” (od 10.12.2026), przyczyna znaleziona
  17.12.2026:** Grafana Cloud odrzucała paczki metryk (42 808 próbek, limit 15 000, HTTP 429),
  więc `pg_up` i `redis_up` nie docierały; usługi działały. Poprawka kolektora (paczki ≤ 5 000,
  `include_file_path` dla logów) w PR z etykietą `E3`. **18.12.2026:** paczki przechodzą, ale
  pełny zestaw metryk eksporterów przekracza limit aktywnych serii i 1500 próbek/s planu Free
  (HTTP 429 `err-mimir-max-active-series`, staging-logs po #380); kolektor wysyła już tylko
  metryki pulpitów i alertów (filtr `keep`, test w `test_workflows.py`), PR z etykietą `E3`.
- **Na serwerze 17.12.2026 rano (staging-logs):** newsy z 6 źródeł bez błędów (RSS CoinDesk,
  Cointelegraph, The Block, Decrypt; ogłoszenia OKX i Bybit); historia Bybit przeszła do
  01.2020 bez błędów; historia OKX stała przez restarty przy wdrożeniach (bieżący miesiąc od
  nowa), więc dociąganie tylko nowych minut i kontrakty kwartalne najpierw; kolektor OTel
  odtworzony, paczki już w limicie, zostały pojedyncze 429 z limitu 1500 próbek/s (ponawiane).
- **Wstępny raport G20a (`stream-report.yml`, 17.12.2026 09:17, ok. 2 min):** świece WebSocket
  i REST identyczne (0 niezgodności, maks. różnica OHLC 0,0, 20 par na obu giełdach), dziury
  sprzed startu zbierania uzupełnione z REST, opóźnienie p99 3,6 s (z minutami sprzed #360),
  CPU procesu p95 18% rdzenia, serwera p95 65% (pobieranie historii; próg 70%), 1,17 mln
  wiadomości, 1388 likwidacji, 731 newsów, historia 2,32 GB. Niezaliczone tylko: tydzień
  danych (od 17.12 01:00) i prognoza miejsca (brak pełnej doby). Pełny raport po 24.12.2026.
- **Droga do przewagi (decyzja M31, prośba właściciela „NIE MA, ŻE SIĘ NIE DA”):** własne dane
  od teraz, rodziny z przyczyną ekonomiczną, fabryka z korektą na liczbę prób, portfel kilku
  nieskorelowanych przewag, płatne dane tylko z dowodem i kwotą; bez pokazywania liczb, których
  nie ma.
- **Archiwum Parquet i kontrakty Bybit (decyzje M37 i M38, 17.12.2026, PR po #364):** usługa
  `stream-compact` (bez sieci, archiwum tylko do odczytu, tabele na wolumenie `streamparquet`)
  po każdym dniu UTC zapisuje tabele `candles_1m`, `trades_1m`, `book_1m`, `liquidations`,
  `derivatives_1m`, `tickers_1m` tym samym `Pipeline` co proces `stream`; niezależna recenzja
  (`docs/recenzje/mozg-ai-m1-m38.md`, 14 uwag poprawionych, testy mutacyjne). Historia 1 min
  kontraktów kwartalnych Bybit (liniowe i rozliczane w monecie) obok OKX. Raport G20a liczy na
  danych próbkowanie kanału likwidacji.
- **#364 i #366 scalone i wdrożone (17.12.2026):** historia OKX dociąga tylko nowe minuty
  (miesiąc po 25 zapytań), kolektor OTel bez błędu ścieżki logów (zostały ponawiane 429 Grafany);
  archiwum Parquet (`stream-compact`) i kontrakty kwartalne Bybit na serwerze.
- **Zakładka „Mózg AI: dane na żywo” (decyzja M39, prośba właściciela 17.12.2026, PR w toku):**
  pliki stanu zbierania na wolumenie `streamstatus`, `GET /v1/brain/data-status` (api tylko do
  odczytu tego wolumenu), zakładka `/mozg` w panelu; niezależna recenzja bezpieczeństwa.
- **#370 scalony (17.12.2026):** zakładka „Mózg AI: dane na żywo” (`/mozg`, M39) po
  niezależnej recenzji bezpieczeństwa.
- **Bramka G20a przygotowana (decyzja M40, PR w toku):** `gates/G20a.yaml` (część CI w
  `gate-next`, dowód `stream-report.yml --require-pass`), werdykt raportu z pokryciem WebSocket
  ≥ 99%, bez strat zapisu, likwidacjami z obu giełd i historią ≥ 3 lat; recenzja
  `docs/recenzje/mozg-ai-m1-g20a.md`. Pierwszy dzień tabel Parquet po północy UTC 18.12.
- **#373 scalony (17.12.2026, 5f6ee1e):** bramka G20a przygotowana. Raport 18.12.2026 01:50
  (przebieg 50203547406, okno od 17.12 01:00, czyli ok. 1 doby): zgodne WS = REST, 0
  nieuzupełnionych dziur, opóźnienie p99 760 ms, CPU procesu p95 23%, serwera p95 64%, bez strat
  zapisu, likwidacje z obu giełd; niezaliczone na razie: tydzień danych, pokrycie WS ≥ 99%
  (okno zaczyna się przed startem zbierania), prognoza miejsca (brak pełnej doby statystyk)
  i historia ≥ 3 lat (OKX spot BTC i ETH od 2025-07: pobieranie wstecz trwa; Bybit spot od
  2021-07). **Likwidacje OKX:** do 4 na sekundę w jednej parze i odstęp 0 ms, więc kanał
  `liquidation-orders` nie jest próbkowany „1 na kontrakt na sekundę”, jak zakładała decyzja M29
  (dokumentacja); do potwierdzenia na pełnym tygodniu przed zamknięciem G20a.
- **Archiwum Parquet:** po wdrożeniu #374 (00:35 UTC) brak wpisu `compact_day` w logach; logi
  kontenera giną przy jego odtworzeniu, więc PR z logiem startu i dniami ze znacznikiem w raporcie
  (#376, scalony 18.12.2026). `staging-logs.yml` pokazuje usługi zbierania w osobnych oknach
  (#380; wcześniej wpisy historii wypychały `stream` i `stream-compact`). 18.12.2026 06:26 UTC:
  „kompaktacja: start, gotowe dni: 1 (ostatni 2026-12-17)”, czyli pierwszy dzień tabel Parquet
  jest gotowy (znacznik `_done`); wiersze i pokrycie dnia pokaże raport tygodnia.
- **Grafana Cloud po #381 (18.12.2026):** kolektor wysyła tylko metryki pulpitów i alertów
  (ok. 30 serii na paczkę zamiast 5000); odrzucenia `err-mimir-max-active-series` trwały jeszcze
  kwadrans po wdrożeniu (stare serie), ostatnie o 09:19 UTC, potem żadnych. W tym samym PR limit
  zadania testów w `ci.yml` 60 min (pytest 44 min przerwał main po #380).
- **Na serwerze 18.12.2026 rano:** CPU serwera w ostatniej godzinie p95 27% (p50 14%), procesu
  `stream` p95 16%. **Sprostowanie (audyt 19.12.2026):** wpis „historia OKX doszła do 01.2020”
  był błędny. Logi `history_month` z miesiącami 2020–2022 dotyczyły 2 serii kontraktów
  kwartalnych, a świece OKX spot i perp wszystkich 20 par zaczynają się od 2023. Jedna chwilowo
  pusta odpowiedź OKX ustawiała `listed_after` i zatrzymywała starsze miesiące, choć API ma świece
  od 2018 (sprawdzone 19.12.2026). Poprawka w PR z historią derywatów.
- **Retencja archiwum surowego 30 dni (decyzja M42, „tak” właściciela 18.12.2026):** archiwum
  surowe rośnie o ok. 0,95 GB na dobę (zgłoszenie rozmowy 01 i 03), a bez usuwania prognoza
  12 mies. przekracza wolumen; `stream-compact` usuwa dni starsze niż 30 dni, tylko z gotowymi
  tabelami Parquet, a raport G20a liczy prognozę z tej polityki. Pierwsze usunięcie około
  17.01.2027.
- **Raport pośredni 18.12.2026 ok. 14:40 UTC (`stream-report.yml` 50331874098, ok. 1,5 doby):**
  historia ≥ 3 lat przechodzi (OKX spot od 2023, Bybit spot od 2021), retencja 30 dni widoczna
  w raporcie (`raw_keep_days`), WS = REST, 0 nieuzupełnionych dziur, p99 640 ms, CPU procesu
  p95 22%, bez strat zapisu. Parquet 17.12 (od 01:00, `complete: false`): 57 625 świec, 55 080
  minut arkusza, 49 893 minut transakcji, 8 167 likwidacji. Likwidacje: OKX maks. 4 na sekundę
  w parze, Bybit maks. 82. **Ryzyko: CPU serwera p95 62,6% przy progu 70%** (bazowo ok. 15%;
  skoki do 65–72% m.in. w czasie skanu ZAP 13:30–14:20 i przy wdrożeniach). Raport dostaje
  profil godzin z CPU ≥ 60%, żeby wskazać przyczyny przed 24.12.
- **Parquet 18.12.2026 (pierwszy pełny dzień, kompaktacja 19.12 00:17–00:27 UTC, 611 s):**
  `complete: true`, 1440 minut z danymi na obu giełdach, 60 312 świec, 57 600 minut arkusza,
  51 197 minut transakcji, 57 440 wierszy derywatów, 8 145 likwidacji, 0 duplikatów i błędów.
  Kompaktacja podnosiła CPU serwera do 60–99% przez ok. 10 min, więc `stream-compact` dostaje
  limit jednego rdzenia (`cpus: 1.0`).
- **M2 w trybie przygotowania (18.12.2026):** plan i projekty decyzji M43–M48 w
  `docs/mozg-ai/plan-m2.md` (bez kodu kroku do zaliczenia G20a). Pilne po 24.12: czas odbioru
  w `trades_1m` i `book_1m` (M43) przed pierwszym usunięciem retencji, ok. 17.01.2027.
- **Audyt i badanie 19.12.2026 (prośba właściciela o pełną analizę):** wyniki i plan w
  `docs/mozg-ai/analiza-2026-12-19.md`. Najważniejsze dla M1:
  - historia OKX od 2023 przez błąd `listed_after` (poprawka: pusty miesiąc potwierdzany w dwóch
    przebiegach i trzech miesiącach z rzędu, stare manifesty naprawiane same);
  - brak historii fundingu i OI z karty M1 pkt 5 (decyzja M45: `derivs_history.py`);
  - WebSocket świec, transakcji i arkusza tylko ze spot (po G20a);
  - czas odbioru w `trades_1m` i `book_1m` (M43, przed 17.01.2027);
  - odstępstwa bez decyzji (DAI, status giełdy, `candle.closed`, histogram OTel, DefiLlama) do
    zapisania przy zamknięciu G20a.
- **Następne:** zapis do bazy (PR a2) odłożony do pierwszego kroku, który go potrzebuje
  (decyzja M41: G20a go nie wymaga, M2 czyta Parquet, a proces ładowania dociążyłby serwer
  w tygodniu pomiaru CPU). Raport tygodnia z `--require-pass` 24.12.2026 po 16:00 UTC
  (statystyki co minutę od #366, 17.12 ok. 15:00 UTC); potem `docs/gates/G20a.md`,
  `gate_pass.py`, G20a z `gate-next` do `gate` i grupy `gate-macos`.

## Krok S8 (15.12.2026, decyzja S25): pierwsza prawdziwa przewaga (carry), pewne prognozy

Carry zleceniami z limitem przechodzi strażnika na Bybit (7 dni: 88% trafności przy pewności
84%, +0,19% na transakcję, 24 z 27 miesięcy; `docs/praca/raport-sygnaly-s8.md`). Strona aktywa
pokazuje pasma ceny conformal z pewnością sprawdzoną poza próbą (90% → 89,7%) i prognozę
wahań. Kierunek ceny nadal bez przewagi. PR #337 (S8) scalony 15.12.2026 (`3113887`).

**S9 (carry jako sygnał), gałąź `claude/E19-S9-carry`:** migracja 0012 (`premium_index`,
`carry_signals`), ingest premii Bybit, model z potoku produkcyjnego z ostrożną kalibracją,
decyzja co 8 h w workerze, rozliczenie z fundingu i premii, API, panel („Carry teraz”, plan na
stronie waluty, dziennik carry), powiadomienia. Niezależna recenzja
(`docs/recenzje/sygnaly-e19-recenzja-s9.md`): 3 blokery i 7 ostrzeżeń, poprawione albo
zapisane (sekcja „Poprawki”). **Najważniejsze (B1, decyzja S26):** przewaga carry pochodzi
z 2024 r. (36 sygnałów, 92%); w 2025 r. wynik bliski zera, w ostatnich 12 miesiącach żadnego
sygnału, bo funding spadł prawie do zera. Typ carry jest więc `wyłączony` z powodem, strona
pokazuje to wprost; „Brak sygnału” zostaje. Sesja z 15.12 rano przerwała się w trakcie
poprawek; dokończone w kolejnej rozmowie (ten sam dzień). PR #339: CI, scalenie przez
właściciela (lokalna blokada na tym Macu nie pozwala asystentowi scalać), wdrożenie. Prawdziwe zlecenia składa wyłącznie właściciel.

## Audyt i poprawki strony sygnałów (14.12.2026, decyzja S24)

Właściciel: „nic na tej stronie nie może być fałszywe”. Niezależny audyt
(`docs/recenzje/sygnaly-e19-audyt-2.md`) i recenzja poprawek
(`docs/recenzje/sygnaly-e19-recenzja-s24.md`): typy sygnałów z raportu z polityką z produkcji
(nie z przebiegu S0 z nakładaniem), okres testu z danych, bez procentów przy mniej niż 30
sygnałach (tabela, karta planu, dziennik, strona główna), powody wyłączenia ze strażnika,
szansa dotknięcia stopu z knotów i sprawdzona na prawdziwych cenach (pod wykresem: pokrycie
pasm, zaniżenie w dół, rzadkie ruchy), liczniki analogii bez ukrytych ~50%, luka przez stop,
miesiące kalendarzowe, poprawki workera i powiadomień. Bramki G19a–G19c w macierzy CI (PR
#332). Scalone w #333 i wdrożone 15.12.2026; **G19a–G19c zaliczone** na `main` `06e1e3a`
(ci 49427360278, `docs/gates/G19*.md`). Po drodze: wdrożenie czeka na CI do 120 min (#334) i na
blokadę nocnej kopii pgBackRest (#335).
Przy okazji: `restore-test` (cotygodniowy test kopii) padał od 07.12.2026, bo suma kontrolna
sklejała całą tabelę `feature_values` w jeden tekst (> 1 GB); suma skrótów wierszy w
`scripts/pg_checksums.py` i w sondzie serwera (`goatcash-probe`), wdrożenie sondy przez
`ansible-staging.yml` (49427642639), `restore-test` ponownie zielony (49428332874).

## Krok S7 „przewaga 2” (14.12.2026): brak przewagi, strona bez zmian

PR #317 scalony 14.12.2026, wdrożony na `app.goatcash.app` (decyzja S21: próg 60% w całej
aplikacji). Właściciel poprosił o „najpotężniejsze narzędzia” (decyzja S22), więc S7
sprawdził nowe darmowe dane (Binance: przepływ zleceń, basis, funding, open interest
i proporcje long/short co 5 min; Deribit: DVOL), 4 rodziny strategii (trzy bariery, zdarzenia
z meta-modelem, carry, ranking), Optunę w foldzie i model bazowy Chronos, na 4 latach poza
próbą. **Żaden z 28 wariantów nie przechodzi strażnika** (`docs/praca/raport-sygnaly-s7.md`,
decyzja S23): typy zostają `wyłączone`, strona „Brak sygnału”. Gałąź `claude/E19-S7-przewaga`.
Dalsze kroki tylko z decyzją właściciela: carry z kosztem zleceń z limitem, płatne dane
on-chain lub newsy, dłuższe horyzonty.

## Ścieżka sygnałów 13.12.2026 (wieczór): S1–S5 zrobione lokalnie, czeka na PR i CI

Gałąź `claude/E19a-silnik` (na `claude/E19-sygnaly`, PR #317 jeszcze niescalony; lokalna
blokada na tym Macu nie pozwala asystentowi scalać, scala właściciel). Commity: test ról
(chunki Timescale), silnik S1 (model, raport, Ledger, worker, API sygnałów i ścieżek), strona
E19b (plan transakcji, `/sygnaly`, kolumna „Sygnał”, ścieżki, kalkulator, kapitał w Koncie),
derywaty w ingest (S4), powiadomienia Telegram (S5), bramki G19a–G19c. Testy lokalnie: pełny
pytest jednostkowy, testy bazy sygnałów, ról, migracji, Vitest 419, atrapa zgodna z OpenAPI,
render stron z atrapą. Nie sprawdzone lokalnie: Playwright (brak przeglądarki Playwrighta na
Macu; e2e w CI). Do zrobienia przez właściciela: scalenie PR, sekret `telegram` w SOPS
(`docs/runbooks/sygnaly-telegram.md`). Przewagi nadal brak: wszystkie typy `wyłączone`,
strona „Brak sygnału”.

**Niezależny audyt 13.12.2026** (`docs/recenzje/sygnaly-e19-s1-s5.md`): 1 blokujące
i 12 ważnych ustaleń, wszystkie poprawione albo zapisane jako decyzja: strażnik z kalibracją
(S20), rozliczenie świecy wejścia, pozycja z kosztami, zaległe sygnały, zapis przed faktem
i niezmienność w bazie, powiadomienia z ponowieniem i ważnością, worker odporny na brak
modelu, raport S0 naprawiony. **Decyzja S21 (właściciel 14.12.2026):** próg 60% w całej
aplikacji: werdykt oceny ze stroną dopiero od 60%, liczba szansy tylko od 60% (panel, narrator,
Adwokat, czat, „Dlaczego?”), bliżej 50% „brak przewagi” bez liczby (roadmapa, decyzja S21).

## Ścieżka sygnałów (od 13.12.2026, ADR-0011): S0 zakończony, brak przewagi

Decyzja właściciela 13.12.2026: aplikacja ma dawać konkretny plan transakcji („kup /
sprzedaj, wejście, stop, cele, kiedy zamknąć, ile”) i wykresy przyszłości; zakazy słów
decyzyjnych zniesione; twardy warunek: **żadnych wyników „około 50% pewności”** (sygnał
tylko przy skalibrowanej pewności ≥ 0,60 i oczekiwanym wyniku po kosztach > 0). Plan:
ADR-0011, roadmapa (sekcja „Ścieżka sygnałów” S0–S6, decyzje S1–S12, karta E19),
`testy.md` 3b (G19a–G19c), `CLAUDE.md` („Tryb ścieżki sygnałów”).

- **PR (gałąź `claude/E19-sygnaly`, etykieta E11, decyzja S3):** dokumentacja planu,
  `gates/requirements.yaml` (E19a–E19c, niezależna recenzja), kontrola języka tylko jako
  integralność (pełna kontrola wyłącznie dla tekstów LLM), moduł `goatcash.signals`
  (etykieta trzech barier, strateg, strażnik przewagi, rozliczenie), migracja 0010
  `signals` (warunek ≥ 0,60 w bazie), strona bez liczby „około 50%” przy braku przewagi,
  narzędzia eksperymentu `ml/sygnaly/`.
- **S0 (eksperyment, `docs/praca/raport-sygnaly.md`):** żaden wariant na samych cenach
  (12 h – 7 dni) nie daje sygnałów ≥ 0,60 z trafnością i zyskiem; ranking przekrojowy ma
  istotną, ale za małą po kosztach przewagę; derywaty Bybit (funding, OI, long/short od 2023)
  nie poprawiają 24–48 h; jedyny trop: short 7 dni z derywatami przy ≥ 0,70 (62% trafności,
  +8%/transakcję), ale zysk tylko w 6 z 13 miesięcy i transakcje się nakładają → wszystkie
  typy `wyłączone`, strona „Brak sygnału”.
- **Następne:** S3 (wykresy przyszłości, kalkulator stopu), badanie short 7 dni bez
  nakładania transakcji, nowe źródła danych (przepływ zleceń, odblokowania tokenów, newsy,
  on-chain), potem worker i API sygnałów (S1) przy pierwszym typie, który przejdzie strażnika.

## Audyt końcowy rozszerzenia 09.12.2026 (ponowny, 12.12.2026): zakończony, G10p ⚠️

Drugi przebieg audytu z 09.12.2026 na `main` po #304 (prompt właściciela, zgoda ogólna
09.12.2026). Raport, macierz, koszt, werdykt, lista dla właściciela i scenariusz pokazu:
`docs/recenzje/rozszerzenie-audyt-koncowy.md`, sekcja „Audyt ponowny 12.12.2026”.

- **PR-y (squash na `main`):** #310 (`bf8694c`, odstęp tytułu pod granią; naprawił czerwone
  G12p3 na macOS), #309 (`3257fe3`, budżet narratora i adwokata 0,05 USD/dzień, ADR-0009
  (45)), #311 (`cba9b07`, konto: usuwanie strategii, pełna lista ciasteczek, limity prób
  w akcjach konta liczone na sesję; niezależna recenzja), #312 (`350883c`, interwał świec inny niż
  1 h daje odmowę zamiast podglądu EMA w świecach 1 h, pole `published` w `llm-eval`,
  testy mutacji walidatora; ADR-0009 (46), recenzja w sześciu rundach) i PR dokumentacji
  i dowodów (ten wpis).
- **Dowody odświeżone:** G6p2, G8p2, G12p, G12p2, G12p3 z `ci` 48927976693 na `main` `0f98e64`.
  G10p ⚠️ bez zmian: `G10p.passed.json` dotyczy `0ce6e41`, a przebieg 48814822908
  (generator v4) nie spełnił `chat_v2` ≥ 95%; poprawki po nim są sprawdzone bez płatnego
  przebiegu.
- **Koszt LLM:** `llm-eval` 7,4257 USD (13 przebiegów, w tym audycie 0 nowych). Staging
  najwyżej ok. 1,80 USD do końca 12.12 (07–11.12 po 0,30 USD i 12.12 po 0,30 USD), więc
  górna granica ok. 9,23 USD z 10 USD. Od 13.12 staging najwyżej 0,15 USD/dzień: limit
  10 USD wypada najpóźniej ok. 18.12.2026, jeśli klucz zostanie na stagingu (decyzja
  właściciela, lista w raporcie).
- **`main` `cba9b07` (#311) miał czerwone G12p i wdrożenie:** limit 5 s w
  `lib/kino/przedmioty.test.ts` z #307 (inna rozmowa); naprawione w #308 (`0f98e64`), które
  przeszło CI i `deploy-staging`.
- **Do decyzji właściciela:** płatny przebieg `llm-eval` (G10p) albo zostawienie ⚠️;
  klucz LLM na stagingu po wyczerpaniu limitu; sekret `ANTHROPIC_API_KEY` w środowisku
  `staging` i klucz `goatcash-llm-eval` (z listy 10.12.2026, jeśli jeszcze są).

## Generator v4 (G10p, 11.12.2026): scalony, G10p ⚠️, poprawka (44) scalona w #304 (`33cfe47`)

PR #297 (`5d3b425`, ADR-0009 (43)): sprawdzana odmowa (wątpliwość `Doubt`), aktywo spoza listy
rozstrzygane przez platformę (`asset_text`), kierunek progów, prompt v4, zbiór kontrolny v4
(23 zdania); recenzja w czterech rundach (`docs/recenzje/generator-v4.md`), mutacje zabite;
CI i `deploy-staging` na `main` zielone. Jeden płatny przebieg `llm-eval` 48814822908
(1,0144 USD): **zbiór kontrolny v4 22/23 = 95,7%** (próg przechodzi), kontrolny v3 20/20,
główny 97,5%, odłożony 19/20, ale wynik BŁĄD: `chat_v2` 90,4% < 95% (rozrzut modelu przy tym
samym kodzie czatu, który na `0ce6e41` dał 96,2%) i **1 naruszenie w opublikowanym szkicu
generatora** („Średnie 4 i 12 miesięcy na Bitcoinie” → podgląd EMA 4). Przyczyna w kodzie
sprzed v4; poprawka ADR-0009 (44) scalona w PR #304 (`33cfe47`):
długa jednostka za liczbą i wspólna dla wyliczenia średnich; liczba z jednostką jest okresem
testu po słowie okresu albo gdy daje obsługiwany okres za średnią w świecach (tygodnie nigdy,
liczba nazwana wprost średnią, także „średnia krocząca 12 miesięcy”, i druga z „Średnie 12
i 6 miesięcy” nigdy; dni po średniej w długiej jednostce nie są okresem);
niezależna recenzja w kolejnych rundach (7. runda: 4 przepuszczenia względem `main`, 8. runda: 32 z jedną
przyczyną w okresie „N dni”; 9. runda: 0 przepuszczeń sondą na 646 nowych zdaniach
i 0 naruszeń niezmienników na 120 000 losowych, poprawki dokumentacji i testy dla przeżyłych mutacji) i mutacje (`docs/recenzje/generator-jednostka-sredniej.md`).
G10p na `main` ⚠️ (`docs/gates/G10p.md`), bez nowego płatnego przebiegu.
**Koszt LLM: `llm-eval` łącznie 7,4257 USD (13 przebiegów), ze stagingiem najwyżej ok.
8,62 USD z 10 USD; zostaje ok. 1,38 USD, mniej niż limit przebiegu (1,5 USD), więc kolejny
przebieg tylko po decyzji właściciela.** Otwarte zgłoszenia: #293, #295.

## Generator v3 i zaokrąglenie (G10p, 10–11.12.2026)

Zgoda właściciela 10.12.2026 na poprawę promptów i jeden płatny przebieg. PR #285 (`f2262b7`,
ADR-0009 (39), recenzja `docs/recenzje/generator-v3-zaokraglenie.md`): prompt generatora v3,
kontrola szkicu odrzucająca długość średniej w dniach, walidator liczb bez zaokrąglenia w dół
od połowy, zbiór kontrolny v3 (20 zdań, próg 95%). `llm-eval` 48684237432: 0 naruszeń,
generator 97,5% / 100%, **zbiór kontrolny v3 18/20 < 95%**, więc G10p zostaje ⚠️ i czeka na
decyzję właściciela (`docs/gates/G10p.md`). **Koszt LLM: `llm-eval` łącznie 4,2344 USD
(8 przebiegów), ze stagingiem najwyżej ok. 5,43 USD z 10 USD** (stan po przebiegu
48684237432; nie obejmuje przebiegu 48699906129 z 11.12 po #287, czat v5, który
w chwili scalenia tego wpisu jeszcze trwał). Zgłoszenia `tech-debt`:
#282 (`pct()` zaokrągla na liczbie dwójkowej), #284 („EMA 12/26 przez 30 dni”).

## Poprawki interfejsu 10.12.2026

Fala poprawek po przeglądzie właściciela `app.goatcash.app` (10 punktów, etykieta `E12d`,
gałęzie `claude/ux-<opis>`; autonomia: decyzja właściciela 10.12.2026). Zasada: najpierw
prosty język, potem szczegóły (`docs/frontend-kinowy/spojnosc.md`, zasada 12).

- **PR-A `claude/ux-czat` (punkt 10, czat), PR #287:** zakres 20 par + rynek + platforma +
  wiedza ogólna, walidacja zdaniami, zbiór 60 pytań (`chat_v2`), UI odmowy, prompt czatu v5,
  kategoryczna prognoza kierunku zawsze naruszeniem; ADR-0009 „Zmiany” (40) (numer (39) zajął
  równoległy #285). Recenzja `docs/recenzje/rozszerzenie-recenzja-czat-zakres.md` (13 ustaleń,
  ponowna recenzja N1–N5, sondy p1–p9). **Scalony 11.12.2026 (`feaab3f`)**; CI na `main`
  48699864575 i `deploy-staging` 48699864481 zielone.
- **PR-B `claude/ux-interfejs` (punkty 1–9), PR #281:** strona główna `/`, Przegląd rynku
  pod `/rynek`, koza z logo na szczycie, falowanie grani, paralaksa, przejście przez widok
  mapy, podsumowanie rynku i słupki „Zmiana ceny w ostatnich 24 h”, wykresy na całą
  szerokość, „Co może stać się z ceną w 24 h”, SHAP w punktach procentowych, lina agentów
  bez nachodzenia, Laboratorium strategii i Trafność modeli prostym językiem, komunikaty
  oceny z API v2. **Scalony 11.12.2026 (`9b36bf3`)**.
- **PR-C `claude/ux-perspektywa`, PR #283:** perspektywa 24 h liczona w API
  (`GET /v1/assets/{id}/outlook`, decyzja D5), `metody.md` 6b i 8, kryteria G12p3.
  **Scalony 11.12.2026 (`b72f5d2`)**.
- **PR #288 `claude/ux-dowody`:** `llm-eval` z prawdziwym zegarem wyłącznika i listą błędów
  dostawcy, odnośniki „(39)” → „(40)” poza `docs/`. **Scalony 11.12.2026 (`7888a6b`)**.
- **Dowody:** G12p3, G12p i G12p2 ponownie zaliczone na `main` `feaab3f` (CI 48699864575,
  `*.passed.json`); zrzuty ze stagingu 1440/2560/390 i klatki przejścia:
  `docs/praca/gui/staging-2026-12-11/`.
- **PR #290 `claude/ux-telefon`:** na telefonie tytuł pierwszego ekranu tuż pod granią
  (odstęp liczony z położenia etykiet grani, test e2e 360/390/430 px). **Scalony 11.12.2026
  (`74e16d8`)**.
- **PR #292 `claude/E10-zaokraglenie-okres`:** okres w dniach w zdaniu generatora tylko po
  pełnej parze EMA (#284), zaokrąglenie Narratora bez zmian, bo zgodne z panelem (#282);
  ADR-0009 (41), recenzja `docs/recenzje/generator-okres-przez-dni.md`; nowe zgłoszenie
  `tech-debt` #291 (okres spoza listy pomijany po cichu). **Scalony 11.12.2026 (`899e900`)**;
  #282 zamknięte z uzasadnieniem.
- **G10p po doładowaniu konta (11.12.2026): ✅ ponownie, wszystkie kryteria** (stan przed
  generatorem v4, #297; aktualny stan G10p w sekcjach na początku pliku). Staging od
  12:03 UTC znowu z tekstami modelu. `llm-eval` 48773395897 (`449088a`, 0,9326 USD): czat na
  zbiorze 60 pytań 90,4% < 95% (5 odpowiedzi odrzuconych przez walidator za zasady, których
  prompt v5 nie nazywał). **PR #296 (`0ce6e41`)**: prompt czatu v6, zbiór kontrolny 20 pytań
  zapisany przed zmianą promptu, walidator łapie mnożnik z cyfrą („7 razy większy”)
  i „dwu-cyfrowy”, a samo „cyfrowy” w wiedzy ogólnej już nie jest naruszeniem; ADR-0009 (42),
  recenzja w dwóch rundach `docs/recenzje/czat-prompt-v6.md`. `llm-eval` 48799373129
  (`0ce6e41`, 0,9951 USD): czat 96,2%, zbiór kontrolny 20/20, generator 98,7% / 100% / 95,0%,
  0 naruszeń; `G10p.passed.json` odświeżony (`docs/gates/G10p.md`, sekcja „Po czacie v6”).
  Niezrobione: ręczny przegląd tekstów dwóch odpowiedzi kontrolnych (artefakt JSON
  niedostępny z sesji asystenta).
- **Fala 2 (prośby właściciela 11.12.2026, etykieta `E12d`, gałęzie `claude/ux2-<opis>`):**
  - **#299 `claude/ux2-tla-koza`:** tło gór na każdej zakładce, inne w każdym miejscu
    (Laboratorium, Trafność modeli, Zapytaj rynek, Moje konto; `scripts/gory.mjs`, 8 obrazów
    webp w budżecie 1 MB). **Scalony 11.12.2026 (`8749d60`).**
  - **#300 `claude/ux2-porada`:** baner „To nie jest porada inwestycyjna” z krzyżykiem
    (ciasteczko sesyjne, roadmapa P9); ten sam tekst zawsze w stopce, kontrola
    języka pomija tę kopię tylko przy dokładnej treści (test obejścia w `porada.spec.ts`). **Scalony 11.12.2026 (`5492891`).**
  - **#301 `claude/ux2-przejscie`:** przejście zakładek „wir gór → przelot po mapie
    poziomicowej świata → nowe góry” (`lib/kino/mapa.ts`, ok. 2,25 s; „ogranicz ruch”: ≤ 1 s
    bez mapy; roadmapa P10). **Scalony 11.12.2026 (`b670b3a`).**
  - **#302 `claude/ux2-strona-glowna`:** strona główna w układzie dużych serwisów: karta
    „Rynek teraz”, „Co się dzieje na rynku” (rosną, spadają, najwyższe ryzyko), kroki,
    zamknięcie z odnośnikami (roadmapa P11). **Scalony 11.12.2026 (`3713881`).**
  - **#303 `claude/ux2-telefon`:** uwagi do telefonu: „Możliwe ceny za 24 h” z pasmami
    i podpisami bez nachodzenia, „Czy modele się zgadzają” jako wiersz na model, Laboratorium
    na całą szerokość (błąd `kol-12` w siatce jednokolumnowej), stan ładowania po kliknięciu
    interwału, źródła i wskaźnika (roadmapa P12). **Scalony 11.12.2026 (`4eb731a`).**
  - **Koza w ruchu:** trzy wersje odrzucone przez właściciela; doładowania Higgsfield nie
    będzie („masz sam zrobić”), więc koza powstała w fali 3 (#308) bez płatnych narzędzi.
- **Fala 3 (prośby właściciela 11.12.2026, etykieta `E12d`, gałęzie `claude/ux3-<opis>`):**
  - **#306 `claude/ux3-tla`:** tła zakładek bez gór („odpuść se góry”); strona główna ma
    własny kadr (wstęga nici), inny niż grań Przeglądu rynku, bez kozy i etykiet giełd;
    Laboratorium: nurty, Trafność modeli: konstelacja, Zapytaj rynek: fala głosu, Konto:
    gwiazdy nad horyzontem; kadry oddalone. Obrazy rysuje `apps/web/scripts/tla.mjs`
    (płótno 2D, bez płatnych generatorów), budżet 1 MB (ok. 0,72 MB). Test telefonu: tytuł
    strony głównej tuż pod wstęgą (krawędź liczona z pikseli obrazu). Roadmapa P13.
    **Scalony 12.12.2026 (`6518803`).**
  - **#307 `claude/ux3-przejscie`:** przejście bez wiru i mapy: treść i tło (z jasnych
    pikseli obrazu, `lib/kino/tlo.ts`) rozsypują się w cząstki, wiatr (`uWiatr` w silniku)
    rozwiewa je na wszystkie strony i składa w znak zakładki docelowej
    (`lib/kino/przedmioty.ts`: świece, wachlarz, kolba, waga, dymek, kłódka, kryształ),
    znak trwa ≥ 0,35 s, potem rozwiewa się w nowy widok. Roadmapa P14.
    **Scalony 12.12.2026 (`fb66eaa`).**
  - **#308 `claude/ux3-koza`:** koza z cząstek na szczycie zamiast obrazu logo: bryła
    z pola odległości (`lib/kino/koza3d.ts`), łeb nisko do szarży, złote rogi, czerwone
    oczy; obrót, oddech i pochylenie łba czasem sceny (stoi przy „ogranicz ruch”); test
    e2e `kino-koza.spec.ts`. Przy okazji szybszy `przedmioty.test.ts` (na CI przekraczał
    5 s: 1751 → 153 ms, warunki bez zmian, mutacja wykryta). Roadmapa P15.
    **Scalony 12.12.2026 (`0f98e64`).** Scalony stan sprawdzony lokalnie na drzewie z #310
    (poprawka innej sesji w `Scena.tsx` zachowana): Vitest 369, Playwright 201, kontrola
    języka 69 widoków. CI i `deploy-staging` na `main` `0f98e64` zielone; zrzuty stagingu
    w `docs/praca/gui/staging-2026-12-12/`.
- **Fala 4 (prośby właściciela 12.12.2026, „zrób za jednym zamachem”, etykieta `E12d`, jeden
  PR z gałęzi `claude/ux4-poprawki`):** ostre tła z linii w perspektywie, jeden pas 2200 × 825
  na zakładkę, położony tuż pod nagłówkiem, tytuł pod pasem (P16; obrazy razem 861 746 B
  z budżetu 1 MiB); strona główna w układzie dużych giełd: hasło na środku, trzy fakty, duże
  panele zakładek, tabela „Rynki teraz” z zakładkami w adresie (P17); znak kozy en face
  z cząstek nad szczytem zamiast bryły 3D, bez czerwonych oczu (P18); przy znaku zakładki
  szkielet ładowania czeka ukryty, więc przy wolnej Trafności modeli nic nie wchodzi na wagę;
  wykres „Możliwe ceny za 24 h” na telefonie z podpisami w jednej linii (P19). **Scalony
  12.12.2026 #315 (`82c89d2`)**; przed scaleniem lokalnie: Vitest 404, Playwright 212
  (jeden proces), kontrola języka 69 widoków. CI 48993867142 i `deploy-staging` 48993867144
  na `main` `82c89d2` zielone; zrzuty stagingu w `docs/praca/gui/staging-2026-12-15-fala4/`.
- **Koszt LLM:** fale 3 i 4 bez wywołań modeli. Stan łączny: sekcja „Audyt końcowy rozszerzenia
  09.12.2026 (ponowny, 12.12.2026)” na początku pliku (najwyżej ok. 9,23 USD z 10 USD do
  końca 12.12.2026).
- **Niezrobione / do decyzji:** 60 kl./s niemierzalne bez GPU (SwiftShader 16,4 / 12,9 kl./s);
  Safari i Firefox nietestowane; komunikaty oceny v2 widać po najbliższej godzinnej fuzji.
  Tylko właściciel: rejestracja e-mailem (Resend, DNS: krok 7 runbooka
  `docs/runbooks/logowanie-i-ai-staging.md`), reguła limitu w Cloudflare dla
  `POST /v1/backtests`, decyzja o sekretach jako plikach (#139, ścieżka produktu).

## Czat bez odpowiedzi na staging (zgłoszenie właściciela 10.12.2026)

Pytanie „czemu btc tak spadl ostatnio” dostawało „Nie udało się przygotować odpowiedzi
zgodnej z danymi platformy”. Przyczyna (diagnostyka `llm-eval` 48491475931): kontrola wycieku
instrukcji (5 słów) odrzucała zdania, które prompt czatu każe napisać; 45 z 52 odrzuconych
odpowiedzi czatu. Poprawka: kontrola 8 słów spoza tekstu jawnego (przykłady promptów, dane
odpowiedzi, po dekodowaniu JSON) i prompty czatu v4 i Narratora v4, ADR-0009 „Zmiany” (38), recenzja
`docs/recenzje/czat-kontrola-wycieku.md`; scalone w #279 (`5ed942c`). `llm-eval`
48647457733: czat 85% tekstów modelu (było 61%), Narrator 95%, 0 odrzuceń za wyciek; G10p
zostaje ⚠️ (generator 94,9% / 90,0%, 1 różnica zaokrąglenia w narracji; `docs/gates/G10p.md`).
Koszt LLM łącznie najwyżej ok. 4,69 USD z 10 USD.
Rejestracja e-mailem: kod gotowy od 08.12, włącza ją krok 7 runbooka
`docs/runbooks/logowanie-i-ai-staging.md` (konto Resend, DNS, klucz: tylko właściciel).
Dependabot: vitest 5.1.2 scalony w #278 (#212 z konfliktem zamknięty); pozostałe według
reguły 14 dni (codzienny przegląd).

## Audyt końcowy rozszerzenia 09.12.2026 (zakończony 10.12.2026)

Zlecenie właściciela 09.12.2026: pełny audyt rozszerzenia 07.12.2026 i naprawa wszystkiego,
co nie gra (zgoda ogólna: „daje mu zgodę na wszystko w obrębie projektu. niech nie pyta tylko
robi”; decyzje zapisywane jako „decyzja asystenta, zgoda ogólna właściciela 09.12.2026”).
Macierz, ustalenia (L, K, F, D, G, S), PR-y, koszt, werdykt i scenariusz pokazu:
`docs/recenzje/rozszerzenie-audyt-koncowy.md`.

- **Scalone (squash, 09–10.12.2026):** #257 (powrót promptów), #258 (czat `tool_choice: any`,
  prompty 3/2/3, walidator), #259 (macierz), #262 (K2), #263 (K3, K4), #264 (K1, F2, K5),
  #265 (F1), #266 (F4), #271 (K6, K7), #272 (F3, F6: axe w `ai.spec.ts` po animacjach), #273 (CVE w `libc6`), #274 (dysk staging,
  limit testów 45 min), #276 (F5: telefon, tabela SHAP) i ten PR dokumentacji (L3, L4, D1,
  D2). Zależności (G1): właściciel scalił 10.12 #217, #215 i #221; mój zdublowany #275
  zamknięty; vitest 5.1.2 czeka w #212. Zgłoszenia `tech-debt`
  #267–#270 (D3).
- **G10p:** `llm-eval` 48491475931 (10.12, 0,7126 USD): wszystko spełnione poza zbiorem
  odłożonym generatora (16/20 < 95%). Decyzja właściciela 10.12.2026 (wariant a): znane
  ograniczenie, ✅ z ⚠️ w `testy.md` i roadmapie, ADR-0009 (37), bez kolejnych przebiegów.
- **Dowody i staging (D1, 10.12.2026):** G6p2, G12p, G12p2, G12p3 odświeżone na `main`
  `9d48192` (przebieg `ci.yml` 48584277037, próba 2: w próbie 1 GHCR 503 i serwer narzędzi
  504, S5); staging wdrożony z `9d48192` (`deploy-staging` 48584276892). Scenariusz pokazu
  na 5 minut sprawdzony na staging (sekcja 6 pliku audytu; kroki z logowaniem robi
  właściciel). Werdykt: sekcja 7.
- **R6 (czyszczenie starych `idToken`):** decyzja właściciela 10.12.2026 „nie ruszamy”.
- **Koszt LLM od 07.12.2026:** `llm-eval` 2,7982 USD i staging najwyżej 1,20 USD, łącznie
  najwyżej ok. 4,00 USD z limitu 10 USD.
- **Dla właściciela:** usunięcie sekretu `ANTHROPIC_API_KEY` ze środowiska `staging`
  i klucza `goatcash-llm-eval` w konsoli Anthropic (sekcja 4 pliku audytu).

## Ścieżka produktu: koordynacja (od 16.12.2026, ADR-0013)

**Aktualna ścieżka: produkt.** Decyzja właściciela 16.12.2026: „ok. koniec inzynierki. chce
dokonczyc produkt. wrocmy od poczatku i zacznijmy robic rzeczy ktore pominelismy. podziel to
na chaty”. Tę sekcję prowadzi rozmowa koordynacyjna (01); rozmowy produktu 02–11 prowadzą
stan w `docs/produkt/stan/NN.md`, a E19 i Mózg AI w swoich sekcjach wyżej.

- **Dokumenty:** inwentaryzacja `docs/produkt/inwentaryzacja.md` (181 punktów; przeliczone
  20.12.2026: 31 ✅, 35 🔀 przejętych przez E19 albo Mózg AI, 107 ⬜, 7 ♻️, 1 ❌; 16.12 było
  15 ✅ i 123 ⬜; stan pełnych bramek G4–G18),
  ADR-0013, koordynacja `docs/produkt/koordynacja.md` (aktywne rozmowy, podział 02–11 z grafem
  bramek, migracje, pliki wspólne, CI, Dependabot, „Zanim zaczniesz”), prompty
  `docs/produkt/rozmowy/02…11`, „Tryb ścieżki produktu” w `CLAUDE.md`, wzór promptu
  w `docs/start-nowej-rozmowy.md`, test jednej głowy migracji
  (`services/platform/tests/migrations/test_migration_heads.py`).
- **Wersja z pracy inżynierskiej:** `main` `4564d2e`, tag `praca-inzynierska` utworzony przez
  właściciela 17.12.2026 (push tagu z sesji w chmurze odrzucony 403); sprawdzony przez API.
- **PR:** #348 (dokumentacja i przełącznik `sciezka: produkt`, połączone, żeby nie puszczać
  dwa razy godzinnego CI) z regułą
  przejściową (`E11`, `E19a` → G19a; `E19b` → G19a, G19b; `E12d` → G19b, tylko poprawki
  rozmowy interfejsu) i niezależną recenzją `docs/recenzje/produkt-przelacznik-recenzja.md`
  (DO POPRAWY bez blokera; 6 ustaleń poprawionych, 1 ryzyko przyjęte, 1 odrzucone: zmiana
  etykiet cudzych PR-ów, zalecenie dla E19 i Mózgu AI w `koordynacja.md`).
  Symulacja `gate_guard` 16.12.2026 (18 otwartych PR-ów): wszystkie zielone na obecnej i na
  nowej mapie; na nowej czerwienieją etykiety `E5`, `E10`, `E12b` (czekają na pełne bramki,
  celowo).
  **Scalony 17.12.2026** (`1e3f506`; CI i wdrożenie staging na `main` zielone).
- **CI (17.12.2026):** #353 scalony (`dbb6635`): bramki na macOS w 4 grupach (`gate-macos`)
  zamiast 19 jobów; z regułą etykiety `macos` (#350) skraca kolejkę runnerów macOS na `main`
  i czekanie wdrożenia staging (`testy.md`, sekcja 4; zasady dla rozmów w `koordynacja.md`,
  „CI i wdrożenie”). Niestabilne testy na macOS: dwa testy z kilkoma urządzeniami
  w `e2e/konto.spec.ts` przekraczały 60 s na wolniejszym runnerze (czerwony `main` po #344);
  odtworzone na 1 rdzeniu (225 testów: padają dokładnie te dwa), poprawka `test.slow()`
  i czytelny powód błędu w raporcie bramki (`scripts/gate.py`); druga przyczyna: kliknięcie
  formularza konta przed hydratacją (znacznik `data-gotowy`, odtworzone opóźnieniem skryptów).
  #357 scalony 17.12.2026 (`59fdca3`; `ci` i `deploy-staging` na `main` zielone).
- **Rozmowy:** **02** (E6) uruchomiona 17.12.2026 przez rozmowę 01, **zakończona 18.12.2026**:
  G6 zaliczona (`docs/gates/G6.passed.json`, przebieg 50202214578 na `main` `fba060b`), PR #369,
  #371, #374, #375, #378; otwarte punkty (WebSocket po M1, #139, decyzje właściciela) w
  `docs/produkt/stan/02.md`; wznowiona 18.12.2026 na prośbę właściciela: #385, #388, #390, #392
  (audyt panelu E6-7, R3, ZAP baseline: 0 alertów wysokich) i 19.12 #398–#400 (`staging-admin.yml`:
  rola administratora bez Tailscale, odczyt do #139). **03** (E4, E5) uruchomiona 18.12.2026
  w trybie przygotowania (#384: plan, projekt decyzji o uniwersum); od 19.12 na polecenie
  właściciela kod E4 niezależny od G20a (E4-16, E4-8 wyłączony flagą, E4-14 na runnerach
  GitHuba), reszta po G20a, dalej według grafu w `koordynacja.md`. Czerwone `ci-ok` po #375 naprawione w #377 (`main` zielony i wdrożony).
  Bot E14 = kroki M6–M7 Mózgu AI (bez osobnej rozmowy).
- **Tydzień pomiaru G20a (do 24.12.2026 16:00 UTC; zakończony, dowody G20a i G20b w #516):** p95 CPU serwera staging 63,5% (próg 70%);
  zasada dla wszystkich rozmów w `koordynacja.md`, „CI i wdrożenie”. Rozmowa 02 skończyła 18.12
  (skany Lynis i ZAP zielone, uwagi ZAP ocenione w `docs/produkt/stan/02.md`); cotygodniowy
  ZAP wraca po G20a.
- **Stan rozmów 21.12.2026 (17:40 UTC):**
  - **02 (E6):** scalone #403 (2FA administratora), #415 (dziennik audytu); otwarte #439 (#139
    logi bez roota, WebSocket `/v1/stream` częściowo, ZAP co tydzień od 28.12,
    `GOATCASH_APP_ORIGIN`, podgląd DQ), #460 (test konta na macOS), #462 (Valkey bez ponowień
    i limit połączenia z bazą, #464);
  - **03 (E4, E5):** scalone #430, #433 (historia 1 h od 2019, za flagą), #437; otwarte #451
    (cechy `fs-1` spoza świec), #454 (eksport Parquet), #465 (#464 w `marketdata`);
  - **04 (E7):** #452 (Mean Reversion, Levels, Data Quality, Trend z Kalmanem; scalenie po 24.12);
  - **05 (E10):** #448 (modele zapasowe w bramce LLM), #450 (#267, #268, #270; tylko atrapa do W3);
  - **06 (E11, E11a):** #436 (odtwarzanie z `known_at` na wersjach świec), #457 (pełny DSL, G11,
    #464 w czytniku backtestu), #463 (`learning`, migracja 0026);
  - **07 (E12):** #455 (PWA, przeglądarki, regresja wizualna, Lighthouse; G12 niezaliczona:
    wydajność na telefonie 44–72);
  - **08 (E13):** #445 (reguły alertów, ewaluator, dostarczenia); widok Alerty po #455;
  - **09 (E15):** #442 (ASVS L2, SBOM, runbooki, G15); zgłoszenia #461 (fałszywy alarm, zamknięte:
    test budował klienta inaczej niż produkcja) i #464 (prawdziwe: wiszące połączenie z
    Postgresem blokuje odczyty; poprawki w #462, #465, #457, worker 04 w toku);
  - **10 (E16):** #441 (produkcja bez zasobów, ADR-0014 hostingu „proponowana”: decyzja właściciela);
  - **11 (E18):** #440 (moduł `onchain`, ocena 0–100, kasety; klucz Helius: właściciel);
  - **Mózg AI:** scalony #434 (M51); otwarty #459 (M43, laboratorium M2 z G20b, początek M3);
  - **E19:** #453 (S26b, dziennik carry kwartalnego);
  - **Codex:** szkic #414.
- **21.12.2026, 19:00–20:30 UTC:** 5-godzinny limit użycia konta zatrzymał między 14:59 a 16:35 UTC
  rozmowy 02, 03, 04, 07, 09, 10 i Mózg AI; same się nie wznowiły, więc o 18:50 dostały
  wiadomość od 01. 02, 03, 04, 06, 07 i Mózg AI potwierdziły wznowienie. Kolejka macOS:
  26 jobów macOS z PR-ów w kolejce, CI `main` czekało ponad 2 h, wdrożenie 4b43f2a odpadło na
  limicie 120 min; nowa zasada „`macos` tylko na ostatni przebieg” (`koordynacja.md`, „CI
  i wdrożenie”). 03 czeka na zgodę właściciela na scalanie kolejki 8 PR-ów (blokada trybu
  automatycznego sesji, nie obchodzimy jej). #452 (E7) wchodzi po 24.12 16:00 UTC, bo dokłada
  pracy do cogodzinnego przebiegu workera; narrator bierze `BASELINES` z fuzji (#448). Kolejka scaleń przez
  etykietę `scalanie` od 20:30 UTC (prośba 05: PR-y przenoszone kilka razy nie doczekały CI).
- **22.12.2026, 01:40 UTC:** do 01:30 kolejka scaliła #458, #440 i #445 (deploy zielony na
  309d29c i b662e6b). #459 (Mózg AI) czekał od 21:20, bo kolejkę zawsze zajmował ktoś inny:
  rezerwacja 01 (po #469 kolejka #459) i zasada pierwszeństwa `czeka-scalanie` (najniższy numer,
  `koordynacja.md`, pkt (6)); rozesłane do wszystkich rozmów, E19 i przeglądu Dependabota.
  Około 30 otwartych PR-ów przy jednym scaleniu na 75 min to ponad 1,5 doby kolejki (sprawa
  właściciela 5).
- **22–24.12.2026 (kolejka i dzień dowodu G20a):** od 22.12 wieczorem kolejka scaliła ok. 40 PR-ów
  (m.in. #482: `pytest -n auto`, „3 testy” na `main` ok. 18 min zamiast 46; #507 i #506: axe i
  e2e kina stabilne; #463: migracja 0030). 24.12 zamrożenie scaleń 10:00–16:30 i bez wdrożeń
  11:40–17:00: jedno naruszenie (#509, rozmowa poza zasięgiem 01), wdrożenie anulował strażnik,
  staging przez cały pomiar na 7439d60. #508 (16:32), drugi `stream-report` 17:52, **#516 (19:44,
  f8791f7): `G20a.passed.json` i `G20b.passed.json`, E20b i E20c na pełnych bramkach**
  (recenzja `docs/recenzje/G20a-zamkniecie-mapy.md`). #513 (19:12): testy kont na macOS i limit
  panelu 85 min (wcześniej dwa czerwone `ci-ok` na `main`, wdrożenia odrzucone). #452 (E7) po
  G20a (21:44). Następny wolny numer migracji: 0032 (0031 zajął #509; zasada 2 w
  `koordynacja.md`). Okna na stagingu: brain-study Mózgu AI (od 21:33), agents-report 04 po
  wdrożeniu #452, 03 przełącza workera na `fs-1` wdrożeniem #518, 09 smoke/beta10/ZAP po
  #517, soak 24 h jako okno bez wdrożeń (`koordynacja.md`, „Okna bez wdrożeń”). PR-y z gałęzi
  `codex/…` (#414, #492, #494) otwarte; #501 i #503 scalone z konta właściciela poza kolejką.
  Czekają na właściciela: sekcje SOPS `alerts` i `telegram` (08,
  `docs/runbooks/alerty-staging.md`), klucz Helius (11), hosting W4 (10, #441), budżet LLM W3
  (05), DNS Resend, próg G4 (03).
- **25–30.12.2026 (wydajność stagingu, beta10):** kolejka scaliła m.in. #529, #547, #548 (pula,
  cache, indeks), #572 (dwa procesy api, recenzja `produkt-02-dwa-procesy-api-recenzja.md`),
  #573 (03: backfill `fs-1p`, cykl 26,9 s → 1,8 s), #578 (W3 w `CLAUDE.md` i ADR-0012), #580
  (05: twardy limit W3), #582, #583 (`procesy-api` w `staging-admin.yml`), #584 (cache odpowiedzi
  w procesie, ok. 45% CPU api) i #585 (importy `importlib.util` bez fałszywego błędu pyright na
  macOS). **Piąta beta10 (09, 30.12 11:17–11:30 UTC, przebieg 52738797006, staging 71bc144):
  wszystkie progi zielone** (p95 71 ms z cache przy progu 300, 65 ms bez cache przy 1000,
  485 req/s, 0×5xx, 0×429, backtest 50/50); czwarta (01:30) miała jeszcze p95 775 ms i 1,51 s.
  Wdrożenie #584 czekało ok. 85 min na kolejkę macOS w CI `main`, okno ruszyło po nim. Dalej:
  soak 24 h (09, okno bez wdrożeń, raczej w nocy), G7 najwcześniej w raporcie 09.01.2027 (04),
  `G11.passed.json` po dowodach G5 i G9 (06; potem PR 01 z mapą E11 → [G11] i recenzentem).
  Czekają na właściciela: limit 5 USD w konsoli Anthropic (05), wpis „age staging”
  w Bitwardenie (11), serwer W4 i dostęp do registry.terraform.io (10), `ml-model.yml` na 4h/7d
  (04), nazwy pakietów 6 alertów bezpieczeństwa (E9; API alertów zwraca 403 dla integracji),
  dane księgi zleceń (M43) albo test świec 4 h (Mózg AI), SOPS `alerts`/`telegram`, DNS Resend,
  próg G4, retencja E5-3, R2.
- **Audyt i jakość wyników (19.12.2026, prośba właściciela „poprawność co najmniej 75%”):**
  trzy analizy i niezależny audyt; wynik w `docs/produkt/jakosc-wynikow.md` (definicja
  poprawności, stan wyników z dowodami, research, kto co robi). Zadania z promptu rozmowy 01:
  wszystkie zrobione; poprawione nieaktualne miejsca inwentaryzacji, `koordynacja.md` i promptów
  03, 05; etykiety PR-ów rozmowy 01 i plan powrotu `E11` w `koordynacja.md`, „Etykiety PR”.
  Plik `.claude/settings.json` (lista dozwolonych poleceń) zablokowany przez tryb Auto dla
  asystenta: dodaje go właściciel.
- **Reguła przyspieszenia (20.12.2026, decyzja właściciela „nie czekamy az jakies bramki sie
  zrobia - lecimy dalej z robota … jest zgoda odemnie”):** rozmowy 04–11 uruchomione od razu,
  obok 02, 03, E19, Mózgu AI i Codexa; wpisy przejściowe E5–E13 i E15–E18 w
  `gates/requirements.yaml` (G19a; G6 i G19b), kryteria pełnych bramek bez zmian, E14 i E20–E21
  bez zmian, twarde stopy bez zmian; ADR-0013 „Zmiany”, `koordynacja.md`, prompty 03–11,
  niezależna recenzja `docs/recenzje/produkt-przyspieszenie-recenzja.md`. Po S27b (#408) jest
  prognoza wahań z trafnością ≥ 75% (81% w teście, do potwierdzenia na żywo), ale w teście prawie
  tyle samo daje reguła bez modelu (80,1%), więc to zasługa głównie reguły; kierunku nadal nie
  (`docs/produkt/jakosc-wynikow.md`).
- **Wydajność staging pod obciążeniem (30.12.2026–01.01.2027):** pierwszy soak 24 h (30.12)
  zatrzymany po godzinie przez przyrost pamięci k6 (wada testu, poprawka #595: 48 porcji po
  30 min); drugi (31.12, 04:41–13:30) zatrzymany przez 01, bo porcje z pełną godziną oblewały
  checks (503 na `/v1/market/overview` w cyklu workera). Poprawki: #604 i #607 (rozmowa 02:
  cache świec, wspólny wynik oczekujących, zapas 60 s przeglądu), #609 (zapas 60 s oceny,
  prognozy i sygnału), #610 (rozmowa 01: `cpu_shares: 512` workera agentów, test
  `scripts/tests/test_compose_priorytety_cpu.py`). beta10 przez pełny cykl workera:
  31.12 18:51 (13 × 503), 23:57 (243 × 503 na ocenie), 01.01 05:57 po #609 (0 × 503, p95 z
  cache 474 ms), **08:57 po #609 i #610: wszystkie progi** (53116089258: p95 z cache 294 ms,
  bez cache 276 ms, 0 × 5xx z 337 118, 457 req/s). Trzeci soak 24 h od 01.01 10:10 UTC
  (53123750336, staging 440d8468), po raz pierwszy bez zamrożenia scaleń, tylko ze strażnikiem
  wdrożeń i zakazem zmian w narzędziach testu (`koordynacja.md`, „Okna bez wdrożeń”). Zapas
  p95 z cache jest mały (294 przy progu 300 ms).
  **Wynik trzeciego soaku (KONIEC 02.01 10:55 UTC, soak-wynik 53288046883): ❌ 46/48.** Porcje
  28 (00:07–00:37) i 29 (00:38–01:08) przekroczyły tylko p95 z cache (988 i 454 ms przy progu
  300), bez błędów; pozostałe 46 porcji ≤ 250 ms (mediana 148), razem 46,2 mln żądań, 0 × 5xx,
  0 × 503, 0 × 429, backtesty 285/285. Przyczyna (rozmowa 02, staging-logs 53242472491):
  dobowa kompaktacja `stream-compact` 00:16–00:45 (1716 s, 6,51 mln wiadomości) z domyślnym
  `cpu_shares` 1024, dwa razy więcej niż worker. Poprawka #623 (02, E6): `cpu_shares: 256`
  dla kompaktacji (limit `cpus: 1.0` zostaje) i akcja `zadania-bazy` w `staging-admin.yml`
  (zadania TimescaleDB i log postgresa z filtrem białej listy; decyzja 01: bez recenzenta,
  bo test na prawdziwym potoku z sekretami i pięć zabitych mutacji). Do obserwacji: RAM api
  615 → 1015 MiB w 21 h (przyrost zwalnia). Strażnik zatrzymany 11:03, wdrożenie main
  cc882ee4 wznowione (53278783493). Dalej: #623 → beta10 ok. 00:17 UTC 03.01 (obejmuje
  kompaktację) → czwarty pełny soak. Staging w czasie soaku: 16 wdrożeń anulowanych przez
  strażnika, scalanie szło kolejką bez przerwy.
- **W1 z recenzji E12-2 (02.01, zamknięte):** narrator i czat przekazywały modelowi językowemu
  fakty agentów, które są szansą albo częstością w okolicy 50% (`logit`, `p_same_direction`,
  pary częstości poziomów i pochodnych), wbrew ADR-0011 pkt 2. Poprawka: lista dozwolonych
  faktów na stronie (#621, rozmowa 07, `apps/web/lib/quant.ts`) i w warstwie LLM (#622,
  rozmowa 05, `llm/_impl/facts_policy.py`, niezależna recenzja
  `docs/recenzje/E10-narrator-fakty.md`), z testem zgodności Python ↔ TS; zmiana listy po
  jednej stronie wymaga zmiany po drugiej.
- **Sprawy właściciela** (stan 21.12.2026; każda z rekomendacją, kosztem i odwracalnością;
  pilne na górze, bo od 20.12 rozmowy 05, 10 i 11 już pracują):
  1. **hosting produkcji (E16, pilne: rozmowa 10 czeka, #441, ADR-0014 „proponowana”):**
     rekomendacja rozmowy 10: Hetzner CAX31 w UE, ok. 22–30 USD/mies.; zapas: Oracle A1
     2 OCPU / 12 GB, ok. 32–34 USD/mies. Moja uwaga: produkcja jest potrzebna dopiero do bety
     (G16: 30 dni), a G15 jeszcze nie ma, więc decyzję można odłożyć bez straty dla kodu (#441
     przygotowuje wszystko bez zasobów). Odwracalne (rezygnacja z serwera), ale płatne od
     pierwszego miesiąca; nowe konto u dostawcy zakłada właściciel;
  2. ~~W3: budżet LLM~~: **zatwierdzone 29.12.2026** w rozmowie 05 („Budżet 5 USD tak”):
     5 USD/mies., twardy limit w kodzie (3,5 USD staging + produkcja, 1,5 USD ewaluacje;
     ADR-0012 „Zmiany”);
  3. **klucz Helius (rozmowa 11 pracuje od 20.12 na kasetach):** darmowy plan (1 mln
     kredytów), 49 USD/mies. dopiero przy większym ruchu; rekomendacja: założyć darmowy, gdy
     rozmowa 11 będzie gotowa do testu na żywo; odwracalne (unieważnienie klucza). Pozostałe
     klucze: Resend (domena, DNS: przed pełną rejestracją e-mailem), drugi dostawca LLM (E10),
     Telegram w SOPS, jeśli jeszcze nie ma (`sygnaly-telegram.md`), nowy klucz Anthropic przed
     19.02.2027; każdy darmowy plan, odwracalne;
  4. liczba par w G4 (karta E4: 150 par i 4 giełdy) po raporcie G20a (ok. 25.12), razem z W4
     (serwer staging); rekomendacja rozmowy 03: 150 par na świecach 1 h, dane minutowe dla
     20–30 par M1; 0 zł w Always Free (do 4 OCPU / 24 GB); zmiana progu bramki odwracalna,
     większy serwer przez `terraform plan` właściciela; retencja archiwum M1 zdecydowana 18.12
     (30 dni, M42, #382);
  5. kolejka scaleń GitHuba (merge queue): **jeszcze nie włączać.** Usunęłaby powtarzanie CI po
     każdym scaleniu (np. #406: 5 razy), ale najpierw rozmowa 01 musi dodać wyzwalacz
     `merge_group` w `ci.yml` i rozwiązać `gate-guard` (przy kolejce nie ma etykiet PR), z
     niezależnym recenzentem; dopiero wtedy włączenie w Settings → Rules → `main-protection`;
     bezpłatne, odwracalne. Od 21.12.2026 tymczasowo działa ręczna kolejka przez etykietę
     `scalanie` (`koordynacja.md`): jedno scalenie na ok. 75 min, bez wyścigów. Szybsza
     możliwość, też do decyzji właściciela: wyłączyć w `main-protection` wymóg gałęzi aktualnej
     (strict). Wtedy zielony PR scala się od razu, a pełne CI na `main` i wdrożenie tylko po
     zielonym `ci-ok` łapią skutki kolizji dwóch PR-ów. Ryzyko: czerwony `main` do czasu
     poprawki. Odwracalne jednym kliknięciem, bezpłatne. Rekomendacja 01: zostać przy etykiecie
     `scalanie`, dopóki nie ma kolejki GitHuba;
  6. plik `.claude/settings.json` (lista dozwolonych poleceń dla sesji w chmurze): tryb Auto
     zablokował asystentowi jego zapis; rekomendacja: opcjonalny (w trybie Auto zmienia
     niewiele), komendy w rozmowie 01 z 20.12; 0 zł; odwracalne (usunięcie pliku);
  7. powrót podpisów commitów i Graphify: rekomendacja „zostają wyłączone” do E16 (podpisy
     blokowały autonomiczne scalanie; Graphify nie jest częścią bramki); 0 zł; odwracalne
     w ustawieniach GitHub;
  8. cofnięcia: przełącznik ścieżki (`sciezka: praca`) i reguła przyspieszenia (pełne wpisy
     z komentarzy `gates/requirements.yaml`) cofa po jednym PR-ze; 0 zł;
  9. ~~tag `praca-inzynierska`~~: zrobione 17.12.2026.

## Aktualna ścieżka (do 16.12.2026): praca inżynierska (od 26.11.2026, ADR-0008; zakończona)

- **Ścieżka:** praca inżynierska (minimum spełniające zakres pracy), potem po obronie
  ścieżka produktu. Zakres pracy, tabela „wymóg → etap → dowód” i tabela etapów:
  `docs/dokumentacja/fundamenty.md`, sekcja 0. Mapa rozdziałów pracy: `docs/praca/README.md`.
- **Kolejność etapów** (tabela „Kolejność prac” na początku `roadmapa.md`):
  E4 → E5 → E6 → E12a → E7 → E8 → E9 → E11 → E12b, potem rozszerzenie 07.12.2026:
  E8+ → E6+ → E10 → E11+ → E12c → E12d (wiersze 10–15). E6 mógł biec równolegle z E4–E5,
  E12a równolegle od razu.
- **Bramki pracy:** G4p, G5p, G6p, G7p, G8p, G9p, G11p, G12p (`testy.md`, sekcja 3a);
  rozszerzenie: G8p2, G6p2, G10p, G12p2, G12p3. Pełne bramki G4–G18 bez zmian, na ścieżkę
  produktu.
- **Odłożone (⏸ produkt):** E10 (poza częścią z G10p), E10a, E11a, E13 (w tym alerty
  e-mail), E14 (a–c), E15, E16, E17, E18. W etapach ścieżki pracy podsekcje „Dokończenie
  w ścieżce produktu”.
- **Resend (w ścieżce pracy od 08.12.2026):** poczta konta (rejestracja, nowe hasło, zmiana
  adresu; ADR-0004 „Zmiany”, karta E6 „Zmiana 08.12.2026”) gotowa w kodzie, na staging
  wyłączona do kroku właściciela (konto i domena, runbook, sekcja 7).
- **Sposób pracy:** `CLAUDE.md`, sekcja „Tryb ścieżki pracy” (sesja w chmurze, 1–3 PR-y
  na etap; od 04.12.2026 asystent sam scala Squash and merge przez API). Start etapu:
  `docs/start-nowej-rozmowy.md`.
- **Stan:** rozszerzenie zamknięte (wiersze 10–15 „Kolejności prac” ✅, G10p zaliczona na
  `0ce6e41`, na obecnym `main` ⚠️); od 10.12.2026 poprawki interfejsu E12d (fale 1–3)
  i audyt końcowy 12.12.2026 (sekcje na początku pliku). Historia:
  **E12d zakończony 07.12.2026, frontend kinowy „Grań” zastąpił panel** (ADR-0010,
  wiersz 15 tabeli „Kolejność prac”, sekcja „Frontend kinowy 07.12.2026” niżej; G12p3
  zaliczona, G12p, G12p2 i G6p2 ponownie zielone na nowych trasach). **08.12.2026 G10p
  zaliczona** (dowód mixed: `ci` 47958914925 na `main` `71de282` i `llm-eval` 47959165389
  na prawdziwym modelu, koszt 0,55 USD; `docs/gates/G10p.md`), więc całe rozszerzenie
  ścieżki pracy 07.12.2026 jest zamknięte i **wszystkie wiersze „Kolejności prac” mają ✅**
  (sekcja „Rozszerzenie 07.12.2026” niżej). **09–10.12.2026 audyt końcowy rozszerzenia**
  (sekcja na początku pliku): naprawy scalone, G10p ✅ z ⚠️ (zbiór odłożony generatora).
  Wcześniej: **ścieżka pracy zakończona** (05.12.2026). E12b zakończony, **G12p zaliczona**
  (`docs/gates/G12p.passed.json`, typ `ci`: przebieg `ci.yml` 47566521898 na `main` `43e2727`,
  odświeżony 06.12.2026 po #208: przebieg 47638110737 na `e4a9f5b`;
  raport `docs/gates/G12p.md`). PR-y E12b: #193 (API dla panelu i panel), #195 (wdrożenie
  `web`, z niezależną recenzją), #201 (poprawki niezależnego audytu), #203 (test z 3 osobami
  ⏸ produkt, decyzja właściciela 05.12.2026; G12p w `ci-ok`), #205 (dowód G12p, poza
  limitem), #206 (panel w STRIDE i C4, po zamknięciu) i #208 (poprawki drugiego niezależnego
  audytu, `docs/recenzje/E12b-audyt-2.md`; zastąpił zamknięty bez scalenia #207, patrz
  lekcje). Razem 6 PR-ów etapu bez dowodu
  wobec 1–3 z trybu pkt 4: odstępstwo jawne (decyzja asystenta, zgoda ogólna właściciela
  04.12.2026; poprawki audytów zamówionych przez właściciela po zamknięciu etapu nie mieszczą
  się w planie podziału). Wszystkie etapy z tabeli
  „Kolejność prac” mają ✅. Dalej (decyzja właściciela): pisanie pracy według mapy
  `docs/praca/README.md` (rekomendacja asystenta) albo przełączenie na ścieżkę produktu
  (`docs/start-nowej-rozmowy.md`, „Przełączenie na ścieżkę produktu”; po obronie). Od
  04.12.2026 asystent pracuje bez przerw, sam scala swoje PR-y, a podpisy commitów są
  wyłączone (`CLAUDE.md`, tryb pkt 2, 3 i 9; ADR-0008, „Zmiany”); właściciel zatwierdza tylko
  koszty, operacje nieodwracalne na prawdziwych zasobach i kroki z jego kluczami lub konsolami.
- **08.12.2026, prośby właściciela po sprawdzeniu staging:** #251 (narracje w tle, limit
  G1 45 min), „Moje konto” z rejestracją e-mailem (ADR-0004 „Zmiany” 08.12.2026, roadmapa
  karta E6 „Zmiana 08.12.2026”): jedna strona `/konto` z widokami logowania, rejestracji,
  nowego hasła i sekcjami Profil, Bezpieczeństwo, Dane; poczta Resend włączana sekcją `mail`
  w SOPS (runbook `docs/runbooks/logowanie-i-ai-staging.md`, sekcja 7: konto Resend,
  domena i rekordy DNS w Cloudflare robi właściciel; cennika Resend asystent nie sprawdził,
  bo sesja nie ma dostępu do resend.com). #251 i #252 scalone i wdrożone na staging
  (`462578d`, `deploy-staging` 48129117191); G6p2 i G12p2 zielone na `main` (przebieg
  48129117242, dowody odświeżone). Prośby właściciela (pole czatu, Czat i Konto na środku,
  ikona konta, wyszukiwarka, czas z datą) sprawdzone na staging w audycie końcowym 10.12.2026
  (Playwright na `app.goatcash.app`; plik audytu, sekcja „Scenariusz pokazu”). Otwarte: krok
  Resend właściciela (runbook, sekcja 7); bez niego rejestracja e-mailem jest wyłączona.
- **Dependabot (zgoda właściciela 07.12.2026: „scalaj Dependaboty sam według reguły 2 tygodni”):**
  asystent sam scala PR-y `dependabot[bot]` przez API, gdy wersja docelowa ma co najmniej
  14 dni od wydania (PyPI, npm, tag akcji, Docker Hub dla digestu), po przejrzeniu diffu,
  aktualizacji gałęzi i zielonych `ci-ok`, `gate-guard` i CodeQL; potem sprawdza `ci`
  i `deploy-staging` na `main`. Przy awarii nie scala, tylko opisuje ją właścicielowi.
  Codzienny przegląd o 08:17 UTC (zaplanowane zadanie w sesji asystenta). Reguła
  2 tygodni jest ostrzejsza niż `cooldown` 7 dni w `.github/dependabot.yml`.
- **Drugi niezależny audyt E12b (06.12.2026):** werdykt DO POPRAWY, G12p zostaje zaliczona;
  18 ustaleń (`docs/recenzje/E12b-audyt-2.md`). Właściciel zaakceptował poprawki U1–U17
  i usunięcie dopisku o pracy inżynierskiej ze stopki; poprawki w #208, wynik i ponowne
  mutacje w `docs/gates/G12p.md`, „Drugi audyt E12b”. U18 (`glob` w `spectral-cli`,
  narzędzie deweloperskie) czeka na najbliższą aktualizację narzędzi.
- **Cloudflare Web Analytics (odstępstwo od D2), sprostowanie po drugim audycie E12b (U1):**
  zapis „właściciel wyłączył 05.12.2026, skryptu nie ma w HTML” był nieprawdziwy (sprawdzenie
  `curl` bez przeglądarkowych nagłówków). 06.12.2026, 08:51 UTC skrypt
  `static.cloudflareinsights.com` nadal był w HTML przy `Accept: text/html`. Poprawka po
  naszej stronie: Caddy dopisuje `no-transform` do `Cache-Control` panelu. Po wdrożeniu #208
  skryptu nie ma w HTML `/` i `/metody` przy przeglądarkowych nagłówkach ✅ (tabela
  w `docs/gates/G12p.md`, „Drugi audyt E12b”); test dymny `deploy-staging` pada, gdy wraca.

## Frontend kinowy 07.12.2026: etap E12d (bramka G12p3)

Decyzja właściciela 07.12.2026 (plan zamiany „Tak, akceptuję”, Z1–Z6, ADR-0010): scena
„Grań” (`docs/frontend-kinowy/wizja.md`) zastępuje panel E12b i E12c pod tymi samymi
adresami; API, dane, agenci, modele i backtesty bez zmian. Plan i PR-y:
`docs/frontend-kinowy/plan-zamiany.md`; zasady dla każdej kolejnej zmiany w `apps/web`:
`docs/frontend-kinowy/spojnosc.md` (odnośnik w `CLAUDE.md`, prośba właściciela 07.12.2026).

- **PR 1 (dokumentacja i bramka):** ADR-0010, roadmapa (wiersz 15, decyzje K1–K4, karta E12
  „Frontend kinowy 07.12.2026: E12d”), `testy.md` 3a (G12p3), F-44, `gates/G12p3.yaml`
  z celami czerwonymi w `gate-next`, `requirements.yaml` (E12d: G6p2, G12p, G12p2),
  `gate_guard` (etykiety E<nr> z fazą a–d) z niezależną recenzją
  (`docs/recenzje/E12d-recenzja-bramki.md`). Etykieta PR: `E12c` (decyzja K2).
- **PR 2 (zamiana):** kod sceny z gałęzi `claude/frontend-kinowy` (e2e kina, test spójności,
  widoki rozszerzenia w scenie gotowe lokalnie), przeniesienie tras, `/kino/*` → 308, cele
  G12p3 zamienione na prawdziwe testy (Playwright przez `$(PLAYWRIGHT)` i krok Chromium dla
  `12p3` w `gate-next`; recenzja E12d, ustalenie 7), G12p, G12p2 i Playwright logowania (G6p2) na nowych trasach, zrzuty
  w `docs/praca/gui/kino/`. PR 1 scalony (#235). PR 2 na gałęzi `claude/E12d-zamiana`
  (etykieta `E12d`): wszystkie testy e2e (E12b, E12c, logowanie i nowe testy kina: dane,
  bez WebGL, ruch, telefon, zasoby) przechodzą lokalnie na nowych trasach; każda zmiana
  testów i decyzje asystenta (szkło 0,74, statyczna mgła D6, tytuł i przewinięcie szkieletu
  ładowania itd.) w `docs/gates/G12p3.md`, sekcja „PR 2”.
- **PR 3 (dowód):** `G12p3.passed.json` (przebieg `ci.yml` 47850540965 na `main` `b15fa2c`,
  9/9 PASS), odświeżone dowody G12p (9/9), G12p2 (7/7) i G6p2 (7/7), G12p3 w macierzy `gate`
  (`ci-ok`), raport `docs/gates/G12p3.md` (wynik, pomiar 60 fps lokalnie, wyścig przy
  szkielecie ładowania na macOS w pierwszej próbie i poprawka), README, `docs/praca`,
  `lekcje.md`. `deploy-staging` dla `b15fa2c` uruchomiony ponownie po zielonym CI
  (pierwsza próba odmówiła wdrożenia przy czerwonym `ci-ok`).

## Rozszerzenie 07.12.2026: AI na pokaz i logowanie

Decyzja właściciela 07.12.2026 („ok robimy to”, ADR-0008 „Zmiany”): do ścieżki pracy
przechodzą A. SHAP „Dlaczego?” (E8+, G8p2), B. logowanie Google i konto (E6+, G6p2),
C. Narrator i Adwokat diabła z walidatorem (E10 częściowo, G10p), D. czat „Zapytaj rynek”
(G10p), E. generator strategii (E11+, G10p), panel (E12c, G12p2). Warstwa LLM: ADR-0009.
Decyzje R1–R8 (nazwy bramek, etykiety, gałąź, podział PR-ów, modele, SHAP, sekrety,
przełączniki): roadmapa, sekcja „Rozszerzenie ścieżki pracy 07.12.2026”. Autonomia: pełna
w obrębie projektu (zgoda właściciela 07.12.2026), decyzje zapisywane jako „decyzja
asystenta, zgoda ogólna właściciela 07.12.2026”; koszt LLM łącznie ≤ 10 USD.

- **Gałąź sesji:** `claude/eloquent-hopper-8x0tqp` (jedna gałąź, odtwarzana z `main` po
  każdym scaleniu, decyzja R3).
- **Plan PR-ów (R4):** (1) dokumentacja + bramki `gate-next` ✅ #224 (`f9e1e9a`, z niezależną
  recenzją `docs/recenzje/rozszerzenie-recenzja-bramek.md`); (2) A SHAP ✅ #225 (`8c5cdc2`), G8p2
  zaliczona (`docs/gates/G8p2.passed.json`, przebieg 47746580536); (3) B konta: backend ✅ #226
  (`b29a600`), Playwright logowania w panelu; dowód G8p2 ✅ #228 (`798fe5a`); (4) C warstwa
  LLM ✅ #229 (`82bea25`); (5) D czat i (6) E generator ✅ razem #231 (`ae80160`; recenzje
  w `docs/recenzje/rozszerzenie-recenzja-*.md`); (7) panel E12c ✅ #232 (logowanie z atrapą
  OIDC, „Dlaczego?”, narracje, czat, generator, Konto; Vitest, Playwright i axe);
  (8) wdrożenie z wyłączonym logowaniem i AI ✅ #233 (`3bbf022`; `deploy-staging` dla
  `3bbf022` nie wdrożył, bo CI trwało 45 min 45 s przy limicie oczekiwania 45 min, limit
  podniesiony w #234 i wdrożenie idzie z commitem #234; nakładki `compose.login.yaml`
  i `compose.ai.yaml`, konta bazy `goatcash_users` i `goatcash_panel`, runbook
  `docs/runbooks/logowanie-i-ai-staging.md`, niezależna recenzja
  `docs/recenzje/rozszerzenie-recenzja-wdrozenia-logowania.md`); (9) dowody G6p2
  i G12p2 oraz domknięcie dokumentacji ✅ (mały PR po zielonym CI na `main`, poza planem).
  Odstępstwo od planu R4 (decyzja asystenta, zgoda ogólna właściciela 07.12.2026): D i E
  w jednym PR #231, bo generator korzysta z tej samej bramy modeli i limitów co czat.
- **Bramki:** G8p2 ✅, G6p2 ✅ i G12p2 ✅ zaliczone 07.12.2026 (dowody
  `docs/gates/G<nr>.passed.json`; G6p2 i G12p2: przebieg `ci.yml` 47782906740 na `main`
  `2009406`) i przeniesione do macierzy `gate` (w `ci-ok`). G10p ✅ zaliczona 08.12.2026
  (dowód mixed `docs/gates/G10p.passed.json`: część `ci` 47958914925 na `main` `71de282`,
  9/9 PASS, i `llm-eval` 47959165389) i przeniesiona do `gate`; job `gate-next` usunięty.
  Do zaliczenia potrzebne były 3 przebiegi `llm-eval` (łącznie 1,51 USD z limitu 10 USD):
  pierwszy i drugi pokazały błędy promptów i ścisłej kontroli liczb (poprawki #243 i #245,
  prompty v2 z niezależną recenzją `docs/recenzje/rozszerzenie-recenzja-prompty-v2.md`),
  trzeci przeszedł. Znane ograniczenia jakości (czat bez narzędzi w 34 pytaniach, zbiór
  odłożony generatora na granicy 95%) w `docs/gates/G10p.md`, do ścieżki produktu.
- **Kroki właściciela z runbooka** `docs/runbooks/logowanie-i-ai-staging.md`: klient Google
  OAuth, kredyty Anthropic (faktycznie 5 USD bez automatycznego doładowania, zostaje ok.
  3,49 USD), sekrety w SOPS (#239, `da96bfa`) i uruchomienia `llm-eval.yml` ✅ zrobione
  07–08.12.2026. Klucz Anthropic w sekrecie środowiska `staging` usunięty po przebiegu.
  Wdrożenie `deploy-staging` 47963611854 (`main` `1ae2135`, 08.12.2026): „logowanie
  Google: włączone”, „funkcje AI na modelu: włączone”, `== wdrożono sha-1ae2135…`.
  Sprawdzenie w przeglądarce (krok 5) 08.12.2026: logowanie i wylogowanie działają;
  pole czatu i opisu strategii miało niewidoczny (czarny) tekst, a narracji nie było dla
  żadnego aktywa (404) → poprawka pola i workflow diagnostyczny `staging-logs.yml` (PR 1
  po zakończeniu ścieżki), potem poprawka narracji. Właściciel zamówił też nowe funkcje
  (pełne „Moje konto”, rejestracja e-mailem przez Resend, ikona konta w prawym rogu,
  wyszukiwarka z podpowiedziami, czas w strefie przeglądarki z datą, Czat i Konto na
  środku strony). Plan (kolejność podana właścicielowi): PR 1 (#247: pole tekstu, Czat
  i Konto na środku, `staging-logs.yml`) → poprawka narracji → PR 2 (nagłówek: czas
  w strefie przeglądarki z datą, ikona „Moje konto”, wyszukiwarka z podpowiedziami; decyzje
  w ADR-0010 „Zmiany” i roadmapie E12 D19) → PR 3 (pełne „Moje konto” z rejestracją
  e-mailem, Resend na darmowym planie, niezależny recenzent).
  Zmiana kolejności (decyzja asystenta, zgoda ogólna właściciela 07.12.2026): PR 2 (#249)
  scalony przed poprawką narracji, bo gotowa praca czekała na jedynej gałęzi sesji, a do
  potwierdzenia przyczyny narracji trzeba było poszerzyć filtr `staging-logs.yml` (#250,
  razem z poprawką e2e po #249: pierwsze wejście na 404 przeładowuje stronę raz). Przyczyna
  braku narracji potwierdzona w logach: limit połączeń konta `goatcash_worker` (10, a proces
  z narracjami potrzebuje 11); poprawka: limit 20, okablowanie `wire_worker` z testem bazy,
  recenzja w `docs/recenzje/rozszerzenie-recenzja-limitu-polaczen-workera.md`. Po wdrożeniu:
  sprawdzić `GET /v1/assets/<BTC>/narrative` po pierwszej pełnej godzinie.
- **Wznowienie po przerwie:** sprawdzić `main`, otwarte PR-y i CI; plan rozszerzenia nie ma
  już ⬜. Dalej: pisanie pracy według `docs/praca/README.md` (⏳/⬜: rozdziały 2, 14, 16)
  albo przełączenie na produkt (`docs/start-nowej-rozmowy.md`).

## Gdzie jesteśmy

- **Frontend kinowy „Grań”: historia kroków 1–4 (06–07.12.2026, scalone w E12d #236; wtedy
  poza ścieżką pracy, gałąź `claude/frontend-kinowy`):** wizja zaakceptowana 06.12.2026 (`docs/frontend-kinowy/wizja.md`). Krok 2
  (prototyp) 06.12.2026: trasa `/kino` (stare widoki bez zmian), silnik cząstek WebGL2, intro
  z kozą z logo, Panorama grani (przegląd rynku z API, nurty OKX/Bybit, wiatr = ryzyko BTC),
  przejście cząstkowe do Obserwatorium BTC (stożek z cząstek, gęstość = kwantyle API, test
  właściwości), zapas bez WebGL (ECharts) i ograniczony ruch sprawdzone; nagranie klatka po
  klatce (`?nagranie=1`). 07.12.2026: fotografie gór odrzucone („za dosłowne, turystyczne,
  nie fintech”), nowy świat „Grań z danych” (grań ze świecących warstwic, złoty szczyt;
  wariant 2 z próby 4 kadrów), 6 teł w `public/kino`; Higgsfield łącznie 18 kredytów, saldo
  142; spis `docs/frontend-kinowy/zasoby.md`. Filmy (przeloty, pętle) jeszcze nie: każdy po
  „tak” z kosztem. Właściciel zaakceptował prototyp 07.12.2026 („Tak, krok 3”).
  Krok 3, zakładka 1 (Strona aktywa = Obserwatorium, 07.12.2026): scena jako wspólny układ
  `app/kino/layout.tsx` (płótno i nawigacja trwają między stronami), zakładki jako osobne
  trasy (`/kino`, `/kino/aktywa/[id]` dla każdego aktywa, pełna treść dotychczasowej strony
  aktywa), przejście odlot → chmura (czeka na dane z serwera) → przylot, linki tabeli
  i okruszków prowadzone do tras `/kino`; zmiana interwału bez lotu; 404 w scenie;
  klawiatura, ograniczony ruch i zapas bez WebGL sprawdzone skryptem; nagranie komputer
  i telefon. Decyzje i znane różnice: `docs/frontend-kinowy/wizja.md`, „Krok 3”.
  Właściciel zaakceptował 07.12.2026 („Tak, Laboratorium”). Zakładka 2 (Laboratorium = Stół
  reliefowy, 07.12.2026): trasa `/kino/laboratorium` z tym samym formularzem, akcją serwera
  i wynikami; stół z cząstek: teren z historii ceny, po teście złota trasa = krzywa kapitału
  strategii w skali „kup i trzymaj”, przelot starego terenu w nowy wynik; zapas SVG bez
  WebGL, układ na telefon; „koszty = ubytek trasy” jawnie pominięte (API nie podaje kapitału
  bez kosztów). Szczegóły: `wizja.md`, „Zakładka 2”.
  Właściciel zaakceptował 07.12.2026 („Tak, Metody”). Zakładka 3 (Metody = Stacja kalibracji,
  07.12.2026): trasa `/kino/metody` z tym samym przełącznikiem źródła, tabelą, wykresami
  i opisem metod; zamiast wyścigu kóz (decyzja właściciela) przyrząd z igłami: tor na agenta,
  linia = punkt odniesienia, igła na prawo = niższy Brier, złota tylko przy przewadze, brak
  odczytu nazwany; zmiana źródła = przebudowa sceny bez lotu; telefon bez przewijania
  w poziomie. Szczegóły: `wizja.md`, „Zakładka 3”.
  Właściciel zaakceptował 07.12.2026 („Tak, Przegląd”). Zakładka 4 (dokończenie Przeglądu
  rynku = Panorama, 07.12.2026): pełne podsumowanie jak w dotychczasowym przeglądzie, grań
  rynku z cząstek (słup warstwic na parę, długość = zmiana 24 h w jednej skali, wybór myszą
  i klawiaturą, lot do Obserwatorium pary, zapas CSS bez WebGL, słupy poziome na telefonie),
  pogoda tła = reżim BTC, przygaszanie kadru przy zejściu do danych. Szczegóły: `wizja.md`,
  „Zakładka 4”.
  Właściciel zaakceptował 07.12.2026 („Tak, krok 4”). Krok 4 (07.12.2026): testy e2e kina
  (`apps/web/e2e/kino.spec.ts`, wszystkie funkcje dotychczasowego panelu w scenie), widoki
  kina w kontroli axe, CSP i języka tekstów, jeden baner porady z głównego układu, poprawka
  filtra z wyszukiwarki na Panoramie; e2e 116/116, Vitest 143/143, język tekstów 28/28;
  pełny przelot nagrany (komputer i telefon). Szczegóły: `wizja.md`, „Krok 4”.
  Właściciel 07.12.2026: „Tak, plan zamiany”. Plan: `docs/frontend-kinowy/plan-zamiany.md`
  (etap `E12d`, bramka G12p3, ponowne G12p i G12p2 na nowych trasach, 3 PR-y, start po
  domknięciu rozszerzenia 07.12.2026, decyzje Z1–Z6).
  Właściciel 07.12.2026 przyjął Z1–Z6 („Tak, akceptuję”). Zrobione na gałęzi kina: `main`
  wciągnięty, widoki rozszerzenia w scenie (SHAP, narracje, generator, Zapytaj rynek,
  Konto), zasady spójności frontendu `docs/frontend-kinowy/spojnosc.md` (uwaga właściciela:
  każda nowa rzecz ma pasować do całości) z testem `apps/web/test/spojnosc-kina.test.ts`;
  e2e 154/154, Vitest 233/233, język tekstów 53/53. Plan zamiany zrealizowany w E12d
  (#236, sekcja „Frontend kinowy 07.12.2026” wyżej).
- **E12b (ścieżka pracy): zakres pracy zakończony, G12p zaliczona 05.12.2026.** panel w `apps/web` (Next.js 16, po polsku,
  ciemny motyw) działa pod `https://app.goatcash.app` (#195, `deploy-staging` z weryfikacją
  podpisu obrazów `platform` i `web` i testem panelu z internetu): Przegląd rynku, Strona
  aktywa, Laboratorium, Metody i wiarygodność; baner porady w układzie strony; dane tylko
  z API (serwerowo). API: `GET /v1/assets/{id}/indicators`, `AgentMetrics.brier_by_day`
  (#193). Sprawdzone na staging w przeglądarce: 4 widoki, baner, axe 0 krytycznych
  i poważnych, nagłówki i CSP, backtest na prawdziwym API. Cele G12p z E12b są prawdziwe;
  w CI na `main` (przebieg 47553212344) 5/5 sprawdzeń E12b PASS; test z 3 osobami poza
  bramką (decyzja właściciela 05.12.2026).
  Niezależny audyt (DO POPRAWY: zwroty logarytmiczne, podstawa stożka, jednostka wolumenu,
  luki kontroli) obsłużony w #201.
- **E11 (ścieżka pracy):** zakres pracy zakończony, **G11p zaliczona 05.12.2026**
  (`docs/gates/G11p.passed.json`, typ `ci`: przebieg `ci.yml` 47556780827 na `main` `f6fc7ad`, po drugim audycie; pierwszy dowód 47471410939 na `d38df19`;
  raport `docs/gates/G11p.md`). PR-y (podział i decyzje D1–D15: karta E11):
  **#186** (`35c1964`): moduł `goatcash.backtest` (silnik zdarzeniowy na `MarketView(as_of)`,
  3 strategie, koszty, metryki jak w empyrical), bramka G11p; mutacje 36/37 (1 równoważna).
  **#188** (`66ad0e9`): `POST /v1/backtests` (synchroniczny, limity: zakres ≤ 1096 dni,
  2 naraz, 10 s, ciało ≤ 4096 B; CORS dla POST tylko z `app.goatcash.app`), dane z bazy
  (konto tylko do odczytu, limit 5 s, obie granice czasu na hypertable); mutacje 36/36.
  **Audyt 05.12.2026** (niezależny agent, `docs/recenzje/E11-audyt.md`): DO POPRAWY,
  2 średnie i 6 drobnych ustaleń, 27 z 28 mutacji audytora wykrytych.
  **#189** (`a11709b`): wszystkie poprawki audytu (metryki z okresu z danymi, limit czasu
  z czytaniem danych, uwagi, lista transakcji ≤ 2000), G11p w `ci-ok`, dokumentacja
  zamknięcia; mutacje poprawek 15/16 (1 równoważna, kod uproszczony).
  **#190**: limit czasu joba testów 30 min (po #189 job „3 testy” przekroczył 20 min przy
  zielonych testach, `ci-ok` czerwone, wdrożenie wstrzymane).
  `deploy-staging` zielone po #186, #188 i #190. `POST /v1/backtests` na staging
  sprawdzony z sesji w chmurze (`curl`, poza dowodem, D9): BTC 1096 dni, 3 strategie, 200
  w 1,5–1,8 s (`G11p.md`); drugi audyt przeliczył 6 przebiegów na staging niezależnie ze
  świec API (zgodne do 1,2e-14).
  **Drugi audyt 05.12.2026** (prośba właściciela, niezależny agent,
  `docs/recenzje/E11-audyt-2.md`): DO POPRAWY, G11p zostaje zaliczona; bez ustaleń
  poważnych, 10 drobnych i 6 uwag; 11 istotnych mutacji przeżyło na granicach. Poprawki
  zaakceptowane przez właściciela: **#200** (`f6fc7ad`; testy granic, pełna godzina UTC
  w dowolnej strefie, połączenie bez przygotowanych zapytań, podział braków w uwadze,
  dokumentacja; karta E11, D15; mutacje 15/15 wykrytych), zgłoszenia `tech-debt`
  #196–#198; `ci.yml` 47556780827 i `deploy-staging` 47556780888 zielone; na staging
  sprawdzone U7 (`05:30+05:30` = 00:00 UTC, 200) i U13 (APT od 2022-12-01: „744 przed
  pierwszą świecą w bazie”); dowód G11p odświeżony.
  **Czeka na właściciela (opcjonalnie):** reguła limitu w Cloudflare dla
  `POST /v1/backtests` (D13: na razie bez niej).

- **E9 (ścieżka pracy):** zakres pracy zakończony, **G9p zaliczona 04.12.2026**
  (`docs/gates/G9p.passed.json`, dowód mixed odświeżony po #194 (trzeci audyt): CI 47540268415 +
  `ml-report.yml` 47540276714 (job `fusion-report`), oba na `main` `e7046fe`; raport
  `docs/gates/G9p.md`). Podział na
  PR-y zaakceptowany 03.12.2026 (karta E9).
  **PR 1 #177** (`8158a3e`; CI 47199899583, `deploy-staging` 47199900201): moduł
  `goatcash.fusion` (rdzeń: regresja logistyczna na logitach `p_up` z wagami ≥ 0 bez wyrazu
  wolnego + kalibracja izotoniczna; reguły P1 i P3 z progiem 0,001 względem `baseline_freq`;
  reguła awaryjna; niezgoda: rozrzut i JS; kwantyle: mediana ważona + korekta conformal;
  ocena ryzyka z `config/risk.yaml`; komunikaty z `config/messages.yaml` z kontrolą języka;
  ocena tylko z aktualnych dowodów; walk-forward fuzji i raport), job `fusion-report`
  w `ml-report.yml`, `gates/G9p.yaml`, „9p” w `gate-next`.
  **Przebieg `ml-report.yml` 47205605249** (zgoda właściciela 03.12.2026, job `fusion-report`
  65 min): żaden agent nie ma przewagi nad `baseline_freq` w żadnym z 8 foldów, fuzja =
  kalibracja, Brier 0,2507 wobec 0,2498, więc reguła awaryjna (`baseline_freq`); kwantyle:
  pokrycie q05–q95 89,9%, q25–q75 50,9%; ryzyko: progi z 2024 (VaR 10,3%, JS 0,0144),
  `wysokie` w 26% ocen (panika 25% dni); ML w `walk_forward`: Brier 0,2514, ECE 0,0327.
  Decyzje po raporcie: przypięcie bez zmian, reguła paniki bez zmian, migracja 0007 w dół na
  pustej tabeli.
  **PR 2 #178** (`b76e11f`, scalony 04.12.2026 00:01 UTC; CI 47232633111, `deploy-staging`
  47232633187 zielone, migracja 0007 i konta na staging): przypięcie, migracja 0007,
  `assessment.updated` v2, worker, API (`/assessment`, przegląd z oceną, blok ML), konta bazy
  z niezależną recenzją (`docs/recenzje/E9-recenzja-konta-ocen.md`).
  **Audyt 04.12.2026** (niezależny agent, `docs/recenzje/E9-audyt.md`): DO POPRAWY, 2 poważne
  i 6 drobnych ustaleń (warstwy walk-forward bez testów, definicje VaR i niezgody, kontrola
  prezentacji), liczby raportu bez zmian; 68 mutacji audytora, 48 z 66 wykrytych.
  **PR 3 #179** (`6945762`; CI 47309957144, `deploy-staging` 47309957157): wszystkie
  poprawki audytu (po nich 29 z 30 mutacji wykrytych, 1 równoważna; wszystkie 18
  przeżywających audytora wykrywane), G9p w `ci-ok`, dokumentacja zamknięcia
  (`docs/gates/G9p.md`, `metody.md` sekcja 6, `api.md` sekcja 5a, `fundamenty.md` 0.3,
  lekcje). **Drugi przebieg `ml-report.yml` 47310207631** (04.12.2026, zgoda właściciela,
  job `fusion-report` 50 min): te same wnioski (reguła awaryjna, Brier 0,2507 wobec 0,2498,
  pokrycie q05–q95 89,9%); przypięcie bez zmian (różnica o dzień danych; decyzja właściciela 04.12.2026 po drugim audycie). PR z dowodem:
  `G9p.passed.json`, README, statusy ✅.
  **Staging (sprawdzenie właściciela 04.12.2026 ok. 09:10 UTC):** przegląd rynku z oceną
  20 par (`as_of` 09:00 UTC, `disclaimer`), ocena BTC `best_agent`/`baseline_freq`,
  `f-a5ec2c6470f1e695`, 7 dowodów, podpowiedzi opisowe; blok `walk_forward` ML = przypięty;
  **Ledger rozlicza prognozy `ml_forecaster`** (160 godzinowych, 20 z 00:00 UTC,
  0 nierozliczalnych; jeszcze z artefaktu `200e2fe1`, prognozy `abd4ae06` od ok. 15:10 UTC).
  Ciągłość publikacji ML (z E8) sprawdzona: dowody z 21:00 i 23:00 UTC 03.12.2026.
  **Drugi audyt 04.12.2026** (prośba właściciela, niezależny agent,
  `docs/recenzje/E9-audyt-2.md`): DO POPRAWY, G9p zostaje zaliczona; 1 poważne (odczyt
  „bieżącej” oceny bez testu i bez kontroli wieku) i 9 drobnych ustaleń, 54 mutacje (46
  wykrytych). Decyzje właściciela 04.12.2026 (karta E9): wszystko według rekomendacji, API
  pokazuje tylko ocenę nie starszą niż 2 h, przypięcie zostaje, nazwy agentów w interfejsie
  w E12b. Poprawki w PR #181 (`fd9e0e8`; 14 z 14 mutacji po poprawkach
  wykrytych; CI 47360795939 i `deploy-staging` 47360795904 zielone); dowód odświeżony
  przebiegiem `ml-report.yml` 47365733941 (zgoda właściciela 04.12.2026: „tak na
  ml-report”), te same liczby co poprzednio. Sprawdzenie staging przez właściciela
  04.12.2026 ok. 13:10 UTC: oceny 20 par co godzinę (`as_of` 13:00 UTC), 15 `wysokie` =
  panika (reżim `crisis`), dowody oceny = dowody z tej samej chwili, Ledger ML +80 prognoz
  w 4 godziny, 0 nierozliczalnych (`G9p.md`, „Stan na staging”).
  **Trzeci audyt 05.12.2026** (prośba właściciela, niezależny agent,
  `docs/recenzje/E9-audyt-3.md`): DO POPRAWY, G9p zostaje zaliczona; 1 poważne (agent
  wyłączony przy starcie workera bez adnotacji „Ocena bez agenta …”) i 7 drobnych ustaleń,
  86 mutacji (73 z 83 nierównoważnych wykrytych). Poprawki w PR
  `claude/E9-poprawki-audytu-3` (obsługa: `G9p.md`, „Trzeci audyt E9”); liczby raportu
  i przypięte parametry bez zmian. **Do obserwacji (O1, O2):** na żywo `niezgoda_wysoka`
  częstsza niż w walk-forward (05.12 11:00 UTC 8 z 20 ocen wobec 8,8%; próg JS z rozgrzewki
  i prognoz ML z walidacji foldów, na żywo model produkcyjny); udział powodów ryzyka na
  żywo nie jest monitorowany ani opisany, jedna–dwie obserwacje to za mało na wniosek.
  Jakość ML na żywo (otwarte z E8): `live_all_hours` ECE 0,36, pokrycie q05–q95 58%,
  q25–q75 20% na ok. 35 godzinach jednego okresu rynku (próba mała i skorelowana, bez
  wniosku o modelu); na kwantyle oceny nie wpływa (decyduje Ryzyko), na niezgodę tak.

- **Opóźnienia API o pełnej godzinie (04.12.2026): przyczyna znaleziona, poprawka w #183
  (`3c24c35`, CI 47427158173 i `deploy-staging` 47427158120 zielone).** Pomiar właściciela (pętla `curl` co 10 s od 16:59 UTC):
  od ok. 17:00:07 do 17:08:30 UTC `/v1/market/overview` kończył się przekroczeniem czasu
  albo 503, a `/v1/health` odpowiadał od razu. Grafana (pulpity serwera i Postgresa): CPU
  niskie, iowait znikomy, do ok. 980 blokad `AccessShareLock`, bez `AccessExclusiveLock`,
  jedna sesja `idle in transaction` przez 22 s. Przyczyna główna (sprawdzona lokalnie planem
  zapytania na 3 latach świec, 157 tygodniowych fragmentów): zapytanie przeglądu
  z zależnym podzapytaniem `max(ts)` uniemożliwiało Timescale pominięcie fragmentów, więc
  dla każdej pary czytało wszystkie fragmenty od 2023 r. (0,22 s na parę przy ciepłym cache,
  53 tys. odczytów bloków); po pełnej godzinie (nowe świece, unieważniony cache przeglądu,
  zimne strony, równoległy cykl godzinowy) 20 par przekraczało limit 5 s. Poprawka: dwa
  kroki, najpierw czas ostatniej świecy pary (`ORDER BY ts DESC LIMIT 1`, wykonany skan
  tylko najnowszego fragmentu), potem okno 24 h ze stałymi granicami (1 fragment w planie);
  przegląd 2 par 0,037 s. Drugą luką miał być brak `statement_timeout` w czytniku ocen;
  **sprostowanie (trzeci audyt E9, D3, 05.12.2026):** konto `goatcash_api` ma
  `statement_timeout` 5 s na poziomie roli od E6 (`ensure-api-role.sh`), więc „czytnik ocen
  bez limitu” było błędną diagnozą. Przyczyną ok. 60 s był łączny czas zapytań przeglądu
  (1 + 3 × 20 zapytań po kolei, każde do 5 s) bez wspólnego terminu; poprawka w PR
  `claude/E9-poprawki-audytu-3`: termin 10 s całego `overview()`. Limit 5 s w opcjach
  połączenia czytnika ocen zostaje jako druga linia (gdy rola nie ma ustawienia). Testy: plan zapytania (fragmenty),
  wartości także dla pary z dawno nieaktualnymi świecami, statystyki Postgresa (całe
  `overview()` nie dotyka starych fragmentów), limit czasu czytnika ocen i 503 w API;
  mutacje 5 z 5 wykryte. Po wdrożeniu pomiar właściciela 22:08–22:22 UTC: 84 z 84
  odpowiedzi przeglądu 200, najdłużej 1,70 s (po oknie :00–:08). Pomiar asystenta
  22:58–23:15 UTC przez pełną godzinę 23:00: 96 z 96 odpowiedzi 200, w oknie 23:00–23:08
  najdłużej 0,93 s, średnio 0,37 s, więc brak 503 po pełnej godzinie potwierdzony ✅.
  Usterka pulpitu Grafany: panel „Transakcje / s” = No data, bo Grafana Cloud dodaje `_total`
  do liczników przysłanych przez OTLP (dokumentacja Grafana Cloud, „OTLP format
  considerations”); zapytanie poprawione na `pg_stat_database_xact_commit_total`
  w `infra/terraform/observability/dashboards/postgres.json`. Wdrożenie do Grafany:
  `terraform plan` i `apply` modułu `observability` przez właściciela (klucze z `.env.local`;
  komenda w `docs/runbooks/wymiana-serwera.md`), oczekiwane 0 do dodania, 1 do zmiany,
  0 do usunięcia. Sprawdzenie właściciela w Grafana Explore 04.12.2026 ok. 23:20 UTC:
  `sum(rate(pg_stat_database_xact_commit_total[5m]))` daje serię (ok. 1,75 transakcji/s,
  szczyt ok. 5,6/s w 23:02–23:09 UTC, czyli cykl godzinowy), stara nazwa bez `_total`: „No
  data”. Wdrożenie 05.12.2026: `terraform plan` modułu `observability` 0 do dodania, 1 do
  zmiany (`grafana_dashboard.staging["postgres"]`), 0 do usunięcia; `apply` przez
  właściciela; panel „Transakcje / s” na pulpicie pokazuje serię (ok. 1,7 transakcji/s,
  skoki do ok. 5/s po każdej pełnej godzinie, ostatnie 24 h; zrzut właściciela) ✅.
- **Ledger ML z artefaktem `abd4ae06`** (sprawdzenie właściciela 04.12.2026 ok. 17:28 UTC):
  `live_all_hours.n` 320, `live.n` 20, 0 nierozliczalnych, więc Ledger rozlicza prognozy
  nowego artefaktu ✅.
- **Dependabot (stan 28.12.2026):** PR-y `dependabot[bot]` scala wyłącznie codzienny
  przegląd (08:17 UTC; `docs/produkt/koordynacja.md`, „Dependabot”), z regułą „wersja wydana
  co najmniej 14 dni temu” (daty z PyPI/npm, nie z Dependabota, który czeka tylko 7 dni).
  Aktualne terminy podaje raport przeglądu; tu ich nie powielamy, bo Dependabot podbija
  otwarte PR-y do nowszych wydań i lista szybko się starzeje (wpis z 18.12 był po tygodniu
  nieaktualny). Rozmowa E9 zrobiła do 18.12: ta-lib 0.8.3.post1 (#202), ccxt 4.5.94
  i filelock 4.3.0 (#237), schemathesis 4.34.4 (#214), uvicorn 0.55.0 (#216), obraz python
  (#210, #219), `apps/web` (#211, #213, #215, #217, #220), uv 0.13.13 (#389).
  **uv podbija się jednym własnym PR-em, nie PR-ami Dependabota:** wersja jest przypięta
  w siedmiu miejscach: oba `services/*/Dockerfile` (wersja i skrót obrazu), `ml-report.yml`
  (2×), `ml-horizons.yml` (2×), `llm-eval.yml` i `marketdata-contract.yml`.
  `test_uv_pins_agree_everywhere` (`scripts/tests/test_workflows.py`) wymaga wszędzie tej
  samej wersji i tego samego skrótu obrazu, więc PR Dependabota zmieniający jeden
  `Dockerfile` (np. #422, #424 z uv 0.14.0) jest czerwony; po własnym PR zamyka się je
  z komentarzem. Skrót obrazu: token
  `curl -s "https://ghcr.io/token?scope=repository:astral-sh/uv:pull"`, potem
  `curl -sI -H "Authorization: Bearer <token>" -H "Accept: application/vnd.oci.image.index.v1+json"
  https://ghcr.io/v2/astral-sh/uv/manifests/<wersja>` i nagłówek `docker-content-digest`.
- **Nazwy agentów w interfejsie:** E12b (decyzja właściciela 04.12.2026, karta E12).

- **E7 (ścieżka pracy):** zakres pracy zakończony, G7p zaliczona 1.12.2026
  (`docs/gates/G7p.passed.json`, dowód mixed: CI 46767040977 + `agents-report.yml`
  46767124918; raport `docs/gates/G7p.md`). PR-y: #161 (moduły `agents` i `ledger`, 4 agentów
  i 2 punkty odniesienia, Forecast Ledger, kalibracja walk-forward, `evidence.published` v2),
  #165 (migracja 0006, zapis w Postgresie, worker na staging, endpointy `/v1/assets/{id}/evidence`,
  `/v1/agents`, `/v1/agents/{name}/metrics`, konta bazy `goatcash_ingest` i `goatcash_worker`
  z jawnymi uprawnieniami do tabel i kolumn (#155, niezależna recenzja), `agents-report.yml`),
  #168 (parametry i raport kalibracji na danych staging w `agents/config/`, test analogii na
  pełnym panelu, G7p w `ci-ok`, dokumentacja), #170 (poprawki po niezależnym audycie E7: testy
  poprawności mnożników Ryzyka, EWMA, HMM i Trendu, reguła danych kompresji z ograniczeniem
  do kolumn po krótkiej niezależnej recenzji, zgody i odstępstwa zapisane w `G7p.md`). Decyzje właściciela 1.12.2026: 1–10 w karcie E7
  i interpretacje 1–3 (G7p.md). Wynik kalibracji: żaden agent nie bije punktów odniesienia
  w kierunku 24 h, Historyczny eksperymentalny (ECE 0,065), pokrycie 90% Ryzyka 89,1%.
  Na staging od #168 działają Trend, Ryzyko, Reżim, Historyczny i oba punkty odniesienia
  (wdrożenie 46722721936). Dowody i Ledger na żywo na staging: NIESPRAWDZONE w chwili
  zamknięcia, sprawdzone 2.12.2026 (publiczne API: 6 dowodów z bieżącej godziny, 180
  rozliczonych prognoz `baseline_50`, 0 nierozliczalnych; `G7p.md`). Pełne teksty recenzji
  E7: `docs/recenzje/`. Środowisko `staging` tylko z `main` (API, 2.12.2026). R2 po przeliczeniu cech: 1,88 GB (+ok. 1,41 GB, szacunek +2–3 GB; panel
  Cloudflare 2.12.2026). Rozmiar `feature_values` (3.12.2026,
  `agents-report.yml` przebieg 47002897528): 400,9 MB razem, 2 789,7 MB przed i 208,0 MB po
  kompresji (192 z 206 chunków), cała baza 607,7 MB, zgodnie z szacunkiem. Od 2.12.2026 GitHub
  domyślnie blokuje `pull_request_target` w repozytoriach publicznych; `gate-guard` działa
  dzięki polityce Actions `gate-guard-pull-request-target` (Settings → Actions → Policies,
  utworzona przez właściciela 2.12.2026). Repozytorium było 1.12.2026 przez kilka
  godzin prywatne, co zablokowało `gate-guard` (pobiera `main` bez poświadczeń); przywrócone
  na publiczne przez właściciela.
- **E8 (ścieżka pracy):** zakres pracy zakończony, G8p zaliczona 02.12.2026
  (`docs/gates/G8p.passed.json`, dowód mixed: CI 46924572580 + `ml-report.yml` 46952483165,
  oba na `main` `6946cf4`; raport `docs/gates/G8p.md`, wyniki `docs/praca/raport-ml-24h.md`).
  Cały etap w jednym PR #164 (decyzja właściciela 01.12.2026; decyzje 1–9 w karcie E8
  roadmapy): moduł `goatcash.ml` (etykiety 24 h, zbiór z cech `fs-1p` liczonych ze świec,
  strażnik wycieku w 3 warstwach, walk-forward z purgingiem i przerwą embargo, LightGBM
  z kalibracją izotoniczną, 7 kwantyli z CQR, siatka 8 kombinacji, artefakt bez pickle
  z manifestem), agent `ml_forecaster` w rejestrze E7 z przypięciem identyfikatorem i pełnym
  SHA-256 manifestu, `ml-report.yml` (eksport kontem `goatcash_worker` w sesji tylko do
  odczytu), `ml-model.yml` i `install-model.sh`, G8p w `ci-ok`. Niezależna recenzja części
  z sekretami 02.12.2026: 1 ważne i 6 drobnych ustaleń poprawionych z testami; mutacje
  02.12: 32, wykryte 31, 1 równoważna. Po scaleniu: `deploy-staging` 46924572817 (OK),
  `ansible-staging` 46951671502 (`failed=0`), `ml-report` 46952483165 (64 min). Wynik: brak
  przewagi w kierunku 24 h (Brier 0,2498 = częstość wzrostów, AUC 0,527, ECE 0,0199, model
  prawie stały), kwantyle lepsze od klimatologii o 3,9% (pinball), pokrycie q10–q90 82,8%
  (cel 75–85%); artefakt `200e2fe1ac3240eb`. PR z dowodem #171: raport, `G8p.passed.json`,
  statusy, lekcje i przypięcie artefaktu w `ml_forecaster.json` (pełny SHA-256 manifestu
  `200e2fe1…3654` sprawdzony przez właściciela z artefaktu przebiegu). `ml-model.yml`
  46977269556 (02.12.2026, zgoda właściciela): artefakt zainstalowany, worker zrestartowany;
  właściciel sprawdził przez API: `ml_forecaster` `active` z wersją `200e2fe1ac3240eb`,
  dowód BTC z 2026-12-02 23:00 UTC razem z 6 agentami E7.
  **Audyt 03.12.2026** (niezależny agent, `docs/recenzje/E8-audyt.md`): DO POPRAWY, dowód
  ważny i liczby bez zmian, ale 6 warstw „bez zaglądania w przyszłość” bez testu (18 z 42
  mutacji audytora przeżyło), status agenta liczony inaczej niż w E7, nieaktualny stan
  staging. Poprawki w PR #174 (wszystkie ustalenia, decyzje właściciela
  03.12.2026 w karcie E8 i `docs/gates/G8p.md`, sekcja „Audyt E8”): testy warstw z atrapami
  modeli, status jak w E7 (ECE połączonej próby; przypięty artefakt eksperymentalny), próg
  przewagi 0,001, pełny SHA-256 manifestu w raporcie, `install-model.sh` odmawia artefaktu
  nieprzypiętego w obrazie (krótka niezależna recenzja), testy workflow i wolumenu; po
  poprawkach 37 z 37 mutacji wykrytych. PR #174 scalony (`6a09523`, CI 47086157573,
  `deploy-staging` 47086157386 zielone). Dowód G8p odświeżony: nowy przebieg
  `ml-report.yml` 47093743896 na `6a09523` (zgoda właściciela 03.12.2026), raport nowym kodem:
  Brier 0,2497 (brak przewagi), ECE połączonej próby 0,0327 (nie eksperymentalny według
  reguły E7; 6 z 10 foldów > 0,05), pinball −3,8%, pokrycie q10–q90 82,8%; nowy artefakt
  `abd4ae06f92a38d3` przypięty w PR #175 (`7de9c68`); `ml-model.yml` 47119157823 (zgoda
  właściciela) zainstalował go po wdrożeniu przypięcia i zrestartował workera. Właściciel
  sprawdził przez API 03.12.2026 ok. 15:20 UTC: dowody `ml_forecaster` dla BTC, ETH, SOL
  i XRP z `as_of` 15:00 UTC z artefaktu `abd4ae06f92a38d3`, kwantyle zgodne z `facts`.
  Poprzedni artefakt `200e2fe1ac3240eb` zostaje na wolumenie (wycofanie = przypięcie).
  Ciągłość publikacji sprawdzona w E9 (dowody z 21:00 i 23:00 UTC 03.12.2026); rozliczenie
  prognoz modelu w Ledgerze otwarte (sekcja E9 wyżej); wynik walk-forward modelu ML
  w `/v1/agents/{name}/metrics` zrobiony w E9 (PR #178, blok `walk_forward`).

- **E12a (ścieżka pracy):** zakres pracy zakończony 01.12.2026; sprawdzenia E12a PASS na
  `main` (przebiegi 46546482913 i 46558149186 po poprawkach audytu, `docs/gates/G12p.md`;
  niezależny audyt 01.12.2026 i PR domknięcia: kontrola makiet, sprostowanie o `gate_pass`). PR-y: #157 (persony, zadania, architektura informacji,
  specyfikacja ekranów i 19 komponentów, tokeny z testem kontrastu i daltonizmu, makiety
  lo-fi, `G12p.yaml` ze wszystkimi kryteriami G12p), #158 (makiety):
  plik w Figma Free <https://www.figma.com/design/lorLyyNtvnq9MW2aEi3Hcd/GoatCash-GUI>,
  eksport 18 plików w `docs/praca/gui/eksport/`, wtyczka Figmy w
  `docs/praca/gui/narzedzia/figma-wtyczka/`, dokumentacja zamknięcia. Makiety wykonał
  asystent przez computer use (01.12.2026, odstępstwa od `figma.md` w
  `docs/praca/gui/README.md`). Decyzje właściciela: G12p od E12a ze wszystkimi kryteriami
  (30.11.2026), para kolorów `#1565C0`/`#BF360C` (30.11.2026), wyjątek
  `check-added-large-files` dla `design-system.pdf` (01.12.2026). G12p zaliczana dopiero
  po E12b.

- **E6 (ścieżka pracy):** zakres pracy zakończony, G6p zaliczona 29.11.2026
  (`docs/gates/G6p.passed.json`, dowód ci: przebieg 46269778815; raport `docs/gates/G6p.md`).
  PR-y: #137 (endpointy rynkowe tylko do odczytu, RFC 9457, kursor, nagłówki, CORS,
  migracja 0005 `assets.public_id`, Schemathesis, konto bazy `goatcash_api`), #138 (cache
  w Valkey z unieważnianiem po `candle.closed` przez XREAD), PR zamykający (G6p w `ci-ok`,
  raport, dokumentacja). Decyzje właściciela 28–29.11.2026: D1–D5 (karta E6 w roadmapie),
  konto `goatcash_api` z SELECT tylko na tabelach rynkowych i hasłem tworzonym na serwerze
  przez `deploy.sh` (bez SOPS; niezależna recenzja zmiany sekretów w PR #137). Na staging
  api czyta bazę tym kontem (wdrożenie 46263928480) i ma cache w Valkey.

- **E5 (ścieżka pracy):** zakres pracy zakończony, G5p zaliczona 27.11.2026
  (`docs/gates/G5p.passed.json`, dowód ci: przebieg 46187736257, odnowiony po audycie, pierwszy 46053939823; raport `docs/gates/G5p.md`).
  PR-y: #133 (`MarketView(as_of, known_at)`, 19 cech `fs-1p` w Polars, testy G5p), #134
  (migracja 0004, zapis cech w Postgresie, zadanie po `candle.closed`, `features.ready` v2,
  konsument strumienia, przekaźnik z filtrem typów), PR zamykający (G5p w `ci-ok`, raport,
  wzory w `metody.md`). Decyzje właściciela 27.11.2026 (karta E5): klucz cech
  `(asset_id, quote_asset_id)` + `status`, `known_at` tylko w replay, worker na staging
  w E7, korelacja BTC z BTC = `not_applicable`. Worker nie działa jeszcze na staging
  (tabela `feature_values` na staging pusta do E7).
  Audyt E5 (28.11.2026, PR z gałęzi `claude/E5-audyt-poprawki`): próg wartości
  referencyjnych bezwzględny < 1e-9 (wcześniej względny), połowa chwil testu point-in-time
  na pełnej godzinie, test MACD vs `talib.MACD`, opis ograniczenia `ingested_at` z E4,
  ADR-0003 (correlation_id, filtr typów), lekcje.

- **E4 (ścieżka pracy):** zakres pracy zakończony, G4p zaliczona 27.11.2026
  (`docs/gates/G4p.passed.json`, dowód mixed: CI 45973429769 + `data-report.yml`
  45981882350; raport `docs/gates/G4p.md`). PR-y: #129 (moduł `marketdata`, G4p), #130
  (sonda z Amsterdamu: OKX i Bybit 20/20 par od 2023-01-01), #131 (proces `ingest` na
  staging, raport danych, kasety Bybit), PR zamykający (G4p w `ci-ok`, raport, dokumentacja).
  Na staging działa usługa `ingest` (co godzinę, 2 min po pełnej): 20 par × OKX i Bybit,
  1,37 mln świec od 2023-01-01, kompletność 100%, 0 luk. Wstrzymanie bez zatrzymania usługi:
  `GOATCASH_INGEST_PAUSED=1`. Podział PR 2 na 2a i 2b (4 PR-y zamiast 3): zgoda właściciela
  27.11.2026. Odkryte i poprawione: ruleset wymaga podpisu każdego commitu w PR (`CLAUDE.md`,
  tryb pkt 3; lekcja E4).

- **E0:** zakończony, G0 zaliczona (`docs/gates/G0.passed.json`, dowód lokalny). R2 i bot
  Telegram zamknięte dowodem z E3 (roadmapa E0, punkty 4 i 7; decyzja właściciela
  26.11.2026); Resend (klucz API i sprawdzenie) przechodzi do produktu (E13). PR 0
  (`doctor.sh`: R2 i Telegram) nie jest już potrzebny; gałąź `claude/E0-doctor-r2-telegram`
  do usunięcia przez właściciela.
- **E1:** zakończony i domknięty, G1 zaliczona (`docs/gates/G1.passed.json`, przebieg 45027155138).
  - PR #1 (E1), #12 (dokumentacja w repo, dowody bramek), #13 (`gate-guard`) scalone.
  - Wymagane checki `main`: `ci-ok` i `gate-guard`.
- **E2:** zakończony, G2 zaliczona (`docs/gates/G2.passed.json`, przebieg 45144539739;
  raport `docs/gates/G2.md`). Zasady współpracy z asystentem w `CLAUDE.md` (PR #16).
  - Wymagane checki `main`: `ci-ok` (od teraz z bramkami G1 i G2) i `gate-guard`
    (przez `pull_request_target`, z `main`).
- **E3:** zakończony, G3 zaliczona 25.11.2026 (`docs/gates/G3.passed.json`, dowód mixed;
  raport `docs/gates/G3.md` z dowodami, próbami nieudanymi i odstępstwami). Staging działa:
  `https://api.goatcash.app/v1/health`. Wymagane checki `main`: `ci-ok` (od teraz z G1–G3)
  i `gate-guard`.
  - PR-y po dużym PR: #92 (certyfikat i sekrety SOPS), #94 (Ansible na Ubuntu 24.04),
    #96 (alerty i Lynis), #98 (`backup-now`), #100 (`restore-test`), #102 i #105
    (odtworzenie od zera, czekanie na koniec recovery), PR zamykający E3.
  - Infrastruktura (adresy po odtworzeniu od zera 25.11.2026): A1 `143.47.189.234`,
    executor (zarezerwowane IP) `158.101.201.247`; obie maszyny w Tailscale.
- **Rozliczenie E3 (25–26.11.2026, przed E4):** właściciel: „musimy zrobić wszystko co nie
  zostało zrobione. wszystko ma być jak w dokumentacji”. Zrobione: #110 (Trivy arm64,
  obrazy bazowe po digeście), #113 (`make ansible-test` w G3, poprawka pliku wymiany),
  #114 (pełna aktualizacja, poprawki co godzinę, restart 03:30), #115 (logi kontenerów
  do Loki: 5643 linie w 30 min po wdrożeniu). Na serwerach: `ansible-staging` 45732122197
  (aktualizacja i restart obu), `external-scan` 45733147740 (0 portów, Lynis 0 ostrzeżeń
  na obu), #117 (przypięte odciski kluczy apt Docker i Tailscale, ADR-0007). #119 (metryka
  najstarszej kopii i alert „Retencja kopii nie dziala”, > 39 dni; reguła w Grafanie
  `inactive ok`), #121 (ślady OTel z api do Tempo). Ten PR: dokumentacja rozliczenia (G3.md, ADR-0007, testy.md,
  roadmapa, runbook wymiany serwera, lekcje), kopia ACL Tailscale. Decyzje właściciela
  26.11.2026: ACL w konsoli z kopią w repo, IAM executora w E14b, dwie ścieżki (ADR-0008).
  **Po E3, przed E4:** PR 0 z E0 (`doctor.sh`: R2 i Telegram, Tailscale na liście kont,
  ponowny dowód G0). **Do sprawdzenia:** plan Grafana Cloud po okresie próbnym (wybrany Free 05.12.2026),
  usunięcie kopii przez retencję (od ok. 25.12), minuty Actions (odnowienie 1.12).
- **Następny: E4 w ścieżce pracy** (pozyskiwanie danych rynkowych; wymaga G3, sprawdzone
  26.11.2026: `gate_guard.py --labels E4 --ref origin/main` → „E4 wymaga G3: zaliczona
  (dowód sprawdzony)”). Nowa rozmowa w chmurze z `docs/start-nowej-rozmowy.md`; pierwszy PR
  E4: `gates/G4p.yaml` i job `gate-next` dla G4p.
  - Sieć OCI utworzona przez właściciela (Terraform, 28 zasobów: VCN, podsieci,
    Security Lists, NSG 443 tylko z Cloudflare); polityka limitów `goatcash-always-free`.
  - Konta i tokeny zewnętrzne zweryfikowane (HTTP 200): R2, Cloudflare, Tailscale (ACL
    z testami, federacja OIDC dla CI), Grafana Cloud, Better Stack, bot Telegram.
  - **Duży PR E3 (24.11.2026, jawne odstępstwo od „jedna rzecz na PR”):** właściciel:
    „zróbmy PR naraz, trzeba przyspieszyć, testować będziemy na końcu”. PR 7–18 z planu
    w jednej gałęzi `claude/E3-infra-staging` (Terraform maszyn, Vault, Cloudflare,
    obserwowalność; Ansible; Compose; pgBackRest; workflow deploy/ansible/restore/scan/
    alert-drill; cosign; runbooki). Szczegóły i odstępstwa: ADR-0007, punkt 6.
    Molecule (wpis w PR 10 planu, nie w roadmapie) pominięte: role sprawdza ansible-lint
    (profil production), prawdziwy przebieg `ansible-staging.yml` i Lynis w `external-scan`.
- **Do uwzględnienia w planie E3** (wynik przeglądu E2):
  - obraz platformy bez `alembic.ini` (migracje nie ruszały z obrazu): naprawa w PR 4,
    test `make image-migration-test` (sprawdzenie `image-migrations` w G3);
  - model `Evidence` w FastAPI nie jest generowany z JSON Schema; zgodność pilnują tylko
    testy na przykładach kontraktu (do rozważenia generowanie albo test strukturalny).

## Plan E3 (zaakceptowany 23.11.2026; PR-y z etykietą `E3`, jedna rzecz na PR)

Decyzje właściciela (23.11.2026, propozycje asystenta zaakceptowane bez zmian):

- **D1 tryb lokalny:** asystent pracuje w Claude Code na Macu właściciela, w `git worktree`,
  na gałęziach `claude/E3-…`, z blokadami tylko w tym projekcie (`.claude/settings.local.json`,
  poza git; `docs/start-nowej-rozmowy.md`, „Blokady sesji lokalnej”); właściciel commituje
  podpisane, otwiera PR i scala. Komendy z kluczami chmury uruchamia właściciel.
- **D2 dysk:** boot A1 50 GB + boot mikro-VM 50 GB + wolumen danych 100 GB = 200 GB
  (limit Always Free); jawne odstępstwo od 150 GB z roadmapy, zapis w ADR-0007.
  Limity Always Free potwierdzone 23.11.2026 (ADR-0007): A1 1500 OCPU-h i 9000 GB-h/mies.,
  czyli jedna maszyna 2/12 naraz (odtwarzanie: najpierw zniszcz, potem twórz).
- **D3 stan Terraform:** OCI Object Storage (Always Free), wersjonowanie i blokada stanu
  (do weryfikacji w dokumentacji przed PR 6).
- **D4 dowód G3 mieszany:** przebieg CI na `main` + przebiegi GitHub Actions z ID
  sprawdzane przez `gate-guard` (deploy, test odtworzenia, nmap, Lynis) + lokalny raport
  odtworzenia od zera z czasem; zmiana `gate_guard` z niezależnym recenzentem.
- **D5 SSH tylko przez Tailscale** (22 zamknięty w Security List i `ufw`).
- **D6 Lynis:** „0 Warnings” (doprecyzowanie z `accepted`).
- **D7 Sentry:** przepięcie na konto projektu w E6.
- **D8 Compose:** kontener `api` (obraz `platform`) dla `/health` i testu dymnego;
  rekord `app.` bez backendu do E12.

| #   | Gałąź                              | Zakres                                                                                     | Stan        |
| --- | ---------------------------------- | ------------------------------------------------------------------------------------------ | ----------- |
| 0a  | `docs/E3-tryb-lokalny`             | tryb lokalny i zasada zgody na koszty w `CLAUDE.md`, blokady sesji, lekcja `push --delete` | ⏳          |
| 0   | `feat/E0-doctor-r2-telegram`       | `doctor.sh`: R2 i Telegram; zbędny: ⚠️ E0 zamknięte dowodem z E3 (26.11.2026)              | zbędny      |
| 1   | `docs/E3-adr-infra`                | ADR-0007: D2–D6, model dowodu, budżet Always Free                                          | ✅ (PR #76) |
| 2   | `ci/E3-bramka-g3`                  | `gates/G3.yaml` (czerwona), szkic `G3.md`, job G3 poza `ci-ok`                             | ✅ (PR #78) |
| 3   | `ci/E3-dowod-mieszany`             | `gate_pass.py`/`gate_guard.py`: dowód mieszany + testy obejścia, niezależna recenzja       | ✅ (PR #80) |
| 4   | `fix/E3-obraz-alembic`             | `alembic.ini` i migracje w obrazie; test `upgrade head` z obrazu                           | ✅ (PR #82) |
| 5   | `ci/E3-narzedzia-iac`              | Terraform, tflint, ansible-lint, trivy config w `make tools`/`audit`                       | ✅ (PR #84) |
| 6   | `feat/E3-tf-oci-siec`              | VCN, podsieci, Security Lists (443 tylko z Cloudflare, bez 22)                             | ✅ (PR #86) |
| 7   | `feat/E3-tf-oci-maszyny`           | A1 2/12, wolumen, mikro-VM, zarezerwowane IP                                               | ✅ (PR #90) |
| 8   | `feat/E3-tf-oci-vault`             | Vault, klucz główny; polityka instancji executora przeniesiona do E14b (ADR-0007, 26.11)   | ✅ (PR #90) |
| 9   | `feat/E3-tf-cloudflare`            | `api.`/`app.`, proxy, SSL Full strict, WAF, limit zapytań, R2, Origin CA, tokeny           | ✅ (PR #90) |
| 10  | `feat/E3-ansible-hardening`        | użytkownik, SSH kluczem, fail2ban, aktualizacje, ufw, swap, journald; Molecule             | ✅ (PR #90) |
| 11  | `feat/E3-ansible-docker-tailscale` | Docker, Tailscale; ACL w konsoli, kopia `infra/tailscale/acl.hujson` (ADR-0007, 26.11)     | ✅ (PR #90) |
| 12  | `feat/E3-compose-staging`          | Postgres 17 + Timescale + pgvector, Valkey AOF, Caddy, otel, exportery, `api`              | ✅ (PR #90) |
| 13  | `feat/E3-pgbackrest`               | pełna/przyrostowa/WAL, szyfrowanie, retencja 30 dni; test w CI (`posix`, nie MinIO; PITR)  | ✅ (PR #90) |
| 14  | `ci/E3-test-odtworzenia`           | cotygodniowe odtworzenie z R2 do czystej instancji, 100% tabel (F-02)                      | ✅ (PR #90) |
| 15  | `feat/E3-obserwowalnosc`           | OTel → Grafana Cloud, pulpity, 3 alerty, e-mail i Telegram, Better Stack                   | ✅ (PR #90) |
| 16  | `ci/E3-deploy-staging`             | `deploy-staging.yml`: Tailscale, cosign, pull/up, migracje, test dymny, rollback           | ✅ (PR #90) |
| 17  | `docs/E3-runbooki`                 | odtworzenie z kopii, rotacja sekretów, wymiana serwera                                     | ✅ (PR #90) |
| 18  | `docs/E3-g3`                       | bramka, raport, dowód, „Stan realizacji E3”, README, lekcje                                | ✅ ten PR   |

## Plan E2 (zrealizowany; PR-y z etykietą `E2`, jedna rzecz na PR)

| #   | Gałąź                      | Zakres                                                                                       | Stan             |
| --- | -------------------------- | -------------------------------------------------------------------------------------------- | ---------------- |
| 0   | `docs/E2-spojnosc-g1`      | nagłówek `G1.md` (zaliczona), tytuł roadmapy E0–E18, ten plan (PR #18)                       | ✅               |
| 0a  | `ci/E2-gate-guard-wyscig`  | `gate-guard`: etykiety z API, bez `opened` i bez anulowania przebiegów (PR #20)              | ✅               |
| 1   | `ci/E2-bramka-g2`          | `gates/G2.yaml` + szkic `docs/gates/G2.md`; bramka czerwona, dopóki nie ma treści            | ✅ (PR #22)      |
| 2   | `docs/E2-adr`              | ADR-002 model danych, 003 Valkey Streams, 004 uwierzytelnianie, 005 bramka LLM, 006 executor | ✅ (PR #24)      |
| 2a  | `docs/E2-auth-drift-e6`    | porównanie schematu Better Auth przeniesione z G2 do E6/G6 (zgodnie z roadmapą)              | ✅ (PR #27)      |
| 3   | `feat/E2-migracja-0001`    | Alembic, migracja 0001, test `upgrade head` / `downgrade base` (testcontainers)              | ✅ (PR #30)      |
| 4   | `feat/E2-schematy-zdarzen` | JSON Schema 8 zdarzeń z `schema_version`, testy poprawnych i błędnych przykładów             | ✅ (PR #32)      |
| 5   | `feat/E2-evidence-v1`      | kontrakt `Evidence` v1 + testy                                                               | ✅ (PR #34)      |
| 6   | `feat/E2-openapi`          | szkic OpenAPI 3.1 z FastAPI `/v1`, Spectral w CI, klient TS w `packages/contracts`           | ✅ (PR #36)      |
| 7   | `docs/E2-wymagania`        | F-xx i NF-xx w `docs/wymagania.yaml` + skrypt kompletności                                   | ✅ (PR #40)      |
| 8   | `docs/E2-stride`           | model zagrożeń STRIDE: API, executor, panel administratora                                   | ✅ (PR #43)      |
| 9   | `docs/E2-c4`               | diagram C4 (kontekst, kontenery) w Mermaid                                                   | ✅ (PR #44)      |
| 10a | `ci/E2-gate-guard-target`  | luka: PR mógł podmienić `gate-guard.yml`; `pull_request_target` (dowód: szkice #50, #51)     | ✅ (PR #46, #48) |
| 10  | `docs/E2-g2`               | bramka na `main`, raport `G2.md`, `G2.passed.json`                                           | ✅ (PR #54)      |

Domknięcie E2 (po G2): PR #58 (prompt nowej rozmowy, ograniczenia sesji), #59 (ponowienia
`curl` w `make tools`, zamyka #25), #64 (progi wymagań zaakceptowane, F-36), #66 (README
po E2 i test aktualności), #68 (NF-06 zgodne z roadmapą), PR z tabelą „Stan realizacji E2”
w roadmapie i `docs/lekcje.md`.

Decyzje właściciela do planu (22.11.2026):

- Wymagania w `docs/wymagania.yaml` (sprawdzane skryptem), C4 w Mermaid.
- Test migracji (testcontainers) tylko na ubuntu: runnery macOS w GitHub Actions nie mają
  Dockera. Na macOS bramka G2 sprawdza schematy, Spectral i wymagania. Jawne odstępstwo,
  zapisane w `docs/gates/G2.md`.
- Tabele Better Auth tworzy nasza migracja Alembic (jedno źródło schematu). Wykrywanie
  rozjazdu po aktualizacji Better Auth opisuje ADR-0004; sprawdzenie powstaje w E6 razem
  z konfiguracją Better Auth i należy do G6 (właściciel zostawił wybór asystentowi: zgodnie
  z roadmapą, bez dokładania pracy do E2).

## Otwarte sprawy

- #141 i #155 zamknięte: `ingest` łączy się kontem `goatcash_ingest` z jawnymi uprawnieniami
  do tabel i kolumn, bez ról grupowych (#165, E7; ADR-0002), migracje osobną usługą `migrate`.
  #139 (kolektor OTel jako root widzi
  sekrety kontenerów) wymaga przebudowy sekretów na pliki zamiast zmiennych środowiska
  (Postgres, pgBackRest, eksporter, api, ingest): do decyzji właściciela; #140 na produkt.
  Recenzja #154: luki asercji (opcja ADMIN członkostwa, własność obiektów, uprawnienia do
  funkcji, bazy, parametrów, uprawnienia domyślne) poprawione w obu skryptach kont (`pg_shdepend`).
- E6, audyt 30.11.2026 (zaakceptowany przez właściciela): poprawki dokumentacji (STRIDE,
  ADR-0002 i ADR-0003 „Zmiany”, C4, runbook rotacji, karta E6, F-09, `fundamenty.md` 0.3,
  `docs/praca/api.md`), test G6p z prawdziwym `ensure-api-role.sh` (PR #152), ponowna
  recenzja poprawek sekretów. Doprecyzowanie kryterium migracji G6p zaakceptowane 30.11.2026.
- **Z projektu GUI (E12a), do decyzji w kolejnych etapach** (`docs/praca/gui/architektura-informacji.md`):
  kwantyle: rozstrzygnięte w E8 (01.12.2026: model 7 kwantyli, `Evidence` 5 kwantyli
  kontraktu, q10/q90 w `facts`; kontrakt i stożek bez zmian); API v1 nie ma
  endpointu cech `fs-1p` (wskaźniki na wykresie aktywa): decyzja w E7 albo E12b.
- **deploy-staging 46558149172 (01.12.2026) czerwony:** sprawdził pierwszą próbę CI
  46558149186 (G3 padł na chwilowym błędzie pamięci podręcznej ansible-galaxy); druga
  próba CI zielona, wdrożenie nie powtórzone, więc staging ma 9c7e6e4. Commit 490656c (#160)
  zmienia tylko dokumentację GUI i narzędzia, bez wpływu na staging.
- Staging, ostatni `external-scan`: 46473134786 (30.11.2026), Lynis 0 warnings na obu
  serwerach (PKGS-7392 nie występuje).
- **E12b, do decyzji:** CORS API wpuszcza tylko `https://app.goatcash.app`; rozwój `apps/web`
  na `localhost` wymaga albo zapytań do API po stronie serwera (Next.js), albo dodatkowego
  origin w trybie deweloperskim (decyzja przy E12b, nie wcześniej).
- Dependabot: zasady i uv w sekcji E9 wyżej („Dependabot (stan 28.12.2026)”); terminy w raporcie
  codziennego przeglądu.
  Wpis historyczny (stan 04.12.2026, drugi audyt E9, D7): otwarte #145 i #146 (uv 0.13.12 w obrazach), #148 (ccxt 4.5.94), #149
  (ta-lib 0.8.3.post1), #150 (Schemathesis 4.34.2); #144, #147 i #151 scalone wcześniej.
  #150 od 08.12.2026 (reguła 2 tygodni; Schemathesis przypięte dokładnie, wynik G6p
  zależy od generatora); #149 do ponowienia (chwilowy błąd pamięci podręcznej
  `ansible-galaxy` w G3, log joba 141491280288); #146 wymaga razem podbicia wersji uv
  w `ml-report.yml` (test `test_report_jobs_pin_uv_version` porównuje ją z obrazem). Żaden
  nie dotyczy E9.
- E6: zgłoszenia `tech-debt` z recenzji zmiany sekretów: #139 (kolektor OTel jako root widzi
  sekrety kontenerów), #140 (konto api: tabele tymczasowe i large objects); #141 zamknięte
  (E7, #165). Gałęzie `claude/E6-api-odczyt`,
  `claude/E6-cache-valkey`, `claude/E6-g6p` do usunięcia po scaleniu (jeśli GitHub nie usunie
  ich sam).
- Podpis PR asystenta: commit podpisany przez GitHuba z sesji w chmurze nie jest możliwy
  (REST `git/commits` zablokowany przez proxy, narzędzia MCP wymagają pełnej treści plików);
  podpis zostaje po stronie właściciela (`CLAUDE.md`, tryb pkt 3, bez zmian).
- **`ingested_at` nadpisywane przez upsert E4 (zamknięte decyzją 1.12.2026):** bez zmiany
  w E7, wersje świec w ścieżce produktu (z testem live vs replay). `first_ingested_at`
  (rekomendacja audytu E5) odrzucone: replay pokazałby poprawioną cenę przed jej poprawką
  (zaglądanie w przyszłość wartości); obecna luka do chwili aktualizacji jest zachowawcza.
  E7 nie używa replay z `known_at`. Zapis: `docs/gates/G5p.md`, karta E7 w roadmapie.
- E3 (zakończony): infrastruktura utworzona przez właściciela (plan → zgoda → uruchomienie):
  `oci-trwale`, `oci`, `cloudflare`, `observability`; tokeny R2 (zapis: pgBackRest, odczyt:
  test kopii), `staging.enc.yaml`, sekrety środowisk `staging` i `staging-readonly`, dwa
  klienty OIDC Tailscale (subject w formacie niezmiennym repozytorium), klient OAuth
  `goatcash-terraform` z tagiem-właścicielem. Szczegóły: ADR-0007 pkt 6, `docs/gates/G3.md`.
- E3: środowisko `staging` **bez wymaganego recenzenta, tylko gałąź `main`** (decyzja
  właściciela 24.11.2026): recenzent blokował automatyczne wdrożenie z `main`
  i odtworzenie „bez ręcznych kroków” (G3); roadmapa wymaga zatwierdzania tylko dla
  `production`. Ochrona: ruleset `main` (tylko właściciel scala), środowiska tylko z `main`.
- E3: Grafana Cloud po okresie próbnym: właściciel wybrał 05.12.2026 „Switch to Free after
  trial ends” (nie płatny Pro pay-as-you-go), zgodnie z `fundamenty.md` i ADR-0007. Po końcu
  okresu próbnego (ok. 6.12.2026) przechowywanie danych 14 dni i limity planu Free
  (zbieranie co 60 s, do 10 tys. aktywnych serii). Do sprawdzenia po 6.12: pulpity i alerty
  dalej z danymi, brak komunikatu o przekroczeniu limitu w „Usage Insights”.
- E0: R2 i bot Telegram ✅ z dowodem z E3 (R2: kopie pgBackRest i `restore-test`
  45502801764; Telegram: `alert-drill` 45494553367). Resend: tylko konto; domena
  `goatcash.app` w Resend, klucz API i sprawdzenie w E13 (⏸ produkt).
- Sentry na koncie prywatnym: przepięcie na konto projektu ⏸ produkt (w ścieżce pracy
  Sentry nie jest używany).
- Graphify wyłączony do końca pracy (decyzja właściciela 26.11.2026; wyłącza właściciel
  w ustawieniach GitHub App). **Do sprawdzenia:** na PR #130 (27.11.2026) pojawił się check
  „Graphify Formal Verification” (neutralny), więc aplikacja nadal działa na repozytorium.
- E4: środowisko sesji asystenta „crypto_inteligence_app” (własne, z dostępem do
  `www.okx.com` i `api.bybit.com` do nagrań kaset; Bybit blokuje kraj sesji, kasety Bybit
  nagrywa `marketdata-probe.yml` na serwerze). Repozytorium jest publiczne (`gh repo view`, 26.11.2026).
- Błędy asystenta z E0–E2 i jak ich unikamy: `docs/lekcje.md`.
- Stary ruleset „Protect main” usunięty przez właściciela (API 23.11.2026: aktywny tylko
  `main-protection`).
- Potwierdzone przez właściciela 23.11.2026: ustawienia Actions („Require approval for all
  external contributors”, „Require actions to be pinned to a full-length commit SHA”)
  i poprawne renderowanie `docs/architektura/c4.md` na GitHubie.
- Zgłoszenia `tech-debt` otwarte: #60 (uszkodzony plik dowodu → wyjątek w `gate_guard`),
  #61 (paginacja jobów > 100), #62 (stary `coverage.xml` w progu pokrycia).
- Nowy klucz Anthropic przed 19.02.2027.
- Graphify: uwagi z PR #12 i #13 przejrzane przez konektor 23.11.2026 (Graphify udostępnia
  5 najważniejszych z 18; triaż w rozmowie o domknięciu E2, drobiazgi jako zgłoszenia
  `tech-debt`). Limit przeglądów Graphify (10/miesiąc) wyczerpany na E1: PR-y E2 nie miały
  przeglądu Graphify; odnowienie 1.12.2026.
- Atrybucja „Data by CoinGecko” w interfejsie: w E12.
- Logo w README (PR #28, poza planem E2, zgłoszone przez właściciela).
- Migracja 0001 (PR 3): `make db-migration-test` wymaga Dockera (u właściciela Docker Desktop,
  w CI job G2 na ubuntu); w `make test` test migracji jest wyłączony markerem `migration`.
- Progi `source: doprecyzowanie` w `docs/wymagania.yaml` zaakceptowane lub zmienione przez
  właściciela 23.11.2026 (pole `accepted` i `note`, wymagane przez `make requirements-check`);
  F-23 rozdzielone na F-23 (pułapka z przyszłą ceną) i F-36 (przeuczenie: DSR/PBO).
- NF-06: `source: roadmapa` (WCAG 2.2 AA oznacza w axe 0 critical i 0 serious); wiersz
  „Dostępność UI” w `testy.md` ujednolicony.
- Zgłoszenie #25 (`tech-debt`, ponowienia `curl` w `install-tools.sh`) zamknięte przez PR #59.
- Ryzyko przyjęte (G2.md): PR może zmienić `ci.yml`; ochrona przez przegląd `.github/`,
  zatwierdzanie workflow z forków (zalecane: „Require approval for all external
  contributors”) i `gate-guard` z `main`.

## Jak pracujemy (skrót; pełne zasady: `CLAUDE.md` i `CONTRIBUTING.md`)

- **Teraz (ścieżka pracy):** asystent w sesji w chmurze sam pisze kod i testy, wypycha
  gałąź `claude/E<nr>-…`, otwiera właściwy PR z etykietą etapu i poprawia go do zielonego
  CI; właściciel przegląda i scala Squash and merge w GitHubie. 1–3 PR-y na etap,
  dokumentacja przy domknięciu etapu, bez niezależnego recenzenta (poza zmianami kontroli
  bramek i sekretów) i bez Graphify.
- **Po powrocie do produktu:** szkic `claude/…` do testu CI, właściciel przenosi zmianę na
  swoją gałąź (podpis SSH), jedna rzecz na PR, triaż uwag Graphify i Copilota
  (`CLAUDE.md`, „Zasady współpracy”).
- PR-y Dependabota mają etykietę `dependencies` (gate-guard je przepuszcza); duże wersje
  są wyłączone regułami w `.github/dependabot.yml`.
