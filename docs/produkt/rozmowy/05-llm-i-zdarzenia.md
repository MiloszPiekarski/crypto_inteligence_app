# GoatCash, ścieżka produktu: rozmowa 05, LLM i zdarzenia (E10 i E10a; bramki G10 i G10a)

Pracujesz w repo `MiloszPiekarski/crypto_inteligence_app`, w sesji w chmurze z dostępem push.
Odpowiadasz zawsze po polsku.

**Decyzja właściciela z 16.12.2026 (cytat):** „ok. koniec inzynierki. chce dokonczyc
produkt. wrocmy od poczatku i zacznijmy robic rzeczy ktore pominelismy. podziel to na
chaty” (ADR-0013, `docs/adr/0013-powrot-do-produktu.md`). Rozmowa koordynacyjna (01)
podzieliła pracę na rozmowy 02–11. **Ta rozmowa realizuje:** reszta etapu **E10** (warstwa LLM poza częścią z G10p) z bramką **G10** i etap **E10a** (Agent Zdarzeń) z bramką **G10a**, na newsach i analityku LLM z kroku M5 Mózgu AI.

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
- **stan rozmowy prowadzisz we własnym pliku `docs/produkt/stan/05.md`** (tworzysz go
  w pierwszym PR; tylko twój, więc bez konfliktów z innymi rozmowami); w `docs/stan-pracy.md`
  nie piszesz: sekcja „Ścieżka produktu: koordynacja” już wskazuje ten plik;
- gałęzie `claude/E10-<opis>`, etykiety PR: `E10` (G4), `E10a` (G10, G7, G5);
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
   `docs/produkt/inwentaryzacja.md`: E10-1…E10-16, E10a-1…E10a-9.
3. ADR-0013; ADR-0005 (bramka LLM), ADR-0009 (warstwa LLM w pracy, budżety), ADR-0012 (M5: newsy, analityk LLM; W3: budżet LLM).
4. `docs/dokumentacja/roadmapa.md`: karty E10 i E10a w całości; karta E21 (krok M5).
5. `docs/dokumentacja/testy.md`: sekcja 3 (wiersze G10, G10a), sekcje 1–2 (definicja
   ukończenia, rodzaje testów), „Jak bramki są egzekwowane”; `docs/wymagania.yaml`
   (wymagania z `gate:` G10, G10a); `gates/requirements.yaml` (mapa `produkt`, reguła
   przejściowa w komentarzu); raporty bramek pracy G10p w `docs/gates/`
   (co już jest i co przeszło do produktu).
6. Kod: `goatcash/llm/` (`config/models.yaml`, `_impl/{gateway,provider,validator,guard}.py`), `tests/llm/`, `.github/workflows/llm-eval.yml`, a z Mózgu AI: `goatcash/stream/_impl/news.py` (zbieranie RSS i ogłoszeń giełd działa od M1, #358) i planowany `goatcash/news/` (M5: analityk i katalog zdarzeń).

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

**Po G4 i po G21b** (krok M5 Mózgu AI: newsy z RSS, katalog zdarzeń, analityk LLM). Budżet LLM to
**W3** (ADR-0012): do „tak” właściciela z kwotą pracujesz wyłącznie na atrapie i nagranych
odpowiedziach. Zgłoszenia `tech-debt` warstwy LLM (punkt 4 zakresu) też czekają na start
(etykieta `E10` wymaga G4).

Jeśli warunek nie jest spełniony, nie piszesz kodu etapu: zapisujesz w swoim pliku stanu,
czego brakuje (bramka, krok Mózgu AI, decyzja właściciela), i kończysz
rozmowę krótkim raportem. Wolno ci przygotować plan i dokumentację (bez PR z etykietą etapu,
którego `gate-guard` by nie przepuścił).

## 4. Zakres

1. **E10:** EN (wspólnie z rozmową 07), Batch API, drugi dostawca za bramką (LiteLLM albo
   własny adapter; konto i klucz: właściciel), Langfuse samodzielnie na serwerze (bez konta),
   RAG na tabeli `embeddings`, klasyfikator newsów ≥ FinBERT + 5 pp. ze zbiorem etykiet
   (Label Studio lokalnie), tryb pogłębiony (inny model) w czacie, pamięć rozmów, regresja
   promptów w PR na nagraniach i rzadziej na prawdziwym modelu (budżet), 500 narracji z 0
   niezgodnych liczb, test awarii dostawców (E10-1…E10-13).
2. **E10a:** detektor, weryfikator, mapa powiązań, event study z nadwyżkowymi stopami
   i odpowiednikami, model fazy reakcji, kalendarz katalizatorów (poza FOMC/CPI z S13),
   uzupełnienia agenta, karta zdarzenia (E10a-1…E10a-9).
3. **G10p ⚠️** (E10-14): płatny przebieg tylko po zgodzie właściciela.
4. **Zgłoszenia** #267, #268, #269, #270, #291, #293, #295 (E10-15).

**Nie robisz** (przejęte albo cudze): pobieranie newsów, katalog zdarzeń z reakcją cen i analityk LLM z rekordem zdarzenia (M5, moduł `news`); kalendarz FOMC/CPI (E19 S13); rekomendacje kup/sprzedaj od modeli językowych (ADR-0011 pkt 5).

## 5. Pełna bramka i kryteria

**G10:** „0 niezgodnych liczb na 500 narracjach, klasyfikator ≥ FinBERT + 5 pp., test awarii
dostawców”. **G10a:** „0 fałszywych zdarzeń potwierdzonych, event study = ręczne przeliczenie,
brak wycieku w pamięci zdarzeń, prognozy reakcji skalibrowane” (`testy.md`, sekcja 3; tabele
„Testy” kart E10 i E10a; wiersz G10p w 3a). Wymagania z `gate: G10` i `gate: G10a`.

Zasady bramki: pierwszy PR etapu tworzy `gates/G<nr>.yaml` (sprawdzenia według `testy.md`
i tabeli „Testy” karty etapu) i job `gate-next` w `ci.yml`; zaliczenie to
`docs/gates/G<nr>.md` i `G<nr>.passed.json` z `scripts/gate_pass.py` po zielonym CI na
`main` (dowód `ci` albo `mixed`, gdy potrzebne są przebiegi na stagingu). Kryteriów nie
osłabiasz; próg, którego nie da się osiągnąć, zostaje niezaliczony z uczciwym raportem
(✅ tylko z dowodem, ⚠️ bez dowodu).

## 6. Pliki: twoje i nie twoje

- **Twoje** (tylko ty je zmieniasz w czasie tej rozmowy): `goatcash/llm/`, nowy `goatcash/events/`, `tests/llm/`, `llm-eval.yml`.
- **Nie dotykasz:** `goatcash/stream/` i `goatcash/news/` (Mózg AI; używasz przez `api`), `signals/`, `brain/`.
- Pliki wspólne (`koordynacja.md`, „Pliki wspólne”): tylko własne sekcje i minimalne miejsca.

## 7. Podział na PR-y (propozycja, popraw według faktów)

1. **PR 1 (E10):** drugi dostawca za bramką, Batch, Langfuse, pamięć, tryb pogłębiony,
   zgłoszenia, `gates/G10.yaml` (niezależny recenzent: warstwa LLM).
2. **PR 2 (E10):** klasyfikator, RAG, 500 narracji, dowód G10 (płatny przebieg tylko
   w budżecie W3).
3. **PR 3 (E10a):** moduł `events`, `gates/G10a.yaml`, dowód.

Przy domknięciu etapu: statusy ✅ z dowodami w roadmapie (karta etapu; status ⏸ → ⬜ przy
starcie, ✅ przy zaliczeniu) i w `testy.md` (sekcja 3), twoje wiersze w `inwentaryzacja.md`,
README i README.pl (status; pilnuje `scripts/tests/test_readme_status.py`; przy konflikcie
z inną rozmową aktualizujesz po jej scaleniu), `docs/lekcje.md` (nowe pozycje na końcu).

## 8. Raport i wznowienie

- Po każdym kroku aktualizujesz swój plik stanu `docs/produkt/stan/05.md` (PR-y, dowody,
  decyzje, co dalej).
- Przy limicie: zapisz stan, wypchnij gotową gałąź i zaplanuj wznowienie `send_later` za
  60 minut z treścią: „Kontynuuj rozmowę 05 ścieżki produktu według
  docs/produkt/stan/05.md”.
- **Na koniec rozmowy raport dla właściciela (krótko):** co zaliczone (bramka, dowód, PR-y),
  co zostało (punkty inwentaryzacji z powodem), wynik testów z liczbami (także gdy wynik jest
  słaby), lista decyzji i kroków właściciela (każda z rekomendacją, kosztem i informacją, czy
  da się cofnąć).

Spodziewane sprawy właściciela: W3 (miesięczny budżet LLM, kwota), konto i klucz drugiego
dostawcy, płatny przebieg G10p, nowy klucz Anthropic przed 19.02.2027.
