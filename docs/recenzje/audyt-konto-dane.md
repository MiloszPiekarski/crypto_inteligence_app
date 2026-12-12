# Recenzja niezależna: poprawki audytu kont (PR „audyt-rozszerzenia-konto-dane”)

Data: 12.12.2026. Recenzent: niezależny agent (bez kontekstu rozmowy autora). Worktree nie był
zmieniany; mutacje robione na kopiach w `revB/plat` (Python) i `revB/web` (panel).

## Werdykt

**Do scalenia po poprawkach.** Nie ma ustaleń blokujących z obszaru bezpieczeństwa ani
poprawności. Jedno ustalenie zalecane (nr 1) dotyczy zasady projektu ze `spojnosc.md`
(czynność nieodwracalna bez potwierdzenia), a CLAUDE.md każe stosować tę zasadę przy każdej
nowej funkcji panelu. Reszta to drobne ustalenia.

## Tabela ustaleń

| Nr  | Waga                                                                                              | Opis                                                                                                                                                                                                                                                                                                                                                                                                                                                                                              | Dowód                                                                                                                                                                                                                                                                                                                        | Proponowana poprawka                                                                                                                                                                                                                                                                                                                                                                         |
| --- | ------------------------------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| 1   | zalecane                                                                                          | Przycisk „Usuń strategię” ma klasę `przycisk--niebezpieczny`, ale usuwa strategię od razu po kliknięciu, bez potwierdzenia. Usunięcia nie da się cofnąć: API kasuje wiersz (`accounts.delete_strategy`), nie ma kosza. Zasada 6 w `spojnosc.md` mówi: „Czynność nieodwracalna (`przycisk--niebezpieczny`) oddzielona od zwykłych i z potwierdzeniem”. Jedyne inne użycie tej klasy, `UsunKonto.tsx`, ma wymagane pole potwierdzenia. `test/spojnosc-kina.test.ts` tego nie sprawdza (przechodzi). | `apps/web/components/konto/Sekcje.tsx:330-337` (`FormularzKonta … przycisk="Usuń strategię" niebezpieczny` z samym `<input type="hidden" name="strategia">`); `docs/frontend-kinowy/spojnosc.md`, zasada 6; `apps/web/components/UsunKonto.tsx:16-17` (`<input type="checkbox" name="potwierdzam" value="tak" required />`). | Dodać potwierdzenie, na przykład wymagany checkbox `potwierdzam` w `children` formularza. Akcja `usunStrategie` powinna sprawdzać `dane.get("potwierdzam") === "tak"` (bez JS `required` nie zadziała, więc kontrola musi być też na serwerze). W e2e trzeba wtedy zaznaczyć pole przed kliknięciem, a drugi test powinien sprawdzić, że bez potwierdzenia nie ma `DELETE` w `zadaniaApi()`. |
| 2   | drobne                                                                                            | Test listy ciasteczek w `kino.spec.ts` sprawdza tylko, czy strona zawiera teksty dodane w tej samej zmianie (`state`, `strefa`, `porada`). Nie wiąże listy z kodem. Gdyby Better Auth albo panel zaczęły ustawiać nowe ciasteczko, test dalej by przechodził. Lista jest dziś pełna (punkt C niżej), więc to słabość testu, nie błąd polityki.                                                                                                                                                    | `apps/web/e2e/kino.spec.ts:273-278` (`ciasteczka.locator("code", { hasText: nazwa })` dla stałej listy nazw).                                                                                                                                                                                                                | Dodać test, który porównuje listę z kodem. Wariant e2e: po logowaniu atrapą OIDC i zwinięciu banera porady wziąć `context.cookies()`, zdjąć przedrostek `__Secure-` i sprawdzić, że każda nazwa jest na liście w polityce. Wariant jednostkowy: `(await betterAuth(opcje(PRODUKCJA)).$context).createAuthCookie("state").name` i `authCookies.*`, porównane ze stałą użytą na stronie.       |
| 3   | drobne                                                                                            | Opis ciasteczka stanu w polityce nie zgadza się z kodem co do nazwy i zakresu. (a) Na produkcji (`useSecureCookies: true`) nazwa to `__Secure-better-auth.state`, a nie `better-auth.state`. (b) Ciasteczko powstaje także przy „Połącz z Google” w „Moje konto” (`linkSocial`), nie tylko przy logowaniu. Czas życia „najwyżej 5 minut” jest prawdziwy.                                                                                                                                          | `node_modules/better-auth@1.7.27/dist/cookies/index.mjs:21-33` (przedrostek `__Secure-` przy `useSecureCookies`); `dist/state.mjs:75-76` (`createAuthCookie("state", { maxAge: 300 })`, strategia `database`, bo `create-context.mjs:137` przy bazie); `dist/api/routes/account.mjs:247` (`generateState` w łączeniu konta). | Tekst: „Ciasteczko `better-auth.state` (na serwerze z HTTPS z przedrostkiem `__Secure-`; tylko w czasie logowania albo łączenia konta Google, najwyżej 5 minut) …”.                                                                                                                                                                                                                          |
| 4   | drobne                                                                                            | Kryteria w `gates/G6p2.yaml` po zmianie są skrótem wiersza G6p2 z `testy.md`. W nowej części brakuje dwóch zastrzeżeń z wiersza: „zmiana hasła **wylogowująca inne urządzenia**” i „łączenie z Google **tylko z potwierdzonym adresem**”. Starsza część skraca wiersz jak przed zmianą (bez „brak tokena: 401”, „mutacje require_owner”, „100%”). Zbiór `checks`, `run` i progi są bez zmian (punkt D).                                                                                           | Porównanie `yaml.safe_load` starej (`git show HEAD:gates/G6p2.yaml`) i nowej wersji: te same klucze, 6 = 6 celów, różnią się tylko `criteria` i `name` celu `auth-e2e`; `docs/dokumentacja/testy.md:144`.                                                                                                                    | Dopisać dwa brakujące zastrzeżenia do `criteria`, skoro opis ma być „wyrównany do wiersza testy.md”.                                                                                                                                                                                                                                                                                         |
| 5   | drobne (wniosek z kodu, nie sprawdzony w przeglądarce, bo Playwright w tym worktree był zakazany) | Komunikat „Strategia usunięta.” najpewniej nie pojawi się na ekranie. Akcja wywołuje `revalidatePath("/konto")`, a odświeżone drzewo nie ma już elementu `li key={s.id}`, w którym siedzi `FormularzKonta` ze stanem `useActionState`. Formularz znika razem ze swoim `role="status"`. Ten sam wzorzec ma istniejące `wylogujSesje` („Sesja zakończona.”), więc to nie regresja. e2e sprawdza tylko zniknięcie strategii z listy.                                                                 | `apps/web/app/konto/strategie-akcje.ts:27-28`; `apps/web/components/konto/Sekcje.tsx:321-339`; `apps/web/app/konto/konto-akcje.ts:384-385`.                                                                                                                                                                                  | Opcjonalnie: komunikat poza listą (np. parametr `?usunieto=strategia` i `role="status"` nad listą) albo pogodzić się z tym, że stanem po sukcesie jest zniknięcie pozycji.                                                                                                                                                                                                                   |

## Szczegóły sprawdzeń (bez ustaleń)

### A. Bezpieczeństwo i poprawność

- **IDOR i wstrzyknięcie ścieżki:** akcja `usunStrategie` bierze z formularza tylko `strategia`,
  sprawdza go wyrażeniem `UUID` (`lib/adresy.ts:4`, małe litery szesnastkowe, kotwice `^…$`)
  i woła `DELETE /v1/me/strategies/{strategy_id}` przez openapi-fetch z `params.path`. Tożsamość
  pochodzi z sesji (`daneDlaApi()` → `auth.api.getToken`), nie z formularza. Po stronie API trasa
  ma `Owned` → `require_owner`, więc strategia innego konta i nieistniejąca dają 404
  (`account.py`, `owned_strategy`; `auth.py`, `require_owner`). UUID z API to `str(uuid)`, czyli
  małe litery, więc wyrażenie nie odrzuca prawdziwych identyfikatorów. Usunąć można tylko
  własną strategię.
- **CSRF akcji serwera:** ciasteczko sesji ma `SameSite=Lax` (test nr 4 ze zmiany, sprawdzony
  mutacją). Next.js 16 porównuje Origin z Host dla akcji serwera, a w `next.config.ts` nie ma
  `serverActions.allowedOrigins`. Akcja nie przyjmuje identyfikatora konta. Nie znalazłem drogi
  obejścia.
- **Komunikaty:** 404 daje „Tej strategii już nie ma na koncie.” bez względu na to, czy strategia
  jest cudza, czy jej nie ma. Pozostałe błędy pokazują `detail`/`title` z API (limit, 401 GONE,
  503) i nie zawierają cudzych danych.
- **Limit na `DELETE /v1/me` przy niedostępnym Valkey:** `FAIL_OPEN = {"backtest", "account"}`
  (`http_api/auth.py:87`). `apply_limit` przy `store is None` albo `RedisError` zwraca `None`,
  więc usunięcie konta działa dalej. Potwierdza to test `test_account_writes_fail_open_without_valkey`
  w `tests/api/test_api_ratelimit.py`. Pełny `-m db tests/api/test_api_ratelimit.py` na lokalnym
  Valkey: **17 passed**, w tym `test_account_deletion_keeps_counters`, który woła `DELETE /v1/me`.
  Panel obsługuje 429 przy usuwaniu konta jak inne błędy (`app/konto/actions.ts:70-73`).
  Uwaga bez wagi: po zmianie `DELETE /v1/me` na stagingu wymaga nagłówka adresu klienta
  (`client_ip` przy `require_client_ip`), tak samo jak pozostałe zapisy konta. Panel go przekazuje
  (`naglowkiKonta`).
- **TTL budżetu AI, rachunek obejścia:** klucz `llm:budget:<grupa>:u:<skrót>:<dzień UTC>` jest
  używany tylko w swoim dniu UTC, czyli w przedziale [D, D+86 400 s). Każda udana rezerwacja
  w chwili t ∈ [D, D+86 400) ustawia `EXPIRE 86400`, więc klucz żyje co najmniej do
  t + 86 400 ≥ D + 86 400, czyli do końca swojego dnia. Najgorszy przypadek: jedyna rezerwacja
  o 00:00:00 daje wygaśnięcie dokładnie o północy następnego dnia, kiedy klucz już nie jest
  używany. Odrzucona rezerwacja nie odświeża TTL, ale nie musi, bo klucz ma już TTL z wcześniejszej
  udanej rezerwacji tego samego dnia. `settle` (INCRBY bez EXPIRE) następuje sekundy po rezerwacji
  (limit AI 90 s), więc klucz wtedy istnieje. Dzień liczony jest z `datetime.now(UTC)`
  (`gateway.py:190, 257, 377`), bez zmian czasu letniego, więc każdy dzień ma 86 400 s. Wniosek:
  **skrócenie TTL do doby nie pozwala obejść dziennego limitu.** Zostaje tylko teoretyczna
  różnica zegarów między procesami api i worker (rzędu ms przy NTP), bez znaczenia.
- **Zakres `budget_ttl`:** znacznik `:u:` daje tylko `owner_budget` (`gateway.py:145-147`).
  Nazwy grup ról pochodzą z `config/models.yaml` (`narrator`, `chat`, `generator`) i są walidowane
  względem `budgets_usd_per_day` (`config.py:100-102`). Nie ma innych miejsc, które czytają
  `llm:budget:*` (grep po repo). Klucze `llm:stats:*` nie zawierają konta. Rachunek polityki
  („najdłużej dobę, także po usunięciu konta”) się zgadza: klucz konta żyje ≤ 24 h od ostatniej
  rezerwacji, a klucze limitów (`rl:user:*`) mają `PEXPIRE` równe oknu, czyli ≤ doba
  (`users/_impl/ratelimit.py:59`).

### B. Testy i mutacje (wszystkie nowe testy padają bez poprawki)

| Test                                                  | Mutacja (na kopii)                                                  | Wynik                                                                    |
| ----------------------------------------------------- | ------------------------------------------------------------------- | ------------------------------------------------------------------------ |
| `test_every_account_write_has_the_write_limit`        | usunięte `dependencies=WRITE_LIMIT` z `delete_me`                   | FAILED (`APIRoute(path='/me', … methods=['DELETE']).dependencies == []`) |
| `ciasteczko sesji na produkcji: prefiks __Secure-, …` | `useSecureCookies: false`                                           | FAILED (pada też starszy test F5/F3/F8)                                  |
| j.w.                                                  | `defaultCookieAttributes: { httpOnly: false, sameSite: "none" }`    | FAILED (tylko nowy test, więc wnosi nową kontrolę)                       |
| `usunLinkiKonta kasuje link z requestPasswordReset …` | `usunLinkiKonta` bez działania                                      | FAILED                                                                   |
| j.w.                                                  | `usunLinkiKonta` kasuje wiersze o innej wartości (`operator: "ne"`) | FAILED                                                                   |
| `test_owner_budget_key_lives_at_most_a_day`           | `budget_ttl` zawsze 3 doby                                          | FAILED                                                                   |
| j.w.                                                  | `budget_ttl` zawsze 1 doba (klucz roli też doba)                    | FAILED                                                                   |
| j.w.                                                  | `reserve` z `DAY_TTL_S` zamiast `budget_ttl(group)`                 | FAILED                                                                   |

Testy nie są tautologiami. Test linków używa prawdziwego `requestPasswordReset` i `resetPassword`
Better Auth 1.7.27. Test TTL czyta `TTL` z prawdziwego Valkey. Test limitu jest strukturalny
(zależność na trasie), a zachowanie 429 sprawdza `auth-limits` na wspólnej zależności. Wyjątek:
test listy ciasteczek w e2e (ustalenie 2). Testu e2e usuwania strategii nie uruchamiałem (zakaz
Playwright w tym worktree). Z kodu: bez przycisku `click()` pada, a sprawdzenie
`not.toContain("6f1c2a3b-…")` pilnuje, że usuwana jest strategia zapisana w teście, a nie ta
z danych atrapy.

Przebiegi na niezmienionym worktree:

- `pytest tests/api/test_api_account.py -q -p no:randomly`: 24 passed;
- `-m db tests/llm/test_llm_guard_valkey.py` (Valkey 6398): 5 passed;
- `-m db tests/api/test_api_ratelimit.py` (Valkey 6398): 17 passed;
- `npx vitest run lib/auth.test.ts lib/auth-linki.test.ts test/spojnosc-kina.test.ts`: 40 passed;
- `npx tsc --noEmit -p apps/web`: bez błędów;
- `scripts/export_openapi.py --check`: „zgodny z aplikacją”; `openapi-typescript … --check`: zgodny
  (kontrakt i klient TS wygenerowane poprawnie, w diffie jest tylko 429 dla `deleteMe`);
- `pytest scripts/tests -q -p no:randomly`: 542 passed;
- `pytest tests/api tests/llm -q -p no:randomly -x` (bez `db`): 2141 passed, 205 deselected.

### C. Polityka prywatności a ciasteczka w kodzie

Ciasteczka ustawiane przez panel:

- `document.cookie`: `porada` (`components/BanerPorady.tsx:22`, bez `Max-Age`/`Expires`, więc
  ciasteczko sesyjne: opis prawdziwy) i `strefa` (`components/Strefa.tsx:30`, `Max-Age=31536000`,
  czyli rok: opis prawdziwy).
- `cookies().set` w panelu: brak (są tylko odczyty w `lib/strefa-serwer.ts` i `lib/porada-serwer.ts`).
- Better Auth 1.7.27 przy konfiguracji z `lib/auth.ts`:
  - `session_token`: jest, opisany jako „ciasteczko sesji”;
  - `session_data`: tylko przy `session.cookieCache.enabled` (`cookies/index.mjs:100`), a tej opcji
    nie ma, więc nie powstaje;
  - `account_data`: tylko przy `account.storeAccountCookie`, które jest domyślne tylko bez bazy
    (`create-context.mjs:55`); baza jest zawsze (Pool albo memoryAdapter), więc nie powstaje;
  - `dont_remember`: tylko przy `rememberMe === false` (`sign-up.mjs:266-271`, `cookies/index.mjs:179`);
    panel loguje z `rememberMe: true` (`konto-akcje.ts:167`) i nie przekazuje `false` przy
    rejestracji, więc nie powstaje;
  - `state`: strategia `database` (jest baza), `maxAge: 300`, podpisana losowa wartość, kasowana
    po powrocie. „Najwyżej 5 minut” jest prawdziwe; nazwa i zakres w ustaleniu 3;
  - `oauth_state`: tylko przy strategii `cookie`, więc nie powstaje;
  - wtyczki `jwt` (z `disableSettingJwtHeader`), `genericOAuth` i `nextCookies` nie dodają
    własnych ciasteczek.

Lista w polityce (sesja, stan logowania Google, `porada`, `strefa`) jest **pełna**.

### D. `gates/G6p2.yaml`

Zmieniły się tylko komentarz nagłówka, `criteria` i `name` celu `auth-e2e`. Ten sam zbiór kluczy
najwyższego poziomu, 6 celów w tej samej kolejności, te same `id`, `run`, `skip_on_ci_os`
i `reason`, te same `reports`. `gate_guard.py` czyta z YAML-a tylko `checks[].only` i blok
`evidence` (G6p2 go nie ma). Dowód `G6p2.passed.json` jest typu `ci` (run_id, commit, job), więc
zmiana opisu go nie unieważnia. Cel `auth-e2e-test` w Makefile rzeczywiście uruchamia
`e2e/konto.spec.ts` (`Makefile:296`), więc opis jest prawdziwy. `scripts/tests`: 542 passed.

### E. Spójność frontendu

Lista strategii używa tych samych klas co listy sesji i kont Google (`lista-kart`,
`karta stos-maly`, `FormularzKonta`, `przycisk--niebezpieczny` z istniejącej klasy). Nie ma nowych
kolorów, stylów ani animacji, a `test/spojnosc-kina.test.ts` jest zielony. Odstępstwo od zasady 6
opisuje ustalenie 1.

### Zakres 8 (teksty)

FAQ na stronie głównej zgadza się z kodem: obserwowanie aktywów i zapis strategii wymagają
konta (trasy `/v1/me/*` z `CurrentUser`). Komentarz w `lib/auth.ts` zgadza się z `opcjeEmail` /
`emailDostepny`.

## Poprawki autora (12.12.2026)

| Nr  | Decyzja         | Co zmieniono                                                                                                                                                                                                                                                                                                                                                                |
| --- | --------------- | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| 1   | naprawione      | Formularz „Usuń strategię” ma wymagane pole „Rozumiem, że usunięcia strategii nie da się cofnąć”, a akcja `usunStrategie` odrzuca żądanie bez `potwierdzam=tak` (także bez JS). E2E w `konto.spec.ts`: kliknięcie bez potwierdzenia nic nie wysyła, formularz bez `required` dostaje komunikat serwera i nie ma żadnego `DELETE`, dopiero z potwierdzeniem strategia znika. |
| 2   | naprawione      | Test e2e w `konto.spec.ts` (zalogowana przeglądarka po zapisie i usunięciu strategii): każda nazwa z `context.cookies()` bez przedrostka `__Secure-` musi stać w znaczniku `code` listy ciasteczek w polityce. Lista w polityce podaje więc pełne nazwy (`better-auth.session_token`, `better-auth.state`, `porada`, `strefa`).                                             |
| 3   | naprawione      | Polityka: `better-auth.state` także przy łączeniu konta z Google; zdanie o przedrostku `__Secure-` przy szyfrowanym połączeniu.                                                                                                                                                                                                                                             |
| 4   | naprawione      | `gates/G6p2.yaml`: „zmiana hasła wylogowująca inne urządzenia”, „łączenie z Google tylko z potwierdzonym adresem” (opis; `checks`, `run` i dowód typu `ci` bez zmian).                                                                                                                                                                                                      |
| 5   | bez zmiany kodu | Stanem po sukcesie jest zniknięcie pozycji z listy (tak samo jak przy „Wyloguj sesję”); e2e sprawdza właśnie to. Komunikat „Strategia usunięta.” zostaje dla przypadku, gdy lista nie odświeży się od razu.                                                                                                                                                                 |

## Recenzja K22: limity akcji zalogowanego konta (12.12.2026)

Drugi przebieg niezależnego recenzenta (osobny agent) dla dopisanych limitów prób (macierz kont,
poz. 22). Raport bez zmian treści, nagłówki o poziom niżej.

Recenzent niezależny (osobny agent), 12.12.2026. Zakres: `git diff --cached` w worktree
`wtB` (gałąź `claude/audyt-rozszerzenia-konto-dane`): `apps/web/app/konto/konto-akcje.ts`,
`apps/web/lib/limity.ts`, `apps/web/test/konto-akcje-limity.test.ts`; do tego sprawdzenie
`services/platform` (DELETE `/v1/me`, DELETE strategii) i `actions.ts`, `strategie-akcje.ts`.

### Co sprawdzono i co się zgadza

- **Kolejność i klucz (pyt. 1): poprawne.** W każdej z pięciu akcji limit stoi po `sesja()`
  (`auth().api.getSession`, dane z serwera) i przed pierwszym wywołaniem Better Auth / bazy
  sesji: `konto-akcje.ts:292` (przed `updateUser`, :295), `:376` (przed `$context` /
  `listSessions`, :380–381), `:395` (przed `revokeOtherSessions`, :398), `:412` (przed
  `listUserAccounts`, :416), `:440` (przed `listUserAccounts`, :443). Klucz to
  `z.s.user.id` z sesji, nie pole formularza. Samego `getSession` w `sesja()` nie da się
  limitować na id użytkownika (id jest dopiero po nim); to ten sam koszt co wczytanie strony.
- **Walidacje nie zużywają prób:** zła nazwa (`:291`), próba zakończenia bieżącej sesji
  (`:375`), nieświeża sesja przy Google (`:410`) i wyłączona funkcja wracają przed `limit()`.
- **Licznik nie jest wspólny z innymi regułami:** klucz limitera to `nazwa_reguły:skrót`
  (`limity.ts:64`), więc `konto-uzytkownik` nie dzieli licznika z `haslo-uzytkownik`
  ani pocztą. Odrzucona próba niczego nie zużywa (`limity.ts:77–80`).
- **API platformy (pyt. „czy wystarcza”): tak.** `DELETE /v1/me` (`account.py:100–107`)
  i `DELETE /v1/me/strategies/{id}` (`account.py:217–223`) mają `WRITE_LIMIT`
  = `limited("account", login=True)`: 300/h na użytkownika, 600/h na IP, 2400/h na sieć
  (`auth.py:81–84`); zależność z dekoratora FastAPI wykonuje się przed `Owned`
  (odczyt strategii z bazy). Panel przekazuje IP klienta (`lib/api.ts:129,140`). Test
  `test_every_account_write_has_the_write_limit` pilnuje wszystkich zapisów konta.
  Zastrzeżenie (istniejące, poza zmianą): `account` jest w `FAIL_OPEN` (`auth.py:87`), więc
  przy niedostępnym Valkey limitu nie ma; dla usuwania (operacja jednorazowa,
  idempotentna) to akceptowalne.
- Test bazowy: `npx vitest run test/konto-akcje-limity` → `Tests 15 passed (15)`.

### Ustalenia

#### K22-R1 (blokujące): napastnik ze skradzioną sesją może bezterminowo zablokować właścicielowi wylogowanie tej sesji

**Dowód.** `wylogujSesje` (`konto-akcje.ts:376`) i `wylogujInne` (`:395`) liczą próby we
wspólnym liczniku `[REGULY.kontoUzytkownik, z.s.user.id]` razem z `zmienNazwe` (`:292`)
i akcjami Google. Napastnik z ciasteczkiem sesji ofiary ma ten sam `user.id`, więc wywołując
akcję serwera `zmienNazwe` (albo `wylogujSesje` z dowolnym id, które i tak zużywa próbę)
30 razy na 15 min (2/min, okno przesuwne `limity.ts:67`) trzyma licznik wyczerpany bez
końca. Właściciel na `/konto` dostaje wtedy „Za dużo prób…” przy „Zakończ sesję”
i „Wyloguj pozostałe”. Sesja jest odnawiana przy użyciu (`lib/auth.ts:304`: `expiresIn`
7 dni, `updateAge` 1 dzień), więc aktywny napastnik utrzymuje dostęp dowolnie długo.
Przed zmianą odwołania sesji nie dało się zablokować: kto kliknie, ten kończy cudzą sesję.

Droga awaryjna nie ratuje: `zmienHaslo` (`:331–350`, `revokeOtherSessions: true`) ma licznik
`hasloUzytkownik` na id użytkownika, zużywany **przed** sprawdzeniem obecnego hasła
(`:337` przed `changePassword` `:341`), więc napastnik wyczerpie go 10 błędnymi próbami
na 15 min (istniejące, zob. R3); konto tylko z Google nie ma tej drogi wcale.

**Poprawka.** Odwołanie sesji to czynność obronna; nie może dzielić licznika, który
napastnik z tą samą tożsamością może wyczerpać:

- `wylogujSesje` i `wylogujInne` liczyć osobną regułą na **bieżącą sesję**, np.
  `sesjeSesja: { nazwa: "sesje-sesja", limit: 30, oknoS: 15 * 60 }` z kluczem
  `z.s.session.id` (napastnik wyczerpie tylko licznik własnej sesji; zalew zapytań do bazy
  nadal ma granicę na sesję, a nowych sesji bez hasła/Google nie stworzy);
- `zmienNazwe`, `polaczGoogle`, `odlaczGoogle` mogą zostać na `kontoUzytkownik`
  (ich zablokowanie to opóźnienie, nie utrata kontroli nad kontem);
- test: w `konto-akcje-limity.test.ts` dla `wylogujSesje`/`wylogujInne` wymagać klucza
  `z.s.session.id` i zakazać `REGULY.kontoUzytkownik`; plus test zachowania limitera:
  wyczerpanie licznika sesji A nie blokuje sesji B tego samego użytkownika.
  Alternatywa (gorsza): całkowicie bez limitu dla odwołań (stan sprzed zmiany; zalew zapytań
  `listSessions` byłby wtedy znów bez granicy).

#### K22-R2 (ważne): test statyczny nie łapie zignorowanego wyniku `limit()` ani limitu tylko w komentarzu

**Dowód (mutacje na kopii pliku, przywrócone z kopii; sha256 po przywróceniu
`5334ab6d…aa5e8` = przed):**

| Mutacja                                                                                                       | Wynik testu              |
| ------------------------------------------------------------------------------------------------------------- | ------------------------ |
| M1 usunięty limit w `wylogujInne`                                                                             | 2 failed — złapana       |
| M2 usunięte `if (zaDuzo) return zaDuzo;` w `zmienNazwe` (limit liczony, wynik ignorowany)                     | **15 passed — przeżyła** |
| M3 limit przeniesiony za `listUserAccounts` w `odlaczGoogle`                                                  | 1 failed — złapana       |
| M4 klucz z formularza (`id`) w `wylogujSesje`                                                                 | 1 failed — złapana       |
| M5 inna reguła (`tokenIp`) w `polaczGoogle`                                                                   | 1 failed — złapana       |
| M6 limit zastąpiony komentarzem `// limit([[REGULY.kontoUzytkownik, z.s.user.id]]) pominięty` w `wylogujInne` | **15 passed — przeżyła** |
| M7 wywołanie Better Auth przez zmienną (`const ba = auth(); ba.api.updateUser…`) przed limitem                | **15 passed — przeżyła** |

M2 i M6 to realistyczne pomyłki (zwłaszcza M2 przy kopiowaniu). Przyczyna:
`cialo.indexOf("limit(")` i `toContain("[REGULY.kontoUzytkownik, z.s.user.id]")`
(`konto-akcje-limity.test.ts:32,48`) działają na surowym tekście z komentarzami
i nie sprawdzają użycia wyniku.

**Poprawka.** Przed analizą usuwać komentarze (`//…` i `/*…*/`) z ciała akcji; zamiast
samego `limit(` wymagać wzorca
`/const (\w+) = limit\(\[[^;]*\]\);\s*if \(\1\) return \1;/` (albo równoważnego
`if (zaDuzo) return zaDuzo` bezpośrednio po limicie) i jego pozycji przed pierwszym
`auth()` (szukać `auth()` w ogóle, nie tylko `auth().api|$context`, co łapie M7).
Najlepiej dodać jeden test zachowania: atrapa `auth()` / `headers()` (vi.mock),
31 wywołań `zmienNazwe` → 31. zwraca „Za dużo prób” i nie woła `updateUser`.

#### K22-R3 (drobne, istniejące, poza zmianą): licznik `hasloUzytkownik` w `zmienHaslo` wyczerpywalny przez napastnika

**Dowód.** `konto-akcje.ts:337` zużywa próbę przed weryfikacją obecnego hasła; klucz to id
użytkownika. Napastnik ze skradzioną sesją blokuje właścicielowi zmianę hasła (która
wylogowuje inne urządzenia). Po R1 to jedyna pozostała droga zablokowania reakcji
właściciela przez napastnika.
**Poprawka (do decyzji, może osobny PR / `tech-debt`):** klucz `z.s.session.id` dla
`zmienHaslo` (zgadywanie obecnego hasła i tak ogranicza sesja: nowej sesji napastnik bez
hasła nie założy), ewentualnie dodatkowo luźniejszy limit na id użytkownika.

#### K22-R4 (drobne): kolejność w `polaczGoogle`

`konto-akcje.ts:411–413`: `let adres` stoi między sprawdzeniem świeżości a limitem;
bez wpływu na bezpieczeństwo, ale wzorzec w pozostałych akcjach to limit tuż przed `try`.
**Poprawka:** przenieść `let adres` za `if (zaDuzo) return zaDuzo;`.

#### K22-R5 (drobne, informacyjne): limity panelu w pamięci procesu

Jak w `limity.ts:9–11` (świadome ograniczenie ADR-0004 „Zmiany”): restart panelu zeruje
liczniki. Bez zmian w tym PR; wspomniane tylko dla kompletności oceny „30/15 min”: dla
zmiany nazwy i Google 30 prób / 15 min na konto jest rozsądne (zwykłe użycie to kilka
akcji), problemem jest wyłącznie wspólny licznik z odwołaniem sesji (R1).

### Werdykt

**Do poprawy przed scaleniem.** Kierunek i miejsce limitów są dobre (po uwierzytelnieniu,
klucz z sesji, przed Better Auth; API platformy ma własny limit dla usuwania konta
i strategii), ale K22-R1 jest regresją bezpieczeństwa: wprowadza sposób, w jaki napastnik
ze skradzioną sesją uniemożliwia właścicielowi jej zakończenie. Wymagane: R1 (osobny
licznik odwołań na bieżącą sesję albo brak limitu odwołań) i R2 (test łapiący zignorowany
wynik i limit w komentarzu). R3–R5 opcjonalnie / zgłoszenie `tech-debt`.

> Korekta po rundzie 2: zdanie rundy 1, że zablokowanie akcji Google to „opóźnienie, nie utrata
> kontroli”, jest prawdziwe tylko dla łączenia z Google. Odłączenie Google napastnika to czynność
> obronna i liczy się na sesję (K22-R6).

### Poprawki autora po recenzji K22

| Nr     | Decyzja    | Co zmieniono                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                  |
| ------ | ---------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| K22-R1 | naprawione | `wylogujSesje` i `wylogujInne` liczą próby regułą `obronaSesja` (30 na 15 min, przed rundą 2 nazwaną `sesjeSesja`) z kluczem `z.s.session.id`: napastnik wyczerpie tylko licznik własnej sesji. Test: wyczerpany licznik jednej sesji nie blokuje drugiej.                                                                                                                                                                                                                                                                                                                                                    |
| K22-R2 | naprawione | Test statyczny czyta źródło bez komentarzy, wymaga wzorca `const x = limit(...); if (x) return x;` przed pierwszym odwołaniem do `auth` (także przez zmienną) i sprawdza regułę oraz klucz każdej akcji zalogowanego konta. Mutacje M1, M2, M6, M7 recenzenta oraz nowe (klucz konta zamiast sesji, limit w komentarzu blokowym, wynik limitu ignorowany) test zabija; M8 przeżyła, poprawka w rundzie 2 (K22-R7). Test na atrapie `auth()` pominięty: akcje serwera Next.js wymagają atrapy `next/headers`, a test źródła zabija mutacje M1–M10 i M12–M13 recenzenta (przeżywa tylko sztuczna M11, K22-R10). |
| K22-R3 | naprawione | `zmienHaslo` i `ustawHaslo` liczą próby regułą `hasloSesja` (10 na 15 min) z kluczem sesji zamiast konta. Zgadywanie obecnego hasła dalej ma granicę na sesję; wyjątek (podłączone Google napastnika) opisuje K22-R8 w rundzie 2. Reguła `hasloUzytkownik` usunięta. Decyzja asystenta, zgoda ogólna właściciela 09.12.2026: blokada zmiany hasła przez napastnika jest groźniejsza niż dodatkowe próby zgadywania z kolejnych sesji.                                                                                                                                                                         |
| K22-R4 | naprawione | W `polaczGoogle` limit stoi przed `let adres`.                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                |
| K22-R5 | bez zmiany | Limiter w pamięci procesu panelu to świadome ograniczenie (ADR-0004).                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                         |

### Runda 2 (12.12.2026)

Raport drugiej rundy tego samego recenzenta, bez zmian treści, nagłówki o poziom niżej.

Zakres: `git diff --cached` w worktree `wtB` (kopia `k22b.diff`): `konto-akcje.ts`,
`limity.ts`, `test/konto-akcje-limity.test.ts`, `pw-lokalny.config.ts`, ADR-0004, STRIDE,
`docs/recenzje/audyt-konto-dane.md`. Drzewo robocze = indeks (`git diff --quiet` przed
i po mutacjach). Test bazowy: `npx vitest run test/konto-akcje-limity lib/limity.test.ts`
→ `Test Files 2 passed, Tests 33 passed`.

#### (a) Czy poprawki zamykają R1–R4

| Nr  | Stan                              | Dowód                                                                                                                                                                                                                                                                                                                                                 |
| --- | --------------------------------- | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| R1  | **zamknięte** dla kończenia sesji | `wylogujSesje` i `wylogujInne`: `limit([[REGULY.sesjeSesja, z.s.session.id]])` przed `$context` / `revokeOtherSessions`; reguła `sesje-sesja` 30/15 min (`limity.ts`). Napastnik wyczerpuje tylko licznik swojej sesji; test „sesja A vs B” w `konto-akcje-limity.test.ts` przechodzi. **Ale** ta sama klasa błędu została w `odlaczGoogle`, zob. R6. |
| R2  | **zamknięte w większości**        | Mutacje M1–M7 zabite (tabela niżej); M8 (wywołanie auth między `limit` a `return` w akcji gościa) przeżywa, zob. R7.                                                                                                                                                                                                                                  |
| R3  | **zamknięte**                     | `zmienHaslo` i `ustawHaslo`: `[REGULY.hasloSesja, z.s.session.id]`; `hasloUzytkownik` usunięta, w kodzie nie ma już odwołań (`grep` w `apps/web`: tylko cytaty w `docs/recenzje`). Skutek uboczny: zob. (b) i R8.                                                                                                                                     |
| R4  | **zamknięte**                     | `polaczGoogle`: limit, potem `let adres`.                                                                                                                                                                                                                                                                                                             |

#### (b) Czy klucz sesji przy haśle otwiera nową drogę

Sprawdzone drogi powstania sesji w `lib/auth.ts`:

- `signInEmail`: wymaga hasła (limity logowania na adres i IP);
- `signUpEmail`: `autoSignIn: false`, `requireEmailVerification: true` (i tworzy inne konto);
- potwierdzenie adresu: `autoSignInAfterVerification: false`;
- reset hasła: nie tworzy sesji, `revokeSessionsOnPasswordReset: true`;
- `changePassword` z `revokeOtherSessions`: nowa sesja tylko z obecnym hasłem;
- wtyczki: `genericOAuth` (tylko atrapa OIDC w testach), `jwt`; magic linku ani multi-session brak;
- **logowanie Google**: nowa sesja przy każdym logowaniu kontem Google połączonym z kontem.

Wniosek: bez danych logowania sesji nie da się tworzyć tanio, **z jednym wyjątkiem**.
Napastnik ze świeżą sesją (≤ `SWIEZA_SESJA_MIN` = 10 min, `lib/auth.ts:85`) może połączyć
**własne** konto Google (`polaczGoogle`, `allowDifferentEmails: true`). Świeżą sesję ma np.
skradzione ciasteczko tuż po zalogowaniu albo sesja z wyłudzonego hasła (napastnik loguje
się sam, więc sesja jest świeża). Potem każde logowanie Google daje nową sesję i nowy licznik
`hasloSesja`, więc zgadywanie obecnego hasła nie ma już górnej granicy na konto (R8). To
jest słabsze niż zdanie w docs „bez danych logowania nie da się założyć nowej sesji”.
Właścicielowi zostaje powiadomienie o nowym sposobie logowania (`nowySposob`, gdy poczta
jest skonfigurowana). Groźniejszy skutek tej samej drogi opisuje R6.

#### (c) Mutacje (kopia `rev-k22/konto-akcje.r2.orig.ts`, każda przywracana z kopii)

sha256 przed i po: `8b605c26…cf98a` (ten sam); `git diff --quiet` po przywróceniu: OK.

| Mutacja                                                                                                                     | Runda 1  | Runda 2                     |
| --------------------------------------------------------------------------------------------------------------------------- | -------- | --------------------------- |
| M1 usunięty limit w `wylogujInne`                                                                                           | złapana  | złapana (2 failed)          |
| M2 usunięte `if (zaDuzo) return zaDuzo` w `zmienNazwe`                                                                      | przeżyła | **złapana** (2 failed)      |
| M3 limit za `listUserAccounts` w `odlaczGoogle`                                                                             | złapana  | złapana                     |
| M4 klucz z formularza w `wylogujSesje`                                                                                      | złapana  | złapana                     |
| M5 inna reguła w `polaczGoogle`                                                                                             | złapana  | złapana                     |
| M6 limit tylko w komentarzu (`wylogujInne`)                                                                                 | przeżyła | **złapana** (2 failed)      |
| M7 `const ba = auth(); ba.api.updateUser` przed limitem                                                                     | przeżyła | **złapana**                 |
| M8 (nowa) `zamowNoweHaslo`: `const zaDuzo = limit(…); await auth().api.requestPasswordReset(…); if (zaDuzo) return zaDuzo;` | —        | **przeżyła (22 passed)**    |
| M9 (nowa) klucz konta zamiast sesji w `wylogujInne`                                                                         | —        | złapana                     |
| M10 (nowa) `odlaczGoogle` na kluczu sesji                                                                                   | —        | złapana (tabela reguł)      |
| M11 (nowa) limit w martwej gałęzi `if (nazwa === "\u0000") { … }`                                                           | —        | przeżyła (sztuczna, drobne) |
| M12 (nowa) `await auth().$context` przed limitem w `wylogujSesje`                                                           | —        | złapana                     |

#### Ustalenia rundy 2

##### K22-R6 (blokujące): `odlaczGoogle` na liczniku konta. Napastnik z połączonym własnym Google blokuje właścicielowi odłączenie

**Dowód.** `odlaczGoogle` liczy `[REGULY.kontoUzytkownik, z.s.user.id]`, wspólnie z
`zmienNazwe` i `polaczGoogle`. Scenariusz: napastnik zna hasło (wyłudzenie) albo ma świeżą
sesję i łączy własne konto Google, co jest dozwolone (`allowDifferentEmails: true`,
świeżość 10 min). Właściciel resetuje hasło; to kończy wszystkie sesje
(`revokeSessionsOnPasswordReset`). Napastnik loguje się jednak ponownie przez Google
i wywołując `zmienNazwe` 2 razy na minutę trzyma `konto-uzytkownik` wyczerpany (okno
przesuwne). Właściciel dostaje „Za dużo prób” przy „Odłącz Google”, więc nie usunie
sposobu logowania napastnika. Każda nowa sesja napastnika ma świeży licznik `sesjeSesja`,
a owner kończy je bez przeszkód (R1 działa), ale napastnik wraca przez Google. Przed PR
`odlaczGoogle` nie miało limitu. To ta sama klasa regresji co R1. W rundzie 1 błędnie
oceniłem akcje Google jako „opóźnienie, nie utrata kontroli”: dla `odlaczGoogle` to
nieprawda. Drogi obejścia też mają limity na konto, które napastnik może wyczerpać:
usunięcie konta przez API (`account` 300/h na użytkownika, wyczerpywalne np. przez
`PUT /v1/me/watchlist`) i poczta resetu (10/h na adres).

**Poprawka.** `odlaczGoogle` na kluczu sesji, np. `[REGULY.sesjeSesja, z.s.session.id]`
(czynność obronna jak kończenie sesji) albo osobna reguła `googleSesja`. W tabeli
`ZALOGOWANE` w teście zmienić oczekiwanie dla `odlaczGoogle`. `polaczGoogle` i `zmienNazwe`
mogą zostać na koncie: ich blokada to opóźnienie. Rozważyć także `polaczGoogle` na sesji
dla spójności; nie jest wymagane. Poprawić komentarz w `limity.ts` („nazwa i Google: licznik
na konto”) oraz ADR-0004 i STRIDE („łączenie lub odłączanie Google 30 na konto”).

##### K22-R7 (ważne): wzorzec `LIMIT` w teście przepuszcza wywołanie auth między `limit()` a `return`

**Dowód.** M8 przeżywa. `/const (\w+) = limit\(([\s\S]*?)\);\s*if \(\1\) return \1;/`
jest leniwy, ale `[\s\S]` przechodzi przez `;`. Dopasowanie zaczyna się przed wstawionym
wywołaniem auth, więc `m.index < cialo.search(/\bauth\b/)`. Dla 7 akcji zalogowanych
ratuje to porównanie grupy 2 z tabelą; dla 6 akcji gościa (logowanie, rejestracja, reset,
potwierdzenie) kontroli nie ma.

**Poprawka.** `limit\(([^;]*?)\);` zamiast `([\s\S]*?)`. Sprawdzone osobnym skryptem
(`rev-k22/sprawdz.mjs`) na kopii: na kodzie rundy 2 „13 akcji; niezgodne: brak”, na M8
„niezgodne: zamowNoweHaslo”. Wieloliniowy `limit([...])` w `zalogujEmailem` nie zawiera
`;`, więc wzorzec dalej pasuje.

##### K22-R8 (drobne / ryzyko do zapisania): zgadywanie obecnego hasła bez górnej granicy na konto przy połączonym Google napastnika

**Dowód.** Opis w punkcie (b). `hasloSesja` liczy na sesję, a sesje z Google są nielimitowane.
Komentarz w `limity.ts` („Nowej sesji nie da się założyć bez danych logowania, więc licznik
sesji nadal ogranicza zgadywanie obecnego hasła”) i tabela poprawek R3 („których napastnik
i tak nie założy bez hasła”) są zbyt mocne. Ryzyko jest małe: hasło ≥ 10 znaków spoza listy
częstych haseł, każda sesja wymaga pełnego logowania OAuth. Napastnik w tym scenariuszu ma
już też trwały dostęp przez Google, więc zysk to głównie poznanie hasła, np. do ponownego
użycia gdzie indziej.

**Poprawka.** W `limity.ts`, ADR-0004 i tabeli poprawek dopisać wyjątek: „poza sesjami
z konta Google połączonego przez napastnika ze świeżej sesji, co jest jawnie przyjętym
ryzykiem”. Opcjonalnie dodać luźny limit nieudanych prób (`INVALID_PASSWORD`) na konto,
np. 50/h, liczony **po** błędzie Better Auth. Właściciel ma wtedy wyjście przez reset
hasła e-mailem, który nie zależy od tego licznika. Nie jest wymagane do scalenia.

##### K22-R9 (drobne): `apps/web/pw-lokalny.config.ts` w indeksie

Plik dodany (`A`) z lokalną ścieżką `executablePath: "/opt/pw-browsers/chromium"`. To
konfiguracja środowiska sesji, nie projektu. **Poprawka:** usunąć z indeksu
(`git rm --cached`) i nie commitować albo trzymać poza repo.

##### K22-R10 (drobne): M11, limit w martwej gałęzi

Test statyczny nie wykryje limitu zamkniętego w warunku. Mutacja jest sztuczna; wystarczy
wzmianka, że tę klasę złapie dopiero test zachowania (atrapa `auth()`), który świadomie
pominięto.

#### (d) Prawdziwość tekstów w dokumentacji

- **ADR-0004 pkt 4:** liczby zgadzają się z `REGULY` (hasło 10/sesja/15 min, sesje 30/sesja/15 min,
  nazwa i Google 30/konto/15 min). Po R6 trzeba zmienić „łączenie lub odłączanie Google 30 na
  konto”. Zdanie o celu („żeby ktoś ze skradzioną sesją nie zablokował … zakończenia tej
  sesji”) jest prawdziwe dla sesji i hasła, ale nie obejmuje odłączenia Google (R6).
- **STRIDE (D):** opis zgadza się z kodem. „✅ (audyt 12.12.2026, PR #311)” jest
  przedwczesne do czasu scalenia i R6. Dowody (`konto-akcje-limity.test.ts`,
  `lib/limity.test.ts`) istnieją i przechodzą.
- **Tabela poprawek w `audyt-konto-dane.md`:**
  - R1 prawdziwe;
  - R2 („Mutacje M1, M2, M6, M7 … test zabija”) prawdziwe, sprawdzone wyżej; „test źródła
    zabija wszystkie znane mutacje” przestaje być prawdą po M8, do poprawy po R7;
  - R3: „zgoda ogólna właściciela 09.12.2026” ma podstawę (`docs/stan-pracy.md`, audyt
    09.12.2026, ADR-0008 wiersz 135), uzasadnienie „których napastnik i tak nie założy bez
    hasła” zbyt mocne (R8);
  - R4 prawdziwe;
  - R5 prawdziwe.
- Wstęp „Drugi przebieg niezależnego recenzenta…” i „Raport bez zmian treści”: treść zgadza
  się z moim raportem z rundy 1. W rundzie 1 jest jednak zdanie, które teraz uznaję za
  błędne: „`zmienNazwe`, `polaczGoogle`, `odlaczGoogle` mogą zostać na `kontoUzytkownik`
  (ich zablokowanie to opóźnienie, nie utrata kontroli nad kontem)”. Proszę dopisać
  korektę przy tej sekcji albo odesłać do R6.

#### Werdykt rundy 2

**Do poprawy przed scaleniem.** R1–R4 są naprawione dobrze, a test jest wyraźnie mocniejszy
(M2, M6, M7 zabite). Wymagane:

- **R6:** `odlaczGoogle` na kluczu sesji. Ten sam wzorzec blokady obrony co R1;
  współodpowiada za to moja błędna ocena z rundy 1.
- **R7:** `[^;]` w wzorcu `LIMIT`, jednolinijkowa zmiana.

Zalecane przed scaleniem:

- **R8:** złagodzić zdania w docs;
- **R9:** usunąć `pw-lokalny.config.ts` z indeksu.

R10 opcjonalnie.

### Poprawki autora po rundzie 2

| Nr      | Decyzja                   | Co zmieniono                                                                                                                                                                                                                                                                                                                                          |
| ------- | ------------------------- | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| K22-R6  | naprawione                | `odlaczGoogle` liczy próby na sesję. Reguła `obronaSesja` (30 na 15 min, dawniej `sesjeSesja`) obejmuje kończenie sesji i odłączanie Google. `zmienNazwe` i `polaczGoogle` zostają na liczniku konta, bo ich zablokowanie tylko opóźnia. Tabela reguł w teście, komentarz w `limity.ts`, ADR-0004 i STRIDE poprawione.                                |
| K22-R7  | naprawione                | Wzorzec `LIMIT` w teście: `limit\(([^;]*?)\);`. Mutacja M8 (wywołanie auth wstawione między `limit` a `return` w akcji gościa) i mutacja klucza konta w `odlaczGoogle` padają.                                                                                                                                                                        |
| K22-R8  | ryzyko przyjęte, zapisane | Komentarz w `limity.ts`, ADR-0004 pkt 4 i STRIDE mówią wprost: napastnik z podłączonym własnym Google ma przy każdym logowaniu nowy licznik zgadywania obecnego hasła. Konto jest wtedy w jego rękach i tak; obrona to odłączenie Google i reset hasła, których licznik na sesję nie blokuje. Decyzja asystenta, zgoda ogólna właściciela 09.12.2026. |
| K22-R9  | naprawione                | `pw-lokalny.config.ts` usunięty z indeksu (lokalny plik sesji, nie do repo).                                                                                                                                                                                                                                                                          |
| K22-R10 | bez zmiany                | Limit w martwej gałęzi to mutacja sztuczna (nikt nie pisze limitu w `if (false)`); test źródła jej nie łapie, łapie ją przegląd kodu.                                                                                                                                                                                                                 |

### Runda 3 (12.12.2026)

Raport trzeciej rundy, bez zmian treści, nagłówki o poziom niżej.

Zakres: `git diff --cached` w worktree `wtB` (kopia `k22c.diff`). Bez zmian w `wtB`:
mutacje na kopii `rev-k22/r3/` (`app/konto/konto-akcje.ts`, `test/konto-akcje-limity.test.ts`,
własna konfiguracja `r3/vitest.r3.mts` z `root` i `cacheDir` w `r3`, alias `@` na `wtB/apps/web`).
sha256 pliku akcji i testu w `wtB` przed i po: bez zmian (`diff` z `r3/sha-przed.txt` pusty).
Kopia po przywróceniu jest identyczna z `wtB` (`cmp`). Test bazowy na kopii: `Tests 22 passed (22)`.

#### Stan ustaleń R6–R10

| Nr  | Stan                                                                         | Dowód                                                                                                                                                                                                                                                                                                                                                              |
| --- | ---------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| R6  | **zamknięte**                                                                | `konto-akcje.ts:440` `odlaczGoogle`: `limit([[REGULY.obronaSesja, z.s.session.id]])`, tak samo `:376` `wylogujSesje` i `:395` `wylogujInne`. Na koncie zostają tylko `:292` `zmienNazwe` i `:411` `polaczGoogle`, bo ich blokada to opóźnienie. Tabela `ZALOGOWANE` w teście wymaga `obronaSesja` dla `odlaczGoogle`; mutacja M10 (powrót do licznika konta) pada. |
| R7  | **zamknięte**                                                                | Wzorzec `limit\(([^;]*?)\);`. M8 (gość, `zamowNoweHaslo`) i M8b (`wylogujInne`) padają.                                                                                                                                                                                                                                                                            |
| R8  | **zapisane jako ryzyko przyjęte**; treść prawdziwa, jedno uzupełnienie (R11) | Komentarz w `limity.ts`, ADR-0004 pkt 4, wiersz STRIDE (D), tabela poprawek.                                                                                                                                                                                                                                                                                       |
| R9  | **zamknięte**                                                                | `git status`: `?? apps/web/pw-lokalny.config.ts` (nieśledzony, poza indeksem).                                                                                                                                                                                                                                                                                     |
| R10 | bez zmiany, uzasadnienie przyjmuję                                           | Mutacja sztuczna.                                                                                                                                                                                                                                                                                                                                                  |

#### Mutacje na kopii (runda 3)

| Mutacja                                                     | Wynik                              |
| ----------------------------------------------------------- | ---------------------------------- |
| M1 brak limitu `wylogujInne`                                | złapana (2 failed)                 |
| M2 zignorowany wynik w `zmienNazwe`                         | złapana (2 failed)                 |
| M3 limit za `listUserAccounts` w `odlaczGoogle`             | złapana                            |
| M4 klucz z formularza w `wylogujSesje`                      | złapana                            |
| M5 inna reguła w `polaczGoogle`                             | złapana                            |
| M6 limit tylko w komentarzu (`wylogujInne`)                 | złapana (2 failed)                 |
| M7 `const ba = auth(); ba.api…` przed limitem               | złapana                            |
| M8 auth między `limit` a `return` (`zamowNoweHaslo`)        | **złapana** (w rundzie 2 przeżyła) |
| M8b to samo w `wylogujInne`                                 | złapana (2 failed)                 |
| M9 `obronaSesja` z kluczem `z.s.user.id`                    | złapana                            |
| M10 `odlaczGoogle` wraca na `kontoUzytkownik` (regresja R6) | złapana                            |
| M12 `auth().$context` przed limitem                         | złapana                            |
| M13 `zmienHaslo` z kluczem `z.s.user.id`                    | złapana                            |

Przeżywa tylko znana i świadomie pominięta M11 (limit w martwej gałęzi).

#### Prawdziwość nowych zdań w dokumentacji

- **`limity.ts` (komentarz nad `hasloSesja`/`obronaSesja`):** zgodny z kodem; wymienione
  czynności obronne (hasło, kończenie sesji, odłączenie Google) liczą na sesję. Zdanie
  „obrona to odłączenie Google i reset hasła, których limit na sesję nie blokuje” jest
  prawdziwe, ale niepełne, zob. R11.
- **ADR-0004 pkt 4:** liczby i podział zgadzają się z `REGULY` i wywołaniami (hasło 10/sesję,
  kończenie sesji i odłączanie Google 30/sesję, nazwa i łączenie z Google 30/konto, wszystko
  na 15 min).
- **STRIDE (D):** zgodny z kodem. `git diff --cached --word-diff` pokazuje jedną nową treść;
  pozostałe linie tabeli zmieniły się tylko wyrównaniem kolumn. ✅ z „PR #311” jest
  w porządku pod warunkiem scalenia z zielonym CI.
- **Korekta przy tekście rundy 1** („prawdziwe tylko dla łączenia z Google… odłączenie
  liczy się na sesję”): prawdziwa i zgodna z kodem.
- **Tabela „Poprawki autora po rundzie 2”:** R6, R7 i R9 prawdziwe (sprawdzone wyżej);
  R8 prawdziwe z uwagą R11; R10 prawdziwe.

#### Ustalenia rundy 3 (żadne nie blokuje)

##### K22-R11 (drobne): opis obrony przy R8 bez kolejności kroków i bez limitu poczty resetu

Zdanie „obrona to odłączenie Google i reset hasła, których licznik na sesję nie blokuje”
(`limity.ts`, tabela R8) jest prawdziwe, ale pomija dwa szczegóły:

- Reset hasła e-mailem ma limity poczty na adres (`pocztaEmail` 10/h, `pocztaEmailIp` 3/h).
  Napastnik może je czasowo wyczerpać z wielu adresów IP. To ryzyko przyjęte wcześniej
  (ADR-0004 „Zmiany” pkt 4).
- Kolejność kroków ma znaczenie. Każde logowanie Google napastnika daje świeżą sesję
  (< 10 min). Jeśli właściciel odłączy Google, a sesje napastnika jeszcze trwają, świeża
  sesja może od razu podłączyć Google ponownie (`polaczGoogle` sprawdza tylko, czy Google
  już jest). Skuteczna kolejność: odłączyć Google i od razu „Wyloguj pozostałe” (oba na
  liczniku sesji właściciela, więc nie do zablokowania). Albo odwrotnie: reset hasła kończy
  wszystkie sesje, a potem odłączenie Google.

Tego PR to nie dotyczy (zachowanie było takie już wcześniej). Proponuję jedno zdanie
w tabeli R8 albo w instrukcji dla użytkownika. Nie blokuje.

##### K22-R12 (drobne, redakcyjne): `docs/recenzje/audyt-konto-dane.md`

- Nagłówek „### Runda 2 (12.12.2026)” występuje dwa razy pod rząd (linie 303 i 306):
  wstęp autora i wklejony nagłówek raportu. Jeden trzeba usunąć.
- Wiersz K22-R2 tabeli po rundzie 1 nadal kończy się zdaniem „test źródła zabija wszystkie
  znane mutacje”. Po rundzie 2 to nieprawda (M11 przeżywa, R10). Lepiej: „…zabija wszystkie
  znane mutacje poza sztuczną M11 (K22-R10)”.
- `pw-lokalny.config.ts` jest nieśledzony, ale nie ma go w `.gitignore`. `git add -A` by go
  dodał. Opcjonalnie usunąć plik po e2e albo dopisać go do lokalnego `.git/info/exclude`.

#### Werdykt rundy 3

**Można scalać (po zielonym CI).** R6 i R7 zamknięte z dowodem mutacyjnym (13 mutacji,
12 złapanych, przeżywa tylko znana M11). R8 zapisane jawnie jako ryzyko przyjęte. R9
zamknięte. R11 i R12 są drobne i redakcyjne: warto je poprawić przy okazji, ale nie
blokują.

### Poprawki autora po rundzie 3

| Nr      | Decyzja    | Co zmieniono                                                                                                                                                                                                                      |
| ------- | ---------- | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| K22-R11 | naprawione | ADR-0004 pkt 4: kolejność obrony przy cudzym Google (najpierw reset hasła albo odłączenie Google i od razu „Wyloguj pozostałe”) i limity poczty przy resecie (ryzyko już przyjęte).                                               |
| K22-R12 | naprawione | Usunięty powtórzony nagłówek rundy 2, wiersz K22-R2 bez „wszystkich znanych mutacji”. Plik `pw-lokalny.config.ts` to lokalny plik sesji asystenta, usuwany po teście i nie dodawany do commitów, więc nie trafia do `.gitignore`. |
