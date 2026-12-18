# Recenzja niezależna: pełny E6, konta, role, blokada, audyt i limit odczytu (rozmowa 02)

Data: 17.12.2026. Recenzent: niezależny agent (bez kontekstu rozmowy autora), na zlecenie
asystenta rozmowy 02 („Tryb ścieżki produktu”, pkt 5: bezpieczeństwo, logowanie i uprawnienia).
Worktree `/home/user/wt-e6b`, gałąź `claude/E6-konta-role-audyt`, baza `origin/main`. Kodu
autora nie zmieniałem; próby w osobnym katalogu roboczym recenzenta (poza repo).

## Zakres

- `services/platform/src/goatcash/http_api/auth.py` (`_not_blocked`, `require_role`, limit `read`),
  `admin.py`, `account.py`, `account_schemas.py`, `readlimit.py`, `app.py` (kolejność middleware);
- `services/platform/src/goatcash/users/_impl/store.py` (SQL, dynamiczny UPDATE przez
  `psycopg.sql`), `ratelimit.py`;
- migracja `v0020_konta_e6.py` (wyzwalacz `profiles_admin_role_guard`, `consents`);
- `infra/compose/staging/ensure-writer-role.sh` (sekcja `users`, regex kolumn),
  `infra/compose/staging/caddy/Caddyfile`, `compose.yaml` (port i sprawdzenie zdrowia api);
- `apps/web/lib/api.ts`, `lib/sesja.ts` (które wywołania panelu przekazują adres klienta);
- `scripts/api_k6_test.sh`, `scripts/api_zap_test.sh`, `scripts/api_test_server.py` (po recenzji przeniesiony do `services/platform/tests/api/serwer_testowy.py`), zmiany w `ci.yml`.

Uruchomione: `pytest tests/api/test_api_admin.py tests/api/test_api_readlimit.py
tests/api/test_api_messages.py` (35 passed, bez Dockera; testy z bazą nie były uruchamiane
lokalnie, są w CI). Własne próby przez `TestClient` na `InMemoryAccountStore`:

| Próba                                                                   | Wynik                                                                 |
| ----------------------------------------------------------------------- | --------------------------------------------------------------------- |
| `PATCH /v1/me` z `{"role": "admin"}` / `{"blocked_at": null}`           | 422 (`extra="forbid"`)                                                |
| `PUT /v1/admin/users/{bob}/role` `{"role": "admin"}` jako administrator | 422 (`AssignableRole`)                                                |
| ta sama operacja z `pro_tester` jako zwykły użytkownik                  | 403                                                                   |
| blokada konta administratora                                            | 409                                                                   |
| `display_name` z U+200B i U+202E                                        | 422 (`isprintable`)                                                   |
| zablokowane konto: wycofanie zgody `PUT /v1/me/consents/prywatnosc`     | 403 (zob. R2)                                                         |
| wpis audytu po blokadzie                                                | `actor`/`target` = wewnętrzne `user.id`, `details` puste, bez e-maila |

## Odpowiedzi na pytania zlecenia

- **Eskalacja do admina:** nie znalazłem drogi. API: `RoleInput.role` to `Literal["user",
  "pro_tester"]`, `ProfileInput` ma `extra="forbid"`, a kolumny UPDATE profilu pochodzą
  z zamkniętej listy `_PROFILE_COLUMNS`. Baza: `goatcash_users` ma UPDATE `role`, ale wyzwalacz
  `BEFORE UPDATE OF role` odrzuca każdą zmianę „jest admin / nie jest admin” wykonaną tym
  kontem; INSERT profilu tylko `(user_id, public_id)`, więc rola domyślna. Obejście wyzwalacza
  przez `SET ROLE` albo `session_replication_role` niemożliwe: skrypt ról wymaga braku
  członkostw i atrybutów (`pg_auth_members`, `rolsuper` …). Kompromitacja procesu api daje
  najwyżej `pro_tester` dla dowolnego konta (zaakceptowane).
- **IDOR przez publiczne id profilu:** `public_id` przyjmują wyłącznie endpointy `/v1/admin/*`
  (każdy za `require_role("admin")`, rola z bazy przy każdym zapytaniu); test
  `test_ordinary_user_gets_no_admin_resource` iteruje po wszystkich operacjach z tagiem `admin`
  w OpenAPI. Endpointy `/v1/me*` biorą tożsamość wyłącznie z tokena. Brak IDOR.
- **Obejście blokady:** jedyne miejsca weryfikacji tokena (`_verify`) są wołane tylko
  z `current_user` i `optional_user`, a obie przechodzą przez `_not_blocked`. Cache odpowiedzi
  obejmuje tylko publiczne endpointy rynkowe (`cache.CACHED`), więc zablokowane konto nie
  dostaje nic poza tym, co ma gość. Blokada nie wylogowuje z panelu (świadomie, opisane);
  funkcje samego Better Auth (hasło, Google, sesje) działają dalej, co jest akceptowalne.
- **Podrobiony `X-GoatCash-Client-IP`:** Caddy w obu blokach (`api.` i `app.`) robi
  `header_up X-GoatCash-Client-IP {CF-Connecting-IP}` (ustawienie, nie dopisanie), więc wartość
  klienta jest zawsze nadpisana; 443 przyjmuje tylko zakresy Cloudflare, a Cloudflare nadpisuje
  `CF-Connecting-IP`. Port 8000 api nie jest publikowany (`compose.yaml`). Podrobienie nie
  działa. Brak nagłówka = brak limitu dotyczy tylko ruchu wewnętrznego (sprawdzenie zdrowia,
  test dymny `deploy.sh`, panel) — zob. R5.
- **Wstrzyknięcie SQL:** wszystkie zapytania parametryzowane; dynamiczny UPDATE składa
  `sql.Identifier` z listy stałej i `sql.Placeholder`; brak interpolacji danych klienta.
  `ensure-writer-role.sh`: kolumny są stałymi skryptu, sprawdzane w `pg_attribute`, w GRANT
  przez `quote_ident`; poszerzenie regexu o wielkie litery nie otwiera wstrzyknięcia.
- **Dane osobowe:** e-mail tylko w `GET /v1/admin/users` (administrator, `Cache-Control:
  no-store`); audyt zapisuje identyfikatory, nazwy pól, rodzaj i wersję zgody, role — bez
  treści. `GET /v1/me` bez e-maila.
- **Uprawnienia bazy:** zgodne z potrzebą; uwagi w R6.
- **Best effort audytu:** akceptowalny dla profilu i zgód (zgody same są historią); dla akcji
  administratora nie — R3.
- **Czy limit odczytu zepsuje staging:** nie. `/v1/health` wyłączone (healthcheck kontenera,
  `deploy.sh`, `deploy-staging.yml`, `external-scan.yml`); panel przekazuje adres klienta tylko
  w wywołaniach konta (`naglowkiKonta`, backtest), a dane rynkowe pobiera bez nagłówka, więc bez
  limitu; 300/min na adres przy kilku GET-ach konta na stronę daje duży zapas. Valkey
  niedostępny: fail-open z `socket_connect_timeout=0.25` s.
- **DoS przez sprawdzanie blokady:** realny, ale ograniczony — R1.

## Ustalenia

### R1 (średnia): każde zalogowane zapytanie przechodzi przez jedno połączenie magazynu kont z blokadą

`_not_blocked` woła `PostgresAccountStore.is_blocked`, a `_run` trzyma `threading.Lock` przez
całe zapytanie na jedynym połączeniu (`connect_timeout=5`, `statement_timeout=5000`). Wcześniej
dotyczyło to tylko `/v1/me*`; teraz każdego endpointu z `CurrentUser`/`OptionalUser` (sygnały,
czat, generator, backtest z tokenem, admin). Zależności są synchroniczne, więc czekają w puli
wątków AnyIO (domyślnie 40), wspólnej z publicznymi endpointami. Przy zawieszonej bazie albo
zerwanym połączeniu każde zapytanie z tokenem trzyma wątek do 5 s; kilkadziesiąt równoległych
zapytań z tokenem (jedno darmowe konto, limity per IP liczą się dopiero po nich albo wcale dla
POST bez limitu) wyczerpuje pulę i spowalnia także gości. Przy zdrowej bazie to tylko
szeregowanie (krótkie zapytanie po kluczu głównym), więc waga średnia, nie wysoka.

Propozycja (jedna z dwóch, najlepiej obie):

1. krótki cache stanu blokady w procesie (np. `dict` z TTL 5–10 s per `user_id`; blokada działa
   „prawie od razu”, opis w docstringu do poprawienia), albo odczyt blokady razem z innym
   zapytaniem konta;
2. limit czasu na blokadę magazynu: `if not self._lock.acquire(timeout=1): raise
   psycopg.OperationalError(...)` (handler zamienia na 503), żeby czekające wątki nie piętrzyły
   się za jednym zawieszonym zapytaniem. Test: atrapa `is_blocked` z `sleep` i równoległe
   zapytania z tokenem nie blokują `GET /v1/assets`.

### R2 (średnia, zgodność z RODO): zablokowane konto nie może wycofać zgody ani usunąć konta

`_not_blocked` daje 403 na wszystkich `/v1/me*`, także `DELETE /v1/me` (test
`test_block_cuts_api_immediately_and_unblock_restores` to utrwala) i `PUT /v1/me/consents/*`
(moja próba: 403). Art. 7 ust. 3 RODO: wycofanie zgody ma być równie łatwe jak jej udzielenie;
art. 17: prawo do usunięcia. Karta E6 pkt 6 wymienia zgody i usunięcie konta (RODO).

Propozycja: osobna zależność `current_user_even_blocked` (weryfikacja tokena bez
`_not_blocked`) dla `GET /v1/me` (z polem `blocked`, żeby panel mógł pokazać powód),
`GET/PUT /v1/me/consents` przy `granted=false` i `DELETE /v1/me`; test w macierzy blokady.
Jeżeli autor uznaje, że usunięcie przez zablokowane konto ma iść przez właściciela (bo usunięcie
i ponowna rejestracja tym samym e-mailem zdejmuje blokadę), to zapisać to jawnie jako decyzję
w dokumentacji i runbooku, a wycofanie zgody i tak odblokować.

### R3 (średnia): akcje administratora mogą przejść bez śladu w audycie

`admin.set_role` / `set_blocked` wołają `audit(...)`, który połyka każdy wyjątek (log ERROR).
Zmiana uprawnień bez wpisu w `audit_log` to dokładnie zdarzenie, które audyt ma wykrywać (karta
E6 pkt 7: „zmiany uprawnień”). Zmiana i wpis idą tym samym połączeniem, więc da się je zrobić
w jednej transakcji.

Propozycja: w `PostgresAccountStore.set_role` i `set_blocked` przyjąć `actor` i wykonać
`INSERT INTO audit_log` w tym samym `work(conn)` (błąd audytu cofa zmianę, 503); best effort
zostawić dla profilu i zgód. Test: atrapa magazynu z błędem audytu — `PUT …/role` zwraca 5xx
i rola się nie zmienia (obecny `test_audit_failure_does_not_undo_operation` dla admina odwrócić).

### R4 (niska): ochrona konta administratora przed blokadą tylko w API i z wyścigiem

`_target` sprawdza `role == "admin"` w jednej transakcji, `set_blocked` / `set_role` wykonuje
UPDATE w kolejnej. Wyzwalacz z 0020 pilnuje tylko kolumny `role`, nie `blocked_at`, więc baza
pozwala kontu `goatcash_users` zablokować administratora (np. przy kompromitacji procesu api
albo gdy właściciel nada rolę admin między sprawdzeniem a zapisem). Skutek ograniczony
(odblokowanie robi właściciel w bazie), ale łatwy do domknięcia.

Propozycja: `WHERE public_id = %(p)s AND role <> 'admin'` w `_SET_ROLE` i `_SET_BLOCKED`
(zero wierszy → 409 po ponownym odczycie) oraz w wyzwalaczu (albo drugim `BEFORE UPDATE OF
blocked_at`) odrzucenie zmiany `blocked_at` wiersza z `role = 'admin'` kontem `goatcash_users`;
test migracji obok istniejącego.

### R5 (niska): limit odczytu nie obejmuje danych rynkowych pobieranych przez panel

Panel woła publiczne GET-y API bez `X-GoatCash-Client-IP`, więc są poza limitem odczytu,
a `app.goatcash.app` nie ma limitu na wejściu. Każde wczytanie strony panelu to kilkanaście
nielimitowanych zapytań do api (wzmocnienie), ograniczone tylko cache rynkowym. To świadomy
kompromis („odczyt nie może zepsuć strony panelu”) i nie psuje stagingu, ale docstring
`auth.py` („limit odczytu per IP na każdym `GET /v1/*`”) jest szerszy niż zachowanie.

Propozycja: poprawić opis w `auth.py` (limit dotyczy zapytań z adresem klienta: bezpośrednio
na `api.` i wywołania konta z panelu) i dopisać do inwentaryzacji ścieżki produktu limit na
wejściu panelu (reguła Cloudflare albo `rate_limit` w Caddy) — bez zmiany kodu w tym PR.

### R6 (niska): drobne uwagi do uprawnień bazy i treści audytu

1. `goatcash_users` dostało `SELECT(email)` na `"user"` i `SELECT` na całym `audit_log` (także
   wpisy innych komponentów, np. przyszłe akcje bota). Uzasadnione panelem administratora;
   minimalizację można później zawęzić widokiem albo funkcją `SECURITY DEFINER` zwracającą
   tylko stronę listy. Do zapisania jako świadomy kompromis (komentarz w skrypcie jest).
2. `INSERT(actor|action|target|details)` na `audit_log` pozwala procesowi api dopisać wpis
   z dowolnym `actor` (fałszywy ślad przy kompromitacji). Nieuniknione przy zapisie z aplikacji;
   informacyjnie.
3. Wpis `konto_usuwane` powstaje **przed** usunięciem, także gdy usunięcie skończy się 409
   (dane bota) albo błędem — dziennik twierdzi, że konto usuwano, choć zostało. Propozycja:
   wpis po udanym `delete_account` (identyfikator to tekst bez klucza obcego, przeżyje
   usunięcie) albo `details: {"wynik": ...}`.

### R7 (informacyjna)

1. Audyt pokazuje `actor`/`target` jako wewnętrzne `user.id` (Better Auth, `sub` z JWT),
   a lista kont i ścieżki administratora używają `public_id`; administrator nie skojarzy wpisu
   z kontem w panelu. Do rozważenia: `public_id` w `target` (przy usuniętym koncie i tak
   zostaje tylko losowy identyfikator).
2. Karta E6 pkt 7 wymaga audytu logowania, zmiany hasła i 2FA; ta zmiana ich nie zapisuje
   (to strona Better Auth w panelu), a docstring `GET /v1/admin/audit` wymienia „logowanie”.
   Upewnić się, że brak jest jawnie odnotowany w `docs/produkt/stan/02.md` i bramce G6, a nie
   tylko w opisie endpointu.
3. ZAP skanuje bez tokena i z tokenem zwykłego użytkownika; endpointy administratora są więc
   skanowane tylko na odpowiedź 403. Trzeci przebieg z tokenem `admin` (plik tokenów już go ma)
   pokryłby ich walidację.
4. Gdy `app.state.accounts` jest `None`, `_not_blocked` przepuszcza (blokady nie da się
   sprawdzić). Na stagingu magazyn jest zawsze skonfigurowany, a endpointy konta i tak dają 503;
   do odnotowania w docstringu.

## Werdykt

**Akceptacja z poprawkami.** Nie znalazłem eskalacji uprawnień, IDOR, wstrzyknięcia SQL,
podrobienia adresu klienta ani wycieku danych osobowych; obrona w głąb (wyzwalacz roli,
zawężone kolumny UPDATE, brak członkostw roli) jest poprawna. Przed scaleniem zalecam R1 (co
najmniej limit czasu na blokadę magazynu), R2 (wycofanie zgody i decyzja co do usunięcia konta
przez zablokowanego użytkownika) i R3 (audyt akcji administratora w tej samej transakcji).
R4–R6 mogą wejść w tym PR albo jako zgłoszenia `tech-debt`; R7 informacyjnie.

## Poprawki po recenzji (rozmowa 02, 17.12.2026)

- **R1:** przyjęte. `PostgresAccountStore._run` czeka na połączenie najwyżej 2 s
  (`LOCK_TIMEOUT_S`), potem `OperationalError` = 503; zawieszona baza nie wyczerpuje puli wątków.
- **R2:** przyjęte. Zablokowane konto ma podgląd konta (`GET /v1/me` z polem `blocked`),
  odczyt zgód, wycofanie zgody i usunięcie konta (`current_user_even_blocked`,
  `limited(..., allow_blocked=True)`); udzielenie zgody i reszta API: 403. Testy:
  `test_block_cuts_api_immediately_and_unblock_restores`, `test_blocked_account_can_delete_itself`,
  `test_every_account_write_has_the_write_limit`.
- **R3:** przyjęte. Wpis audytu zmiany roli i blokady w tej samej transakcji co zmiana
  (`set_role`, `set_blocked` z `actor`).
- **R4:** przyjęte. `AND role <> 'admin'` w SQL (z `FOR UPDATE` celu), wyzwalacz 0020 pilnuje
  też `blocked_at` administratora; test migracji.
- **R5:** przyjęte (opis w `auth.py`); limit na wejściu panelu: E15 (rozmowa 09).
- **R6:** wpis usunięcia konta (`konto_usuniete`) tylko po udanym usunięciu. Odczyt e-maili
  i całego `audit_log` kontem `goatcash_users` oraz dowolny `actor` przy przejętym procesie api:
  bez zmian, decyzja asystenta (zgoda ogólna właściciela 16.12.2026): panel administratora
  działa w tym procesie, a przejęty proces api ma i tak hasła obu kont (recenzja R11 z G6p2).
- **R7:** odnotowane: audyt logowania, hasła, 2FA i passkeys z panelu robi drugi PR rozmowy
  (C); `public_id` w audycie: do rozważenia przy panelu; ZAP z tokenem administratora: dodany
  w C razem z ekranem; fail-open bez magazynu kont dotyczy tylko testów (proces api zawsze ma
  magazyn, gdy ma logowanie).
