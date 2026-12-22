# GoatCash, ścieżka produktu: rozmowa 03, dane i cechy pełne (E4 i E5, bramki G4 i G5)

Pracujesz w repo `MiloszPiekarski/crypto_inteligence_app`, w sesji w chmurze z dostępem push.
Odpowiadasz zawsze po polsku.

**Decyzja właściciela z 16.12.2026 (cytat):** „ok. koniec inzynierki. chce dokonczyc
produkt. wrocmy od poczatku i zacznijmy robic rzeczy ktore pominelismy. podziel to na
chaty” (ADR-0013, `docs/adr/0013-powrot-do-produktu.md`). Rozmowa koordynacyjna (01)
podzieliła pracę na rozmowy 02–11. **Ta rozmowa realizuje:** pełne etapy **E4** (dane rynkowe) i **E5** (feature store) z bramkami **G4** i **G5**, na danych minutowych, które zbiera krok M1 Mózgu AI.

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
- **stan rozmowy prowadzisz we własnym pliku `docs/produkt/stan/03.md`** (tworzysz go
  w pierwszym PR; tylko twój, więc bez konfliktów z innymi rozmowami); w `docs/stan-pracy.md`
  nie piszesz: sekcja „Ścieżka produktu: koordynacja” już wskazuje ten plik;
- gałęzie `claude/E4-<opis>`, etykiety PR: `E4` (mapa `produkt`: G3), potem `E5` (G4);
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
   `docs/produkt/inwentaryzacja.md`: E4-1…E4-16, E5-1…E5-6, E17-2.
3. ADR-0013; ADR-0002 (model danych), ADR-0003 (magistrala), ADR-0007 (staging), ADR-0012 (Mózg AI: decyzje M1, M3–M6, sprawy W4 i W5).
4. `docs/dokumentacja/roadmapa.md`: karty E4 i E5 w całości, sekcja „Ścieżka Mózgu AI” i karta E20 (krok M1 i M2: co robi Mózg AI).
5. `docs/dokumentacja/testy.md`: sekcja 3 (wiersze G4, G5), sekcje 1–2 (definicja
   ukończenia, rodzaje testów), „Jak bramki są egzekwowane”; `docs/wymagania.yaml`
   (wymagania z `gate:` G4, G5); `gates/requirements.yaml` (mapa `produkt`, reguła
   przejściowa w komentarzu); raporty bramek pracy G4p, G5p w `docs/gates/`
   (co już jest i co przeszło do produktu).
6. Kod: `goatcash/marketdata/` (`config/universe.toml`, `_impl/sources.py`, `dq.py`, `gaps.py`, `runtime.py`, `read.py`), `goatcash/features/`, migracje, `.github/workflows/{data-report,marketdata-probe}.yml`, a od Mózgu AI (na `main`): `goatcash/stream/` i zbiór minutowy.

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

**Po zaliczeniu G20a** (krok M1 Mózgu AI: WebSockety, świece 1 min, transakcje, arkusz,
likwidacje, dwa znaczniki czasu) — sprawdź `docs/gates/G20a.passed.json` na `main`. E5 (G5)
zaczynasz po G4 i po **G20b** (krok M2: zbiór cech minutowych), żeby nie budować drugiego
silnika cech. ~~Przed G20a możesz tylko przygotować plan i zapis decyzji o uniwersum~~: od reguły
przyspieszenia (20.12.2026) G20a (krok M1) nie blokuje E4 ani E5; nie przejmujesz tylko plików
M1 (`goatcash/stream/`) i zbioru minutowego M2.

Jeśli warunek nie jest spełniony, nie piszesz kodu etapu: zapisujesz w swoim pliku stanu,
czego brakuje (bramka, krok Mózgu AI, decyzja właściciela), i kończysz
rozmowę krótkim raportem. Wolno ci przygotować plan i dokumentację (bez PR z etykietą etapu,
którego `gate-guard` by nie przepuścił).

## 4. Zakres

1. **Najpierw ♻️ E4-1 (uniwersum):** karta E4 mówi „150 par i 4 giełdy”, a ADR-0012 (W5)
   startuje z 20 parami i rozszerza do 30 po pomiarze miejsca z M1 (W4: serwer 2 OCPU /
   12 GB, wolumen 100 GB). Na podstawie pomiaru z raportu M1 zaproponuj liczbę par i giełd,
   które serwer uniesie, zapisz decyzję asystenta w karcie E4 i w `testy.md` (G4) jako jawną
   zmianę progu „150 par” **tylko z akceptacją właściciela** (próg pełnej bramki zmienia
   właściciel; do tego czasu G4 pozostaje na 150 parach). Większy serwer = W4 (twardy stop).
2. **E4 bez dublowania M1:** agregaty ciągłe 5 min–1 d (E4-5) na świecach 1 min z M1; historia
   1 h i 1 d od 2019 (E4-6); dane dodatkowe DefiLlama, Fear & Greed, FRED (E4-7; RSS robi M5);
   wspólny token bucket w Valkey z metrykami 429 (E4-8) w uzgodnieniu z właścicielem
   `goatcash/stream/`; wersje świec (E4-16); testy: 500 świec vs ponowne pobranie (E4-10), agregaty
   vs giełda (E4-11), Toxiproxy (E4-12), 72 h na stagingu (E4-13; jeśli raport G20a obejmuje
   zakres G4, użyj go jako dowodu i napisz to wprost), codzienny test kontraktowy API giełd
   w cronie (E4-14, E17-2).
3. **E5:** cechy do ok. 60 w `fs-1` (E5-1) bez dublowania zbioru minutowego M2 (dominacja BTC,
   Fear & Greed, TVL, cechy derywatów przeniesione z `signals/_impl/carry.py` do feature store
   tylko za zgodą ścieżki sygnałów); eksport miesięczny Parquet na R2 (E5-2; najpierw sprawdź
   darmowy limit R2 w cenniku, ponad limit: twardy stop); polityki retencji (E5-3); live vs
   replay 7 dni dla `fs-1` (E5-4); wydajność (E5-5) na uniwersum z punktu 1; test eksportu
   (E5-6).

**Nie robisz** (przejęte albo cudze): WebSockety, świece 1 min, transakcje, arkusz, likwidacje, archiwum surowe Parquet (M1); zbiór cech minutowych i backtester minutowy (M2); derywaty co godzinę i basis kwartalny (E19); RSS i newsy (M5).

## 5. Pełna bramka i kryteria

**G4** (`testy.md`, sekcja 3): „kompletność ≥ 99,9%, DQ wykrywa ≥ 95% błędów, 72 h bez
interwencji”; tabela „Testy” karty E4; wiersz G4p w 3a (kolumna „przechodzi do produktu”).
**G5:** „Test point-in-time 100%, live = replay, wskaźniki zgodne z referencją”; tabela
„Testy” karty E5; wiersz G5p. Wymagania z `gate: G4` i `gate: G5` w `docs/wymagania.yaml`.

Zasady bramki: pierwszy PR etapu tworzy `gates/G<nr>.yaml` (sprawdzenia według `testy.md`
i tabeli „Testy” karty etapu) i job `gate-next` w `ci.yml`; zaliczenie to
`docs/gates/G<nr>.md` i `G<nr>.passed.json` z `scripts/gate_pass.py` po zielonym CI na
`main` (dowód `ci` albo `mixed`, gdy potrzebne są przebiegi na stagingu). Kryteriów nie
osłabiasz; próg, którego nie da się osiągnąć, zostaje niezaliczony z uczciwym raportem
(✅ tylko z dowodem, ⚠️ bez dowodu).

## 6. Pliki: twoje i nie twoje

- **Twoje** (tylko ty je zmieniasz w czasie tej rozmowy): `marketdata/config/universe.toml` (po uzgodnieniu z Mózgiem AI, W5), nowe adaptery danych dodatkowych w `marketdata/_impl/`, token bucket, migracja agregatów ciągłych i retencji, `features/` poza zbiorem minutowym M2, nowy workflow testu kontraktowego.
- **Nie dotykasz:** `goatcash/stream/` (Mózg AI), `derivatives.py` i `quarterly.py` (E19), `signals/`, `brain/`, `news/`, zbiór minutowy w `features` (M2).
- Pliki wspólne (`koordynacja.md`, „Pliki wspólne”): tylko własne sekcje i minimalne miejsca.

## 7. Podział na PR-y (propozycja, popraw według faktów)

1. **PR 1 (E4):** decyzja o uniwersum (dokumentacja), agregaty ciągłe, historia od 2019, dane
   dodatkowe, token bucket, testy, `gates/G4.yaml`, workflow testu kontraktowego.
2. **PR 2 (E4):** raport 72 h (dowód `mixed`) i domknięcie G4.
3. **PR 3 (E5):** cechy, eksport, retencja, live vs replay, `gates/G5.yaml`, domknięcie G5.

Przy domknięciu etapu: statusy ✅ z dowodami w roadmapie (karta etapu; status ⏸ → ⬜ przy
starcie, ✅ przy zaliczeniu) i w `testy.md` (sekcja 3), twoje wiersze w `inwentaryzacja.md`,
README i README.pl (status; pilnuje `scripts/tests/test_readme_status.py`; przy konflikcie
z inną rozmową aktualizujesz po jej scaleniu), `docs/lekcje.md` (nowe pozycje na końcu).

## 8. Raport i wznowienie

- Po każdym kroku aktualizujesz swój plik stanu `docs/produkt/stan/03.md` (PR-y, dowody,
  decyzje, co dalej).
- Przy limicie: zapisz stan, wypchnij gotową gałąź i zaplanuj wznowienie `send_later` za
  60 minut z treścią: „Kontynuuj rozmowę 03 ścieżki produktu według
  docs/produkt/stan/03.md”.
- **Na koniec rozmowy raport dla właściciela (krótko):** co zaliczone (bramka, dowód, PR-y),
  co zostało (punkty inwentaryzacji z powodem), wynik testów z liczbami (także gdy wynik jest
  słaby), lista decyzji i kroków właściciela (każda z rekomendacją, kosztem i informacją, czy
  da się cofnąć).

Spodziewane sprawy właściciela: liczba par w G4 (zmiana progu pełnej bramki), W4 (większy
serwer, `terraform plan` uruchamia właściciel), R2 ponad darmowy limit (jeśli wyjdzie).
