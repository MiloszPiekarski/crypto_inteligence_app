# GoatCash, ścieżka produktu: rozmowa 04, agenci, ML i fuzja pełne (E7, E8, E9; bramki G7, G8, G9)

Pracujesz w repo `MiloszPiekarski/crypto_inteligence_app`, w sesji w chmurze z dostępem push.
Odpowiadasz zawsze po polsku.

**Decyzja właściciela z 16.12.2026 (cytat):** „ok. koniec inzynierki. chce dokonczyc
produkt. wrocmy od poczatku i zacznijmy robic rzeczy ktore pominelismy. podziel to na
chaty” (ADR-0013, `docs/adr/0013-powrot-do-produktu.md`). Rozmowa koordynacyjna (01)
podzieliła pracę na rozmowy 02–11. **Ta rozmowa realizuje:** pełne etapy **E7** (agenci i Forecast Ledger), **E8** (ML i MLOps) i **E9** (fuzja, Risk Governor, Indeks Gotowości) z bramkami **G7**, **G8**, **G9**, bez dublowania modeli, rejestru i douczania Mózgu AI.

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
- **stan rozmowy prowadzisz we własnym pliku `docs/produkt/stan/04.md`** (tworzysz go
  w pierwszym PR; tylko twój, więc bez konfliktów z innymi rozmowami); w `docs/stan-pracy.md`
  nie piszesz: sekcja „Ścieżka produktu: koordynacja” już wskazuje ten plik;
- gałęzie `claude/E7-<opis>`, etykiety PR: `E7` (G5), `E8` (G5, G7), `E9` (G7, G8);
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
   `docs/produkt/inwentaryzacja.md`: E7-1…E7-10, E8-1…E8-9, E9-1…E9-8.
3. ADR-0013; ADR-0012 (decyzje M3: rejestr w bazie zamiast MLflow; M4–M6: reżim, strażnik ryzyka, mistrz i pretendent, dryf), ADR-0011.
4. `docs/dokumentacja/roadmapa.md`: karty E7, E8, E9 w całości; karty E20 i E21 (kroki M3, M4, M6).
5. `docs/dokumentacja/testy.md`: sekcja 3 (wiersze G7, G8, G9), sekcje 1–2 (definicja
   ukończenia, rodzaje testów), „Jak bramki są egzekwowane”; `docs/wymagania.yaml`
   (wymagania z `gate:` G7, G8, G9); `gates/requirements.yaml` (mapa `produkt`, reguła
   przejściowa w komentarzu); raporty bramek pracy G7p, G8p, G8p2, G9p w `docs/gates/`
   (co już jest i co przeszło do produktu).
6. Kod: `goatcash/agents/` (`config/agents.yaml`, `_impl/agents.py`), `goatcash/ml/`, `goatcash/fusion/` (`config/params.json`, `_impl/walkforward.py`), `goatcash/ledger/`, `.github/workflows/{agents-report,ml-report,ml-model}.yml`, a z Mózgu AI: rejestr modeli i mistrz/pretendent.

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

**Po zaliczeniu G5** (rozmowa 03). E8 po G7, E9 po G8. Tryb cienia, dryf i retrening (E8-6…E8-8)
biorą mechanizm z kroku M6 Mózgu AI, więc G8 domykasz po G21c albo z uczciwym raportem, czego
brakuje.

Jeśli warunek nie jest spełniony, nie piszesz kodu etapu: zapisujesz w swoim pliku stanu,
czego brakuje (bramka, krok Mózgu AI, decyzja właściciela), i kończysz
rozmowę krótkim raportem. Wolno ci przygotować plan i dokumentację (bez PR z etykietą etapu,
którego `gate-guard` by nie przepuścił).

## 4. Zakres

1. **Najpierw ♻️ MLflow (E7-8, E8-2):** ADR-0012 (decyzja M3) zastępuje MLflow własnym
   rejestrem w bazie. Zapisz jawną decyzję w kartach E7 i E8 i używaj rejestru Mózgu AI.
2. **E7:** agenci Mean Reversion (OU), Levels, Derivatives, Data Quality; Kalman, Donchian
   i momentum w Trend; ryzyko płynności z arkusza (dane z M1); `baseline_persistence`
   i `baseline_vol`; 14 dni dowodów na stagingu bez luk; wydajność; testy właściwości
   (E7-1…E7-10).
3. **E8:** horyzonty 4 h i 7 d dla `ml_forecaster`; Optuna z każdą próbą w rejestrze prób
   (decyzja M8); Anomaly Agent (uzgodnij z detektorem nowości M3); testy wydajności
   inferencji (E8-1, E8-3, E8-5, E8-9).
4. **E9:** wagi Hedge per reżim, Indeks Gotowości (najpierw decyzja, czy zostaje obok karty
   decyzji M4), endpointy Radaru (dane ze skanerów M3), ablacje i udział Shapleya, 1000 ocen
   wzorcowych, warunek „Brier fuzji ≤ najlepszy agent” jako blokujący (E9-1…E9-8). Dziś
   fuzja działa na regule awaryjnej (`baseline_freq`); jeśli warunek nie przechodzi, G9 jest
   niezaliczona z uczciwym raportem.

**Nie robisz** (przejęte albo cudze): tryb cienia, promocja, dryf i cotygodniowy retrening (M6); weto dla bota (strażnik ryzyka M4); skanery okazji (M3); cokolwiek w `signals/`.

## 5. Pełna bramka i kryteria

**G7:** „Testy właściwości agentów, 14 dni dowodów bez luk, Ledger = ręczne przeliczenie”.
**G8:** „Odtwarzalność, brak wycieku, raport walk-forward, tryb cienia”. **G9:** „Fuzja ≤
najlepszy agent (Brier), reguły weta 100% pokryte, ablacje” (`testy.md`, sekcja 3; tabele
„Testy” kart E7–E9; wiersze G7p, G8p, G8p2, G9p w 3a). Wymagania z `gate: G7`, `G8`, `G9`.

Zasady bramki: pierwszy PR etapu tworzy `gates/G<nr>.yaml` (sprawdzenia według `testy.md`
i tabeli „Testy” karty etapu) i job `gate-next` w `ci.yml`; zaliczenie to
`docs/gates/G<nr>.md` i `G<nr>.passed.json` z `scripts/gate_pass.py` po zielonym CI na
`main` (dowód `ci` albo `mixed`, gdy potrzebne są przebiegi na stagingu). Kryteriów nie
osłabiasz; próg, którego nie da się osiągnąć, zostaje niezaliczony z uczciwym raportem
(✅ tylko z dowodem, ⚠️ bez dowodu).

## 6. Pliki: twoje i nie twoje

- **Twoje** (tylko ty je zmieniasz w czasie tej rozmowy): `goatcash/agents/`, `goatcash/ml/`, `goatcash/fusion/`, `goatcash/ledger/` (bez zmiany kontraktu Ledgera sygnałów).
- **Nie dotykasz:** `goatcash/signals/`, `brain/`, `bot_core/`, rejestr modeli i mistrz/pretendent Mózgu AI (używasz przez `api`).
- Pliki wspólne (`koordynacja.md`, „Pliki wspólne”): tylko własne sekcje i minimalne miejsca.

## 7. Podział na PR-y (propozycja, popraw według faktów)

1. **PR 1 (E7):** agenci, Kalman, OU, punkty odniesienia, `gates/G7.yaml`; potem 14 dni na
   stagingu i dowód G7.
2. **PR 2 (E8):** horyzonty, Optuna, Anomaly, rejestr, `gates/G8.yaml`, dowód G8.
3. **PR 3 (E9):** Hedge, Indeks, Radar, ablacje, golden files, `gates/G9.yaml`, dowód G9.
   (Trzy etapy = do 9 PR-ów łącznie; 1–3 na etap.)

Przy domknięciu etapu: statusy ✅ z dowodami w roadmapie (karta etapu; status ⏸ → ⬜ przy
starcie, ✅ przy zaliczeniu) i w `testy.md` (sekcja 3), twoje wiersze w `inwentaryzacja.md`,
README i README.pl (status; pilnuje `scripts/tests/test_readme_status.py`; przy konflikcie
z inną rozmową aktualizujesz po jej scaleniu), `docs/lekcje.md` (nowe pozycje na końcu).

## 8. Raport i wznowienie

- Po każdym kroku aktualizujesz swój plik stanu `docs/produkt/stan/04.md` (PR-y, dowody,
  decyzje, co dalej).
- Przy limicie: zapisz stan, wypchnij gotową gałąź i zaplanuj wznowienie `send_later` za
  60 minut z treścią: „Kontynuuj rozmowę 04 ścieżki produktu według
  docs/produkt/stan/04.md”.
- **Na koniec rozmowy raport dla właściciela (krótko):** co zaliczone (bramka, dowód, PR-y),
  co zostało (punkty inwentaryzacji z powodem), wynik testów z liczbami (także gdy wynik jest
  słaby), lista decyzji i kroków właściciela (każda z rekomendacją, kosztem i informacją, czy
  da się cofnąć).
