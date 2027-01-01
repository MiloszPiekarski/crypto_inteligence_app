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

Stan 20.12.2026 (aktualizuje rozmowa 01 na podstawie plików stanu).

| Rozmowa                                | Zakres                                                           | Gałęzie                                                         | Etykiety PR                                                                  | Właściciel modułów i plików (tylko ta rozmowa je zmienia)                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                          | Stan                                                                                                                                                                                                                        |
| -------------------------------------- | ---------------------------------------------------------------- | --------------------------------------------------------------- | ---------------------------------------------------------------------------- | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| 01 koordynacja (ADR-0013)              | inwentaryzacja, przełącznik, koordynacja, prompty                | `claude/produkt-*`                                              | `documentation` + `E0` (od 19.12.2026; wcześniej `E11`, patrz „Etykiety PR”) | `docs/produkt/`, `docs/adr/0013-*`, `gates/requirements.yaml` (mapa i reguła przejściowa), sekcja „Ścieżka produktu: koordynacja” w `docs/stan-pracy.md`, sekcja „Tryb ścieżki produktu” w `CLAUDE.md`                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                             | zadania startowe 17.12.2026 (#348, #353, #357, #367); potem #377, #379, #383, #393, #402 (audyt, jakość wyników), #432 (reguła przyspieszenia); koordynuje dalej                                                            |
| 02 API, konta, bezpieczeństwo (E6, G6) | pełny E6, zgłoszenia #60–#62, #139, #140, #196, #230             | `claude/E6-*`                                                   | `E6`                                                                         | `goatcash/users/`, `http_api/{auth,account}.py`, nowe `http_api/admin*.py`, `apps/web/lib/auth.ts`, `apps/web/app/konto/` i trasa panelu administratora, `infra/compose/staging/ensure-api-role.sh` (#140), testy k6 i ZAP, `scripts/gate_guard.py`, `scripts/gate.py` i ich testy (#60–#62); stan w `docs/produkt/stan/02.md`                                                                                                                                                                                                                                                                                                                                                                                                     | G6 zaliczona 18.12.2026; potem #385, #388, #390, #392, #398–#400, #403 (2FA administratora), #412 (ZAP), #415 (dziennik audytu); w toku #439 (#139 fluentd, E6-8 WebSocket, cotygodniowy ZAP)                               |
| 03 dane i cechy (E4, E5; G4, G5)       | pełne E4 i E5 na danych minutowych M1                            | `claude/E4-*`, `claude/E5-*`                                    | `E4`, `E5`; PR przygotowania bez etykiety etapu                              | `marketdata/config/universe.toml` (po uzgodnieniu z Mózgiem AI, W5), nowe adaptery danych dodatkowych w `marketdata/_impl/`, token bucket, migracja agregatów ciągłych i retencji, `features/` poza zbiorem minutowym M2, workflow testu kontraktowego; stan w `docs/produkt/stan/03.md`                                                                                                                                                                                                                                                                                                                                                                                                                                           | kod E4: #407 (wersje ceny referencyjnej, migracja 0024), #410 (wspólny limit zapytań za flagą, wyłączony); od 20.12 pełne E4 i E5 bez czekania (reguła przyspieszenia), scalenia na stagingu według zasady tygodnia pomiaru |
| 04 agenci, ML i fuzja (E7–E9)          | pełne E7, E8, E9                                                 | `claude/E7-*`, `claude/E8-*`, `claude/E9-*`                     | `E7`, `E8`, `E9`                                                             | według „Podział na rozmowy” (wiersz 04); lista `DIRECTION_PROVEN` w fuzji i jej lustro w panelu tylko w uzgodnieniu z E19                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                          | start 20.12.2026 (reguła przyspieszenia); plik stanu `docs/produkt/stan/04.md` powstaje w pierwszym PR                                                                                                                      |
| 05 LLM i zdarzenia (E10, E10a)         | pełne E10, E10a                                                  | `claude/E10-*`                                                  | `E10`, `E10a`                                                                | według „Podział na rozmowy” (wiersz 05); W3 zatwierdzone 29.12 (5 USD/mies., limit w kodzie, ADR-0012)                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                             | start 20.12.2026; plik stanu `docs/produkt/stan/05.md` powstaje w pierwszym PR                                                                                                                                              |
| 06 backtest i samouczenie (E11, E11a)  | pełne E11, E11a                                                  | `claude/E11-*`                                                  | `E11`, `E11a`                                                                | według „Podział na rozmowy” (wiersz 06)                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                            | start 20.12.2026; plik stanu `docs/produkt/stan/06.md` powstaje w pierwszym PR                                                                                                                                              |
| 07 frontend pełny (E12)                | pełne E12                                                        | `claude/E12-*`                                                  | `E12b`, `E12c`                                                               | według „Podział na rozmowy” (wiersz 07); pliki sygnałów, Mózgu AI i kont nie są jej                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                | start 20.12.2026; plik stanu `docs/produkt/stan/07.md` powstaje w pierwszym PR                                                                                                                                              |
| 08 alerty (E13)                        | pełne E13                                                        | `claude/E13-*`                                                  | `E13`                                                                        | według „Podział na rozmowy” (wiersz 08); granica z E19c w `alerts/` ustalana przez rozmowę 01                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                      | start 20.12.2026; plik stanu `docs/produkt/stan/08.md` powstaje w pierwszym PR                                                                                                                                              |
| 09 bezpieczeństwo, wydajność (E15)     | pełne E15                                                        | `claude/E15-*`                                                  | `E15`                                                                        | według „Podział na rozmowy” (wiersz 09); ciężkie testy na stagingu tylko w oknie uzgodnionym z rozmową 01                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                          | start 20.12.2026; plik stanu `docs/produkt/stan/09.md` powstaje w pierwszym PR                                                                                                                                              |
| 10 produkcja i utrzymanie (E16, E17)   | pełne E16, E17                                                   | `claude/E16-*`, `claude/E17-*`                                  | `E16`, `E17`                                                                 | według „Podział na rozmowy” (wiersz 10); twardy stop na koszty                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                     | start 20.12.2026; plik stanu `docs/produkt/stan/10.md` powstaje w pierwszym PR                                                                                                                                              |
| 11 skaner Solana (E18)                 | pełne E18                                                        | `claude/E18-*`                                                  | `E18`                                                                        | według „Podział na rozmowy” (wiersz 11); klucz Helius: właściciel                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                  | start 20.12.2026; plik stanu `docs/produkt/stan/11.md` powstaje w pierwszym PR                                                                                                                                              |
| Sygnały E19 (ADR-0011)                 | kroki S10b–S27d i dalsze S; plan „75%” w `docs/praca/plan-75.md` | `claude/E19-*`                                                  | `E19a`, `E19b`, `E19c` (dawne #341–#345 z `E11` scalone)                     | `goatcash/signals/`, `marketdata/_impl/derivatives.py`, `marketdata/_impl/quarterly.py`, `http_api/signals.py`, `alerts/` (E19c), `ml/sygnaly/`, `apps/web/components/{PlanTransakcji,WykresPrzyszlosci}.tsx`, `apps/web/app/sygnaly/`, `apps/web/lib/sygnaly.ts`, `apps/web/lib/wahania.ts`, `apps/web/components/PrognozaWahan.tsx`, `http_api/volatility.py`, panel „Co może się stać” (`http_api/outlook.py`, `apps/web/components/PerspektywaCeny.tsx`, `signals/_impl/outlook_recal.py`; przejęte od rozmowy 04 w S27d, 20.12.2026), migracje 0013–0014, 0022 (S25), 0025 (S27b) i 0027 (S26b, dziennik kwartalny, #453), tabela S w roadmapie i karta E19, sekcje S na górze `stan-pracy.md`, koniec `docs/praca/metody.md` | trwa (S27d #438)                                                                                                                                                                                                            |
| Mózg AI E20/E21 (ADR-0012)             | kroki M0–M7 (M7 = bot E14)                                       | `claude/tender-ptolemy-*`, potem `claude/E20-*`, `claude/E21-*` | `documentation`, `E11` (M0, #347); od M1: `E20a`…                            | `goatcash/brain/`, `goatcash/stream/` (w tym zbieranie newsów `stream/_impl/news.py`), planowany `goatcash/news/` (M5), `goatcash/bot_core/`, `services/executor/`, zbiór minutowy w `features`, silnik minutowy w `backtest`, `docs/dokumentacja/mozg-ai.md`, sekcja „Ścieżka Mózgu AI” i karty E20, E21 w roadmapie, `testy.md` 3c, wpisy E20a–E21c w `gates/requirements.yaml`                                                                                                                                                                                                                                                                                                                                                  | trwa: M1 i M2 zaliczone 24.12 (G20a, G20b), M3 (G20c) i M4 (ADR-0014)                                                                                                                                                       |
| Interfejs E12d                         | fale poprawek interfejsu na prośbę właściciela                   | `claude/ux*`, `claude/frontend-kinowy*`                         | `E12d`                                                                       | `apps/web/` poza plikami sygnałów i Mózgu AI; `docs/frontend-kinowy/`                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                              | uruchamiana na prośbę                                                                                                                                                                                                       |
| Codex (właściciel, od 20.12.2026)      | prace zlecone przez właściciela poza rozmowami Claude            | `codex/*` (`.worktrees/codex`)                                  | `documentation` + `E0` albo etykieta etapu                                   | własne pliki stanu `docs/produkt/stan/codex.md` i `AGENTS.md` (PR #414); poza tym zasady jak dla każdej rozmowy (własność plików z tej tabeli, próbne scalenie, migracje)                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                          | szkic #414                                                                                                                                                                                                                  |
| Dependabot                             | aktualizacje zależności                                          | `dependabot/*`                                                  | `dependencies`                                                               | scala wyłącznie zadanie codziennego przeglądu (sekcja „Dependabot”)                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                | stałe                                                                                                                                                                                                                       |

Rozmowy produktu 02–11: sekcja „Podział na rozmowy”; ich bieżący stan: `docs/produkt/stan/NN.md`.

## Podział na rozmowy

Kolejność według roadmapy i grafu bramek. Szczegóły punktów: `docs/produkt/inwentaryzacja.md`
(„Przypisanie do rozmów”). Prompty: `docs/produkt/rozmowy/NN-*.md`.

**Reguła przyspieszenia (20.12.2026, ADR-0013 „Zmiany”, decyzja właściciela „nie czekamy az jakies bramki sie zrobia - lecimy dalej z robota i nie czekamy bo nie ma czasu - jest zgoda odemnie”):**
wszystkie rozmowy 03–11 startują od razu, równolegle; kolumna „Start” i graf niżej pokazują
kolejność zaliczania pełnych bramek (bramka etapu dopiero po bramkach, od których zależy jej
dowód), a nie warunek rozpoczęcia pracy. Dawny limit 3–4 rozmów naraz nie obowiązuje;
w zamian ściśle obowiązuje własność plików z tabel niżej i z „Pliki wspólne” (konflikt
rozwiązuje ta rozmowa, która scala później). Rozmowa, która zaczyna przed bramkami
poprzednich etapów, zapisuje w pliku stanu, co sprawdzi ponownie po ich zaliczeniu.

| Nr  | Rozmowa                               | Etapy, pełne bramki                  | Kolejność zaliczania (do 20.12: start)                                                                    | Własne moduły i pliki (nowe albo przejęte)                                                                                                                                                             | Nie dotyka                                                                                  |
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

**Równolegle:** od 20.12.2026 wszystkie rozmowy 03–11 (reguła przyspieszenia wyżej); do
24.12.2026 16:00 UTC obowiązuje też zasada tygodnia pomiaru G20a („CI i wdrożenie”).

## Etykiety PR i reguła przejściowa

- `gate-guard` czyta `gates/requirements.yaml` z `main` (ścieżka `produkt` od przełącznika,
  ADR-0013). PR rozmowy produktu ma etykietę swojego etapu (`E4`, `E6`…). Do 20.12.2026 etap startował
  dopiero, gdy wymagane pełne bramki miały dowód; od reguły przyspieszenia (ADR-0013 „Zmiany”)
  etapy E5–E13 i E15–E18 przechodzą `gate-guard` z wpisem przejściowym (G19a; G6 i G19b),
  a zaliczenie etapu nadal wymaga jego pełnej bramki. E14a–c (bot) i E21c zostają pełne
  (E21a od 23.12.2026 i E21b od 24.12.2026 przejściowo G19a, ADR-0014 D1 i D3).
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
  „Ścieżka produktu: koordynacja” w `docs/stan-pracy.md` i `docs/adr/0013-*`; poza nią `E0`
  wolno dać tylko PR-om samej dokumentacji Codexa (własne pliki stanu, `AGENTS.md`). Uczciwie: rozmowa 01 dała `E11` sześciu swoim PR-om po przełączniku (#353,
  #357, #367, #379, #383, #393), a #377 (poprawka testu E12d) też miał `E11`, wbrew regule
  wyżej (audyt 19.12.2026). Od reguły przyspieszenia (20.12.2026) `E11` zostaje przejściowe
  (G19a) jak inne etapy produktu, do dowodu G5 i G9; rozmowa 06 używa `E11` i `E11a`, a PR-y
  dokumentacji (także Codexa) `E0` albo etykiety etapu, którego dotyczą.
- **Mózg AI `E20a`–`E21c`** (od 17.12.2026, decyzja M36): wpisy w obu mapach. Etykieta kroku
  wymaga bramki poprzedniego (`E20a`: G19a, `E20b`: G20a…), więc praca kroku M2 idzie pod
  `E20b` dopiero po G20a (wyjątek od 20.12.2026 do 24.12.2026, decyzja M51: `E20b` i `E20c`
  miały wpis przejściowy [G19a] do dowodów G20a i G20b; od nich wpisy pełne); po zaliczeniu bramki etykieta starszego kroku służy tylko poprawkom
  utrzymaniowym tego kroku (jak `E19c`), nie pracy kolejnego (recenzja M36).
- **`E12d`** wpuszcza tylko poprawki trwającej rozmowy interfejsu; praca pełnego E12
  (rozmowa 07) idzie pod `E12b`/`E12c` (od 20.12.2026 z wpisem przejściowym G6, G19b).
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
  wypchnięcie. Wynik idzie do opisu PR. PR, który sam wnosi dowody (`G<nr>.passed.json`)
  razem z powrotem wpisu do pełnego, symuluje z `--ref HEAD` zamiast `--ref origin/main`,
  bo na `main` tych dowodów jeszcze nie ma (recenzja G20a, 24.12.2026).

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
  samego PR zbierasz w jeden commit. Od #482 (22.12.2026) testy Pythona biegną równolegle
  (`pytest -n auto`, tylko w `make test` i w kroku „pytest + pokrycie” `ci.yml`): na `main`
  job „3 testy” ok. 18 min (było ok. 46), G1 ok. 29 min (było ok. 49), pokrycie bez zmian.
  Najdłuższy jest job macOS „panel” (G6, G6p2, G12p, G12p2, G12p3): 56–73 min, limit 85 min od
  #513. Wdrożenie czeka na `ci-ok` swojego commitu do 210 min (od 25.12.2026; było 120): przebiegi
  na `main` idą jeden po drugim, więc przebieg commitu potrafi ruszyć dopiero po skończeniu
  poprzedniego (7d103b1: scalenie 14:51, start 15:50). Od #520
  bramki w toku (`gate-next`) biegną na `main` tylko na ubuntu, żeby nie zajmowały 5 runnerów
  macOS przed wymaganymi grupami (`testy.md`, sekcja 4). `ci.yml` anuluje zastąpione przebiegi w PR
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
- **Tydzień pomiaru G20a (do 24.12.2026 16:00 UTC; prośba Mózgu AI, raport z #391; zakończony,
  dowody G20a i G20b w #516, 24.12.2026; krok okna :10–:54 w `deploy-staging.yml` usunięty):** p95 CPU
  serwera staging to 63,5% przy progu 70%, a podnosi je głównie cogodzinny przebieg workera
  (`features.ready` → dowody, oceny, narracje; ok. 3 min/h ponad 60%). Do tego terminu nie
  dokładasz pracy do cogodzinnego przebiegu workera, nie dodajesz cyklicznych zadań ani nowych
  usług na stagingu, nie uruchamiasz skanów ani raportów na serwerze (poza rozmową-właścicielem
  G20a) i scalasz tylko to, co gotowe, poza pierwszymi 10 minutami godziny i poza 00:00–01:30 UTC
  (cogodzinny przebieg workera, kompaktacja; każde wdrożenie to pojedyncze minuty do 82%);
  wdrożenie, które odtwarza kontenery `stream*`, zapowiadasz Mózgowi AI z godziną. Rozłożenie
  przebiegu workera w czasie: po G20a, przez właściciela kodu workera.
- **Okna bez wdrożeń (od 24.12.2026, wzór z dnia dowodu G20a):** pomiar, który restart
  kontenerów by zepsuł (dowód G20a, test wytrzymałości 24 h z `load-test-staging.yml`), dostaje
  okno ogłoszone przez rozmowę 01 wszystkim rozmowom, Mózgowi AI, E19 i przeglądowi Dependabota:
  (a) zamrożenie scaleń z godziną końca (od 01.01.2027 dla testu wytrzymałości i beta10 zamiast
  zamrożenia: scalanie idzie kolejką, a do KONIEC nie wolno scalać zmian w narzędziach testu:
  `load-test-staging.yml`, `staging-admin.yml`, `staging-logs.yml`, `tests/k6`,
  `infra/compose/staging`; skrypty k6 trafiają na serwer raz przy `soak-start`; decyzja
  rozmowy 01, bo 24 h zamrożenia zatrzymywało dziesięć rozmów); (b) strażnik rozmowy 01 anuluje każde
  `deploy-staging` utworzone w oknie, póki czeka na CI (bez restartu, kod wchodzi z pierwszym
  wdrożeniem po oknie; 24.12 anulował wdrożenie #509 scalonego mimo zamrożenia przez rozmowę,
  do której 01 nie ma dostępu); (c) druga warstwa w `infra/compose/staging/deploy.sh`: przy
  działającym kontenerze `goatcash-k6-soak` wdrożenie kończy się wyraźnym błędem, zanim coś
  zmieni (wniosek R4 z recenzji #517). Ciężkie przebiegi na stagingu (raporty, k6, ZAP,
  brain-study, przełączenia workera) uruchamiasz w oknie przydzielonym przez 01 i zgłaszasz
  jego start i koniec. Przebieg jako osobny `docker run --rm` poza compose (jak brain-study)
  przeżywa restart wdrożenia; zapytaj właściciela przebiegu, zanim wstrzymasz kolejkę.
  Po KONIEC 01 najpierw zatrzymuje strażnika, a dopiero potem wznawia ostatnie anulowane
  wdrożenie (`POST …/actions/runs/<id>/rerun`): wznowiony przebieg zachowuje pierwotne
  `created_at`, więc działający strażnik anulowałby go jeszcze raz.
- **Macierz `gate-next` w `ci.yml` (od 21.12.2026, propozycja rozmowy 09, #442):** lista
  wielowierszowa, jedna bramka w wierszu (`- "20a"`, `- "15"` …); każda rozmowa dopisuje
  własny wiersz, kto scala później, zostawia oba. Tak samo wiersz po wierszu: kontrakty
  import-linter w `pyproject.toml` (nowy pakiet platformy dopisujesz też do
  `forbidden_modules` kontraktu `learning`, który jest listą dozwolonych, uwaga rozmowy 06)
  i własna linia `.PHONY` dla nowych celów w `Makefile`.
- **Pliki wspólne sceny (`apps/web/lib/kino/trasy.ts`, `components/kino/Scena.tsx`,
  `e2e/pomoc.ts` `WIDOKI`):** nowe zakładki dopisują rozmowy 08 (Alerty) i 11 (Skaner Solana)
  osobnymi wierszami, za zgodą rozmowy 07 (właściciel panelu); `public/sw.js` (PWA, #455)
  należy do 07, obsługę `push` dla alertów dopisuje 07 albo 08 za jej zgodą po #455.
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
- **Wiele rozmów naraz (od reguły przyspieszenia 20.12.2026):** `main` wymaga gałęzi aktualnej
  (strict), a pełne CI trwa ok. 45–60 min, więc każde scalenie wymusza ponowne CI otwartych
  PR-ów. Zasady: gałąź aktualizujesz względem `main` dopiero, gdy Twoje CI jest zielone, tuż
  przed scaleniem; zbierasz poprawki w jeden push; rozmowa, której CI kilka razy przegrało
  wyścig, prosi rozmowę 01 o krótkie okno bez scaleń (jak dla #406). Kolejka scaleń GitHuba
  (merge queue) usunęłaby wyścigi, ale wymaga najpierw PR-a z wyzwalaczem `merge_group`
  w `ci.yml` i rozwiązania dla `gate-guard` (przy tym zdarzeniu nie ma etykiet PR); bez tego
  włączenie kolejki zatrzymałoby wszystkie scalenia (recenzja przyspieszenia, runda 2, N2).
- Kolejka macOS: konto ma 5 równoległych runnerów macOS, a `main` puszcza 4 joby macOS na
  przebieg (`gate-macos`), przebiegi na `main` idą jeden po drugim. Wdrożenie staging czeka
  na `ci-ok` swojego commitu najwyżej 210 min (`scripts/ci/wait-for-ci.sh`; do 25.12.2026 120 min); gdy kilka
  scaleń przyjdzie naraz, wdrożenie starszego commitu może się poddać, a następne wdroży
  już nowszy stan (tak było 16.12.2026 po #345). Sprawdź, czy staging ma commit, którego
  oczekujesz, zanim uznasz wdrożenie za zrobione.
- **Etykieta `macos` tylko na ostatni przebieg (od 21.12.2026, do odwołania przez 01):**
  21.12 o 19:00 UTC w kolejce czekało 26 jobów macOS z PR-ów. CI na `main` czekało na macOS
  ponad 2 h, więc wdrożenie 4b43f2a odpadło na limicie 120 min. Zasady:
  (1) `macos` dodajesz dopiero na ostatni przebieg przed scaleniem: gałąź aktualna względem
  `main`, reszta CI zielona, scalasz zaraz po nim;
  (2) PR, który na coś czeka (decyzję właściciela, termin, inny PR, recenzję), jest bez
  `macos`; zdejmując etykietę, anulujesz czekający przebieg `ci` swojego PR
  (`gh api -X POST repos/MiloszPiekarski/crypto_inteligence_app/actions/runs/<id>/cancel`),
  i tylko swój;
  (3) jeśli macOS przeszło na commicie, a potem tylko scalasz `main` (bez zmian w skryptach
  powłoki, `Makefile`, `gates/`, jobach bramek ani e2e na WebKit), nie powtarzasz macOS,
  tylko zapisujesz to w swoim pliku stanu.
  Pełne bramki macOS biegną i tak na każdym przebiegu `main`.
- **Kolejka scaleń przez etykietę `scalanie` (od 21.12.2026, prośba rozmowy 05):** `main` wymaga
  gałęzi aktualnej (strict), CI PR trwa ponad 70 min, a `main` przesuwał się co godzinę, więc
  21.12 PR-y przenoszone kilka razy nie doczekały zielonego CI na aktualnym head (#450, #448).
  Zasady (wszystkie rozmowy, Mózg AI, ścieżka sygnałów, Codex, przegląd Dependabota):
  (0) scalasz wyłącznie z etykietą `scalanie`, także gdy PR nie jest „behind” (21.12 o 21:39
  scalenie bez etykiety unieważniło zielone CI PR-a, który trzymał kolejkę);
  (1) gałęzi nie aktualizujesz względem `main`, dopóki nie masz etykiety `scalanie`; wcześniej
  CI ma być skończone i zielone na dotychczasowej bazie (`ci-ok`, `gate-guard`, CodeQL).
  Wyjątek (23.12.2026): konflikt z `main` rozwiązujesz aktualizacją w każdej chwili, bez
  etykiet kolejki, bo przy konflikcie `ci.yml` nie biegnie na PR wcale;
  (2) bierzesz kolejkę: `gh api 'repos/MiloszPiekarski/crypto_inteligence_app/issues?labels=scalanie&state=open' --jq '.[].number'`;
  pusto: dodajesz `scalanie` swojemu PR, po 60 s sprawdzasz ponownie; gdy etykietę ma kilka
  otwartych PR-ów, zostaje przy najniższym numerze, reszta ją zdejmuje i czeka;
  (3) z etykietą: jedna aktualizacja gałęzi (ewentualnie z `macos` na ostatni przebieg),
  zielone wymagane, scalenie squash w dozwolonym oknie (pętla scalenia liczy tylko najnowszy
  przebieg każdej nazwy checku, np. `group_by(.name)|map(max_by(.started_at))`, bo zmiana
  etykiety odpala nowy `gate-guard`, a stary czerwony przebieg zostaje na liście); czerwone CI albo konflikt: zdejmujesz
  `scalanie` od razu i poprawiasz bez kolejki;
  (4) etykietę trzymasz najwyżej 2 h; dłużej: 01 pisze do rozmowy, która ją trzyma;
  (5) czekając, sprawdzasz kolejkę co ok. 5 min, nie częściej; aktualizacji „na zapas” nie ma.
  (6) pierwszeństwo (od 22.12.2026, 01:40 UTC; wcześniej wygrywał ten, kto akurat sprawdził,
  i #459 czekał ponad 4 h): czekając, dajesz swojemu PR etykietę `czeka-scalanie`; wolną
  `scalanie` bierze tylko najniższy numer otwartego PR z `czeka-scalanie`
  (`gh api 'repos/MiloszPiekarski/crypto_inteligence_app/issues?labels=czeka-scalanie&state=open' --jq '[.[].number]|min'`),
  pozostali czekają; po rezygnacji zdejmujesz obie etykiety. `czeka-scalanie` dajesz tylko PR-owi
  gotowemu do scalenia teraz: CI zielone na dotychczasowej bazie, bez blokady datą (np. #452 po
  24.12), decyzją albo zgodą właściciela; inaczej niski numer zatrzymałby całą kolejkę. Gdy PR
  przestaje być gotowy (czerwone CI, nowy commit), etykietę zdejmujesz do zielonego CI.
  01 może jawnie zarezerwować kolejkę dla jednego PR (wiadomością do wszystkich rozmów),
  np. 22.12: po #469 kolejka #459. Pierwszeństwo dotyczy numeru PR (nie etykiety etapu: 25.12
  „PR z E7” zatrzymał kolejkę na godzinę, bo po scaleniu poprawki czekał inny PR z E7), a jego
  koniec 01 też ogłasza. Rezerwację i pierwszeństwo 01 ogłasza każdej rozmowie, która
  ma PR w kolejce (24.12 o 07:47 #506 wziął wolną `scalanie` zgodnie z pkt (6), bo jego rozmowa
  nie wiedziała o pierwszeństwie #507).
  Początek i koniec pierwszeństwa trafiają do tej samej listy adresatów, wziętej z API
  (`issues?labels=czeka-scalanie`), zawsze z przeglądem Dependabota (25.12 kolejka stała
  09:20–10:13: przegląd nie dostał końca pierwszeństwa i czekał na nie, a #527 czekał na niego).
  `czeka-scalanie` ma tylko PR, którego pętla kolejki działa: rozmowa (także przegląd
  Dependabota) przed przerwą albo końcem przeglądu zdejmuje tę etykietę z PR-ów, których nie
  doprowadzi (28.12 kolejka stała kilka godzin na #555 i #558, gdy pętla zginęła z kontenerem).
  01 może ogłosić, że PR bezczynnej rozmowy jest pomijany w pkt (6), dopóki ona nie wróci,
  ale cudzych etykiet nie zdejmuje.
  Etykieta zostaje na scalonym PR i nie przeszkadza (zapytanie liczy tylko otwarte). Szybsze
  rozwiązania (kolejka scaleń GitHuba z `merge_group` albo wyłączenie strict) to zmiana
  ochrony `main` i kontroli bramek: decyzja właściciela, w „Sprawach właściciela” w
  `stan-pracy.md`.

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
