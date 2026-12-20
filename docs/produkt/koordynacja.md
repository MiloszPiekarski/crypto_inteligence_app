# Koordynacja rozmów w ścieżce produktu

Stały dokument dla każdej rozmowy, która pracuje na tym repozytorium od 16.12.2026 (ADR-0013).
Kilka rozmów asystenta działa naraz, każda autonomicznie i każda sama scala swoje PR-y. Ten
plik mówi, kto czego jest właścicielem, jak nie wejść sobie w drogę i co sprawdzić przed
pracą. Zmienia go tylko rozmowa koordynacyjna (01). Rozmowa produktu nie edytuje tabel tego
pliku (dwie rozmowy zmieniające sąsiednie wiersze dają konflikt w git): start, gałęzie, koniec
i swoje uzgodnienia zapisuje we **własnym pliku stanu `docs/produkt/stan/NN.md`**, a rozmowa 01
przenosi to do tabel.

## Wersja z pracy inżynierskiej

Praca inżynierska opisuje aplikację w wersji **`4564d2e`** (`main`, 16.12.2026, PR #346:
„fix(E12b): shadow z poprawką CVE-2026-150246 w obrazie web”), ostatniej przed powrotem do
produktu. **Zrzuty ekranu, liczby i opisy w pracy dotyczą tej wersji**, nie późniejszego
`main`. Odtworzenie: `git checkout praca-inzynierska` (albo `git checkout 4564d2e`).

Tag `praca-inzynierska` (adnotowany, `07c4d45` → `4564d2e`) utworzył właściciel 17.12.2026
(sesja asystenta w chmurze nie może wypychać tagów; próba 16.12.2026 odrzucona przez serwer
pośredniczący sesji); sprawdzony przez `git ls-remote` i API GitHuba. Usunięcie, gdyby było
potrzebne: `git push origin :refs/tags/praca-inzynierska`.

## Aktywne rozmowy

Stan 19.12.2026 (aktualizuje rozmowa 01 na podstawie plików stanu).

| Rozmowa                                | Zakres                                               | Gałęzie                                                         | Etykiety PR                                              | Właściciel modułów i plików (tylko ta rozmowa je zmienia)                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                   | Stan                                                                                                                                                                                                                                                 |
| -------------------------------------- | ---------------------------------------------------- | --------------------------------------------------------------- | -------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| 01 koordynacja (ADR-0013)              | inwentaryzacja, przełącznik, koordynacja, prompty    | `claude/produkt-*`                                              | `documentation`, `E11` (precedens S3; wyjątek, ADR-0013) | `docs/produkt/`, `docs/adr/0013-*`, `gates/requirements.yaml` (mapa i reguła przejściowa), sekcja „Ścieżka produktu: koordynacja” w `docs/stan-pracy.md`, sekcja „Tryb ścieżki produktu” w `CLAUDE.md`                                                                                                                                                                                                                                                                                                                                                                                                                                                                                      | zadania startowe zrobione 17.12.2026 (#348, #353, #357, #367); koordynuje dalej                                                                                                                                                                      |
| 02 API, konta, bezpieczeństwo (E6, G6) | pełny E6, zgłoszenia #60–#62, #139, #140, #196, #230 | `claude/E6-*`                                                   | `E6`                                                     | `goatcash/users/`, `http_api/{auth,account}.py`, nowe `http_api/admin*.py`, `apps/web/lib/auth.ts`, `apps/web/app/konto/` i trasa panelu administratora, `infra/compose/staging/ensure-api-role.sh` (#140), testy k6 i ZAP, `scripts/gate_guard.py`, `scripts/gate.py` i ich testy (#60–#62); stan w `docs/produkt/stan/02.md`                                                                                                                                                                                                                                                                                                                                                              | G6 zaliczona 18.12.2026; po wznowieniu: #385, #388, #390, #392 (audyt panelu, ZAP) i #398–#400 (`staging-admin.yml`: rola administratora bez Tailscale, odczyt do #139); zostaje E6-8 po G20a, #139 i sprawy właściciela (`docs/produkt/stan/02.md`) |
| 03 dane i cechy (E4, E5; G4, G5)       | pełne E4 i E5 na danych minutowych M1                | `claude/E4-*`, `claude/E5-*`                                    | `E4`, `E5`; PR przygotowania bez etykiety etapu          | `marketdata/config/universe.toml` (po uzgodnieniu z Mózgiem AI, W5), nowe adaptery danych dodatkowych w `marketdata/_impl/`, token bucket, migracja agregatów ciągłych i retencji, `features/` poza zbiorem minutowym M2, workflow testu kontraktowego; stan w `docs/produkt/stan/03.md`                                                                                                                                                                                                                                                                                                                                                                                                    | przygotowanie 18.12 (#384); od 19.12 na polecenie właściciela kod E4 niezależny od G20a (wersje świec E4-16, token bucket E4-8 wyłączony flagą do po G20a, test kontraktowy E4-14 na runnerach GitHuba); reszta E4 po G20a                           |
| Sygnały E19 (ADR-0011)                 | kroki S10b–S13 i dalsze S                            | `claude/E19-*`                                                  | `E19a`, `E19b`, `E19c` (dawne #341–#345 z `E11` scalone) | `goatcash/signals/`, `marketdata/_impl/derivatives.py`, `marketdata/_impl/quarterly.py`, `http_api/signals.py`, `alerts/` (E19c), `ml/sygnaly/`, `apps/web/components/{PlanTransakcji,WykresPrzyszlosci}.tsx`, `apps/web/app/sygnaly/`, `apps/web/lib/sygnaly.ts`, `apps/web/lib/wahania.ts`, `apps/web/components/PrognozaWahan.tsx`, `http_api/volatility.py`, panel „Co może się stać” (`http_api/outlook.py`, `apps/web/components/PerspektywaCeny.tsx`, `signals/_impl/outlook_recal.py`; przejęte od rozmowy 04 w S27d, 20.12.2026), migracje 0013–0014, 0022 (S25) i 0025 (S27b), tabela S w roadmapie i karta E19, sekcje S na górze `stan-pracy.md`, koniec `docs/praca/metody.md` | trwa                                                                                                                                                                                                                                                 |
| Mózg AI E20/E21 (ADR-0012)             | kroki M0–M7 (M7 = bot E14)                           | `claude/tender-ptolemy-*`, potem `claude/E20-*`, `claude/E21-*` | `documentation`, `E11` (M0, #347); od M1: `E20a`…        | `goatcash/brain/`, `goatcash/stream/` (w tym zbieranie newsów `stream/_impl/news.py`), planowany `goatcash/news/` (M5), `goatcash/bot_core/`, `services/executor/`, zbiór minutowy w `features`, silnik minutowy w `backtest`, `docs/dokumentacja/mozg-ai.md`, sekcja „Ścieżka Mózgu AI” i karty E20, E21 w roadmapie, `testy.md` 3c, wpisy E20a–E21c w `gates/requirements.yaml`                                                                                                                                                                                                                                                                                                           | trwa (M1)                                                                                                                                                                                                                                            |
| Interfejs E12d                         | fale poprawek interfejsu na prośbę właściciela       | `claude/ux*`, `claude/frontend-kinowy*`                         | `E12d`                                                   | `apps/web/` poza plikami sygnałów i Mózgu AI; `docs/frontend-kinowy/`                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                       | uruchamiana na prośbę                                                                                                                                                                                                                                |
| Dependabot                             | aktualizacje zależności                              | `dependabot/*`                                                  | `dependencies`                                           | scala wyłącznie zadanie codziennego przeglądu (sekcja „Dependabot”)                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                         | stałe                                                                                                                                                                                                                                                |

Rozmowy produktu 02–11: sekcja „Podział na rozmowy”; ich bieżący stan: `docs/produkt/stan/NN.md`.

## Podział na rozmowy

Kolejność według roadmapy i grafu bramek. Szczegóły punktów: `docs/produkt/inwentaryzacja.md`
(„Przypisanie do rozmów”). Prompty: `docs/produkt/rozmowy/NN-*.md`. Najwyżej 3–4 rozmowy naraz,
licząc trwające (E19, Mózg AI); rozmowa E12d i Dependabot się nie liczą.

| Nr  | Rozmowa                               | Etapy, pełne bramki                  | Start                                                                                                     | Własne moduły i pliki (nowe albo przejęte)                                                                                                                                                             | Nie dotyka                                                                                  |
| --- | ------------------------------------- | ------------------------------------ | --------------------------------------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ | ------------------------------------------------------------------------------------------- |
| 02  | API, konta i bezpieczeństwo aplikacji | E6 → G6; `tech-debt` kontroli bramek | **od razu** (G2, G3 zaliczone)                                                                            | `goatcash/users/`, `http_api/{auth,account}.py`, nowe `http_api/admin*.py`, `apps/web/lib/auth.ts`, `apps/web/app/konto/`, testy k6 i ZAP, `scripts/gate_guard.py` (#60, #61), `scripts/gate.py` (#62) | `signals/`, `brain/`, `bot_core/`, `marketdata/`, pliki sygnałów w `apps/web`               |
| 03  | Dane i cechy pełne                    | E4 → G4, E5 → G5                     | po G20a (M1: websockety i 1 min); E5 po G4 i G20b                                                         | `marketdata/` poza plikami E19 (uniwersum, dane dodatkowe, token bucket, agregaty), `features/` poza zbiorem minutowym M2, workflow testu kontraktowego                                                | `goatcash/stream/`, `derivatives.py`, `quarterly.py`, `signals/`, `brain/`                  |
| 04  | Agenci, ML i fuzja pełne              | E7 → G7, E8 → G8, E9 → G9            | po G5                                                                                                     | `goatcash/agents/`, `goatcash/ml/`, `goatcash/fusion/`, `ledger/`                                                                                                                                      | `signals/`, `brain/`, `bot_core/`                                                           |
| 05  | LLM i zdarzenia                       | E10 → G10, E10a → G10a               | po G4 i G21b (M5: newsy, analityk LLM); budżet LLM (W3)                                                   | `goatcash/llm/`, nowy `goatcash/events/`                                                                                                                                                               | `goatcash/news/` (Mózg AI), `signals/`                                                      |
| 06  | Backtest pełny i samouczenie          | E11 → G11, E11a → G11a               | po G9 i G20b (M2: silnik minutowy); warunek: brak otwartych PR-ów E19/Mózgu AI z `E11`                    | `goatcash/backtest/` poza silnikiem minutowym M2, nowy `goatcash/learning/`, `http_api/backtests.py`; przywraca `E11: [G5, G9]`                                                                        | silnik minutowy i rejestr prób (Mózg AI)                                                    |
| 07  | Frontend pełny                        | E12 → G12 (przejmuje E12d)           | po G6, G9, G10, G11 (najpierw narzędzia testów UI, EN, motywy, PWA; widoki także po M5)                   | `apps/web/` poza plikami sygnałów i Mózgu AI; pierwszy PR przywraca `E12d` do pełnego                                                                                                                  | `apps/web/components/{PlanTransakcji,WykresPrzyszlosci}.tsx`, ekrany karty decyzji (M5)     |
| 08  | Alerty                                | E13 → G13                            | po G9, G6, G12                                                                                            | `goatcash/alerts/` (reguły, ewaluator, kanały) w uzgodnieniu z E19c i M5                                                                                                                               | kolejka powiadomień sygnałów E19c (rozszerza, nie zmienia)                                  |
| 09  | Bezpieczeństwo, wydajność, odporność  | E15 → G15                            | po G12, G13, G14b (G14b: krok M7)                                                                         | `docs/bezpieczenstwo/` (ASVS), k6, Toxiproxy, `docs/runbooks/`, SBOM w `ci.yml`                                                                                                                        | kod modułów (poprawki zgłasza właścicielom albo robi małymi PR-ami z ich zgodą w tym pliku) |
| 10  | Produkcja i utrzymanie                | E16 → G16, E17 (mini-bramki)         | po G15; **twardy stop**: koszt serwera produkcyjnego                                                      | `infra/` (production), `deploy-*.yml`, dokumentacja użytkownika, teksty prawne                                                                                                                         | staging bez potrzeby                                                                        |
| 11  | Skaner Solana                         | E18 → G18                            | po G16, G13, G11a; klucz Helius                                                                           | nowy `goatcash/onchain/`                                                                                                                                                                               | reszta                                                                                      |
| –   | Bot                                   | E14a–c                               | **nie ma osobnej rozmowy**: E14 to kroki M6–M7 Mózgu AI (ADR-0012); wielu użytkowników bota w rozmowie 10 | —                                                                                                                                                                                                      | —                                                                                           |

Graf zależności (strzałka = „wymaga bramki”; w nawiasach kroki Mózgu AI):

```text
G2,G3 ──► 02 (G6) ─────────────────────────────────────────────┐
G19a ──► M1 (G20a) ──► 03/E4 (G4) ──► 03/E5 (G5) ──► 04 (G7 ──► G8 ──► G9) ─┬─► 06 (G11 ──► G11a)
          │             │               ▲ M2 (G20b)                         │
          │             └─────────────► 05 (G10 ──► G10a) ◄── M5 (G21b)    │
          │                                                                 ▼
          └─► M2 ─► M3 ─► M4 ─► M5 ─► M6 ─► M7 (G14b, G14c)        07 (G12) ◄── G6, G9, G10, G11
                                                                          │
                                               08 (G13) ◄── G9, G6, G12 ◄─┘
                                               09 (G15) ◄── G12, G13, G14b
                                               10 (G16) ◄── G15 ; E17 ◄── G16
                                               11 (G18) ◄── G16, G13, G11a
```

**Równolegle od razu:** rozmowa 02 obok trwających E19 i Mózgu AI (razem 3). Kolejna (03) dopiero
po G20a; jeśli wtedy E19 już się skończy, 03 i 02 mogą biec razem z Mózgiem AI.

## Etykiety PR i reguła przejściowa

- `gate-guard` czyta `gates/requirements.yaml` z `main` (ścieżka `produkt` od przełącznika,
  ADR-0013). PR rozmowy produktu ma etykietę swojego etapu (`E4`, `E6`…); etap startuje dopiero,
  gdy wymagane pełne bramki mają dowód, inaczej `gate-guard` jest czerwony (to celowe).
- **Reguła przejściowa** (ADR-0013 pkt 4; komentarz w `requirements.yaml`): `E11` → G19a,
  `E19a` → G19a, `E19b` → G19a i G19b, `E12d` → G19b. Etykiety `E11` używają tylko otwarte już
  PR-y E19 i Mózgu AI oraz dwa PR-y rozmowy 01 (dokumentacja i przełącznik, przed
  przełącznikiem); **nowe PR-y nie dostają `E11`** poza rozmową 06 (ścieżka sygnałów:
  `E19a/b/c`, decyzja S3; Mózg AI: `E20a`… od M1). **Zalecenie dla rozmów E19 i Mózgu AI:**
  przy najbliższej okazji (własna decyzja tych rozmów) zmienić etykietę własnych otwartych
  PR-ów z `E11` na `E19a`/`E19c` (zielone w obu mapach); wtedy wpis przejściowy `E11` można
  usunąć wcześniej (recenzja przełącznika, ustalenie 2).
- **PR-y rozmowy 01 (od 19.12.2026, decyzja asystenta, zgoda ogólna właściciela 16.12.2026):**
  etykieta `documentation` i `E0` (mapa `[]`), wyłącznie dla zmian w `docs/produkt/`, sekcji
  „Ścieżka produktu: koordynacja” w `docs/stan-pracy.md` i `docs/adr/0013-*`; inna rozmowa
  `E0` nie używa. Uczciwie: rozmowa 01 dała `E11` sześciu swoim PR-om po przełączniku (#353,
  #357, #367, #379, #383, #393), a #377 (poprawka testu E12d) też miał `E11`, wbrew regule
  wyżej (audyt 19.12.2026). Dziś żaden otwarty PR nie ma `E11`; powrót do pełnego wpisu
  `E11: [G5, G9]` wymaga zmiany `scripts/tests/test_gate_guard.py` i niezależnego recenzenta,
  więc robi go rozmowa 01 osobnym PR-em po tygodniu pomiaru G20a (po 24.12.2026).
- **Mózg AI `E20a`–`E21c`** (od 17.12.2026, decyzja M36): wpisy w obu mapach. Etykieta kroku
  wymaga bramki poprzedniego (`E20a`: G19a, `E20b`: G20a…), więc praca kroku M2 idzie pod
  `E20b` dopiero po G20a; po zaliczeniu bramki etykieta starszego kroku służy tylko poprawkom
  utrzymaniowym tego kroku (jak `E19c`), nie pracy kolejnego (recenzja M36).
- **`E12d`** wpuszcza tylko poprawki trwającej rozmowy interfejsu; praca pełnego E12
  (rozmowa 07) zaczyna się po G6, G9, G10, G11 pod `E12b`/`E12c`.
- **Poprawki utrzymaniowe** (CVE, błąd na stagingu) w kodzie etapu bez pełnej bramki:
  etykieta trwającej rozmowy, która jest właścicielem pliku (frontend `E12d`, sygnały `E19a`
  albo `E19c`, Mózg AI `E20a`…), a dla API i kont `E6` (G2, G3). Bez etykiety etapu PR
  przechodzi tylko z `dependencies` (Dependabot).
- **Zmiana mapy** (nowy etap, powrót wpisu do pełnego): niezależny recenzent i przed
  wypchnięciem **symulacja `gate_guard` dla wszystkich otwartych PR-ów** na nowej mapie:

  ```bash
  git fetch --unshallow origin 2>/dev/null; git fetch origin main
  export GH_TOKEN=$(gh auth token)
  gh api 'repos/MiloszPiekarski/crypto_inteligence_app/pulls?state=open&per_page=100' \
    --jq '.[] | "\(.number) \([.labels[].name]|join(" "))"' | while read -r nr labels; do
    uv run -q --frozen python scripts/gate_guard.py --ref origin/main --labels $labels >/dev/null 2>&1 \
      && echo "#$nr zielony" || echo "#$nr CZERWONY ($labels)"; done
  ```

  `gate_guard.py` czyta mapę z drzewa roboczego, więc uruchomienie na gałęzi ze zmienioną mapą
  pokazuje wynik po scaleniu. Każdy „CZERWONY”, który był zielony na `main`, blokuje
  wypchnięcie. Wynik idzie do opisu PR.

## Migracje Alembic

Dotąd (E19, Mózg AI): numer kolejny po `main`, a przy łańcuchu PR-ów (S12a → S13) kolejne
numery w gałęziach ułożonych jedna na drugiej; Mózg AI ustala numer „na aktualnym `main`
w chwili PR” (ADR-0012, decyzja M6). Numery zmieniają się z każdym scaleniem (16.12.2026
wieczorem `main` kończył się na 0014, a 0015 rezerwował otwarty PR #349), więc ten plik nie
podaje stałego „pierwszego wolnego numeru”: ustalasz go zawsze według zasady 2.

Zasady:

1. Migracja ma nazwę `v<NNNN>_<opis>.py`, `revision = "NNNN"`, `down_revision` = poprzedni
   numer (pilnuje `services/platform/tests/migrations/test_migration_heads.py`: jedna głowa,
   numery bez luk, nazwa zgodna z numerem; test bez bazy, w każdym PR).
2. **Numer wybierasz przed PR:** ostatni numer na `main` i numery w otwartych PR-ach
   (`gh api …/pulls/<nr>/files` dla każdego otwartego PR z plikami w
   `migrations/versions/`); bierzesz pierwszy wolny i piszesz go w opisie PR („rezerwuje
   migrację NNNN”).
3. **Przed scaleniem** (gałąź aktualna względem `main`): jeśli ktoś scalił migrację o tym
   samym numerze, przenumeruj własną (nazwa pliku, `revision`, `down_revision`, test
   migracji) na kolejny wolny i puść CI jeszcze raz. Nie zmieniasz cudzej migracji.
4. Migracja tylko dodaje (nowe tabele, kolumny, indeksy); zmiana albo usunięcie cudzej tabeli
   wymaga zgody rozmowy-właściciela zapisanej w jej pliku stanu (dla E19 i Mózgu AI: ich sekcja
   w `stan-pracy.md`).
5. Konta baz (`infra/compose/staging/ensure-*-role.sh`) zmieniają się razem z migracją,
   z asercją uprawnień (wzór z E7 i E19); konflikt w tych plikach rozwiązujesz po swojej
   stronie.

## Pliki wspólne

Wspólne są m.in.: `CLAUDE.md`, `docs/stan-pracy.md`, `docs/dokumentacja/{roadmapa,testy,fundamenty}.md`,
`docs/wymagania.yaml`, `docs/lekcje.md`, `gates/requirements.yaml`, `.github/workflows/ci.yml`,
`packages/contracts/openapi/openapi.json` i `packages/contracts/src/api.ts`,
`services/platform/src/goatcash/http_api/{app,schemas}.py`, `apps/web/lib/typy.ts`,
`apps/web/e2e/kino.spec.ts`, `infra/compose/staging/*`.

1. **Własne sekcje, minimalne zmiany.** Rozmowy produktu prowadzą stan w `docs/produkt/stan/NN.md`
   i nie piszą w `stan-pracy.md` (pisze tam rozmowa 01 i, jak dotąd, E19 i Mózg AI we
   własnych sekcjach); w roadmapie: karta swojego etapu i jej wiersze statusu;
   w `testy.md`: wiersz swojej bramki. Nie przeformatowujesz cudzych akapitów ani tabel.
2. **Dopisywanie zamiast przepisywania:** nowe endpointy, schematy i typy dopisujesz na końcu
   bloków albo w nowych plikach (np. `http_api/<moduł>.py` + jedna linia `include_router`),
   kontrakt OpenAPI generujesz skryptem, a nie ręcznie.
3. **Próbne scalenie przed wypchnięciem** z każdą otwartą gałęzią `claude/*`:

   ```bash
   git fetch origin
   for b in $(git branch -r --list 'origin/claude/*' | grep -v HEAD); do
     git merge-tree --write-tree HEAD "$b" >/dev/null 2>&1 || echo "konflikt z $b"; done
   ```

   Konflikt rozwiązujesz po swojej stronie (inne miejsce wstawki, mniejsza zmiana); jeśli się
   nie da, zapisujesz to w swoim pliku stanu i czekasz na scalenie tamtego PR.
4. Nie ruszasz cudzych gałęzi, PR-ów, etykiet ani plików z cudzych otwartych PR-ów.

## CI i wdrożenie

- Pełne CI trwa ok. godziny. Pracujesz lokalnie i wypychasz gotową paczkę; poprawki do tego
  samego PR zbierasz w jeden commit. `ci.yml` anuluje zastąpione przebiegi w PR
  (`cancel-in-progress` dla `pull_request`), na `main` każdy commit ma pełny przebieg.
- `deploy-staging.yml` ma grupę `staging-server` bez anulowania: wdrożenia idą jedno po
  drugim. Nie scalaj dwóch PR-ów pod rząd w minutę; po scaleniu sprawdź CI i wdrożenie na
  `main` swojego commitu, zanim scalisz następny.
- Czerwony `main` po twoim scaleniu naprawiasz natychmiast (PR z poprawką), zanim scalisz
  cokolwiek innego. Czerwony `main` z cudzego PR: zapisz w swoim pliku stanu, nie
  naprawiaj cudzego kodu bez potrzeby.
- Długie bramki (72 h, 7, 14, 30 dni na stagingu) i workflow na stagingu (`*-report.yml`,
  `llm-eval.yml`) uruchamia rozmowa-właściciel bramki; nie uruchamiaj dwóch ciężkich
  raportów na serwerze staging naraz (sprawdź `gh api …/actions/runs?status=in_progress`).
- **Tydzień pomiaru G20a (do 24.12.2026 16:00 UTC; prośba Mózgu AI, raport z #391):** p95 CPU
  serwera staging to 63,5% przy progu 70%, a podnosi je głównie cogodzinny przebieg workera
  (`features.ready` → dowody, oceny, narracje; ok. 3 min/h ponad 60%). Do tego terminu nie
  dokładasz pracy do cogodzinnego przebiegu workera, nie dodajesz cyklicznych zadań ani nowych
  usług na stagingu, nie uruchamiasz skanów ani raportów na serwerze (poza rozmową-właścicielem
  G20a) i scalasz tylko to, co gotowe (każde wdrożenie to pojedyncze minuty do 82%). Rozłożenie
  przebiegu workera w czasie: po G20a, przez właściciela kodu workera.
- Nowa bramka trafia do `ci.yml` jako job `gate-next` (poza `ci-ok`) do zaliczenia, potem do
  macierzy `gate` (`ci.yml`, komentarz na początku) **i do jednej z 4 grup joba `gate-macos`**
  (G1, panel z Playwright, dane i infrastruktura, modele i sygnały; `testy.md`, sekcja 4).
  `scripts/tests/test_workflows.py` pada, gdy bramka z `gate` nie biegnie na macOS dokładnie
  raz. Dwie rozmowy z `gate-next` naraz: każda dodaje własny wiersz macierzy `gate-next`,
  bez zmiany cudzych.
- Bramki na macOS biegną w PR tylko z etykietą `macos` (decyzja właściciela 16.12.2026);
  dodaj ją, gdy PR zmienia skrypty powłoki, `Makefile`, `gates/` albo joby bramek w `ci.yml`.
  Etykieta dodana po wypchnięciu nie uruchamia CI: dodaj ją przed ostatnim pushem albo
  uruchom `ci.yml` ręcznie na swojej gałęzi (`workflow_dispatch`, pełny przebieg).
- Kolejka macOS: konto ma 5 równoległych runnerów macOS, a `main` puszcza 4 joby macOS na
  przebieg (`gate-macos`), przebiegi na `main` idą jeden po drugim. Wdrożenie staging czeka
  na `ci-ok` swojego commitu najwyżej 120 min (`scripts/ci/wait-for-ci.sh`); gdy kilka
  scaleń przyjdzie naraz, wdrożenie starszego commitu może się poddać, a następne wdroży
  już nowszy stan (tak było 16.12.2026 po #345). Sprawdź, czy staging ma commit, którego
  oczekujesz, zanim uznasz wdrożenie za zrobione.

## Dependabot

Reguła z PR #240 (zgoda właściciela 07.12.2026: „scalaj Dependaboty sam według reguły
2 tygodni”): asystent scala PR `dependabot[bot]` przez API, gdy wersja docelowa ma co najmniej
14 dni od wydania, po przejrzeniu diffu, aktualizacji gałęzi i zielonych `ci-ok`,
`gate-guard` i CodeQL; potem sprawdza `ci` i `deploy-staging` na `main`. **Scala tylko
zadanie codziennego przeglądu (08:17 UTC);** pozostałe rozmowy nie scalają PR-ów Dependabota
(żeby nie ścigać się o kolejkę wdrożeń). Gdy aktualizacja psuje moduł którejś rozmowy, przegląd
zgłasza to jako zgłoszenie GitHub z etykietą etapu tej rozmowy.

## Zanim zaczniesz (każda nowa rozmowa, 5 kroków)

1. **Repo i gałęzie:** `git fetch --unshallow origin 2>/dev/null; git fetch origin`; lista
   otwartych PR-ów z etykietami i plikami (`gh api 'repos/…/pulls?state=open&per_page=100'`,
   `gh api …/pulls/<nr>/files`); porównaj z tabelą „Aktywne rozmowy” i dopisz siebie.
2. **Stan `main`:** ostatnie przebiegi `ci.yml` i `deploy-staging.yml` na `main` (zielone?),
   zgłoszenia otwarte (`gh api 'repos/…/issues?state=open'`), dowody bramek
   (`docs/gates/*.passed.json`) wymaganych przez twój etap (`gates/requirements.yaml`,
   mapa `produkt`).
3. **Dokumenty:** `CLAUDE.md` (zwłaszcza „Tryb ścieżki produktu”), `docs/stan-pracy.md`,
   `docs/lekcje.md`, ten plik, twoje wiersze w `docs/produkt/inwentaryzacja.md`, karta etapu
   w roadmapie i pełna bramka w `testy.md`.
4. **Własność i migracje:** które pliki są twoje (tabela wyżej), czy któryś z nich jest
   w cudzym otwartym PR (jeśli tak, uzgodnienie zapisane w twoim pliku stanu albo czekanie), pierwszy
   wolny numer migracji.
5. **Plan:** 1–3 PR-y etapu z listą plików, zapisany w twoim pliku stanu `docs/produkt/stan/NN.md` (bez
   czekania na akceptację: tryb ścieżki produktu); punkty inwentaryzacji, które zamkniesz,
   i te, które zostają (z powodem).

## Raport i wznowienie

- Po każdym kroku: własny plik stanu `docs/produkt/stan/NN.md` (co zrobione, PR-y, dowody, co dalej,
  decyzje asystenta z uzasadnieniem, sprawy właściciela).
- Przy domknięciu etapu: statusy w roadmapie i `testy.md`, `docs/gates/G<nr>.md`
  i `G<nr>.passed.json`, wiersze w `inwentaryzacja.md`, README (status), `docs/lekcje.md`.
- Przy limicie rozmowy: zapisz stan w swojej sekcji, wypchnij gotową gałąź, zaplanuj
  wznowienie `send_later` za 60 minut z treścią „Kontynuuj rozmowę NN ścieżki produktu
  według docs/produkt/stan/NN.md”.
- Na koniec rozmowy: krótki raport dla właściciela (co zaliczone z dowodem, co zostało, lista
  jego decyzji z rekomendacją, kosztem i odwracalnością).
