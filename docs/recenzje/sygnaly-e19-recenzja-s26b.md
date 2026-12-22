# Niezależna recenzja PR #453 (`claude/E19-S26b-dziennik-kwartalny`, S26b)

Recenzowany commit: gałąź `origin/claude/E19-S26b-dziennik-kwartalny` (aktualna względem `main`,
`cd9bd554`). Uruchomione lokalnie: `tests/api/test_api_quarterly_ledger.py`,
`tests/signals/test_signals_quarterly_ledger_db.py`, `tests/migrations/test_migration_0026.py`,
`tests/marketdata/test_writer_role_script.py` (z markerem `migration`, Docker): 136 passed.
Do tego własne sprawdzenia recenzenta (pliki w katalogu roboczym recenzenta, nie w repo):
`test_exit_candle.py` (ingest a świeca wyjścia) i `test_worker_role.py` (wyzwalacz przy koncie
bez superużytkownika, z uprawnieniami jak `goatcash_worker`): wszystkie potwierdzają opisane
niżej zachowanie.

Wzór wyniku sprawdzony ręcznie: (S_wyj − S_wej + F_wej − F_wyj)/S_wej − koszt, czyli długi spot
plus krótki kontrakt; znaki są poprawne. Przykład z testu: (110 000 − 100 000 + 103 000 − 110 050)/100 000
= 0,0295, minus 0,0027 = 0,0268 ✔. Przykład z testu bazy: 59/3000 − 0,0027 = 0,016967 ✔.

---

## K1 (krytyczne): świeca wyjścia nigdy nie trafia do bazy, więc każdy wpis kończy jako `void`

- **Plik:linia:** `services/platform/src/goatcash/signals/_impl/quarterly_ledger.py:207-212`
  (`exit_row`: `f.ts = expiry − 1 h`) w zestawieniu z
  `services/platform/src/goatcash/marketdata/_impl/quarterly.py:97` i `:189`
  (`if expiry <= open_ms + HOUR_MS: continue`), `:78` (`status == "TRADING"`), `:158`
  (`"expired": "false"`) i `:222` (`state != "open"` → brak oferty kupna → wiersz pominięty).
- **Opis:** rozliczenie szuka w `futures_basis` świecy 07:00–08:00 (ts = wygaśnięcie − 1 h).
  Ingest celowo pomija dokładnie tę świecę: przy przebiegu o 08:0x `open_ms` = 07:00, więc
  `expiry (08:00) <= open_ms + 1 h (08:00)` daje `continue`. Ostatnia świeca, jaką ingest
  zapisuje, to 06:00–07:00. Na Deribit przeszkód jest więcej: po wygaśnięciu instrument znika
  z `get_instruments(expired=false)`, a `ticker.state` przestaje być `open`, więc `_bid` zwraca
  None i wiersz i tak by odpadł. Na Binance po dostawie kontrakt najpewniej nie ma już statusu
  `TRADING` (do sprawdzenia na żywym API).
- **Dowód:** `checks/test_exit_candle.py` symuluje ingest co godzinę od wygaśnięcia − 3 h do
  wygaśnięcia + 3 h, w najkorzystniejszym dla PR wariancie (kontrakt dalej `TRADING`, ticker
  `open`). Wynik dla Binance i Deribit: ostatnia zapisana świeca to 06:00, świeca 07:00 nie pojawia
  się nigdy. Testy w PR przechodzą tylko dlatego, że wiersz wyjścia wstawiają ręcznie
  (`test_signals_quarterly_ledger_db.py:66-68`, `InMemoryQuarterlyLedger([exit_row])`).
  Nie ma testu całości ingest → dziennik.
- **Scenariusz awarii:** sygnał na `BTCUSDT_270326` zapisany dziś; 26.03.2027 o 08:00 kontrakt
  wygasa; przez 48 h `exit_row` zwraca None; 28.03 o 08:00 wpis dostaje `void`, a wyzwalacz
  zamraża go na zawsze (po poprawce nie da się go już rozliczyć). Panel pokaże wtedy „brak cen po
  wygaśnięciu” dla 100% wpisów, a Telegram wyśle „nierozliczony”. Obietnica F2 („każdy rozliczony
  publicznie”) jest niespełniona, a nota API/UI („rozliczamy … na zamknięciu … z ostatniej
  godziny”) opisuje coś, co się nie dzieje. Najbliższe zagrożone wpisy: kontrakty miesięczne
  Deribit (np. styczniowe; dziś 39 dni, mieszczą się w 14–120) przejdą w `void` pod koniec
  stycznia 2027.
- **Proponowana poprawka:**
  (1) W ingest zapisuj też świecę kończącą się w chwili wygaśnięcia: warunek
  `expiry < open_ms + HOUR_MS`. Po dostawie kontrakt może zniknąć z list (Binance `TRADING`,
  Deribit `expired=false`), więc potrzebna jest osobna ścieżka „świeca wyjścia”: kontrakty
  z `deliveryDate`/`expiration_timestamp` = `open_ms + 1 h` bez filtra statusu (Deribit
  `expired=true`), bez wymogu `state == open` i oferty kupna (dla świecy wyjścia liczy się
  zamknięcie, a nie oferta). Ewentualnie dziennik pyta o te ceny sam, kontem ingest.
  (2) Dodaj test całości: zadanie ingest uruchomione o wygaśnięcie + 5 min zapisuje wiersz
  z `ts = wygaśnięcie − 1 h`, a `QuarterlyLedgerJob` rozlicza go jako `settled`.
  (3) Dopóki (1) nie działa na stagingu, nie oznaczaj nic jako `void` (albo wydłuż okno), bo
  `void` jest nieodwracalny.

## W1 (ważne): baza nie weryfikuje rozliczenia; worker może ukryć stratę jako `void` albo wpisać dowolny wynik

- **Plik:linia:** `services/platform/src/goatcash/migrations/versions/v0026_dziennik_kwartalny.py:50-53`
  i `:70-84` (wyzwalacz przy UPDATE sprawdza tylko niezmienność treści i ustawia `settled_at`)
  oraz `quarterly_ledger.py:195-201` (`realized` liczony w Pythonie).
- **Opis:** reguły „void dopiero po 48 h bez cen” i „realized = wzór z cen wyjścia” istnieją
  tylko w kodzie workera. Baza przyjmie od konta workera `status='void'` minutę po wygaśnięciu,
  także wtedy, gdy ceny wyjścia są w `futures_basis`. Przyjmie też `settled` z dowolnym
  `realized` (np. 0,9 przy `spot_exit = future_exit = 1`) oraz wpis z cenami wejścia, których
  nie ma w `futures_basis`.
- **Dowód:** `checks/test_worker_role.py::test_worker_can_void_loss_right_after_expiry` i
  `::test_worker_can_write_realized_inconsistent_with_prices`: oba UPDATE-y przechodzą kontem
  z uprawnieniami workera.
- **Scenariusz awarii:** błąd w kodzie (albo przejęty proces workera) zamienia stratne wpisy na
  `void` i licznik „z zyskiem” rośnie. Dziennik, który ma być dowodem „przed faktem”, nie
  odróżnia wtedy wyniku od wyboru. Projekt ma już wzorzec obrony: wyzwalacz `shadow_ledger`
  (S18) sprawdza ceny ze świec.
- **Proponowana poprawka:** w wyzwalaczu przy UPDATE:
  - `settled`: odczytaj wiersz `futures_basis` (exchange, contract, `ts = expiry_at − 1 h`),
    wymagaj `spot_exit`/`future_exit` równych cenom z tego wiersza i ustaw
    `NEW.realized := (spot_exit − spot + future − future_exit)/spot − cost` w bazie (albo
    sprawdź z tolerancją 1e-12);
  - `void`: wymagaj `clock_timestamp() >= expiry_at + 48 h` i braku takiego wiersza;
  - przy INSERT (opcjonalnie): ceny wejścia muszą być w `futures_basis` z `ts = as_of − 1 h`.

  Wyzwalacz musi wtedy czytać `futures_basis` (worker już ma SELECT), z
  `SET search_path = pg_catalog, public`.

## W2 (ważne): wynik dla Deribit (kontrakt odwrotny) liczony wzorem liniowym, niezgodnie z eksperymentem S24/S25

- **Plik:linia:** `quarterly_ledger.py:59-61` (jeden wzór dla `linear` i `inverse`) oraz
  docstring `:11-12` („jak w eksperymencie”); dla porównania `ml/sygnaly/s24_deribit.py:77`
  (`F/S · (p_exit/delivery) − 1 − COST`) i `:175-197` (wyjście S25: część w oknie, reszta po
  rozliczeniu, `exit_in_window` z `QuarterlyConfig`).
- **Opis:** dla kontraktu odwrotnego kupujesz N/F BTC, a nie N/S, więc wynik ma postać
  multiplikatywną. Pole `exit_in_window` z konfiguracji Deribit jest ignorowane. Dodatkowo
  `future_exit` z `futures_basis` dla Deribit to `min(zamknięcie, oferta kupna)` (ingest `:213`),
  co zaniża F_wyj i zawyża wynik.
- **Przykład (ręcznie):** S_wej = 100 000, F_wej = 103 000, S_wyj = 150 000, F_wyj = 150 120.
  Wzór PR daje 0,02880 − c, wzór S24 daje 1,03 · 150 000/150 120 − 1 = 0,02918 − c. Różnica
  ok. 0,04 pp: mała, ale systematyczna. Pokazana liczba nie jest tą, którą deklaruje opis.
- **Scenariusz awarii:** liczba „wynik po kosztach” przy wpisie Deribit różni się od
  zdefiniowanej w teście S24/S25, a różnica zależy od ruchu ceny.
- **Proponowana poprawka:** `realized` zależny od `contract_type`: dla `inverse` wzór z S24
  (i, jeśli tak opisano plan, wariant S25 z `exit_in_window`); test z wartością policzoną
  niezależnie dla Deribit. Dla świecy wyjścia zapisuj zamknięcie, bez `min(…, bid)`.

## D1 (drobne): jeden wyjątek w `run()` blokuje zapis pozostałych kontraktów i całe rozliczenie

- **Plik:linia:** `quarterly_ledger.py:252` i `:257-263` (bez obsługi błędu dla pojedynczego
  wpisu); `agents/__main__.py` `quarterly_step` łapie tylko całość.
- **Scenariusz:** (a) wpis z `now − as_of` tuż poniżej 2 h. Filtr Pythona (`> STALE_MS`) go
  przepuszcza, ale CHECK bazy (`created_at < as_of + 2 h`, zegar bazy jest później) odrzuca;
  wtedy CheckViolation przerywa pętlę, a rozliczenia w tej godzinie się nie wykonują.
  (b) Wynik poza CHECK `realized ∈ (−1, 1)` (błędna cena wyjścia) rzuca wyjątek co godzinę.
  Taki wpis zostaje na zawsze `open` (do `void` nie dochodzi), a `open_entries()` nie ma
  `ORDER BY`, więc może co godzinę blokować wpisy za nim.
- **Poprawka:** `try/except` z logiem dla każdego `insert` i `settle`. Okno świeżości
  w Pythonie z zapasem (np. `STALE_MS − 5 min`). `ORDER BY expiry_at` w `open_entries`.

## D2 (drobne): pusty dziennik w UI podaje przyczynę, której nic nie potwierdza

- **Plik:linia:** `apps/web/lib/sygnaly.ts` (`dziennikKwartalnySlowami`, gałąź
  `entries.length === 0`).
- **Opis:** tekst mówi „Jeszcze żaden kontrakt nie dał sygnału (premia po kosztach poniżej
  progu)”. Pusta lista jest też wtedy, gdy zadanie jest wyłączone (`load_quarterlies` padło →
  `quarterly = None`), gdy worker jeszcze nie przebiegł po wdrożeniu albo gdy ingest nie ma
  świeżych cen. Ta sama strona może wtedy jednocześnie pokazywać aktywny plan kwartalny
  z `/signals`.
- **Poprawka:** neutralnie: „Brak zapisanych sygnałów”. Ewentualnie API zwraca chwilę ostatniego
  przebiegu zadania, a UI pokazuje ją zamiast domysłu.

## D3 (drobne): liczniki w API liczone tylko z 200 najnowszych wpisów

- **Plik:linia:** `services/platform/src/goatcash/http_api/signals.py` (`quarterly_ledger`:
  `settled`, `positive`, `void` z `items`, a `QUARTERLY_LEDGER_LIMIT = 200`).
- **Scenariusz:** po przekroczeniu 200 wpisów podsumowanie („rozliczone: N, z zyskiem: M”)
  przestaje być całością dziennika, a nic tego nie mówi. Przy obecnej liczbie kontraktów to
  odległa perspektywa.
- **Poprawka:** liczniki z osobnego `SELECT status, count(*) … GROUP BY` na całej tabeli albo
  opis pola „z ostatnich 200”.

## D4 (drobne): `recorded_at` w API zastępowane przez `as_of`, gdy brak chwili zapisu

- **Plik:linia:** `http_api/signals.py` (`recorded_at=_ms_dt(e.created_ms or e.as_of_ms)`).
- **Opis:** z bazy `created_ms` jest zawsze (NOT NULL). Jeśli jednak go zabraknie, API pokaże
  chwilę cen jako chwilę zapisu, czyli liczbę, której nic nie potwierdza.
- **Poprawka:** pole wymagane w `LedgerEntry` z bazy albo błąd zamiast cichego zastąpienia.

## D5 (drobne, obrona w głąb): funkcja wyzwalacza bez `SET search_path`

- **Plik:linia:** `v0026_dziennik_kwartalny.py:57-62` (`SELECT rolsuper FROM pg_roles …`
  bez kwalifikacji schematu).
- **Opis:** konto workera może tworzyć obiekty tymczasowe, a `pg_temp` jest przeszukiwany przed
  `pg_catalog`, więc widok tymczasowy `pg_roles` podmieni wynik sprawdzenia „superużytkownik”.
  Dziś nie da się tego wykorzystać, bo worker nie ma prawa INSERT do kolumny `created_at`
  (sprawdzone: `InsufficientPrivilege`), a wtedy działa DEFAULT `now()`. To jednak jedna warstwa
  mniej.
- **Poprawka:** `… LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $$` i
  `pg_catalog.pg_roles`.

---

## Sprawdzone i bez zastrzeżeń

- Wzór i znaki dla kontraktu liniowego; wartości w testach policzone ręcznie się zgadzają.
- Zapis przed faktem: `created_at` z zegara bazy dla konta bez superużytkownika (sprawdzone
  kontem z uprawnieniami workera: zegar bazy, jawne `created_at` odrzucone).
  CHECK: ≤ 2 h po cenach i przed wygaśnięciem. Rozliczenie dopiero po wygaśnięciu
  (`settled_at` z `clock_timestamp()`).
- Niezmienność: treść wpisu i rozliczony wpis nie dają się zmienić, nawet superużytkownikowi.
  Worker nie ma DELETE, TRUNCATE ani TRIGGER (pilnuje asercja w `ensure-writer-role.sh`) i nie
  jest właścicielem tabeli, więc nie wyłączy wyzwalacza.
- Wyścigi dwóch workerów: `ON CONFLICT (exchange, contract) DO NOTHING` i
  `UPDATE … WHERE status = 'open'` (ponowna ocena po blokadzie wiersza) wykluczają duplikat
  i podwójne rozliczenie. Liczniki w logu mogą być zawyżone, ale to tylko log.
- GRANT-y: worker ma INSERT i UPDATE tylko na kolumnach (bez `created_at`, `settled_at`,
  cen wyjścia przy INSERT) oraz SELECT na `futures_basis`. API (`goatcash_api`) ma tylko
  SELECT, a migracja nadaje SELECT `goatcash_readonly`. Nic nadmiarowego.
- SQL: tylko parametry (`%s`), zapytania jako `LiteralString`; wstrzyknięcia brak.
- Brak prawdziwych zleceń: moduł tylko zapisuje i odczytuje bazę, a powiadomienia są tekstem
  z informacją o braku porady.
- `available=false` przy błędzie bazy, bez zer udających stan.

## Odpowiedź (21.12.2026, poprawki w tym samym PR #453)

Decyzja asystenta, zgoda ogólna właściciela 13.12.2026.

| Ustalenie | Co zrobione                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                           |
| --------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| K1        | Ingest (`marketdata/_impl/quarterly.py`) zapisuje świecę kończącą się w chwili wygaśnięcia: pamięć kontraktów z poprzednich godzin (`ExitMemory`), Binance bierze też wygasłe w oknie z `exchangeInfo` (bez wymogu `TRADING`), Deribit po starcie procesu pyta raz o `expired=true`; świeca wyjścia ponawiana co godzinę do skutku, najwyżej 48 h; dla Deribit samo zamknięcie świecy (bez oferty kupna wygasłego kontraktu). Test godzina po godzinie ingest → dziennik, z kontraktem znikającym z listy i nieudaną pierwszą próbą (`test_exit_candle_reaches_ledger_hour_by_hour`). |
| W1        | Wyzwalacz bierze ceny wyjścia z `futures_basis` i sam liczy `realized`; `void` tylko bez świecy wyjścia i dopiero 48 h po wygaśnięciu; worker wysyła już tylko status. Testy w `test_migration_0027.py` (migracja przenumerowana z 0026 na 0027 po scaleniu #445) (zmyślony wynik workera ignorowany, `void` przy cenach i przed 48 h odrzucony).                                                                                                                                                                                                                                     |
| W2        | Kontrakt odwrotny liczony wzorem S24 (`F_wej/S_wej · S_wyj/F_wyj − 1 − koszty`) w Pythonie i w wyzwalaczu; test wzoru na bazie. Cena rozliczenia nadal przybliżona zamknięciem świecy wyjścia (opisane w module).                                                                                                                                                                                                                                                                                                                                                                     |
| D1        | Błąd zapisu albo rozliczenia jednego wpisu nie zatrzymuje reszty; lista błędów w `LedgerRun.failed` i w logu workera.                                                                                                                                                                                                                                                                                                                                                                                                                                                                 |
| D2        | Pusty dziennik: „Dziennik nie ma jeszcze wpisów…” bez podawania przyczyny.                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                            |
| D3        | Bez zmian: jeden wpis na kontrakt to kilkadziesiąt wpisów rocznie, limit 200 wystarcza na lata; wrócimy, gdy liczba wpisów się zbliży.                                                                                                                                                                                                                                                                                                                                                                                                                                                |
| D4        | Bez zmian: w bazie `created_at` jest `NOT NULL`, zastępstwo dotyczy tylko magazynu w pamięci (testy).                                                                                                                                                                                                                                                                                                                                                                                                                                                                                 |
| D5        | Funkcja wyzwalacza ma `SET search_path = pg_catalog, public`.                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                         |
