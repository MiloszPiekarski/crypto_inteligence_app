# ADR-0004: Uwierzytelnianie i autoryzacja

- **Status:** zatwierdzona 2026-11-22 (scalenie PR #24, commit `2e4cb62`); zmiana 2026-11-22: sprawdzenie `auth-schema-drift` w E6/G6 zamiast G2 (punkt 5)
- **Data:** 2026-11-22
- **Etap:** E2
- **Źródło:** ADR-0001 (Better Auth + JWT przez JWKS), roadmapa E6 (zakres prac 3–4),
  decyzja właściciela z 22.11.2026 o tabelach Better Auth w migracji Alembic

## Kontekst

Konta użytkowników obsługuje Better Auth w `apps/web` (e-mail + hasło, Google OAuth, TOTP,
passkeys), a API w Pythonie musi ufać tożsamości bez współdzielenia sesji ani sekretu. Schemat
bazy ma jedno źródło (Alembic, ADR-0002), ale Better Auth zakłada własny schemat, który może
się zmienić przy aktualizacji biblioteki. Rozjazd ma zostać wykryty automatycznie, zanim
trafi na produkcję.

## Decyzja

1. **Better Auth w `apps/web`** z wbudowanym adapterem Kysely (Postgres), w wersji przypiętej
   dokładnie w `package.json` (bez `^`). Wtyczki: `twoFactor` (TOTP), `passkey`, `jwt`,
   OAuth Google. Sesje w bazie, ciasteczko `HttpOnly`, `Secure`, `SameSite=Lax`.
2. **JWT dla API:** wtyczka `jwt` wydaje token EdDSA (Ed25519), ważny 15 min, z `iss`, `aud`
   (`goatcash-api`), `sub` (UUIDv7 użytkownika) i `role`. FastAPI weryfikuje podpis przez JWKS
   z cache (odświeżanie co 10 min i przy nieznanym `kid`), wymaga `alg = EdDSA` (lista
   dozwolonych, bez `none` i HS*), sprawdza `exp`, `nbf`, `iss`, `aud`.
3. **Autoryzacja w API:** role `user`, `pro_tester`, `admin` z naszej tabeli `roles` (claim
   `role` jest tylko podpowiedzią dla UI; decyzje o uprawnieniach API podejmuje na podstawie
   bazy dla operacji wrażliwych); własność zasobu sprawdza zależność `require_owner` w każdym
   zapytaniu (G6: 0 IDOR).
4. **Tabele Better Auth tworzy migracja Alembic**, nie CLI Better Auth: `user`, `session`,
   `account`, `verification` (roadmapa) oraz tabele wtyczek `two_factor`, `passkey`, `jwks`
   (jawne rozszerzenie, ADR-0002). `better-auth migrate` nie jest uruchamiany w żadnym
   środowisku. Klucze prywatne JWKS w bazie są szyfrowane (opcja wtyczki), a klucz
   szyfrujący jest sekretem aplikacji w SOPS.
5. **Wykrywanie rozjazdu schematu (sprawdzenie `auth-schema-drift`, od E6 w G6 i `ci-ok`):**
   - CI stawia czysty Postgres w kontenerze i wykonuje `alembic upgrade head`;
   - skrypt w `apps/web` wywołuje `getMigrations(auth.options)` z Better Auth (ta sama
     konfiguracja i ta sama przypięta wersja co aplikacja) na tej bazie;
   - **każdy** niepusty wynik (`toBeCreated`, `toBeAdded`, `toBeAddedIndexes`,
     `unsafeChanges`, `schemaProblems`) kończy sprawdzenie błędem i wypisuje brakujące tabele,
     kolumny i indeksy;
   - kolumny dodane przez nas ponad wymagania Better Auth nie są błędem.
     Skutek: PR Dependabota podbijający Better Auth, który wymaga zmian w schemacie, ma czerwone
     CI, dopóki nie powstanie migracja Alembic dopasowująca schemat. Sprawdzenie powstaje
     w E6 razem z konfiguracją Better Auth; do tego czasu nic nie używa tabel Better Auth,
     więc rozjazd nie może wystąpić.
     Ograniczenie: sprawdzenie widzi tylko to, co Better Auth zgłasza w `getMigrations`; zmianę
     znaczenia istniejącej kolumny wyłapią testy E2E logowania w E6/E12.
6. **Hasła i ochrona kont:** skrót hasła z Better Auth (scrypt), limit prób logowania
   (Valkey, E6), wylogowanie ze wszystkich sesji, 2FA wymagane dla roli `admin`.

## Zmiany

- **07.12.2026 (rozszerzenie ścieżki pracy, ADR-0008 „Zmiany”):** w ścieżce pracy Better
  Auth działa **tylko z Google OAuth** (wtyczka `jwt`, bez `twoFactor`, `passkey`
  i logowania e-mailem i hasłem: bez Resend nie ma wysyłki maili). E-mail i hasło, TOTP,
  passkeys, role `pro_tester` i `admin` (z wymaganym 2FA) oraz panel administratora
  zostają w produkcie. Decyzje o JWT i JWKS (pkt 2), tabelach z migracji Alembic (pkt 4)
  i `auth-schema-drift` (pkt 5) bez zmian; tabele `two_factor` i `passkey` z migracji 0001
  zostają (nieużywane do produktu). Bramka pracy: G6p2 (`testy.md`, sekcja 3a).
- **07.12.2026 (część B, po recenzji `docs/recenzje/rozszerzenie-recenzja-kont.md`; decyzja
  asystenta, zgoda ogólna właściciela 07.12.2026, do zmiany przez właściciela):**
  1. JWT: `sat` (czas utworzenia sesji) tylko w sekundach, w granicach
     `[2026-01-01, min(teraz, iat) + 30 s]`, inaczej brak świeżości sesji (403 przy usuwaniu
     konta); `exp - iat` ≤ 15 min + 30 s. Uzasadnienie: token z `sat` w ms albo
     z przyszłości omijał wymóg świeżej sesji.
  2. Usunięcie konta **nie kasuje liczników limitów** w Valkey: są pseudonimami (skrót
     identyfikatora, IP), wygasają z oknem (najdłużej dobę), a ich skasowanie pozwalało
     odnawiać limit czatu pętlą „limit → usuń konto → nowe konto”. Kryterium G6p2 „usunięcie
     konta usuwa 100% danych” dotyczy danych w Postgresie.
  3. Konto z historią bota (tabele `bot.*` bez kaskady) → 409 z opisem, dane bez zmian;
     o retencji historii zleceń przy usunięciu konta decydujemy w E14 (produkt).
  4. Limit IP dla IPv6 liczony na /64 i dodatkowo na /48 (4 razy wyższy), bo przydziały
     operatorów to /56 albo /48; ostateczną ochroną kosztu LLM jest dzienny budżet (ADR-0009).
  5. Na staging `GOATCASH_REQUIRE_CLIENT_IP=1`: bez nagłówka `X-GoatCash-Client-IP` (Caddy
     z `CF-Connecting-IP`, przekazany przez `web`) API odpowiada 503, żeby limit IP nie liczył
     jednego adresu Cloudflare albo kontenera dla wszystkich.
  6. Zapisy konta mają własny limit `account` (300/h na użytkownika, 600/h na IP, 2400/h na
     /48); czat 20 i generator 10 zapytań **dziennie** na użytkownika (ADR-0009 pkt 11).
     Limity backtestu i konta przy awarii Valkey przepuszczają (fail open), czatu
     i generatora blokują (fail closed: koszt). Fail open dla konta: zapisy nie mają kosztu
     zewnętrznego, a ich objętość ogranicza twardy limit na konto (20 obserwowanych, 50
     strategii); test `test_account_writes_fail_open_without_valkey` (audyt końcowy, K3).

- **08.12.2026 („Moje konto” i rejestracja e-mailem, prośba właściciela po sprawdzeniu
  staging; wybór właściciela: Resend na darmowym planie; szczegóły decyzja asystenta, zgoda
  ogólna właściciela 07.12.2026, do zmiany przez właściciela):** logowanie e-mailem
  i hasłem przechodzi z produktu do ścieżki pracy (część zmiany z 07.12.2026 cofnięta jawnie;
  TOTP, passkeys, role i panel administratora dalej w produkcie). Ustalenia:
  1. **Poczta:** Resend przez HTTPS (`apps/web/lib/poczta.ts`, bez SDK), klucz tylko do
     wysyłki i nadawca w SOPS (sekcja `mail`, nakładka `compose.mail.yaml`, tylko razem
     z logowaniem; runbook `docs/runbooks/logowanie-i-ai-staging.md`). Bez klucza e-mail
     i hasło są wyłączone (zostaje Google). W testach i CI atrapa `GOATCASH_AUTH_TEST_MAIL`
     (tylko `http://127.0.0.1`), nigdy razem z prawdziwym kluczem.
  2. **Rejestracja:** potwierdzenie adresu wymagane przed pierwszym logowaniem
     (`requireEmailVerification`), link ważny godzinę i bez logowania po kliknięciu (strona
     potwierdzenia pokazuje adres; logowanie hasłem), hasło 10–128 znaków spoza listy
     częstych haseł z wycieków (`lib/hasla.ts`; skrót scrypt z Better Auth). Odpowiedź na rejestrację i prośbę o nowe hasło jest taka sama dla
     istniejącego i nowego adresu (bez wyliczania kont); na istniejący adres idzie wiadomość
     „konto już istnieje” z linkiem do nowego hasła. Linki z wiadomości otwierają stronę
     z przyciskiem (POST), więc skanery linków w skrzynkach niczego nie potwierdzają.
  3. **Łączenie z Google:** tylko z potwierdzonym kontem lokalnym
     (`requireLocalEmailVerified`); konto założone na cudzy adres i niepotwierdzone nie
     przejmuje logowania Google tego adresu (Google kończy się `account_not_linked`). Nowe
     hasło z linku potwierdza adres (właściciel skrzynki przejmuje konto i zmienia hasło
     napastnika) i wylogowuje wszystkie sesje. Ostatniego sposobu logowania nie da się
     odłączyć (ani Google przy wyłączonym logowaniu hasłem). Dodanie sposobu logowania
     (Google, hasło) tylko z sesji młodszej niż 10 minut, najwyżej jedno konto Google,
     o każdym dodaniu informuje wiadomość na adres konta. `allowDifferentEmails: true`
     (konto Google może mieć inny adres; uzasadnienie w recenzji).
  4. **Limity prób** (pkt 6 mówił o Valkey): panel nie ma dostępu do Valkey (sieć `authdb`
     tylko z Postgresem, recenzja wdrożenia logowania R4), a limiter Better Auth działa tylko
     na trasach HTTP, które panel zamyka (akcje serwera wołają `auth.api`). Dlatego limiter
     w pamięci procesu panelu (`apps/web/lib/limity.ts`): logowanie 10 na parę (adres, IP)
     w 15 min, 50 na adres na godzinę i 30 na IP (/64 dla IPv6) w 15 min; rejestracja 5 na IP
     na godzinę; wiadomości 3 na parę (adres, IP), 10 na adres i 10 na IP na godzinę oraz
     80 na dobę dla całego serwera; zmiana i ustawienie hasła 10 na sesję w 15 min, kończenie
     sesji i odłączanie Google 30 na sesję w 15 min, zmiana nazwy i łączenie z Google 30 na
     konto w 15 min (audyt końcowy rozszerzenia 12.12.2026, macierz kont, poz. 22; czynności
     obronne na sesję, nie na konto, żeby ktoś ze skradzioną sesją nie zablokował
     właścicielowi zmiany hasła, zakończenia cudzej sesji ani odłączenia cudzego Google;
     ryzyko przyjęte: napastnik z podłączonym własnym Google ma przy każdym logowaniu nowy
     licznik zgadywania obecnego hasła; obrona przed cudzym Google: najpierw reset hasła
     albo odłączenie Google i od razu „Wyloguj pozostałe”, bo świeża sesja napastnika może
     Google podłączyć ponownie, a reset e-mailem podlega limitom poczty; recenzja K22 w `docs/recenzje/audyt-konto-dane.md`,
     test `apps/web/test/konto-akcje-limity.test.ts`); linki 20 na IP
     w 15 min; link potwierdzenia zmiany adresu jednorazowy (1 użycie na godzinę na podpisaną
     część tokenu, liczony też do limitów poczty nowego adresu; audyt końcowy rozszerzenia
     09.12.2026, K2, recenzja `docs/recenzje/rozszerzenie-recenzja-link-adresu.md`). Klucze
     to skróty SHA-256, najwyżej 50 000 kluczy (odrzucona próba nie tworzy
     kluczy). Ograniczenia świadome (także dla jednorazowości linku: po restarcie panelu link
     ważny jeszcze w swojej godzinie działa raz więcej, przy N instancjach N razy): restart panelu zeruje liczniki, a przy wielu instancjach
     liczą osobno (staging ma jedną); napastnik z wielu adresów może czasowo wyczerpać limit
     adresu ofiary albo dzienny limit serwera (opóźnienie, nie przejęcie). Wspólny limiter
     w Valkey i test człowieka (np. Turnstile) wracają w produkcie (E14).
  5. **Uprawnienia bazy:** konto `goatcash_panel` dostaje `DELETE` na tabeli `account`
     (odłączenie Google), pozostałe uprawnienia bez zmian (`ensure-writer-role.sh`,
     `test_panel_role_db.py`).
  6. **Sesje:** lista urządzeń w „Moje konto” bez tokenów sesji (identyfikator wiersza
     i opis przeglądarki); zmiana hasła wylogowuje pozostałe urządzenia; eksport danych
     konta (JSON) bez haseł i tokenów.
  7. **Recenzja niezależna** `docs/recenzje/rozszerzenie-recenzja-moje-konto.md` (R1–R11,
     wszystkie obsłużone w tym samym PR).
- **19.12.2026 (pełny E6, rozmowa 02 ścieżki produktu; niezależny audyt E6, ustalenia A1–A5;
  decyzja asystenta, zgoda ogólna właściciela 16.12.2026):** pkt 6 („2FA wymagane dla roli
  `admin`”) nie był egzekwowany: API i panel sprawdzały tylko rolę. Teraz:
  1. **Sposób logowania w sesji:** kolumna `session.amr` (migracja 0023), pole dodatkowe
     Better Auth z `input: false`; ustawia je wyłącznie hak bazy `session.create.before`
     z trasy endpointu (`apps/web/lib/sposob-logowania.ts`): `haslo`, `totp` (kod TOTP albo
     zapasowy), `passkey` (z weryfikacją użytkownika), `google`, `link`, a każda inna trasa
     `inne`. Wymiana sesji przez Better Auth (włączenie i wyłączenie TOTP, zmiana hasła)
     zachowuje sposób bieżącej sesji (wyłączenie TOTP zmienia `totp` na `inne`). Sesje sprzed
     migracji: `inne`, czyli słabe.
  2. **Token:** JWT ma dodatkowo `amr`; API przyjmuje tylko tekst z listy (inna wartość,
     tablica albo brak = słabe logowanie). Nazwa jak w RFC 8176, ale wartość to jeden tekst,
     nie tablica (recenzja R6).
  3. **Rola `admin` tylko z silnego logowania:** `require_role` przepuszcza administratora
     tylko przy `amr` ∈ {`totp`, `passkey`, `google`} i sesji nie starszej niż 12 h od
     logowania (`sat`; recenzja R4), inaczej 403 z prośbą o takie logowanie; panel pokazuje wtedy w sekcji „Administrator” tę prośbę zamiast danych.
     Logowanie Google liczy się jako silne (decyzja 13 w `docs/produkt/stan/02.md`: drugi
     składnik zapewnia konto Google, jak w warunku workflow `staging-admin.yml`); właściciel
     może to zawęzić jednym zdaniem (wtedy administrator loguje się hasłem z TOTP albo
     passkey).
  4. **Dodanie sposobu logowania z potwierdzeniem:** połączenie z Google i ustawienie hasła
     (jak wcześniej dodanie passkey) wymagają hasła konta, a na koncie bez hasła z TOTP kodu
     z aplikacji (`apps/web/lib/potwierdzenie.ts`); bez tego świeżo przejęte ciasteczko
     dołączało konto Google napastnika, które loguje bez TOTP. Usunięcie passkey wymaga
     świeżej sesji i wysyła wiadomość na adres konta.
  5. **Zmiana drugiego składnika tylko z silnej sesji** (recenzja R2): dodanie i usunięcie
     TOTP, passkey i Google wymaga sesji z silnego logowania (≤ 12 h), gdy konto ma już silny
     składnik albo rolę `admin`; inaczej samo hasło wystarczałoby do dodania własnego klucza
     i silnej sesji. Zwykłe konto bez silnego składnika dodaje pierwszy po potwierdzeniu
     hasłem. Recenzja: `docs/recenzje/produkt-02-silne-logowanie-recenzja.md`.

## Rozważane alternatywy

| Opcja                                  | Za                         | Przeciw                                                                              |
| -------------------------------------- | -------------------------- | ------------------------------------------------------------------------------------ |
| Tabele tworzy CLI Better Auth          | zawsze zgodne z biblioteką | dwa źródła schematu; zmiany poza przeglądem migracji                                 |
| Adapter Drizzle/Prisma                 | typowany schemat w TS      | `getMigrations` działa tylko z adapterem Kysely, więc brak automatycznego porównania |
| Dostawca (Auth0, Clerk, Supabase Auth) | mniej kodu                 | uzależnienie, koszt po progu, dane użytkowników poza naszą bazą (ADR-0001)           |
| Sesja współdzielona z FastAPI          | bez JWT                    | API zależne od bazy sesji przy każdym zapytaniu; trudniejsza izolacja                |
| Tokeny HS256 ze wspólnym sekretem      | proste                     | sekret w dwóch procesach; każdy z nich może podrobić token                           |

## Konsekwencje

- PR `feat/E2-migracja-0001` tworzy tabele Better Auth według dokumentacji przypiętej wersji.
  PR z konfiguracją Better Auth (E6) dodaje `apps/web/scripts/auth-schema-drift.ts`, cel
  `make auth-schema-drift` i sprawdzenie w `gates/G6.yaml`; jeśli wtedy wykaże różnicę,
  pierwsza migracja E6 ją usuwa. Wiersz „Schemat Better Auth” w tabeli testów E6 (roadmapa).
- Testy w E6: token z innym `aud`, `alg=none`, HS256 podpisany kluczem publicznym, wygasły,
  z nieznanym `kid` → odrzucone.
