# Recenzja niezależna: ekrany profilu, zgód i panelu administratora (rozmowa 02)

Data: 17.12.2026. Recenzent: niezależny agent (bez kontekstu rozmowy autora), na zlecenie
asystenta rozmowy 02 („Tryb ścieżki produktu”, pkt 5: bezpieczeństwo, uprawnienia).
Worktree `/home/user/wt-e6d`, gałąź `claude/E6-bramka-g6`, zmiana `git diff HEAD~1 HEAD`
(commit `c077711`). Kodu autora nie zmieniałem; jedna mutacja (niżej) była tymczasowa
i została cofnięta (`git checkout -- apps/web/app/konto/page.tsx`, `git status` czysty poza
tym plikiem).

## Zakres

- panel (`apps/web`): `app/konto/profil-akcje.ts` (akcje serwera profilu, zgód, roli
  i blokady), `lib/api.ts` (nowe wywołania `PATCH /v1/me`, `/v1/me/consents`, `/v1/admin/*`),
  `lib/profil.ts` (walidacja formularzy, kursory, komunikaty, opis wpisów audytu),
  `components/konto/Ustawienia.tsx`, `components/konto/Sekcje.tsx`, `app/konto/page.tsx`
  (wybór sekcji, rola z `GET /v1/me`), `app/konto/eksport/route.ts` (zgody w kopii danych);
- testy: `e2e/konto.spec.ts` (5 nowych przypadków), `e2e/atrapa.mjs` (scenariusze
  `konto-admin`, `konto-zablokowane`, `konto-awaria`), `lib/profil.test.ts`;
- API (FastAPI): `http_api/account.py` (odczyt obserwowanych i strategii dla konta
  zablokowanego, 403 w kontrakcie), `backtests.py`, `chat.py`, `generator.py` (403
  w kontrakcie), `tests/api/test_api_admin.py`; do odczytu `http_api/auth.py`,
  `http_api/admin.py`, `users/_impl/store.py`;
- `ci.yml` (G6 z `gate-next` do `gate` i grupy `panel` w `gate-macos`), `gates/G6.yaml`,
  `scripts/web_fixtures_check.py`;
- kod biblioteki: `openapi-fetch@0.17.0` (`defaultPathSerializer`: parametry ścieżki przez
  `encodeURIComponent`).

Uruchomione:

| Próba                                                                                                                                       | Wynik                                                                                                                          |
| ------------------------------------------------------------------------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------ |
| `uv run pytest -q tests/api/test_api_admin.py`                                                                                              | 27 passed                                                                                                                      |
| `pnpm -s exec vitest run lib/profil.test.ts`                                                                                                | 31 passed                                                                                                                      |
| Mutacja `page.tsx:124`: sekcja „Administrator” dla każdego (`… \|\| admin \|\| true`), Playwright `-g "profil z API\|panel administratora"` | test „profil z API … bez sekcji administratora” **pada** (`konto.spec.ts:1084`, 5 linków zamiast 4); mutacja wykryta, cofnięta |
| Porównanie stref: `Intl.supportedValuesOf("timeZone")` + `UTC` (Node) wobec `zoneinfo.available_timezones()` (Python, `tzdata`)             | 419 wobec 599, różnica Node − Python pusta (każda strefa z listy panelu jest przyjmowana przez API)                            |

## Odpowiedzi na pytania zlecenia

1. **Akcje serwera administratora wywołane przez nie-admina.** `zmienRole` i `zmienBlokade`
   (`profil-akcje.ts:95-116`) biorą token wyłącznie z sesji wołającego (`daneDlaApi()`,
   `:100`, `:110`) i wołają tylko API (`lib/api.ts`, `ustawRoleApi`, `ustawBlokadeApi`);
   plik nie importuje `lib/konto.ts`, adaptera Better Auth ani bazy. API sprawdza rolę z bazy
   przy każdym zapytaniu (`auth.py`, `require_role`; `admin.py:44`, `Admin` na każdej trasie),
   blokadę także (`require_role` zależy od `CurrentUser`). Nie-admin dostaje 403 i komunikat
   „Brak uprawnień administratora”; nic się nie zmienia i nic nie wycieka (odpowiedź 403 bez
   danych). Bez sesji: `BEZ_SESJI` przed jakimkolwiek zapytaniem. Wejście: identyfikator konta
   tylko jako UUID (`kontoZFormularza`, `:77-80`, wyrażenie zakotwiczone `^…$`), rola z listy
   `user`/`pro_tester` (`rolaNadawana`), blokada tylko `tak`/`nie`, rodzaj zgody przez
   `Object.hasOwn` (bez kluczy prototypu), wersja ≤ 32 znaki (w ciele JSON, nie w adresie),
   kursory z adresu: UUID (`kursorKont`, `profil.ts:127`) i 1–15 cyfr (`kursorAudytu`,
   `profil.ts:132`). Niezależnie od tego `openapi-fetch` koduje parametr ścieżki
   `encodeURIComponent`, a API typuje `user_id: UUID` (422), więc `../` ani `?` nie zmienią
   trasy. Bez uwag (luka w testach: R5).
2. **Dane innych użytkowników u zwykłego użytkownika; cache.** E-maile i identyfikatory kont
   są tylko w `SekcjaAdmin` (`Ustawienia.tsx:231`, `:366-369`), renderowanej wyłącznie przy
   `sekcja === "admin"`, a ta wartość jest możliwa tylko, gdy `sekcje` zawiera „admin”, czyli
   rola `admin` z `GET /v1/me` (`page.tsx:122-124`); `?sekcja=admin` u zwykłego użytkownika
   wraca do „Profil” bez żadnego zapytania `/v1/admin/*` (sprawdza to e2e, potwierdzone
   mutacją). To komponenty serwera: dane trafiają do HTML i ładunku RSC tylko w odpowiedzi
   dla administratora. Cache: strona `/konto` i `/konto/eksport` mają
   `dynamic = "force-dynamic"`, każde wywołanie API idzie z `cache: "no-store"`
   (`lib/api.ts`, `odczyt()`), nowe funkcje nie są w `react.cache` ani `unstable_cache`, API
   odpowiada `Cache-Control: no-store` (`admin.py`, `_no_store`; `account.py`, `store`).
   `revalidatePath("/konto")` tylko unieważnia; nie tworzy wpisu wspólnego dla użytkowników.
   Bez uwag.
3. **XSS.** Nazwa wyświetlana, strefa, e-maile, `actor`, `target` i opis wpisu audytu są
   wstawiane jako tekst JSX (React ucieka znaki); `details` nieznanego rodzaju to
   `JSON.stringify` wstawiony jako tekst (`profil.ts:166`). Brak `dangerouslySetInnerHTML`
   w `app/`, `components/`, `lib/`. Adresy stronicowania budowane przez `URLSearchParams`
   z kursorów sprawdzonych albo z API (UUID, liczba), zawsze względne `/konto?…`. Bez uwag.
4. **Konto zablokowane.** Nowy dostęp to tylko `GET /v1/me/watchlist` i
   `GET /v1/me/strategies` (`AnyUser`, bez skutków ubocznych). Zapisy nadal mają
   `CurrentUser` w parametrze i w zależności `WRITE_LIMIT` (`limited("account", login=True)`),
   więc blokada działa podwójnie; `GET /v1/me/strategies/{id}` dalej 403 (`Owned` →
   `CurrentUser`); `test_every_account_write_has_the_write_limit` pilnuje, że tylko
   `DELETE /v1/me` i `PUT /v1/me/consents/{kind}` mają limit dla zablokowanych, a `put_consent`
   odrzuca udzielenie zgody (403 przed 409). Kopia danych (`eksport/route.ts:49`) woła
   `pobierzZgody(api)` tokenem zalogowanego; API bierze `user_id` z tokena, więc cudzych
   danych tam nie ma. Bez uwag (drobne: R3, R5).
5. **CSRF.** Nowe akcje są zwykłymi akcjami serwera z pliku `"use server"`, wysyłanymi przez
   ten sam `FormularzKonta` co reszta „Moje konto”; `next.config.ts` nie zmienia
   `serverActions.allowedOrigins`, więc obowiązuje ta sama kontrola `Origin` wobec hosta co
   dla pozostałych akcji panelu, a token do API powstaje z ciasteczka sesji Better Auth.
   Nic nie odbiega od reszty panelu.
6. **Poprawność i atrapa.** 404/409/422/503 i 429 mają komunikaty (`komunikatKonta`,
   `komunikatAdmina`), 409 i 404 odświeżają listę. Wyścig zmian roli: ostatni zapis wygrywa,
   każdy z wpisem audytu w tej samej transakcji (API); przy awansie na administratora
   w trakcie zapisu API zwraca 404 (R2). Atrapa odtwarza kolejność kontroli API (blokada
   przed 409 zgody, 403 dla konta zablokowanego także na `/v1/admin/*`, 503 bez magazynu kont),
   a jej odpowiedzi przechodzą kontrolę kontraktu (`web_fixtures_check.py`). Rozbieżność,
   która maskuje zachowanie prawdziwego API: format `target` w dzienniku audytu (R1). Atrapa
   nie sprawdza drukowalności nazwy wyświetlanej, ale panel przycina i sprawdza ją przed
   wysłaniem tak samo jak API (`\p{C}`, `\p{Zl}`, `\p{Zp}`, odstępy poza spacją ≈
   `str.isprintable()`), więc nic tu nie umyka.
7. **Czy testy wykryłyby regresję.** Pokazanie sekcji administratora zwykłemu użytkownikowi:
   tak (mutacja wykryta, `konto.spec.ts:1084`); dodatkowo test sprawdza brak zapytań
   `/v1/admin/*` po wejściu na `?sekcja=admin`. Zapytanie `/v1/admin/*` bez roli: API
   odrzuca je dla `user`, `pro_tester`, zablokowanego administratora i bez tokena
   (`test_ordinary_user_gets_no_admin_resource` na liście operacji z OpenAPI, mutanty
   `require_role`). Luki: R5.

## Ustalenia

### R1 (niska): dziennik audytu pokazuje identyfikatory, których nie ma na liście kont; atrapa to ukrywa

- Lista kont pokazuje publiczny UUID profilu i e-mail (`admin.py`, `_out`: `id = public_id`),
  a wpisy audytu mają `actor` i `target` jako wewnętrzny identyfikator konta Better Auth
  (`store.py:348`, `:358` w magazynie pamięciowym; `store.py:705`, `:719` w PostgreSQL:
  `"t": target[0]` z `RETURNING user_id`). Panel wyświetla je surowo
  (`Ustawienia.tsx:366-369`), więc administrator nie powiąże wpisu „Konto zablokowane” z
  kontem na liście (poza własnym, oznaczonym „(to konto)”).
- Atrapa zapisuje `target` jako `konto-<4 ostatnie znaki publicznego UUID>`
  (`atrapa.mjs:644`), czyli w kształcie, którego prawdziwe API nie zwraca; e2e nie wykryje
  tej niespójności. Bezpieczeństwa to nie narusza (identyfikatory widzi tylko administrator,
  bez e-maili zgodnie z zasadą audytu).
- **Poprawka:** API zwraca w `AuditItem` publiczny UUID profilu dla `actor`/`target` (złączenie
  z `profiles` przy odczycie; dla konta usuniętego `null` albo dotychczasowy identyfikator)
  albo panel podpisuje wpis e-mailem z bieżącej strony listy; atrapa zwraca identyfikatory
  w kształcie z prawdziwego API.

### R2 (niska): awans na administratora w trakcie zapisu kończy się komunikatem „konto usunięte”

- `set_role`/`set_blocked` zwracają 404, gdy UPDATE z warunkiem `role <> 'admin'` nie trafi
  w wiersz (`admin.py:120`: „usunięte albo awansowane na administratora równolegle”;
  `store.py:415`, `:420`). Panel mapuje każde 404 na „Tego konta już nie ma (usunięte
  w międzyczasie)” (`komunikatAdmina`, `profil.ts`), co w przypadku awansu jest nieprawdą.
  Lista po odświeżeniu pokaże stan poprawny, więc skutek jest tylko w treści komunikatu.
- **Poprawka:** komunikat „konto usunięte albo zmienione na konto administratora
  w międzyczasie” albo 409 z API, gdy powtórny odczyt pokazuje rolę `admin`.

### R3 (niska): konto zablokowane widzi aktywne formularze „Usuń strategię”

- Profil i udzielenie zgody są dla konta zablokowanego ukryte i zastąpione opisem, ale
  `SekcjaDane` nadal renderuje `FormularzKonta` z `usunStrategie` (`Sekcje.tsx:396`), a
  komunikat nad sekcjami nie wymienia tej czynności. Kliknięcie kończy się 403 z treścią
  „Konto zablokowane przez administratora.” (zamknięte poprawnie po stronie API).
- **Poprawka:** przy `zablokowane` ukryć formularz usunięcia strategii jak formularz profilu
  (spójność stanów, `spojnosc.md`), albo, jeśli usuwanie pojedynczych danych ma działać
  także po blokadzie (RODO, art. 17), przenieść `DELETE /v1/me/strategies/{id}` na
  `AnyUser` z `ANY_WRITE_LIMIT` i zapisać tę decyzję; dziś zablokowany użytkownik może usunąć
  tylko całe konto.

### R4 (niska): zgoda na starszą wersję tekstu nie ma przycisku „Wycofaj” dla konta niezablokowanego

- Dla `granted && !current` (zgoda udzielona na poprzednią wersję) `udziel = !z.current`
  jest `true`, więc konto niezablokowane widzi tylko „Udziel zgody”
  (`Ustawienia.tsx:176`, `:186-197`). Żeby zapisać „wycofana”, musi najpierw udzielić zgody
  na nową wersję. Konto zablokowane w tej samej sytuacji dostaje „Wycofaj zgodę”, więc
  zachowanie jest też niespójne między stanami. API przyjęłoby wycofanie z bieżącą wersją.
- Wycofanie ma być równie łatwe jak udzielenie (RODO, art. 7 ust. 3), a stan „udzielona na
  poprzednią wersję” jest zapisem w historii, który użytkownik może chcieć jawnie zamknąć.
- **Poprawka:** przy `granted && !current` pokazać oba formularze („Udziel zgody” na bieżącą
  wersję i „Wycofaj zgodę”); test e2e na ten stan (atrapa: zapis zgody ze starszą wersją).

### R5 (niska): luki w testach uprawnień

- Brak testu, który wylicza operacje dostępne dla konta zablokowanego. Test behawioralny
  (`test_block_cuts_api_immediately_and_unblock_restores`) sprawdza 3 zapisy i backtest,
  a `test_every_account_write_has_the_write_limit` tylko zapisy routera konta. Zamiana
  `CurrentUser` na `AnyUser` w przyszłym odczycie albo w trasie innego routera (np. odczyt
  wyników, czat z `limited(..., allow_blocked=True)`) przejdzie niezauważona.
  **Poprawka:** test w stylu `test_every_operation_with_login_documents_403`: dla tokena
  zablokowanego konta każda operacja z 401 w kontrakcie zwraca 403, poza jawnym zbiorem
  `{GET /v1/me, GET /v1/me/consents, GET /v1/me/watchlist, GET /v1/me/strategies,
  PUT /v1/me/consents/{kind} (tylko wycofanie), DELETE /v1/me}`.
- `kontoZFormularza` (`profil-akcje.ts:77-80`) nie ma testu: usunięcie sprawdzenia UUID nie
  zepsuje żadnego testu (e2e używa poprawnych UUID). Skutek ograniczają `encodeURIComponent`
  i typ `UUID` w API, ale to obrona w głąb bez strażnika. **Poprawka:** przenieść funkcję do
  `lib/profil.ts` i dodać przypadki `../`, `a/b`, `?x=1`, UUID wielkimi literami.
- Brak testu wywołania akcji administratora przez zwykłego użytkownika (formularz
  spreparowany z identyfikatorem konta): panel tylko przekazuje 403 z API, więc ryzyko jest
  małe, ale przypadek `komunikatAdmina` dla 403 jest sprawdzony tylko jednostkowo. Opcjonalnie
  test e2e: scenariusz zwykły, wysłanie formularza `zmiana-roli` (wstrzyknięty do DOM) →
  komunikat „Brak uprawnień administratora”, w atrapie żadnej zmiany.

## Werdykt

**Akceptacja z poprawkami.** Nie znalazłem ścieżki, którą zwykły użytkownik zmieniłby rolę
albo blokadę lub zobaczył dane innych kont: panel nie ma dostępu do kont poza API, API
sprawdza rolę i blokadę z bazy przy każdym zapytaniu, dane administratora są renderowane
tylko dla roli `admin` i nie są buforowane, wejście akcji jest walidowane, a nowy dostęp konta
zablokowanego jest tylko do odczytu własnych danych. Wszystkie ustalenia są niskie. Przed
scaleniem zalecam R4 (łatwość wycofania zgody) i pierwszą część R5 (test listy operacji
dostępnych dla konta zablokowanego, bo pilnuje granicy uprawnień); R1–R3 i reszta R5 według
uznania autora albo jako zgłoszenia `tech-debt`.

## Poprawki (autor, 17.12.2026)

- **R1 — poprawione.** `GET /v1/admin/audit` zwraca publiczne identyfikatory kont (`profiles.public_id`, jak lista kont): `_AUDIT_ENTRIES` łączy `actor` i `target` z `profiles` (LEFT JOIN), magazyn w pamięci tak samo; dziennik w bazie bez zmian (tylko do dopisywania). Konto usunięte nie ma profilu, więc jego wpisy mają surowy identyfikator. Testy: `test_audit_entries_without_personal_data` (pamięć) i `test_admin_flows_on_postgres` (Postgres: `target` = publiczny identyfikator konta, `actor` = administratora).
- **R2 — poprawione.** Zapis bez efektu (`set_role` / `set_blocked` zwraca `None`) sprawdza konto ponownie przez `_target`: awans na administratora w międzyczasie daje 409, usunięcie 404. Test: `test_target_promoted_concurrently_is_409_not_404` (rola i blokada).
- **R3 — poprawione (ukrycie).** Sekcja „Dane” konta zablokowanego nie pokazuje „Usuń strategię”; usunięcie całego konta zostaje. Test e2e w „konto zablokowane…”.
- **R4 — poprawione.** Zgoda udzielona na poprzednią wersję tekstu: obok „Udziel zgody” jest „Wycofaj zgodę” (`zgoda-<rodzaj>-wycofanie`). Scenariusz atrapy `zgoda-stara` (w kontroli zgodności z OpenAPI) i test e2e.
- **R5 — poprawione.** `test_blocked_account_allow_list_is_explicit` przechodzi każdą operację z 401 w kontrakcie tokenem zablokowanego konta: 403 z komunikatem blokady (albo braku roli) poza jawną listą `BLOCKED_ALLOWED`. `kontoZFormularza` przeniesione do `lib/profil.ts` z testem Vitest (UUID przyjęty; ścieżka, zapytanie, ucięty UUID, brak pola i plik odrzucone). E2E akcji administratora wywołanej przez zwykłego użytkownika: nie dodane, bo serwer odrzuca ją niezależnie od panelu (`admin_leaks` w bramce G6 sprawdza każdą operację administratora dla `user` i `pro_tester`).

Wyniki po poprawkach: API 570, `scripts/tests` 590, Vitest 505, Playwright `konto.spec.ts` 21 (lokalnie; testy na Postgresie w CI).
