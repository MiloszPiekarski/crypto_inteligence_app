# Recenzja: E7 pełne, PR 2 (agent Derivatives, ciągłość 14 dni) — rozmowa produktu 04

Niezależny recenzent (osobny agent), 21.12.2026.

## Zakres

`git diff claude/E7-agenci-pelni claude/E7-derywaty-ciaglosc` (HEAD = `26f915d`,
„feat(E7): agent Derivatives (funding, OI, przegrzanie), raport ciągłości 14 dni (G7)”):
`agents/_impl/derivatives.py`, `agents/_impl/agents.py` (`rolling_zscore`, `DerivativesAgent`),
`agents/_impl/continuity.py`, `agents/__main__.py` (`wire_worker`, `report_main`,
`continuity_main`), `agents/_impl/worker.py`, `agents/_impl/walkforward.py`, `panel.py`,
`infra/compose/staging/ensure-writer-role.sh`, `.github/workflows/agents-continuity.yml`,
`gates/G7.yaml`, testy.

Testy uruchomione w tej sesji:

- `uv run pytest --no-cov -q services/platform/tests/agents/test_agent_derivatives.py
  services/platform/tests/agents/test_agent_continuity.py scripts/tests/test_workflows.py`:
  **89 passed**.
- `services/platform/tests/marketdata/test_writer_role_script.py`: **nie uruchomiony**
  (122 testy odznaczone, wymagają Dockera, którego w sesji nie ma). Ocena uprawnień poniżej
  jest z lektury skryptu i testu, nie z przebiegu.
- Własna próba numeryczna `rolling_zscore` na stałym fundingu 0,0001 po okresie zmiennym
  (20 000 wierszy): |z| ≤ 5·10⁻⁸, czyli koszyk „mid” (patrz D1).

## Ustalenia

### B (blokujące)

Brak. Nie znalazłem zaglądania w przyszłość, wstrzyknięcia SQL ani nadmiaru uprawnień.

### W (ważne)

**W1. Odczyt przyrostowy gubi spóźnione punkty pojedynczej pary**
`services/platform/src/goatcash/agents/_impl/derivatives.py:135` (`refresh`, `_last` na klucz
`(tabela, giełda)`). Znacznik postępu jest wspólny dla wszystkich 150 par (maksimum `ts` ze
wszystkich baz), a zapas to tylko 2 dni. Ingest zapisuje każdą parę od jej własnego ostatniego
punktu, a błąd pary nie zatrzymuje innych (`marketdata/_impl/derivatives.py`, opis modułu).
Para, której ingest nie działał dłużej niż 2 dni, po naprawie dopisze punkty starsze niż
`_last − 2 dni`. Worker nie przeczyta ich do restartu. To samo dotyczy jednorazowego
uzupełniania historii Bybit wstecz (`_extend`, raz na proces ingest), gdy worker wystartował
wcześniej. Skutek: dziury w fundingu w pamięci workera, więc inne z-score i koszyki niż
w raporcie walk-forward, który czyta bazę od zera. Nie jest to zaglądanie w przyszłość, ale
przebieg na żywo i raport się rozjeżdżają.
Poprawka: znacznik na `(tabela, giełda, baza)` (zapytanie z `ts >= since` per baza albo
`GROUP BY`/`LATERAL`) albo okresowe pełne przeładowanie (np. raz na dobę), plus test
z parą zaległą o ponad 2 dni.

**W2. Rozjazd czasu dostępności: przebieg na żywo i walk-forward**
`services/platform/src/goatcash/agents/_impl/worker.py:114` i
`services/platform/src/goatcash/agents/_impl/derivatives.py:152` (`align_last`, reguła
`ts ≤ as_of`). Cache odświeża się raz na `as_of`, przy pierwszym `features.ready`, czyli tuż
po świecach. Ingest derywatów biegnie w tym samym cyklu po świecach (150 par × 2 giełdy), więc
w godzinie rozliczenia fundingu i dla OI Bybit z pełnej godziny w chwili odświeżenia zwykle
nie ma jeszcze punktu z `ts = as_of`. Worker użyje wtedy poprzedniej stawki i OI z `as_of − 1 h`.
Walk-forward (`walkforward.py:253`) i test `test_point_in_time_truncated_equals_full` traktują
punkt jako znany dokładnie w `ts`. Dane historyczne są więc nieco świeższe niż na żywo
(wiersze w godzinach rozliczenia, `oi_change_24h`, przegrzanie).
Poprawka: jedna reguła dla obu dróg, np. `ts ≤ as_of − opóźnienie` (1 h) w `align_last`, albo
odświeżanie przy każdej parze z zapisem chwili odczytu. Regułę opisać w docstringu modułu.

**W3. Bramka wydajności nie obejmuje nowego agenta**
`services/platform/tests/agents/test_agent_performance.py` (cel `agents-performance-test`,
„wszyscy dla 150 par ≤ 60 s”). Test nie buduje `DerivativesCache`, więc `DerivativesAgent`
kończy od razu na `InsufficientDataError`. Kosztu `pair_series` (wyrównanie całej historii
pary, 4× `sorted` słownika) i `rolling_zscore` po całej historii nikt nie mierzy. Na oko
koszt jest mały (milisekundy na parę), ale kryterium G7 dotyczy wszystkich agentów.
Poprawka: w teście wydajności dołożyć cache z syntetycznym fundingiem (rok, co 8 h) i OI
(3 dni, co 1 h) dla 150 par.

**W4. Pamięć cache w workerze i raporcie (słowniki Pythona na punkt)**
`services/platform/src/goatcash/agents/_impl/derivatives.py:118-148` i
`services/platform/src/goatcash/agents/__main__.py:884`. Punkt to wpis `dict[int, float]`
(ok. 100–150 B z obiektami). Worker: 400 dni × 3 rozliczenia × 150 par × 2 giełdy ≈ 360 tys.
punktów (ok. 50 MB). Wiele kontraktów Bybit ma jednak funding co 4 h albo co 1 h, a wtedy
wychodzi do 8× więcej. Raport: `lookback 10 000 dni` czyta pełną historię Bybit od początku
świec (S11) dla 150 par, ok. 1 mln punktów, a do tego `fetchall()` całej odpowiedzi naraz.
Usługa `worker` w `compose.yaml` nie ma limitu pamięci, więc nic tego nie ograniczy.
Poprawka: zmierzyć na stagingu (`docker stats` po pierwszym odczycie) i zapisać wynik.
Najlepiej trzymać szeregi jako tablice numpy (`ts`, `values`) scalane przy odświeżeniu,
w raporcie ograniczyć funding do `lookback_days + zscore_days` agenta, a odczyt robić
kursorem po stronach.

**W5. Skrót danych raportu nie obejmuje derywatów**
`services/platform/src/goatcash/agents/_impl/walkforward.py:250`. `data_hash` liczy tylko
świece, a od tego PR wynik raportu (dowody `derivatives`) zależy też od `funding_rates`.
Uzupełnienie historii fundingu zmienia raport, a skrót danych zostaje ten sam, więc raport
G7p traci odtwarzalność.
Poprawka: dołączyć do skrótu punkty fundingu z cache (albo osobne pole `derivatives_hash`
w raporcie i dokumencie JSON).

### D (drobne)

**D1.** `agents/_impl/agents.py:882-901` (`rolling_zscore`): wariancja z różnicy sum
skumulowanych. Przy stałym fundingu (częste 0,0001) `sd` wychodzi z szumu zaokrągleń
zamiast 0. Zmierzone |z| ≤ 5·10⁻⁸, więc koszyk „mid” jest poprawny i wpływu nie ma, ale
warunek `sd > 0` nie działa zgodnie z intencją. Poprawka: próg względny
(`sd > 1e-9 · max(|mean|, 1e-12)`) albo NaN przy `var < eps`.

**D2.** `derivatives.py:139-145`: przycinanie okna działa tylko dla baz zwróconych
w bieżącym odczycie. `PostgresDerivativesReader` nie zwraca baz bez nowych wierszy, więc
punkty pary z zatrzymanym fundingiem nigdy nie znikają. `InMemoryDerivativesSource` zwraca
puste listy, więc test (`test_cache_incremental_with_late_point_and_window`) tego nie łapie.
Poprawka: przycinać wszystkie bazy klucza.

**D3.** `derivatives.py:69-84` (SQL bez górnej granicy) przy `report_main --until` w
przeszłości czyta punkty po `until`. Wyniku to nie zmienia (`align_last` odrzuca `ts > as_of`),
ale niepotrzebnie zajmuje pamięć. Poprawka: parametr `until` i `ts < %(until)s`.

**D4.** `__main__.py:1000-1005` (`_CONTINUITY_ROWS`): brak filtra kwotowania
(`e.quote_asset_id`). Gdyby pojawiło się drugie kwotowanie, dowody np. BTC/USDC liczyłyby się
jako BTC/USDT. Poprawka: `JOIN assets q ON q.asset_id = e.quote_asset_id AND q.symbol = %s`.

**D5.** `continuity.py:103`: napis „14 dni bez luk” jest stały, a okno ustawia `--days`.
Poprawka: wziąć wartość z `result.hours // 24`.

**D6.** `__main__.py:1048`: wyjątek „para bez kontraktu wieczystego” zależy od istnienia
wiersza `instruments` z `kind='perp'`, a ten tworzy dopiero udany zapis ingestu. Para, dla
której ingest nigdy się nie udał (np. inny symbol perpa na giełdzie), zostanie wyłączona po
cichu. Raport pokazuje ją w kolumnie „Pary bez danych z definicji”, więc luki nie są ukryte
całkowicie, ale bramka przejdzie. Poprawka: jawna lista par bez perpów w konfiguracji
(`universe.toml` albo `agents.yaml`) i błąd, gdy zbiór z bazy się od niej różni.

**D7.** `agents.py:936`: okno koszyków `lo = i − lookback` obejmuje `365·24 + 1` wierszy,
a `HistoricalAgent` (`agents.py:813`) liczy `i − lookback + 1`. Drobna niespójność o jeden
wiersz, bez wpływu na poprawność.

**D8.** `worker.py:108-115`: przy zaległościach z przeplecionymi `as_of` (stary, nowy, stary)
`_panels` jest resetowany przy każdej zmianie i każda zmiana wywołuje `refresh`. Odczyt jest
przyrostowy, więc to tani koszt, ale da się go uniknąć, odświeżając tylko przy nowej
pełnej godzinie `now_ms`.

## Ocena punktów zlecenia

1. **Uprawnienia `goatcash_worker`.** `open_interest=SELECT` to minimum potrzebne do odczytu.
   `instruments` i `assets` worker miał już przez SELECT (`ensure-writer-role.sh:115`), tak
   samo `funding_rates` (carry), `evidence` i `agents` dla raportu ciągłości. Test dopisuje
   `open_interest` do `EXPECTED_TABLES`, a INSERT, UPDATE i DELETE do `REWRITES` (każde ma
   się nie udać). To pokrywa zapis. Testu nie uruchomiłem (Docker).
2. **SQL.** Wszystkie wartości idą przez parametry (`%(ex)s`, `%(quote)s`, `%(since)s`,
   `%s`). Nazwa tabeli wybierana jest z zamkniętego słownika `_SQL` (`LiteralString`,
   `ValueError` dla innej). JOIN-y są poprawne: baza i kwotowanie przez `instruments`,
   `kind='perp'`. Parametry czasu są świadomymi strefy datetime w UTC, a
   `extract(epoch …)` daje milisekundy UTC. Uwaga o kwotowaniu w raporcie ciągłości: D4.
3. **Point-in-time.** `align_last` bierze ostatni punkt z `ts ≤ as_of` i odrzuca starsze niż
   `max_age`. `Panel.until` przycina `funding` i `open_interest`. `rolling_zscore` patrzy
   tylko wstecz. Koszyki biorą wiersze z `forward_log_returns` obciętej historii (zwrot znany
   w `as_of`). `attach_pair` działa tylko dla ocenianej pary. Walk-forward dokleja szeregi do
   pełnego panelu, ale ocenia `panel.until(day)`, więc przyszłe wiersze nie trafiają do
   agenta. Zaglądania w przyszłość nie znalazłem. Zostaje rozjazd czasu dostępności (W2)
   i spóźnione punkty (W1).
4. **Współdzielenie połączenia.** `_connect` ustawia `autocommit=True`, więc nieudany SELECT
   nie zostawia przerwanej transakcji i nie psuje zapisu dowodów. Połączenia narracji (wątek
   `BackgroundNarrations`) są osobne (`from_url` w `narration_job`). `assessment_job` używa
   `evidence.asset_ids` w wątku głównym. Raport walk-forward czyta kolejno na jednym
   połączeniu tylko do odczytu. Liczba połączeń workera bez zmian (15 z limitu 20, plus 1 dla
   jednorazowego kontenera ciągłości). Uwag nie mam.
5. **Raport ciągłości.** Siatka to agenci × pary × pełne godziny. Luka to każdy brak, bez
   tłumaczenia. Agent bez oczekiwanych dowodów nie przechodzi. Wyłączony agent daje kod 1.
   Okno [start, end) i godziny są wyrównane. Wyjątek dla par bez perpów: D6. Workflow:
   tylko `workflow_dispatch`, `environment: staging`, `permissions: {}` (job: tylko
   `id-token`), polecenie zdalne w apostrofach bez zmiennych runnera i sekretów, `pipefail`
   z `tee`, więc kod raportu przechodzi na krok. Klucz SSH i Tailscale jak w
   `agents-report.yml`.
6. **Pamięć i czas.** Czas na parę wygląda na milisekundy, ale bramka tego nie mierzy (W3).
   Pamięć: W4.

## Werdykt

**Do scalenia po rozważeniu W1–W5; nic nie blokuje.** Bezpieczeństwo (uprawnienia, SQL,
workflow) i brak zaglądania w przyszłość są w porządku. W1 i W2 to rozjazd między workerem
a raportem walk-forward, a nie wyciek przyszłości. Rekomenduję naprawić W1 i W2 w tym PR
(mała zmiana i test), bo bez tego dowody na stagingu, z których liczy się G7, różnią się od
replayu. W3–W5 można zrobić w tym PR albo jawnie odłożyć z zapisem w stanie rozmowy 04.
