# Recenzja bezpieczeństwa: logowanie w panelu i wywołania API z tokenem (rozszerzenie 07.12.2026, G6p2/G12p2)

Niezależny recenzent (osobny agent, uruchomiony przez asystenta: obowiązkowa recenzja logowania
i JWT, CLAUDE.md „Tryb ścieżki pracy” pkt 10), 07.12.2026. Odpowiedź asystenta i poprawki:
sekcja „Rozstrzygnięcia” na końcu.

## Zakres i metoda

**Zakres:** `git diff 2ef0644 wip-F -- apps/web infra/compose/staging/caddy scripts/auth_token_check.py scripts/auth_schema_drift.py services/platform/src/goatcash/migrations/versions/v0009_jwks_alg.py`
(51 plików, +2809/−43). Backend kont (`http_api/auth.py`, `account.py`, `goatcash/users`)
tylko jako kontekst (osobna recenzja: `rozszerzenie-recenzja-kont.md`).

**Metoda:** lektura całego kodu logowania i akcji serwera; lektura źródeł zainstalowanych
bibliotek (`better-auth@1.7.27`: wtyczka `jwt`, `origin-check`, `create-context`,
`get-migration`, `sign-out`, wykrywanie IP w `@better-auth/core`; `next@16.4.6`:
sprawdzanie Origin w akcjach serwera); przy każdym zabezpieczeniu pytanie „jak to obejść?”;
eksperymenty poza repo: (1) walidacja adresu atrapy w `oidc.ts` na 21 adresach brzegowych,
(2) Better Auth z konfiguracją `jwt` jak w panelu (`GET /api/auth/token`, nagłówek
`set-auth-jwt` w `get-session`, atrybuty ciasteczka), (3) `skipOriginCheck` przy `TEST=1`,
(4) kontrola `auth-schema-drift` (prawdziwy test Vitest) na tymczasowym Postgresie 16
z tabelami auth z migracji 0001 i 0009, przed i po celowym dryfie.

**Czego recenzent nie sprawdził:** pełnego `next build` i Playwright (wnioski o trasach
`/api/auth/*` z kodu i eksperymentu na `auth.handler`, tym samym co w `route.ts`); binarki
Caddy (zachowanie `header_up` przy pustym placeholderze z dokumentacji, nie z testu).

## Ustalenia

| Nr  | Waga                          | Krótko                                                                                                                           |
| --- | ----------------------------- | -------------------------------------------------------------------------------------------------------------------------------- |
| F1  | średnie                       | JWT do API osiągalny z przeglądarki (`/api/auth/token`, nagłówek `set-auth-jwt`); test deklaruje odwrotnie                       |
| F2  | średnie (integralność bramki) | `auth-schema-drift` nie wykrywa dryfu typów, NOT NULL, UNIQUE ani kluczy obcych z kaskadą                                        |
| F3  | niskie                        | `TEST` (albo `NODE_ENV=test`) po cichu wyłącza sprawdzanie Origin i `callbackURL`; `Secure` ciasteczek zależy od schematu adresu |
| F4  | niskie                        | atrapa OIDC: brak testów negatywnych, brak blokady konfliktu z konfiguracją produkcyjną, brak testu CSP bez atrapy               |
| F5  | niskie                        | limiter Better Auth i `session.ipAddress` liczą adres krawędzi Cloudflare, nie klienta                                           |
| F6  | uwaga                         | historia czatu (`poprzedni.historia`) pochodzi od klienta                                                                        |
| F7  | uwaga                         | adres klienta: ochrona przed podmianą działa, ale `GOATCASH_REQUIRE_CLIENT_IP=1` jeszcze nigdzie nie jest ustawione              |
| F8  | uwaga                         | tokeny Google jawnym tekstem w tabeli `account` i dostępne przez `/api/auth/get-access-token`                                    |
| F9  | uwaga                         | `iss` i `trustedOrigins` z surowego `BETTER_AUTH_URL` (ukośnik na końcu rozjedzie `iss` z API)                                   |
| F10 | uwaga                         | luki w testach: atrapa API nie sprawdza `sat` przy usunięciu konta; `auth_token_check.py` może przeczytać stary plik             |

### F1 (średnie): JWT do API osiągalny z przeglądarki

`apps/web/lib/auth.ts` (wtyczka `jwt` bez `disableSettingJwtHeader`), `app/api/auth/[...all]/route.ts`
(przekazuje każdą ścieżkę do `auth().handler`), `e2e/logowanie.spec.ts`. Wtyczka `jwt`
wystawia `GET /api/auth/token` (z ciasteczkiem sesji) i dokłada nagłówek `set-auth-jwt`
w `GET /api/auth/get-session`. Eksperyment: `/api/auth/token` → 200 z tokenem
`{iat, sat, sub, exp, iss, aud: "goatcash-api"}`. Test e2e sprawdzał tylko, że żadne
ciasteczko nie ma w nazwie „jwt”, co nie dowodzi, że przeglądarka nie dostaje tokena.
Atak: XSS (trudny przy obecnej CSP) albo ktoś przy cudzym komputerze pobiera token Bearer na
15 min i używa go poza przeglądarką na `api.goatcash.app` (czat, generator, przy świeżej
sesji `DELETE /v1/me`); wylogowanie go nie unieważnia (API weryfikuje JWT bezstanowo).
Poprawka: `disableSettingJwtHeader: true`; lista dozwolonych tras w `route.ts` (panel
potrzebuje przez HTTP tylko `callback/google` i `jwks`; logowanie, wylogowanie, sesja
i token idą przez `auth.api` w procesie serwera). Test: po zalogowaniu `/api/auth/token` → 404
i brak `set-auth-jwt`.

### F2 (średnie, integralność bramki G6p2): `auth-schema-drift` nie wykrywa dryfu typów i ograniczeń

`getMigrations` w Better Auth 1.7.27 wpisuje do planu tylko brakujące tabele, kolumny
i indeksy; zły typ kolumny i kolumna nullable przy polu wymaganym idą tylko do
`logger.warn`, a UNIQUE i klucze obce nie są porównywane. Dowód: po
`ALTER TABLE session ALTER COLUMN "expiresAt" TYPE text`, `ALTER COLUMN token DROP NOT NULL`,
`DROP CONSTRAINT session_token_key` i `DROP CONSTRAINT "session_userId_fkey"` plan dalej jest
pusty (skrypt dałby PASS). Utrata kaskady `session/account → user` jest istotna, bo
usunięcie konta w API polega na kaskadzie. Obecny schemat jest zgodny: to luka kontroli, nie
realny dryf. Poprawka: porównać `information_schema.columns` (typ, `is_nullable`) z polami
z opcji Better Auth i sprawdzić `pg_constraint` (UNIQUE `user.email`, `session.token`; FK
`session."userId"`, `account."userId"` z `ON DELETE CASCADE`); „kontrola kontroli” z tymi
rodzajami dryfu.

### F3 (niskie): `TEST` wyłącza sprawdzanie Origin; `Secure` zależy od schematu adresu

Better Auth 1.7.27: `skipOriginCheck = advanced.disableOriginCheck ?? isTest()`, gdzie
`isTest()` to `NODE_ENV === "test" || TEST` (eksperyment: z `TEST=1` → `true`). Wtedy znika
ochrona CSRF `/api/auth/*` i walidacja `callbackURL` względem `trustedOrigins`. Atrybut
`Secure` wynika tylko z `https://` w `BETTER_AUTH_URL`. Poprawka: jawne
`advanced: { disableOriginCheck: false, disableCSRFCheck: false, useSecureCookies: … }`
i błąd konfiguracji, gdy poza atrapą adres nie jest `https:`.

### F4 (niskie): atrapa OIDC bez testów negatywnych i bez blokady konfliktu

Walidacja adresu jest poprawna (zwraca `url.origin`; odrzucone m.in. `http://127.0.0.1.evil.com`,
`http://localhost@evil.com`, `0.0.0.0`, `[::ffff:127.0.0.1]`, `127.0.0.2`, `https://…`;
przyjęte warianty zawsze dają origin na pętli zwrotnej), błędny adres rzuca wyjątek (w
`proxy.ts` przy załadowaniu modułu: awaria zamknięta), w produkcji lista `genericOAuth` jest
pusta. Luki: (a) brak testu odrzucania adresów; (b) zmienna z adresem pętli obok
`GOOGLE_CLIENT_*` i `AUTH_DATABASE_URL` po cichu przełącza panel na atrapę i sesje w pamięci;
(c) brak testu CSP bez atrapy; `localhost` zależy od `/etc/hosts`. Poprawka: błąd przy
konflikcie, test tabeli adresów, test CSP na serwerze bez logowania, tylko `127.0.0.1`
i `[::1]`.

### F5 (niskie): limiter Better Auth i `session.ipAddress` widzą krawędź Cloudflare

Better Auth bierze IP z `x-forwarded-for`, który Caddy (bez `trusted_proxies`) ustawia na
adres połączenia (krawędź Cloudflare): wspólny licznik wbudowanego limitera dla wszystkich
użytkowników jednej krawędzi i adres Cloudflare w `session.ipAddress`. Poprawka:
`advanced.ipAddress.ipAddressHeaders: ["x-goatcash-client-ip"]` (nagłówek zawsze nadpisywany
przez Caddy z `CF-Connecting-IP`).

### F6 (uwaga): historia czatu pochodzi od klienta

Przy `useActionState` poprzedni stan wysyła przeglądarka, więc `poprzedni.historia`
(w tym `adresy` w `href`) kontroluje klient; do API idzie tylko bieżące pytanie. Skutek tylko
w sesji tego użytkownika (React blokuje `javascript:`, CSP z nonce). Zalecenie: walidować
kształt historii, żeby nikt w przyszłości nie użył jej po stronie serwera (np. jako kontekstu
LLM: wektor wstrzykiwania poleceń).

### F7 (uwaga): adres klienta – założenia, których nie wymusza jeszcze konfiguracja

`header_up` w obu blokach Caddy zastępuje wartość od klienta (pilnuje tego
`scripts/tests/test_workflows.py`); panel przekazuje nagłówek tylko do API, API waliduje go
`ipaddress.ip_address`. `GOATCASH_REQUIRE_CLIENT_IP=1` nie jest dziś nigdzie ustawione;
zaufanie do `CF-Connecting-IP` opiera się na filtrze „443 tylko z zakresów Cloudflare”
(w produkcji rozważyć Authenticated Origin Pulls).

### F8 (uwaga): tokeny Google jawnym tekstem

`account.encryptOAuthTokens` domyślnie `false`; `/api/auth/get-access-token` oddaje tokeny
przeglądarce. Zakresy tylko `openid email profile`, tokeny krótkotrwałe. Zalecenie:
`encryptOAuthTokens: true` i lista tras z F1.

### F9 (uwaga): `iss` z surowego `BETTER_AUTH_URL`

`issuer: adres` brany dosłownie: `https://app.goatcash.app/` da `iss` z ukośnikiem i 401 we
wszystkich wywołaniach kont. Zalecenie: `new URL(...).origin`.

### F10 (uwaga): luki w testach

Atrapa API przy `DELETE /v1/me` nie sprawdza `sat` (e2e nie pokazuje obsługi 403
„sesja nieświeża”); `scripts/auth_token_check.py` czyta `e2e/.out/zgodnosc-jwt.json`, którego
nikt nie kasuje przed przebiegiem (ryzyko małe: Playwright idzie pierwszy). Plik z tokenem
testowym jest w `.gitignore` i nie jest artefaktem CI.

## Sprawdzone bez uwag (recenzent)

- Payload JWT: tylko `iat`, `sat`, `sub`, `exp`, `iss`, `aud=goatcash-api` (bez e-maila
  i nazwy, eksperyment); EdDSA/Ed25519; klucz prywatny w `jwks` szyfrowany sekretem; `sat` to
  `session.createdAt` (nie zmienia go `updateAge`).
- Ciasteczko sesji `HttpOnly; Secure; SameSite=Lax` przy https; cache sesji w ciasteczku
  wyłączony.
- CSRF: akcje serwera chronione sprawdzaniem Origin w Next 16 i `Lax`; `/api/auth/*` przez
  middleware Better Auth; stan OAuth i PKCE sprawdzane.
- Otwarte przekierowania: stałe `callbackURL` i `errorCallbackURL`; `redirect` tylko na adres
  od Better Auth albo stałe ścieżki.
- `usunKonto`: potwierdzenie sprawdzane na serwerze, świeżość w API (`sat` ≤ 24 h, jak
  `freshAge`), wylogowanie zawsze kasuje ciasteczko; `/delete-user` Better Auth wyłączone.
- Brak wycieku tokena w błędach i stanach akcji; atrapa API loguje tylko `token: Boolean`.
- Limity długości (pytanie 500, zdanie 400, pola 64, szkic 2000 znaków); `uruchomSzkic`
  woła wyłącznie `POST /v1/backtests` stałą ścieżką; `JSON.parse` bez zanieczyszczenia
  prototypu.
- `globalThis.__goatcashAuth`: konfiguracja z czasu uruchomienia, nie budowania (e2e na tym
  samym buildzie bez konfiguracji).
- CSP bez `unsafe-inline`/`unsafe-eval` w `script-src` w produkcji; `form-action` z atrapą
  tylko przy zmiennej testowej; `frame-ancestors 'none'`.
- Tryb produkcyjny: `genericOAuth({ config: [] })`, bez e-maila i hasła, tylko Google;
  bez konfiguracji każda trasa `/api/auth/*` → 404; telemetria Better Auth wyłączona.
- Migracja 0009 (nullable `alg`, `crv`) i pusty plan `getMigrations` dla 0001+0009.
- `auth_token_check.py`: prawdziwy `Verifier` API, podmieniony podpis i obcy wystawca
  odrzucane.
- Atrapy w e2e: kod jednorazowy, PKCE S256, `redirect_uri`; atrapa API sprawdza `alg`,
  podpis z JWKS panelu, `aud`, `iss`, `exp`, `sub`, obecność `sat`.

## Rozstrzygnięcia (asystent, 07.12.2026)

Wszystkie ustalenia przyjęte. Poprawki w tym samym PR (część frontendowa E12c):

| Nr  | Decyzja      | Co zmieniono                                                                                                                                                                                                         | Test (padał bez poprawki)                                                                                                                                     |
| --- | ------------ | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| F1  | naprawione   | `disableSettingJwtHeader: true`; `route.ts` przepuszcza do Better Auth tylko `GET /api/auth/callback/google` i `GET /api/auth/jwks`, reszta 404                                                                      | e2e: po zalogowaniu `/api/auth/token`, `get-session`, `get-access-token`, `list-sessions` → 404, brak `set-auth-jwt`; unit `apps/web/test/trasy-auth.test.ts` |
| F2  | naprawione   | `auth_schema_drift.py` porównuje typy i NOT NULL kolumn z polami z opcji Better Auth (`getAuthTables`) oraz UNIQUE i klucze obce z kaskadą w `pg_constraint`; kontrola kontroli z dryfem typu, NOT NULL, UNIQUE i FK | kontrola kontroli w skrypcie: 5 rodzajów dryfu (typ, NULL, UNIQUE, brak FK, FK bez kaskady), każdy osobno daje FAIL                                           |
| F3  | naprawione   | jawne `advanced` (`disableOriginCheck: false`, `disableCSRFCheck: false`, `useSecureCookies` poza atrapą); błąd, gdy poza atrapą adres nie jest `https:`                                                             | unit `lib/auth.test.ts`: `TEST=1` nie wyłącza sprawdzania Origin (mutacja: bez poprawki pada); `http://` poza atrapą → błąd                                   |
| F4  | naprawione   | błąd, gdy obok `GOATCASH_AUTH_TEST_OIDC` jest `GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET` albo `AUTH_DATABASE_URL`; tylko `127.0.0.1` i `[::1]`                                                                       | unit `lib/oidc.test.ts` (tabela adresów, konflikt); e2e CSP bez atrapy: `form-action 'self' https://accounts.google.com`                                      |
| F5  | naprawione   | `advanced.ipAddress.ipAddressHeaders: ["x-goatcash-client-ip"]`                                                                                                                                                      | unit: adres z nagłówka Caddy w opcjach                                                                                                                        |
| F6  | naprawione   | historia czatu z klienta walidowana (kształt, długości, adresy tylko `/aktywa/<id>`); nadal nie idzie do API ani do LLM                                                                                              | unit `lib/ai.test.ts`: spreparowana historia (adres `javascript:`, obcy adres, zły status) odrzucona                                                          |
| F7  | do wdrożenia | `GOATCASH_REQUIRE_CLIENT_IP=1` i konfiguracja kont na staging w PR wdrożenia (rozszerzenie, krok 8); Authenticated Origin Pulls w ścieżce produktu                                                                   | —                                                                                                                                                             |
| F8  | naprawione   | `account.encryptOAuthTokens: true`; `get-access-token` niedostępny (F1)                                                                                                                                              | e2e (F1)                                                                                                                                                      |
| F9  | naprawione   | `BETTER_AUTH_URL` sprowadzany do originu (`new URL(...).origin`) dla `baseURL`, `trustedOrigins` i `iss`                                                                                                             | unit: adres z ukośnikiem daje `iss` bez ukośnika                                                                                                              |
| F10 | naprawione   | atrapa API przy `DELETE /v1/me` odrzuca nieświeżą sesję (403 jak API) w scenariuszu `konto-niesweze`; cel `auth-e2e-test` kasuje `e2e/.out/zgodnosc-jwt.json` przed Playwright                                       | e2e: komunikat o świeżej sesji, konto zostaje                                                                                                                 |
