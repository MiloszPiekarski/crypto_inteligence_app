# ADR-0012: Mózg AI: plan docelowy systemu decyzji (etap E20)

- **Status:** przyjęta jako plan (specyfikacja właściciela z 13.12.2026, przekazana
  16.12.2026: „wszystko masz najpierw dać do dokumentacji całego repo w odpowiednie
  miejsca i zbudować plan działania w tych dokumentacjach, a potem jak testować to”).
  Szczegóły wykonania to decyzje asystenta M1–M14 (M1–M10 tutaj, M11–M14 w karcie E20
  roadmapy; zgoda ogólna właściciela 13.12.2026,
  „daje zgody na wszystko w obrębie projektu”; właściciel może każdą zmienić). Sprawy
  właściciela W1–W5 (sekcja „Decyzje właściciela”): **W1, W2 i W5 rozstrzygnięte
  16.12.2026** według rekomendacji asystenta (właściciel: „zrób tak, żeby było jak
  najlepiej, ma być OGIEŃ”); W3 i W4 wymagają kwoty albo konsoli właściciela, więc do jego
  „tak” obowiązuje wariant bezpieczny.
- **Data:** 2026-12-16
- **Etap:** E20 (kroki M1–M3, podetapy E20a–E20c, bramki G20a–G20c), E21 (M4–M6,
  E21a–E21c, G21a–G21c); krok M7 to etap bota E14 (G14b, G14c)
- **Źródło:** specyfikacja [`docs/dokumentacja/mozg-ai.md`](../dokumentacja/mozg-ai.md),
  roadmapa (sekcja „Ścieżka Mózgu AI”, karty E20 i E21), `testy.md` sekcja 3c, wymagania
  F-48–F-53 w `docs/wymagania.yaml`, `fundamenty.md` sekcja 0.6.

## Kontekst

Właściciel opisał docelowy „mózg” aplikacji: 12 modułów (dane na żywo, silnik cech,
detektor reżimu, skanery okazji, zespół modeli ML z oceną okazji, analityk LLM, silnik
decyzji, strażnik ryzyka, laboratorium, uczenie ciągłe, panel, bot), które z danych na
żywo robią **kartę decyzji** z klasą A, B albo Obserwacja, a strażnik ryzyka (zwykłe
reguły, nie AI) ma nad nią prawo weta. Specyfikacja ma własną kolejność budowy (7 kroków,
każdy kończy się testem) i progi ekonomiczne, które system musi spełnić na danych, których
nie widział, zanim dotknie prawdziwych pieniędzy.

Stan repozytorium 16.12.2026 (odczyt kodu, nie założenia):

- **Jest:** ingest świec **1 h przez REST** (OKX i Bybit przez ccxt, 20 par, od 2023 r.),
  funding, OI i premia co godzinę, kontrola jakości danych (`marketdata/_impl/dq.py`,
  `gaps.py`); cechy `fs-1p` (19 cech 1 h) z `MarketView(known_at)` point-in-time, ten sam kod
  w treningu i na żywo; magistrala Valkey Streams z outboxem (ADR-0003); TimescaleDB;
  Ledger prognoz i Evaluator (Brier, log loss, pinball, pokrycie); silnik sygnałów E19
  (etykieta trzech barier, LightGBM long i short, kalibracja izotoniczna, walk-forward
  z purgingiem i embargiem, strateg planu, strażnik przewagi, Ledger sygnałów, worker,
  API, carry, pasma conformal, granice dotknięcia); własny HMM agenta Reżim
  (`agents/_impl/hmm.py`); kwantyle LightGBM z korektą CQR (`ml/_impl/models.py`) i SHAP
  z `pred_contrib`; backtester zdarzeniowy 1 h (tylko long, prowizja i poślizg); brama LLM
  (Anthropic), Narrator, Adwokat, czat; strona Next.js (plan transakcji, `/sygnaly`,
  wykresy przyszłości); powiadomienia Telegram; schemat `bot.*` w migracji v0001.
- **Nie ma:** WebSocketów (metody adaptera zgłaszają `NotImplementedError`), świec 1 min,
  transakcji, arkusza zleceń, likwidacji, on-chain, newsów i makro (tabele
  `trades_agg_1m`, `orderbook_top`, `news_items`, `news_events` istnieją w v0001, ale nic do
  nich nie zapisuje); dwóch znaczników czasu na wiadomość; skanerów setupów; zespołu
  modeli rozkładowych w R, conformal ACI/EnbPI, detektora nowości, meta-labelingu, klas
  A/B; rejestru prób i korekty za liczbę prób; PSR, CUSUM, detekcji dryfu; strażnika
  ryzyka z twardymi limitami kapitału (`goatcash.bot_core` i executor są puste); karty
  decyzji w JSON i dziennika każdej decyzji (także „nie handluję”); trybów Paper,
  Półautomat i Automat.
- **Wyniki ścieżki sygnałów (uczciwie):** kierunek ceny na świecach 1 h nie ma przewagi
  (S0, S7: 28 wariantów, 4 lata poza próbą); przewaga pojawiła się tylko tam, gdzie jest
  przyczyna ekonomiczna (carry w 2024 r., S8/S9, w ostatnim roku bez sygnałów; kontrakty
  kwartalne w S12a, PR w toku). Specyfikacja zgadza się z tym wnioskiem („Brak przewagi
  oznacza brak transakcji”), więc najbardziej prawdopodobny wynik pierwszych miesięcy E20
  to głównie klasa Obserwacja. To jest poprawne zachowanie, nie porażka planu.
- **Serwer:** OCI A1 2 OCPU / 12 GB RAM, wolumen danych 100 GB (`infra/terraform/oci`).
  Dane minutowe i arkusz zleceń dla 20–30 par wymagają pomiaru miejsca przed włączeniem
  (decyzja M5).
- **Równoległa praca:** druga rozmowa właściciela realizuje kroki S10b–S13 (PR-y #341–#345,
  gałęzie `claude/E19-S1*`, migracje 0013 i 0014, pliki `signals/_impl/*`, tabela S
  w roadmapie, góra `stan-pracy.md`, koniec `metody.md`). E20 nie może jej przeszkadzać
  (prośba właściciela 16.12.2026).

## Decyzja

1. **Specyfikacja jest planem docelowym.** Plik `docs/dokumentacja/mozg-ai.md` jest czwartym
   dokumentem źródłowym (obok fundamentów, roadmapy i testów). Realizujemy go jako etap
   siedem kroków M1–M7 dokładnie w kolejności ze specyfikacji („Jak to zbudować:
   kolejność”): etap **E20** (M1–M3, bramki G20a–G20c), etap **E21** (M4–M6, G21a–G21c)
   i etap bota **E14** (M7, G14b i G14c); następny krok zaczyna się dopiero, gdy bramka
   poprzedniego ma dowód (`G<nr><faza>.passed.json`). Podział na dwa etapy wynika z tego,
   że kontrola bramek przyjmuje fazy a–c (decyzja M11 w karcie E20). Krok M0 to ta
   dokumentacja.
2. **Rozbudowa, nie przepisywanie** (decyzja M1). Tam, gdzie moduł już jest, E20 go
   rozszerza zamiast budować drugi: `marketdata` dostaje świece 1 min (proces WebSocket
   w osobnym module `goatcash.stream`, decyzja M26 w karcie E20),
   `features` dostaje zbiór minutowy z tym samym `MarketView`, `backtest` dostaje silnik
   minutowy z arkuszem i fundingiem, `ledger` i Ledger sygnałów zostają rejestrem przed
   faktem, etykieta trzech barier z `signals` jest uogólniona na bariery asymetryczne
   w R, HMM z `agents` jest punktem startu detektora reżimu, CQR z `ml` punktem startu
   przedziałów. Nowe moduły powstają tylko dla rzeczy, których nie ma:
   `goatcash.brain` (skanery, zespół, ocena okazji, klasy, silnik decyzji, karta
   decyzji) i `goatcash.news` (newsy, katalog zdarzeń,
   analityk LLM przez bramę LLM). Mapa „moduł specyfikacji → kod” jest w karcie E20.
3. **Strażnik ryzyka poza AI także w kodzie** (decyzja M2). Strażnik ryzyka powstaje
   w istniejącym, dziś pustym module `goatcash.bot_core`, który `fundamenty.md` (sekcja 2)
   opisuje jako „silnik ryzyka przed transakcją (współdzielony przez worker i executor)”.
   `goatcash.bot_core` nie importuje
   `brain`, `ml`, `signals`, `llm` ani `news` (kontrakt import-linter w CI, obok
   istniejących kontraktów `goatcash.<moduł>.api`); dostaje tylko kartę decyzji, stan
   kapitału, pozycji i jakości danych. Weto strażnika jest ostatnim krokiem przed kartą
   i przed botem; nic nie omija go w kodzie (test: każda ścieżka zapisu karty
   i intencji zlecenia przechodzi przez `bot_core.api.approve`).
4. **Stos ze specyfikacji tam, gdzie go nie mamy; obecny tam, gdzie jest równoważny**
   (decyzja M3): Valkey Streams zamiast Redis Streams (ten sam protokół, ADR-0003),
   TimescaleDB zamiast ClickHouse (już działa, point-in-time przez `ingested_at`
   i nowe `received_at`), Parquet jako surowe archiwum (nowe), Next.js + FastAPI zamiast
   Streamlit (specyfikacja: „Streamlit na start, później Next.js + FastAPI”; Next.js już
   jest), worker i GitHub Actions zamiast Prefect, własny rejestr modeli w bazie
   z artefaktami bez pickle przypiętymi SHA-256 (wzór z `signals/_impl/model.py`) zamiast
   MLflow na serwerze 12 GB (MLflow zostaje opcją, gdy rejestr w bazie przestanie
   wystarczać), własne miary dryfu (PSI, KS) zamiast Evidently. Biblioteki referencyjne
   (MAPIE, crepes, venn-abers, NGBoost, hmmlearn, arch) wchodzą jako zależności **testowe
   i badawcze**: testy porównują z nimi nasze implementacje (wartości referencyjne liczone
   niezależnie), a do produkcji trafia biblioteka albo własny kod, zależnie od tego, co
   przejdzie testy i zmieści się w pamięci (decyzja w PR kroku, z liczbami).
5. **Dane od pierwszego dnia** (decyzja M4, specyfikacja: „Od pierwszego kroku dane na
   żywo zapisują się bez przerwy”). M1 jest pierwszym krokiem kodu: zbieranie z WebSocket
   (OKX i Bybit, darmowe publiczne kanały) świec 1 min, transakcji (agregaty minutowe),
   arkusza zleceń (20 poziomów), fundingu, OI i likwidacji, z dwoma znacznikami czasu
   (`exchange_ts`, `received_at`) i kontrolą jakości. Historia 3–5 lat świec 1 min
   i derywatów z darmowych API giełd i publicznych archiwów (źródło każdej serii zapisane
   w raporcie kroku); historyczny arkusz zleceń tylko z własnego zapisu (płatny Tardis:
   W2).
6. **Miejsce na dysku mierzone przed włączeniem** (decyzja M5). Pełny arkusz 20 poziomów
   co sekundę dla 30 par na 2 giełdach to ok. 3 GB dziennie bez kompresji i 0,4–0,8 GB po
   zstd, czyli 150–300 GB rocznie bez retencji, więcej niż wolumen 100 GB (poprawka po
   recenzji planu). Dlatego: retencja (decyzja M22: 30 dni co 1 s, potem co 10 s, po roku
   tylko agregaty), w bazie tylko agregaty minutowe (`orderbook_top`,
   `trades_agg_1m`, cechy), surowe migawki w Parquet z kompresją i retencją; krok M1
   mierzy przez tydzień rzeczywisty przyrost (GB/dzień) i zapisuje prognozę na 12
   miesięcy. Przekroczenie 70% wolumenu w prognozie = pytanie do właściciela (W4), nie
   cicha zmiana.
7. **Relacja do ścieżki sygnałów** (decyzja M6). Kroki S10b–S13 kończy druga rozmowa;
   E20 ich nie zmienia. Do scalenia S13 kod E20 powstaje tylko w nowych modułach
   i nowych plikach (`marketdata/_impl/stream*.py`, `features` zbiór minutowy,
   `backtest` silnik minutowy, `brain`, `bot_core`, `news`), bez zmian w `signals/_impl/*`,
   w tabeli S roadmapy i bez nowych migracji o numerach zajętych przez otwarte PR-y
   (numer migracji E20 ustalany na aktualnym `main` w chwili PR). Po scaleniu S13
   karta decyzji klasy A/B zastępuje plan transakcji E19 na stronie waluty (z tym samym
   Ledgerem: każda karta A/B jest sygnałem zapisanym przed faktem), ale tylko dla rodzin
   setupów, które przeszły część ekonomiczną G20c; dla pozostałych par zostaje plan E19
   (po recenzji planu: inaczej strona mogłaby stracić jedyne działające sygnały). S6
   (papierowe wykonanie) i E14 wchodzą w kroki M6 i M7 (decyzja M20 w karcie E20).
8. **Każda decyzja w dzienniku** (decyzja M7). Dziennik decyzji zapisuje każdą decyzję
   mózgu, także Obserwację i weto strażnika, z hashem danych wejściowych, wersjami cech,
   modeli i konfiguracji; polecenie `python -m goatcash.brain replay <id>` odtwarza
   decyzję bit w bit (bramka G21a).
9. **Zamrożony okres i rejestr prób** (decyzja M8). Ostatnie 6 miesięcy historii
   z archiwów w chwili startu M3 są zamrożone (modele M3 używają tylko cech
   archiwalnych; cechy z własnego WebSocketu wchodzą w M6 jako pretendent, decyzja M15): granica zapisana w repo z hashem, kod treningu
   i badań odmawia czytania danych za granicą, a jedyne użycie zamrożonego okresu jest
   wpisem w rejestrze prób (druga próba na tym samym okresie = błąd testu). Każdy przebieg
   strategii (także nieudany) trafia do rejestru prób; wynik raportujemy z korektą za
   liczbę prób (Deflated Sharpe Ratio, PBO z kombinatorycznej walidacji krzyżowej).
10. **Koszty: najpierw darmowe** (decyzja M9). Dane z publicznych API giełd, RSS, obliczenia
    na serwerze staging i w GitHub Actions. Płatne dane, przekroczenie limitu LLM i zmiana
    rozmiaru serwera: tylko po decyzji właściciela z kwotą (W2–W4). Płatne przebiegi LLM
    według „Tryb ścieżki pracy”, pkt 11 (najpierw wszystko, co da się sprawdzić za darmo).
11. **Prawdziwe pieniądze tylko przez właściciela** (decyzja M10). Tryby Obserwacja → Paper
    → Półautomat → Automat; Paper jest domyślny i jedyny, który uruchamia asystent.
    Półautomat i Automat wymagają bramek G21c, G14b i G14c, osobnego subkonta, kluczy bez prawa
    wypłaty z listą adresów IP i włącza je wyłącznie właściciel (ADR-0006, karta E14).
12. **Język i rekomendacje.** Bez zmian względem ADR-0011 pkt 5: „kup / sprzedaj” pochodzi
    wyłącznie z silnika decyzji; analityk LLM zwraca rekord zdarzenia (typ, coiny,
    kierunek, siła, wiarygodność, pilność), który jest cechą, a nie decyzją; liczby
    pewności podawane przez LLM nie są używane (specyfikacja, „Pewność LLM”).

### Decyzje właściciela

**Rozstrzygnięcie 16.12.2026** (właściciel, pytany o W1: „zrób tak, żeby było jak
najlepiej, ma być OGIEŃ”): przyjęte rekomendacje asystenta w W1, W2 i W5. W3 i W4 dotyczą
pieniędzy albo zasobów chmury, więc zgodnie z `CLAUDE.md` („Prawdziwe zasoby”) zostają do
osobnego „tak” właściciela z kwotą albo z liczbami z `terraform plan`; do tego czasu
obowiązuje kolumna „Do decyzji obowiązuje”. Kolumna „Do decyzji obowiązuje” dla W1, W2
i W5 jest historyczna.

#### Zasada pewności w Mózgu AI (W1, obowiązuje od 16.12.2026)

1. **Karta A albo B powstaje tylko wtedy**, gdy dolna granica oczekiwanego wyniku po
   kosztach, liczona jako 5. percentyl bootstrapu blokowego na danych, których model nie
   widział, jest > 0 (klasa B) albo ≥ +0,15R (klasa A), i spełnione są pozostałe warunki
   klasy ze specyfikacji (zgodność modeli, znana sytuacja, liczba podobnych sygnałów,
   zdrowa strategia) oraz weto strażnika ryzyka nie zostało użyte. Inaczej: Obserwacja.
2. **Jedyna liczba nazywana „pewnością”** na karcie mózgu, na stronie, w API i w tekstach
   modeli językowych to poziom ufności dolnej granicy: „przewaga potwierdzona na poziomie
   95% (z korektą na N prób): dolna granica wyniku +0,18R”. Liczy się ją w oknie dowodu,
   rozłącznym z treningiem i z oknem, w którym wybrano próg (decyzja M17), z korektą Holma
   na liczbę podzbiorów z rejestru prób; bez tego dolna granica byłaby zawyżona (recenzja
   planu, B2). To jest poziom ufności, a nie prawdopodobieństwo; karta nie pokazuje
   liczby „P(EV > 0)”, bo dla kart A/B wychodzi ona 95–100% z samej konstrukcji i nic nie
   mówi. Informację niesie dolna granica w R. Warunek właściciela z ADR-0011
   („żadnych wyników w okolicy 50% pewności”) jest więc zachowany i zaostrzony: próg
   z 60% rośnie do 95%, tylko dotyczy pewności przewagi, a nie pojedynczej transakcji.
3. **Trafność pojedynczych transakcji** (np. „wygrywa 47%”) jest faktem historycznym, nie
   pewnością: pokazywana tylko razem ze średnią wygraną i średnią stratą w R i liczbą
   przypadków, z podpisem „trafność w historii (to nie jest pewność)”, i tylko przy
   n ≥ 30 (lekcja S24). Nie jest nazywana „szansą” ani „pewnością”; walidator liczb
   modeli językowych (decyzja S21) dostaje regułę, że liczba przy słowie „szansa” albo
   „pewność” w opisie karty mózgu może być tylko pewnością z punktu 2.
4. **Sygnały E19** (moduł `signals`, kroki S0–S13) zostają bez zmian: skalibrowana szansa
   „cel przed stopem” ≥ 60% i wynik po kosztach > 0 (ADR-0011 pkt 2). Gdy karta mózgu
   zastąpi plan E19 na stronie (decyzja M6), obowiązuje zasada z punktów 1–3.
5. Próg „95%” i „5. percentyl” są tą samą liczbą, ustawioną w konfiguracji; można ją
   podnieść, nie można obniżyć bez nowej decyzji właściciela.

| Nr  | Sprawa                                                                                                                                                                                                                                                                                                                                                                                                 | Rekomendacja asystenta                                                                                                                                                                                                                                                                                                                                                                                    | Do decyzji obowiązuje                                                                                                                                     |
| --- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | --------------------------------------------------------------------------------------------------------------------------------------------------------- |
| W1  | **Próg 60% (ADR-0011 pkt 2, CLAUDE.md) a klasy A/B ze specyfikacji.** Specyfikacja nie pokazuje „pewności” i dopuszcza transakcję z trafnością 40–47%, gdy dolna granica oczekiwanego wyniku w R jest dodatnia (przykładowa karta: „Wygrywa 47%”). Obecna zasada wymaga szansy „cel przed stopem” ≥ 60%. Obie zasady razem wykluczają setupy z celem dalszym niż stop (np. 2R), czyli większość wybić. | „Pewność” = pewność, że przewaga istnieje: klasa A/B tylko, gdy 5. percentyl oczekiwanego wyniku po kosztach > 0 (czyli co najmniej 95% pewności, że EV > 0) i reszta warunków klasy; trafność pojedynczej transakcji pokazywana tylko jako fakt historyczny w polu „Historia”, nigdy jako „pewność”. Zasada „żadnych wyników w okolicy 50% pewności” zostaje: jedyna liczba nazywana pewnością ma ≥ 95%. | Wariant bezpieczny: **oba warunki naraz** (klasa A/B ze specyfikacji **i** skalibrowana szansa celu przed stopem ≥ 60%); bez zmiany ADR-0011 i CLAUDE.md. |
| W2  | Płatne dane: historyczny arkusz zleceń (Tardis.dev), on-chain (Glassnode, CryptoQuant), X API.                                                                                                                                                                                                                                                                                                         | Nie teraz. Specyfikacja: „Płatne dane dopiero wtedy, gdy konkretna strategia ich potrzebuje”. Asystent wraca z kwotą i z raportem, który pokazuje, że darmowy odpowiednik nie wystarcza.                                                                                                                                                                                                                  | Tylko dane darmowe i własny zapis.                                                                                                                        |
| W3  | Budżet LLM dla analityka newsów (każdy news analizowany 5 razy) i raportu tygodniowego; limit 10 USD z ADR-0009 jest prawie wyczerpany.                                                                                                                                                                                                                                                                | Najpierw atrapa w CI i tani model przez bramę LLM z dziennym limitem kosztu; kwota miesięczna do decyzji przed włączeniem na stagingu, z pomiarem liczby newsów dziennie z M5.                                                                                                                                                                                                                            | Analityk działa tylko na atrapie; na stagingu wyłączony.                                                                                                  |
| W4  | Zasoby serwera: 2 OCPU / 12 GB i 100 GB dysku; Always Free pozwala na 4 OCPU / 24 GB A1 i 200 GB wolumenów łącznie.                                                                                                                                                                                                                                                                                    | Zmiana dopiero po pomiarze z M1 (miejsce, CPU, RAM przez tydzień); `terraform plan` z liczbami uruchamia właściciel.                                                                                                                                                                                                                                                                                      | Bez zmian; retencja surowych danych dobrana do 100 GB.                                                                                                    |
| W5  | Lista coinów: specyfikacja mówi „np. 30 najpłynniejszych” z filtrem płynności ≥ 20 mln USD dziennie; dziś 20 par.                                                                                                                                                                                                                                                                                      | Start z 20 obecnymi parami; rozszerzenie do 30 w M1, jeśli pomiar miejsca na to pozwala i pary przechodzą filtr płynności (decyzja asystenta w raporcie M1).                                                                                                                                                                                                                                              | 20 par.                                                                                                                                                   |

### Niezależna recenzja planu (16.12.2026)

Recenzja (osobny agent, `docs/recenzje/mozg-ai-plan.md`) znalazła 4 blokery i 16 uwag:
zamrożony okres zjadał własne dane, dolna granica zawyżona przez wybór progu i wiele
podzbiorów, brak deduplikacji podobnych sygnałów, PSR ≥ 95% w paper wymagałby rocznego
Sharpe 4–6, ścisła kolejność blokowała strażnika ryzyka, ≥ 300 transakcji na 6 miesiącach,
migoczące pokrycie 77–83%, słaby test szumu, `received_at` archiwów, okna conformal,
pusty test krachów, niezmienniki strażnika przy lukach, rozmiar arkusza i kanały giełd,
zależności E14, pominięte rzeczy ze specyfikacji. Wszystkie poprawione w decyzjach
M15–M24 (karta E20), w `testy.md` 3c i tutaj (punkty 6, 7, 9 i zasada pewności W1).

## Rozważane alternatywy

| Opcja                                                                                                     | Za                                                                                                                     | Przeciw                                                                                                                                                                                                          |
| --------------------------------------------------------------------------------------------------------- | ---------------------------------------------------------------------------------------------------------------------- | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Nowy system obok obecnego (osobne repo albo pakiet od zera)                                               | czysta architektura ze specyfikacji                                                                                    | dwa kody do testów i na żywo (sprzeczne z zasadą „jeden kod”), utrata point-in-time, Ledgera i bramek, które już działają                                                                                        |
| Dopisanie modułów mózgu do `goatcash.signals`                                                             | mniej modułów                                                                                                          | kolizja z pracą S10b–S13 w drugiej rozmowie; strażnik ryzyka w tym samym module co modele (łatwo go obejść)                                                                                                      |
| **Rozbudowa obecnych modułów (strażnik w `bot_core`) + nowe `brain` i `news`, kolejność ze specyfikacji** | jeden kod; reużycie tego, co przeszło bramki; praca równoległa bez konfliktów; strażnik oddzielony kontraktem importów | więcej pracy na integracji w M4–M5; część zależności tylko testowa                                                                                                                                               |
| Zacząć od modeli (M3) na obecnych świecach 1 h                                                            | szybciej coś widać                                                                                                     | sprzeczne z kolejnością specyfikacji; S0–S13 pokazały, że na samych świecach 1 h przewagi kierunku nie ma; bez własnego zapisu danych minutowych i arkusza każdy dzień zwłoki to dane nie do odzyskania za darmo |

## Konsekwencje

- **Zyskujemy:** jeden plan od danych do bota, w którym każdy krok ma test z liczbą i dowód
  w repo; zapis danych minutowych i arkusza od M1; ocenę okazji opartą na dolnej granicy
  wyniku w R, a nie na jednej liczbie; strażnika ryzyka, którego model nie obejdzie.
- **Tracimy / koszt:** kilka tygodni pracy, zanim mózg wyda pierwszą kartę A/B (a może jej
  nie wydać wcale, jeśli przewagi nie ma); więcej obciążenia serwera; część rzeczy
  ze specyfikacji (płatne dane, LLM na żywo, Automat) czeka na decyzje W2–W4 i M10.
- **Ryzyko:** dane minutowe i arkusz mogą nie dać przewagi kierunku (S7: przepływ zleceń
  5 min dawał 1–3 punkty AUC). Wtedy mózg zostaje w Obserwacji, a raport kroku M3 mówi to
  wprost; przewaga może przyjść z rodzin z przyczyną ekonomiczną (carry, kontrakty
  kwartalne, squeeze na likwidacjach).
- **Sprawdzenie, że decyzja była dobra:** bramki G20a–G20c i G21a–G21c z dowodami; po M6 tabela
  progów z sekcji „Oczekiwany wynik” spełniona w paper tradingu (≥ 4 tygodnie, ≥ 100
  transakcji), albo uczciwy raport, że nie jest.

## Zmiany

- **20.12.2026, decyzja M51 (polecenie właściciela: „nie czekamy aż jakieś bramki się zrobią
  – lecimy dalej z robotą … jest zgoda ode mnie”):** kroki M2 i M3 powstają równolegle
  z domykaniem M1, wbrew zdaniu „następny krok zaczyna się dopiero, gdy bramka poprzedniego
  ma dowód” (pkt 1). Etykiety `E20b` i `E20c` mają wpis przejściowy [G19a], który wraca do
  [G20a] i [G20b] po ich dowodach. Zaliczenie kroku nadal wymaga jego bramki, kolejność
  dowodów G20a → G20b → G20c pilnuje test, a karty A/B (E21a) dalej wymagają G20c. Opis:
  karta E20 w roadmapie (M51), recenzja `docs/recenzje/mozg-ai-m51-bramki.md`.
- **23.12.2026, [ADR-0014](0014-biurko-ai.md) (zgoda właściciela: „Zaczynaj oba”):** krok M4
  (`E21a`) także nie czeka na G20c (wpis przejściowy [G19a]), a biurko papierowe w trybie cienia
  rusza po M4, przed dowodem przewagi. Karty A/B, G21a, G21c i prawdziwe pieniądze: warunki bez
  zmian.
- **24.12.2026, koniec wyjątku M51:** G20a (tydzień danych ze staging, przebiegi `ci.yml` 51625586564
  i `stream-report` 51636111806) i G20b (zebrany 22.12, zapisany po G20a, bo kolejność liczy się
  według zapisu `recorded_at` przez `gate_pass.py`) mają dowód. `E20b` i `E20c` wróciły do
  pełnych [G20a] i [G20b] w obu mapach; recenzja `docs/recenzje/G20a-zamkniecie-mapy.md`.
  `E21a` zostaje przy wpisie przejściowym z ADR-0014.
- **24.12.2026, [ADR-0014](0014-biurko-ai.md), D3 (zgoda właściciela: „rob tak zeby porzadnie
  bylo”):** zespół agentów i ekran biurka (`E21b`) powstają bez czekania na G21a (wpis przejściowy
  [G19a]), na atrapie modelu językowego i bez kosztów. Zaliczenie G21b nadal po G21a.
- **29.12.2026, W3 (decyzja właściciela w rozmowie 05: „Budżet 5 USD tak”):** budżet modeli
  językowych 5 USD miesięcznie na wszystkie wywołania prawdziwych modeli. Twardy limit w kodzie
  bramy LLM (rozmowa 05, gałąź `claude/E10-budzet-w3`): 3,5 USD/mies. łącznie na staging
  i produkcję, wspólny licznik miesiąca w Valkey dla wszystkich ról, także analityka newsów
  (`brain/config/news.yaml`), oraz 1,5 USD/mies. na płatne ewaluacje (`real_eval.py --cap-usd`).
  Podział między role (w tym dzienny budżet analityka newsów, dziś 0) uzgadniają rozmowa 05
  i Mózg AI, zanim ktoś podniesie budżety dzienne. Płatne próby nadal według „Tryb ścieżki
  pracy”, pkt 11 w `CLAUDE.md`.
