# Obciążenie na stagingu: k6 beta × 10 i profil (E15, G15, NF-02)

Narzędzie: `.github/workflows/load-test-staging.yml` (PR #517). k6 2.3.0 działa na serwerze
staging w kontenerze z `--cpus 0.5` w sieci `goatcash_front` i woła `http://api:8000`, czyli
pomija Cloudflare i Caddy (decyzja 7 w `docs/produkt/stan/09.md`). Skrypt: `tests/k6/beta10.js`.
Serwer: Oracle A1, 2 OCPU arm64. API: jeden proces uvicorn (celowo, limity WebSocket w pamięci).

## Przebiegi 25.12.2026 (staging `fb8ecdc`)

| Przebieg                                                                                          | Profil                         | Wynik | Żądania        | p95 z cache (≤ 300 ms) | p95 bez cache (≤ 1 s) | 5xx | 429 | Sprawdzenia   |
| ------------------------------------------------------------------------------------------------- | ------------------------------ | ----- | -------------- | ---------------------- | --------------------- | --- | --- | ------------- |
| [51757301958](https://github.com/MiloszPiekarski/crypto_inteligence_app/actions/runs/51757301958) | smoke (15 VU)                  | ✅    | 338 (9/s)      | 5,5 ms                 | 87 ms                 | 0   | 0   | 100% z 335    |
| [51757548859](https://github.com/MiloszPiekarski/crypto_inteligence_app/actions/runs/51757548859) | beta10 (550 VU, 50 backtestów) | ❌    | 79 323 (106/s) | **4,42 s**             | **9,37 s**            | 0   | 0   | 100% z 79 310 |

Odpowiedzi „failed” w obu przebiegach (3 i 13) to 503 z `Retry-After` przy limicie dwóch
backtestów naraz (zamierzone, `backtest_busy_503`), nie błędy serwera.

Beta10 w liczbach dodatkowych (R6 recenzji #517): 13 260 iteracji, `vus_max` 550, CPU samego
k6 1–15% (nie był wąskim gardłem), loadavg serwera 0,6 → 3,4. `docker stats` co 30 s: api
42–100% (jeden rdzeń), postgres 4–152%, valkey < 8%, worker < 4%.

**NF-02 na stagingu nie jest spełnione.** Bramka G15 czeka na poprawkę i powtórkę beta10.

## Powtórka beta10 26.12.2026 (staging `4595ff1`: pula w `read.py` #529, cache statystyk sygnałów i osobna pula `ReadLimit` #532)

[51913491842](https://github.com/MiloszPiekarski/crypto_inteligence_app/actions/runs/51913491842),
k6 07:09:16–07:21:45 UTC, statystyki zapytań zresetowane o 07:08:24 (rozmowa 02).

|                  | 25.12                       | 26.12                                   | Próg     |
| ---------------- | --------------------------- | --------------------------------------- | -------- |
| p95 z cache      | 4,42 s                      | **154 ms** ✅                           | ≤ 300 ms |
| p95 bez cache    | 9,37 s                      | **10,27 s** ❌                          | ≤ 1 s    |
| żądania/s        | 106                         | 116                                     |          |
| 5xx / 429        | 0 / 0                       | 0 / 0                                   | 0        |
| sprawdzenia      | 100% z 79 310               | 100% z 86 246                           | 100%     |
| CPU średnio/maks | api ~100%, postgres do 152% | api 59/115%, postgres 85/152%, k6 6/16% |          |

Ścieżka z cache jest naprawiona; bez cache ogranicza teraz Postgres (loadavg 0,65 → 4,40).
Najdroższe zapytania w oknie testu (`pg_stat_statements`, akcja `staging-admin top-zapytan`
rozmowy 02, przebieg 51914958012): zapytania api łącznie ok. 812 s w ok. 750 s okna, z tego 96%
w dwóch:

1. najnowsze dowody agentów na aktywo (`SELECT DISTINCT ON (a.name, e.horizon) … FROM evidence`),
   14 366 wywołań, 537 s, średnio 37 ms, jedno na żądanie oceny, prognozy i sygnału, choć dowody
   zmieniają się raz na godzinę;
2. agregacja świec 1 h do 4 h i 1 d (`date_bin … FROM candles_ref`, `PostgresReader`), 14 367
   wywołań, 246 s, średnio 17 ms, ok. 200 wierszy na żądanie.

Dalej: poprawki rozmowy 02 (cache wyniku zapytania 1 albo indeks pod `DISTINCT ON`, cache albo
pre-agregacja świec 4 h i 1 d) i powtórka beta10, także po `httptools` i `hiredis` (#533).

## Przyczyna (profil py-spy, odtworzenie lokalne)

Stos lokalny jak staging: Postgres `timescale/timescaledb-ha:pg17` (ten sam digest co w testach)
ze schematem z `alembic upgrade head`, Valkey, API jeden proces uvicorn na 1 rdzeniu
(`taskset -c 0`), k6 na osobnym rdzeniu; skrócony beta10 (500 VU, 50 backtestów, 1 min
rozbiegu, 3 min pomiaru).

| Wariant                                        | Żądania/s | p95 z cache | p95 bez cache |
| ---------------------------------------------- | --------- | ----------- | ------------- |
| dane w pamięci (`serwer_testowy.py`, bez bazy) | 461       | 6 ms        | 19 ms         |
| Postgres, małe dane                            | 438       | 67 ms       | 278 ms        |
| Postgres, 20 par × 3 lata świec, 3 sygnały     | 411       | 118 ms      | 505 ms        |
| to samo + 2000 rozliczonych sygnałów           | **79**    | **3,30 s**  | **10,55 s**   |
| staging (wyżej)                                | 106       | 4,42 s      | 9,37 s        |

Obraz ze stagingu lokalnie odtwarza się dopiero przy dużym dzienniku sygnałów, ale staging ma
0 rozliczonych sygnałów (rozmowa 02, publiczne `/v1/signals/history`, 25.12.2026). Wariant
„+2000” pokazuje więc ryzyko na przyszłość (koszt rośnie z dziennikiem), a nie przyczynę wyniku
na stagingu. Przy danych jak na stagingu (wariant 20 par, 3 sygnały) blokady czytników prawie
nie grają: w 6 zrzutach py-spy `signals/_impl/store.py` (blokada połączenia) 0–1 wątek z ok. 42,
`marketdata/_impl/read.py` 0–3; ok. 93% wątków puli bezczynnych. Proces jest ograniczony przez
CPU. Na stagingu dochodzi to, że cała maszyna była nasycona: api ok. 100% i postgres do 152%
na 2 rdzeniach (loadavg 3,4), a lokalnie Postgres miał osobne rdzenie; do tego wolniejszy rdzeń
arm64 i OTel. Brakuje rozkładu zapytań Postgresa z okna beta10 (`pg_stat_statements`).

- `GET /v1/assets/{id}/signal` (`http_api/signals.py`, `type_infos(cfg, data.settled_all())`)
  przy każdym żądaniu czyta wszystkie rozliczone sygnały i przelicza je w Pythonie w pętli
  typów × sygnałów: 82,6% próbek GIL. Najwięcej: `fetchall` w `signals/_impl/store.py`
  (22%), `_ms` i `_row` (store.py, 23%), `BarrierSpec.key` (10%), `StoredSignal.settled` (6%).
- Wątki puli anyio (40): 33% czeka na blokadę czytnika sygnałów (`signals/_impl/store.py`),
  4,4% na blokadę `PostgresReader` (`marketdata/_impl/read.py`). Pula połączeń w `read.py`
  sama nie pomoże, bo proces jest ograniczony przez CPU i GIL.
- Odpowiedzi z cache są wolne, bo `ReadLimit` przechodzi przez `anyio.to_thread` przed
  cache, a pula jest zapchana (sonda pod obciążeniem: z nagłówkiem IP średnio 1,57 s,
  bez 0,07 s).
- Mniejsze koszty: `load_universe()` parsuje TOML przy każdym żądaniu (8,7% bez dużego
  dziennika), `load_types()` czyta JSON (2,7%), parser HTTP h11 bez `httptools` (23%),
  synchroniczny redis-py w `ResponseCache` w pętli zdarzeń (10%).

Zastrzeżenia: liczby rozliczonych sygnałów na stagingu nie znamy (2000 to założenie); rdzeń
lokalny x86 i brak OTel oraz Caddy, więc wartości bezwzględne są przybliżone.

Rozkład CPU przy danych jak na stagingu (GIL, wariant 20 par, 3 sygnały): parser HTTP h11
22,8%, `asset_signal` 20,2%, synchroniczny redis-py w `ResponseCache` 10,0%, `load_universe()`
8,7%, `get_outlook` 7,4%, routing i middleware 6,6%, `get_assessment` 5,6%, `ReadLimit._decide`
5,0%, `PostgresReader._rows` 3,8%, pydantic 3,2%, `load_types` 2,7%.

## Trzecia powtórka beta10 28.12.2026 (staging `6bbb4e4`: cache dowodów i świec #547, indeks `evidence_latest` i LATERAL #548)

[52403545857](https://github.com/MiloszPiekarski/crypto_inteligence_app/actions/runs/52403545857),
k6 22:56:38–23:08:58 UTC, statystyki zapytań zresetowane o 22:54:09 (rozmowa 02, przebieg
`staging-admin` 52403179029). Żadne wdrożenie nie dotknęło serwera w oknie: deploy-staging
52404577513 (c5f2ab8, Dependabot) ruszył o 23:03, ale do końca okna czekał w runnerze na CI,
a jego kroki SSH i wdrożenia były jeszcze `pending`.

|                  | 26.12                                   | 28.12                                                 | Próg     |
| ---------------- | --------------------------------------- | ----------------------------------------------------- | -------- |
| p95 z cache      | 154 ms                                  | **2,14 s** ❌ (regres)                                | ≤ 300 ms |
| p95 bez cache    | 10,27 s                                 | **3,86 s** ❌                                         | ≤ 1 s    |
| żądania/s        | 116                                     | 170                                                   |          |
| 5xx / 429        | 0 / 0                                   | 67 (0,05%, próg ≤ 0,1% ✅) / 0                        | 0        |
| sprawdzenia      | 100% z 86 246                           | 99,95% z 125 672 (✗ przez 5xx)                        | 100%     |
| CPU średnio/maks | api 59/115%, postgres 85/152%, k6 6/16% | api 81/98,5%, postgres 28/93%, worker 22/68%, k6 6/8% |          |
| loadavg          | 0,65 → 4,40                             | 0,34 → 5,29                                           |          |

5xx według sprawdzeń k6 (wszystkie nieudane żądania miały status ≥ 500; przekroczeń czasu po
stronie k6 nie było, najdłuższe żądanie 36,7 s): przegląd rynku 41, ocena 7, prognoza 7,
sygnał 7, świece 5, aktywa 0; backtest 50 z 50. W logach api zero wyjątków Pythona (rozmowa 02),
więc najpewniej obsłużone 503 („Dane rynkowe są chwilowo niedostępne”, `Retry-After`) przy
kolejce do puli połączeń w nasyconym procesie. Skrypt nie rozbijał 5xx na kody; od tego PR
liczy osobno 503 z `Retry-After`, 503 bez niego, 500, 502, 504 i inne (`tests/k6/beta10.js`).

**Wniosek:** Postgres przestał być wąskim gardłem (średnio 28% zamiast 85%), zapytania
z poprzedniej listy zeszły (niżej). Teraz ogranicza jeden proces uvicorn api: średnio 81%,
w szczycie pełny rdzeń. Przy wyższej przepustowości (170 zamiast 116 żądań/s) także odpowiedzi
z cache czekają w kolejce pętli zdarzeń, stąd regres p95 z cache; to skutek nasycenia procesu,
nie błąd cache. Kolejny krok (decyzja rozmowy 01, 28.12.2026): drugi proces api, co wymaga
przeniesienia limitów WebSocket z pamięci procesu (recenzja N3); czwarta powtórka beta10 i soak
24 h dopiero po tej poprawce.

Najdroższe zapytania w oknie testu (`staging-admin top-zapytan`, rozmowa 02, przebieg
52407941790; okno statystyk 22:54:09–ok. 23:27, czyli test i ok. 18 min po nim):

1. Zapytania z poprzedniej listy wypadły z czołówki: najnowsze dowody agentów (`DISTINCT ON … FROM
evidence`, poprzednio 537 s) nie ma w top 20, a agregacja świec 1 d dla prognozy spadła
   z 14 367 wywołań i 246 s do 12 wywołań i 0,55 s.
2. Rola `goatcash_api` ma w top 20 łącznie ok. 49 s na ok. 12 min testu (poprzednio ok. 812 s).
   Najdroższe jest ostatnie `ts` świecy (`ORDER BY r.ts DESC LIMIT`, 10 866 × 1,8 ms = 19,7 s),
   reszta to tanie odczyty (0,04–0,2 ms) wołane 20–63 tys. razy. Baza nie ogranicza już api.
3. Najwięcej czasu bazy zabiera teraz worker: zakres `candles_ref` z łączeniem `assets`
   (426 × 242 ms = 103 s, 9,8 mln wierszy), `funding_rates` przez LATERAL (8,7 s)
   i `DISTINCT` par świec (2 × 804 ms). Na 2 rdzeniach worker konkuruje z api o CPU;
   szczyt Postgresa 93% może pochodzić od niego. To obszar rozmów 03 i 04; kandydat do
   poprawki, jeśli po drugim procesie api CPU dalej będzie nasycone.

## Czwarta powtórka beta10 30.12.2026 (staging `78e7d98`: dwa procesy api i miejsca WebSocket w Valkey #572, `max_connections=120`)

[52655129980](https://github.com/MiloszPiekarski/crypto_inteligence_app/actions/runs/52655129980),
k6 ok. 01:31:20–01:43:40 UTC, statystyki zapytań zresetowane o 01:30:22 (rozmowa 02, przebieg
`staging-admin` 52654973673). Okno uzgodnione z rozmową 01 (wstrzymane #581 i #573). Test
ruszył dopiero wtedy, gdy kolejka deploy-staging była pusta: wdrożenia 214d0d8 (#578) i 78e7d98
(#580) czekały na CI i weszłyby w trakcie testu, bo workflow sprawdza wdrożenia tylko przy starcie.

|                  | 28.12                                                 | 30.12                                                                           | Próg     |
| ---------------- | ----------------------------------------------------- | ------------------------------------------------------------------------------- | -------- |
| p95 z cache      | 2,14 s                                                | **775 ms** ❌                                                                   | ≤ 300 ms |
| p95 bez cache    | 3,86 s                                                | **1,51 s** ❌                                                                   | ≤ 1 s    |
| żądania/s        | 170                                                   | 282                                                                             |          |
| 5xx / 429        | 67 (0,05%) / 0                                        | **0 / 0** ✅                                                                    | 0        |
| sprawdzenia      | 99,95% z 125 672                                      | **100% z 207 902** ✅                                                           | 100%     |
| backtest         | 50 z 50 jako 5xx                                      | 50 z 50 ✅                                                                      |          |
| CPU średnio/maks | api 81/98,5%, postgres 28/93%, worker 22/68%, k6 6/8% | api 122/139%, postgres 14/18%, stream 16/35%, valkey 6/9%, k6 12/22%, worker 0% |          |
| loadavg          | 0,34 → 5,29                                           | 0,31 → 7,31                                                                     |          |

Najdłuższe żądanie 2,88 s (poprzednio 36,7 s), mediana 645 ms. Nowy licznik kodów 5xx
(`tests/k6/beta10.js`, #570) nie miał czego liczyć.

**Dwa procesy api działają:** api zużywało średnio 122% i w szczycie 139% CPU, czyli ponad
jeden rdzeń, czego jeden proces uvicorn nie potrafi. Rozmowa 02 nie potwierdziła tego
w logach (`staging-logs` nie pokazuje linii startowych uvicorna); to jest dowód z `docker stats`.

**Wniosek:** drugi proces api usunął błędy (0 zamiast 67 odpowiedzi 5xx), podniósł
przepustowość o 66% i obniżył p95 2,5–2,8 raza, ale profil beta × 10 nadal nie mieści się
w NF-02. Ogranicza teraz cały serwer, nie jeden proces: na 2 rdzeniach A1 kontenery biorą
łącznie ok. 1,7 rdzenia (api 1,22, stream 0,16, postgres 0,14, k6 0,12, valkey 0,06),
a loadavg 7,3 przy 2 rdzeniach oznacza kolejkę do CPU. Postgres już nie ogranicza (14%).
Worker w tym oknie był bezczynny (0% wobec 22% 28.12), więc w zwykłych warunkach zapas jest
jeszcze mniejszy. Dalsze drogi: mniej CPU na żądanie w api (`httptools`, szybsza serializacja
JSON, cache odpowiedzi tam, gdzie dane zmieniają się rzadko) albo więcej rdzeni (W4, decyzja
właściciela; A1 Always Free pozwala do 4 OCPU) albo jawne obniżenie profilu docelowego.
Soak 24 h ma sens dopiero na profilu, który przechodzi beta10.

Najdroższe zapytania i logi w oknie testu (rozmowa 02: `staging-admin top-zapytan` 52657081702
i `staging-logs` 52657083958; okno statystyk 01:30:22–ok. 01:46):

1. Rola `goatcash_api` ma w top 20 łącznie ok. 35,9 s czasu bazy na ok. 12,6 min testu
   (28.12: ok. 49 s, przed #547: ok. 800 s). Na proces to ok. 2–3% czasu, więc api nie czeka na
   bazę; jego CPU idzie na Pythona (obsługa żądań, serializacja).
2. Najwięcej wywołań: `futures_basis` przez `DISTINCT ON (contract)` (69 284 × 0,17 ms = 12 s)
   i ocena z tablicą dowodów (69 284 × 0,14 ms = 9,8 s), czyli dwa zapytania na każde wywołanie
   przeglądu rynku i oceny, oraz `assets … EXISTS instruments` (103 991 × 0,06 ms). Każde jest
   tanie; kandydatem jest krótki cache odpowiedzi tych widoków (dane zmieniają się co minuty),
   który zdejmie też koszt serializacji.
3. Zapytanie workera `candles_ref` (28.12 nr 1, 103 s) w tym oknie nie wystąpiło, zgodnie
   z bezczynnym workerem w `docker stats`. Najcięższe pojedyncze zapytanie to eksporter
   monitoringu (`pg_stat_user_tables`, 15 × 541 ms).
4. `staging-logs` za 24 h: jedyne 5xx to 14 × 503 `POST /v1/backtests` (celowa odmowa przy
   pełnym limicie, z `Retry-After`), bez znaczników czasu; k6 nie widział żadnej 5xx, więc
   pochodzą spoza testu. „Baza niedostępna”: 0; Postgres bez restartu w teście.

### Profil CPU api po czwartej beta10 (lokalnie, 30.12.2026)

Profil py-spy jednego procesu uvicorn na `main` 78e7d98: aplikacja z `create_app()` ze zmiennych
środowiskowych jak na stagingu (czytniki Postgres, cache z #547, Valkey), k6 `beta10.js`
z profilem `krotki` (500 VU, 3 min), dane: 20 par i 526 tys. świec 1 h. Tabele `futures_basis`
i `carry_signals` były puste, więc koszt sygnału jest zaniżony. Lokalnie: 457 żądań/s,
0 odpowiedzi 5xx, ok. 1,75 ms CPU na żądanie; na stagingu ok. 4,3 ms (282 żądania/s przy
1,22 rdzenia A1).

| Składnik (czas z GIL, inkluzywnie)                | Udział                      |
| ------------------------------------------------- | --------------------------- |
| warstwa HTTP/ASGI (httptools, starlette, pętla)   | ok. 40%                     |
| handlery `sygnal` / `prognoza` / `ocena`          | 7,5 / 7,2 / 6,8%            |
| handlery `aktywa`, `przeglad`, `swiece`           | 0% (całe z `ResponseCache`) |
| `ResponseCache` i redis-py (cache, limit odczytu) | 11–13%                      |
| psycopg (odczyty bez cache w procesie: ok. 10,5%) | 11,8%                       |
| przekazania do wątków (anyio, threading)          | ok. 15%                     |
| szablony komunikatów, pydantic, JSON              | 3,8 / 1,8 / 0,8%            |

Widoki z cache nie mają własnego kosztu: ich p95 775 ms na stagingu to kolejka do CPU za
żądaniami bez cache. Największy pojedynczy zysk da krótki cache całych odpowiedzi oceny,
prognozy i sygnału w procesie (handlery, ich odczyty i przekazania do wątku); sam cache odczytów
bazy jak w #547 to ok. 10%. Warstwy HTTP (ok. 40%) cache nie zmniejszy, więc nawet przy spadku
CPU o 30–40% serwer 2 OCPU zostaje blisko granicy. Poprawkę robi rozmowa 02 (właściciel
`http_api`), rozmowa 09 mierzy ją piątą beta10.

## Piąta powtórka beta10 30.12.2026 (staging `71bc144`: kopia odpowiedzi w procesie przed Valkey i 15 s cache oceny, prognozy i sygnału #584)

[52738797006](https://github.com/MiloszPiekarski/crypto_inteligence_app/actions/runs/52738797006),
k6 11:17:55–11:30:14 UTC, statystyki zapytań zresetowane o 11:15:46 (rozmowa 02, przebieg
`staging-admin` 52738475035). Okno od rozmowy 01: scalenia do `main` zamrożone od zielonego
wdrożenia 71bc144 (koniec ok. 11:10) do meldunku KONIEC, kolejka deploy-staging pusta przy starcie.

|                  | 30.12 rano (`78e7d98`)                                    | 30.12 południe (`71bc144`)                             | Próg     |
| ---------------- | --------------------------------------------------------- | ------------------------------------------------------ | -------- |
| p95 z cache      | 775 ms ❌                                                 | **71 ms** ✅                                           | ≤ 300 ms |
| p95 bez cache    | 1,51 s ❌                                                 | **65 ms** ✅                                           | ≤ 1 s    |
| żądania/s        | 282                                                       | **485**                                                |          |
| 5xx / 429        | 0 / 0                                                     | **0 / 0** ✅                                           | 0        |
| sprawdzenia      | 100% z 207 902                                            | **100% z 356 948** ✅                                  | 100%     |
| backtest         | 50 z 50                                                   | 50 z 50 ✅ (45 odbić 503 „zajęty”, ponowione)          |          |
| CPU średnio/maks | api 122/139%, postgres 14/18%, stream 16/35%, valkey 6/9% | api 80/103%, stream 18/33%, valkey 7/9%, postgres 1/4% |          |
| loadavg          | 0,31 → 7,31                                               | 0,31 → 5,05                                            |          |

p95 każdego endpointu osobno (nowe wpisy w `tests/k6/beta10.js`, #582): aktywa 81 ms, przegląd
66 ms, świece 65 ms, ocena 65 ms, prognoza 64 ms, sygnał 64 ms. Mediana wszystkich żądań 7,5 ms,
najdłuższe 1,15 s (poprzednio 2,88 s).

Diagnostyka od rozmowy 02 po KONIEC (okno jak wyżej):

1. Top zapytań (`staging-admin` 52741011105): czas api w bazie łącznie ok. 0,92 s (czwarta
   beta10: ok. 36 s, ok. 40 razy mniej). Najdroższe: `candles_ref` z `assets` 50 × (348 ms
   łącznie), `futures_basis` 864 × (179 ms; było 69 284 i 12,0 s), `assessment` 639 × (103 ms;
   było 69 284 i 9,8 s), świece `date_bin` 9 × (103 ms), `assets` EXISTS 1166 × (93 ms; było
   103 991 i 6,4 s). Pierwsze miejsce zajmuje sonda eksportera `pg_stat_user_tables` (16 × 461 ms),
   nie ruch użytkowników.
2. Procesy api (52741029858): rodzic uvicorna i 2 procesy robocze (start 11:06), czas CPU 4:41
   i 5:09 w ok. 25 min; połączenia `goatcash_api` 24 bezczynne (limit roli 34), razem 41 ze 120.
3. Logi (52741013694): jedyne 5xx w 24 h to 45 × 503 `POST /v1/backtests`, czyli zamierzone
   odbicia limitu 2 równoczesnych backtestów z `Retry-After` (przekroczeń limitu czasu: 0);
   „baza niedostępna”: 0; wszystkie kontenery zdrowe, Postgres 12 h bez restartu.

**Wniosek:** profil beta × 10 mieści się w NF-02 z dużym zapasem (p95 ok. 4–15 razy poniżej
progów) przy 72% większej przepustowości i niższym zużyciu CPU niż rano. Zgodnie z profilem
py-spy największy zysk dała pamięć całych odpowiedzi: ocena, prognoza i sygnał przestały
liczyć się przy każdym żądaniu, a kopia w procesie zdjęła większość pracy z redis-py i Valkey.
Na obecnym serwerze (2 OCPU) beta10 przechodzi, więc decyzja W4 nie jest już warunkiem NF-02;
pozostaje argumentem zapasu na produkcję. Następny krok: soak 24 h na tym samym profilu,
w oknie bez wdrożeń.

## Soak 24 h — pierwsza próba przerwana 30.12.2026 (staging `fe97c36`)

Start 21:51:47 UTC ([52847250136](https://github.com/MiloszPiekarski/crypto_inteligence_app/actions/runs/52847250136))
po zielonym wdrożeniu `fe97c36` (52836947755), okno od rozmowy 01 ze strażnikiem anulującym
deploy-staging. Przerwany przez rozmowę 09 o 23:05:55 UTC (soak-stop 52858651771), bez
podsumowania k6.

Przyczyna leży w teście, nie w serwerze: pamięć samego kontenera k6 rosła ok. 10 MiB/min
(545 MiB o 22:55, 646 MiB o 23:05 przy limicie 768 MiB; soak-wynik 52856987064 i 52858536369),
więc ok. 23:15 k6 zostałby zabity przez OOM. k6 trzyma w pamięci wszystkie próbki metryk Trend
do podsumowania i progów; przy ok. 480 żądaniach/s każda godzina to kilkaset MiB, a wpisy p95
per endpoint z #582 dublują próbki w podmetrykach. Serwer przez 1 h 13 min był stabilny: api
ok. 110% CPU, loadavg ok. 5,8, wszystkie kontenery działały, 0 wdrożeń w oknie.

**Poprawka:** soak biegnie jako 48 porcji k6 po 30 min w jednym odłączonym kontenerze
(`tests/k6/soak.sh`); każda porcja ma własne progi i podsumowanie, profil soak nie ma podmetryk
per endpoint, a soak-wynik pokazuje kody i progi wszystkich porcji. Przerwa między porcjami to
zejście 10 s i rozbieg 30 s, więc serwer jest obciążony praktycznie bez przerwy przez 24 h;
dowodem G15 jest komplet 48 porcji z zielonymi progami.

## Soak 24 h — druga próba przerwana 31.12.2026 (staging `40e91505`)

Start 04:41:26 UTC ([52903020965](https://github.com/MiloszPiekarski/crypto_inteligence_app/actions/runs/52903020965))
po zielonym wdrożeniu `40e91505` (52893375324), okno od rozmowy 01 z zamrożeniem scaleń
i strażnikiem deploy-staging (w oknie 0 wdrożeń na stagingu). 48 porcji po 30 min (#595).
Przerwany po 17 porcjach o 13:30 UTC (soak-stop [52973221249](https://github.com/MiloszPiekarski/crypto_inteligence_app/actions/runs/52973221249)
z `a2804890`, czyli z #603: progi i podsumowanie każdej porcji wypisane przed sprzątaniem).
Decyzja rozmowy 01: test był już niezaliczony, a zamrożenie blokowało wszystkie rozmowy;
9 h wystarczyło, żeby odróżnić wyciek pamięci api od jej ustalenia się.

**Wynik: ❌ niezaliczony** (warunek: 48 porcji, każda z kodem 0). Wzór jest stały: porcje
nieparzyste kończą się kodem 99, parzyste kodem 0. Każda porcja nieparzysta obejmuje pełną
godzinę (np. 05:47–06:18), parzyste nie.

| Porcje               | p95 z cache | p95 bez cache | max         | 503 z Retry-After | nieudane checki          | progi                                                                   |
| -------------------- | ----------- | ------------- | ----------- | ----------------- | ------------------------ | ----------------------------------------------------------------------- |
| nieparzyste 1–17 (9) | 242–343 ms  | 247–349 ms    | 30,5–42,4 s | 230–604 na porcję | 99,93–99,95% zaliczonych | `checks` ✗ w 9/9, p95 z cache ✗ w 4/9 (porcje 3, 7, 15, 17: 309–343 ms) |
| parzyste 2–16 (8)    | 53–67 ms    | 48–61 ms      | 0,9–2,2 s   | 0                 | 0                        | wszystkie ✓                                                             |

Nieudane checki w porcjach nieparzystych: `przeglad` 190–562, `ocena` 4–25, `prognoza` 5–26,
`sygnal` 4–10, `swiece` 0–7 na porcję; jedyne odpowiedzi 5xx to 503 z Retry-After (inne kody 0),
`server_5xx` 0,03–0,07% (próg 0,1% zaliczony). Żądania wiszą do ok. 30–40 s i kończą się 503.
Backtesty: porcja 1 50/50, pozostałe 5/5. Ruch ok. 900–990 tys. żądań na porcję (ok. 500/s).

Diagnostyka rozmowy 02 w trakcie (staging-logs 52943234808, top-zapytan 52943237327,
procesy-api 52943285524): cykl workera o :00 trwa do ok. :05–:08 (narracje, Evaluator,
prognozy, oceny), ok. 50 s czasu bazy na cykl na tych samych rdzeniach co api; `candle.closed`
czyścił świece wszystkich aktywów w cache procesu, a nowe oceny 15-sekundową kopię oceny,
prognozy i sygnału, więc w tych minutach prawie każde żądanie szło do bazy. Pula połączeń
w chwili pomiaru (poza :00) 48/120. Źródło 503 (rozmowa 02, w kodzie): obsługa błędu bazy
w api (`errors.py`, `psycopg.OperationalError` przy zajętym czytniku albo przekroczonym terminie)
z `Retry-After: 30`. Przegląd rynku jest unieważniany przy każdym zdarzeniu (świece par i nowe
oceny o :00), a przy chybieniu każde równoczesne żądanie liczyło go osobno, więc dziesiątki
przeglądów zajmowały całą pulę czytnika (6 połączeń na proces). Logi api rotują przy tym ruchu
w ok. 1–2 h (5 × 20 MB), dlatego wcześniejszy odczyt staging-logs nie pokazał tych 503.
Poprawka w #604 (rozmowa 02): jedno liczenie naraz na klucz w procesie (czekający dostają
odpowiedź pierwszego) i cache świec unieważniany tylko dla aktywa ze zdarzenia.

**Pamięć:** k6 w każdej porcji ≤ ok. 340 MiB (poprawka z #595 działa). api: 677 MiB (05:18),
791 MiB (09:53), 836 MiB (13:28); przyrost zwalnia (+114 MiB w 4,5 h, potem +45 MiB w 3,5 h),
więc to raczej dochodzenie do stanu ustalonego niż liniowy wyciek; rozstrzygnie pełny soak.
Serwer przez 8 h 49 min stabilny: loadavg 4–5,5, wszystkie kontenery działały.

**Dalej:** poprawka rozmowy 02 (#604 i źródło 503 na `/v1/market/overview` w cyklu :00),
beta10 obejmująca pełną godzinę jako szybkie sprawdzenie, potem nowy soak 24 h w oknie od 01.

## Beta10 obejmująca pełną godzinę 31.12.2026 (staging `2f69ea20`: #604)

Sprawdzenie poprawki #604 (jedno liczenie naraz na klucz w cache odpowiedzi procesu, cache świec
per aktywo) przed nowym soakiem: beta10 w oknie od rozmowy 01, k6 od ok. 18:52, 500 VU od ok.
18:54 do 19:04 UTC ([53020264298](https://github.com/MiloszPiekarski/crypto_inteligence_app/actions/runs/53020264298)),
reset `pg_stat_statements` 18:47:30 (02, 53019729487).

| Metryka              | Wynik                                 | Próg       |
| -------------------- | ------------------------------------- | ---------- |
| p95 z cache          | 214 ms                                | ≤ 300 ms ✓ |
| p95 bez cache        | 221 ms                                | ≤ 1 s ✓    |
| 503 z Retry-After    | 13 (przegląd 11, ocena 1, sygnał 1)   | —          |
| `server_5xx`         | 0,00% (13 z 344 294)                  | ≤ 0,1% ✓   |
| `checks`             | 99,99%                                | 100% ✗     |
| 429                  | 0                                     | 0 ✓        |
| backtesty            | 50/50 (46 odrzuceń 503 z ponowieniem) | 50 ✓       |
| max czasu odpowiedzi | 11,9 s                                | —          |

Ruch 467 żądań/s, api śr. 94% CPU (do 126%), loadavg po teście 7,1. **Wynik: ❌** (tylko
`checks`). #604 zmniejszył liczbę 503 mniej więcej dziesięciokrotnie (w soaku 230–604 na porcję
30 min) i skrócił najdłuższe odpowiedzi z 30–42 s do 12 s, ale ich nie usunął. Test jest
niepełny: worker zaczął zużywać CPU dopiero ok. 19:03, więc objął głównie początek cyklu
godzinnego. p95 jest wyższe niż w beta10 z 30.12 bez pełnej godziny (71 i 65 ms). Pozostałe 503
analizuje rozmowa 02; kolejne sprawdzenie zacznie się ok. xx:57, żeby objąć :00–:10.

## Beta10 przez cały cykl godzinny 01.01.2027 (staging `cbf613bc`: #607)

Po #607 (czekający na przegląd rynku dostają kopię sprzed ≤ 60 s, a błąd liczącego nie wywołuje
ponownego liczenia). k6 od ok. 23:57:30, 500 VU od ok. 23:59:30 do 00:09:30 UTC
([53058654807](https://github.com/MiloszPiekarski/crypto_inteligence_app/actions/runs/53058654807)),
reset `pg_stat_statements` 23:52 (02, 53058113059). Tym razem test objął cały cykl workera:
worker 42–65% CPU od ok. 00:02 do 00:07, api w tych minutach 59–83%.

| Metryka              | Wynik                                   | Próg       |
| -------------------- | --------------------------------------- | ---------- |
| p95 z cache          | 604 ms                                  | ≤ 300 ms ✗ |
| p95 bez cache        | 606 ms                                  | ≤ 1 s ✓    |
| 503 z Retry-After    | 248 (ocena 243, prognoza 5, przegląd 0) | —          |
| `server_5xx`         | 0,08% (248 z 308 762)                   | ≤ 0,1% ✓   |
| `checks`             | 99,91%                                  | 100% ✗     |
| 429                  | 0                                       | 0 ✓        |
| backtesty            | 50/50 (48 odrzuceń 503 z ponowieniem)   | 50 ✓       |
| max czasu odpowiedzi | 10,4 s                                  | —          |

Ruch 419 żądań/s (w teście z 18:52: 467). **Wynik: ❌** (`checks` i p95 z cache). #607 usunął
503 na przeglądzie rynku (0), ale to samo zjawisko przeszło na ocenę (`/assessment`): po nowych
ocenach o pełnej godzinie kopia 15 s znika, żądania idą do bazy, a worker zajmuje w tych minutach
około połowy CPU serwera. Poprawkę (ten sam mechanizm co w #607 dla oceny, prognozy i sygnału)
robi rozmowa 02; nowy soak 24 h dopiero po niej.

## Beta10 przez cały cykl godzinny 01.01.2027 (staging `6fd51138`: #609)

Po #609 (zapas ≤ 60 s także dla oceny, prognozy i sygnału). k6 od ok. 05:57:30, 500 VU od ok.
05:59:30 do 06:09:30 UTC ([53097428424](https://github.com/MiloszPiekarski/crypto_inteligence_app/actions/runs/53097428424)),
reset `pg_stat_statements` 05:45 (02, 53096245461). Worker 38–75% CPU od ok. 06:02 do 06:07,
api w tych minutach 58–83%; #610 (`cpu_shares` workera) jeszcze nie był na stagingu.

| Metryka              | Wynik                                 | Próg       |
| -------------------- | ------------------------------------- | ---------- |
| p95 z cache          | 474 ms                                | ≤ 300 ms ✗ |
| p95 bez cache        | 448 ms                                | ≤ 1 s ✓    |
| p95 per endpoint     | 441–528 ms                            | —          |
| 503 z Retry-After    | 0                                     | —          |
| `server_5xx`         | 0,00% (0 z 325 298)                   | ≤ 0,1% ✓   |
| `checks`             | 100,00%                               | 100% ✓     |
| 429                  | 0                                     | 0 ✓        |
| backtesty            | 50/50 (39 odrzuceń 503 z ponowieniem) | 50 ✓       |
| max czasu odpowiedzi | 12,7 s                                | —          |

Ruch 442 żądania/s. **Wynik: ❌** (tylko p95 z cache). #609 usunął 503 na ocenie, prognozie
i sygnale: po raz pierwszy w teście obejmującym cykl godzinny wszystkie odpowiedzi są poprawne.
p95 jest równe na wszystkich endpointach, więc ogranicza już nie cache ani baza, tylko procesor
dzielony z workerem. Następny krok: #610 (niższy udział CPU workera), potem beta10 i soak 24 h.

## Beta10 przez cały cykl godzinny 01.01.2027 (staging `1904ccbd`: #609 i #610) — zaliczona

Po #610 (`cpu_shares: 512` dla workera, api zostaje przy 1024). k6 od ok. 08:57:30, 500 VU od
ok. 08:59:30 do 09:09:30 UTC ([53116089258](https://github.com/MiloszPiekarski/crypto_inteligence_app/actions/runs/53116089258)),
reset `pg_stat_statements` 08:41 (02, 53114515824). Worker 24–76% CPU od ok. 09:02 do 09:08,
api 43–102%.

| Metryka              | Wynik                                 | Próg       |
| -------------------- | ------------------------------------- | ---------- |
| p95 z cache          | 294 ms                                | ≤ 300 ms ✓ |
| p95 bez cache        | 276 ms                                | ≤ 1 s ✓    |
| p95 per endpoint     | 269–335 ms                            | —          |
| 503 z Retry-After    | 0                                     | —          |
| `server_5xx`         | 0,00% (0 z 337 118)                   | ≤ 0,1% ✓   |
| `checks`             | 100,00%                               | 100% ✓     |
| 429                  | 0                                     | 0 ✓        |
| backtesty            | 50/50 (50 odrzuceń 503 z ponowieniem) | 50 ✓       |
| max czasu odpowiedzi | 11,6 s                                | —          |

Ruch 457 żądań/s. **Wynik: ✅**, pierwszy raz wszystkie progi zaliczone w teście obejmującym cały
cykl godzinny workera. Zapas na p95 z cache jest mały (294 ms przy progu 300 ms), więc w soaku
24 h pojedyncza porcja z pełną godziną może go przekroczyć. Następny krok: soak 24 h w oknie od
rozmowy 01.

## Soak 24 h — trzecia próba 01–02.01.2027 (staging `440d8468`: #604, #607, #609, #610)

Start 01.01 o 10:10:36 UTC ([53123750336](https://github.com/MiloszPiekarski/crypto_inteligence_app/actions/runs/53123750336)),
koniec 02.01 ok. 10:55 UTC, wynik: soak-wynik [53288046883](https://github.com/MiloszPiekarski/crypto_inteligence_app/actions/runs/53288046883).
Okno od rozmowy 01 bez wdrożeń: strażnik anulował wszystkie 16 przebiegów deploy-staging z tego
czasu, a scalanie zmian w narzędziach testu było zakazane. Staging przez całą dobę stał na
`440d8468`. Komplet 48 porcji po 30 min.

**Wynik: ❌ 46/48** (warunek: 48 porcji z kodem 0). Porcje 28 (ok. 00:07–00:37 UTC) i 29
(00:38–01:08) przekroczyły jeden próg, p95 z cache:

| Porcja                      | p95 z cache                       | p95 bez cache | max    | żądania | 503 | `checks` |
| --------------------------- | --------------------------------- | ------------- | ------ | ------- | --- | -------- |
| 27 (23:36–00:07, z północą) | 191 ms                            | 173 ms        | 3,6 s  | 956 821 | 0   | 100%     |
| **28**                      | **988 ms** ✗                      | 920 ms        | 3,7 s  | 773 126 | 0   | 100%     |
| **29**                      | **454 ms** ✗                      | 423 ms        | 5,1 s  | 901 687 | 0   | 100%     |
| 30                          | 62 ms                             | 55 ms         | 1,0 s  | 975 260 | 0   | 100%     |
| pozostałe 44                | ≤ 250 ms (mediana wszystkich 148) | ≤ 250 ms      | ≤ 11 s | —       | 0   | 100%     |

Cała doba: 46 187 238 żądań, 0 × 5xx, 0 × 503, 0 × 429, 0 nieudanych sprawdzeń, backtesty
285/285. Przeszły wszystkie porcje z cyklem godzinnym workera (ok. 24), po poprawkach #604, #607, #609
i #610. Porcje 28 i 29 nie mają błędów, tylko cały serwer jest wolniejszy. Przyczyna według
rozmowy 02 (staging-logs 53242472491): dobowa kompaktacja strumienia (stream-compact) 2027-01-01
od 00:16:18 do 00:44:54 UTC (1716 s, 6,51 mln wiadomości) na pełnym rdzeniu (`cpus: 1.0`) z
domyślnym `cpu_shares` 1024, czyli 2 razy więcej niż worker po #610. Porcja 29 nachodzi na
kompaktację tylko przez 7 min, a i tak ma p95 454 ms, więc po 00:45 mogło działać jeszcze inne
zadanie dobowe (np. kompresja Timescale); sprawdzi to akcja zadania-bazy z #623.

**Pamięć:** k6 w każdej porcji ≤ ok. 340 MiB. api: 615 MiB (10:46), 675 (15:23), 884 (19:26),
921 (23:28), 963 (03:31), 1015 MiB (07:31). Przyrost zwalnia z ok. 50 do ok. 13 MiB/h, ale nie
ustał; do sprawdzenia po stronie aplikacji (profil pamięci api w dłuższym przebiegu), daleko od
limitu. Postgres ok. 2,0 GiB, obciążenie serwera 4–6.

**Dalej:** #623 (rozmowa 02: `cpu_shares` 256 dla stream-compact i akcja zadania-bazy), beta10 ok.
00:17 UTC w środku kompaktacji, potem nowy pełny soak 24 h jako dowód G15.

## Dalej

Poprawkę robi rozmowa 02 (decyzja rozmowy 01, 25.12.2026; `http_api/signals.py` należy do
E19): pamięć podręczna `type_infos` z TTL ok. 60 s albo agregat w SQL z testem równości,
jednorazowe `load_universe` i `load_types`, cache przed `to_thread` w `ReadLimit`; `httptools`
i asynchroniczny Valkey osobno. Rozmowa 09 po wdrożeniu powtarza beta10 i dopisuje wynik
tutaj. Pula połączeń w czytnikach odpada (decyzja rozmowy 01 po profilu przy danych jak na stagingu).
Rozkład zapytań Postgresa z okna beta10 (`pg_stat_statements`) pobiera rozmowa 02 przez
`staging-admin`; jeśli się nie da, trafia do spraw właściciela.

**Rozmiar serwera (argument do decyzji właściciela W4):** przy 550 VU (beta × 10) oba rdzenie
A1 (2 OCPU) były nasycone: api ok. 1 rdzeń, Postgres do 1,5 rdzenia, loadavg 3,4. Tanie
poprawki CPU w API zmniejszą koszt api, ale nie koszt Postgresa; jeśli powtórka beta10 po nich
dalej nie mieści się w NF-02, kolejnym krokiem jest więcej rdzeni (A1 Always Free pozwala do
4 OCPU, decyzja i koszt po stronie właściciela) albo jawne obniżenie profilu docelowego.
Drugi rdzeń dla api (`--workers 2`) wymaga przeniesienia limitów WebSocket z pamięci procesu
(recenzja N3).
