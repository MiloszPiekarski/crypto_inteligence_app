# Niezależna recenzja commitu 2068641 (S26, „uczciwe liczby”, decyzja S46)

Data: 19.12.2026. Recenzent: osobny agent, tylko odczyt (testy w tymczasowym worktree
`git worktree add --detach … 2068641`, usuniętym po recenzji). Zakres: `git diff origin/main 2068641`
(origin/main = 309fa29). Podstawa oceny: audyt `docs/recenzje/sygnaly-e19-audyt-3.md` (sekcje C i D)
i reguła z decyzji S46: „liczba procentowa przy stanie, agencie albo prognozie tylko wtedy, gdy jej
trafność została sprawdzona; „pewność” dopiero po 30 dniach decyzji na żywo; szansa agenta w tekstach
tylko dla agentów z potwierdzoną przewagą (dziś żaden)”.

## Uruchomione testy (rewizja 2068641)

- `uv run --frozen pytest -q --no-cov services/platform/tests/llm services/platform/tests/api/test_api_chat.py`
  → **2933 passed, 5 deselected** (280 s). Uwaga: `uv run pytest` z `services/platform` nie działa
  (brak grupy dev); trzeba uruchamiać z katalogu głównego.
- Mutacje (ręcznie, cofnięte):
  1. usunięcie warunku `e.agent.name in DIRECTION_PROVEN` w `build_data` → pada
     `test_agent_chances_only_for_proven_agents`;
  2. przywrócenie starego warunku `edge_shown` dla `prob_*`/`p_up_state_*` w `_plain_facts` → pada
     `test_regime_chances_never_reach_model`.
     Testy łapią regres obu zmian w warstwie LLM.
- `apps/web`: `pnpm exec vitest run` → **37 plików, 587 testów zaliczonych, 2 pliki pominięte**
  (w tym `test/spojnosc-kina.test.ts` i nowy `test/indeksowanie.test.ts` zielone);
  `pnpm exec tsc --noEmit -p .` → kod wyjścia 0.
- e2e (Playwright) i Caddy na żywo nie uruchamiane.

## Ustalenia

### B1 (blokujące): panel na tej samej stronie dalej pokazuje liczby, które commit usuwa z tekstów i z „Perspektywy”

S46 ogłasza regułę dla całej strony, a commit stosuje ją tylko w Narratorze/Adwokacie/czacie
i w `PerspektywaCeny`. Na stronie aktywa zostają:

- **Pewność stanu rynku z filtra HMM.** `apps/web/lib/fakty.ts:37-41` i `:115-119`: fakty `prob_*`
  agenta Reżim są dalej pokazywane od 60% w karcie agenta („Na czym opiera się ta ocena”,
  `components/KartaAgenta.tsx:205-219`), np. „Szansa: trend spadkowy 82,0%”, czyli dokładnie liczba
  z C2. Commit zmienił tylko etykietę `prob_crisis` („Szansa: skrajne wahania”), czyli świadomie
  zostawił ten wiersz. Tymczasem `PerspektywaCeny.tsx` na tej samej stronie pisze „jego trafności nie
  sprawdzaliśmy, więc bez procentu”. To samo dla `p_up_state_*` w „Szczegółach technicznych”
  (`lib/fakty.ts:122-128`).
- **Szansa wzrostu agentów bez potwierdzonej przewagi.** `components/KartaAgenta.tsx:136-139`
  („Szansa wzrostu w 24 h: …” od 60%), `components/LinaAgentow.tsx:25, 80` (kropka i wartość każdego
  agenta), `components/WyjasnienieShap.tsx:175` („Model ML ocenia szansę wzrostu w 24 h na …”).
  Przypadek z C3 („Historyczny: szansa wzrostu 36,5%” od agenta z Brierem 0,267 na żywo przy 0,250
  częstości) dalej jest na stronie w dwóch miejscach. Narrator po zmianie pisze o nim „kierunek bez
  przewagi”, więc strona przeczy sama sobie.

Poprawka: wspólna lista agentów z potwierdzoną przewagą (np. z API albo stała w `lib/` w parze
z `DIRECTION_PROVEN`) i ukrycie `p_up` w `Wniosek`, `LinaAgentow`, `WyjasnienieShap`; `prob_*`
i `p_up_state_*` w `opisaneFakty` zawsze jako „bez sprawdzonej trafności” (jak w LLM). Test
komponentu: dowód Reżimu z `prob_trend_down: 0.82` i dowód Historycznego z `p_up: 0.365` nie dają
na stronie ani „82”, ani „36,5”/„63,5”.

### W1: „pewność potwierdzona na żywo” = tylko 30 dni, bez sprawdzenia wyniku na żywo

`apps/web/lib/sygnaly.ts:320-332` (`potwierdzonaNaZywo`): warunek to wyłącznie `live_days ≥ 30`.
`live_days` to liczba różnych dni decyzji z rozliczonymi zapisami w oknie 90 dni
(`signals/_impl/forecast_ledger.py:264-269`, opis w `http_api/schemas.py:1078-1080`), więc znaczenie
pola jest użyte poprawnie, ale sam warunek nie mówi nic o trafności. Strażnik (CUSUM,
`forecast_ledger.py:59-66, 209-221`) przy prognozie 95%, która na żywo trafia w 85% dni, przyrasta
o ok. 0,058 na dzień (0,85·ln(0,90/0,95) + 0,15·ln(0,10/0,05)); po 30 dniach suma ≈ 1,7 < 2,944, więc
prognoza się nie wyłącza. Po 30 dniach strona wróci do „Z 95% pewnością …” przy 85% na żywo, czyli
do sytuacji z B4/C6. Nazwa `potwierdzonaNaZywo` obiecuje więcej, niż funkcja sprawdza.
Poprawka: dodatkowo wymóg trafności na żywo (np. odsetek trafionych dni albo dolna granica
przedziału Wilsona po dniach ≥ poziom − 5 pkt proc.); test z `live_days: 30` i `live_hits` na
poziomie 85% przy obietnicy 95% → bez słowa „pewnością”. Przy horyzoncie 7 dni 30 dni decyzji to
ok. 4 niezależne okna; warto to uwzględnić (np. próg w niezależnych oknach, nie w dniach).

### W2: „skrajne wahania” obok „panika, czyli silne spadki ceny”

Commit zmienia etykietę `crisis` na „skrajne wahania” (frontend, `narrator.REGIME_LABELS`, czat),
ale reguła ryzyka `panika` (`fusion/config/risk.yaml:40-43`) przy tym samym stanie daje komunikat
`fusion/config/messages.yaml:20-22`: „Stan rynku: panika, czyli silne spadki ceny przy bardzo dużych
wahaniach.” Ten tekst trafia do powodów ryzyka (`PasekRyzyka.tsx`, `r.text` z
`http_api/assessment.py:69`), do komunikatów na stronie aktywa i do danych modelu językowego
(`narrator.build_data`, `komunikaty`). Dla pary z C2 (UNI +11,65%) strona pokaże „Stan rynku: skrajne
wahania” i jednocześnie „panika, czyli silne spadki ceny”. To jest bardziej mylące niż samo
„kryzys”, które commit poprawia. Poprawka: nowa wersja `messages.yaml` (v4) z tekstem bez kierunku
(„skrajne wahania ceny”), uwaga na `_templates().conforms` (oceny zapisane w v3) i test słownikowy G9p.

### W3: częstość wzrostów agenta Historycznego dalej trafia do modelu językowego

`narrator._plain_facts` ukrywa `n_up` tylko przy częstości bliżej 50% (`_up_share_shown`,
`narrator.py:226-232`), bez związku z `DIRECTION_PROVEN`. Sprawdzone na rewizji:
`_plain_facts({'k': 50, 'n_up': 33, …})` → `{'k': 50, 'n_up': 33, …}`. Model może napisać „33 z 50
podobnych sytuacji zakończyło się wzrostem” (obie liczby są w danych, zdanie bez słowa „szansa”,
więc `chance_problems` go nie zatrzyma). To ta sama informacja co ukryta „szansa wzrostu 66%” agenta
bez przewagi (C3). Poprawka: dla agentów spoza `DIRECTION_PROVEN` `n_up` ukryte zawsze (test
w `test_llm_owner_threshold.py`). To samo dotyczy panelu (`opisaneFakty`, `analogie()` w
`PerspektywaCeny`), jeśli reguła S46 ma obejmować stronę (B1).

### W4: ocena łączna może dalej pokazać szansę agenta, którego dowód jest „bez przewagi”

`build_data` (`narrator.py:319`) pokazuje `ocena.szansa_wzrostu_proc`, gdy `direction_verdict` daje
stronę, a to zależy tylko od `edge_shown` i od tego, czy źródłem nie jest punkt odniesienia
(`fusion/_impl/assessment.py:236-241`). Gdy fuzja przy kolejnym treningu wybierze `best_agent` =
`historical` (albo zważy kilku agentów bez potwierdzonej przewagi), nagłówek szablonu brzmi „przewaga
spadku (szansa wzrostu 36,5%)”, a dowód tego samego agenta w tych samych danych ma „ocena_kierunku:
bez przewagi”. Dziś fuzja wybiera `baseline_freq` (audyt), więc ścieżka jest uśpiona. Trzeba albo
zapisać jawnie, że wybór fuzji w walk-forward jest „dowodem przewagi” w sensie S46, albo powiązać
liczbę oceny z tą samą listą (`source_agent in DIRECTION_PROVEN` dla `best_agent`). Ta sama liczba
jest w `KartaOceny.tsx:86-91` i w czacie (`chat.py:536-540`).

### W5: etykieta „typ testowy” nie wszędzie, gdzie jest sygnał

Wiersz S26 w roadmapie mówi „etykieta »typ testowy« nad wnioskiem planu i na listach”, a
`OPIS_TESTOWEGO` (`lib/sygnaly.ts:178-180`) „w nagłówku karty i na listach sygnałów”. Brakuje jej:

- w kolumnie „Kup / Sprzedaj” tabeli przeglądu (`components/TabelaPrzegladu.tsx:227-231`; prop
  `sygnaly` niesie tylko stronę, bez `type_status`);
- przy carry na stronie głównej (`app/page.tsx:236-246`) i na `/sygnaly` (`app/sygnaly/page.tsx:410-415`),
  mimo że `CarrySignal.type_status` istnieje (`http_api/schemas.py:838`), a `PlanTransakcji` (carry)
  i alerty Telegram (`alerts/_impl/notify.py:367-368`) ją pokazują.

### D1: robots.txt `Disallow: /` razem z `noindex`

`app/robots.ts` blokuje pobieranie całej strony, więc wyszukiwarka nie zobaczy ani
`<meta name="robots" content="noindex, nofollow">`, ani `X-Robots-Tag`. Jeśli `app.goatcash.app`
jest już w indeksie, adresy mogą zostać w wynikach jako same URL-e. Do wycofania z indeksu lepszy jest
sam `noindex` (bez `Disallow`) do czasu usunięcia, potem ewentualnie `Disallow`. Dla nowego,
nieindeksowanego hosta obecny układ wystarcza. Sam Caddy jest poprawny: `X-Robots-Tag` w bloku
`header` obu hostów, `-Server`, HSTS, nosniff, COOP/CORP i reguły `Cache-Control` bez zmian
(`scripts/tests/test_workflows.py:1019-1021` to sprawdza).

### D2: asercja e2e o `noindex` na 404 straciła sens

`apps/web/e2e/stany.spec.ts:233-234`: `content^="noindex"` pasuje teraz do metadanych układu na każdej
stronie, więc nie sprawdza już D12 (Next dodaje `noindex` przy 404 po rozpoczęciu strumienia).
Strona 404 jest dalej sprawdzana tytułem i nagłówkiem, więc to nie regres funkcji, ale asercja
niczego nie dowodzi. Można sprawdzać dokładnie `content="noindex"` (meta z `not-found`), jeśli Next
renderuje oba, albo zapisać w komentarzu, że D12 pokrywa teraz noindex całego stagingu.

### D3: zapisane narracje sprzed wdrożenia

`stored_problems` (`llm/_impl/validator.py:829-843`) nie zatrzyma „szansa wzrostu 36,5%” (poza
przedziałem 40–60%), więc narracja zapisana przed wdrożeniem pokazuje się do następnej (do ok. 4 h,
`llm/_impl/job.py`, `EVERY_H`). Krótkie okno; ewentualnie podbić wersję/odrzucać narracje
z `szansa wzrostu` przy dowodzie agenta albo pominąć narracje sprzed wdrożenia.

### D4: przykłady w aktywnych promptach mają szanse agentów

`prompts/narrator/v5.yaml:72-79`, `prompts/advocate/v3.yaml:53`, `prompts/chat/v7.yaml:109-112`:
przykłady pokazują dowody z `szansa_wzrostu_proc` i zdania „Agent Trend podaje szansę wzrostu 66,1%”.
Dane już nigdy takich pól nie mają, więc walidator odrzuci każdą wymyśloną liczbę, ale przykłady
zachęcają do zdań o kierunku agentów. Zmiana promptu wymaga płatnej ewaluacji (tryb pracy pkt 11),
więc do zrobienia przy następnej wersji promptu; warto zapisać to jako znany dług.

### D5: drobne w tekstach i testach

- `components/komponenty.test.tsx` (nowy test zastrzeżenia ryzyka): `window_days: 1` łamie schemat
  (`VolatilityVsNorm.window_days ge=2`, `http_api/schemas.py:236`); oczekiwany tekst „okresów
  1-dniowych” nie wystąpi na żywo. Lepiej 30.
- `PasekRyzyka.tsx:19`: „jednego progu dla wszystkich 20 par”: zgodne z `risk_thresholds`
  (`fusion/_impl/walkforward.py:349-358`, jeden próg z całej rozgrzewki), ale liczba 20 jest wpisana na
  stałe.
- `lib/sygnaly.ts:601`: „Znak 80%: stawka … dodatnia” brzmi nienaturalnie; np. „Dodatnia stawka
  (poziom 80%): …”.
- Audyt `sygnaly-e19-audyt-3.md:12` odsyła do „sekcji »Odpowiedź« na końcu”, której w pliku nie ma
  (`grep -n Odpowied` daje tylko linię 12).
- Sygnały typu testowego dalej mają „pewność 6X%” (`app/page.tsx:218`, `app/sygnaly/page.tsx:106`),
  choć S46 mówi „pewność dopiero po 30 dniach na żywo”. Etykieta „typ testowy” to łagodzi; warto
  zapisać, że reguła 30 dni dotyczy prognoz, nie pewności sygnału z ADR-0011.

## Obszary bez uwag

- Wstrzykiwanie poleceń: zmiana tylko usuwa pola z danych modelu; nowe teksty (`REGIME_LABELS`,
  `PLATFORM_INFO`) są stałe, bez cyfr, i przechodzą słownik i walidator (testy czatu zielone). Żadne
  nowe pole tekstowe z bazy ani od użytkownika nie trafia do modelu.
- Walidator: `facts_of` traci `chances` z `prob_*`/agentów, więc odrzuci tylko teksty z liczbą szansy,
  której nie ma w danych; to zamierzone. Poprawne teksty (szansa oceny łącznej, przedziały, liczby
  faktów) przechodzą (2933 testy, w tym ewaluacyjne z atrapą).
- `KartaAgenta.trafnoscPoLudzku`: próg 5% z jawnym „bez testu istotności” jest uczciwy; tekst
  „gorzej” bez progu jest ostrożny w dobrą stronę.
- `PasekRyzyka`: percentyl i okno z `/outlook` tej samej oceny (`assessment_id` sprawdzany w
  `aktywa/[id]/page.tsx:323-329`), słownictwo zgodne z `PerspektywaCeny.tsx:99-100`.
- Spójność kina: nowe elementy używają `drugorzedny`/`kino-drugorzedny`, bez własnych kolorów;
  `spojnosc-kina.test.ts` zielony. Na telefonie: krótkie wstawki w treści akapitu, bez nowych układów.
- Strona główna: komunikat o pustym dzienniku (`settled === 0`) jest prawdziwy; zdanie „Ty
  decydujesz” nie przeczy już FAQ. Stopka: źródła zgodne z kodem (Binance, Deribit, Coinbase,
  Coin Metrics, DefiLlama, Alternative.me występują w `services/platform/src/goatcash`).

## Werdykt

**Nie scalać w obecnym stanie; scalić po poprawce B1 i W1–W3** (W4 i W5 mogą być w tym samym PR
albo jawnie zapisane jako znany dług w S46; drobne według uznania). Zmiany w warstwie LLM są
poprawne, dobrze przetestowane i nie otwierają drogi do wstrzyknięcia poleceń; problemem jest to, że
ta sama strona dalej pokazuje liczby, które commit uznaje za niesprawdzone (B1), a nowa reguła
„30 dni” może po miesiącu przywrócić „Z 95% pewnością” przy słabym wyniku na żywo (W1).

## Odpowiedź asystenta (19.12.2026)

| Ustalenie | Decyzja     | Co zmieniono                                                                                                                                                                                                                                                                                                                                                                     |
| --------- | ----------- | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| B1        | naprawiamy  | Jedna lista agentów z potwierdzoną przewagą: `DIRECTION_PROVEN` w `fusion/_impl/assessment.py` (pusta), w panelu `AGENCI_Z_PRZEWAGA` (`lib/sygnaly.ts`), zgodność pilnuje `test/przewaga-agentow.test.ts`. Karta agenta, lina agentów, SHAP i analogie pokazują szansę tylko dla agenta z listy; `prob_*` i `p_up_state_*` w faktach bez liczby („trafności nie sprawdzaliśmy”). |
| W1        | naprawiamy  | `potwierdzonaNaZywo`: 30 dni decyzji **i** trafność na żywo nie niższa od obietnicy o więcej niż 2 pkt proc. (`TOLERANCJA_POTWIERDZENIA`); test z 88% / 87,9% przy 90%.                                                                                                                                                                                                          |
| W2        | naprawiamy  | Komunikat reguły `panika` (`messages.yaml`, wersja 4): „Stan rynku: skrajne wahania ceny (stan modelu o największej zmienności, w górę albo w dół)”. Kod reguły bez zmian (zapisane oceny).                                                                                                                                                                                      |
| W3        | naprawiamy  | `_plain_facts(facts, proven)`: `n_up` tylko dla agenta z `DIRECTION_PROVEN`; to samo w panelu (`opisaneFakty(…, agent)`).                                                                                                                                                                                                                                                        |
| W4        | naprawiamy  | `direction_verdict`: reguła awaryjna z jednym agentem spoza `DIRECTION_PROVEN` daje `no_edge` (API, Narrator, Adwokat, czat i panel korzystają z tej reguły). Fuzja wielu agentów (`method = fusion`) zostaje przy przewadze z walk-forward: znany dług, zapisany w S46.                                                                                                         |
| W5        | naprawiamy  | „(testowy)” w kolumnie Sygnał na `/rynek` (test), przy carry na stronie głównej i na `/sygnaly`.                                                                                                                                                                                                                                                                                 |
| D1        | naprawiamy  | `robots.ts` usunięty: robot musi zobaczyć `noindex` (metadane) i `X-Robots-Tag` (Caddy). Test pilnuje braku pliku.                                                                                                                                                                                                                                                               |
| D2        | odpowiadamy | Cel D12 (strona nieistniejącego aktywa nie trafia do indeksu) jest teraz spełniony szerzej: `noindex` ma każda strona. Asercja zostaje przy `^="noindex"`; tytuł i nagłówek 404 są sprawdzane dalej.                                                                                                                                                                             |
| D3        | znany dług  | Narracje zapisane przed wdrożeniem z szansą agenta mogą być widoczne do ok. 4 h (kolejne generowanie je zastępuje).                                                                                                                                                                                                                                                              |
| D4        | znany dług  | Przykłady w aktywnych promptach (narrator v5, advocate v3, chat v7) mają szanse agentów; walidator odrzuca liczby spoza danych. Nowa wersja promptu wymaga płatnej oceny (`llm-eval`), więc dopiero przy najbliższej zmianie promptu (tryb ścieżki pracy, pkt 11).                                                                                                               |
| D5        | naprawiamy  | `window_days: 2` w teście; „wszystkich par” zamiast „20 par”; „Znak kolejnej stawki (poziom X%)”; sekcja „Odpowiedź” w audycie; w S46 dopisane, że reguła 30 dni dotyczy prognoz, a pewność sygnału to skalibrowana pewność modelu z etykietą „typ testowy”.                                                                                                                     |
