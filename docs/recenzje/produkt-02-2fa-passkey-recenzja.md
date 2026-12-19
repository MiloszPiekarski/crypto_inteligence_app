# Recenzja niezależna: pełny E6, TOTP, passkeys, #230 i #140 (rozmowa 02)

Data: 17.12.2026. Recenzent: niezależny agent (bez kontekstu rozmowy autora), na zlecenie
asystenta rozmowy 02 („Tryb ścieżki produktu”, pkt 5: bezpieczeństwo, logowanie i uprawnienia).
Worktree `/home/user/wt-e6c`, gałąź `claude/E6-panel-2fa-passkey`, zmiana
`git diff b226bce HEAD` (commit `94db104`). Kodu autora nie zmieniałem; próby w katalogu
roboczym recenzenta poza repo (skrypty Node na bibliotekach z `apps/web/node_modules`,
tymczasowy klaster PostgreSQL 16, potem usunięty).

## Zakres

- `apps/web/lib/auth.ts`: `twoFactor` (TOTP, `allowPasswordless: true`, tabela `two_factor`),
  `@better-auth/passkey` 1.7.27 (rpID i origin z `BETTER_AUTH_URL`, w trybie atrapy OIDC
  `localhost`), `accountLinking.disableImplicitLinking: true` (#230);
- `apps/web/app/konto/drugi-skladnik-akcje.ts`, zmiana `zalogujEmailem` w `konto-akcje.ts`,
  `components/konto/DrugiSkladnik.tsx`, `components/konto/Sekcje.tsx`, `lib/konto.ts`,
  `app/konto/page.tsx`;
- `app/api/auth/[...all]/route.ts` i `test/trasy-auth.test.ts` (czy nowe trasy wtyczek są
  zamknięte);
- migracja `v0021_better_auth_2fa_passkey.py`;
- `infra/compose/staging/ensure-writer-role.sh` (sekcja `panel`, UPDATE na kolumnach) i
  `test_panel_role_db.py`;
- `infra/compose/staging/ensure-api-role.sh` (#140) i `test_api_role_script.py`;
- `apps/web/e2e/konto.spec.ts` (TOTP z niezależnym RFC 6238, passkey z wirtualnym
  uwierzytelniaczem CDP);
- kod biblioteki: `better-auth/dist/plugins/two-factor/**`, `better-auth/dist/oauth2/link-account.mjs`,
  `api/routes/account.mjs`, `db/internal-adapter.mjs`, `@better-auth/kysely-adapter`,
  `@better-auth/passkey/dist/index.mjs`.

Uruchomione: `pnpm -s test lib/auth.test.ts test/trasy-auth.test.ts` (26 passed).

| Próba                                                                                                                                                             | Wynik                                           |
| ----------------------------------------------------------------------------------------------------------------------------------------------------------------- | ----------------------------------------------- |
| `disableTwoFactor({ body: {} })` dla konta z hasłem (memoryAdapter, `allowPasswordless: true`)                                                                    | `INVALID_PASSWORD`; z `{ password }` przechodzi |
| PostgreSQL 16, rola z GRANT jak `ensure-writer-role.sh panel` na `account`, `UPDATE account SET "providerId"=…, "idToken"=…, "accessToken"=…`                     | `permission denied for table account`           |
| ta sama rola, `internalAdapter.updateAccount(id, { accessToken })` (to, co sprawdza `auth.panel-db.test.ts`)                                                      | OK                                              |
| ta sama rola, `internalAdapter.updateAccount(id, { providerId, accessToken, idToken })` (to, co Better Auth robi przy każdym logowaniu Google istniejącego konta) | `permission denied for table account`           |

## Ustalenia

### R1 (wysoka): zawężony UPDATE `account` psuje logowanie Google na staging

- Better Auth przy logowaniu Google konta, które już ma wiersz `account`
  (`oauth2/link-account.mjs`, gałąź `linkedAccount`, `updateAccountOnSignIn` domyślnie `true`),
  woła `updateAccount` z `freshTokens`, a te zawsze zawierają `providerId`. To samo robi
  `linkOAuthAccount` (łączenie z „Moje konto”, istniejący wiersz, linia 87) i
  `api/routes/account.mjs:204`.
- PostgreSQL wymaga prawa UPDATE do każdej kolumny w `SET`, także gdy wartość się nie zmienia.
  Lista panelu (`ensure-writer-role.sh`) nie ma `providerId`, więc **każde drugie i kolejne
  logowanie Google kończy się błędem bazy** (`permission denied`, potwierdzone na Postgresie
  przez adapter Kysely Better Auth). Pierwsze logowanie (INSERT) działa, więc e2e i
  `auth.panel-db.test.ts` (który woła `updateAccount` tylko z tokenami) tego nie wykrywają;
  e2e działa na `memoryAdapter`.
- Źródłem jest sugestia z recenzji wdrożenia logowania (R10: „zabrać UPDATE … `providerId`”),
  która nie sprawdziła kodu biblioteki.
- **Poprawka:** dodać `providerId` do listy UPDATE `account` (ryzyko małe: bez `accountId`
  i `userId` zmiana `providerId` nie przepnie konta na inną osobę) i rozszerzyć
  `lib/auth.panel-db.test.ts` o wywołanie w kształcie z `link-account.mjs`
  (`updateAccount(id, { providerId, idToken, accessToken, refreshToken, accessTokenExpiresAt,
  refreshTokenExpiresAt })`), a najlepiej o pełne logowanie atrapą OIDC dwa razy na koncie
  panelu. Alternatywa `account.updateAccountOnSignIn: false` usuwa tylko ścieżkę logowania,
  nie łączenia, więc jej nie polecam jako jedynej poprawki.

### R2 (średnia): wyłączenie TOTP zawsze zawodzi dla konta z hasłem

- `wylaczTotp` woła `disableTwoFactor({ body: {} })`, choć formularz w `Sekcje.tsx` wysyła
  pole `haslo`. Przy `allowPasswordless: true` biblioteka i tak wymaga hasła, gdy konto ma
  hasło (`shouldRequirePassword`), więc wynik to `INVALID_PASSWORD`, złapany jako `AWARIA`
  („błąd serwera; ponowna próba jest możliwa od razu”). Potwierdzone próbą.
- Skutek: użytkownik z hasłem nie może wyłączyć drugiego składnika (np. przed zmianą
  telefonu), a komunikat wprowadza w błąd. Bezpieczeństwo nie cierpi (zawodzi w stronę
  „zamknięte”), ale to błąd funkcji; e2e nie testuje wyłączenia.
- **Poprawka:** `body: { ...haslo(dane) }` i `blednyKod(e) ?? AWARIA` w `catch`, jak
  w `wlaczTotp`; test e2e: złe hasło → „Hasło jest niepoprawne”, dobre → wyłączone, logowanie
  bez kodu.

### R3 (średnia): przejęte świeże ciasteczko dodaje trwały passkey bez ponownego uwierzytelnienia

- Dodanie passkey wymaga tylko sesji młodszej niż 10 minut (`SWIEZA_SESJA_MIN`). Kto przejmie
  ciasteczko w tym oknie (złośliwe rozszerzenie, XSS, malware przy logowaniu), dodaje własny
  klucz i ma odtąd logowanie z pominięciem hasła **i** TOTP, odporne na zmianę hasła
  i wylogowanie wszystkich sesji.
- Passkey nie tworzy wiersza `account`, więc hak `nowySposob` (powiadomienie e-mailem
  o nowym sposobie logowania) nie wysyła wiadomości; włączenie i wyłączenie TOTP też nie.
  Właściciel zobaczy klucz tylko w „Moje konto”.
- Dla porównania: włączenie i wyłączenie TOTP na koncie z hasłem wymaga hasła (Better Auth),
  więc ta ścieżka jest silniejsza niż dodanie passkey.
- **Poprawka:** przy dodaniu passkey wymagać hasła (gdy konto je ma, `validatePassword`
  przez `auth.api.verifyPassword` albo własne sprawdzenie) albo kodu TOTP (gdy włączony);
  wysyłać e-mail o dodaniu passkey oraz o włączeniu i wyłączeniu TOTP (wzorzec
  `nowySposob`, `wyslijWTle`).

### R4 (niska): rotacja sesji przez TOTP odnawia „świeżość” bez końca

- `verifyTOTP` przy włączaniu i `disableTwoFactor` tworzą nową sesję przez
  `createSession(…, override)`, a `createdAt` nowej sesji to „teraz” (`internal-adapter.mjs`,
  `createdAt` po `...rest`). `swiezaSesja` i `sat` w JWT (świeżość usunięcia konta w API)
  liczą się od `session.createdAt`.
- Na koncie bez hasła (tylko Google) przejęte świeże ciasteczko może przełączać TOTP
  (włącz: kod zna napastnik, bo sam ustawił sekret; wyłącz: bez hasła) i tak utrzymywać okno
  świeżości dowolnie długo. Nie daje to nic ponad to, co napastnik mógł zrobić od razu, ale
  podważa założenie „świeże tylko przez 10 minut od logowania”.
- **Poprawka (opcjonalna):** liczyć świeżość od momentu uwierzytelnienia, nie od
  `session.createdAt` (np. zapisać czas logowania w polu dodatkowym sesji i przenosić go przy
  rotacji), albo przyjąć ryzyko jawnie w ADR-0004 „Zmiany”.

### R5 (niska): passkey z `userVerification: "preferred"` omija TOTP

- Logowanie passkey celowo nie pyta o TOTP (ADR i komentarz w `auth.ts`), co jest akceptowalne
  tylko wtedy, gdy sam passkey jest dwuskładnikowy (posiadanie + PIN/biometria). Domyślne
  `userVerification: "preferred"` przyjmuje klucz sprzętowy bez PIN-u, czyli jeden składnik
  (`requireUserVerification` jest `true` tylko przy `"required"`).
- **Poprawka:** `passkey({ …, authenticatorSelection: { userVerification: "required" } })`
  i w e2e wirtualny uwierzytelniacz z `isUserVerified: false` → odmowa.

### R6 (niska): #230 na poziomie bazy daje mniej, niż obiecuje komentarz

- Komentarz w `ensure-writer-role.sh` mówi, że „przejęty proces panelu nie przepnie konta
  logowania na innego użytkownika”. Panel ma jednak INSERT na całych tabelach `account`,
  `passkey` i `session` (oraz `BETTER_AUTH_SECRET`), więc przejęty proces doda wiersz
  `account` z cudzym `userId` albo sfałszuje sesję. Zawężenie UPDATE to obrona w głąb przed
  wąskim błędem (np. wstrzyknięciem w UPDATE), nie przed przejęciem procesu; tak opisała to
  już recenzja R10.
- **Poprawka:** doprecyzować komentarz (bez zmiany kodu).

### R7 (informacyjna): logowanie Google i passkey omija TOTP

- Better Auth stosuje drugi składnik tylko do `/sign-in/email|username|phone-number`.
  Zgodne z opisem w UI („Logowanie przez Google i kluczem passkey ma własne zabezpieczenia”).
  Akceptowalne przy R5; warto zapisać tę zasadę w ADR-0004 „Zmiany” (decyzja nie jest tam
  udokumentowana). Reset hasła i potwierdzenie adresu nie tworzą sesji
  (`autoSignIn: false`, `autoSignInAfterVerification: false`), więc nie omijają TOTP.
- Konto tylko z Google może włączyć TOTP (`allowPasswordless`), choć nic ono wtedy nie
  chroni; zacznie działać dopiero po ustawieniu hasła. Drobna niespójność UX.

### R8 (informacyjna): brute force kodu przy logowaniu

- Ochrona trzywarstwowa, sprawdzona w kodzie biblioteki: 5 prób na wyzwanie (ciasteczko
  `two_factor`, 10 minut, potem nowe logowanie hasłem), blokada konta po 10 kolejnych
  pomyłkach na 15 minut (`failedVerificationCount`, `lockedUntil`, także dla kodów
  zapasowych), limit panelu `logowanieIp` (30 na IP w 15 minut). Daje to ok. 960 prób na dobę
  na konto przy znanym haśle (ok. 0,3% szansy trafienia TOTP na dobę); kody zapasowe mają
  10 znaków alfanumerycznych, praktycznie nie do zgadnięcia. Wystarczające.
- Blokada konta jest per konto, więc znający hasło może blokować właścicielowi logowanie
  hasłem (nie Google ani passkey). Akceptowalne.
- `potwierdzTotp` (włączanie, sesja zalogowana) nie ma limitu; zgadywanie tam nic nie daje,
  bo sekret zna już osoba z sesją.

### R9 (informacyjna): wycieki sekretu i kodów

- Sekret i kody zapasowe są tylko w odpowiedzi akcji serwera (POST, bez cache) i w stanie
  komponentu; `console.error` loguje tylko kod błędu; `lib/konto.ts` mapuje passkeys do
  `id`, `nazwa`, `od` (bez klucza publicznego). W bazie sekret i kody są szyfrowane
  (`symmetricEncrypt`, `storeBackupCodes: "encrypted"`). Bez uwag.
- `sekretZUri` jest eksportowaną funkcją asynchroniczną w pliku `"use server"`, więc staje się
  publiczną akcją serwera. Nieszkodliwa (parsuje podany URL), ale lepiej przenieść ją do
  zwykłego modułu.
- `zapiszPasskey(odpowiedz, nazwa)`: `nazwa.slice` poza `try`, więc wywołanie akcji
  z nie-napisem daje 500 zamiast komunikatu. Drobne; sprawdzić `typeof nazwa === "string"`.

### R10 (informacyjna): tryb `localhost` i trasy HTTP

- `lokalny` powstaje tylko, gdy `atrapaOidc(env)` zwraca adres, a ta funkcja przyjmuje
  wyłącznie `http` na pętli zwrotnej i rzuca błąd przy obecności `GOOGLE_CLIENT_*` albo
  `AUTH_DATABASE_URL`. Poza testami tryb nie włączy się po cichu (panel bez bazy i Google
  byłby i tak niesprawny). W produkcji `rpID = app.goatcash.app`, `origin` jawny, więc
  `getExpectedOrigins` nie bierze originu z żądania.
- `route.ts` przepuszcza tylko `TRASY_HTTP` (`callback/google`, `jwks`); POST zawsze 404.
  Trasy `/two-factor/*` i `/passkey/*` są zamknięte. Limiter Better Auth (3/10 s na
  `/two-factor/*`) przez to nie działa, co kompensują limity z R8.
- `opcjeLogowaniaPasskey` (gość) zapisuje wiersz `verification` bez limitu, jak istniejące
  `zaloguj` (Google). Zalew wierszy możliwy, ryzyko jak dotąd przyjęte; można dodać
  `REGULY.logowanieIp`.
- `rpID` związany z `app.goatcash.app`: przeniesienie panelu na inną domenę unieważni klucze.

### R11 (informacyjna): migracja 0021 i #140

- Migracja dodaje kolumny i indeksy zgodne ze schematem wtyczek 1.7.27; `verified DEFAULT true`
  dla istniejących wierszy jest bezpieczne (tabela była pusta, panel nie miał do niej praw).
  Brak `UNIQUE("userId")` na `two_factor` pozwala w wyścigu dwóch równoległych włączeń
  zapisać dwa wiersze (Better Auth bierze `findOne`); rozważyć indeks unikalny.
- Kolumny UPDATE `two_factor` (`secret`, `backupCodes`, `verified`, `failedVerificationCount`,
  `lockedUntil`), `passkey` (`name`, `counter`) i `user` (`name`, `email`, `emailVerified`,
  `image`, `twoFactorEnabled`, `updatedAt`) pokrywają wszystkie zapisy biblioteki, które
  znalazłem (`enableTwoFactor`, `verifyTOTP`, `verifyBackupCode`, blokada przez
  `incrementOne`, licznik passkey, `updateUser` w OAuth, potwierdzeniu i zmianie adresu).
  Problem jest tylko w `account` (R1). Kaskada usunięcia użytkownika działa z prawami
  właściciela tabel, więc `goatcash_users` nie potrzebuje praw do `two_factor` i `passkey`.
- #140: `REVOKE TEMPORARY … FROM PUBLIC`, `CONNECT template1`, `lo_*` dotyczy wszystkich
  ról bez jawnego nadania. W `services/`, `infra/`, `scripts/` jedyna tabela tymczasowa to
  `writer_grants` w `ensure-writer-role.sh` (wykonywana jako `postgres`, superużytkownik);
  large objects nikt nie używa; pgBackRest i skrypty wdrożenia działają jako `postgres`;
  `postgres-exporter` (`pg_monitor`) nie tworzy tabel tymczasowych; brak zadań TimescaleDB
  wywoływanych przez konta procesów. Baza aplikacji to `postgres` (`compose.yaml`), więc
  `current_database()` w skrypcie trafia we właściwą bazę. Bez uwag; test sprawdza tylko
  `goatcash_api`, co wystarcza dla celu #140.

## Werdykt

**Zmiany wymagane przed scaleniem: R1 (wysoka) i R2 (średnia).** R1 wyłącza powrót
użytkowników przez Google na staging po wdrożeniu i nie zostanie wykryty przez obecne CI;
poprawka to jedna kolumna w GRANT i rozszerzenie testu konta panelu. R2 to błąd funkcji
wyłączenia TOTP. R3 (powiadomienie e-mailem i ponowne uwierzytelnienie przy dodaniu passkey)
zalecam w tym samym PR albo jako jawne ryzyko w ADR-0004 „Zmiany” z zgłoszeniem `tech-debt`;
R4–R6 i informacyjne według uznania autora. Pozostałe kontrole (zamknięte trasy HTTP, limity
i blokada kodu, brak wycieku sekretu, tryb `localhost` tylko w testach, #140) oceniam jako
poprawne.

## Poprawki po recenzji (rozmowa 02, 17.12.2026)

- **R1:** przyjęte. `providerId` w UPDATE `account` konta panelu; test
  `test_panel_updates_account_like_better_auth_sign_in` (zapis jak przy logowaniu Google).
- **R2:** przyjęte. `wylaczTotp` przekazuje hasło, zły wynik: „Hasło jest niepoprawne.”;
  e2e: wyłączenie złym i poprawnym hasłem.
- **R3:** częściowo. Wiadomość na adres konta przy włączeniu TOTP i dodaniu passkey (szablon
  „nowy sposób logowania”, e2e sprawdza obie). Hasło albo kod TOTP przy dodawaniu passkey:
  nie w tym PR; przyjęte ryzyko do decyzji właściciela (lista spraw w `docs/produkt/stan/02.md`),
  bo okno świeżej sesji to 10 minut, a właściciel adresu dostaje wiadomość.
- **R4:** odnotowane (konto bez hasła; okno 10 minut odnawia się tylko z dostępem do konta).
- **R5:** przyjęte. `authenticatorSelection.userVerification: "required"`.
- **R6:** przyjęte (komentarz: UPDATE kolumnowy to obrona w głąb, INSERT na całych tabelach).
- Informacyjne: `sekretZUri` nie jest już akcją serwera; `nazwa` passkey sprawdzana jako napis.
  Unikalny indeks `two_factor("userId")`: bez zmiany (Better Auth sam pilnuje jednego wiersza;
  unikalność zmieniłaby wynik `auth-schema-drift`). Zasada „Google i passkey bez TOTP”: zapis
  w `docs/produkt/stan/02.md` (decyzje), do przeniesienia do ADR-0004 przy domknięciu etapu.
