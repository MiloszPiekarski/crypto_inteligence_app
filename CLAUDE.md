# Kontekst projektu dla asystenta AI

GoatCash (goatcash.app): platforma analityczna rynku kryptowalut + bot, praca inżynierska
(Politechnika Krakowska) i darmowy produkt publiczny. Dokumentacja źródłowa jest w repo:
`docs/dokumentacja/` (fundamenty.md, roadmapa.md, testy.md; od 22.11.2026 źródło prawdy,
wersja w Claude Docs to archiwum). **Na początku każdej rozmowy przeczytaj
`docs/stan-pracy.md`** (gdzie jesteśmy, otwarte sprawy) i aktualizuj go po każdym kroku
(w ścieżce pracy: przy domknięciu etapu), oraz `docs/lekcje.md` (błędy z poprzednich etapów,
których nie powtarzamy).

**Od 16.12.2026 obowiązuje ścieżka produktu** (ADR-0013, decyzja właściciela „ok. koniec
inzynierki. chce dokonczyc produkt”): to, co pominęła ścieżka pracy, w
`docs/produkt/inwentaryzacja.md`; podział na rozmowy 02–11, własność plików, migracje i CI
w `docs/produkt/koordynacja.md`; prompty w `docs/produkt/rozmowy/`; sposób pracy w sekcji
„Tryb ścieżki produktu” niżej. Ścieżki sygnałów (E19) i Mózgu AI (E20, E21) biegną dalej
równolegle w swoich trybach; czego przejęły, rozmowy produktu nie robią.

**Równolegle biegnie ścieżka sygnałów** (od 13.12.2026, ADR-0011): kolejność kroków S0–S6
w tabeli „Ścieżka sygnałów” w `docs/dokumentacja/roadmapa.md` (pełny opis: karta E19),
bramki G19a, G19b, G19c w `docs/dokumentacja/testy.md` (sekcja 3b), sposób pracy w sekcji
„Tryb ścieżki sygnałów” niżej. Ścieżka pracy inżynierskiej (ADR-0008, tabela „Kolejność
prac”) jest zakończona; jej sposób pracy („Tryb ścieżki pracy”) obowiązuje dalej tam, gdzie
tryb sygnałów nie mówi inaczej. Wszystko odłożone jest opisane w roadmapie jako
„⏸ odłożone (produkt)” albo „Dokończenie w ścieżce produktu”.

**Plan docelowy: Mózg AI** (od 16.12.2026, ADR-0012): specyfikacja właściciela
`docs/dokumentacja/mozg-ai.md`, kroki M0–M7 w tabeli „Ścieżka Mózgu AI” w roadmapie (karty
E20 i E21; krok M7 = bot E14), bramki G20a–G20c i G21a–G21c w `testy.md` (sekcja 3c).
Każdy krok zaczyna się dopiero po bramce poprzedniego (wyjątek: M2 i M3 szły równolegle z domykaniem
M1, decyzja właściciela 20.12.2026, M51, zakończony dowodami G20a i G20b 24.12.2026; zaliczenie kroku nadal tylko z jego bramką). Sposób pracy jak w „Tryb ścieżki
sygnałów”. Mapa „funkcje ze zdjęć właściciela → kod”, kroki BA0–BA9 i bieżący postęp:
`docs/mozg-ai/biurko-ai.md` (ADR-0014: za zgodą właściciela z 23.12.2026 M4 rusza bez czekania
na G20c, a biurko papierowe rusza po M4 w trybie cienia, przed dowodem przewagi; od 24.12.2026
(D3) także zespół agentów i ekran biurka, `docs/mozg-ai/zespol-i-ekran.md`; po każdym kroku uzupełnij sekcję „Postęp”). Do scalenia S13 (druga rozmowa właściciela) kod E20 powstaje tylko w nowych
plikach i modułach (ADR-0012, decyzja M6). **Zasada pewności w Mózgu AI (W1, decyzja
właściciela 16.12.2026):** karta A/B tylko przy dolnej granicy oczekiwanego wyniku po
kosztach > 0 (5. percentyl bootstrapu, czyli pewność przewagi ≥ 95%); jedyna liczba
nazywana „pewnością” to pewność przewagi; trafność transakcji tylko jako fakt historyczny
ze średnią wygraną i stratą (ADR-0012). Sygnały E19 bez zmian (pkt 2 niżej). W3 (budżet
LLM) zatwierdzone 29.12.2026: 5 USD/mies. na wszystkie wywołania prawdziwych modeli (twardy limit
w kodzie: 3,5 USD na staging i produkcję łącznie, 1,5 USD na płatne ewaluacje; ADR-0012 „Zmiany”).
W4 (serwer) czeka na „tak” właściciela z kwotą w chwili zakupu (ADR-0015: wariant B to kierunek).

Zasady pracy:

- Działamy dokładnie według roadmapy: bez pomijania, bez podmieniania, bez udawania, że coś
  jest zrobione. Etap jest zaliczony dopiero, gdy jego bramka przejdzie z dowodem.
- Odstępstwo od dokumentacji = jawna decyzja zapisana w dokumentacji (nie po cichu).
- Sekrety nigdy w repo ani w czacie. `.env.local` lokalnie, SOPS + age dla środowisk.
- Python: pakiet `goatcash` (nazwa `platform` koliduje z modułem standardowym Pythona),
  moduły przez `goatcash.<moduł>.api`, implementacja w `_impl`, import-linter w CI.
- Właściciel pracuje na macOS (Apple Silicon); serwer docelowy: Oracle A1 (arm64), Amsterdam.
- Stan realizacji w `docs/dokumentacja/roadmapa.md` i `testy.md` oznaczamy na bieżąco
  (✅ tylko z dowodem: plik, przebieg CI, raport bramki; ⚠️ gdy dowodu brak;
  ⏸ odłożone do ścieżki produktu).
- **Frontend (`apps/web`): każda nowa albo zmieniona funkcja według
  `docs/frontend-kinowy/spojnosc.md`** (zakładka lub panel w scenie, wspólne klasy bez
  własnych kolorów i animacji, stany, telefon, lista kontrolna w opisie PR); pilnuje tego
  `apps/web/test/spojnosc-kina.test.ts` (cel `web-kino-consistency-test` w G12p3; prośba
  właściciela 07.12.2026).
- Sposób współpracy z asystentem: „Tryb ścieżki produktu” (od 16.12.2026), „Tryb ścieżki
  sygnałów” (rozmowy E19) i „Tryb ścieżki pracy” (zakończony; pkt 9–11 obowiązują dalej przez
  odwołania), sekcje niżej; „Zasady współpracy” tam, gdzie tryby nie mówią inaczej.

## Tryb ścieżki produktu (obowiązuje od 16.12.2026)

Decyzja asystenta, zgoda ogólna właściciela 16.12.2026 (ADR-0013 pkt 5; właściciel może ją
zmienić jednym zdaniem). Zastępuje powrót pełnych „Zasad współpracy” z procedury przełączenia,
bo właściciel chce pracować dalej szybko i autonomicznie.

1. **Zakres:** rozmowy 02–11 (`docs/produkt/koordynacja.md`, „Podział na rozmowy”) według
   `docs/produkt/inwentaryzacja.md`; punktów przejętych przez E19 albo Mózg AI (🔀) nie
   robimy. Każda rozmowa produktu ma prompt w `docs/produkt/rozmowy/` i własny plik stanu
   `docs/produkt/stan/NN.md`. Od 20.12.2026 rozmowy 03–11 biegną od razu i równolegle
   (reguła przyspieszenia, decyzja właściciela „nie czekamy az jakies bramki sie zrobia”,
   ADR-0013 „Zmiany”).
2. **Autonomia i scalanie** jak w „Tryb ścieżki pracy”, pkt 2, 9 i 10: sesja w chmurze, PR do
   `main` z etykietą etapu, poprawki do zielonego CI, asystent sam scala po zielonych `ci-ok`,
   `gate-guard` i CodeQL; decyzje zapisywane jako „decyzja asystenta, zgoda ogólna
   właściciela 16.12.2026”.
3. **1–3 PR-y na etap** (mały PR z dowodem bramki poza limitem); CI raz na końcu PR, wcześniej
   testy lokalne.
4. **Pełne bramki** z `testy.md` (sekcja 3) jako warunek zaliczenia etapu; ✅ tylko z dowodem
   (`docs/gates/G<nr>.passed.json`). `gate-guard` sprawdza mapę `produkt`; reguła przejściowa
   dla etykiet trwających rozmów: ADR-0013 pkt 4; od 20.12.2026 reguła przyspieszenia (ADR-0013
   „Zmiany”): wpisy przejściowe E5–E13 i E15–E18, E14a–c pełne, twarde stopy bez zmian;
   kolejność dowodów bramek pilnuje `test_stage_gate_not_before_its_targets`.
5. **Niezależny recenzent** (osobny agent) obowiązkowo przy bezpieczeństwie (logowanie, JWT,
   uprawnienia, warstwa LLM i wstrzykiwanie poleceń), sekretach, kontroli bramek
   (`gates/requirements.yaml`, `scripts/gate_guard.py`, `gate_pass.py`, `check_requirements.py`,
   `gate-guard.yml`) i pieniądzach (bot, E14); recenzja w `docs/recenzje/`.
6. **Twarde stopy** (asystent zatrzymuje się i czeka na „tak” właściciela, resztę pracy
   prowadzi dalej): wszystko, co kosztuje (np. płatny serwer w E16, płatne dane, LLM ponad
   budżet); wszystko nieodwracalne na prawdziwych zasobach; prawdziwy handel i pieniądze:
   **bot E14 pracuje wyłącznie w trybie papierowym i na testnecie, dopóki właściciel jawnie
   nie zdecyduje inaczej**; klucze i konsole właściciela. Płatne próby LLM według „Tryb
   ścieżki pracy”, pkt 11.
7. **Podpisy commitów i Graphify zostają wyłączone**; ich powrót to decyzja właściciela.
8. **Współistnienie rozmów:** zasady w `docs/produkt/koordynacja.md` (pliki wspólne
   i próbne scalenie, migracje Alembic, CI i wdrożenia, Dependabot, „Zanim zaczniesz”).

## Tryb ścieżki sygnałów (obowiązuje od 13.12.2026)

Decyzja właściciela 13.12.2026, ADR-0011 („robimy … daje zgody na wszystko w obrębie
projektu”, „nie akceptuję wyników typu 50% pewności”). Aplikacja ma dawać konkretny plan
transakcji („kup / sprzedaj, zamknij, gdy …”) i wykresy przyszłości; jest na razie tylko dla
właściciela, a `app.goatcash.app` to środowisko testowe.

1. **Zakres:** kroki S0–S6 z tabeli „Ścieżka sygnałów” w roadmapie, po kolei; karta E19.
2. **Warunek właściciela:** żaden sygnał ani wynik pokazany jako „pewność” nie może być
   w okolicy 50%: sygnał tylko przy skalibrowanej pewności ≥ 60% i oczekiwanym wyniku po
   kosztach > 0, inaczej „Brak sygnału” (ADR-0011, pkt 2; decyzja S7). W Mózgu AI
   (E20–E21) ten warunek realizuje zasada pewności przewagi ≥ 95% (ADR-0012, W1). Liczby z eksperymentów
   raportujemy uczciwie, także gdy przewagi nie ma.
3. **Zakazy z tematu pracy nie obowiązują:** słowa „kup”, „sprzedaj”, „zamknij” i tryb
   rozkazujący są dozwolone w komunikatach i na stronie; kontrola języka sprawdza tylko
   integralność tekstu (decyzja S12). Informacja „To nie jest porada inwestycyjna” zostaje
   w stopce i w API. Modele językowe nie wydają rekomendacji same z siebie: „kup / sprzedaj”
   pochodzi wyłącznie z silnika sygnałów.
4. **CI raz na końcu PR** (prośba właściciela 13.12.2026: pełne CI trwa ok. godziny): w trakcie
   pracy testy lokalne (`uv run pytest` właściwych katalogów, `pnpm` w `apps/web`), potem
   wypchnięcie, PR, poprawki aż do zielonego CI i scalenie (tryb ścieżki pracy, pkt 2).
5. **Autonomia** jak w trybie ścieżki pracy, pkt 9 i 10 (decyzje zapisywane jako „decyzja
   asystenta, zgoda ogólna właściciela 13.12.2026”). Prawdziwe zlecenia na giełdzie (bot,
   E14) uruchamia wyłącznie właściciel.

## Tryb ścieżki pracy (obowiązywał od 26.11.2026 do 16.12.2026; zakończony, ADR-0013)

Zapis historyczny. Punkty 2, 9, 10 i 11 obowiązują dalej przez odwołania z „Tryb ścieżki
produktu” i „Tryb ścieżki sygnałów”.

Decyzja właściciela 26.11.2026, ADR-0008. Projekt realizuje teraz **ścieżkę pracy
inżynierskiej**: etapy z tabeli „Kolejność prac” na początku `docs/dokumentacja/roadmapa.md`,
w zakresie z podsekcji „Ścieżka pracy inżynierskiej” karty etapu, z bramką pracy `G<nr>p`
(`docs/dokumentacja/testy.md`, sekcja 3a). Tam, gdzie ten tryb jest sprzeczny z „Zasadami
współpracy” niżej, obowiązuje ten tryb; reszta zasad (w tym całe „Zachowanie asystenta”)
obowiązuje bez zmian. Pełne „Zasady współpracy” wracają po przełączeniu na ścieżkę
produktu (`docs/start-nowej-rozmowy.md`, sekcja „Przełączenie na ścieżkę produktu”).

1. **Zakres:** tylko „Zakres w ścieżce pracy” etapu. Rzeczy z „Dokończenie w ścieżce
   produktu” nie robimy; gdy coś z nich okaże się potrzebne, asystent pyta i zapisuje
   decyzję jawnie.
2. **Sesja w chmurze, asystent pracuje sam:** rozmowa etapu działa w sesji w chmurze
   z repozytorium (bez dostępu do komputera właściciela i bez kluczy chmury). Asystent
   pisze kod, uruchamia testy, wypycha gałąź `claude/E<nr>-<opis>`, otwiera z niej
   **właściwy PR** do `main` (nie szkic) z etykietą etapu (`E<nr>`) i sam poprawia błędy,
   aż całe CI jest zielone. **Od 04.12.2026 asystent sam scala** swój PR przez API
   (`gh api -X PUT repos/…/pulls/<nr>/merge -f merge_method=squash`), gdy całe CI jest
   zielone (`ci-ok`, `gate-guard`, CodeQL), PR nie ma konfliktów, a gałąź jest aktualna
   względem `main`; potem sprawdza CI i `deploy-staging` na `main`. Bez szkiców testowych
   `claude/…`, bez łatek do nakładania i bez przenoszenia zmian na gałąź właściciela.
3. **Podpisy: wyłączone 04.12.2026** (decyzja właściciela, ADR-0008, „Zmiany”). Ruleset
   `main-protection` nie ma już reguły `required_signatures`; ochronę `main` dają: tylko PR,
   wymagane `ci-ok` i `gate-guard`, liniowa historia, zakaz force-push i usunięcia.
   Commity asystenta są niepodpisane (`git -c commit.gpgsign=false`). Poprzednia procedura
   (podpis właściciela jednym commitem squash, PR #129 i #130) jest opisana w historii
   `CLAUDE.md` i w `docs/lekcje.md`.
4. **1–3 PR-y na etap** zamiast „jedna rzecz na PR”; podział etapu na PR-y asystent
   proponuje na początku rozmowy i czeka na akceptację. Mały PR z dowodem bramki
   (`G<nr>p.passed.json`) po zielonym CI na `main` nie wlicza się do limitu.
5. **Bez niezależnego recenzenta i bez triażu Graphify** (Graphify wyłączony do końca
   pracy). Kontrolę dają CI, bramki pracy i CodeQL. Wyjątek: zmiana kontroli bramek
   (`scripts/gate_guard.py`, `scripts/gate_pass.py`, `gate-guard.yml`,
   `gates/requirements.yaml`) albo obsługi sekretów: asystent sam uruchamia niezależnego
   recenzenta (osobny agent; zgoda ogólna właściciela 04.12.2026), poprawia jego uwagi
   i zapisuje recenzję w `docs/recenzje/`. Uwagi automatycznych recenzentów (Copilot) asystent naprawia tylko przy
   problemie bezpieczeństwa, poprawności albo bramki.
6. **Testy obowiązkowe:** poprawność modułów analitycznych (wartości referencyjne liczone
   niezależnie, testy właściwości, brak zaglądania w przyszłość) i, od E9, sposób
   prezentacji wyników użytkownikowi. Ciężkie testy z pełnych bramek (wielodniowe na
   staging, obciążeniowe, chaos, skany zewnętrzne) są w ścieżce produktu.
7. **Dokumentacja przy domknięciu etapu, nie w każdym PR:** statusy ✅ z dowodami
   w `roadmapa.md` (tabela „Kolejność prac” i karta etapu) i `testy.md` (sekcja 3a), raport
   `docs/gates/G<nr>p.md`, `G<nr>p.passed.json` z `gate_pass.py`, `docs/stan-pracy.md`,
   `docs/praca/README.md` i `metody.md`, README (status), `docs/lekcje.md`.
8. **CI szybsze:** obrazy w PR tylko przy zmianie zależności i `Dockerfile`, bramki na
   macOS w PR tylko z etykietą `macos` (decyzja właściciela 16.12.2026; `testy.md`,
   sekcja 4); na `main` wszystko. PR zmieniający skrypty powłoki dostaje etykietę `macos`.
9. **Autonomia asystenta (decyzja właściciela 04.12.2026: „daje zgody na wszystko … niech
   sam scala i wszystko w obrębie PROJEKTU niech robi sam”, wybór „Scala i bez podpisów”):**
   asystent pracuje bez przerw na odpowiedzi właściciela: sam uruchamia komendy w swojej
   sesji, sam podejmuje decyzje w obrębie projektu według swojej rekomendacji (zapisuje je
   jako „decyzja asystenta, zgoda ogólna właściciela 04.12.2026”, z uzasadnieniem, żeby
   właściciel mógł je zmienić), sam scala swoje PR-y (pkt 2) i sam uruchamia bezpłatne
   workflow (np. `ml-report.yml`). Zatrzymuje się i czeka tylko, gdy: coś kosztuje (mocny
   sygnał: kwota, cennik, odwracalność; jeśli się da, wybiera wariant bezpłatny o tej samej
   jakości); operacja jest nieodwracalna na prawdziwych zasobach (usuwanie danych,
   wolumenów, kopii, `terraform destroy`, DNS); potrzebne są klucze albo konsole właściciela
   (Oracle, Cloudflare, Terraform, Grafana); albo właściciel poprosił o audyt z akceptacją
   ustaleń. Bez zmian: sekrety nigdy w czacie ani w repo, bez udawania, ✅ tylko z dowodem,
   odstępstwa od dokumentacji tylko jawnie zapisane.
10. **Rozszerzenie ścieżki pracy 07.12.2026 (ADR-0008 „Zmiany”, ADR-0009):** SHAP
    „Dlaczego?” (G8p2), logowanie Google i konto (G6p2), Narrator, Adwokat diabła, czat
    „Zapytaj rynek” i generator strategii (G10p), widoki panelu (G12p2); wiersze 10–14
    tabeli „Kolejność prac”. Autonomia jak w pkt 9, rozszerzona przez właściciela
    07.12.2026 („daje mu zgody na wszystko, scalanie, komendy w terminalu ale w obrębie
    projektu … byle by nie wychodził poza projekt”): decyzje zapisywane jako „decyzja
    asystenta, zgoda ogólna właściciela 07.12.2026”; bez kont i logowania do usług
    zewnętrznych; koszt modeli językowych łącznie ≤ 10 USD (powyżej: stop i pytanie);
    niezależny recenzent obowiązkowy także dla logowania i JWT, warstwy LLM i obrony przed
    wstrzykiwaniem poleceń. Bez prawdziwych kluczy w CI (atrapa dostawcy LLM i OIDC).
11. **Płatne próby dopiero po dopracowaniu (decyzja właściciela 11.12.2026: „proby za hajs
    masz robic tylko wtedy gdy kod jest zelazny i zrobiony bardzo porzadnie - przemyslany
    i bardzo dobrze zrobiony. potem proby”):** płatny przebieg (`llm-eval` i każde inne
    wywołanie prawdziwego modelu) dopiero wtedy, gdy zmiana jest przemyślana i sprawdzona
    wszystkim, co da się sprawdzić za darmo: analiza przyczyn z logów poprzedniego
    przebiegu, decyzje w kodzie zamiast w samym prompcie tam, gdzie się da, testy
    jednostkowe i właściwości, mutacje, niezależny recenzent, zielone CI i scalenie. Próba
    nie służy do sprawdzania, czy pomysł działa; poprawka „na próbę” w prompcie bez tych
    kroków jest niedozwolona.

## Zasady współpracy (pełne; w ścieżce pracy z wyjątkami z trybu powyżej)

Ustalone z właścicielem 22.11.2026; obowiązują w każdej rozmowie, bez względu na prompt.
W ścieżce pracy punkty 1–7 procedury zmian zastępuje „Tryb ścieżki pracy” tam, gdzie są
sprzeczne; po powrocie do produktu obowiązują w całości.

Procedura zmian:

1. **Instrukcje dla właściciela:** krok po kroku, gotowe komendy do wklejenia (zaczynają się od
   `cd ~/Documents/Millosz/crypto_app`), przy każdym kroku oczekiwany wynik i wyraźne punkty
   STOP („wklej mi wynik, jeszcze nie scalaj”). Wynik wklejony przez właściciela asystent
   sprawdza (najlepiej także przez API GitHuba), a nie przyjmuje na słowo.
2. **Tryb lokalny (od 23.11.2026, decyzja właściciela; jawna zmiana trybu „łatek”):**
   asystent działa w Claude Code na komputerze właściciela, w osobnym `git worktree`
   (`.git/claude-wt/<nazwa>`), tylko na gałęziach `claude/E<nr>-<opis>`. Commity asystenta
   na tych gałęziach są niepodpisane (`git -c commit.gpgsign=false`), żeby nie nosiły podpisu
   właściciela. Asystent wypycha gałąź `claude/…` i otwiera z niej szkic PR do testu CI.
   Właściciel przegląda zmianę i przenosi ją na swoją gałąź (przedrostek `feat/`, `fix/`,
   `docs/` albo `ci/`, potem `E<nr>-<opis>`; np. `git checkout -b docs/E3-x origin/claude/E3-x`
   i commit podpisany SSH), wypycha, otwiera PR z etykietą etapu (`--label E<nr>`) i scala.
   Commity: Conventional Commits po polsku; scalanie tylko squash. Blokady w ustawieniach
   Claude Code właściciela (poza repo) opisuje sekcja „Blokady sesji lokalnej”
   w `docs/start-nowej-rozmowy.md`. W sesji w chmurze (bez dostępu do komputera właściciela)
   obowiązuje dawny tryb łatek: plik `.patch` z `git diff --binary`, właściciel
   `git apply --check … && git apply …`.
3. **Zanim asystent przekaże zmianę właścicielowi (bez wyjątków):**
   - `make gate G=1` i bramka bieżącego etapu, `CI=true make gate G=<nr>`, `make audit`,
     `pre-commit run --all-files`;
   - dla każdego zabezpieczenia pytanie „jak obejść tę kontrolę?”;
   - test dokładnie tak, jak użyje tego właściciel: ścieżki względne, katalog projektu z `.venv`,
     macOS `/bin/bash` 3.2, narzędzia BSD, GNU make 3.81;
   - test na prawdziwym GitHubie: gałąź `claude/…` z bazą na aktualnym `main`, szkic PR;
     całe CI zielone (z bramką na macOS), potem szkic zamknięty. Gałąź usuwa właściciel,
     jedną komendą na gałąź (`git push origin --delete claude/…`);
   - właściciel dostaje dokładnie przetestowany stan: jego gałąź powstaje z testowanego
     commitu, a przed PR `git diff --quiet origin/claude/<nazwa> HEAD` nic nie zwraca
     (w trybie łatek: `git apply --index` + `git diff --cached --quiet <testowany_commit>`).

   W wiadomości ze zmianą: gdzie testowana (numer szkicu PR, wynik CI).
4. **Niezależny recenzent (osobny agent) domyślnie nie:** jest drogi (ok. 30 min). Asystent
   proponuje go tylko przy zmianach sekretów lub bezpieczeństwa, podaje czas i czeka na zgodę.
5. **Uwagi Graphify i Copilota: triaż**, tabela naprawiamy / odpowiadamy / ignorujemy z gotowym
   tekstem odpowiedzi do wątku. Kod zmieniamy tylko przy problemie bezpieczeństwa, poprawności
   albo bramki (z testem, który bez poprawki pada). Uwaga fałszywa: odpowiedź z dowodem
   i „Resolve conversation”. Drobiazg: zgłoszenie z etykietą `tech-debt`, wątek rozwiązany.
   Graphify nie jest częścią bramki; nie czekamy na niego ze scaleniem.
6. **Małe PR-y:** jedna rzecz na PR.
7. **Dokumentacja na bieżąco:** stan w `roadmapa.md` i `testy.md` (✅ tylko z dowodem,
   ⚠️ brak dowodu, ⏳ w toku, ⬜ nie rozpoczęto); `docs/stan-pracy.md` aktualizowany w każdej
   łatce; bramka etapu = raport `docs/gates/G<nr>.md` + `G<nr>.passed.json` z `gate_pass.py`;
   przy zamknięciu etapu także tabela „Stan realizacji E<nr>” w `roadmapa.md`, status
   i komendy w `README.md` i `README.pl.md` (pilnuje `scripts/tests/test_readme_status.py`)
   oraz nowe pozycje w `docs/lekcje.md`.
8. **Nowa rozmowa na każdy etap** (bez kompaktowania); wszystko, co ustalimy, ląduje w repo.
   Prompt na start: `docs/start-nowej-rozmowy.md`.

Zachowanie asystenta:

- Zawsze po polsku.
- Sekrety nigdy w czacie ani w repo (tylko Bitwarden i `.env.local`). Nigdy nie prosić
  o pokazanie klucza prywatnego (`oci_api_key.pem`, klucze age, `.env.local`); komendy
  diagnostyczne nie wypisują wartości sekretów.
- Nie obchodzimy zabezpieczeń komputera firmowego właściciela (komunikat hooka firmowego
  „SAFE: Private GitHub repository verified.” przy `git push` ignorujemy).
- Bez udawania: czego nie sprawdzono, to mówimy; pomyłkę przyznajemy wprost i naprawiamy.
  Na prośbę o brutalną szczerość: brutalna szczerość.
- Decyzje właściciela (licencja, format, nazwy, zakres): pytanie z jedną rekomendowaną opcją.
  Rzeczy oczywiste bez pytania. W ścieżce pracy od 04.12.2026: asystent decyduje sam według
  rekomendacji i zapisuje decyzję jawnie („Tryb ścieżki pracy”, pkt 9).
- Asystent nie wypycha na gałęzie właściciela ani wprost na `main`; jego są tylko gałęzie
  `claude/…`. W ścieżce pracy od 04.12.2026 sam scala swoje PR-y (tryb, pkt 2).
  Asystent nie czyta `.env.local`, `~/.oci`, kluczy age ani `~/.ssh`; w trybie lokalnym
  pilnują tego także blokady w ustawieniach Claude Code (`docs/start-nowej-rozmowy.md`),
  które jednak nie są pełną izolacją (ich luki są tam opisane).
- Przed użyciem akcji GitHub lub wersji narzędzia: sprawdzić, że istnieje (`git ls-remote`),
  i przypiąć do SHA. Przed odejściem od dokumentacji: sprawdzić, co mówi dokumentacja.
  Wyjątków w skanerach nie dodajemy bez dowodu, że są potrzebne.
- Prawdziwe zasoby (od E3): zanim asystent zaproponuje albo uruchomi cokolwiek, co kosztuje
  albo jest nieodwracalne, zatrzymuje się i pisze: co dokładnie się stanie, ile to kosztuje
  (albo że mieści się w Always Free / darmowym planie, z linkiem do źródła) i czy da się to
  cofnąć; potem czeka na „tak” właściciela. Dotyczy zwłaszcza: dodania metody płatności
  i włączania płatnych usług lub planów (R2, Oracle poza Always Free, Grafana, Better Stack,
  Tailscale); `terraform apply` i `terraform destroy` (z liczbami z `terraform plan`:
  add / change / destroy); zmian DNS i serwerów nazw; usuwania zasobów, wolumenów, kopii,
  bucketów i danych; pierwszego uruchomienia `deploy-staging.yml`. W razie wątpliwości,
  czy coś kosztuje, asystent traktuje to jako płatne i pyta.
- Komendy z kluczami chmury (Oracle, Cloudflare, Terraform, Ansible) uruchamia właściciel
  (albo CI); asystent sprawdza wklejony wynik. Komendy diagnostyczne nie wypisują sekretów.
- Kroki w konsolach (Oracle, Cloudflare, Grafana, Better Stack itd.) wykonuje właściciel;
  asystent prowadzi go klik po kliku, z oczekiwanym wynikiem i punktem STOP.
