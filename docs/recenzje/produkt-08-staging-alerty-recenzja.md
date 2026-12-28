# Recenzja: włączanie alertów E13 na stagingu (commit 922bd468, gałąź `claude/E13-staging`)

Niezależny recenzent (osobny agent), 23.12.2026. Zakres: `git show 922bd468` względem
`origin/main` (11 plików: `deploy.sh`, `goatcash-render-env`, `compose.alerts.yaml`,
`compose.alerts-mail.yaml`, `compose.yaml`, `channels.py`, runbook `alerty-staging.md`, testy).
Recenzja obowiązkowa (tryb ścieżki produktu, pkt 5: sekrety i uprawnienia).

## Co sprawdzono

- Odczyt diffu i kodu wokół: `db_secret`, `private_env`, `has_format`, `rollback`,
  `ensure-writer-role.sh alerts` (lista uprawnień), `alerts_job_from_env` (job.py),
  `push_key` (http_api/alerts.py), `push_endpoint_ok` i `_NoRedirect` (channels.py),
  `goatcash-render-env` (OPTIONAL, odrzucanie wartości wielolinijkowych).
- `set -x` / `xtrace`: brak w `infra/compose/staging/*.sh` i w `deploy-staging.yml`.
- Scalona konfiguracja Compose (`docker compose config` z atrapami plików env, w katalogu
  tymczasowym): `compose.yaml + login + mail + telegram + alerts + alerts-mail` daje workerowi
  sieci `backend`, `telegram-egress`, `alerts-egress` (scalanie list sieci jako sumy działa),
  `alerts-egress` ma tylko usługę `worker`; api ma `backend`, `front`; wartość base64 z `+/=`
  z pliku env przechodzi bez zmian.
- Testy: `uv run pytest --no-cov -q scripts/tests/test_workflows.py scripts/tests/test_render_env.py services/platform/tests/alerts/test_alerts_delivery.py`
  → 131 passed.

## Podsumowanie

Zmiana jest zgodna z istniejącymi wzorcami (`compose.telegram.yaml`, `compose.mail.yaml`,
`compose.login.yaml` i ich bloki w `deploy.sh`) i nie znalazłem w niej wycieku sekretu ani
błędu, który trzeba poprawić przed scaleniem:

- hasło `goatcash_alerts` jest hex (48 znaków, `openssl rand -hex 24`), więc URL
  `postgresql://goatcash_alerts:<hex>@postgres:5432/postgres` nie wymaga kodowania; trafia do
  `env/worker-alerts.env` przez `private_env` (umask 077, zapis atomowy), przez funkcję
  powłoki i wbudowane `printf`, więc nie pojawia się w argumentach procesów; `ALERTS_PASS`
  jest usuwany; komunikaty w logu nie zawierają wartości;
- bez sekcji `alerts` (albo bez logowania, albo z `GOATCASH_ALERTS_ENABLED` innym niż `1`)
  blok jest no-opem: brak nakładek, brak `env/alerts-db.env` i `env/worker-alerts.env`, brak
  wywołania `ensure-writer-role.sh alerts`; usunięcie sekcji usuwa `env/alerts.env`
  (render-env, OPTIONAL), więc kolejne wdrożenie wyłącza nakładki;
- konto powstaje po migracjach (`ensure-writer-role.sh alerts` po `migrate`), worker startuje
  dopiero w końcowym `up`;
- `alerts-egress` nie łączy usług (tylko worker); adresy push są ograniczone listą znanych
  usług, bez przekierowań, więc nowe wyjście workera nie otwiera SSRF do sieci `backend`;
- `load_vapid_key` nie umieszcza wartości klucza w wyjątkach ani w logach, a zły klucz nie
  zatrzymuje workera.

Uwagi niżej dotyczą obrony w głąb, sprzątania po wyłączeniu, spójności runbooka i siły testów.

## Ustalenia

Brak ustaleń W (wymaganych do poprawy).

### U1. Prywatny klucz VAPID w kontenerze api, który potrzebuje tylko klucza publicznego

- Plik: `infra/compose/staging/compose.alerts.yaml:20` (`api: env_file: [./env/alerts.env]`),
  `services/platform/src/goatcash/http_api/alerts.py:336-350`.
- Problem: api (usługa wystawiona do internetu przez Caddy) dostaje cały `env/alerts.env`,
  w tym `GOATCASH_VAPID_PRIVATE_KEY`, tylko po to, żeby wyliczyć klucz publiczny. Takie
  rozwiązanie jest zgodne z decyzją „pary nie da się rozjechać”, ale klucz prywatny jest w
  dwóch procesach zamiast w jednym.
- Scenariusz nadużycia: ktoś, kto odczyta środowisko procesu api (np. przez błąd ujawniający
  `os.environ`, zrzut diagnostyczny albo `docker inspect` po przejęciu konta `deploy`), może
  podpisywać żądania VAPID i wysyłać puste powiadomienia push na endpointy subskrybentów
  (endpointy api czyta kontem `goatcash_users`). Skutek jest ograniczony, bo push nie ma
  treści (service worker pobiera ją ze skrzynki), a przejęte api i tak widzi dane kont.
- Poprawka (opcjonalna): liczyć klucz publiczny w `deploy.sh` (np.
  `openssl ec -inform DER -pubout -conv_form uncompressed` albo jednorazowy kontener
  z `vapid_public_key`) i dawać api tylko `GOATCASH_VAPID_PUBLIC_KEY` w osobnym pliku
  `env/api-alerts.env`; albo zapisać tę akceptację ryzyka jawnie w nagłówku nakładki.

### U2. Konto `goatcash_alerts` i pliki z hasłem zostają po wyłączeniu

- Plik: `infra/compose/staging/deploy.sh:148-166` i `:322`.
- Problem: po usunięciu sekcji `alerts` nakładka znika, ale `env/alerts-db.env`
  i `env/worker-alerts.env` (z hasłem w URL) zostają na serwerze, a rola `goatcash_alerts`
  ma nadal LOGIN i uprawnienia (m.in. SELECT na `notification_channels`: adresy e-mail,
  endpointy push, czaty Telegrama). Runbook (sekcja 4) mówi tylko, że dane alertów zostają.
- Scenariusz nadużycia: proces z dostępem do sieci `backend` i do pliku na serwerze (albo
  hasło skopiowane wcześniej) loguje się kontem, którego właściciel uważa za wyłączone.
  Wymaga to już dużego dostępu (pliki 600 użytkownika `deploy`), więc ryzyko jest niskie.
- Poprawka: w gałęzi `else` przy istniejącej roli `ALTER ROLE goatcash_alerts NOLOGIN`
  (po migracjach, jak `ensure-writer-role.sh`) i `rm -f env/worker-alerts.env`; albo dopisać
  ten krok do sekcji „Wyłączenie” runbooka.

### U3. Worker skupia więcej sekretów i ma kolejne wyjście do internetu

- Plik: `infra/compose/staging/compose.alerts-mail.yaml:7`, `compose.alerts.yaml:17-18`.
- Problem: przy pełnej konfiguracji worker ma klucz Resend (ten sam co panel, pełna wysyłka),
  token bota Telegrama, klucz VAPID, sekret linków wypisania, hasła dwóch kont bazy i dwie
  sieci wyjścia bez ograniczenia hosta. To świadoma decyzja (zadanie alertów w procesie
  worker), ale cały kod workera (cechy, ML, sygnały) ma teraz te same sekrety i internet.
- Scenariusz nadużycia: błąd w dowolnej części workera (np. w ładowaniu artefaktu) daje
  wysyłkę poczty z domeny GoatCash i powiadomień do użytkowników.
- Poprawka (ścieżka produktu): osobny klucz Resend dla alertów ograniczony do domeny
  i tylko do wysyłki; docelowo osobny proces/usługa `alerts` albo proxy wyjścia z listą
  hostów (tak jak zapisano dla `ai-egress` i `telegram-egress`). Na teraz wystarczy jawny
  zapis w nagłówku nakładki.

### U4. Gałąź PEM w `load_vapid_key` nie owija `UnsupportedAlgorithm`; api zwraca wtedy 500

- Plik: `services/platform/src/goatcash/alerts/_impl/channels.py:237-238`,
  `services/platform/src/goatcash/http_api/alerts.py:346`.
- Problem: dla DER wszystkie błędy są zamieniane na `ValueError("klucz VAPID: …")`, a dla PEM
  wyjątki `cryptography` przechodzą bez zmian. Worker łapie `UnsupportedAlgorithm`
  (`senders_from_env`), ale `push_key` w api łapie tylko `ValueError, TypeError`.
- Scenariusz nadużycia: brak nadużycia przez użytkownika (klucz pochodzi z SOPS); PEM klucza
  o nieobsługiwanym algorytmie daje 500 zamiast 503 przy każdym żądaniu `push-key`. Wartość
  klucza nie wycieka (komunikaty `cryptography` jej nie zawierają).
- Poprawka: w gałęzi PEM ten sam `try/except (ValueError, TypeError, UnsupportedAlgorithm)`
  z `raise ValueError("klucz VAPID: niepoprawny PEM") from exc`; test z PEM klucza Ed25519
  (sprawdza dziś tylko `isinstance`) i z zaszyfrowanym PEM (TypeError).

### U5. Runbook: nazwa bota i sprawdzenie `push-key`

- Plik: `docs/runbooks/alerty-staging.md:56` i `:75`.
- Problem: (a) przykład `GOATCASH_TELEGRAM_BOT_USERNAME: goatcash_alerts_bot` sugeruje
  osobnego bota, a tabela mówi, że kanał Telegram używa tego samego bota (token z sekcji
  `telegram`); zła nazwa da w panelu link do cudzego bota, a kody powiązania nie dojdą;
  (b) sprawdzenie `GET /v1/alerts/push-key` „z tokenem” wykonuje według runbooka asystent,
  który nie ma tokena użytkownika (i nie powinien go dostać w czacie).
- Scenariusz nadużycia: (a) jeśli nazwa `goatcash_alerts_bot` należy do kogoś obcego,
  użytkownicy wysyłają kody powiązania obcemu botowi (kod jest jednorazowy i krótkotrwały,
  ale to wyciek do strony trzeciej).
- Poprawka: w YAML `GOATCASH_TELEGRAM_BOT_USERNAME: <nazwa bota z sekcji telegram, bez @>`
  i zdanie „ten sam bot co `telegram.GOATCASH_TELEGRAM_BOT_TOKEN`”; sprawdzenie `push-key`
  przypisać właścicielowi (zalogowany panel: włączenie Web Push w zakładce Alerty) albo opisać
  bez tokena (np. 401 bez tokena potwierdza tylko trasę).

### U6. Runbook: schowek i sprawdzenie klucza VAPID

- Plik: `docs/runbooks/alerty-staging.md:28-36` i `:63`.
- Problem: komendy nie wypisują sekretów na ekran ani do historii (wartości tylko w potoku),
  i są poprawne na macOS (LibreSSL `openssl ecparam`/`pkcs8 -topk8 -nocrypt -outform DER`,
  BSD `base64` bez zawijania, `tr -d '\n'`, `pbcopy`). Dwie drobne luki: sekret zostaje
  w schowku (Universal Clipboard, menedżery historii schowka), a komenda sprawdzająca
  potwierdza tylko „base64 dłuższe niż 60 bajtów”, nie że to klucz EC P-256 (zły klucz
  wyjdzie dopiero jako ostrzeżenie w logu workera i 503 `push-key`).
- Poprawka: po wklejeniu do Bitwardena `pbcopy </dev/null`; w komendzie sprawdzającej
  zamiast długości `openssl`-owe sprawdzenie lokalne (np. `... | base64 -d | openssl pkey
  -inform DER -noout -text | grep -c prime256v1`, bez wypisywania klucza) albo opis, że
  poprawność klucza potwierdza krok 3.

### U7. Testy `deploy.sh` są tekstowe; łatwo je obejść

- Plik: `scripts/tests/test_workflows.py:1013-1040`.
- Problem: `test_deploy_enables_alerts_only_with_login_flag_and_secret` sprawdza dokładny
  tekst bloku i kolejność wierszy, nie zachowanie. Nie wykryje np. dopisanego
  `echo "$ALERTS_PASS"`, `printf` hasła do logu, zmiany trybu pliku (`private_env` bez umask),
  ani tego, że w gałęzi `else` ktoś doda tworzenie pliku. Test nakładek
  (`test_alerts_overlays_are_minimal`) jest dobry (pełna równość słowników i brak
  `alerts-egress` w innych usługach compose.yaml), ale nie sprawdza scalonej konfiguracji.
  Test `load_vapid_key` nie sprawdza, że wartość klucza nie trafia do logu (caplog).
- Jak obejść: każda zmiana poza dokładnie dopasowanym fragmentem (wiersze 152-157 zostają,
  coś dopisane obok) przechodzi.
- Poprawka: test behawioralny bloku w bash (wyciąć funkcje `db_secret`, `private_env`,
  `has_format` i blok alertów do skryptu w `tmp_path` z atrapą `openssl`, uruchomić z/bez
  `env/alerts.env` i bez `compose.login.yaml`, sprawdzić: brak plików przy wyłączeniu, tryb
  600 przy włączeniu, brak hasła w stdout/stderr); w `test_alerts_delivery.py` `caplog`
  z asercją, że ostrzeżenie o złym kluczu nie zawiera wejścia; ogólna asercja w
  `test_workflows.py`, że żadna linia `echo`/`printf` w `deploy.sh` poza `private_env`
  i `db_secret` nie zawiera `PASS` ani `SECRET`.

### U8. Drobne: flaga i sekret sprawdzane tylko w `deploy.sh`

- Plik: `infra/compose/staging/deploy.sh:150-151`.
- Problem: regex sekretu wypisania (`^[A-Za-z0-9_-]{32,}$`) i flagi (`^1$`) jest w porządku
  i zgodny z workerem (`== "1"`) oraz z Compose (ostatnie wystąpienie, brak `$` i spacji, więc
  bez interpolacji i komentarzy w `env_file`). Same aplikacje (api, worker) nie wymuszają
  minimalnej długości sekretu, więc przy ręcznym uruchomieniu poza `deploy.sh` krótszy sekret
  przeszedłby.
- Poprawka (opcjonalna): ta sama reguła długości w `unsubscribe_links`/routerze (503 przy
  sekrecie krótszym niż 32 znaki).

## Werdykt

**Akceptacja bez ustaleń wymaganych (0 × W, 8 × U).** Zmiana może być scalona po zielonym
CI. Zalecane przed włączeniem sekcji `alerts` na stagingu: U5 (nazwa bota w runbooku) i U4
(500 w `push-key`); U1–U3 zapisać jawnie jako akceptację ryzyka albo dług techniczny;
U6–U8 według uznania.

## Odpowiedź autora (rozmowa 08, 23.12.2026)

Decyzje asystenta, zgoda ogólna właściciela 16.12.2026:

- **U4 poprawione:** `load_vapid_key` zamienia błędy PEM (także `UnsupportedAlgorithm`) na
  `ValueError`, więc `push-key` daje 503, a nie 500; test z uszkodzonym PEM w
  `test_vapid_key_in_one_line_base64_der_equals_pem`.
- **U5 poprawione:** runbook nie podaje przykładowej nazwy bota; nazwa musi należeć do bota
  tokenu z sekcji `telegram`. Sprawdzenie Web Push opisane jako krok właściciela w panelu.
- **U6 poprawione częściowo:** runbook czyści schowek (`pbcopy </dev/null`). Sprawdzenie, że
  klucz jest P-256, robi API przy pierwszym `push-key` (503 przy złym kluczu, bez wycieku
  wartości); osobnego kroku z odszyfrowaniem klucza lokalnie nie dodaję.
- **U2 poprawione w runbooku:** zamknięcie konta po wyłączeniu (`rm` plików i
  `ALTER ROLE … NOLOGIN`); ponowne włączenie nadaje LOGIN i nowe hasło
  (`ensure-writer-role.sh`). Automatu w `deploy.sh` nie dodaję: wyłączenie alertów ma zostawić
  dane i konto do szybkiego powrotu.
- **U1 akceptacja ryzyka:** api dostaje prywatny klucz VAPID, żeby klucz publiczny zawsze
  pochodził z tego samego klucza co podpis workera (brak rozjazdu pary). API nie wysyła push
  i nie loguje wartości; klucz VAPID daje tylko możliwość wysłania pustego push do
  subskrybentów (bez treści, D2). Alternatywa (klucz publiczny liczony w `deploy.sh`) do
  rozważenia przy E16.
- **U3 dług techniczny:** jeden worker z kluczami kanałów i wyjściem do internetu; osobny
  proces wysyłki albo proxy wyjścia z listą hostów w ścieżce produktu (E16, razem z
  `telegram-egress` i `ai-egress`, które mają ten sam układ).
- **U7 dług techniczny:** testy `deploy.sh` są tekstowe jak dla pozostałych nakładek; test
  zachowania bloku w bashu w osobnym PR (dotyczy wszystkich bloków nakładek).
- **U8 bez zmian:** minimalną długość sekretu wypisania sprawdza też aplikacja
  (`UNSUBSCRIBE_MIN_SECRET` w `userstore.py`: krótszy sekret = wypisanie wyłączone, 503).
