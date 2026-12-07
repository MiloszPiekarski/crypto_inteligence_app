# Recenzja bezpieczeństwa: wdrożenie logowania Google i funkcji AI na staging (rozszerzenie 07.12.2026, G6p2/G10p)

Niezależny recenzent (osobny agent, uruchomiony przez asystenta: obowiązkowa recenzja logowania,
sekretów i warstwy LLM, CLAUDE.md „Tryb ścieżki pracy” pkt 5 i 10), 07.12.2026. Zakres: commit
wdrożenia (`wip-F..wip-G`: `deploy.sh`, nakładki `compose.login.yaml` i `compose.ai.yaml`,
konto bazy `goatcash_panel`, `ensure-writer-role.sh`, `auth_schema_drift.py`, test Compose G3,
runbooki). Raport recenzenta poniżej bez zmian treści (numery linii dotyczą wersji przed
poprawkami). Odpowiedź asystenta i poprawki: sekcja „Rozstrzygnięcia” na końcu.

Werdykt: **akceptuję po poprawkach.** Jedno ustalenie jest krytyczne i blokuje (R1). Ważne są R2–R6. Reszta to drobne poprawki.

## Co sprawdziłem i uruchomiłem

- **`test_panel_role_db.py`** (Docker, prawdziwy `ensure-writer-role.sh panel`): 14 passed.
- **`test_workflows.py -k overlay`**: 3 passed.
- **`auth_schema_drift.py`** w kopii wtF z plikami z G (po teście kopię przywróciłem): wszystkie PASS, łącznie z „Better Auth działa kontem goatcash_panel” i „bez DELETE na sesjach test konta panelu pada”. Stos błędu kontroli kontroli kończy się w `internalAdapter.deleteSession`, czyli test pada we właściwym miejscu.
- **Scalona konfiguracja** z `docker compose -f compose.yaml -f compose.login.yaml -f compose.ai.yaml config`:
  - `env_file` się sumuje;
  - `api` ma `PGPASSWORD` (goatcash_api), `GOATCASH_USERS_DATABASE_PASSWORD` i `ANTHROPIC_API_KEY`;
  - `web` ma tylko `PGPASSWORD` panelu, `BETTER_AUTH_*` i `GOOGLE_*`, bez klucza Anthropic;
  - `worker` ma `ANTHROPIC_API_KEY`, bez sekretów Google i Better Auth.
- **Better Auth 1.7.27, plik `plugins/jwt/sign.mjs`:** przy innym sekrecie rzuca „Failed to decrypt private key”. Telemetria Better Auth jest domyślnie wyłączona.
- **pg 8.23.1:** bierze `PGPASSWORD` ze środowiska, gdy adres nie ma hasła.
- **`compose_staging_test.sh`** nie ruszy lokalnie (obrazy z GHCR), więc go nie uruchamiałem.

## Ustalenia

### R1 (krytyczne): `deploy.sh` przestał wczytywać `compose.override.yaml`, bramka G3 padnie

- **Dowód:**
  - `deploy.sh:99` i `:118` wywołują `docker compose -f compose.yaml …`. Przy jawnym `-f` Compose nie dołącza automatycznie `compose.override.yaml`. Sprawdzone: bez `-f` w `config` jest 1 wystąpienie `test-repo`, z `-f compose.yaml` jest 0.
  - `scripts/compose_staging_test.sh:32` montuje repozytorium kopii `/test-repo` właśnie przez `compose.override.yaml`.
  - Obraz Postgresa działa jako `uid=1000(postgres)`, a `mkdir /test-repo` kończy się „Permission denied” (sprawdzone `docker run`).
- **Skutek:**
  - `stanza-create` w pierwszym wdrożeniu testu padnie (G3 `compose-staging` czerwone).
  - Nawet gdyby nie padł, test F-01 (odtworzenie z kopii) straciłby sens.
  - Helper `dc` w teście (bez `-f`) i `deploy.sh` (z `-f`) budują wtedy różne konfiguracje.
- **Poprawka:**
  - Po nakładkach w `deploy.sh` dodać `[ ! -f compose.override.yaml ] || FILES+=(-f compose.override.yaml)`. Na serwerze tego pliku nie ma (rsync `--delete`), więc zachowanie sprzed zmiany wraca 1:1.
  - Zaktualizować asercję `code.count("FILES+=") == 2` w `test_workflows.py`.

### R2 (ważne): wyłączenie przez usunięcie sekcji z SOPS nie działa

- **Dowód:**
  - `goatcash-render-env:74–91` tylko zapisuje pliki sekcji obecnych w SOPS i niczego nie usuwa.
  - `deploy-staging.yml:80` ma `rsync --exclude env/`.
  - Po usunięciu sekcji `google` albo `llm` stary `env/google.env` lub `env/llm.env` zostaje, więc `has_vars` dalej włącza nakładkę.
  - Runbook (`logowanie-i-ai-staging.md:156–161`) obiecuje w logu „wyłączone”, a test (`compose_staging_test.sh`) symuluje wyłączenie przez `rm env/google.env`, czyli nie drogą, którą pójdzie właściciel.
- **Skutek:**
  - Wyłączenie logowania nie zadziała.
  - Przy wycieku klucza Anthropic usunięcie go z SOPS nie zatrzyma użycia; ratuje tylko unieważnienie w konsoli.
- **Poprawka:**
  - W `goatcash-render-env` dodać `OPTIONAL = ("google", "llm")`: dla sekcji nieobecnych w danych `os.unlink(f"{name}.env", dir_fd=env_fd)` z pominięciem `FileNotFoundError`, plus wpis w wypisanej liście.
  - Test jednostkowy render-env z atrapą `sops`.
  - W teście Compose opisać, że `rm` symuluje render-env.

### R3 (ważne): sekret Better Auth może się po cichu zmienić i zepsuć JWKS

- **Dowód:**
  - `deploy.sh:79–87` generuje nowy sekret, gdy pliku brak **albo** gdy wartość nie jest hex.
  - Sekret nie jest w SOPS ani w Bitwardenie.
- **Scenariusze:**
  - (a) Nowy serwer odtworzony z kopii (F-01): `env/` powstaje od zera, a baza z kopii ma wiersze `jwks` zaszyfrowane starym sekretem.
  - (b) Plik uszkodzony albo pusty po awarii zapisu (`private_env` nie robi fsync).
  - (c) Właściciel doda w SOPS sekcję `web-auth` z wartością spoza hex: wtedy nowy sekret powstaje przy **każdym** wdrożeniu.
- **Skutek:**
  - Wszyscy wylogowani.
  - Każde `getToken` rzuca „Failed to decrypt private key”.
  - `daneDlaApi` (`lib/sesja.ts`) łapie wyjątek i zwraca `null`, więc zalogowany jest traktowany jak gość bez żadnego sygnału.
  - Naprawa wymaga ręcznego `DELETE FROM jwks`.
- **Poprawka:**
  - Generować tylko przy braku pliku; plik istniejący, ale zły, ma dawać `exit 1` z komunikatem.
  - Przy nowym sekrecie ustawić flagę i po migracjach (przed `up`) wykonać `DELETE FROM jwks; DELETE FROM session; DELETE FROM verification` z wpisem w logu („sekret Better Auth nowy: klucze JWKS i sesje usunięte”).
  - Dodać to do runbooka odtworzenia z kopii i uprościć wiersz w `rotacja-sekretow.md` (teraz najpierw `deploy`, potem ręczne DELETE; w tym oknie tokeny nie działają).
  - Opcjonalnie: sekret w SOPS (sekcja `web-auth`), skoro render-env i tak to obsługuje.

### R4 (ważne): `web` w sieci `backend` widzi Valkey bez hasła i eksportery

- **Dowód:** `compose.login.yaml` daje `web: networks: [front, backend, egress]`. Sieć `backend` to Valkey (bez uwierzytelnienia), otel-collector (OTLP bez uwierzytelnienia), node-exporter, postgres-exporter i valkey-exporter.
- **Skutek przy przejęciu procesu `web`** (wystawiony do internetu, teraz z wyjściem do internetu):
  - zatrucie cache odpowiedzi API dla wszystkich użytkowników;
  - zerowanie dziennych budżetów LLM i wyłącznika obwodu (koszt ograniczony już tylko limitem u dostawcy);
  - wstrzyknięcie zdarzeń do strumieni;
  - fałszowanie telemetrii.
- Do tej pory `web` nie miał żadnej drogi do backendu, więc to realne poszerzenie.
- **Poprawka (bez kosztu):**
  - W `compose.yaml` sieć `authdb: { internal: true }` i `postgres` w niej na stałe (żeby włączanie i wyłączanie logowania nie odtwarzało bazy).
  - W nakładce `web: networks: [front, authdb, egress]`.
  - Krok w teście Compose: `dc exec -T web node -e "require('net').connect(6379,'valkey').on('connect',()=>process.exit(1)).on('error',()=>process.exit(0))"`.
- **Dodatkowo, opcjonalnie:** `egress` jest wspólną siecią bez `internal`, więc `web` widzi przez nią postgres, ingest i otel-collector. Rozważyć osobną sieć wyjścia tylko dla `web` albo `com.docker.network.bridge.enable_icc: "false"` na `egress` (z testem).

### R5 (ważne, do jawnej decyzji): `api` i `worker` z pełnym wyjściem do internetu w `compose.ai.yaml`

- **Dowód:** `compose.ai.yaml` dodaje `egress` do `api` i `worker`. Odwraca to decyzję z recenzji E6 i E12b („api bez wyjścia do internetu”, `compose.yaml:103–105`), a `api` jest wystawione do internetu i trzyma `ANTHROPIC_API_KEY` oraz hasła dwóch kont bazy.
- **Poprawka bez kosztu:** mały kontener proxy wyjścia z listą dozwoloną `api.anthropic.com`, w nowej sieci `internal` z `api` i `worker`, plus `HTTPS_PROXY` w nakładce. SDK `anthropic` (httpx, `trust_env`) to respektuje. Analogicznie dla `web`: `oauth2.googleapis.com` i `www.googleapis.com`.
- **Jeśli zostaje pełne `egress`:** zapisać decyzję w ADR-0009 „Zmiany” jako decyzję asystenta (zgoda ogólna 07.12.2026), z uzasadnieniem i ryzykiem: exfiltracja po RCE, SSRF.

### R6 (ważne): limit kosztu niezgodny z zasadą „≤ 10 USD łącznie”

- **Dowód:**
  - `CLAUDE.md` pkt 10 i ADR-0009:19 mówią o „najwyżej 10 USD **łącznie**”.
  - Runbook (`:28–38`, `:67`) ustawia spend limit **10 USD miesięcznie** przy budżecie ok. 9 USD/mies.
  - Po około 5 tygodniach suma przekroczy 10 USD.
- **Poprawka:**
  - W runbooku: kredyty prepaid za 10 USD z wyłączonym auto-reload (twardy limit łączny) albo jawna decyzja właściciela.
  - Dla `llm-eval` osobny klucz (np. `goatcash-llm-eval`) zamiast tego samego, który jest na serwerze: niezależne unieważnienie, wyciek z GitHub Environment nie uderza w serwer.

### R7 (drobne): `has_vars` sprawdza tylko „niepuste”

- **Dowód:** `deploy.sh:91–98`. Wartość z samych spacji przechodzi; Compose obcina ją do pustej, więc nakładka poszerza sieci, a logowanie i tak jest wyłączone, a API dostaje 503 z JWKS.
- `head -n 1` bierze pierwsze wystąpienie, a Compose ostatnie. Z render-env (dict z JSON) duplikatów nie będzie; dotyczy tylko ręcznej edycji.
- Inna sekcja SOPS nie ma wpływu, bo nazwy plików są stałe.
- **Poprawka:** formaty zamiast niepustości, np. `^[0-9]+-[a-z0-9]+\.apps\.googleusercontent\.com$`, `^GOCSPX-[A-Za-z0-9_-]+$`, `^sk-ant-[A-Za-z0-9_-]+$`. Ten sam test formatu (wypisujący tylko wartość logiczną) dodać do komendy sprawdzającej w runbooku (krok 3).

### R8 (drobne): ręczne komendy `docker compose` gubią nakładki

- **Dowód:** `odtworzenie-z-kopii.md` (PITR) używa `docker compose up -d --wait` bez `-f`. Po PITR panel i API wracają bez logowania (503, bezpiecznie, ale po cichu) aż do kolejnego wdrożenia. Podobnie `docker compose run` w `ml-report.yml` i `agents-report.yml`.
- **Poprawka:** `deploy.sh` po udanym wdrożeniu i rollbacku zapisuje atomowo `.env` z `COMPOSE_FILE=compose.yaml:compose.login.yaml[:compose.ai.yaml]` (w rsync `--exclude .env`), albo plik `.compose-files` używany w runbookach.

### R9 (drobne): testy dowodzą deklarowanego, ale z lukami

1. Kontrola kontroli w `auth_schema_drift.py` jest wiarygodna. Lepiej jednak sprawdzić powód porażki (`"permission denied for table session"` w wyjściu), a nie samo „nie przeszło”.
2. `auth.panel-db.test.ts` woła `internalAdapter`, a nie prawdziwą ścieżkę `/callback/google` (`findOAuthUser`, `linkAccount`). Uprawnienia są na całych tabelach, więc ryzyko jest małe; warto to dopisać w komentarzu.
3. Brakujące testy:
   - **render-env:** wyłączenie po usunięciu sekcji (R2);
   - **AI w teście Compose:** z `llm.env` `api` i `worker` mają `egress` i klucz; bez niego nie. `web` nigdy nie ma `ANTHROPIC_API_KEY`, a `api` nigdy nie ma `BETTER_AUTH_SECRET` ani `GOOGLE_CLIENT_SECRET` (`docker inspect`);
   - **`api` faktycznie loguje się kontem goatcash_users:** `/v1/me` bez tokena kończy się 401 przed dotknięciem bazy, więc przekazanie `GOATCASH_USERS_DATABASE_PASSWORD` nie jest sprawdzone. Proponuję `dc exec -T api python -c "import os,psycopg; psycopg.connect(os.environ['GOATCASH_USERS_DATABASE_URL'], password=os.environ['GOATCASH_USERS_DATABASE_PASSWORD']).close()"`;
   - **brak sekretów w logach:** `! grep -F "<wartość>" deploy*.log` dla haseł, sekretu Better Auth i atrapy Google;
   - **R4:** `web` nie łączy się z Valkey;
   - **R3:** nowy sekret przy istniejących `jwks` czyści klucze;
   - **R7:** wartości ze spacji albo tylko `GOOGLE_CLIENT_ID` dają wyłączone logowanie.
4. `test_panel_role_db.py`: dodać negatywne `SELECT * FROM two_factor` i `passkey`. Asercja skryptu i tak to łapie, ale test byłby jawny.

### R10 (drobne): UPDATE na całych tabelach `user` i `account`

- **Przez HTTP nie da się przejąć konta:** `route.ts` przepuszcza tylko `callback/google` i `jwks`; `update-user` i `change-email` dają 404.
- **Na poziomie bazy zawężenie kolumn niewiele daje:** przejęty `web` ma `BETTER_AUTH_SECRET` i INSERT na `session`, więc i tak sfałszuje sesję dowolnego użytkownika.
- **Obrona w głąb (opcjonalnie):** rozszerzyć regex kolumn skryptu do camelCase (GRANT i tak używa `quote_ident`) i zabrać UPDATE `account."userId"`, `"accountId"`, `"providerId"` oraz `user.id`.
- **DELETE na `session` i `verification` jest potrzebne:** wylogowanie, wygasłe sesje, zużycie stanu OAuth.
- **Lista jest minimalna:** `jwks` ma tylko SELECT i INSERT, bo rotacja nie jest skonfigurowana.
- **Asercje skryptu nie otworzyły furtki:** wyjątek DELETE zależy od `goatcash.account`, które pochodzi z `KIND` sprawdzanego w `case`. Listy są stałe w skrypcie, a `ingest` i `worker` z DELETE dalej są odrzucane.
- **Poza diffem:** przy jednym dostawcy rozważyć `account.accountLinking.enabled: false`. Inaczej nowe konto Google z tym samym e-mailem (np. adres Workspace przydzielony ponownie innej osobie) zostanie dołączone do istniejącego użytkownika.

### R11 (drobne): proces `api` trzyma hasła dwóch kont

- Proces ma `PGPASSWORD` (goatcash_api) i `GOATCASH_USERS_DATABASE_PASSWORD`. Rozdział chroni przed wstrzyknięciem SQL w zapytaniach rynkowych, nie przed przejęciem procesu.
- Komentarz `ensure-writer-role.sh:16–20` („przejęcie zapytań rynkowych nie daje dostępu do danych kont”) warto doprecyzować w tym duchu.
- Brak hasła users nie spada na hasło goatcash_api w sposób, który by zadziałał: libpq wziąłby `PGPASSWORD` konta api, a logowanie goatcash_users się nie uda, więc błąd zamyka dostęp.

### R12 (drobne): obsługa plików i sekretów w `deploy.sh`

- **Wycieki:** w zwykłym przebiegu sekret nie trafia do logu ani do `ps`. `printf` to wbudowana komenda, `sed` tylko czyta, wyjście `openssl rand` idzie do zmiennej, a `echo` wypisuje same nazwy. Pod `bash -x` wartości byłyby widoczne (tak samo jak w istniejącym `db_secret`); można to dopisać w komentarzu.
- **`private_env`:** zapis atomowy (`rm` pliku tymczasowego, `umask 077` w podpowłoce, `mv` w tym samym katalogu), tryb 600. Brak fsync: patrz R3(b).
- **Zastrzeżone nazwy sekcji:** render-env powinien odrzucać w SOPS sekcje `web-auth`, `api-users` i `*-db` z wartością spoza hex, albo `deploy.sh` powinien przerywać, zamiast generować na nowo.

### R13 (drobne): runbook `logowanie-i-ai-staging.md`

- **Poprawne:** callback `https://app.goatcash.app/api/auth/callback/google` zgadza się z `basePath` `/api/auth` i `TRASY_HTTP`; zakresy `openid email profile` (niewrażliwe, tryb Testing wystarcza); komenda sprawdzająca SOPS wypisuje tylko nazwy kluczy i wartość logiczną (wyjątki też nie zawierają wartości); `gh secret set … --env staging` pyta interaktywnie z ukrytym wejściem, więc nic nie zostaje w historii powłoki.
- **CSP:** `GOOGLE_CLIENT_ID` nie jest potrzebny; `form-action` już ma `https://accounts.google.com` (`proxy.ts`, `lib/oidc.ts:28`).
- **Do poprawy:**
  - wyłączanie (R2);
  - koszt (R6);
  - osobny klucz dla `llm-eval` (R6);
  - etykieta PR `E12` dla sekretów G6p2 i G10p: warto zweryfikować, czy to właściwa etykieta etapu.

## Odpowiedzi na pozostałe pytania

- **Kolejność kroków w `deploy.sh`:** poprawna. Sekrety powstają przed bazą, konta users i panel zakładane są po `migrate` i przed `up`; jedna transakcja `psql -1` nie daje okna bez uprawnień.
- **Pierwsze wdrożenie po zmianie na istniejącym serwerze:** poprawne. `db_secret` tworzy `users-db.env` i `panel-db.env`, `ensure-writer-role.sh` zakłada konta, a `api-users.env` powstaje z `users-db.env`. Logowanie zostaje wyłączone, dopóki nie ma `google.env`.
- **Rollback z nakładkami:** działa. `FILES` jest globalne, a nakładki nie zależą od obrazu, więc poprzednie obrazy ignorują nowe zmienne. Zastrzeżenie: R1.
- **Sekrety we właściwych usługach:** sprawdzone na scalonej konfiguracji (pierwsza sekcja). `PGPASSWORD` w `web` to tylko hasło panelu; `ANTHROPIC_API_KEY` tylko w `api` i `worker`. Sekrety Google i Better Auth są tylko w `web`.

## Werdykt

**Akceptuję po poprawkach.** Przed scaleniem obowiązkowo R1–R4, a dla R5 i R6 poprawka albo jawna decyzja zapisana w ADR-0009 „Zmiany” i w runbooku. R7–R13 można zrobić w tym PR albo jako zgłoszenia `tech-debt`.

W repozytorium G nic nie zmieniłem. W kopii wtF tymczasowo podmieniłem 3 pliki do uruchomienia `auth_schema_drift.py`, potem przywróciłem oryginały i usunąłem dodany plik testu (`git status` jak przed testem).

## Rozstrzygnięcia (asystent, 07.12.2026)

Decyzje asystenta, zgoda ogólna właściciela 07.12.2026. Wszystkie ustalenia obowiązkowe (R1–R4)
naprawione; R5 i R6 poprawione i zapisane jawnie w ADR-0009 „Zmiany” (wdrożenie logowania i AI).

| Ustalenie                              | Rozstrzygnięcie                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                     | Gdzie                                                                           |
| -------------------------------------- | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ------------------------------------------------------------------------------- |
| R1 (krytyczne) override                | naprawione: `compose.override.yaml` dołączany jawnie po nakładkach (`[ ! -f … ] \|\| FILES+=…`); test liczy 3 `FILES+=` i kolejność                                                                                                                                                                                                                                                                                                                                                                                                 | `deploy.sh`, `test_workflows.py`                                                |
| R2 wyłączanie przez SOPS               | naprawione: `goatcash-render-env` usuwa `google.env`/`llm.env`, gdy sekcji brak (`OPTIONAL`), z wpisem w wyjściu; test z atrapą `sops`; w teście Compose `rm` opisany jako symulacja render-env; runbook: jednorazowe `ansible-staging.yml` przed pierwszym wyłączaniem                                                                                                                                                                                                                                                             | `goatcash-render-env`, `test_render_env.py`, `compose_staging_test.sh`, runbook |
| R3 sekret Better Auth                  | naprawione: nowy sekret tylko przy braku pliku; plik w złym formacie = `exit 1` z instrukcją; przy nowym sekrecie po migracjach `DELETE FROM jwks/session/verification` w jednej transakcji z wpisem w logu; test Compose: zły plik zatrzymuje wdrożenie, rotacja daje nowy klucz JWKS; `rotacja-sekretow.md` uproszczony, `wymiana-serwera.md` opisuje wylogowanie po odtworzeniu. Sekret w SOPS (opcja): nie, bo musiałby trafić do Bitwardena i SOPS przez właściciela, a odtworzenie bez niego kosztuje tylko ponowne logowanie | `deploy.sh`, testy, runbooki                                                    |
| R4 `web` w `backend`                   | naprawione: sieć `authdb` (`internal`, tylko Postgres na stałe) zamiast `backend`; własna sieć wyjścia `web-egress` zamiast wspólnego `egress` (opcja dodatkowa recenzenta); test Compose: `web` nie łączy się z Valkey ani kolektorem, sieci dokładnie `authdb front web-egress`                                                                                                                                                                                                                                                   | `compose.yaml`, `compose.login.yaml`, testy                                     |
| R5 wyjście `api`/`worker`              | częściowo: własna sieć `ai-egress` (bez widoczności Postgresa, ingest i kolektora przez wspólny `egress`); bez proxy z listą hostów, decyzja z uzasadnieniem i ryzykiem w ADR-0009 „Zmiany” (proxy w ścieżce produktu)                                                                                                                                                                                                                                                                                                              | `compose.ai.yaml`, ADR-0009                                                     |
| R6 koszt łączny                        | naprawione: runbook wymaga kredytów przedpłaconych 10 USD bez auto-reload (twardy limit łączny; zakup opisany jako płatność właściciela), miesięczny limit workspace jako drugi bezpiecznik; osobny klucz `goatcash-llm-eval` unieważniany po przebiegu (z `gh secret delete`); ADR-0009 „Zmiany”                                                                                                                                                                                                                                   | runbook, ADR-0009, `rotacja-sekretow.md`                                        |
| R7 formaty                             | naprawione: `has_format` z formatami Google i Anthropic (ostatnie wystąpienie, jak Compose); test Compose: połowa sekretów Google i zły klucz = wyłączone; komenda sprawdzająca w runbooku (krok 3) wypisuje zgodność z formatem                                                                                                                                                                                                                                                                                                    | `deploy.sh`, testy, runbook                                                     |
| R8 ręczne komendy                      | naprawione: `.env` z `COMPOSE_FILE` zapisywany atomowo zaraz po ustaleniu listy (przed `ensure-*.sh` i każdym `compose`, więc także przy rollbacku), rsync `--exclude .env`; test Compose sprawdza treść `.env`                                                                                                                                                                                                                                                                                                                     | `deploy.sh`, `deploy-staging.yml`, testy                                        |
| R9 testy                               | dodane: przyczyna porażki kontroli kontroli („permission denied for table session”), `two_factor` i `passkey` w `test_panel_role_db.py`, test render-env, w teście Compose: AI (sieci i klucz tylko w `api`/`worker`), sekrety tylko we właściwych usługach (`docker inspect`), połączenie `api` kontem `goatcash_users`, brak sekretów w `deploy*.log`, `web` bez Valkey, rotacja sekretu, złe formaty; komentarz o `internalAdapter` w `auth.panel-db.test.ts`                                                                    | testy                                                                           |
| R10 UPDATE całych tabel, łączenie kont | zgłoszenie `tech-debt` [#230](https://github.com/MiloszPiekarski/crypto_inteligence_app/issues/230) (obrona w głąb; wymaga testu e2e i osobnej recenzji logowania)                                                                                                                                                                                                                                                                                                                                                                  | —                                                                               |
| R11 hasła dwóch kont w `api`           | komentarz doprecyzowany (rozdział chroni przed wstrzyknięciem SQL, nie przed przejęciem procesu)                                                                                                                                                                                                                                                                                                                                                                                                                                    | `ensure-writer-role.sh`                                                         |
| R12 pliki i sekrety                    | `web-auth.env` w złym formacie przerywa wdrożenie (R3); hasła kont bazy w złym formacie są generowane na nowo bez szkody, bo `ensure-*-role.sh` ustawia hasło przy każdym wdrożeniu                                                                                                                                                                                                                                                                                                                                                 | `deploy.sh`                                                                     |
| R13 runbook                            | naprawione: wyłączanie (R2), koszt i osobny klucz (R6), logi przez `.env` (R8). Etykieta `E12` zostaje: sekrety włączają nakładki wdrożenia panelu (E12), a bramki G6p2 i G10p są w tym samym wdrożeniu                                                                                                                                                                                                                                                                                                                             | runbook                                                                         |

Dowody lokalne po poprawkach: `test_workflows.py` 43 passed, `test_render_env.py` 7 passed,
`test_panel_role_db.py` 16 passed (Docker), `auth_schema_drift.py` wszystkie PASS (z kontrolą
przyczyny), shellcheck bez uwag. Test Compose G3 (`compose_staging_test.sh`) wymaga obrazów z
GHCR, więc jego dowodem jest job `compose-staging` w CI PR.
