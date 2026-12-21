# GoatCash, ścieżka produktu: rozmowa 06, backtest pełny i samouczenie (E11 i E11a; bramki G11 i G11a)

Pracujesz w repo `MiloszPiekarski/crypto_inteligence_app`, w sesji w chmurze z dostępem push.
Odpowiadasz zawsze po polsku.

**Decyzja właściciela z 16.12.2026 (cytat):** „ok. koniec inzynierki. chce dokonczyc
produkt. wrocmy od poczatku i zacznijmy robic rzeczy ktore pominelismy. podziel to na
chaty” (ADR-0013, `docs/adr/0013-powrot-do-produktu.md`). Rozmowa koordynacyjna (01)
podzieliła pracę na rozmowy 02–11. **Ta rozmowa realizuje:** pełny etap **E11** (backtesting) z bramką **G11** i etap **E11a** (pętla samouczenia) z bramką **G11a**, na silniku minutowym i rejestrze prób Mózgu AI.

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
- **stan rozmowy prowadzisz we własnym pliku `docs/produkt/stan/06.md`** (tworzysz go
  w pierwszym PR; tylko twój, więc bez konfliktów z innymi rozmowami); w `docs/stan-pracy.md`
  nie piszesz: sekcja „Ścieżka produktu: koordynacja” już wskazuje ten plik;
- gałęzie `claude/E11-<opis>`, etykiety PR: `E11` (po przywróceniu: G5, G9), `E11a` (G9, G11);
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
   `docs/produkt/inwentaryzacja.md`: E11-1…E11-12, E11a-1…E11a-7.
3. ADR-0013; ADR-0012 (M2: backtester minutowy, rejestr prób, Monte Carlo; M3: DSR, PBO, meta-labeling; M6: mistrz i pretendent; M8).
4. `docs/dokumentacja/roadmapa.md`: karty E11 i E11a w całości; karta E20 (kroki M2, M3) i E21 (M6).
5. `docs/dokumentacja/testy.md`: sekcja 3 (wiersze G11, G11a), sekcje 1–2 (definicja
   ukończenia, rodzaje testów), „Jak bramki są egzekwowane”; `docs/wymagania.yaml`
   (wymagania z `gate:` G11, G11a); `gates/requirements.yaml` (mapa `produkt`, reguła
   przejściowa w komentarzu); raporty bramek pracy G11p w `docs/gates/`
   (co już jest i co przeszło do produktu).
6. Kod: `goatcash/backtest/` (`_impl/{config,engine,strategies}.py`), `http_api/backtests.py`, `llm/_impl/generator.py` (schemat strategii), a z Mózgu AI: silnik minutowy, rejestr prób.

## 3. Warunek startu

**Od 20.12.2026 (reguła przyspieszenia, ADR-0013 „Zmiany”, decyzja właściciela
„nie czekamy az jakies bramki sie zrobia - lecimy dalej z robota i nie czekamy bo nie ma czasu - jest zgoda odemnie”):** zaczynasz od razu. Nie obowiązują tylko warunki startu **dotyczące pełnych bramek
G4–G18** (etykieta etapu przechodzi `gate-guard` dzięki wpisowi przejściowemu w
`gates/requirements.yaml`). Pozostałe warunki niżej obowiązują bez zmian: budżet LLM (W3)
i praca na atrapie do jego zatwierdzenia, kroki Mózgu AI (M2, M5: budujesz tylko to, co od nich
nie zależy, i niczego od nich nie przejmujesz), klucze i konta właściciela, `terraform apply`,
DNS i wszystko, co kosztuje. Zaliczenie etapu nadal wymaga pełnej bramki z kryteriami
z `testy.md`, a jej dowód dopiero po dowodach bramek, od których zależy. Pracujesz na tym, co
dziś jest na `main`, i zapisujesz w pliku stanu, co sprawdzisz ponownie po zaliczeniu bramek
poprzednich etapów. Do 24.12.2026 16:00 UTC obowiązuje zasada tygodnia pomiaru G20a
(`koordynacja.md`, „CI i wdrożenie”): bez nowych usług, zadań cyklicznych, skanów i raportów
na stagingu, scalenia poza pierwszymi 10 minutami godziny. Gałąź aktualizujesz względem `main`
tuż przed scaleniem, przy zielonym CI (przy wielu rozmowach naraz każde scalenie wymusza
ponowne CI innych).

**Po G9 i G20b** (krok M2 Mózgu AI). Od reguły przyspieszenia (20.12.2026) wpis `E11` zostaje
przejściowy (G19a) do dowodu G5 i G9; **nie przywracasz** pełnego `E11: [G5, G9]` w swoim PR
(zablokowałby Twoje PR-y). Silnik minutowy M2 i rejestr prób należą do Mózgu AI: budujesz to,
co od nich nie zależy.

Jeśli warunek nie jest spełniony, nie piszesz kodu etapu: zapisujesz w swoim pliku stanu,
czego brakuje (bramka, krok Mózgu AI, decyzja właściciela), i kończysz
rozmowę krótkim raportem. Wolno ci przygotować plan i dokumentację (bez PR z etykietą etapu,
którego `gate-guard` by nie przepuścił).

## 4. Zakres

**Uwaga z rozmowy 03 (#407, 19.12.2026):** `backtest/_impl/data.py` przy odtwarzaniu z
`known_at` czyta bieżące `candles_ref`, a cechy czytają już `candles_ref_versions` (wersje ceny
referencyjnej). Bez zaglądania w przyszłość, ale niespójnie: przełącz zapytanie na
`candles_ref_versions` i daj kontu procesu api prawo SELECT na tej tabeli (rola w
`infra/compose/staging/ensure-api-role.sh` w uzgodnieniu z jej właścicielem), z testem.

1. **E11:** pełny DSL (uniwersum, wyjścia, wielkość pozycji, limity, short), tryb wektorowy
   (tylko jeśli potrzebny obok silnika M2; decyzja z pomiarem), kolejka arq z limitami
   i cache, raport per reżim i CSV, `/v1/strategies/templates`, strategie RSI i rebalans,
   fuzzing DSL (E11-1, E11-6…E11-12); generator strategii (G10p) dostaje nowy schemat
   z testami zgodności.
2. **E11a:** wspólna tabela wyników transakcji z backtestów, paper tradingu M6 i Ledgera
   sygnałów, portfel strategii z bandytą (eksploracja tylko w paper), miesięczne strojenie
   z celem DSR i limitem ±20%, moduł `learning` tylko z odczytem ryzyka (import-linter, konto
   bazy bez zapisu do limitów), panel „Jak system się uczy” (E11a-1, E11a-3, E11a-4, E11a-6,
   E11a-7).

**Nie robisz** (przejęte albo cudze): funding, poślizg z arkusza i walk-forward w silniku minutowym (M2); DSR, PBO i meta-labeling (M3); mistrz i pretendent (M6).

## 5. Pełna bramka i kryteria

**G11:** „5 strategii referencyjnych zgodnych, test pułapki, wydajność”. **G11a:** „Brak
wycieku w etykietach, filtr decyzji z przewagą lub wyłączony, granice uczenia nienaruszalne,
automatyczny powrót” (`testy.md`, sekcja 3; tabele „Testy” kart E11 i E11a; wiersz G11p w 3a).
Wymagania z `gate: G11` i `gate: G11a`.

Zasady bramki: pierwszy PR etapu tworzy `gates/G<nr>.yaml` (sprawdzenia według `testy.md`
i tabeli „Testy” karty etapu) i job `gate-next` w `ci.yml`; zaliczenie to
`docs/gates/G<nr>.md` i `G<nr>.passed.json` z `scripts/gate_pass.py` po zielonym CI na
`main` (dowód `ci` albo `mixed`, gdy potrzebne są przebiegi na stagingu). Kryteriów nie
osłabiasz; próg, którego nie da się osiągnąć, zostaje niezaliczony z uczciwym raportem
(✅ tylko z dowodem, ⚠️ bez dowodu).

## 6. Pliki: twoje i nie twoje

- **Twoje** (tylko ty je zmieniasz w czasie tej rozmowy): `goatcash/backtest/` poza silnikiem minutowym M2, `http_api/backtests.py`, nowy `goatcash/learning/`, wpis `E11` w `gates/requirements.yaml` (przywrócenie).
- **Nie dotykasz:** silnik minutowy i rejestr prób (Mózg AI), `signals/`, `bot_core/`.
- Pliki wspólne (`koordynacja.md`, „Pliki wspólne”): tylko własne sekcje i minimalne miejsca.

## 7. Podział na PR-y (propozycja, popraw według faktów)

1. ~~PR 1 (E11, kontrola bramek): przywrócenie `E11: [G5, G9]`~~: nieaktualne od reguły
   przyspieszenia (20.12.2026); wpis wraca do pełnego dopiero po dowodzie G5 i G9.
2. **PR 2 (E11):** DSL, kolejka, szablony, strategie, fuzzing, `gates/G11.yaml`, dowód G11.
3. **PR 3 (E11a):** `learning`, bandyta, strojenie, panel, `gates/G11a.yaml`, dowód.

Przy domknięciu etapu: statusy ✅ z dowodami w roadmapie (karta etapu; status ⏸ → ⬜ przy
starcie, ✅ przy zaliczeniu) i w `testy.md` (sekcja 3), twoje wiersze w `inwentaryzacja.md`,
README i README.pl (status; pilnuje `scripts/tests/test_readme_status.py`; przy konflikcie
z inną rozmową aktualizujesz po jej scaleniu), `docs/lekcje.md` (nowe pozycje na końcu).

## 8. Raport i wznowienie

- Po każdym kroku aktualizujesz swój plik stanu `docs/produkt/stan/06.md` (PR-y, dowody,
  decyzje, co dalej).
- Przy limicie: zapisz stan, wypchnij gotową gałąź i zaplanuj wznowienie `send_later` za
  60 minut z treścią: „Kontynuuj rozmowę 06 ścieżki produktu według
  docs/produkt/stan/06.md”.
- **Na koniec rozmowy raport dla właściciela (krótko):** co zaliczone (bramka, dowód, PR-y),
  co zostało (punkty inwentaryzacji z powodem), wynik testów z liczbami (także gdy wynik jest
  słaby), lista decyzji i kroków właściciela (każda z rekomendacją, kosztem i informacją, czy
  da się cofnąć).
