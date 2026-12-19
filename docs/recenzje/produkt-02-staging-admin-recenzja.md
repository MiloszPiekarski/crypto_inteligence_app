# Recenzja: workflow `staging-admin.yml` (rozmowa 02, 19.12.2026)

Niezależny recenzent (osobny agent; zasada „Tryb ścieżki produktu”, pkt 5: sekrety i uprawnienia).
Zakres: `.github/workflows/staging-admin.yml`, `services/platform/tests/api/test_staging_admin_db.py`,
`scripts/tests/test_workflows.py` (testy `staging_admin`), `Makefile` (`auth-account-delete-test`).

Powód zmiany: komputer właściciela nie ma Tailscale, a nadanie roli administratora (runbook
`logowanie-i-ai-staging.md`, sekcja 8) i odczyt uprawnień plików do #139 wymagały SSH na serwer.

Werdykt recenzenta: **do scalenia po poprawkach** (R1, R2 obowiązkowe; R3 poprawka albo jawne
odstępstwo).

| Nr  | Waga   | Ustalenie                                                                                                                                         | Rozstrzygnięcie                                                                                                                                                                                                                                                                                                               |
| --- | ------ | ------------------------------------------------------------------------------------------------------------------------------------------------- | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| R1  | ważne  | `grep -x` sprawdzał którąkolwiek linię adresu; adres z nową linią dopisywał metapolecenia psql (`\!`) do skryptu ze stdin (potwierdzone lokalnie) | ✅ cały adres z wąskiej listy znaków (`[[ =~ ]]` w bash), drugi raz na serwerze; test wykonuje walidację (atrapy ssh i docker) dla 9 adresów, mutacja do starego `grep` pada w 4 przypadkach                                                                                                                                  |
| R2  | ważne  | adres mógł trafić do logu Postgresa (`log_min_error_statement`), a stąd przez kolektor OTel do obserwowalności                                    | ✅ te same `SET log_* = panic/none` co `ensure-roles.sh` przed `BEGIN`; ślad w argv (`psql -v email=…`, widoczny dla roota i grupy docker na serwerze) przyjęty jako ryzyko                                                                                                                                                   |
| R3  | ważne  | ADR-0004: `admin` z wymaganym 2FA; workflow (jak wcześniej ręczny krok) nadawał rolę bez tego warunku                                             | ✅ `admin` tylko dla konta z TOTP, passkey albo logowaniem Google (decyzja 13 w `docs/produkt/stan/02.md`: oba to silne logowanie); test DB (konto tylko z hasłem: `zmienione=0`, mutacja warunku pada). Wymuszenie przy każdym wywołaniu `require_role("admin")` (lukę sprzed tej zmiany) zapisuje `docs/produkt/stan/02.md` |
| R4  | drobne | identyfikatory kontenerów w nazwach plików nie były ukrywane (sed bez `g`)                                                                        | ✅ `s#[0-9a-f]{64}#<id>#g`                                                                                                                                                                                                                                                                                                    |
| R5  | drobne | błąd `stat` (brak pliku) ginął w potoku                                                                                                           | ✅ `2>&1` przy `stat`                                                                                                                                                                                                                                                                                                         |
| R6  | drobne | `StrictHostKeyChecking accept-new` na świeżym runnerze (jak `staging-logs.yml`)                                                                   | przyjęte: Tailscale (WireGuard) uwierzytelnia węzeł; bez zmian, jak w pozostałych workflow                                                                                                                                                                                                                                    |
| R7  | drobne | usunięcia `ROLLBACK;` test DB nie wykryje (rozłączenie wycofuje transakcję niejawnie)                                                             | przyjęte: wynik bezpieczny także bez tej linii; obecność sprawdza test statyczny                                                                                                                                                                                                                                              |

Odpowiedzi recenzenta na pozostałe pytania (bez ustaleń): brak `${{ }}` w `run`; polecenie zdalne
stałe, `$r` i `$e` rozwijane w cudzysłowach; `:'email'` daje literał (test z cudzysłowem);
`read` czyta po bajcie i nie zjada SQL; `docker compose exec -T` przekazuje stdin; `\gset`
i `\if` działają przy `-q -At`; przy błędzie `ON_ERROR_STOP` kończy psql przed `COMMIT`.
Uruchomienie: tylko osoby z prawem zapisu, tylko `main` (reguła środowiska `staging`), cel stały
(adres z sekretu), więc mniej, niż już daje `deploy-staging`.
