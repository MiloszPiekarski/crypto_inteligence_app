# Recenzja: E20b i E20c wracają do pełnych bramek G20a i G20b (commit 8cd622d8)

Recenzent niezależny (osobny agent), 24.12.2026. Zakres: `git diff HEAD~1` w `/home/user/wt-g20a`
(gałąź `g20a-local`, baza `ded9dc58` = aktualny `main` na GitHubie), oraz `scripts/gate_guard.py`,
`scripts/gate_pass.py`, `scripts/check_requirements.py`, `scripts/tests/test_gate_guard.py`,
`gates/G20a.yaml`, `gates/G20b.yaml`, `docs/gates/G20b.md`, `.github/workflows/gate-guard.yml`,
`ci.yml` (macierze `gate` i `gate-next`), `stream-report.yml`, `docs/produkt/koordynacja.md`,
roadmapa, ADR-0012, ruleset `main-protection`.

## Co sprawdziłem i jak

| Sprawdzenie | Wynik |
| --- | --- |
| `uv run --frozen pytest -q scripts/tests/` w `wt-g20a` | 682 passed (uv utworzył własne `.venv`, ignorowane przez git) |
| Kopia w `rec-g20a/sim`, sztuczne `G20a/G20b.passed.json`: G20a 12:00, G20b 12:05 | `test_gate_guard.py`: 177 passed |
| To samo, G20b zapisany przed G20a | pada `test_mozg_ai_gate_proofs_follow_step_order` (dobrze) |
| Tylko G20b, bez G20a | pada ten sam test („G20b ma dowód przed G20a”) (dobrze) |
| Tylko G20a, bez G20b | 177 passed (zob. ustalenie 5) |
| Stara mapa i testy (`HEAD~1`) z oboma dowodami | pada `test_transitional_entries_end_when_targets_pass` dla E20b (dobrze: zmiana jest wymagana) |
| Prawdziwy dowód G20b (`verify_mixed`, API GitHuba, `ref=origin/main`): CI 51133479919 @ `d0acdcd6`, lab-report 51150403105 @ `59a59c56` | `[]`, czyli dowód ważny; `d0acdcd6` jest przodkiem `59a59c56`, oba w historii `main` |
| `gate_guard.py --ref HEAD` w kopii z prawdziwym `G20b.passed.json` i nową mapą, wszystkie 21 otwartych PR-ów | wszystkie zielone (#508 `E20c`: „G20b zaliczona”; #509 `E21a`: G19a) |
| `--labels E20b` bez `G20a.passed.json` | czerwony („brak docs/gates/G20a.passed.json”) (dobrze) |
| Job „8 bramka G20a (ubuntu-latest)” w przebiegach `ci.yml` (push na `main`, 23.12 22:26 – 24.12 07:45, 6 przebiegów) | **failure we wszystkich**; jedyny FAIL: `wymagany raport BRAK: docs/gates/G20a.md` |
| Przebiegi `stream-report.yml` | 51554879162 zielony (24.12 09:23, `ded9dc58`); wcześniejsze zielone (17.12) są sprzed `--require-pass` (#373) i nie są potomkami żadnego commita z jobem G20a, więc nie da się ich podpiąć |
| Ruleset `main-protection` | `strict_required_status_checks_policy: true`, wymagane `ci-ok` i `gate-guard` |

## Ustalenia

| # | Waga | Plik:linia | Opis | Proponowana poprawka |
| --- | --- | --- | --- | --- |
| 1 | **blokujące (plan zapisu, nie sam diff)** | `gates/G20a.yaml` (`reports: docs/gates/G20a.md`); `scripts/gate.py:287-289`; `scripts/gate_pass.py:63-94`; `scripts/gate_guard.py:385-433` | Część CI dowodu G20a musi być przebiegiem `ci.yml` **push na `main`** z zielonym jobem „8 bramka G20a (ubuntu-latest)”. Ten job jest dziś czerwony na `main` (np. przebieg 51538763253 @ `7439d60e`), bo `make gate G=20a` wymaga pliku `docs/gates/G20a.md`, którego na `main` nie ma. Raportu G20a.md i `G20a.passed.json` nie da się więc dodać w **jednym** PR: `gate_pass.py` odrzuci każdy przebieg CI sprzed scalenia raportu. Do tego zielony `stream-report` 51554879162 jest na `ded9dc58`, a przyszły commit CI (z G20a.md) będzie od niego nowszy, więc `verify_workflow_run` odrzuci ten przebieg („dotyczy commita starszego niż dowód CI”, linia 430). | Rozbić na dwa kroki. (a) PR z `docs/gates/G20a.md` (raport tygodnia) i dokumentacją, etykieta `E20a`, scalenie; poczekać na push `ci.yml` na `main` z zielonym jobem G20a. (b) Uruchomić `stream-report.yml` ponownie na `main` z tego commita albo nowszego. Okno 7 dni przesuwa się, więc przebieg musi przejść jeszcze raz; jeśli nie przejdzie, nie ma dowodu. (c) Mały PR z dowodem: `gate_pass.py 20a`, potem `gate_pass.py 20b` (w tej kolejności, `recorded_at` z zegara), ten commit z mapą, numery przebiegów dowodu w G20a.md. To zgodne z CLAUDE.md („mały PR z dowodem bramki poza limitem”). |
| 2 | ważne | `docs/produkt/koordynacja.md:129-143` | Procedura „Zmiana mapy” każe symulować `gate_guard` dla otwartych PR-ów z `--ref origin/main` i traktuje każdy nowy „CZERWONY” jako blokadę wypchnięcia. Przy dowodach i mapie w jednym PR `origin/main` nie ma jeszcze `G20b.passed.json`, więc symulacja pokaże #508 (`E20c`) jako czerwony, choć po scaleniu będzie zielony. Literalnie procedura zablokuje ten PR, a ominięcie jej po cichu byłoby odstępstwem. | Symulować na commicie PR z dowodami: `--ref HEAD` (gate_guard czyta dowody przez `git show HEAD:` i sprawdza przodków względem HEAD). Mój przebieg z prawdziwym dowodem G20b: wszystkie 21 PR-ów zielone. Wynik wpisać do opisu PR i dopisać do procedury w koordynacja.md zdanie o `--ref HEAD` przy PR, który sam wnosi dowody. |
| 3 | ważne | `docs/produkt/koordynacja.md:41, 118-122`; `docs/dokumentacja/roadmapa.md:180, 189-190, 2406`; `docs/adr/0012-mozg-ai.md:246-252`; `docs/dokumentacja/testy.md:309-310`; `docs/gates/G20b.md:3-10`; `docs/mozg-ai/plan-m2.md:3`; `CLAUDE.md:29-30`; `.github/workflows/ci.yml:476-485` | Miejsca, które nadal opisują M51 jako obowiązujący („przejściowo G19a”, „zapis po G20a”, status ⏳/⬜). Parser `_mozg_ai_table` (test, linie 330-350) tnie komórkę na „(” i „+”, więc **nie wymaga** zmiany tabeli: przejdzie z „G20a (przejściowo …)” i z samym „G20a”. Statusy i opis muszą się jednak zgadzać z mapą. `scripts/github-setup.sh:35` i `check_requirements.py` nie wymagają zmian (etykiety istnieją, skrypt nie czyta map). | W PR z dowodem: tabela M2/M3 w roadmapie → „G20a”, „G20b” (z dopiskiem „przejściowo G19a do 24.12.2026, M51”), karta E20 (2406), status G20a/G20b w testy.md ✅ z dowodem, koordynacja.md 41 i 120-122 (koniec wyjątku M51), wpis „Zmiany” w ADR-0012 (koniec M51), status w G20b.md, plan-m2.md, CLAUDE.md (wyjątek M51 zakończony; E21a nadal przejściowe). |
| 4 | ważne | `.github/workflows/ci.yml:476-485` (`gate-next`, `continue-on-error`) i `:349-370` (`gate`) | Nagłówek ci.yml mówi: „PR zamykający przenosi [bramkę] do `gate`”. Po dowodach G20a i G20b obie powinny przejść z `gate-next` (poza `ci-ok`) do macierzy `gate` (w `ci-ok`), tak jak 19a–19c. Inaczej regresja części CI tych bramek nie zablokuje scalenia. Nazwa joba się nie zmienia („8 bramka G20a (ubuntu-latest)”), więc dowody pozostają ważne. `test_ci_zmiany.py:164` pilnuje, żeby bramka nie była naraz w obu macierzach. | Przenieść „20a” i „20b” do `gate` w PR z dowodem albo zaraz po nim; `20c` zostaje w `gate-next`. Poprawić też komentarz w linii 477 („decyzja M51”). |
| 5 | drobne | `scripts/tests/test_gate_guard.py:197-201, 284-291, 311-321` | Testy nie wymuszają, żeby przepięcie mapy weszło **razem** z dowodami: z nową mapą i bez plików (albo z samym G20a) wszystkie testy przechodzą. Zmiana idzie w stronę ostrzejszą, więc kontroli nie osłabia. Gdyby jednak szkic scalono przed dowodem, #508 (`E20c`) stanie się czerwony przy najbliższej aktualizacji gałęzi (ruleset `strict`). | Wystarczy dyscyplina w PR (commit „szkic przed dowodem” tylko razem z oboma `passed.json`). Jeśli G20b z jakiegoś powodu nie wejdzie razem z G20a, zostawić E20c przy [G19a] i przepiąć tylko E20b. |
| 6 | drobne | `scripts/tests/test_gate_guard.py:731-776`, zwłaszcza 759 | Po usunięciu E20b/E20c z `TRANSITIONAL` żaden test na poziomie `gate_guard.main` nie sprawdza już tych etykiet (wcześniej sprawdzała je pętla po wpisach przejściowych). Treść mapy pilnują `MOZG_AI`, `FULL_PRODUCT` i `test_mozg_ai_entries_are_identical_in_both_maps`, a logika `main` jest wspólna, więc to tylko luka w dokumentowaniu zachowania. | Dopisać `"E20b", "E20c"` do krotki w linii 759 (przy `passed = {G19a, G19b, G3, G2, G6}` mają być czerwone, czyli G19a już nie wystarcza) i dodać przypadek dodatni: z `{"G20a"}` zielony E20b, z `{"G20b"}` zielony E20c. |
| 7 | drobne (do świadomego zapisu) | `scripts/tests/test_gate_guard.py:356-369`; `docs/gates/G20b.md:3-10` | Kolejność G19a ≤ G20a ≤ G20b test sprawdza wyłącznie po polu `recorded_at` w JSON, a nie po czasie ani commitach przebiegów dowodu. Pole wpisuje `gate_pass.py` (linia 134) z zegara, ale `gate_guard` go nie weryfikuje, więc ręczna edycja obeszłaby test. To stan sprzed tej zmiany. Merytorycznie: dowód G20b (CI @ `d0acdcd6` i lab-report z 22.12) jest **starszy** niż dowód G20a (24.12). Test i plan są zgodne z literą M51 („nie zaliczać poza kolejnością” = kolejność zapisu), ale nie z kolejnością zbierania dowodów. | Nie zmieniać automatu (sprawdzanie przodków commitów odrzuciłoby dozwolony przez M51 przypadek G20b). W G20b.md i we wpisie „Zmiany” ADR-0012 zapisać wprost, że dowód G20b zebrano przed G20a, a zapisano po nim (M51). Pliki `passed.json` generować tylko przez `gate_pass.py`, bez ręcznej edycji `recorded_at`. |
| 8 | drobne | `gates/requirements.yaml:86-87` | Nowy komentarz („G20a … i G20b mają dowód”) jest prawdziwy dopiero, gdy pliki dowodu leżą obok. Przy rozbiciu z ustalenia 1 nie wolno go scalić wcześniej. | Bez zmian, jeśli commit wejdzie w PR (c) z ustalenia 1. Ewentualnie dopisać numery przebiegów obu dowodów. |

## Odpowiedzi na pytania

**1. Poprawność i kompletność.** Diff jest poprawny: E20b → [G20a], E20c → [G20b] w obu mapach
(`praca` 121-122, `produkt` 165-166, wpisy identyczne). W testach E20b i E20c przeszły
z `TRANSITIONAL`/`TARGET` do `MOZG_AI`, a przez nie do `FULL_PRODUCT` i `WORK_STAGES`. Pętla
wpisów przejściowych w `test_mozg_ai_entries_are_identical_in_both_maps` ma teraz tylko E21a, a
`set(TARGET) == set(TRANSITIONAL)` i `set(produkt) == TRANSITIONAL ∪ FULL_PRODUCT` dalej się
zgadzają. Docstring testu bramek pracy jest poprawiony. Powrót do [G19a] (regresja) wywróci
teraz `test_mozg_ai_entries_are_identical_in_both_maps` i `test_repo_requirements_follow_adr_0013`,
więc ochrona przed cofnięciem jest mocniejsza niż przed zmianą. Do zrobienia poza diffem:
dokumentacja (ustalenie 3), przeniesienie 20a/20b do `gate` w ci.yml (ustalenie 4), opcjonalnie
test zachowania etykiet (ustalenie 6). `github-setup.sh`, `check_requirements.py`,
`gate_guard.py`, `gate_pass.py` i `gate-guard.yml` nie wymagają zmian.

**2. Obejście i kolejność dowodów.** Zmiana kontroli nie osłabia, bo wpisy są ostrzejsze.
`gate-guard` działa na `pull_request_target` i czyta mapę, skrypt i dowody z `main`, więc PR nie
złagodzi własnej kontroli. Kolejność G19a ≤ G20a ≤ G20b egzekwuje test (`recorded_at`, sprawdzone
na kopii: odwrotna kolejność i brak G20a padają). Sam `gate_guard` w PR-ach kolejności między
bramkami nie sprawdza, a pole `recorded_at` jest niezweryfikowane (ustalenie 7, stan wcześniejszy).
Plan „najpierw G20a, potem G20b” jest z tym zgodny, jeśli oba pliki powstaną przez `gate_pass.py`
w tej kolejności. Problem planu jest gdzie indziej: dowodu G20a nie da się wytworzyć w tym samym
PR co raport G20a.md (ustalenie 1, blokujące dla planu). **Dowód G20b z 22.12 pozostaje ważny:**
`verify_mixed` na `origin/main` zwraca pustą listę błędów (sprawdzone na żywym API). Weryfikacja
każdej bramki jest niezależna od innych, a reguła „przebieg workflow nie starszy niż commit CI”
dotyczy tylko par w obrębie jednej bramki (`59a59c56` jest potomkiem `d0acdcd6`). Późniejsze
powstanie G20a nie ma na nią wpływu.

**3. Otwarte PR-y `E20b`/`E20c`.** Otwarty jest tylko #508 (`E20c`); z etykietą `E20b` żadnego
nie ma. Ruleset ma `strict: true`, więc #508 przed scaleniem musi zaktualizować gałąź. Zdarzenie
`synchronize` uruchomi `gate-guard` od nowa na nowej mapie z `main`, a wtedy E20c wymaga G20b.
Z prawdziwym dowodem G20b #508 jest zielony (symulacja). Bez dowodu na `main` byłby czerwony do
czasu jego zapisu, i tak ma być. Przyszłe PR-y `E20b` wymagają G20a. To zgodne z intencją
(koordynacja.md: etykieta kroku wymaga bramki poprzedniego; wyjątek M51 kończy się z dowodami).
Jest jedno zastrzeżenie: zgodnie z koordynacją po zaliczeniu G20a etykieta `E20b` służy już
poprawkom M2, a praca M3 idzie pod `E20c`, co #508 robi.

## Werdykt

**Zmiana mapy i testów: poprawna, do przyjęcia bez poprawek kodu**, ale tylko razem
z `G20a.passed.json` i `G20b.passed.json` w jednym PR (ustalenia 5 i 8). **Plan zapisu wymaga
korekty przed wykonaniem (ustalenie 1, blokujące):** najpierw osobny PR z `docs/gates/G20a.md`
i scalenie, potem zielony job G20a w push `ci.yml` na `main`, ponowny `stream-report.yml` na tym
commicie albo nowszym, a dopiero potem mały PR z dowodami (G20a, potem G20b) i tym commitem.
Symulację otwartych PR-ów robić z `--ref HEAD` (ustalenie 2). Ustalenia 3 i 4 (dokumentacja,
przeniesienie 20a/20b do `gate`) są ważne, ale nie blokują.

Zmiany w `/home/user/wt-g20a`: żadnych plików śledzonych. Uruchomienie testów utworzyło
ignorowane `.venv` i `scripts/__pycache__`. Symulacje działały w kopii
`/tmp/claude-0/s/851573112893/scratchpad/rec-g20a/sim`.

## Odpowiedź autora (24.12.2026)

| # | Co zrobione |
| --- | --- |
| 1 | Kolejność zmieniona zgodnie z recenzją: `G20a.md` wchodzi na `main` w #508 (po pomiarze 16:15). Potem zielony job G20a w pushu `ci.yml` na `main`, nowy `stream-report` na tym commicie lub nowszym i dopiero wtedy ten PR z `gate_pass.py 20a`, potem `gate_pass.py 20b`. |
| 2 | Procedura „Zmiana mapy” w `koordynacja.md`: PR, który wnosi dowody, symuluje z `--ref HEAD`. Wynik symulacji jest w opisie PR. |
| 3 | Roadmapa (wstęp ścieżki, karta E20, wiersze M1–M3), `koordynacja.md`, `testy.md`, ADR-0012 „Zmiany”, `G20b.md`, `plan-m2.md` i `CLAUDE.md` opisują wyjątek M51 jako zakończony 24.12.2026. |
| 4 | `ci.yml`: 20a i 20b przeniesione z `gate-next` do macierzy `gate` (w `ci-ok`) i do grupy `dane` joba `gate-macos`; 20c zostaje w `gate-next`. |
| 5 | Mapa wchodzi w jednym PR razem z oboma plikami passed.json (zapisanymi przez `gate_pass.py`). |
| 6 | Nowy test `test_mozg_ai_full_labels_need_their_step_gates` (E20b wymaga dokładnie G20a, E20c dokładnie G20b). Do `test_open_track_labels_pass_with_transitional_gates` dopisane przypadki ujemne: E20b i E20c przy samym G19a są czerwone. |
| 7 | `G20b.md` i ADR-0012 mówią wprost, że dowód G20b zebrano 22.12, ale zapisano po G20a. Kolejność liczy się według zapisu (`recorded_at`, wyłącznie `gate_pass.py`). |
| 8 | Komentarz w `requirements.yaml` wchodzi razem z dowodami (punkt 5). |
