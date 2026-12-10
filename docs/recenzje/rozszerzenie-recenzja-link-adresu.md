# Recenzja niezależna: jednorazowy link zmiany adresu e-mail (K2, 09.12.2026)

Zakres: poprawka ustalenia K2 audytu końcowego rozszerzenia
(`docs/recenzje/rozszerzenie-audyt-koncowy.md`). Token potwierdzenia zmiany adresu
(Better Auth, `change-email-confirmation`) to bezstanowy JWT ważny godzinę. Każde jego użycie
w `potwierdzEmail` (`apps/web/app/konto/konto-akcje.ts`) wysyłało wiadomość na nowy adres,
a liczył się tylko limit `tokenIp`. Poprawka:

- reguła `linkZmianyAdresu` (1 na godzinę) w limiterze panelu;
- limity poczty nowego adresu;
- rezerwacja atomowa w jednym `sprawdz`;
- zwolnienie rezerwacji po nieudanym `verifyEmail`.

Recenzent: osobny agent bez kontekstu rozmowy. Czytał diff i kod Better Auth 1.7.27
(`email-verification.mjs`), sprawdził skryptem jose 6.2.18 i uruchomił vitest i `tsc`.
Obowiązek recenzji wynika z `CLAUDE.md` (e-maile i sesje).

| #   | Waga   | Uwaga                                                                                                                                                                                                                                                                                                     | Rozstrzygnięcie                                                                                                                                                                                                                              |
| --- | ------ | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| R1  | wysoka | Klucz reguły był całym ciągiem tokenu. `jwtVerify` (jose, dekodowanie przez `atob`) przyjmuje wiele zapisów tego samego podpisu: dopisane `=`, białe znaki i nieznaczące bity ostatniego znaku. Każdy wariant dawał nowy klucz, więc „działa raz” było nieprawdą. Szkodę ograniczały nadal limity poczty. | Naprawione: klucz `kluczLinku(token)` = podpisana część `nagłówek.treść` (każda jej zmiana psuje HMAC). Testy: vitest `lib/limity-link.test.ts` na wariantach (dopełnienie, spacja, nowa linia, ostatni znak, brzegi) i e2e z wariantem `=`. |
| R2  | niska  | Podrobiony token (zły podpis, dowolny `updateTo`) zużywa limity poczty ofiary. To nie więcej niż reset hasła na dowolny adres, a tutaj dochodzi jeszcze `tokenIp`.                                                                                                                                        | Ryzyko przyjęte, mieści się w ADR-0004 „Zmiany” 08.12.2026 pkt 4 (opóźnienie, nie przejęcie).                                                                                                                                                |
| R3  | niska  | Gdy wysyłka w tle się nie uda, link zostaje zużyty, a komunikat twierdzi, że wiadomość jest w skrzynce.                                                                                                                                                                                                   | Naprawione: komunikat dodaje, że zmianę adresu można zamówić ponownie w „Profil”.                                                                                                                                                            |
| R4  | niska  | ADR-0004 pkt 4 nie wymieniał nowej reguły ani jej ograniczeń (restart, wiele instancji).                                                                                                                                                                                                                  | Naprawione: dopisane w ADR-0004 „Zmiany” 08.12.2026 pkt 4.                                                                                                                                                                                   |
| R5  | niska  | W e2e liczba wiadomości była sprawdzana od razu, a wysyłka idzie w tle. Vitest sprawdzał tylko klasę `Limiter`.                                                                                                                                                                                           | Naprawione: liczenie wiadomości na końcu testu, po dalszych krokach; czysta funkcja `kluczLinku` z testem wariantów.                                                                                                                         |
| R6  | niska  | Komentarze obiecywały „działa raz”, czego kod przy R1 nie zapewniał.                                                                                                                                                                                                                                      | Naprawione razem z R1 (komentarz reguły mówi „raz na proces panelu”).                                                                                                                                                                        |

Sprawdzone bez uwag:

- wyjątek z `verifyEmail` po wysłaniu wiadomości jest niemożliwy (wysyłka `wyslijWTle` bez czekania);
- gałąź bez `requestType` nie występuje przy `sendChangeEmailConfirmation`;
- `change-email-verification` nie wysyła poczty;
- równoległe żądania w jednym procesie: między kontrolą a rezerwacją nie ma `await`.

Werdykt recenzenta: „do scalenia po poprawkach” (R1 obowiązkowo). Wszystkie uwagi obsłużone
w tym samym PR.
