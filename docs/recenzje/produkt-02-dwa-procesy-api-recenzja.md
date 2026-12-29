# Recenzja bezpieczeństwa: drugi proces api (E15 N3), gałąź `claude/E6-dwa-procesy-api`

Niezależny recenzent (osobny agent), 29.12.2026. Zakres: `git diff origin/main` w `gałąź `claude/E6-dwa-procesy-api``
(commit 2f93f8ae). Repozytorium nie było zmieniane.

## Werdykt

Brak K. **3 × D do poprawy przed scaleniem** (D1 łamie zielone CI i gwarancję zwolnienia miejsca),
reszta N. Budżet połączeń Postgresa przeliczony niezależnie: zgadza się.

## Uruchomione testy

- `GOATCASH_TEST_VALKEY_URL=redis://localhost:<port>/0 uv run pytest --no-cov -q -m db services/platform/tests/api/test_api_stream_ws_valkey.py`
  (Redis 7.0.15): **niestabilny, 4 z 8 przebiegów czerwone** (raz `test_limits_hold_across_two_processes_and_slots_return:96`
  `assert 1 == 0` dla klucza `total`, trzy razy `test_valkey_down_falls_back_to_per_process_share:206` `local.total == 1`).
- `uv run pytest --no-cov -q services/platform/tests/api/test_api_stream_ws.py` (zwykłe CI, bez Dockera):
  **1 z 6 przebiegów czerwony** (`test_api_stream_ws.py:121`, `assert 1 == 0`).
- `test_api_workers.py`, `test_read_pool.py` (bez `slow_connect`): zielone.
- Skrypty Lua ręcznie na Redis 7.0.15 (`TIME` + `ZADD` + `PEXPIRE` z liczbą Lua): działają; na Valkey 9.0.8 nie
  sprawdzałem sam (CI używa tego obrazu przez testcontainers).

## D (do poprawy przed scaleniem)

### D1. Zwolnienie miejsca w `finally` przez `asyncio.to_thread` można anulować: wyciek miejsca i niestabilne testy

`stream_ws.py:365` `finally: await asyncio.to_thread(slots.give, lease)` (wcześniej synchroniczne `slots.give(keys)`,
którego anulowanie nie mogło przerwać). Gdy zadanie obsługi jest anulowane (TestClient Starlette po `close`
zawsze robi `cs.cancel()`, `starlette/testclient.py:113`; uvicorn przy przekroczeniu `timeout_graceful_shutdown`,
`uvicorn/server.py:304`), `await` w `finally` od razu dostaje `CancelledError`; `wrap_future` anuluje
`concurrent.futures.Future`, a jeśli zadanie jeszcze czeka w kolejce puli, `give` **nie wykona się wcale**:

- dzierżawa lokalna (`member is None`): licznik `_Slots` w procesie zostaje zajęty na zawsze (do restartu);
- dzierżawa Valkey: miejsce wisi do `LEASE_S` (60 s).
  To samo dla `take` w `stream_ws.py:340` (anulowanie po wykonaniu `take` w wątku gubi dzierżawę).
  Dowód: niestabilne testy wyżej (te same asercje „miejsca wracają”), w tym istniejący test zwykłego CI.
  W produkcji dotyczy głównie zamykania procesu, ale testy dowodzą twierdzenia „miejsca wracają po rozłączeniu”
  tylko przy szczęśliwym przeplocie, a CI będzie losowo czerwone.
  Poprawka: dzierżawę lokalną zwalniać synchronicznie (bez wątku; to tylko blokada w pamięci), zwolnienie
  w Valkey osłonić: `await asyncio.shield(asyncio.to_thread(...))` (zadanie w puli nie zostanie anulowane)
  albo uruchomić bez czekania (`loop.run_in_executor` bez `await` + log błędu). Test: zwolnienie po anulowaniu
  zadania (np. 50 powtórzeń połącz/rozłącz, `local.total == 0` i `ZCARD total == 0`).

### D2. Utrata dzierżawy przy otwartym połączeniu jest ignorowana: limity przekraczalne po awarii Valkey > 60 s

`RENEW_SCRIPT` (`stream_ws.py:100-112`) liczy `kept`, ale `_SharedSlots.renew` (`:203-215`) wynik wyrzuca,
a błąd tylko loguje. Połączenie, którego dzierżawa wygasła (Valkey niedostępny albo wolny dłużej niż
`LEASE_S`, zatrzymana pętla zdarzeń, utrata danych Valkey), działa dalej do `MAX_LIFETIME_S` (3600 s) i nie
jest nigdzie liczone. Do tego dzierżawy lokalne z trybu zapasowego nie są widoczne w Valkey i odwrotnie.
Scenariusz: Valkey wisi 2 min → stare połączenia (≤ 200) tracą dzierżawy, nowe biorą limity lokalne
(≤ 200 łącznie po procesach, 2 na adres na proces) → po powrocie Valkey pusty, kolejne 200. Razem do ~600
połączeń i ~12 z jednego adresu przez godzinę, wbrew docstringowi (`stream_ws.py:30-32`: „suma po procesach
nie przekracza limitów”). Mieszanie też przy przerywanych przekroczeniach 0,5 s (część połączeń w Valkey,
część lokalnie): per adres 4 + 2×2.
Test `test_renew_keeps_lease_and_does_not_revive_expired_one` (`:152-168`) wręcz pokazuje stan, w którym
pierwszy „klient” nadal trwa, a drugi dostał to samo jedyne miejsce.
Poprawka: `renew` zwraca `kept`; gdy `kept < len(keys)` (dzierżawa utracona) albo gdy od ostatniego udanego
odnowienia minęło ≥ `LEASE_S`, zamknąć połączenie kodem 1013 (klient połączy się ponownie i przejdzie przez
`take`). Połączenia na dzierżawie lokalnej: ograniczyć ich życie (np. do `LEASE_S`) albo zamykać, gdy Valkey
wróci. Poprawić docstring. Test na to zamknięcie.

### D3. Wolny Valkey: każde połączenie WS blokuje wątki domyślnej puli asyncio (wzmocnienie DoS strumienia)

Na kliencie limitów (`app.py:239-246`: `socket_timeout=0.5`, `NO_RETRY`) przy zawieszonym (nie odrzucającym)
Valkey: połączenie = limit tempa 0,5 s (`stream_ws.py:337`, istniało) + `take` 0,5 s (nowe) + `give` 0,5 s
(nowe) + `renew` 0,5 s co 20 s na każde otwarte połączenie (nowe). Wszystko w domyślnym wykonawcy
`asyncio.to_thread`: `min(32, cpu+4)` wątków, na Oracle A1 2 OCPU ok. 6 na proces. Ta sama pula obsługuje
`_signature` i `cache.message` wszystkich strumieni (`stream_ws.py:383-405`). Limit tempa przy awarii
przepuszcza (`:269-273`), a limit na adres ogranicza tylko połączenia równoczesne, nie tempo, więc jeden
adres pętlą połącz/rozłącz (kilka na sekundę) zapycha pulę i zatrzymuje wszystkie strumienie w procesie.
HTTP nie cierpi (pula anyio). Warunek: wolny Valkey (lekcja #461), nie da się go wywołać z zewnątrz wprost.
Poprawka (tania): wyłącznik w `_SharedSlots`: po błędzie Valkey przez np. 5 s od razu limity lokalne bez
wywołań (także `renew`/`give` tylko dla dzierżaw Valkey); opcjonalnie osobny mały wykonawca dla wywołań Valkey.

## N (drobne, notatki)

- **N1. Wyciek miejsca przy przekroczeniu czasu po stronie klienta.** `take` wykonany w Valkey, ale odpowiedź
  po 0,5 s → wyjątek → dodatkowo dzierżawa lokalna (`stream_ws.py:194-200`); miejsce w Valkey wisi 60 s
  (nieodnawiane). Zmniejsza pojemność (nie zawyża limitów); akceptowalne, warto opisać.
- **N2. Odnowienie „ożywia” wygasłą, jeszcze nieusuniętą dzierżawę** (`ZADD XX` nie patrzy na wynik ≤ now,
  `:106`), a `ZREMRANGEBYSCORE` biegnie tylko w `take`. Może to dać dzierżawę obecną w kluczu adresu, a już
  usuniętą z `total` (niedoliczenie, nie przekroczenie ponad rzeczywiste połączenia). Nieszkodliwe; przy D2
  można w RENEW najpierw `ZREMRANGEBYSCORE` i odnawiać tylko żywe.
- **N3. Lua:** poprawne. `ZREMRANGEBYSCORE key -inf now` (dzierżawa = now uznana za wygasłą), sprawdzenie
  wszystkich kluczy przed zapisem (wszystko albo nic), `PEXPIRE 2×lease` na każdym `take`, w RENEW tylko gdy
  klucz istnieje (nie tworzy pustych kluczy). `TIME` z zapisem dozwolony (replikacja efektów, Redis ≥ 7 /
  Valkey zawsze). Liczby Lua jako argumenty (`now+lease` ok. 1,8e12, 13 cyfr) sprawdzone na Redis 7.0.15:
  `ZSCORE` i `PTTL` poprawne. Klucze z wielu slotów w jednym skrypcie nie zadziałają w Valkey Cluster
  (staging to jeden węzeł; ewentualnie `{ws}` w kluczu).
- **N4. Przestrzeń kluczy:** `ws:slots:` nie koliduje z innymi prefiksami w `services/platform/src`
  (`rl:`, `llm:`, `bt:`, `goatcash:asset:`, `ev:`, `system:`, `status:`, `quiet:`, `digest:`). Wstrzyknięcie
  klucza niemożliwe: `_ip` normalizuje przez `ipaddress.ip_address` (`stream_ws.py:243-254`), argumenty EVAL są
  binarne, limity w ARGV pochodzą z konfiguracji serwera. Nagłówek nadpisuje Caddy z `CF-Connecting-IP`,
  443 tylko z zakresów Cloudflare (`caddy/Caddyfile:18-23`), `GOATCASH_REQUIRE_CLIENT_IP=1`.
- **N5 (sprzed zmiany).** Limit na adres w strumieniu używa pełnego adresu IPv6 (`_keys`, `:276-281`), a limity
  zapytań `/64` (`ratelimit.ip_subject`): dla IPv6 realnie działa tylko limit `/48` (16). Bez związku z N3.
- **N6. Po restarcie Valkey** pierwsze wywołanie na każdym połączeniu z puli redis-py (bez ponowień) kończy się
  `ConnectionError` → jednorazowe przejście na limity lokalne (mieszanie z D2). Pomaga D3 (wyłącznik).
- **N7. Podział limitów w pamięci:** poprawny dla sumy (`app.py:406-412`, `onchain.py:97-105`; semafor
  `ScanService._sem` tworzony leniwie, więc zmiana `max_concurrent` przed pierwszym skanem działa,
  `onchain/_impl/service.py:128-129`). Skutki uboczne: przy 2 procesach backtest synchroniczny dostaje 503,
  gdy „jego” proces jest zajęty, choć drugi wolny; `remaining()` skanera pokazuje część procesu (10 zamiast
  20); single-flight i cache skanu są na proces, więc ten sam mint może kosztować 2 skany (kredyty), ale
  `daily_global` nadal ogranicza sumę.
- **N8. Inny stan w procesie (sprawdzony, bez zmiany gwarancji):** limity zapytań i budżet LLM w Valkey
  (`llm/_impl/guard.py`, przy braku Valkey fail-closed); kolejka backtestów w Valkey (`bt:*`); unieważnianie
  cache przez `XREAD` bez grupy (każdy proces dostaje każde zdarzenie, `http_api/cache.py:9`); prośby biurka
  deduplikuje baza (`UniqueViolation`); JWKS cache na proces (nieszkodliwe). „Jedno wyszukiwanie naraz” biurka
  (`brain/_impl/screen.py:276-283`) jest teraz na proces (2 łącznie), co zgadza się z limitem 6; docstring
  „Konto ma 4 połączenia” (`screen.py:277`) nieaktualny. `ask` (`screen.py:200-207`) nie ma blokady
  (sprzed zmiany; tylko administrator).
- **N9. Budżet Postgresa: zgadza się.** Policzyłem czytniki `GOATCASH_DATABASE_URL` w `http_api/*.py`: 10
  (`admin_dq.py:119` + 9 w `app.py:106-187`), więc 9 poza pulą; pula `PostgresReader` to leniwy semafor do 6;
  backtest-worker (`backtest_worker.py:37`) sekwencyjnie 1 + 1. 2 × (6 + 9) + 2 + 2 = 34 = `CONNECTION LIMIT`.
  `goatcash_users` w api: 2 na proces (`app.py:225`, `alerts.py:108`), 4 ≤ 10. `goatcash_desk`: odczyt +
  wyszukiwanie + prośba = 3 na proces, 6. Suma limitów kont 107 < 120 − 3. Pamięć: 120 backendów to
  pojedyncze setki MB w najgorszym razie na hoście 12 GB; `shm_size` 256 MB wystarcza.
  Słabości testów budżetu (nie przepuszczają obecnego przekroczenia, ale mogą przepuścić przyszłe):
  `ROLE_LIMITS` w `test_agent_assessment_db.py:662-672` jest przepisany ręcznie (ze skryptów sprawdzany tylko
  `worker` na żywo i `api` w `test_read_pool.py`); zmiana `CONNLIMIT` np. `desk` w skrypcie bez zmiany słownika
  przejdzie. Liczenie czytników w `test_read_pool.py:233-236` to dosłowny wzorzec
  `os.environ.get("GOATCASH_DATABASE_URL")` (czytnik przez inną zmienną albo `os.environ[...]` umknie);
  `admin_dq` otwiera połączenie na każde wywołanie, równolegle może ich być więcej niż 1 (tylko administrator,
  mieści się w zapasie 2). Rola `goatcash_monitor` (`ensure-roles.sh:26`) nie ma `CONNECTION LIMIT` i nie ma jej
  w sumie (eksporter trzyma ok. 1; zapas 10 to pokrywa). Zmiana `max_connections` odtworzy kontener postgres
  przy wdrożeniu (krótka przerwa bazy).
- **N10. Testy a twierdzenia:** testy Valkey podstawiają klienta ręcznie (`_process`, `:58-62`, zwykły
  `redis.Redis` z domyślnymi ponowieniami), więc **produkcyjne podpięcie** (`app.py:469-474`: `env_slots`,
  `app.state.ratelimit` z `NO_RETRY` i 0,5 s) nie jest sprawdzone żadnym testem; warto test z
  `GOATCASH_VALKEY_URL` w env, że `stream_slots._client is app.state.ratelimit`. Tryb zapasowy testowany tylko
  przy odmowie połączenia (port 1), nie przy zawieszonym Valkey (D3). Brak testu D2 (utrata dzierżawy przy
  otwartym połączeniu). Atomowość `take` (20 wątków, limit 5) i wygasanie dzierżawy martwego procesu: dowiedzione.
- **N11.** `api_workers()` przy złej wartości `WEB_CONCURRENCY` daje 1, a uvicorn (`config.py:357-358`,
  `int(...)`) się wywróci; bez wpływu na bezpieczeństwo (nie wystartuje).

## Odpowiedź autora (rozmowa 02, 29.12.2026)

| Ustalenie                                                                         | Stan               | Co zrobione                                                                                                                                                                                                                                                                                                                                                                                                                                                                |
| --------------------------------------------------------------------------------- | ------------------ | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| D1                                                                                | naprawione         | Miejsce w pamięci procesu zwalniane synchronicznie (`give_local`). Zwolnienie w Valkey w wątku pod `asyncio.shield` (`_give`). Zajęcie w zadaniu osłoniętym (`_take`): po anulowaniu miejsce, które wątek zdążył zająć, zostaje zwolnione po zakończeniu wątku. Testy: 50 cykli połącz/rozłącz bez Valkey i 30 cykli z Valkey, miejsca wracają do 0.                                                                                                                       |
| D2                                                                                | naprawione         | `renew` zwraca, czy dzierżawa nadal się liczy (`kept == len(keys)`). Połączenie, którego miejsce nie zostało potwierdzone przez `lease_s`, kończy się kodem 1013 (klient łączy się ponownie). Miejsce w pamięci procesu przy skonfigurowanym Valkey nie odnawia się, więc połączenia z czasu awarii trwają najwyżej `lease_s` i wracają na wspólny licznik. Testy: utrata dzierżawy przy otwartym połączeniu (1013) i połączenie na miejscu z awarii (1013 po dzierżawie). |
| D3                                                                                | naprawione         | Wyłącznik w `_SharedSlots`: po błędzie Valkey przez `BREAKER_S` (5 s) zajęcie od razu idzie na limity procesu, a odnowienie i zwolnienie nie wołają Valkey. Test z licznikiem wywołań i zegarem.                                                                                                                                                                                                                                                                           |
| N: podpięcie produkcyjne bez testu                                                | naprawione         | `test_env_app_uses_shared_valkey_slots`: aplikacja z env używa klienta limitów zapytań i `WEB_CONCURRENCY`.                                                                                                                                                                                                                                                                                                                                                                |
| N: `ROLE_LIMITS` przepisany ręcznie                                               | naprawione         | Warunek rozmowy 01: `test_role_limits_fit_compose_max_connections` liczy sumę z `ensure-*-role.sh` i `max_connections` z compose.                                                                                                                                                                                                                                                                                                                                          |
| N: limit na adres IPv6 bierze pełny adres                                         | bez zmian w tym PR | Sprzed zmiany; realnie działa limit sieci /48. Zapisane jako dług w stanie 02.                                                                                                                                                                                                                                                                                                                                                                                             |
| N: `screen.py:277` „4 połączenia”                                                 | bez zmian          | Moduł Mózgu AI (inna rozmowa); limit konta desk to teraz 6, opis w `ensure-writer-role.sh`.                                                                                                                                                                                                                                                                                                                                                                                |
| N: backtest 503 przy wolnym drugim procesie, `remaining()` onchain pokazuje część | przyjęte           | Cena dzielenia limitów w pamięci procesu; suma po procesach bez zmian.                                                                                                                                                                                                                                                                                                                                                                                                     |
