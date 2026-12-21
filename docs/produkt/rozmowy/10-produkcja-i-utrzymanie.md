# GoatCash, ścieżka produktu: rozmowa 10, produkcja i utrzymanie (E16 i E17; bramka G16)

Pracujesz w repo `MiloszPiekarski/crypto_inteligence_app`, w sesji w chmurze z dostępem push.
Odpowiadasz zawsze po polsku.

**Decyzja właściciela z 16.12.2026 (cytat):** „ok. koniec inzynierki. chce dokonczyc
produkt. wrocmy od poczatku i zacznijmy robic rzeczy ktore pominelismy. podziel to na
chaty” (ADR-0013, `docs/adr/0013-powrot-do-produktu.md`). Rozmowa koordynacyjna (01)
podzieliła pracę na rozmowy 02–11. **Ta rozmowa realizuje:** etap **E16** (wdrożenie produkcyjne i publiczny start) z bramką **G16** oraz rytm utrzymania **E17** (mini-bramki na funkcję).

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
- **stan rozmowy prowadzisz we własnym pliku `docs/produkt/stan/10.md`** (tworzysz go
  w pierwszym PR; tylko twój, więc bez konfliktów z innymi rozmowami); w `docs/stan-pracy.md`
  nie piszesz: sekcja „Ścieżka produktu: koordynacja” już wskazuje ten plik;
- gałęzie `claude/E16-<opis>`, etykiety PR: `E16` (G15), `E17` (G16);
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
   `docs/produkt/inwentaryzacja.md`: E16-1…E16-10, E17-1…E17-8, E17-11, E0-2, E14-6.
3. ADR-0013; ADR-0007 (staging; wzorzec dla produkcji), ADR-0006, ADR-0013 (twarde stopy).
4. `docs/dokumentacja/roadmapa.md`: karty E16 i E17 w całości; `fundamenty.md` sekcja 9 (koszty).
5. `docs/dokumentacja/testy.md`: sekcja 3 (wiersz G16), sekcje 1–2 (definicja
   ukończenia, rodzaje testów), „Jak bramki są egzekwowane”; `docs/wymagania.yaml`
   (wymagania z `gate:` G16); `gates/requirements.yaml` (mapa `produkt`, reguła
   przejściowa w komentarzu); raporty bramek pracy G3 w `docs/gates/`
   (co już jest i co przeszło do produktu).
6. Kod: `infra/` (terraform `oci`, `oci-trwale`, `cloudflare`, `observability`; ansible; `compose/staging`; `secrets/.sops.yaml`), `.github/workflows/deploy-staging.yml`, `apps/web/app/{page,metody,prywatnosc}`.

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
**Dla E16:** workflow wdrożeń i IaC w PR-ach tej rozmowy nie mogą automatycznie tworzyć
ani włączać płatnych zasobów (po scaleniu na `main`); płatne kroki uruchamia ręcznie właściciel.

**Po G15.** **Twardy stop przed jakimkolwiek kosztem:** ADR hostingu (wariant A albo B) z kwotą
miesięczną i `terraform plan` (liczby add / change / destroy) przedstawiasz właścicielowi; `terraform
apply`, DNS, konta i klucze robi właściciel. Bez jego „tak” przygotowujesz tylko kod
i dokumentację (bez zasobów).

Jeśli warunek nie jest spełniony, nie piszesz kodu etapu: zapisujesz w swoim pliku stanu,
czego brakuje (bramka, krok Mózgu AI, decyzja właściciela), i kończysz
rozmowę krótkim raportem. Wolno ci przygotować plan i dokumentację (bez PR z etykietą etapu,
którego `gate-guard` by nie przepuścił).

## 4. Zakres

Punkty E16-1…E16-10: ADR hostingu, środowisko `production` (osobna baza, sekrety, GitHub
Environment z zatwierdzaniem), WAL do R2, blue-green, migracja danych, beta zamknięta
i otwarta, strona statusu, dokumentacja użytkownika, teksty prawne (wersja robocza), lista
gotowości (SEO, analityka bez ciasteczek: decyzja). E17: rytm operacyjny (E17-1…E17-8),
Sentry na koncie projektu (E0-2), wielu użytkowników bota w becie (E14-6, po M7).

**Nie robisz** (przejęte albo cudze): bot na prawdziwych pieniądzach bez decyzji właściciela (M7, twardy stop), zmiany stagingu bez potrzeby.

## 5. Pełna bramka i kryteria

**G16:** „30 dni bety, dostępność ≥ 99,5%, lista gotowości 100%” (`testy.md`, sekcja 3; tabela
„Testy” karty E16). E17: każda nowa funkcja z mini-bramką. Wymagania z `gate: G16` i F-34 (E17).

Zasady bramki: pierwszy PR etapu tworzy `gates/G<nr>.yaml` (sprawdzenia według `testy.md`
i tabeli „Testy” karty etapu) i job `gate-next` w `ci.yml`; zaliczenie to
`docs/gates/G<nr>.md` i `G<nr>.passed.json` z `scripts/gate_pass.py` po zielonym CI na
`main` (dowód `ci` albo `mixed`, gdy potrzebne są przebiegi na stagingu). Kryteriów nie
osłabiasz; próg, którego nie da się osiągnąć, zostaje niezaliczony z uczciwym raportem
(✅ tylko z dowodem, ⚠️ bez dowodu).

## 6. Pliki: twoje i nie twoje

- **Twoje** (tylko ty je zmieniasz w czasie tej rozmowy): `infra/` dla `production`, nowy `deploy-production.yml`, dokumentacja użytkownika, teksty prawne.
- **Nie dotykasz:** staging (poza wspólnymi rolami Ansible, po próbnym scaleniu), moduły aplikacji.
- Pliki wspólne (`koordynacja.md`, „Pliki wspólne”): tylko własne sekcje i minimalne miejsca.

## 7. Podział na PR-y (propozycja, popraw według faktów)

1. **PR 1 (E16):** ADR hostingu (decyzja właściciela), kod `production`, `deploy-production.yml`.
2. **PR 2 (E16):** beta, strona statusu, dokumentacja, teksty prawne, `gates/G16.yaml`.
3. **PR 3 (E16):** dowód G16 po 30 dniach bety; potem E17.

Przy domknięciu etapu: statusy ✅ z dowodami w roadmapie (karta etapu; status ⏸ → ⬜ przy
starcie, ✅ przy zaliczeniu) i w `testy.md` (sekcja 3), twoje wiersze w `inwentaryzacja.md`,
README i README.pl (status; pilnuje `scripts/tests/test_readme_status.py`; przy konflikcie
z inną rozmową aktualizujesz po jej scaleniu), `docs/lekcje.md` (nowe pozycje na końcu).

## 8. Raport i wznowienie

- Po każdym kroku aktualizujesz swój plik stanu `docs/produkt/stan/10.md` (PR-y, dowody,
  decyzje, co dalej).
- Przy limicie: zapisz stan, wypchnij gotową gałąź i zaplanuj wznowienie `send_later` za
  60 minut z treścią: „Kontynuuj rozmowę 10 ścieżki produktu według
  docs/produkt/stan/10.md”.
- **Na koniec rozmowy raport dla właściciela (krótko):** co zaliczone (bramka, dowód, PR-y),
  co zostało (punkty inwentaryzacji z powodem), wynik testów z liczbami (także gdy wynik jest
  słaby), lista decyzji i kroków właściciela (każda z rekomendacją, kosztem i informacją, czy
  da się cofnąć).

Spodziewane sprawy właściciela: wybór i koszt serwera produkcyjnego (60–140 USD/mies.),
`terraform apply`, DNS, klucze age i sekrety produkcji, konta Better Stack i Sentry, zaproszenia
do bety, analiza prawna przed GA.
