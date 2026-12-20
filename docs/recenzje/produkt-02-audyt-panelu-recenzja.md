# Recenzja niezależna: dziennik audytu panelu, potwierdzenie przy dodaniu passkey, ZAP baseline (rozmowa 02)

Data: 18.12.2026. Recenzent: niezależny agent (bez kontekstu rozmowy autora), na zlecenie
asystenta rozmowy 02 („Tryb ścieżki produktu”, pkt 5: bezpieczeństwo, logowanie, uprawnienia).
Worktree `/home/user/wt-e6f`, gałąź `claude/E6-audyt-panelu`, zmiana `git diff HEAD~1 HEAD`
(commit `c512a50`). Kodu autora nie zmieniałem; trzy mutacje (niżej) były tymczasowe
i zostały cofnięte (`git checkout -- <plik>`; `git status --short` pusty).

## Zakres

- panel (`apps/web`): `lib/audyt.ts` (wtyczka `audyt`, `wpisPunktu`, haki bazy, zapis),
  `lib/auth.ts` (wspólna pula, `databaseHooks`, `onPasswordReset`, kolejność wtyczek),
  `app/konto/drugi-skladnik-akcje.ts` (`potwierdzTozsamosc`, `opcjeNowegoPasskey`,
  `zapiszPasskey`, `wylaczTotp`), `components/konto/DrugiSkladnik.tsx`, `Sekcje.tsx`,
  `lib/poczta.ts` (`totp-wylaczony`), `lib/profil.ts` (opisy wpisów);
- baza: `infra/compose/staging/ensure-writer-role.sh` (konto `goatcash_panel`),
  `migrations/versions/v0001_schemat_poczatkowy.py:526-545` (`audit_log`, wyzwalacze tylko do
  dopisywania), `services/platform/tests/api/test_panel_role_db.py`;
- CI: `.github/workflows/external-scan.yml` (krok OWASP ZAP baseline);
- testy: `lib/audyt.test.ts`, `e2e/konto.spec.ts` (passkey z hasłem, passkey z kodem TOTP,
  mail o wyłączeniu TOTP), `lib/auth.panel-db.test.ts`;
- kod biblioteki (czytany, nie dokumentacja): Better Auth 1.7.27 (`api/dispatch.mjs`,
  `db/with-hooks.mjs`, `db/internal-adapter.mjs`, `@better-auth/core/dist/context/transaction.mjs`,
  `plugins/two-factor/index.mjs`, `verify-two-factor.mjs`, `totp/index.mjs`,
  `api/routes/callback.mjs`, `sign-out.mjs`, `password.mjs`, `utils/password.mjs`),
  `@better-auth/passkey` 1.7.27 (`dist/index.mjs`).

Uruchomione:

| Próba                                                                                | Wynik                                                                                                                                                     |
| ------------------------------------------------------------------------------------ | --------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `pnpm -s exec vitest run lib/audyt.test.ts`                                          | 44 passed                                                                                                                                                 |
| Mutacja `audyt.ts:155`: `if (!p.path) return null;` (wpis bez `udany`)               | **4 testy padają** (3 jednostkowe `wpisPunktu`, integracyjny „logowanie hasłem … błędy bez wpisu”); cofnięta                                              |
| Mutacja `auth.ts`: `audyt(dziennik)` przed `twoFactor`                               | **pada** „TOTP: … logowanie czeka na drugi składnik”; cofnięta                                                                                            |
| Mutacja `drugi-skladnik-akcje.ts:209`: bez `verifyPassword`, Playwright `-g passkey` | **pada** „passkey: dodanie kluczem wirtualnym …” (`konto.spec.ts:1010`, brak komunikatu „Hasło jest niepoprawne”); drugi test (TOTP) przechodzi; cofnięta |
| `uv run pytest -m db tests/api/test_panel_role_db.py`                                | **nie uruchomione**: brak działającego demona Dockera w sesji (błąd połączenia z gniazdem); ocena praw tylko z kodu skryptu i testu                       |
| Skrót obrazu ZAP: Docker Hub `zaproxy/zap-stable:2.17.1`                             | `sha256:d0fa70b1…437c`, zgodny z przypięciem w workflow                                                                                                   |

## Odpowiedzi na pytania zlecenia

1. **Wpis przy niepowodzeniu / brak wpisu przy powodzeniu; kolejność wtyczek.**
   - Hak `after` dostaje błąd endpointu jako `ctx.context.returned` (`dispatch.mjs:255-266`:
     `APIError` łapany do `response`, potem `runAfterHooks`), a `udany()` (`audyt.ts:115-125`)
     odrzuca każdy `APIError` poza 302 bez `?error=`. Powrót od Google: sukces to
     `setSessionCookie` + `throw c.redirect(callbackURL)` (`callback.mjs:172-182`),
     każdy błąd idzie przez `redirectOnError` z `error=`. Przekierowanie `form_post`
     i do dostawcy nie ustawia `newSession`, więc `wpis(undefined)` → null.
   - Logowanie hasłem konta z TOTP: hak `twoFactor` usuwa sesję i robi `setNewSession(null)`
     (`two-factor/index.mjs:338-340`); dopiero `/two-factor/verify-totp` bez sesji tworzy sesję
     (`verify-two-factor.mjs:33-41`) → wpis `logowanie/totp`. Kod zapasowy analogicznie.
     Potwierdzenie kodem w R3 (`verifyTOTP` z sesją, TOTP już `verified`) zwraca tylko JSON
     (`verify-two-factor.mjs:103-109`, `totp/index.mjs:171-191` pomija wymianę) → `nowa`
     puste, wpisu brak (`audyt.ts:172`), sesja bez zmian.
   - Hasło: `/change-password` (sesja z `sensitiveSessionMiddleware`), reset przez
     `onPasswordReset`, wołany po udanym `resetCredentialPassword` (`password.mjs:161-164`);
     TOTP wł. (`verify-totp` z sesją i wymianą sesji, `totp/index.mjs:171-181`), wył.
     (`/two-factor/disable`); passkey dodany (`/passkey/verify-registration`; błąd = `APIError`),
     usunięty (`/passkey/delete-passkey` z `requireResourceOwnership`), logowanie passkey
     (`setSessionCookie`). Wylogowanie i odłączenie: haki bazy wołane po rzeczywistym
     usunięciu wiersza (`with-hooks.mjs`, `deleteWithHooks`: `entityToDelete` musi istnieć).
   - Haki bazy idą przez `queueAfterTransactionHook` (`transaction.mjs:123-141`): w transakcji
     po zatwierdzeniu, poza nią od razu; wpis odpowiada więc zapisanemu stanowi, nie wynikowi
     endpointu (np. konto `credential` utworzone, a późniejszy krok endpointu padnie: wpis
     jest, bo wiersz też jest). Akceptowalne.
   - Kolejność: `getHooks` (`dispatch.mjs:158-191`) dokłada najpierw `options.hooks.after`,
     potem haki wtyczek w kolejności listy `plugins`; `audyt` stoi za `twoFactor`
     (`auth.ts:450`). Zagwarantowane kodem biblioteki i przetestowane (mutacja wyżej).
     Uwaga: `passkey` nie ma haków `after`, więc „za passkey” niczego nie zmienia.
   - Brak wpisu przy powodzeniu: nie znalazłem dla wymienionych zdarzeń. Poza listą (świadomie):
     rejestracja, logowanie Google konta z TOTP bez drugiego składnika (decyzja z ADR i
     `auth.ts`), `verify-totp` gdy `user.twoFactorEnabled` już `true`, a wiersz nie `verified`
     (stan niespójny, nieosiągalny ścieżką panelu).
2. **Dane osobowe i sekrety.** `actor`/`target` to identyfikator Better Auth, `details` tylko
   `sposob` (stała), `zakres` (stała z mapy), `dostawca` (`providerId` z konfiguracji, nie
   z danych użytkownika); e-mail z tokenu zmiany adresu nie trafia do wpisu (`audyt.ts:190-196`),
   nazwa klucza passkey ani kod nie są czytane. Log błędu: tylko akcja i `e.name`
   (`audyt.ts:93-95`, `:258`, `auth.ts:318`). Test integracyjny sprawdza brak adresu i IP.
   Bez uwag (informacyjne: `e.name` dla błędów `pg` to zwykle `"error"`, więc log nic nie mówi
   operatorowi; bezpieczny i użyteczny byłby `e.code` (SQLSTATE, np. `42501`)).
3. **Błąd zapisu a logowanie; pula.** Zapis jest w `try/catch` (`zapiszBezpiecznie`), więc
   błąd uprawnień albo połączenia nie psuje logowania (test „błąd zapisu dziennika …”); wpis
   idzie osobnym `pula.query`, poza transakcją Better Auth, więc nie zostawia jej w stanie
   `aborted`. Ryzyko pozostaje przy **zawieszeniu** zapytania: R3.
4. **Uprawnienia.** `audit_log=INSERT(actor|action|target|details)` (`ensure-writer-role.sh:195`);
   skrypt najpierw odbiera wszystko (`:255-259`), więc bez SELECT, UPDATE, DELETE, TRUNCATE
   i bez kolumny `at`; `RETURNING audit_id` wymaga SELECT (zakazane w teście); UPDATE/DELETE/
   TRUNCATE odrzucają dodatkowo wyzwalacze (`v0001:535-545`); `audit_id` to `IDENTITY`, więc
   nie trzeba praw do sekwencji. Test: `test_panel_appends_to_audit_log` (dokładnie 4 kolumny,
   bez `GRANTABLE`) i lista zakazanych instrukcji; prawo do całej tabeli wykryłby
   `test_grants_are_exactly_the_list`. Wstrzyknięcie SQL: brak (`$1…$4`, `audyt.ts:58-68`).
   Podrabianie cudzego `actor`: możliwe dla przejętego procesu panelu (R4); oceniam jako
   akceptowalne.
5. **R3 (passkey).** Rodzaj potwierdzenia wybiera serwer (`listUserAccounts` i
   `user.twoFactorEnabled` z sesji, `drugi-skladnik-akcje.ts:196-203`; formularz podaje tylko
   wartość); błąd odczytu kont = `AWARIA` (fail closed). `zapiszPasskey` wywołane wprost nie
   przejdzie bez wyzwania: `verify-registration` zużywa wiersz `verification` z podpisanego
   ciasteczka, wymaga `type: "registration"` i tego samego użytkownika
   (`passkey/dist/index.mjs:427-434`), a wyzwanie tworzy tylko
   `generatePasskeyRegistrationOptions`, wołane w panelu wyłącznie z `opcjeNowegoPasskey`
   po `potwierdzTozsamosc` (grep: jedno wywołanie, `:241`). Limit: `REGULY.hasloSesja`
   (10 prób / 15 min na sesję, liczona każda próba, `limity.ts:47`, `:66-91`) — ważne, bo
   `verifyTOTP` z sesją **nie** ma w Better Auth ani limitu prób, ani blokady konta
   (`totp/index.mjs:149-150`, `verify-two-factor.mjs:113-116`). `verifyTOTP` z sesją nie
   zmienia sesji i nie robi wpisu (pkt 1). Luki: R1 (obejście kodu TOTP) i R2 (okno 300 s).
6. **ZAP.** Obraz przypięty tagiem i skrótem (zgodny z Docker Hub); krok bez sekretów
   w `env`, przed krokiem Tailscale; kontener dostaje tylko katalog `zap` (bez `-e`, więc
   bez `ACTIONS_ID_TOKEN_REQUEST_*` mimo `id-token: write` zadania). Brak raportu = FAIL,
   kod wyjścia `zap-baseline` pominięty świadomie, decyduje liczba `riskcode == "3"`. Luki:
   fałszywy PASS przy stronie wyzwania/błędu i możliwe wysyłanie formularzy przez pająka (R5).
7. **Testy.** Wykrywają: wpis bez sprawdzenia powodzenia, złą kolejność wtyczek, R3 bez
   weryfikacji hasła (mutacje wyżej). Nie wykrywają: R1, regresji wpisów passkey i Google
   w prawdziwym Better Auth, zawieszenia zapisu (R6).

## Ustalenia

### R1 (średnia): na koncie bez hasła z TOTP potwierdzenie kodem da się obejść wyłączeniem TOTP

- `potwierdzTozsamosc` dla konta bez hasła i bez TOTP nie wymaga niczego
  (`drugi-skladnik-akcje.ts:203`), a `wylaczTotp` na koncie bez hasła wymaga tylko świeżej
  sesji: `disableTwoFactor({ body: haslo(dane) })` (`:154`), Better Auth z
  `allowPasswordless: true` nie pyta wtedy o hasło (`two-factor/index.mjs:268`,
  `shouldRequirePassword`), a panel nie pyta o kod.
- Przejęte świeże ciasteczko konta Google z TOTP: (1) „Wyłącz weryfikację dwuetapową”,
  (2) dodaj passkey bez kodu. Wynik ten sam, co przed R3: trwały klucz omijający TOTP.
  Dodatkowo `disableTwoFactor` wymienia sesję na nową z `createdAt = teraz`
  (`internal-adapter.mjs:296-305`), więc okno świeżości się odnawia (recenzja 2FA, R4).
  Ślad: dwa maile (`totp-wylaczony`, `nowy-sposob`) i dwa wpisy audytu.
- **Poprawka (tania):** przy wyłączaniu TOTP na koncie bez hasła wymagać kodu z aplikacji
  (ten sam `verifyTOTP` z sesją i limit `REGULY.hasloSesja` co w `potwierdzTozsamosc`; najlepiej
  wspólna funkcja „potwierdź hasłem albo kodem”), plus test e2e: konto Google z TOTP,
  wyłączenie bez kodu odrzucone.

### R2 (niska): wyzwanie rejestracji żyje 300 s po przerwanej ceremonii

- Wyzwanie (`verification` + podpisane ciasteczko) żyje `MAX_AGE_IN_SECONDS = 300`
  (`passkey/dist/index.mjs:869`, `:271-278`) i nie jest związane z potwierdzeniem, tylko
  z użytkownikiem. Gdy właściciel przerwie okno systemowe, ktoś przy tej samej przeglądarce
  (to samo ciasteczko) może w ciągu 5 minut wywołać akcję `zapiszPasskey` z odpowiedzią
  własnego klucza na to wyzwanie (wymaga ręcznego wywołania akcji serwera z narzędzi
  przeglądarki), bez hasła. Napastnik zdalny z samym ciasteczkiem sesji wyzwania nie ma.
- **Poprawka (tania, opcjonalna):** w `NowyPasskey` przy błędzie `startRegistration`
  wołać akcję, która usuwa ciasteczko wyzwania (`cookies().delete(<nazwa z
  ctx.authCookies>)`), albo w `opcjeNowegoPasskey` zapisać w pamięci procesu znacznik
  „potwierdzono” dla `sesja.sesja` z czasem ~60–120 s i sprawdzać go w `zapiszPasskey`.
  Wystarczy też jawne przyjęcie ryzyka w `docs/produkt/stan/02.md`.

### R3 (niska): zapis audytu bez limitu czasu w ścieżce logowania, wspólna pula 5 połączeń

- Wpis jest `await`-owany w haku `after` (`audyt.ts:260`) i w hakach bazy, czyli przed
  odpowiedzią na logowanie. Pula: `new Pool({ max: 5 })` (`auth.ts:273`) bez
  `connectionTimeoutMillis` i bez `statement_timeout`/`query_timeout`. Błędy szybkie (brak
  prawa, zerwane połączenie) są nieszkodliwe, ale zapytanie **czekające** (blokada
  `audit_log` przez migrację lub `ALTER`/`LOCK`, zawieszona sieć) wstrzymuje logowanie
  i trzyma połączenie; pięć takich i cała obsługa Better Auth panelu stoi.
- **Poprawka:** w `dziennikPg` zapytanie z limitem (`pula.query({ text: INSERT, values,
  query_timeout: 2000 })`) i `connectionTimeoutMillis` w puli; ewentualnie zapis bez
  `await` w ścieżce odpowiedzi (z tym samym `zapiszBezpiecznie`).

### R4 (niska): panel może dopisać wpis o dowolnym `actor` i `action`

- Prawo `INSERT` na 4 kolumny nie ogranicza wartości: przejęty proces panelu może dopisać
  np. wpis wyglądający jak akcja administratora z API („rola zmieniona” z cudzym `actor`).
  Wpisy panelu i API są w tabeli nierozróżnialne. `at` panel ustawić nie może, a usunąć
  ani zmienić wpisów też nie (wyzwalacze, brak praw).
- Ocena: akceptowalne. Przejęty panel i tak ma pełny zapis tabel Better Auth (sesje, konta),
  więc podrobienie dziennika nie daje mu nowych możliwości, najwyżej myli administratora.
- **Poprawka (opcjonalna, obrona w głąb):** wyzwalacz `BEFORE INSERT` na `audit_log`, który
  dla `current_user = 'goatcash_panel'` wymaga `action` z listy panelu (`AKCJE`) i
  `actor = target`; albo kolumna źródła z `DEFAULT current_user` (bez prawa INSERT do niej).

### R5 (niska): ZAP może dać PASS bez skanu i nie jest jawnie pasywny wobec formularzy

- Raport istnieje także wtedy, gdy Cloudflare zwróci stronę wyzwania albo błąd (0 alertów →
  „PASS”); `[ -s raport ]` tego nie odróżnia. Dla `api` krok wyżej sprawdza `/v1/health`
  curlem, dla `app.goatcash.app` nic.
- Pająk `zap-baseline` nie atakuje, ale przetwarza formularze; panel renderuje formularze
  akcji serwera (Next z progresywnym ulepszeniem, np. `FormularzKonta.tsx`: logowanie,
  rejestracja, nowe hasło). Wysłanie ich wartościami domyślnymi ZAP zmienia stan stagingu
  tylko w ograniczonym stopniu (zużyte limity prób per IP, próby z niepoprawnymi danymi);
  domyślnych ustawień pająka nie potwierdziłem w dokumentacji ZAP (sieć sesji nie dopuszcza
  `www.zaproxy.org`).
- **Poprawka:** `curl -fsS -o /dev/null -w '%{http_code}'` na `https://app.goatcash.app`
  przed skanem (200 albo FAIL) i sprawdzenie w raporcie, że `site[].@name` to skanowany host;
  pająk bez formularzy: `-z "-config spider.processform=false -config spider.postform=false"`.

### R6 (niska): luki w testach

- Test integracyjny z prawdziwym Better Auth nie obejmuje: rejestracji i usunięcia passkey,
  logowania passkey, powrotu Google (`/callback/:id`, sukces i `?error=`), połączenia Google
  (`google_polaczone`), potwierdzenia R3 kodem (`verifyTOTP` z sesją: brak wpisu, brak wymiany
  sesji). Te ścieżki sprawdzają tylko testy `wpisPunktu` na ręcznie zbudowanych kontekstach,
  więc zmiana nazwy ścieżki albo `newSession` w Better Auth przejdzie niezauważona.
  Playwright nie sprawdza wpisów audytu (np. w panelu administratora po scenariuszu).
- **Poprawka:** dopisać do `audyt.test.ts` przynajmniej `verifyTOTP` z sesją (brak wpisu)
  i `deletePasskey` na wierszu z adaptera; R1 testem e2e.

### Informacyjne

- Reset hasła na koncie bez hasła daje dwa wpisy (`haslo_ustawione` z haka konta
  i `haslo_zresetowane`), bo `resetCredentialPassword` tworzy konto `credential`
  (`utils/password.mjs:35-41`). Zgodne ze stanem, ewentualnie do opisania.
- Logowanie Google konta z TOTP odbywa się bez drugiego składnika (`signInPaths` tylko
  e-mail/username/telefon, `two-factor/index.mjs:22-26`); to istniejąca decyzja, wpis audytu
  ją ujawnia (`logowanie/google`).
- `test_panel_role_db.py` nie został uruchomiony w tej recenzji (brak demona Dockera).

## Werdykt

**Można scalić po poprawce R1 (średnia) albo po jawnym przyjęciu jej ryzyka.** R1 podważa
cel R3 dla kont bez hasła z TOTP i ma tanią poprawkę (kod przy wyłączaniu TOTP). R2–R6
niskie, według uznania autora; R3 i R5 zalecam w tym samym PR, bo to kilka linii. Pozostałe
kontrole: wpis tylko przy powodzeniu, kolejność wtyczek, brak danych osobowych w
`details`, prawa `INSERT` na cztery kolumny bez odczytu, wybór rodzaju potwierdzenia przez
serwer, limit prób, związanie zapisu passkey z wyzwaniem, przypięty obraz ZAP i brak
sekretów w kroku oceniam jako poprawne, a trzy mutacje zostały wykryte przez testy.

## Poprawki (autor, 18.12.2026)

- **R1 (średnia) — poprawione.** `wylaczTotp` woła `potwierdzTozsamosc` przed `disableTwoFactor`: konto z hasłem podaje hasło, konto bez hasła kod z aplikacji (ten sam limit `REGULY.hasloSesja`); formularz wyłączenia na koncie bez hasła ma pole „Kod z aplikacji (6 cyfr)”. Test e2e „passkey na koncie Google z TOTP”: bez kodu serwer odrzuca („Kod ma 6 cyfr.”, TOTP zostaje), z kodem TOTP wyłączony.
- **R2 (niska) — poprawione.** Akcja `anulujPasskey` usuwa ciasteczko wyzwania rejestracji (`*better-auth-passkey`, z `Secure` dla przedrostka `__Secure-`) po przerwanej ceremonii albo nieudanym zapisie; test e2e sprawdza brak ciasteczka po przerwaniu.
- **R3 (niska) — poprawione.** Pula panelu: `connectionTimeoutMillis` 5 s, `lock_timeout` 2 s, `statement_timeout` 10 s (dotyczy też Better Auth); test Vitest w `lib/auth.test.ts`.
- **R4 (niska) — przyjęte ryzyko (decyzja asystenta, zgoda ogólna właściciela 16.12.2026).** Przejęty panel ma już pełny zapis tabel Better Auth (konta, sesje, hasła), więc podrobiony wpis audytu nie zwiększa jego możliwości; wyzwalacz `BEFORE INSERT` ograniczający `action` dla `goatcash_panel` do zdarzeń panelu — do rozważenia w E15 (hartowanie).
- **R5 (niska) — poprawione.** Krok ZAP sprawdza przed skanem kod 200 i brak nagłówka `cf-mitigated` (strona wyzwania Cloudflare), a w raporcie obecność witryny skanowanego hosta (inaczej FAIL); pająk bez przetwarzania i wysyłania formularzy (`spider.processform=false`, `spider.postform=false`).
- **R6 (niska) — częściowo.** Mapowanie ścieżek i powodzenia pokrywają testy Vitest (z mutacjami wykrytymi przez recenzenta); integracja z Better Auth obejmuje hasło, TOTP, sesje, wylogowanie, hasło ustawione i usunięte, reset i zmianę adresu. Passkey i powrót Google w integracji oraz wpisy audytu w Playwright: nie dodane (atrapa panelu trzyma wpisy w pamięci procesu serwera; do E15-2).

Wyniki po poprawkach: Vitest 576, `scripts/tests` 592, Playwright `konto.spec.ts` + `logowanie.spec.ts` 32; testy z Postgresem w CI.
