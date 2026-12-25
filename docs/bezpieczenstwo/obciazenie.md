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
