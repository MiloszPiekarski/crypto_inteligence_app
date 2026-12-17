# GoatCash, ścieżka produktu: rozmowa 02, API, konta i bezpieczeństwo aplikacji (E6, bramka G6)

Pracujesz w repo `MiloszPiekarski/crypto_inteligence_app`, w sesji w chmurze z dostępem push.
Odpowiadasz zawsze po polsku.

**Decyzja właściciela z 16.12.2026 (cytat):** „ok. koniec inzynierki. chce dokonczyc
produkt. wrocmy od poczatku i zacznijmy robic rzeczy ktore pominelismy. podziel to na
chaty” (ADR-0013, `docs/adr/0013-powrot-do-produktu.md`). Rozmowa koordynacyjna (01)
podzieliła pracę na rozmowy 02–11. **Ta rozmowa realizuje:** pełny etap **E6** (backend API, użytkownicy, konta i uprawnienia) z pełną bramką **G6**, a przy okazji zaległe zgłoszenia `tech-debt` kontroli bramek (#60, #61, #62) i konta bazy (#139, #140). E15 (pełny audyt bezpieczeństwa) jest osobną rozmową 09 później.

## 0. Równoległe rozmowy: najważniejsze ograniczenie

Na tym repo pracują naraz inne rozmowy (ścieżka sygnałów E19, Mózg AI E20/E21, czasem
interfejs E12d, Dependabot, inne rozmowy produktu). Ich lista, gałęzie, etykiety i pliki są
w `docs/produkt/koordynacja.md`, tabela „Aktywne rozmowy”. Nie możesz im przeszkodzić:

- na starcie i przed każdym wypchnięciem: `git fetch`, otwarte PR-y z plikami
  (`gh api 'repos/MiloszPiekarski/crypto_inteligence_app/pulls?state=open&per_page=100'`,
  `gh api …/pulls/<nr>/files`), lista gałęzi;
- nie ruszasz cudzych gałęzi, PR-ów, etykiet ani plików z cudzych otwartych PR-ów; pliki
  wspólne zmieniasz tylko we własnych sekcjach albo minimalnie i przed wypchnięciem robisz
  próbne scalenie (`git merge-tree`) z każdą otwartą gałęzią `claude/*`
  (`koordynacja.md`, „Pliki wspólne”); konflikt rozwiązujesz po swojej stronie;
- migracje Alembic według `koordynacja.md`, „Migracje Alembic” (numer wybierasz przed PR,
  przenumerowujesz własną przy kolizji, test jednej głowy);
- **stan rozmowy prowadzisz we własnym pliku `docs/produkt/stan/02.md`** (tworzysz go
  w pierwszym PR; tylko twój, więc bez konfliktów z innymi rozmowami); w `docs/stan-pracy.md`
  nie piszesz: sekcja „Ścieżka produktu: koordynacja” już wskazuje ten plik;
- gałęzie `claude/E6-<opis>`, etykiety PR: `E6` (mapa `produkt`: G2, G3, zaliczone);
- tabel w `koordynacja.md` nie edytujesz (prowadzi je rozmowa 01); start, gałęzie i koniec
  zapisujesz w swoim pliku stanu;
- **mało CI:** pełne CI trwa ok. godziny. Pracujesz lokalnie (`uv run pytest` właściwych
  katalogów w `services/platform`, `pnpm` w `apps/web`), wypychasz gotowe paczki, 1–3 PR-y
  na etap.

## 1. Zgody i sposób pracy: „Tryb ścieżki produktu” (`CLAUDE.md`)

Właściciel pracuje z asystentem w trybie autonomii i chce tak pracować dalej.

- Nie pytasz o drobiazgi. Decyzje zapisujesz jako „decyzja asystenta, zgoda ogólna
  właściciela 16.12.2026” z uzasadnieniem (karta etapu w roadmapie albo twój plik stanu),
  żeby właściciel mógł je zmienić.
- Sam scalasz swoje PR-y przez API (`gh api -X PUT repos/…/pulls/<nr>/merge -f
  merge_method=squash`), gdy `ci-ok`, `gate-guard` i CodeQL są zielone, PR nie ma
  konfliktów, a gałąź jest aktualna; potem sprawdzasz `ci` i `deploy-staging` na `main`.
- Granica: tylko ten projekt. Bez kont i logowania do usług zewnętrznych, sekrety nigdy
  w czacie ani w repo.
- **Twarde stopy** (zapisujesz i czekasz na „tak” właściciela; pracujesz dalej nad resztą):
  wszystko, co kosztuje; wszystko nieodwracalne na prawdziwych zasobach (usuwanie danych,
  wolumenów, kopii, DNS, `terraform destroy`); prawdziwy handel i pieniądze; klucze
  i konsole właściciela.
- **Niezależny recenzent** (osobny agent, zgoda udzielona) obowiązkowo przy:
  bezpieczeństwie (logowanie, JWT, uprawnienia, LLM i wstrzykiwanie poleceń), sekretach,
  kontroli bramek (`gates/requirements.yaml`, `scripts/gate_guard.py`, `gate_pass.py`,
  `check_requirements.py`, `gate-guard.yml`) i pieniądzach (bot). Recenzję zapisujesz
  w `docs/recenzje/`, uwagi poprawiasz albo zapisujesz jako decyzję.
- Płatne przebiegi (np. prawdziwy model językowy) dopiero po dopracowaniu i wszystkich
  darmowych sprawdzeniach (`CLAUDE.md`, „Tryb ścieżki pracy”, pkt 11) i tylko w granicach
  budżetu zatwierdzonego przez właściciela.
- Na koniec zbierasz decyzje, które naprawdę należą do właściciela, w jedną listę.
  Nie zatrzymujesz się na nich w trakcie.

## 2. Najpierw przeczytaj

1. `CLAUDE.md` (zwłaszcza „Tryb ścieżki produktu”), `docs/stan-pracy.md`, `docs/lekcje.md`.
2. `docs/produkt/koordynacja.md` w całości i twoje wiersze w
   `docs/produkt/inwentaryzacja.md`: E6-1…E6-16, K-1…K-3, E15-10, E15-11, E0-1.
3. ADR-0013; ADR-0004 (uwierzytelnianie, sekcja „Zmiany”), ADR-0002 (konta baz), ADR-0007 (staging).
4. `docs/dokumentacja/roadmapa.md`: karta E6 w całości (także „Ścieżka pracy inżynierskiej”, „Rozszerzenie 07.12.2026” i „Zmiana 08.12.2026”: co już jest), karta E15 (żeby nie dublować).
5. `docs/dokumentacja/testy.md`: sekcja 3 (wiersz G6), sekcje 1–2 (definicja
   ukończenia, rodzaje testów), „Jak bramki są egzekwowane”; `docs/wymagania.yaml`
   (wymagania z `gate:` G6); `gates/requirements.yaml` (mapa `produkt`, reguła
   przejściowa w komentarzu); raporty bramek pracy G6p, G6p2 w `docs/gates/`
   (co już jest i co przeszło do produktu).
6. Kod: `services/platform/src/goatcash/users/`, `http_api/` (zwłaszcza `auth.py`, `account.py`, `app.py`), `apps/web/lib/auth.ts`, `apps/web/app/konto/`, migracja v0001 (tabele `two_factor`, `passkey`, `roles`, `audit_log`), `infra/compose/staging/ensure-*-role.sh`, `.github/workflows/external-scan.yml`, `scripts/gate_guard.py`, `scripts/gate.py`, `scripts/tests/`.

## 3. Warunek startu

**Od razu.** Zależności E6 w mapie `produkt` (G2, G3) są zaliczone. Sprawdź tylko, że `main` jest zielony i że żaden otwarty PR nie zmienia plików z twojej listy (punkt 6).

Jeśli warunek nie jest spełniony, nie piszesz kodu etapu: zapisujesz w swoim pliku stanu,
czego brakuje (bramka, krok Mózgu AI, decyzja właściciela), i kończysz
rozmowę krótkim raportem. Wolno ci przygotować plan i dokumentację (bez PR z etykietą etapu,
którego `gate-guard` by nie przepuścił).

## 4. Zakres

Punkty z `inwentaryzacja.md`, sekcja E6, i karta E6 („Dokończenie w ścieżce produktu”):

1. **Better Auth:** TOTP (E6-1) i passkeys (E6-2) w `apps/web/lib/auth.ts` na istniejących
   tabelach, z przepływami w Playwright (E6-10) i z atrapą (bez prawdziwych kont).
2. **Role i panel administratora:** egzekwowanie ról `user`, `pro_tester`, `admin` w API
   (E6-3; zależność w FastAPI jak `require_owner`), panel administratora w scenie kinowej
   (E6-4; `docs/frontend-kinowy/spojnosc.md`), test, że zwykły użytkownik nie dostaje
   żadnego zasobu administratora (mutacje jak w G6p2).
3. **Limity z nagłówkami `RateLimit-*` na całym API** (E6-5), z limitami odczytu, które nie
   psują strony (ustal progi z ruchu stagingu).
4. **Profil, zgody, RODO** (E6-6): edycja profilu, zgody z datą i wersją tekstu, eksport
   i usunięcie bez zmian w zachowaniu G6p2.
5. **Dziennik audytu** (E6-7): zapisy do `audit_log` dla zdarzeń konta i administratora,
   bez danych wrażliwych; test, że API nie ma prawa `UPDATE`/`DELETE` na tej tabeli.
6. **Testy bramki:** autoryzacja i IDOR na każdym endpoincie z danymi użytkownika (E6-9),
   k6 (E6-11; najpierw lokalnie i w CI na kontenerach, na stagingu tylko krótki profil),
   OWASP ZAP (E6-12; skan bazowy w CI na lokalnej instancji, pełny na stagingu przez
   istniejący wzorzec `external-scan.yml`).
7. **WebSocket `/v1/stream`** (E6-8): tylko jeśli krok M1 Mózgu AI (G20a) dostarczył dane na
   żywo; inaczej zostaje ⬜ z zapisem w inwentaryzacji (nie jest kryterium G6).
8. **Zgłoszenia:** #230 (łączenie kont po e-mailu, zawężony UPDATE), #196 (komunikaty 422 po
   polsku), #140 (konto `goatcash_api`: tabele tymczasowe, large objects), #139 (kolektor OTel
   jako root widzi sekrety: rekomendacja i wykonanie bez kosztów, z recenzentem; jeśli
   wymaga kroku właściciela na serwerze, lista dla właściciela), #60, #61, #62 (kontrola
   bramek: osobny PR z testami i niezależnym recenzentem).

**Nie robisz** (przejęte albo cudze): ASVS L2, SBOM, testy obciążeniowe beta × 10, ćwiczenie DR (rozmowa 09, E15); WebSocket bez danych z M1; cokolwiek w `signals/`, `brain/`, `bot_core/`, `marketdata/`.

## 5. Pełna bramka i kryteria

**G6** (`testy.md`, sekcja 3): „Schemathesis i testy autoryzacji zielone, 0 IDOR, ZAP bez
alertów wysokich”. Szczegóły: tabela „Testy” karty E6 i wiersze G6p, G6p2 w `testy.md` 3a
(kolumna „przechodzi do produktu”: autoryzacja, IDOR, przepływy kont, k6, OWASP ZAP, schemat
Better Auth; TOTP, passkeys, role i panel administratora, audyt). Wymagania z `gate: G6`
w `docs/wymagania.yaml`.

Zasady bramki: pierwszy PR etapu tworzy `gates/G<nr>.yaml` (sprawdzenia według `testy.md`
i tabeli „Testy” karty etapu) i job `gate-next` w `ci.yml`; zaliczenie to
`docs/gates/G<nr>.md` i `G<nr>.passed.json` z `scripts/gate_pass.py` po zielonym CI na
`main` (dowód `ci` albo `mixed`, gdy potrzebne są przebiegi na stagingu). Kryteriów nie
osłabiasz; próg, którego nie da się osiągnąć, zostaje niezaliczony z uczciwym raportem
(✅ tylko z dowodem, ⚠️ bez dowodu).

## 6. Pliki: twoje i nie twoje

- **Twoje** (tylko ty je zmieniasz w czasie tej rozmowy): `goatcash/users/`, `goatcash/http_api/{auth,account}.py` i nowe `http_api/admin*.py`, `apps/web/lib/auth.ts`, `apps/web/app/konto/` i nowa trasa panelu administratora, `infra/compose/staging/ensure-api-role.sh` (tylko #140, po próbnym scaleniu z E19), testy k6 i ZAP, `scripts/gate_guard.py`, `scripts/gate.py` i ich testy (#60–#62).
- **Nie dotykasz:** `goatcash/signals/`, `brain/`, `news/`, `bot_core/`, `marketdata/`, pliki sygnałów w `apps/web` (`PlanTransakcji`, `WykresPrzyszlosci`, `app/sygnaly/`, `lib/sygnaly.ts`), migracje zajęte przez otwarte PR-y.
- Pliki wspólne (`koordynacja.md`, „Pliki wspólne”): tylko własne sekcje i minimalne miejsca.

## 7. Podział na PR-y (propozycja, popraw według faktów)

1. **PR 1 (E6):** TOTP, passkeys, role, panel administratora, audyt, zgody, `RateLimit-*`,
   #230, #196, migracja (pierwszy wolny numer), `gates/G6.yaml` i `gate-next`; niezależny
   recenzent (logowanie, uprawnienia).
2. **PR 2 (E6):** k6, ZAP, IDOR na wszystkich endpointach, #139, #140; dowód G6 (mały PR z
   `G6.passed.json` poza limitem).
3. **PR 3 (E6, kontrola bramek):** #60, #61, #62 z testami i niezależnym recenzentem.

Przy domknięciu etapu: statusy ✅ z dowodami w roadmapie (karta etapu; status ⏸ → ⬜ przy
starcie, ✅ przy zaliczeniu) i w `testy.md` (sekcja 3), twoje wiersze w `inwentaryzacja.md`,
README i README.pl (status; pilnuje `scripts/tests/test_readme_status.py`; przy konflikcie
z inną rozmową aktualizujesz po jej scaleniu), `docs/lekcje.md` (nowe pozycje na końcu).

## 8. Raport i wznowienie

- Po każdym kroku aktualizujesz swój plik stanu `docs/produkt/stan/02.md` (PR-y, dowody,
  decyzje, co dalej).
- Przy limicie: zapisz stan, wypchnij gotową gałąź i zaplanuj wznowienie `send_later` za
  60 minut z treścią: „Kontynuuj rozmowę 02 ścieżki produktu według
  docs/produkt/stan/02.md”.
- **Na koniec rozmowy raport dla właściciela (krótko):** co zaliczone (bramka, dowód, PR-y),
  co zostało (punkty inwentaryzacji z powodem), wynik testów z liczbami (także gdy wynik jest
  słaby), lista decyzji i kroków właściciela (każda z rekomendacją, kosztem i informacją, czy
  da się cofnąć).

Spodziewane sprawy właściciela: krok Resend (konto, domena, DNS; runbook
`docs/runbooks/logowanie-i-ai-staging.md`, sekcja 7), bez którego rejestracja e-mailem jest na
stagingu wyłączona; ewentualnie krok na serwerze dla #139.
