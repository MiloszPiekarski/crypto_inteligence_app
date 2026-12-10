# Recenzja: testy kont (K3) i linki nowego hasła po usunięciu konta (K4)

Audyt końcowy rozszerzenia 09.12.2026 (`docs/recenzje/rozszerzenie-audyt-koncowy.md`, K3, K4).
Niezależny recenzent (osobny agent, obowiązkowy przy zmianach logowania i sesji: CLAUDE.md,
tryb ścieżki pracy, pkt 10), 09.12.2026. Recenzja dotyczyła diffu przed poprawkami niżej.

## Zakres

- `apps/web/lib/auth.ts`: `onAPIError.errorURL = /konto?blad=logowanie`. Bez tego powrót OAuth
  z nieczytelnym `state` kończył się na `/api/auth/error`, czyli na trasie zamkniętej w panelu
  (404). Test e2e bez tej poprawki pada z adresem `/api/auth/error?error=state_mismatch`
  (sprawdzone lokalnie).
- `usunLinkiKonta` i wywołanie w `usunKonto`: po usunięciu konta kasowane są wiersze
  `verification` z wartością równą identyfikatorowi konta (linki nowego hasła).
- Testy:
  - pytest: zapisy konta działają bez Valkey (fail open);
  - e2e: skopiowane ciasteczko po wylogowaniu nie działa; podmieniony `state` nie tworzy
    sesji; akcja serwera z obcym `Origin` daje 500 bez zmiany (kontrola: własny `Origin` daje
    200); cudza sesja nie daje się wylogować; samo otwarcie linku potwierdzającego (GET, jak
    skaner poczty) niczego nie potwierdza;
  - vitest i Postgres (rola `goatcash_panel`): kasowanie linków.

## Co recenzent sprawdził bez uwag

- **`onAPIError.errorURL`:** wartość jest stała, więc nie ma przekierowania na obcy adres
  (`appendQueryParams` odrzuca `//` i `/\`). Odpowiedzi JSON tras POST się nie zmieniają.
  Strona Konta pokazuje stałe komunikaty i nie odbija `error_description`. Przepływy
  z `errorCallbackURL` w stanie idą jak dotąd na swój adres.
- **`usunLinkiKonta` kasuje tylko właściwe wiersze.** W Better Auth wartość równą `user.id`
  ma tylko token nowego hasła (usuwanie konta przez Better Auth jest wyłączone). `storeIdentifier`
  haszuje identyfikator, nie wartość. `userId` pochodzi z sesji serwera, a funkcja nie jest akcją
  serwera.
- **Testy e2e mają działające kontrole pozytywne.** 500 przy obcym `Origin` to odrzucenie CSRF
  w Next.js (`action-handler.js`), a jedyną różnicą z kontrolą jest nagłówek `Origin`.
- **Fail open dla `account` jest uzasadniony.** Zapisy nie mają kosztu zewnętrznego, a ich
  objętość ograniczają twarde limity 20 obserwowanych i 50 strategii na konto.

## Ustalenia i rozstrzygnięcia

| Nr  | Waga  | Ustalenie                                                                                                                                                                                                                           | Rozstrzygnięcie                                                                                                                                                                                       |
| --- | ----- | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| R1  | niska | Komentarz twierdził, że stan OAuth nie zawiera identyfikatora konta. Przy łączeniu z Google zawiera identyfikator i adres; bez żywej sesji jest bezużyteczny i wygasa po 10 minutach.                                               | Komentarz poprawiony w `lib/auth.ts`. Resztka danych do 10 minut opisana jako znane ograniczenie.                                                                                                     |
| R2  | niska | Wyścig z zamówieniem nowego hasła w trakcie usuwania zostawia wiersz. Inne ścieżki usunięcia (API wprost) też go zostawiają. Skutek: wiersz najwyżej na godzinę, bez skutku bezpieczeństwa, bo konta już nie ma (`USER_NOT_FOUND`). | Przyjęte jako znane ograniczenie, opisane w komentarzu. Kasowanie w transakcji API wymaga prawa roli API do `verification`, którego rola dziś nie ma (ADR-0004: tabele Better Auth należą do panelu). |
| R3  | uwaga | Przy włączonym `secondaryStorage` tokeny leżałyby poza bazą.                                                                                                                                                                        | Zapisane w komentarzu. Panel nie ma `secondaryStorage`.                                                                                                                                               |
| R4  | uwaga | Błąd odczytu sesji dawał komunikat o braku zalogowania i nie trafiał do logu.                                                                                                                                                       | Zalogowany rodzaj błędu (bez danych). Komunikat zostaje bezpieczny: nic nie zostaje usunięte.                                                                                                         |
| R5  | uwaga | Docstring testu fail open wymieniał usunięcie konta, które nie ma limitu `account`.                                                                                                                                                 | Docstring poprawiony. Uzasadnienie fail open dopisane w ADR-0004 („Zmiany”, pkt 6).                                                                                                                   |
| R6  | uwaga | Test na Postgresie nie sprawdzał, że cudzy wiersz zostaje.                                                                                                                                                                          | Dopisane w `lib/auth.panel-db.test.ts`.                                                                                                                                                               |

**Werdykt recenzenta:** brak błędów średniej i wysokiej wagi; zmianę można scalić po
poprawkach komentarza (R1) i docstringu (R5). Obie są zrobione, podobnie jak R3, R4 i R6.

## Przebieg lokalny (po poprawkach)

- `vitest lib/auth*`: 11 passed. Test na Postgresie uruchamia tylko `auth-schema-drift`
  (Docker), więc w CI.
- e2e `logowanie.spec.ts` + `konto.spec.ts` (Chromium): 21 passed.
- pytest `test_api_ratelimit.py -k "fail_open or fail_closed"`: zielone.
