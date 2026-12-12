# Recenzja niezależna: „Moje konto” i rejestracja e-mailem

- **Data:** 08.12.2026. **Recenzent:** osobny agent (niezależny recenzent; obowiązkowy przy
  logowaniu i obsłudze sekretów, `CLAUDE.md`, tryb ścieżki pracy pkt 5 i 10).
- **Zakres:** lokalny commit `251b5a2` względem `main` `14cca38`: `apps/web/lib/auth.ts`,
  `app/konto/*`, `components/konto/Sekcje.tsx`, `components/FormularzKonta.tsx`,
  `lib/{konto,poczta,limity}.ts`, `e2e/konto.spec.ts`, `e2e/atrapa.mjs`,
  `infra/compose/staging/{deploy.sh,compose.mail.yaml,ensure-writer-role.sh}`,
  `goatcash-render-env`, `scripts/compose_staging_test.sh`, runbook (sekcja 7).
- **Werdykt:** DO SCALENIA PO POPRAWKACH (R1, R2, R7 przed scaleniem; R3–R6 poprawka albo
  jawny zapis ryzyka). Wszystkie ustalenia obsłużone w tym samym PR (tabela niżej).

## Co recenzent sprawdził

- Vitest `lib/` (180 zielonych), `tsc`; źródła Better Auth 1.7.27 (`link-account`,
  `email-verification`, `state`, `password`); własny test limitera (zalew 200 000 prób)
  i pomiar pamięci (ok. 157 MB sterty na milion kluczy).
- Bez zastrzeżeń: łączenie z Google przy niepotwierdzonym koncie (`requireLocalEmailVerified`),
  stan OAuth (ciasteczko i tabela `verification`), zmiana adresu w dwóch krokach (tokeny
  związane z `userId` i aktualnym adresem, zajęty adres bez wyliczania), jednorazowy token
  resetu, brak wyliczania kont (ta sama odpowiedź, `EMAIL_NOT_VERIFIED` dopiero po poprawnym
  haśle, 500 ms minimum `sendVerificationEmail`), sesja sprawdzana w każdej akcji, IDOR
  wylogowania sesji (lista z sesji, `revokeSession` sprawdza `userId`), eksport bez tokenów
  i haseł z `no-store`, escapowanie HTML wiadomości, atrapa poczty tylko na 127.0.0.1
  i nigdy z kluczem, nagłówek IP nadpisywany przez Caddy (`CF-Connecting-IP`), kolejność
  nakładek, sekrety poza logiem wdrożenia, minimalne uprawnienia bazy panelu.

## Ustalenia i obsługa

| Nr  | Waga         | Ustalenie                                                                                                                                                   | Obsługa                                                                                                                                                                                                                                                                                                                        |
| --- | ------------ | ----------------------------------------------------------------------------------------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| R1  | średnia      | Limiter: odrzucone próby wstawiały nowe klucze przed przycięciem, więc zalew unikalnych adresów z zablokowanego IP omijał limit 50 000 kluczy (OOM panelu). | Poprawione: odrzucona próba nie tworzy kluczy, puste listy znikają, przycinanie w obu ścieżkach; testy „odrzucone próby nie zajmują pamięci” (60 000 prób) i „wygasłe listy znikają” (`lib/limity.test.ts`).                                                                                                                   |
| R2  | średnia      | Przejęta sesja mogła po cichu dodać drugie konto Google albo hasło (trwały dostęp mimo zmiany hasła); UI nie pokazywało, które Google jest połączone.       | Poprawione: dodanie sposobu logowania tylko z sesji młodszej niż 10 min (`SWIEZA_SESJA_MIN`), odmowa drugiego Google, lista połączonych kont Google z datą i osobnym odłączaniem, wiadomość „nowy sposób logowania” na adres konta (`databaseHooks.account.create.after`, e2e). `allowDifferentEmails` zostaje `true` (niżej). |
| R3  | średnia      | Limit 10 prób na sam adres pozwalał obcemu zablokować właścicielowi logowanie hasłem; limit 3 wiadomości na adres blokował mu reset.                        | Poprawione: logowanie 10 na parę (adres, klient) i 50 na sam adres na godzinę; wiadomości 3 na parę i 10 na sam adres; test „obcy klient nie blokuje właściciela”. Ryzyko rozproszonej blokady zapisane w ADR-0004 „Zmiany” pkt 4.                                                                                             |
| R4  | średnia      | Brak globalnego limitu wysyłki: z jednego IP 240 wiadomości na dobę, wyczerpanie planu Resend i reputacji domeny.                                           | Poprawione: 80 wiadomości na dobę na cały serwer z osobnym komunikatem i ostrzeżeniem w logu panelu; runbook każe sprawdzić limit planu przed założeniem konta.                                                                                                                                                                |
| R5  | średnia      | `autoSignInAfterVerification` logował osobę, która kliknęła link (pre-hijack i logowanie na cudze konto).                                                   | Poprawione: bez logowania po potwierdzeniu (logowanie hasłem; kto go nie zna, ustawia nowe z linku), strona potwierdzenia pokazuje adres z linku; e2e.                                                                                                                                                                         |
| R6  | średnia      | Brak listy zakazanych haseł (NIST SP 800-63B).                                                                                                              | Poprawione: `lib/hasla.ts` z listą 9126 haseł ≥ 10 znaków z 100 000 najczęstszych haseł NCSC (SecLists, MIT), wzory powtarzalne, nazwa serwisu i nazwa skrzynki z adresu; Vitest i e2e.                                                                                                                                        |
| R7  | niska        | Przy wyłączonej poczcie odłączenie Google odcinało konto (zostaje hasło, którego nie da się użyć).                                                          | Poprawione: odłączenie Google tylko przy włączonym logowaniu hasłem (akcja i UI).                                                                                                                                                                                                                                              |
| R8  | niska        | `deploy.sh` i panel różnie sprawdzały adres nadawcy (długość nazwy, wielkość liter domeny).                                                                 | Poprawione: jedna reguła; test zgodności w `lib/poczta.test.ts` uruchamia `has_format` z `deploy.sh` na tych samych przykładach co panel.                                                                                                                                                                                      |
| R9  | niska        | `INVALID_USER` i `EMAIL_MISMATCH` (link zmiany adresu na innym zalogowanym koncie) dawały „błąd serwera”.                                                   | Poprawione: komunikat „link dotyczy innego konta”.                                                                                                                                                                                                                                                                             |
| R10 | niska        | Pierwszy test e2e nie otwierał drugi raz linku, choć tak mówił komentarz.                                                                                   | Poprawione: drugie użycie linku po wylogowaniu (bez sesji, bez błędu); test odrzucenia częstego hasła.                                                                                                                                                                                                                         |
| R11 | informacyjna | Tokeny resetu wydane przed zmianą adresu albo hasła są ważne do godziny; Better Auth loguje adres przy rejestracji na istniejący adres na poziomie `info`.  | Bez zmian (ryzyko zapisane): token działa tylko z linku wysłanego na adres konta i wygasa po godzinie; panel loguje na poziomie `warn`. Do rozważenia w produkcie (E14): usuwanie tokenów `reset-password:*` przy zmianie adresu i hasła.                                                                                      |

## Decyzja: `allowDifferentEmails`

Decyzja asystenta, zgoda ogólna właściciela 07.12.2026: zostaje `true`. Konto GoatCash
założone e-mailem często ma inny adres niż konto Google użytkownika. Recenzent wskazał to
jako ułatwienie logowania na cudze konto w połączeniu z R5. Po poprawce R5 (bez logowania
z linku), R2 (świeża sesja, wiadomość o nowym sposobie logowania, jedno konto Google)
i przy sprawdzanym stanie OAuth to ryzyko nie daje przejęcia. Właściciel może to zmienić
jednym przełącznikiem w `lib/auth.ts`.
