# Recenzja K5: kopia danych konta, sprzątanie sesji, konto Google bez `idToken`

Audyt końcowy rozszerzenia 09.12.2026, ustalenie K5 (kopia danych „Moje konto” → „Dane”
bez kompletu danych). Zmiana dotyczy logowania, sesji i danych osobowych, więc według
„Trybu ścieżki pracy” (pkt 10) przeszła przez niezależnego recenzenta (osobny agent),
dwa razy. PR: #261 (gałąź `claude/audyt-rozszerzenia-prywatnosc`).

## Recenzja 1: commit 4b83810 „kopia danych konta z kompletem danych”

Zakres: `app/konto/eksport/route.ts`, `lib/konto.ts`, `lib/sesja.ts`, `lib/auth.ts`,
`proxy.ts`, Caddyfile, `e2e/konto.spec.ts`, `e2e/atrapa-oidc.mjs`, Better Auth 1.7.27,
migracja v0001, `users/_impl/store.py`.

Bez wycieku: dane innego użytkownika są niedostępne (identyfikator konta wyłącznie z
ciasteczka sesji, bez parametrów, `cookieCache` wyłączone). Tokeny i skróty haseł nie
trafiają do pliku, bo pola są wybierane jawnie. Odpowiedź ma `no-store`, `DENY`/
`frame-ancestors 'none'`, CORP `same-origin` i nie ma CORS.

| Nr  | Waga    | Ustalenie                                                                                                                                                                                                                | Co zrobiono                                                                                                                                                                                                                                                                      |
| --- | ------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| R1  | średnia | W pliku są tylko aktywne sesje, a w bazie zostają wygasłe wiersze z IP i pełnym User-Agent. Better Auth usuwa wygasłą sesję tylko przy ponownym pokazaniu jej ciasteczka. Polityka obiecuje „do wylogowania albo 7 dni”. | 97e8fa6: eksport bierze wszystkie sesje z bazy (`listSessions(..., { onlyActiveSessions: false })`) z polami `wygasa` i `wygasla`. Hak `session.create.after` kasuje wygasłe sesje przy każdym logowaniu. Polityka: „wygasły wpis znika przy najbliższym logowaniu na serwerze”. |
| R2  | niska   | E2e nie sprawdza ścieżki Google (`konta_google`, `zdjecie`, brak tokenów w pliku).                                                                                                                                       | 97e8fa6: test e2e ścieżki Google pobiera kopię i sprawdza klucze dokładnie `["identyfikator_google","polaczone"]`, `sub` oraz zdjęcie `picture` z atrapy OIDC.                                                                                                                   |
| R3  | niska   | `idToken` Google leży w bazie jawnym tekstem (Better Auth szyfruje tylko `accessToken` i `refreshToken`).                                                                                                                | 97e8fa6: haki `account.create.before` i `account.update.before` zapisują `idToken = null`. Sprzątanie przy logowaniu czyści też stary `idToken` tego konta.                                                                                                                      |
| R4  | uwaga   | Błąd bazy daje goły 500.                                                                                                                                                                                                 | 97e8fa6: `try/catch` i odpowiedź 503 z komunikatem.                                                                                                                                                                                                                              |
| R5  | uwaga   | Konta i sesje są czytane z bazy dwa razy na jedno żądanie.                                                                                                                                                               | Bez zmian: to wydajność, nie poprawność ani bezpieczeństwo. Przy obecnej skali pomijalne.                                                                                                                                                                                        |

## Recenzja 2: commit 97e8fa6 (haki, sprzątanie, eksport)

Recenzent przeczytał źródła Better Auth 1.7.27 (`with-hooks`, `internal-adapter`,
`link-account`, `sign-out`, `account`, `session`, generic-oauth, dostawcę Google, adaptery
memory i kysely). Uruchomił też sondę na prawdziwym `auth()` z opcjami panelu. Wynik:
zerowanie `idToken` nie psuje niczego, czego panel używa. Wynik haka scala się z danymi
bez gubienia pól. Kasowane są tylko wiersze z `expiresAt < now`. Brak kontekstu
i błędy są obsłużone. Wiadomość o nowym sposobie logowania działa jak wcześniej. Werdykt:
do scalenia po drobnych poprawkach.

| Nr  | Waga           | Ustalenie                                                                                                                              | Co zrobiono                                                                                                                                                                                                                                                                                                                                                         |
| --- | -------------- | -------------------------------------------------------------------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| R1  | niska          | Asercja o `idToken` w `auth.panel-db.test.ts` nic nie sprawdzała: hak `update.before` sam zerował wpisany token.                       | `idToken` wpisany przez `ctx.adapter.update` z pominięciem haków. Test sprawdza `"jwt"` przed sprzątaniem, a `null` po nim. Dodane wygasły i ważny wiersz `verification` (sprawdzenie `lt` na `timestamptz`).                                                                                                                                                       |
| R2  | niska          | `updateMany` zmieniał przy każdym logowaniu `updatedAt` wszystkich kont użytkownika.                                                   | Warunek zawężony do kont z `idToken` (`operator: "ne", value: null`).                                                                                                                                                                                                                                                                                               |
| R3  | niska          | Nic nie sprawdzało, że Better Auth z opcjami panelu naprawdę woła haki przy logowaniu.                                                 | `lib/auth-sprzatanie.test.ts`: dwa testy na `betterAuth(opcje(env))` w trybie atrapy (`signInEmail`). Konto OAuth jest zapisane bez `idToken`, logowanie kasuje cudzą wygasłą sesję i czyści stary `idToken`. Błąd sprzątania nie blokuje logowania i trafia do logu tylko z nazwą błędu. Sprawdzenie mutacyjne: bez wywołania `sprzatnij` w haku oba testy padają. |
| R4  | niska          | Nowe pola eksportu (`wygasa`, `wygasla`) nie miały testu. Odpowiedź 503 dotyczy tylko awarii w trakcie odczytu.                        | E2e sprawdza `wygasla: false`, `biezaca: true` i `wygasa` w przyszłości. Komentarz w `route.ts`: baza niedostępna już przy sprawdzaniu sesji daje 401, bo `pobierzKontoPanelu` nie odróżnia awarii bazy od braku sesji.                                                                                                                                             |
| R5  | niska          | Sesje w eksporcie nie miały ustalonej kolejności.                                                                                      | Sortowanie malejąco po `updatedAt`, jak lista sesji w „Moje konto”.                                                                                                                                                                                                                                                                                                 |
| R6  | niska (zakres) | Stary `idToken` czyści się tylko przy logowaniu tego samego użytkownika. Konta, których właściciel już się nie zaloguje, zachowają go. | **Lista właściciela.** Jednorazowa migracja `UPDATE account SET "idToken" = NULL` trwale usuwa dane z bazy staging. Według trybu pracy (pkt 9) operacja nieodwracalna na prawdziwych danych czeka na zgodę właściciela. Te same dane (e-mail, nazwa, zdjęcie) są w tabeli `user`, więc ryzyko jest małe.                                                            |
| U1  | uwaga          | Przy `idToken = null` endpoint Better Auth `/account-info` dla Google zwraca 401.                                                      | Opisane w komentarzu przy `bezIdTokenu`. Panel go nie woła, a trasa HTTP jest zamknięta (`TRASY_HTTP`).                                                                                                                                                                                                                                                             |
| U2  | uwaga          | Komentarz był nieścisły: Better Auth kasuje wygasłe wiersze `verification` przy odczycie linku albo stanu (najwyżej raz na minutę).    | Komentarz poprawiony. Kasowanie zostaje, bo bez powrotów z Google i resetów hasła wiersze leżałyby dalej. Brak indeksu na `expiresAt` jest przy obecnej skali pomijalny.                                                                                                                                                                                            |

Sprawdzenie lokalne po poprawkach:

- `tsc --noEmit` przechodzi;
- vitest: 19 plików, 309 testów;
- e2e `konto.spec.ts`: wynik w opisie PR #261.

Krok na Postgresie (`auth.panel-db.test.ts`) sprawdza tylko CI (lokalnie brak Dockera).
