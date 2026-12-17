# Jak pracujemy

## Tryb ścieżki produktu (obowiązuje od 16.12.2026, ADR-0013)

Po zakończeniu pracy inżynierskiej realizujemy ścieżkę produktu: pełne bramki G4–G18
(`docs/dokumentacja/testy.md`, sekcja 3), rozmowy 02–11 według `docs/produkt/koordynacja.md`.
Sposób pracy jest zapisany w `CLAUDE.md`, sekcja „Tryb ścieżki produktu” (decyzja asystenta,
zgoda ogólna właściciela 16.12.2026): jak w trybie ścieżki pracy niżej (asystent pisze, testuje,
otwiera PR z etykietą etapu i sam scala po zielonym CI; 1–3 PR-y na etap; podpisy i Graphify
wyłączone), z pełnymi bramkami zamiast bramek pracy, niezależnym recenzentem przy
bezpieczeństwie, sekretach, kontroli bramek i pieniądzach oraz twardymi stopami (koszt,
operacje nieodwracalne, prawdziwy handel). „Zasady pełne” niżej obowiązują tam, gdzie tryb
nie mówi inaczej; ich powrót w całości to decyzja właściciela.

## Tryb ścieżki pracy (obowiązywał od 26.11.2026 do 16.12.2026, ADR-0008)

Do obrony pracy inżynierskiej realizujemy ścieżkę pracy: kolejność i minimum etapów
w tabeli „Kolejność prac” na początku `docs/dokumentacja/roadmapa.md`, bramki pracy
`G<nr>p` w `docs/dokumentacja/testy.md` (sekcja 3a). Ten tryb zmienia zasady niżej tylko
w poniższych punktach; pozostałe obowiązują. Szczegóły dla asystenta AI: `CLAUDE.md`,
sekcja „Tryb ścieżki pracy”.

- **1–3 PR-y na etap** (zamiast „jeden punkt zakresu na PR”), plus mały PR z dowodem
  bramki po zielonym CI na `main`.
- **Asystent w sesji w chmurze** wypycha gałąź `claude/E<nr>-<opis>` (niepodpisany
  commit), otwiera właściwy PR z etykietą etapu i poprawia go do zielonego CI. Ruleset
  `main` wymaga podpisu każdego commitu w PR, więc właściciel podpisuje przetestowany stan
  jednym commitem i wypycha go na tę samą gałąź (`CLAUDE.md`, „Tryb ścieżki pracy”, pkt 3),
  potem przegląda i scala przez **Squash and merge** w GitHubie.
- **Przegląd:** CI, bramki pracy i CodeQL; bez szkiców testowych, bez niezależnego
  recenzenta (wyjątek: zmiany kontroli bramek i sekretów, za zgodą właściciela), bez
  triażu Graphify (wyłączony do końca pracy).
- **CI szybsze:** obrazy w PR tylko przy zmianie zależności i `Dockerfile`, bramka na macOS
  tylko przy zmianach skryptów powłoki; na `main` zawsze wszystko (`testy.md`, sekcja 4).
- **Dokumentacja i statusy** aktualizowane przy domknięciu etapu, nie w każdym PR.

Zasady poniżej obowiązują w ścieżce produktu z wyjątkami z „Tryb ścieżki produktu” wyżej.

## Zasady pełne (ścieżka produktu)

- **Roadmapa rządzi kolejnością.** Każdy PR realizuje jeden punkt zakresu prac etapu
  (np. E1.6). Etap kończy się bramką jakości; bez zielonej bramki nie zaczynamy etapu
  zależnego.
- **Gałęzie:** `feat/E<nr>-<opis>`, `fix/E<nr>-<opis>`, `docs/E<nr>-<opis>`.
  Gałąź `main` jest chroniona: tylko przez PR, wymagane zielone CI, liniowa historia,
  zakaz force-push (podpisane commity wyłączone w ścieżce pracy od 04.12.2026, ADR-0008).
- **Commity:** [Conventional Commits](https://www.conventionalcommits.org/)
  (`feat:`, `fix:`, `docs:`, `chore:`, `test:`, `ci:`); podpis SSH wymagany do 04.12.2026,
  w ścieżce pracy wyłączony (ADR-0008).
- **Przed pushem:** `make lint audit typecheck imports test`. Narzędzia do `make audit`
  w tych samych przypiętych wersjach co CI instaluje jednorazowo `make tools` (do `.tools/`). Hooki pre-commit (`make install`)
  sprawdzają format, YAML, duże pliki i sekrety przy każdym commicie.
- **LightGBM na macOS (od E8):** koło LightGBM z PyPI nie zawiera biblioteki OpenMP i na
  macOS ładuje `libomp` z Homebrew; bez niej `make test` pada na `import lightgbm`.
  Jednorazowo (Mac właściciela; w CI robi to krok jobów macOS w `ci.yml`):

  ```bash
  brew install libomp
  ```

  Sprawdzenie niezależne od gałęzi (osobne środowisko tymczasowe, projekt bez zmian;
  oczekiwany wynik: `4.7.0`):

  ```bash
  cd ~/Documents/Millosz/crypto_app && uv run --no-project --python 3.12 --with lightgbm==4.7.0 python -c "import lightgbm; print(lightgbm.__version__)"
  ```

  `uv run python -c "import lightgbm"` w projekcie działa dopiero na kodzie z E8 (LightGBM
  jest w blokadzie `uv.lock` od E8; na starszej gałęzi kończy się `ModuleNotFoundError`).

  Na Linuksie (obraz platformy, runnery CI) potrzebny jest `libgomp1`; w obrazie instaluje
  go `services/platform/Dockerfile`.
- **Granice modułów:** moduły pakietu `goatcash` komunikują się wyłącznie przez
  `goatcash.<moduł>.api`; implementacja leży w `goatcash.<moduł>._impl`. Pilnuje tego
  import-linter w CI.
- **Decyzje architektoniczne** zapisujemy jako ADR w `docs/adr/` (szablon `0000-szablon.md`).
- **Sekrety:** nigdy w kodzie ani w `.env` w repo. Nowy sekret aplikacji trafia do
  `infra/secrets/<env>.enc.yaml` przez `sops`.

## Przegląd zmian

Każda zmiana przechodzi kolejno:

1. **Bramka lokalnie i w trybie CI:** `make gate G=<nr>` oraz `CI=true make gate G=<nr>`.
2. **Statyczna kontrola:** `make audit` (shellcheck, hadolint, actionlint, zizmor).
3. **Prawdziwe CI** na GitHubie, w tym bramka na macOS z systemowym bash 3.2 i narzędziami
   BSD (środowisko właściciela). Zmiany przygotowane przez asystenta AI są najpierw
   testowane na gałęzi `claude/…` w szkicu PR, który jest potem zamykany bez scalenia.
4. **Przegląd krytyczny:** dla każdej kontroli pytanie „jak ją obejść?”; przy zmianach
   bezpieczeństwa także niezależny przegląd (inny agent albo Copilot), który nie pisał kodu.

### Uwagi automatycznych recenzentów (Graphify, Copilot)

| Rodzaj uwagi                                     | Co robimy                                                                 |
| ------------------------------------------------ | ------------------------------------------------------------------------- |
| bezpieczeństwo, poprawność, bramka jakości       | naprawa przed scaleniem, z testem, który bez poprawki pada                |
| fałszywa                                         | odpowiedź z dowodem (komenda i wynik), wątek rozwiązany                   |
| drobna (kosmetyka, mało prawdopodobny przypadek) | zgłoszenie z etykietą `tech-debt`, wątek rozwiązany linkiem do zgłoszenia |

Wynik triażu każdego PR etapu trafia do raportu bramki (`docs/gates/G<nr>.md`).
