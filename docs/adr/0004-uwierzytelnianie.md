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
     i generatora blokują (fail closed: koszt).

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
