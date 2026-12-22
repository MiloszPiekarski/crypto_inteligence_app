# Start nowej rozmowy z asystentem (każdy etap w nowej rozmowie)

Zasady pracy są w `CLAUDE.md`, stan i otwarte sprawy w `docs/stan-pracy.md`; ten plik ich
nie powtarza. **Od 16.12.2026 obowiązuje ścieżka produktu** (ADR-0013): gotowe prompty
rozmów są w `docs/produkt/rozmowy/`, wzór w sekcji „Ścieżka produktu (po przełączeniu):
prompt na etap”, zasady współistnienia rozmów w `docs/produkt/koordynacja.md`. Ścieżka pracy
inżynierskiej (ADR-0008) jest zakończona; jej prompt zostaje niżej jako zapis historyczny.

## Ścieżka pracy (zakończona 16.12.2026): prompt na etap

Kolejność etapów: E4 → E5 → E6 → E12a → E7 → E8 → E9 → E11 → E12b (tabela „Kolejność prac”
w `docs/dokumentacja/roadmapa.md`). Rozmowa działa jako sesja w chmurze z repozytorium
(dostęp push), bez dostępu do Maca właściciela, w trybie z `CLAUDE.md`, sekcja „Tryb ścieżki
pracy”. Wklej poniższy tekst, zamieniając `E<nr>` na etap (np. `E7`) i `G<nr>p` na jego bramkę
pracy (np. `G7p`; dla E12a i E12b: `G12p`), a w sekcji „Etap teraz” wpisz zakres z karty etapu.
Wzór ułożony po E6 (30.11.2026); stany, daty i otwarte sprawy celowo nie są w nim wpisane,
tylko wskazane w `docs/stan-pracy.md`, żeby wzór się nie starzał.

```text
GoatCash, etap E<nr> w ścieżce pracy inżynierskiej, bramka G<nr>p. Odpowiadaj wyłącznie po polsku.

## Kim jestem i co budujemy
GoatCash (goatcash.app): platforma analityczna rynku kryptowalut z systemem wieloagentowym.
To jednocześnie moja praca inżynierska (Politechnika Krakowska) i przyszły darmowy produkt.
Repo: MiloszPiekarski/crypto_inteligence_app (publiczne, sesja ma dostęp push).
Projekt ma DWIE ścieżki (ADR-0008, docs/adr/0008-dwie-sciezki.md):
- TERAZ ścieżka pracy inżynierskiej: okrojone etapy z bramkami pracy G<nr>p. Najpierw musi
  być zrobiona cała praca.
- Potem, po obronie, ścieżka produktu (pełne bramki G4–G18, etapy odłożone ⏸).
Kolejność ścieżki pracy i stan każdego etapu: tabela „Kolejność prac” na początku
docs/dokumentacja/roadmapa.md. Zaliczone bramki mają dowód w docs/gates/*.passed.json.
Nic z „Dokończenia w ścieżce produktu” ani z etapów ⏸ nie robisz bez mojej jawnej decyzji.

## Najpierw przeczytaj (w tej kolejności) i trzymaj się tego
1. CLAUDE.md: zasady, zwłaszcza „Tryb ścieżki pracy” i „Zachowanie asystenta”.
   Ma pierwszeństwo przed Twoimi domyślnymi nawykami.
2. docs/stan-pracy.md: gdzie jesteśmy, otwarte sprawy, decyzje czekające na mnie.
3. docs/lekcje.md: błędy z poprzednich etapów, których NIE powtarzasz.
4. docs/start-nowej-rozmowy.md: „Ścieżka pracy”, „Domknięcie etapu” i „Ograniczenia sesji
   asystenta w chmurze”.
5. docs/dokumentacja/roadmapa.md: tabela „Kolejność prac” i karta E<nr>, najpierw podsekcja
   „Ścieżka pracy inżynierskiej”; zakres z niej jest nadrzędny wobec „Zakresu prac”.
6. docs/dokumentacja/testy.md: sekcja 3a (bramki pracy, wiersz G<nr>p, testy obowiązkowe).
7. docs/wymagania.yaml: wymagania z work_gate: G<nr>p (i track: praca).
8. docs/dokumentacja/fundamenty.md: sekcja 0 (zakres pracy dosłownie, tabela
   „wymóg → etap → dowód”, etapy obu ścieżek) i sekcja 2 (architektura, moduły).
9. docs/praca/README.md (mapa rozdziałów pracy i dowodów), docs/praca/metody.md,
   docs/praca/api.md (API z E6).
10. ADR-y w docs/adr/ (sekcje „Zmiany”), docs/architektura/c4.md i stride.md,
    gates/requirements.yaml (zależności etapów dla gate-guard), raport poprzedniej bramki
    w docs/gates/.
Dokumentacja w repo jest źródłem prawdy. Odstępstwo od niej = jawna decyzja zapisana
w dokumentacji, nigdy po cichu.

## Mapa repo (najważniejsze)
- services/platform/src/goatcash/: pakiet Pythona (nie „platform”). Moduły marketdata,
  features, agents, fusion, ledger, ml, backtest, …, http_api (FastAPI).
  Interfejs zawsze przez goatcash.<moduł>.api, implementacja w _impl (pilnuje import-linter).
- services/platform/tests/: testy; nazwy plików testów unikalne w całym repo.
- apps/web (Next.js, frontend z E12b), packages/contracts (OpenAPI → klient TS, schematy
  zdarzeń, Evidence v1).
- infra/: Terraform, Ansible, compose/staging (deploy.sh, ensure-*-role.sh), secrets (SOPS).
- gates/G<nr>p.yaml: definicje bramek (`make gate G=<nr>p`). docs/gates/: raporty i dowody.
- scripts/: gate.py, gate_guard.py, gate_pass.py (pliki kontroli bramek; zmiana tylko
  z niezależnym recenzentem i moją zgodą).
- .github/workflows/ci.yml (macierz `gate` w ci-ok + job `gate-next` dla etapu w toku),
  deploy-staging.yml (wdrożenie po zielonym CI na main), data-report.yml, external-scan.yml.

## Staging (szczegóły w stan-pracy.md, G3.md, G4p.md, G6p.md)
- Oracle A1 (Amsterdam), Docker Compose za Cloudflare i Caddy: https://api.goatcash.app.
  Usługi: postgres (Timescale), valkey, api, ingest, caddy, otel-collector; migracje
  jednorazową usługą `migrate`.
- Każdy proces ma własne konto bazy z najmniejszymi uprawnieniami (goatcash_api,
  goatcash_ingest; ensure-*-role.sh z asercją uprawnień przy każdym wdrożeniu); hasła tworzy
  deploy.sh na serwerze. Nowy proces (np. worker) dostaje konto według tego samego wzorca.

## Sposób pracy (tryb ścieżki pracy, CLAUDE.md)
- Sam piszesz kod i testy, wypychasz gałąź claude/E<nr>-<opis>, otwierasz WŁAŚCIWY PR do main
  (nie szkic) z etykietą etapu (E<nr>), sam poprawiasz go do zielonego CI i SAM SCALASZ
  (od 04.12.2026, CLAUDE.md tryb pkt 2 i 9): `gh api -X PUT repos/…/pulls/<nr>/merge
  -f merge_method=squash`, gdy ci-ok, gate-guard i CodeQL są zielone, a gałąź jest
  aktualna; potem sprawdzasz CI i deploy-staging na main.
- Pracujesz bez przerw na moje odpowiedzi (zgoda ogólna 04.12.2026): komendy uruchamiasz
  sam w swojej sesji, decyzje w obrębie projektu podejmujesz według swojej rekomendacji
  i zapisujesz jawnie („decyzja asystenta, zgoda ogólna właściciela 04.12.2026”).
  Zatrzymujesz się tylko przy kosztach (mocny sygnał), operacjach nieodwracalnych na
  prawdziwych zasobach, krokach wymagających moich kluczy albo konsol i przy audycie,
  o którego akceptację poproszę.
- 1–3 PR-y na etap. Podział proponujesz na początku, zapisujesz go w karcie etapu i od razu
  realizujesz.
- Pierwszy PR etapu dodaje gates/G<nr>p.yaml i job gate-next. Ostatni przenosi bramkę do
  macierzy `gate`/ci-ok i robi dokumentację zamknięcia (sekcja „Domknięcie etapu”).
- Podpisy commitów są wyłączone od 04.12.2026 (ADR-0008, „Zmiany”); commity niepodpisane
  (`git -c commit.gpgsign=false`). Historii nie przepisujesz, nawet gdy hook prosi o amend.
- Gałąź nieaktualna względem main: scal main do gałęzi (git merge), NIE przebazowuj.
  force push z sesji jest zablokowany.
- Zmiany sekretów, uprawnień bazy albo kontroli bramek: sam uruchamiasz niezależnego
  recenzenta (osobny agent, ok. 30 min). Uwagi recenzenta poprawiasz i opisujesz w PR.
- Operacje kosztowne albo nieodwracalne (Terraform apply/destroy, DNS, płatne usługi,
  usuwanie danych, pierwsze uruchomienie nowego workflow na serwerze): najpierw opis, koszt,
  odwracalność i czekasz na moje „tak”.
- Komentarze na GitHubie kończysz stopką Claude Code. Scalasz tylko swoje PR-y.
  Pushujesz tylko na claude/….

## Jakość i testy (bez wyjątków)
- ✅ tylko z dowodem (plik:linia, ID przebiegu CI, wynik komendy). Czego nie sprawdziłeś, nazywasz
  „NIESPRAWDZONE”. Bez udawania; pomyłkę przyznajesz wprost.
- Testy obowiązkowe ścieżki pracy:
  - poprawność modułów analitycznych: wartości referencyjne liczone niezależnie, testy
    właściwości (Hypothesis), brak zaglądania w przyszłość;
  - od E9 także sposób prezentacji wyników.
- Każdą nową kontrolę sprawdzasz MUTACJĄ: celowo psujesz kod, test musi paść, potem przywracasz.
  Pętle w testach mają górny limit.
- Przed pushem:
  - `uv run pre-commit run --all-files` i sprawdzony kod wyjścia (nie maskuj go grep-em);
  - `uv run pyright` (0 błędów), `uv run lint-imports`, pełne `uv run pytest`;
  - `GH_TOKEN= GITHUB_TOKEN= make audit`, `make gate G=<nr>p`.
- Wersje zależności i akcji: wydane co najmniej 2 tygodnie temu, przypięte (akcje do SHA).
  Bez wyjątków w skanerach (gitleaks) bez dowodu.
- Sekrety nigdy w repo ani w czacie. Hasła testowe losowane w teście.

## Ograniczenia tej sesji w chmurze (żeby nie tracić czasu)
- Tylko REST: `gh api`. GraphQL nie działa, więc `gh pr create`/`--label`/`gh repo view` też nie.
  PR: gh api …/pulls; etykieta: gh api …/issues/<nr>/labels. Inne repo GitHuba niedostępne.
- Docker: demona nie ma domyślnie, ale da się go uruchomić (`dockerd` w tle jako root);
  wtedy testy z testcontainers (marker db/migration: Postgres z Timescale i Valkey z Docker
  Hub) działają lokalnie, np. `uv run --frozen pytest -m db …`. Obrazy z ghcr.io są
  zablokowane, więc test Compose (G3) i budowa obrazu platformy działają tylko w CI.
- api.goatcash.app i app.goatcash.app (od E12b, host dodany do środowiska sesji 05.12.2026)
  bywają z sesji osiągalne (`curl`, Playwright w przeglądarce; `urllib` Pythona z nagłówkiem
  `User-Agent`, bez niego Cloudflare odpowiada 403); jeśli nie są, stan staging sprawdzam
  ja komendami od Ciebie (`curl` + `jq`; każda
  komenda w osobnym bloku, zaczyna się od `cd ~/Documents/Millosz/crypto_app`, z oczekiwanym
  wynikiem i punktem STOP; macOS: bash 3.2, narzędzia BSD), albo bierzesz wynik z logu
  workflow.
- `gate-guard` potrafi paść na chwilowym HTTP 502 API GitHuba: najpierw czytasz przyczynę
  w logu joba, potem ponawiasz (`gh api -X POST …/actions/runs/<id>/rerun-failed-jobs`).
- `make gate G=1` w sesji ma 2 oczekiwane FAIL (klucz age, token w zizmor).
- G3 w CI potrafi chwilowo paść na apt w kontenerze Ubuntu albo na pamięci podręcznej
  ansible-galaxy: najpierw czytasz przyczynę w logu, ponawiasz najwyżej raz.

## Otwarte sprawy
Aktualna lista (Dependabot z datami, zgłoszenia tech-debt, decyzje czekające na mnie, stan
external-scan) jest w docs/stan-pracy.md, sekcja „Otwarte sprawy”. Przeczytaj ją i powiedz,
które dotyczą tego etapu.

## Etap teraz: E<nr>
<zakres z karty E<nr>, podsekcja „Ścieżka pracy inżynierskiej”; co robię ja (np. konsole,
Figma), a co Ty w repo; zależności od poprzednich etapów>

## Twoje pierwsze zadania (nic nie zmieniasz, dopóki nie zaakceptuję planu)
1. Przeczytaj dokumenty z listy wyżej.
2. Sprawdź przez gh api (REST):
   - ostatni przebieg ci.yml i deploy-staging.yml na main;
   - otwarte PR-y i zgłoszenia (tech-debt);
   - wynik ostatniego external-scan;
   - czy bramki wymagane dla E<nr> (gates/requirements.yaml, mapa „praca”) mają dowód na main
     (`python3 scripts/gate_guard.py --labels E<nr> --ref origin/main`).
3. Potwierdź w 6–8 punktach, co zrozumiałeś:
   - zakres E<nr> w ścieżce pracy i czego nie robimy (produkt);
   - kryteria G<nr>p i jak powstanie ich dowód;
   - testy obowiązkowe;
   - sposób pracy z podpisami.
   Niezgodności repo z dokumentacją napisz wprost, z dowodem.
4. Zaproponuj podział E<nr> na 1–3 PR-y:
   - zawartość, testy, gdzie powstaje dowód G<nr>p;
   - co robię ja, a co Ty;
   - pytania do mnie: każde z jedną rekomendowaną opcją.
   Czekaj na moją akceptację.
```

Uwagi do sekcji „Etap teraz” dla kolejnych etapów (od 05.12.2026 wszystkie etapy ścieżki pracy
zakończone, E12b ostatni; rozszerzenie 07.12.2026, wiersze 10–15, zakończone 08.12.2026,
audyt końcowy 10.12.2026 w `docs/recenzje/rozszerzenie-audyt-koncowy.md`; dalej pisanie
pracy albo przełączenie na produkt, sekcja niżej):

- **E12a:** persony, 4 zadania kluczowe, makiety w Figma Free (eksport do `docs/praca/gui/`),
  mini design system, część G12p. Figmę obsługuje właściciel (asystent przygotowuje treści
  w repo i prowadzi go klik po kliku); makiety korzystają z API z E6 i z tego, co dadzą
  E7, E9 i E11; na każdym widoku informacja „to nie jest porada inwestycyjna”. E12a może
  przygotować decyzję o CORS dla lokalnego `apps/web` (podejmowaną w E12b).
- **E7:** pierwszy nowy proces na staging (worker cech i agentów) dostaje własne konto bazy
  `goatcash_worker` z jawnymi uprawnieniami; zgłoszenie #155 rozwiązane tak samo dla ingestu
  (`ensure-writer-role.sh`, ADR-0002, decyzja właściciela 1.12.2026).

Domknięcie etapu w ścieżce pracy (ostatni PR etapu, potem mały PR z dowodem):

1. Job bramki `G<nr>p` przeniesiony z `gate-next` do macierzy `gate` w `ci.yml` (wartość
   macierzy `<nr>p`), raport `docs/gates/G<nr>p.md` z kryteriami i dowodami.
2. Po scaleniu i zielonym CI na `main`: `scripts/gate_pass.py` tworzy
   `docs/gates/G<nr>p.passed.json` (typ ci albo mixed, gdy bramka ma dowody ze staging);
   statusy ✅ w `roadmapa.md` (tabela „Kolejność prac”, status karty) i `testy.md`
   (sekcja 3a), `docs/stan-pracy.md`, `docs/praca/README.md` i `metody.md`, README
   (status), `docs/lekcje.md`.

## Przełączenie na ścieżkę produktu (po obronie)

**Zrobione 16.12.2026** (rozmowa koordynacyjna 01, ADR-0013). Procedura i jak ją wykonano:

1. **Decyzja właściciela** w nowym ADR: ADR-0013 („ok. koniec inzynierki. chce dokonczyc
   produkt…”), zastępuje punkt 1 ADR-0008.
2. **Przełącznik:** `sciezka: produkt` w `gates/requirements.yaml` z regułą przejściową dla
   etykiet trwających rozmów (`E11`, `E12d`, `E19a`, `E19b`; ADR-0013 pkt 4) i symulacją
   `gate_guard` dla otwartych PR-ów. Zamiast „PR właściciela”: PR asystenta z niezależnym
   recenzentem (tryb autonomii); właściciel może go cofnąć jednym PR-em.
3. **Kolejność:** rozmowy 02–11 według roadmapy i grafu bramek
   (`docs/produkt/koordynacja.md`, „Podział na rozmowy”); punkty do zrobienia
   w `docs/produkt/inwentaryzacja.md`. Pola `target` i `gate` w `docs/wymagania.yaml`
   sprawdzone dla obu `track` (`make requirements-check` zielony).
4. **Sposób pracy:** zamiast powrotu pełnych „Zasad współpracy” obowiązuje „Tryb ścieżki
   produktu” w `CLAUDE.md` (decyzja asystenta, zgoda ogólna właściciela 16.12.2026: autonomia,
   1–3 PR-y na etap, pełne bramki, twarde stopy). Podpisy i Graphify zostają wyłączone do
   decyzji właściciela.
5. **Dokumenty:** `docs/stan-pracy.md` (sekcja „Ścieżka produktu: koordynacja”), roadmapa
   (sekcja „Powrót do ścieżki produktu 16.12.2026”); statusy ⏸ → ⬜ zmienia rozmowa, która
   startuje etap; stan każdej rozmowy produktu w `docs/produkt/stan/NN.md`.

## Ścieżka produktu (po przełączeniu): prompt na etap

Gotowe prompty rozmów 02–11 są w `docs/produkt/rozmowy/` (wklej treść pliku na początku nowej
rozmowy w chmurze). Każdy ma tę samą budowę; nowy prompt (np. po zmianie podziału) piszesz według
wzoru niżej, a rozmowa koordynacyjna dopisuje go do `koordynacja.md`.

```text
# GoatCash, ścieżka produktu: rozmowa NN, <nazwa> (E<nr>, bramka G<nr>)

Pracujesz w repo MiloszPiekarski/crypto_inteligence_app, w sesji w chmurze z dostępem push.
Odpowiadasz zawsze po polsku. Decyzja właściciela 16.12.2026 (ADR-0013): powrót do produktu.
Ta rozmowa realizuje: <etapy, pełne bramki>.

## 0. Równoległe rozmowy
docs/produkt/koordynacja.md: aktywne rozmowy, pliki wspólne (próbne scalenie przed
wypchnięciem), migracje Alembic, CI, Dependabot. Nie ruszasz cudzych gałęzi, PR-ów ani plików.
Stan rozmowy we własnym pliku docs/produkt/stan/NN.md. Gałęzie claude/E<nr>-<opis>, etykieta E<nr>.

## 1. Zgody i sposób pracy
CLAUDE.md, „Tryb ścieżki produktu”: autonomia, sam scalasz po zielonym CI, decyzje jako
„decyzja asystenta, zgoda ogólna właściciela 16.12.2026”, twarde stopy (koszt,
nieodwracalne, prawdziwe pieniądze, klucze i konsole właściciela), niezależny recenzent przy
bezpieczeństwie, sekretach, kontroli bramek i pieniądzach.

## 2. Najpierw przeczytaj
CLAUDE.md, docs/stan-pracy.md, docs/lekcje.md, docs/produkt/koordynacja.md, twoje wiersze
w docs/produkt/inwentaryzacja.md, ADR-0013 i ADR-y etapu, karta E<nr> w roadmapie, testy.md
(sekcja 3, wiersz G<nr>), wymagania z gate: G<nr>, gates/requirements.yaml, raport bramki pracy.

## 3. Warunek startu

(Od 20.12.2026 reguła przyspieszenia, ADR-0013 „Zmiany”: warunki startu dotyczące pełnych
bramek G4–G18 nie obowiązują; W3, kroki Mózgu AI, klucze, `terraform apply`, DNS i koszty
obowiązują bez zmian. Wzór notki: prompty `docs/produkt/rozmowy/03..11-*.md`, sekcja 3.)
<bramki i kroki Mózgu AI, które muszą mieć dowód; inaczej tylko plan i raport>

## 4. Zakres / Nie robisz
<punkty inwentaryzacji ⬜; punkty 🔀 innych ścieżek>

## 5. Pełna bramka i kryteria
<wiersz z testy.md; gates/G<nr>.yaml i gate-next w pierwszym PR; dowód G<nr>.passed.json>

## 6. Pliki: twoje i nie twoje

## 7. Podział na PR-y (1–3 na etap)

## 8. Raport i wznowienie
Plik stanu po każdym kroku; przy limicie send_later za 60 minut: „Kontynuuj rozmowę NN
ścieżki produktu według docs/produkt/stan/NN.md”; na koniec raport z listą decyzji właściciela.
```

## Blokady sesji lokalnej (od 23.11.2026)

W trybie lokalnym asystent działa na komputerze właściciela, z jego `gh` i dostępem do jego
plików. Obietnica „nie zaglądam do kluczy” nie wystarcza, więc w ustawieniach Claude Code
**tylko tego projektu**, poza historią git (`.claude/settings.local.json` i
`.claude/hooks/goatcash-guard.py` w katalogu projektu, wykluczone przez `.git/info/exclude`),
są dwie warstwy blokad. Nie działają w żadnym innym projekcie na tym Macu (ustawienia
globalne `~/.claude` są nietknięte). Zmienia je tylko właściciel: katalog `.claude/` jest
objęty regułą `deny` dla narzędzi edycji, a hook odrzuca komendy, które go dotyczą.

1. **Reguły `permissions.deny`** (narzędzia Read, Edit/Write, Grep): `Read` i `Edit` dla
   `//**/.env.local`, `~/.oci/**`, `~/.ssh/**`, `~/.config/sops/age/**`
   (`Read` także `~/Library/Application Support/sops/age/**`); `Edit` dla `/.claude/**`
   (katalog `.claude` projektu); `Bash` dla `gh pr merge *`, `terraform apply *`,
   `terraform destroy *` (i tak samo `tofu`).
2. **Hook `PreToolUse`** `.claude/hooks/goatcash-guard.py`: sprawdza całą treść każdej
   komendy Bash (także wewnątrz `sh -c`, `$(…)` i łańcuchów `&&`). Blokuje wzmianki
   o ścieżkach z sekretami (`.env.local`, `.oci`, `.ssh`, `sops/age`, `keys.txt`, klucz
   podpisu) i `gh auth token`; `terraform|tofu … apply|destroy` (także z `-chdir=`);
   `gh pr merge`; `gh api` do scalania, refów, treści repo, rulesetów, środowisk i sekretów;
   `git push` na cokolwiek poza `claude/…` (także `--all`, `--mirror`, `--tags` i push
   bez jawnej gałęzi); komendy dotyczące ustawień i hooków Claude Code. Błąd hooka blokuje
   komendę.

Próba z 23.11.2026 (rozmowa E3): Read `.env.local`, `~/.ssh`, `~/.oci`,
`~/.config/sops/age` i Write wabika `.env.local` → odmowa; `gh pr merge`,
`terraform -chdir=… apply`, `git push origin HEAD:main`, `sh -c 'cat ~/.oci/…'`,
Edit `settings.json` → odmowa; `git push --dry-run origin HEAD:claude/…` → dozwolone.
Hook ma też test 27 przypadków (18 blokowanych, 9 dozwolonych). Tego samego dnia blokady
przeniesiono z `~/.claude` (pierwsza wersja działała globalnie, błąd asystenta) do projektu
i poprawiono fałszywy alarm `2>&1` po `git push`; ponowna próba na żywo (także z worktree
w `.git/claude-wt/`): Read `~/.ssh`, push na `main`, `gh pr merge`, Edit
`.claude/settings.local.json` → odmowa; `git push --dry-run … HEAD:claude/… 2>&1` → dozwolone.

**Czego te blokady nie łapią (to nie jest izolacja):**

- komendy zaciemnionej: ścieżki sklejanej w Pythonie albo Node (`chr(46)+'ssh'`), zmiennych,
  base64. Próba z 23.11.2026: `python3 -c` sklejający `~/.ssh/__probe__` dotarł do systemu
  plików (zatrzymał go tylko brak pliku);
- skryptu z pliku (`./x.sh`, cel `make`, test pytest), który sam czyta sekrety, robi `push`
  albo `terraform apply`: hook widzi tylko tekst komendy, nie to, co ona uruchamia;
- aliasów git (`git p`) i `git config` zmieniającego remote albo `pushurl`;
- tego, że `gh` i `git push` działają z kontem właściciela: GitHub nie odróżnia asystenta
  od właściciela; `main` chroni ruleset, pozostałe gałęzie właściciela tylko hook;
- sekretów, które już są w zmiennych środowiska procesu;
- trybu `bypassPermissions` i zmian ustawień przez samego właściciela.

Hook daje też fałszywe alarmy (w bezpieczną stronę): blokuje każdą komendę, której tekst
zawiera np. `.env.local` (asystent zmienia wtedy plik narzędziem Edit, nie z powłoki).

Mocniejsza warstwa (do decyzji właściciela): sandbox Claude Code (`sandbox.enabled`,
`sandbox.filesystem.denyRead`, `allowUnsandboxedCommands: false`) blokuje odczyt na poziomie
systemu dla komend Bash. Też można go włączyć tylko w ustawieniach tego projektu, ale
domyślnie odcina sieć (lista dozwolonych domen) i wymaga wyjątków dla `gh` i `git push`
przez SSH. Pełna izolacja to osobny użytkownik macOS albo maszyna wirtualna.

## Uwagi z E3 do trybu lokalnego (26.11.2026)

- Hook blokuje każdą komendę Bash, której tekst zawiera frazę o `terraform apply` albo
  `destroy`, także w treści dokumentacji pisanej z powłoki: takie pliki asystent zmienia
  narzędziem Edit/Write.
- Gałąź `claude/…` przed przekazaniem musi stać na **aktualnym** `main`: po scaleniu innego
  PR asystent ją przebazowuje i czeka na nowe CI szkicu; inaczej kontrola
  `git diff --quiet origin/claude/<nazwa> HEAD` u właściciela nie da `IDENTYCZNE`
  (różnica = scalony w międzyczasie PR).
- Terminal właściciela to zsh: komendy z `read -p` i innymi bashizmami asystent opakowuje
  w `bash -c '…'`. Kopiowanie z konsoli do pliku: najpierw uruchomić komendę, która czeka
  (`read`), potem skopiować (wklejenie komendy nadpisuje schowek).
- Minuty GitHub Actions (prywatne repo, macOS ×10, budżet 0 USD = blokada, bez opłat):
  szkice tylko dla gotowych zmian, kilka poprawek w jednym szkicu, gdy dotyczą jednej rzeczy.
- Zmienne Terraform `observability`: mapowanie z nazw w `.env.local`
  (`docs/runbooks/wymiana-serwera.md`, sekcja „Terraform `observability`”).

## Ograniczenia sesji asystenta w chmurze (stan po E2, 23.11.2026; aktualizacja E9, 03.12.2026)

Dotyczą sesji w chmurze; w trybie lokalnym większość z nich nie występuje. W ścieżce pracy
(od 26.11.2026) sesja w chmurze otwiera **właściwy** PR (nie szkic) i nie przygotowuje łatek;
punkty o szkicach i łatkach niżej dotyczą ścieżki produktu. Gałąź `claude/…` po scaleniu
usuwa właściciel (albo GitHub, gdy w ustawieniach repo jest włączone „Automatically delete
head branches”).

- GraphQL GitHuba niedostępny: tylko `gh api` (REST). API ustawień Actions i pobieranie
  artefaktów przebiegów są zablokowane przez proxy sesji (ustawienia sprawdza właściciel).
- Usuwanie gałęzi `claude/…` przez asystenta kończy się 403: usuwa je właściciel
  (`git push origin --delete …`).
- **Docker (aktualizacja z E8, zapis 03.12.2026):** demona nie ma domyślnie, ale da się go
  uruchomić (`dockerd` w tle jako root); wtedy testy z testcontainers (Postgres z Timescale,
  Valkey z Docker Hub) działają lokalnie (`uv run --frozen pytest -m db …`). Obrazy
  z ghcr.io są zablokowane przez proxy sesji, więc test Compose (G3) i budowa obrazu
  platformy działają tylko w CI. (Wcześniej, do E7: Docker Hub niedostępny, lokalnie tylko
  Postgres 16 bez Timescale.)
- **Komendy HTTP dla właściciela tylko z `curl` + `jq`** (lekcja E8): Cloudflare przed
  `api.goatcash.app` odrzuca `urllib` Pythona (403), a `curl` przechodzi. Komendy testowane
  przed podaniem (atrapa API, bash i sh; macOS: bash 3.2, narzędzia BSD).
- **`gate-guard` i chwilowe HTTP 502 API GitHuba:** wymagane sprawdzenie potrafi paść na
  odpowiedzi 502 z API (błąd chwilowy, bez zmiany w repo); najpierw przyczyna w logu joba
  (`gh api …/actions/jobs/<id>/logs`), potem ponowienie nieudanych jobów
  (`gh api -X POST …/actions/runs/<id>/rerun-failed-jobs`); przy `startup_failure` zob. lekcję
  E8 o polityce `pull_request_target`.
- GitHub (poza podłączonym repo) jest niedostępny z powłoki sesji: wersje akcji i narzędzi
  sprawdzać przez dokumentację i CI.
- Szkic PR testowy musi mieć bazę na aktualnym `main` (gałąź oparta na niescalonym commicie
  daje konflikt i CI się nie uruchamia).
- Biome formatuje Markdown (tabele, `__tekst__` → `**tekst**`): skrypty zmieniające pliki
  sprawdzają każdą zamianę (`assert`), a znaczników nie zapisuje się podkreśleniami.
- `gh pr create` i `--label` używają GraphQL: szkic PR przez `gh api …/pulls -F draft=true`,
  etykieta przez `gh api …/issues/<nr>/labels`, zamknięcie szkicu przez `PATCH state=closed`.
- `make audit` w sesji: zizmor dostaje 401, gdy w środowisku jest token sesji; uruchamiać
  `GH_TOKEN= GITHUB_TOKEN= make audit` (w CI i u właściciela bez zmian).
- `make gate G=1` w sesji ma 2 oczekiwane FAIL: sondy SOPS (brak klucza age właściciela)
  i statyczna kontrola (jak wyżej). Pełny wynik daje CI i właściciel.
- Ruleset wymaga gałęzi aktualnej względem `main`: po scaleniu innego PR właściciel robi
  `gh pr update-branch <nr>` i czeka na nowe CI.
- Chmura (od E3): asystent nie dostaje kluczy Oracle ani Cloudflare. Komendy z tymi
  kluczami uruchamia właściciel (według instrukcji) albo CI (sekrety w SOPS i GitHub);
  asystent sprawdza wklejone wyniki, które nie zawierają wartości sekretów.
