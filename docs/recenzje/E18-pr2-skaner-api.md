# Recenzja bezpieczeństwa: E18, PR 2 (#470), API skanu Solana

Niezależny recenzent (osobny agent, „Tryb ścieżki produktu”, pkt 5: logowanie, uprawnienia,
sekrety), 21.12.2026, gałąź `claude/E18-skaner-api` na `52700080`. Wynik: 0 krytycznych,
3 ważne, 6 drobnych. Wszystkie poprawione w tym samym PR, oprócz części W2 i D4, które są
zapisane jako decyzje (niżej).

## Odpowiedzi i poprawki

| Ustalenie                                                                                   | Działanie                                                                                                                                                                                                                                                                                                                         | Gdzie                                                    | Test                                                                                                                          |
| ------------------------------------------------------------------------------------------- | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | -------------------------------------------------------- | ----------------------------------------------------------------------------------------------------------------------------- |
| W1: awaria dostawcy, budżet, uszkodzony JSON → 500 albo 422; limit konta zużyty             | poprawione: osobny `InvalidMintError` (422), błędy dostawcy, budżetu, kolejki i czasu → 503 z `Retry-After: 60` bez szczegółów; skan zakończony błędem zwraca limit; uszkodzony JSON dostawcy → `TransportError`                                                                                                                  | `scan.py`, `rpc.py`, `service.py`, `http_api/onchain.py` | `test_provider_errors_are_503_and_keep_limit`, `test_failed_scan_refunds_limits`                                              |
| W2: liczniki tylko w pamięci, budżet bez zmiany miesiąca, kilka kont zużywa budżet          | częściowo: budżet zeruje się z nowym miesiącem UTC, dzienny limit globalny (60 skanów) obok limitu konta. **Decyzja:** przeniesienie liczników do Valkey przed udostępnieniem publicznym (G16), razem z rozmową 02 (właściciel `limits.py`); do tego czasu restart zeruje liczniki, a skaner jest dostępny tylko dla zalogowanych | `rpc.py`, `service.py`, `docs/produkt/stan/11.md`        | `test_monthly_budget_rolls_over`, `test_global_daily_limit_and_busy_queue`                                                    |
| W3: pamięć bez granic, kolejka bez limitu, skan bez limitu czasu, `Retry-After` bez granicy | poprawione: cache najwyżej 1000 wpisów z usuwaniem wygasłych, liczniki dnia czyszczone o północy UTC, najwyżej 2 + 20 skanów w toku (`BusyError` → 503), 45 s na skan, `Retry-After` dostawcy najwyżej 10 s                                                                                                                       | `service.py`, `rpc.py`                                   | `test_cache_is_bounded_and_pruned`, `test_daily_counters_reset_on_new_day`, `test_scan_timeout`, `test_retry_after_is_capped` |
| D1: anulowanie zapytania prowadzącego przerywa czekających                                  | poprawione: skan jako osobne zadanie (`asyncio.ensure_future` + `shield`)                                                                                                                                                                                                                                                         | `service.py`                                             | `test_cancelled_leader_does_not_cancel_follower`                                                                              |
| D2: surowe błędy i stan budżetu w `incomplete_reasons`                                      | poprawione: na zewnątrz tylko „<krok>: odczyt niepełny”, szczegóły w logu                                                                                                                                                                                                                                                         | `risk.py`                                                | `test_incomplete_reasons_hide_provider_details`                                                                               |
| D3: brak `Cache-Control: no-store` przy `remaining_today`                                   | poprawione                                                                                                                                                                                                                                                                                                                        | `http_api/onchain.py`                                    | `test_response_is_not_cached_by_browsers`                                                                                     |
| D4: pole `cached` zdradza, że ktoś skanował mint w ostatnich 10 min                         | **decyzja:** bez zmian, bo dane łańcucha są publiczne, a skaner jest dziś tylko dla właściciela; wrócić przy udostępnieniu publicznym (G16)                                                                                                                                                                                       | `docs/produkt/stan/11.md`                                | —                                                                                                                             |
| D5: zły `GOATCASH_SOLANA_RPC_URL` → 500                                                     | poprawione: skaner nieskonfigurowany (503), w logu bez adresu                                                                                                                                                                                                                                                                     | `service.py`                                             | `test_bad_rpc_url_is_not_configured`                                                                                          |
| D6: zbędne ustawienie `Retry-After`                                                         | poprawione                                                                                                                                                                                                                                                                                                                        | `http_api/onchain.py`                                    | —                                                                                                                             |

Decyzje: decyzja asystenta, zgoda ogólna właściciela 16.12.2026.

## Raport recenzenta (bez zmian)

# Recenzja bezpieczeństwa: E18 PR 2 (`claude/E18-skaner-api`, commit 52700080)

Recenzent niezależny (osobny agent), 21.12.2026. Zakres: endpoint `GET /v1/onchain/tokens/{mint}`,
serwis skanów (limit dzienny, cache, single-flight), klucz RPC, dowód `OnChainRisk`, zmiany w testach API.
Kodu nie zmieniałem.

## Wynik ogólny

**Brak ustaleń krytycznych.** Logowanie i blokada konta działają tak jak w innych endpointach tylko dla
zalogowanych; klucz RPC nie wycieka do odpowiedzi, `repr` ani wyjątków; użytkownik nie wpływa na adres RPC
(brak SSRF); dowód jest zawsze walidowany schematem przed wysłaniem. Są 3 ustalenia ważne (obsługa błędów,
limit i budżet tylko w pamięci procesu, nieograniczony cache) i kilka drobnych.

## Co jest w porządku (sprawdzone)

- **Logowanie:** `user: CurrentUser` (`http_api/onchain.py:89`) = `current_user`
  (`http_api/auth.py:163`): brak tokenu = 401, zły token = 401, konto zablokowane = 403 (`_not_blocked`,
  stan z bazy przy każdym zapytaniu). To ta sama zależność, której używa `limited(..., login=True)` w czacie
  i generatorze. Zależność rozwiązuje się przed walidacją ścieżki i przed `_service()`, więc 403/401 padają
  zanim cokolwiek kosztuje kredyty.
- **Macierz autoryzacji obejmuje nową operację automatycznie:** `test_blocked_account_allow_list_is_explicit`
  (`tests/api/test_api_admin.py:518`) i `test_every_operation_with_login_documents_403` iterują po każdej
  operacji z `401` w kontrakcie; `getOnchainToken` deklaruje `responses(401, 403, 422, 429, 503)`, więc jest
  w obu i przeszła (403 z komunikatem blokady). `test_covers_all_operations` wymusza obecność
  `getOnchainToken` w `ALL`.
- **Walidacja ścieżki:** `^[1-9A-HJ-NP-Za-km-z]{32,44}$` (alfabet base58, bez `0OIl`), do tego
  `pubkey_bytes(mint)` w `scan_token` (`scan.py:213`) odrzuca adres, który nie dekoduje się do 32 bajtów, zanim
  pójdzie jakiekolwiek zapytanie RPC. Wartość trafia do RPC tylko jako parametr JSON (`getAccountInfo`,
  `memcmp.bytes`), nigdy do adresu URL: brak SSRF i wstrzyknięcia.
- **Klucz RPC (`rpc.py`):** adres tylko ze zmiennej `GOATCASH_SOLANA_RPC_URL`, tylko `https://`; `__repr__`
  ukrywa adres; błędy aiohttp (których `str` zawiera `url=...` z kluczem) są zamieniane na
  `TransportError(type(exc).__name__) from None`; HTTP != 200 daje `RpcError("http", status, ...)` bez adresu;
  komunikat o złym schemacie zawiera tylko nazwę zmiennej. Brak instrumentacji OTel dla aiohttp (tylko
  FastAPI), więc adres nie trafia do śladów. Timeout `ClientTimeout(total=10)` na zapytanie.
- **Dane innego użytkownika:** odpowiedź zawiera wyłącznie publiczne dane łańcucha i `remaining_today`
  liczone dla `user.user_id` z tokena. Cache jest kluczowany samym mintem (dane publiczne, bez szkody).
  Ścieżka nie jest objęta cache odpowiedzi Valkey (`cache.py:60`, regex `CACHED` jej nie obejmuje).
- **Dowód:** `onchain_risk_evidence` (`risk.py:68`) zawsze waliduje Draft 2020-12 (`additionalProperties:
  false`, wzorzec mintu, UUID, `facts` maks. 12) i rzuca `EvidenceError`; endpoint zamienia go na 503 bez
  szczegółów, a powód idzie do logu. Brak ścieżki, w której dowód wychodzi bez walidacji.
- **Współbieżność limitu:** sprawdzenie i zwiększenie licznika (`service.py:101–103`) nie mają `await`
  pomiędzy, więc w jednej pętli asyncio są atomowe. Próba: 8 równoległych skanów różnych mintów z jednego konta
  przy limicie 2 = dokładnie 2 skany, 6 odmów. Single-flight: drugi pytający czeka na ten sam skan i nie zużywa
  limitu.
- **Wyłączenia w testach:** `test_api_cache.py` i `test_api_db.py` wykluczają tylko `getOnchainToken`
  (listy `operation_id` dopisane, reszta filtrów bez zmian); operacja jest pokryta w głównym
  `test_api_schemathesis.py` z atrapą skanera i tokenem świeżego użytkownika (`AUTH_PATHS` + `/v1/onchain`).
  Dopisanie `/v1/onchain` do `AUTH_PATHS` nie zmienia innych operacji (prefiks dotyczy tylko tej ścieżki).

## Ustalenia

### W1 (ważne): błędy RPC i wyczerpany budżet przy pierwszym zapytaniu dają 500 zamiast 503, a mimo to zużywają limit konta

- **Gdzie:** `onchain/_impl/scan.py:215–220` (pierwszy `_account(rpc, mint, ...)` i `acc.decode_mint` są
  poza `try ... except ScanFailure`), `http_api/onchain.py:91–104` (endpoint łapie tylko `NotConfiguredError`,
  `DailyLimitError`, `ValueError`), `onchain/_impl/service.py:103` (licznik zwiększany przed skanem).
- **Scenariusz:** po wyczerpaniu miesięcznego budżetu kredytów (`Budget.charge` -> `BudgetExceededError`)
  albo przy niedostępnym dostawcy (`RpcUnavailableError`, `RpcError`, `DecodeError`) każde zapytanie o nowy
  mint kończy się nieobsłużonym wyjątkiem: 500 „Błąd serwera” (szczegóły nie wyciekają: sprawdzone, odpowiedź
  to `{"type":"about:blank","title":"Błąd serwera","status":500}`). Konto traci jeden skan z dziennego limitu
  (próba: `remaining` 3 -> 2 po błędzie). Niedostępność dostawcy wygląda w monitoringu jak błąd aplikacji,
  a klient nie dostaje `Retry-After`. Dodatkowo każdy `ValueError` ze skanera (np.
  `json.JSONDecodeError` z `resp.json()` przy uszkodzonej odpowiedzi dostawcy, sprawdzone próbą) jest
  zgłaszany użytkownikowi jako 422 „To nie jest mint tokena SPL.”.
- **Poprawka:** w endpoincie złapać `BudgetExceededError`, `RpcUnavailableError`, `RpcError` (eksport przez
  `onchain.api`) i odpowiedzieć 503 z `Retry-After` i stałym komunikatem; logować tylko
  `type(exc).__name__`. W skanerze rozróżnić „zły mint” własnym wyjątkiem (np. `NotAMintError(ValueError)`)
  zamiast gołego `ValueError`, a w endpoincie łapać tylko ten typ. Rozważyć zwrot jednostki limitu, gdy skan
  padł przed pierwszym udanym zapytaniem (nie zużył kredytów), albo zostawić świadomie i zapisać decyzję.
  Test: atrapa skanera rzucająca `BudgetExceededError` -> 503.

### W2 (ważne): dzienny limit na konto i miesięczny budżet kredytów żyją tylko w pamięci procesu

- **Gdzie:** `onchain/_impl/service.py:64` (`_used: dict`), `onchain/_impl/rpc.py:88–113`
  (`Budget.used_this_month`), `http_api/onchain.py:72–78` (serwis tworzony leniwie w `app.state`).
- **Scenariusz:** usługa `api` restartuje się przy każdym wdrożeniu (`deploy-staging` po każdym scaleniu do
  `main`) i przy awarii (`restart: unless-stopped`). Po restarcie licznik konta wraca do 20, a
  `used_this_month` do 0, więc ochrona „najwyżej 80% darmowego planu” (kryterium G18) nie trzyma w skali
  miesiąca: przy kilku wdrożeniach dziennie da się zużyć wielokrotność 800 tys. kredytów. Odwrotny błąd:
  `used_this_month` nigdy nie wraca do zera przy zmianie miesiąca (brak klucza miesiąca), więc przy długim
  czasie życia procesu skaner zostaje zablokowany na stałe do restartu. Przy więcej niż jednym procesie
  (dziś jeden, `compose.yaml:69–81`) limit i budżet mnożą się przez liczbę procesów. Obejście przez wiele kont
  (Sybil): 20 skanów na konto dziennie, budżet wspólny, więc kilkadziesiąt kont wyczerpuje budżet miesiąca
  w jeden dzień = odmowa usługi skanera dla wszystkich (kosztu ponad plan darmowy nie ma, o ile konto u
  dostawcy nie ma karty; do potwierdzenia przez właściciela).
- **Poprawka:** licznik konta i budżet w Valkey (jak `limited(...)`: `INCR` z `EXPIRE` do końca dnia UTC /
  miesiąca, klucz `onchain:used:{user}:{yyyymmdd}` i `onchain:credits:{yyyymm}`), fail-closed przy
  niedostępnym Valkey (jak czat i generator: bez limitu nie wołamy płatnego dostawcy). Minimum na teraz:
  klucz miesiąca w `Budget` (zerowanie przy zmianie miesiąca) i jawny zapis w stanie 11.md, że limit resetuje
  się przy wdrożeniu. Dodatkowo globalny dzienny limit skanów (np. 1/30 budżetu miesiąca), żeby kilka kont
  nie zjadło miesiąca w jeden dzień.

### W3 (ważne): cache, `_used` i kolejka nie mają górnej granicy

- **Gdzie:** `onchain/_impl/service.py:58–60` i `78–89` (wpis usuwany tylko przy ponownym pytaniu o ten sam
  mint), `service.py:64` (`_used` nigdy nie czyszczony ze starych dni), `service.py:105–112` (semafor
  `max_concurrent=2`, brak limitu oczekujących i brak limitu czasu całego skanu).
- **Scenariusz:** wpisy po upływie TTL zostają w pamięci (próba: 500 skanów różnych mintów z przesuwanym
  zegarem, po wygaśnięciu wszystkich w `_cache` zostało 324 wpisów, w `_used` 500 kluczy). Tani skan
  dowolnego mintu SPL spoza pump.fun kosztuje kilka kredytów, więc przy wielu kontach da się wpisać dziesiątki
  tysięcy `ScanResult` (z listami posiadaczy i kupujących), aż proces API zabraknie pamięci. Druga ścieżka:
  wiele równoległych zapytań o różne minty z różnych kont czeka bez końca na semafor (skan pump.fun to
  dziesiątki zapytań przy 8 rps, plus `Retry-After` dostawcy bez górnej granicy w `rpc.py:181`), trzymając
  połączenia; to dotyka całego procesu API, nie tylko skanera.
- **Poprawka:** ograniczony cache TTL/LRU (np. `maxsize=1000`) albo czyszczenie wygasłych wpisów przy
  każdym zapisie; usuwanie z `_used` kluczy innych dni przy zmianie dnia (albo przeniesienie do Valkey, W2);
  limit oczekujących (np. 503 „skaner zajęty”, gdy w kolejce > N) i `asyncio.timeout` na cały skan;
  ograniczenie `retry_after_s` z odpowiedzi dostawcy (np. do 30 s).

### D1 (drobne): anulowanie skanu prowadzącego anuluje odpowiedź innych kont czekających na ten sam mint

- **Gdzie:** `service.py:97–99` i `118–121`.
- **Scenariusz:** konto A zaczyna skan, konto B czeka (`asyncio.shield`), zapytanie A zostaje anulowane
  (rozłączenie, timeout serwera pośredniczącego): B dostaje `CancelledError` (próba: obie odpowiedzi
  `CancelledError`). Nie zużywa limitu B, ale B dostaje błąd bez powodu; atakujący może w ten sposób psuć
  skany innych tylko przy precyzyjnym wyczuciu czasu.
- **Poprawka:** uruchamiać skan jako osobne zadanie (`asyncio.create_task`) niezależne od żądania
  prowadzącego, a każde żądanie czeka na nie przez `shield`.

### D2 (drobne): stan budżetu operacyjnego w odpowiedzi

- **Gdzie:** `scan.py` (każde `except ScanFailure as exc: result.incomplete.append(f"...: {exc}")`),
  `risk.py:100` (`incomplete_reasons`), `rpc.py:103–106`.
- **Scenariusz:** przy wyczerpaniu budżetu w trakcie skanu użytkownik widzi w dowodzie tekst
  `limit kredytów: 812345 + 10 > 800000 (80% z 1000000)`, a przy błędach węzła surowy komunikat dostawcy.
  To nie jest sekret, ale ujawnia stan zużycia budżetu (ułatwia W2) i nieprzefiltrowany tekst zewnętrzny.
- **Poprawka:** w `incomplete_reasons` stałe komunikaty („limit kredytów skanu”, „dostawca RPC
  niedostępny”), szczegóły tylko w logu.

### D3 (drobne): brak `Cache-Control: no-store`

- **Gdzie:** `http_api/onchain.py` (odpowiedź 200).
- **Scenariusz:** odpowiedź zawiera `remaining_today` konkretnego konta; `account.py` ustawia `no-store` dla
  danych jednej osoby. Cloudflare domyślnie nie zapisuje JSON z `Authorization`, więc ryzyko jest niskie.
- **Poprawka:** `response.headers["Cache-Control"] = "private, no-store"`.

### D4 (drobne): pole `cached` jako wyrocznia cudzych skanów

- **Gdzie:** `http_api/onchain.py:119`.
- **Scenariusz:** `cached: true` przy pierwszym zapytaniu konta mówi, że ktoś inny skanował ten mint w
  ostatnich 10 min. Dziś bez znaczenia (jeden użytkownik, dane publiczne); przy otwarciu dla wielu kont to
  przeciek zainteresowania innych.
- **Poprawka:** zostawić świadomie i zapisać decyzję albo zwracać `cached` tylko, gdy to samo konto
  zapytało wcześniej.

### D5 (drobne): zły `GOATCASH_SOLANA_RPC_URL` daje 500 przy każdym zapytaniu

- **Gdzie:** `http_api/onchain.py:72–78` (`service_from_env()` poza `try`), `rpc.py:240–241`.
- **Scenariusz:** adres `http://...` rzuca `ValueError` przy każdym wywołaniu (nie jest zapamiętywany),
  wynik 500. Komunikat zawiera tylko nazwę zmiennej, bez adresu, więc bez wycieku.
- **Poprawka:** zamienić na 503 „nie skonfigurowany” i log błędu konfiguracji raz przy starcie.

### D6 (drobne): podwójne ustawianie `Retry-After`

- **Gdzie:** `http_api/onchain.py:96`. `response.headers[...]` na obiekcie, który przy wyjątku nie jest
  wysyłany; nagłówek i tak idzie przez `HTTPException(headers=...)`. Do usunięcia, bez wpływu na
  bezpieczeństwo.

## Co sprawdziłem testami

1. `uv run pytest --no-cov -q tests/api/test_api_onchain.py tests/api/test_api_admin.py
   tests/api/test_api_security.py tests/onchain/test_onchain_service.py tests/api/test_api_cache.py`
   -> **128 passed** (w tym macierz blokady `test_blocked_account_allow_list_is_explicit` i
   `test_every_operation_with_login_documents_403`, które obejmują `getOnchainToken` automatycznie).
2. `uv run pytest --no-cov -q tests/api/test_api_schemathesis.py tests/api/test_api_db.py`
   -> **41 passed, 18 deselected** (testy bazy wymagające PostgreSQL odznaczone lokalnie), 240 s.
3. Własne próby (skrypt próbny recenzenta poza repo; ich scenariusze są teraz testami w `test_onchain_service.py` i `test_api_onchain.py`):
   - skaner rzuca `BudgetExceededError` -> **500**, treść bez szczegółów, limit konta zużyty (3 -> 2) (W1);
   - skaner rzuca `RpcUnavailableError` -> **500** (W1);
   - skaner rzuca `json.JSONDecodeError` -> **422 „To nie jest mint tokena SPL.”** (W1);
   - 8 równoległych skanów różnych mintów jednym kontem przy limicie 2 -> **2 skany, 6 odmów** (limit
     odporny na współbieżność w jednej pętli);
   - anulowanie prowadzącego -> czekający z innego konta też dostaje `CancelledError`, `_inflight` pusty (D1);
   - 500 skanów z przesuwanym zegarem -> po wygaśnięciu TTL **324 wpisy w `_cache`, 500 w `_used`** (W3).
4. Przegląd kodu: `rpc.py` (repr, wyjątki aiohttp, `from None`, brak instrumentacji OTel aiohttp), `cache.py`
   (ścieżka poza cache odpowiedzi), `auth.py` (zależności), `errors.py` (500 bez szczegółów), schemat
   `onchain_risk.v1.schema.json` (`additionalProperties: false`, wymagane pola), `compose.yaml` (jeden proces
   uvicorn, restart przy wdrożeniu).

Rekomendacja: W1 poprawić przed scaleniem (mała zmiana, test atrapą); W2 i W3 poprawić przed udostępnieniem
skanera komukolwiek poza właścicielem albo zapisać jawnie jako odłożone w `docs/produkt/stan/11.md`; drobne
według uznania.
