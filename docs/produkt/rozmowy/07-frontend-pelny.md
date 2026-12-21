# GoatCash, ścieżka produktu: rozmowa 07, frontend pełny (E12, bramka G12)

Pracujesz w repo `MiloszPiekarski/crypto_inteligence_app`, w sesji w chmurze z dostępem push.
Odpowiadasz zawsze po polsku.

**Decyzja właściciela z 16.12.2026 (cytat):** „ok. koniec inzynierki. chce dokonczyc
produkt. wrocmy od poczatku i zacznijmy robic rzeczy ktore pominelismy. podziel to na
chaty” (ADR-0013, `docs/adr/0013-powrot-do-produktu.md`). Rozmowa koordynacyjna (01)
podzieliła pracę na rozmowy 02–11. **Ta rozmowa realizuje:** pełny etap **E12** (frontend, UI/UX) z bramką **G12**; ta rozmowa przejmuje też dalsze fale interfejsu po rozmowie E12d.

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
- **stan rozmowy prowadzisz we własnym pliku `docs/produkt/stan/07.md`** (tworzysz go
  w pierwszym PR; tylko twój, więc bez konfliktów z innymi rozmowami); w `docs/stan-pracy.md`
  nie piszesz: sekcja „Ścieżka produktu: koordynacja” już wskazuje ten plik;
- gałęzie `claude/E12-<opis>`, etykiety PR: `E12b`/`E12c` (G6, G9, G10, G11); pierwszy PR przywraca też `E12d` do pełnego;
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
   `docs/produkt/inwentaryzacja.md`: E12-1…E12-14.
3. ADR-0013; ADR-0010 (frontend kinowy, „Zmiany”), ADR-0011 (strona sygnałów), ADR-0012 (M5: panel, karta decyzji).
4. `docs/dokumentacja/roadmapa.md`: karta E12 w całości (także E12a–E12d, decyzje P1–P19 i K1–K2), karty E9, E10, E13 (widoki, których potrzebują).
5. `docs/dokumentacja/testy.md`: sekcja 3 (wiersz G12), sekcje 1–2 (definicja
   ukończenia, rodzaje testów), „Jak bramki są egzekwowane”; `docs/wymagania.yaml`
   (wymagania z `gate:` G12); `gates/requirements.yaml` (mapa `produkt`, reguła
   przejściowa w komentarzu); raporty bramek pracy G12p, G12p2, G12p3 w `docs/gates/`
   (co już jest i co przeszło do produktu).
6. Kod: `apps/web/` (`app/`, `components/`, `lib/kino/`, `e2e/`, `test/spojnosc-kina.test.ts`, `playwright.config.ts`), `docs/frontend-kinowy/spojnosc.md`.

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

**Po G6, G9, G10 i G11** (sprawdź `docs/gates/G6.passed.json`, `G9`, `G10`, `G11` na `main`).
Wcześniej frontend zmienia tylko trwająca rozmowa interfejsu E12d (poprawki sceny pod
etykietą `E12d`, reguła przejściowa: G19b); praca pełnego E12 przed tymi bramkami byłaby
obejściem kolejności (recenzja przełącznika, ustalenie 1). **Twój pierwszy PR przywraca
w `gates/requirements.yaml` wpis `E12d` do pełnego** (G6, G9, G10, G11; koniec reguły
przejściowej, ADR-0013 pkt 4) z symulacją `gate_guard` dla otwartych PR-ów
(`koordynacja.md`) i niezależnym recenzentem. Gdy rozmowa E12d jeszcze trwa, uzgodnij
podział plików (zapis w obu plikach stanu). Widoki zależne od Mózgu AI (karta decyzji,
Bot) dopiero po kroku M5.

Jeśli warunek nie jest spełniony, nie piszesz kodu etapu: zapisujesz w swoim pliku stanu,
czego brakuje (bramka, krok Mózgu AI, decyzja właściciela), i kończysz
rozmowę krótkim raportem. Wolno ci przygotować plan i dokumentację (bez PR z etykietą etapu,
którego `gate-guard` by nie przepuścił).

## 4. Zakres

Punkty E12-1…E12-14, w kolejności: (A) narzędzia i przekrojowe: Playwright w Firefox,
WebKit i mobile, regresja wizualna, Lighthouse ≥ 90, EN z `next-intl`, tryb jasny i ciemny,
PWA, 60 fps i Safari, CORS dla `localhost` (E12-5…E12-10, E12-12, E12-14); (B) widoki:
Pogoda rynkowa z Indeksem, Radar, newsy, Alerty, Bot, persona quant (E12-2, E12-4); (C) test
z 3 osobami i 5 sesji moderowanych na stagingu (E12-1, E12-11; osoby i termin: właściciel).
Każda funkcja według `docs/frontend-kinowy/spojnosc.md` (zakładka lub panel w scenie,
wspólne klasy, stany, telefon, lista kontrolna w opisie PR).

**Nie robisz** (przejęte albo cudze): karta planu transakcji i wykresy przyszłości (E19), ekrany karty decyzji i panel Mózgu AI (M5), prototyp Lovable (❌, inwentaryzacja E12-3).

## 5. Pełna bramka i kryteria

**G12:** „5/5 zadań w testach użyteczności, E2E, axe, Lighthouse ≥ 90” (`testy.md`, sekcja 3;
tabela „Testy” karty E12; wiersze G12p, G12p2, G12p3 w 3a, kolumna „przechodzi do
produktu”). Wymagania z `gate: G12`.

Zasady bramki: pierwszy PR etapu tworzy `gates/G<nr>.yaml` (sprawdzenia według `testy.md`
i tabeli „Testy” karty etapu) i job `gate-next` w `ci.yml`; zaliczenie to
`docs/gates/G<nr>.md` i `G<nr>.passed.json` z `scripts/gate_pass.py` po zielonym CI na
`main` (dowód `ci` albo `mixed`, gdy potrzebne są przebiegi na stagingu). Kryteriów nie
osłabiasz; próg, którego nie da się osiągnąć, zostaje niezaliczony z uczciwym raportem
(✅ tylko z dowodem, ⚠️ bez dowodu).

## 6. Pliki: twoje i nie twoje

- **Twoje** (tylko ty je zmieniasz w czasie tej rozmowy): `apps/web/` poza plikami sygnałów i Mózgu AI, `docs/frontend-kinowy/`, wpis `E12d` w `gates/requirements.yaml` (przywrócenie w pierwszym PR).
- **Nie dotykasz:** `apps/web/components/{PlanTransakcji,WykresPrzyszlosci}.tsx`, `apps/web/app/sygnaly/`, `apps/web/lib/sygnaly.ts` (E19), ekrany karty decyzji (M5), backend.
- Pliki wspólne (`koordynacja.md`, „Pliki wspólne”): tylko własne sekcje i minimalne miejsca.

## 7. Podział na PR-y (propozycja, popraw według faktów)

1. **PR 1 (E12b, kontrola bramek + część A):** przywrócenie `E12d`, przeglądarki, regresja
   wizualna, Lighthouse, EN, motywy, PWA, `gates/G12.yaml`.
2. **PR 2 (E12b):** widoki (B).
3. **PR 3 (E12b):** sesje z osobami (protokół, raport), dowód G12.

Przy domknięciu etapu: statusy ✅ z dowodami w roadmapie (karta etapu; status ⏸ → ⬜ przy
starcie, ✅ przy zaliczeniu) i w `testy.md` (sekcja 3), twoje wiersze w `inwentaryzacja.md`,
README i README.pl (status; pilnuje `scripts/tests/test_readme_status.py`; przy konflikcie
z inną rozmową aktualizujesz po jej scaleniu), `docs/lekcje.md` (nowe pozycje na końcu).

## 8. Raport i wznowienie

- Po każdym kroku aktualizujesz swój plik stanu `docs/produkt/stan/07.md` (PR-y, dowody,
  decyzje, co dalej).
- Przy limicie: zapisz stan, wypchnij gotową gałąź i zaplanuj wznowienie `send_later` za
  60 minut z treścią: „Kontynuuj rozmowę 07 ścieżki produktu według
  docs/produkt/stan/07.md”.
- **Na koniec rozmowy raport dla właściciela (krótko):** co zaliczone (bramka, dowód, PR-y),
  co zostało (punkty inwentaryzacji z powodem), wynik testów z liczbami (także gdy wynik jest
  słaby), lista decyzji i kroków właściciela (każda z rekomendacją, kosztem i informacją, czy
  da się cofnąć).

Spodziewane sprawy właściciela: 3–5 osób do sesji moderowanych (termin), telefon do pomiaru
60 fps.
