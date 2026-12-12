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
