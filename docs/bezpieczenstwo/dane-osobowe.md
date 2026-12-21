# Mapa danych osobowych (E15-8, bramka G15)

Gdzie dokładnie leżą dane osobowe, kto ma do nich dostęp, jak długo i jak znikają. Uzupełnia
tabelę dla użytkowników na stronie `/prywatnosc` (`apps/web/app/prywatnosc/page.tsx`), która
mówi „co i po co”; ten plik mówi „gdzie i jak to sprawdzić”. Stan kodu 20.12.2026 (`main`
`cfbe04a`). Kolumny tabel z migracji
`services/platform/src/goatcash/migrations/versions/v0001_schemat_poczatkowy.py` i
`v0020_konta_e6.py`.

## Baza (Postgres na serwerze staging)

| Miejsce                    | Dane osobowe                                                                         | Dostęp (konta bazy; dokładne uprawnienia: `infra/compose/staging/ensure-writer-role.sh`)    | Retencja i usunięcie                                                                |
| -------------------------- | ------------------------------------------------------------------------------------ | ------------------------------------------------------------------------------------------- | ----------------------------------------------------------------------------------- |
| `"user"` (Better Auth)     | `name`, `email`, `image` (adres zdjęcia Google), `emailVerified`, `twoFactorEnabled` | web `goatcash_panel` (odczyt, zapis); API `goatcash_users`: tylko `id` i `email`, usunięcie | do usunięcia konta; usunięcie kaskadowe (test `make auth-account-delete-test`)      |
| `account`                  | identyfikator Google (`accountId`), tokeny OAuth, skrót hasła (`password`, scrypt)   | tylko web `goatcash_panel`                                                                  | do odłączenia Google albo usunięcia konta                                           |
| `session`                  | `ipAddress`, `userAgent`, token sesji                                                | tylko web `goatcash_panel`                                                                  | do wylogowania albo 7 dni bez użycia; wygasły wpis usuwany przy logowaniu           |
| `verification`             | adres e-mail w `identifier` linku potwierdzenia albo resetu                          | tylko web `goatcash_panel`                                                                  | 1 h (`expiresAt`)                                                                   |
| `two_factor`, `passkey`    | sekret TOTP, kody zapasowe, klucze publiczne passkey, nazwa urządzenia               | tylko web `goatcash_panel`                                                                  | do wyłączenia albo usunięcia konta                                                  |
| `profiles`                 | `display_name`, język, strefa czasowa, rola                                          | tylko API `goatcash_users`                                                                  | do usunięcia konta                                                                  |
| `consents`                 | rodzaj i wersja zgody, czas                                                          | tylko API `goatcash_users` (bez UPDATE i DELETE)                                            | do usunięcia konta                                                                  |
| `watchlists`, `strategies` | obserwowane aktywa i strategie (dane zachowań)                                       | tylko API `goatcash_users`                                                                  | do usunięcia przez użytkownika albo konta                                           |
| `audit_log`                | `actor` (identyfikator konta), `action`, `target`, `details` (bez e-maili w treści)  | API `goatcash_users`: odczyt i dopisywanie; web `goatcash_panel`: tylko dopisywanie         | wpisy zostają po usunięciu konta (identyfikator bez e-maila); retencja: ustalenie 2 |
| `notification_channels`    | `address` kanału (np. czat Telegram)                                                 | brak uprawnień kont aplikacji (tylko migracje); tabela nieużywana przez API i panel         | do usunięcia kanału albo konta                                                      |
| `bot.exchange_connections` | zaszyfrowane klucze giełdy (`api_key_enc`, `api_secret_enc`, `dek_enc`), odcisk      | executor (M7), API widzi kolumny bez kluczy                                                 | do odwołania (`revoked_at`); bot nie działa (M7)                                    |

## Poza bazą

| Miejsce                                | Dane                                                                                  | Retencja                                       | Pseudonimizacja                                                                                                                                                   |
| -------------------------------------- | ------------------------------------------------------------------------------------- | ---------------------------------------------- | ----------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Valkey: liczniki limitów i budżetu LLM | skrót adresu IP i identyfikatora konta w kluczu                                       | ≤ 24 h (`OWNER_TTL_S`, `llm/_impl/guard.py`)   | częściowa: SHA-256 bez soli (`services/platform/src/goatcash/users/_impl/ratelimit.py`), dla IPv4 odwracalny pełnym przeszukaniem; ochronę daje czas życia ≤ 24 h |
| Logi kontenerów na serwerze            | dziennik dostępu uvicorn (adres pośrednika, ścieżka, kod); błędy aplikacji            | do rotacji plików Dockera                      | adres w dzienniku to adres Cloudflare albo Caddy (Caddy bez `trusted_proxies`), nie użytkownika; do potwierdzenia pomiarem (ustalenie 1)                          |
| Grafana Cloud (logi, metryki, ślady)   | te same linie logów przez kolektor OTel (`infra/compose/staging/otel/collector.yaml`) | 14 dni (plan Free)                             | kolektor nie ma procesora usuwającego dane (ustalenie 1)                                                                                                          |
| Kopie pgBackRest w R2                  | cała baza, szyfrowana (klucz repozytorium kopii)                                      | 30 dni (pełne kopie), także po usunięciu konta | szyfrowanie, nie pseudonimizacja                                                                                                                                  |
| Anthropic (LLM)                        | treść pytań czatu i opis strategii, bez identyfikatora konta                          | według polityki dostawcy API                   | pytania nie są logowane po naszej stronie (ADR-0009)                                                                                                              |
| Telegram                               | treść powiadomień o sygnałach do czatu właściciela                                    | według Telegrama                               | brak danych innych osób                                                                                                                                           |
| Resend                                 | adres e-mail odbiorcy i treść linku                                                   | według dostawcy                                | —                                                                                                                                                                 |
| Langfuse                               | nie jest wdrożony (roadmapa E10); brak danych                                         | —                                              | przy wdrożeniu: bez identyfikatora konta i treści pytań                                                                                                           |

## Ustalenia

1. **Logi bez dowodu pseudonimizacji.** Kod nie loguje e-maili ani treści pytań (przegląd
   wywołań `log.*` w `services/platform/src/goatcash/`), a adres w dzienniku dostępu uvicorn to
   adres pośrednika. Brakuje jednak testu, który to potwierdza na prawdziwych logach, i filtra
   w kolektorze (np. procesora `transform` usuwającego adresy e-mail i IP), który chroniłby
   przed przyszłym błędem. Ważność: średnia. Plan: PR 2 rozmowy 09: test na dobie logów ze
   staging (`staging-logs.yml`, po 24.12.2026) z wzorcami e-mail i IPv4/IPv6 → 0 trafień poza
   adresami pośredników; procesor w kolektorze: zmiana w `infra/compose/staging/` uzgodniona
   z rozmową 02 (#139 dotyczy tego samego kolektora).
2. **`audit_log` bez retencji.** Wpisy zostają bezterminowo z identyfikatorem konta. Ważność:
   niska (identyfikator bez e-maila nie wskazuje osoby po usunięciu konta, bo tabela `"user"`
   znika). Decyzja: retencja 12 miesięcy w polityce prywatności i zadaniu czyszczącym:
   rozmowa 02 (właściciel modułu kont), zgłoszenie z etykietą `E6`.
3. **Usunięcie konta „po 30 dniach w kopiach”** wynika z retencji pgBackRest (30 dni); test
   E2E z tabeli „Testy” karty E15 („brak danych osobowych w bazie i logach po 30 dniach”)
   sprawdza bazę od razu (`make auth-account-delete-test`), a kopie i logi przez retencję.
   Pomiar w ćwiczeniu DR (PR 2): odtworzenie kopii starszej niż usunięcie konta testowego
   pokazuje, że dane wracają tylko w oknie 30 dni.
