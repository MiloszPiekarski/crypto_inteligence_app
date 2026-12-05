# Trzeci niezależny audyt E9: fuzja, ocena ryzyka, komunikaty, bramka G9p (werdykt: DO POPRAWY)

- **Kiedy:** 05.12.2026 (ok. 11:40–12:50 UTC), po zamknięciu E9 i poprawkach po drugim audycie
  (stan `main` = `2902b1a`, po #183–#185 i #192). Trzeci audyt na prośbę właściciela
  05.12.2026 („chcę porządnego i sprawdzenia całego E9. Nie zakładaj, że jest dobrze”; zgoda
  na niezależnego agenta ok. 45–60 min).
- **Źródło:** raport końcowy osobnego agenta bez kontekstu budowy E9 i bez wniosków
  budującego (dostał prompt właściciela i listę plików; wcześniejsze audyty jako twierdzenia do
  sprawdzenia), przeniesiony bez zmian treści poniżej linii. Pliki robocze audytora (skrypty
  mutacji, pomiar zapytania ocen, wzorce niezależne) poza repo, nie zachowane.
- **Co z tym zrobiono:** werdykt i ustalenia z rekomendacjami pokazane właścicielowi
  05.12.2026; właściciel dał zgodę z góry („daje zgody”), więc poprawki od razu w PR
  `claude/E9-poprawki-audytu-3`; obsługa ustaleń w `docs/gates/G9p.md`, sekcja „Trzeci audyt
  E9”.

---


- **Data:** 05.12.2026 (ok. 11:40–12:50 UTC). **Stan audytowany:** `origin/main` = `2902b1a`
  (po #192; kod E9 ostatnio zmieniony w #183 `3c24c35`, później tylko E11 i dokumentacja).
- **Audytor:** osobny agent bez kontekstu budowy E9 i bez wniosków budującego; własna kopia
  robocza (`git worktree`, `HEAD` odłączony na `origin/main`), nic nie wypchnięte, żadnych PR,
  komentarzy ani zmian ustawień. GitHub tylko `gh api` (odczyt). Staging tylko `GET`
  (najwyżej 1 zapytanie naraz, łącznie ok. 60 zapytań).
- **Narzędzia:** `uv sync --frozen`, `dockerd` uruchomiony w sesji, Postgres z Timescale
  (`timescale/timescaledb-ha:pg17`) przez testcontainers; kontenery zatrzymywane przez testy.
- **Zastrzeżenie:** wcześniejsze audyty E9 (`E9-audyt.md`, `E9-audyt-2.md`) i recenzję kont
  traktowałem jako twierdzenia do sprawdzenia, nie jako dowód.

## 1. Werdykt: DO POPRAWY (G9p zostaje zaliczona)

**G9p zostaje zaliczona.** Kryteria z `testy.md` 3a mają testy, które przechodzą lokalnie
i w CI na `main` (przebieg `ci.yml` 47506783211 na `2902b1a`: „8 bramka G9p” zielona na Ubuntu
i macOS, `ci-ok` zielone; `deploy-staging` 47506783180 zielone). Dowód `G9p.passed.json`
przechodzi `verify_mixed` i `verify_ci` (`[]`, uruchomione przeze mnie), przebieg
`fusion-report` 47427204566 jest z tego samego commita co część CI (`3c24c35`), a jego log
zawiera raport z liczbami zgodnymi z `G9p.md`. Matematyka zgadza się z moimi niezależnymi
wzorcami (do 1,4e-10), a na staging oceny powstają co godzinę dla 20 par, z informacją
o braku porady w 100% odpowiedzi.

Nie jest to „GOTOWE”, bo:

1. **Kryterium „brak dowodu agenta → ocena z adnotacją” nie obejmuje agenta wyłączonego przy
   starcie workera** (np. `ml_forecaster` bez zainstalowanego artefaktu albo agent skalibrowany
   bez parametrów): worker przekazuje ocenie tylko aktywnych agentów, więc taki agent nie trafia
   do `missing_agents` ani do adnotacji „Ocena bez agenta …”. Do tego test z dwoma brakującymi
   agentami nie istnieje (moja mutacja „adnotacja tylko o pierwszym brakującym” przeżyła testy
   szybkie, bazy, `tests/api`, `tests/agents` i raportu).
2. **Mój zestaw mutacji znów ma przeżywające nierównoważne** (szczegóły w sekcji 4), m.in.
   „kwantyle oceny na żywo bez korekty conformal” (krok z zakresu pkt 3 / P6 bez testu na ścieżce
   na żywo). To czwarta powtórka lekcji „zestaw budującego nie jest dowodem pokrycia”.
3. **Czytnik ocen API ma zapytanie bez dolnej granicy czasu**, które czyta i łączy z dowodami
   całą historię `assessments`: zmierzyłem 0,16 s po miesiącu, 0,97 s po pół roku i 1,91 s po
   roku pracy (20 par, 7 dowodów na ocenę). Ta sama klasa błędu co naprawiona w #183 dla świec;
   przy limicie 5 s przegląd rynku po ok. 2–2,5 roku (na wolniejszym serwerze wcześniej) po cichu
   straci oceny.
4. **Diagnoza w #183 i dokumentacji jest częściowo nieprawdziwa:** „czytnik ocen nie miał
   `statement_timeout` (wcześniej bez limitu)” — konto `goatcash_api` ma `statement_timeout = 5s`
   na poziomie roli od E6 (`ensure-api-role.sh:47`, sprawdzane testem
   `test_api_role_script.py:167`). Przyczyną 60 s był brak limitu czasu **całego** wywołania
   przeglądu (61 zapytań po kolei, każde do 5 s), który dalej nie istnieje.

Żadna z usterek nie zmienia liczb raportu G9p ani przypiętych parametrów, nie dotyczy
zaglądania w przyszłość (każdą warstwę walk-forward moje mutacje wykrywają) i nie łamie dziś
działania na staging, więc nie jest to „NIE ZALICZONE”.

## 2. Ustalenia

| ID  | Ważność | Co | Dowód | Proponowana poprawka i test, który bez niej padnie |
| --- | ------- | -- | ----- | ------------------------------------------------- |
| P1  | poważna | Adnotacja o brakującym agencie nie obejmuje agentów wyłączonych w workerze; brak testu dla ≥ 2 brakujących agentów | `agents/__main__.py:117` przekazuje `[a.name for a in agent_set.agents]` (bez `agent_set.disabled`); `agents/_impl/registry.py:199–227` wyłącza `ml_forecaster` bez artefaktu i agentów skalibrowanych bez parametrów; `fusion/_impl/assessment.py:263` liczy `missing` tylko z `expected_agents`. Mutacja A05 („adnotacja tylko o pierwszym brakującym”, `assessment.py:264`) przeżyła testy szybkie (250), bazy (16), `tests/api` (257), `tests/agents` (91) i raportu; mutacja B02 (worker z pustą listą oczekiwanych agentów, `agents/__main__.py:117`) przeżyła `tests/agents` i testy bazy, czyli okablowania listy agentów w workerze nic nie sprawdza. Kryterium G9p: „brak dowodu agenta → ocena z adnotacją”; makieta E12a: „Ocena bez agenta Historycznego (brak dowodu)” | `expected_agents` = agenci z rejestru (bez punktów odniesienia albo z nimi, decyzja jawna), także wyłączeni; test workera z `AgentSet` z wyłączonym `ml_forecaster` → `missing_agents == ['ml_forecaster']` i komunikat `brak_agenta`; test oceny z dwoma brakującymi agentami (dwie adnotacje, API pokazuje ocenę) |
| D1  | drobna  | Kwantyle oceny na żywo bez testu korekty conformal (zakres pkt 3, P6) | Mutacja A06 (`assessment.py:201`, `return base` zamiast `apply_offsets`) przeżyła testy szybkie, bazy, `tests/api`, `tests/agents` i raportu. Kod dziś poprawny: sprawdziłem na staging ETH 11:00 UTC: q05 oceny −0,0670249 = q05 agenta Ryzyko −0,0656954 − 0,0013295 (offset q05–q95 z `params.json`), q25 = −0,0234734 + 0,0004589 | Test `build_assessment` z niezerowymi offsetami i ręcznie policzonymi kwantylami (mediana ważona + offsety + sortowanie) |
| D2  | drobna  | Zapytanie czytnika ocen bez dolnej granicy czasu, czas rośnie liniowo z historią | `fusion/_impl/store.py:269–284` (`_SELECT`: `DISTINCT ON` po całej tabeli, podzapytanie `ARRAY(... JOIN evidence)` liczone dla każdego wiersza). Mój pomiar (skrypt poza repo, Timescale pg17, `EXPLAIN ANALYZE`): 14 400 ocen 159 ms, 87 600 ocen 972 ms, 175 200 ocen (rok) 1 911 ms i 4,9 mln trafień bufora; plan: `Parallel Seq Scan on assessments` + sort 175 200 wierszy. Odczyt jednej oceny 30 ms | Dolna granica równa regule wieku (`AND a.as_of >= now() - interval '3 hours'`, korzysta z istniejącego indeksu `assessments_asset_as_of`) albo `LATERAL ... ORDER BY as_of DESC LIMIT 1` na aktywo; test planu jak `test_api_overview_plan_db.py` (liczba czytanych wierszy ocen niezależna od długości historii) |
| D3  | drobna  | Błędna diagnoza „czytnik ocen bez `statement_timeout`” w #183; przegląd rynku dalej bez limitu czasu całego wywołania | `infra/compose/staging/ensure-api-role.sh:47` (`ALTER ROLE goatcash_api SET statement_timeout = '5s'`, od #137, E6), `test_api_role_script.py:167` (`SHOW statement_timeout` = `5s`). Twierdzenie w `G9p.md:317` („wcześniej bez limitu”), `stan-pracy.md:119`, `lekcje.md:481`, opis #183, docstring `store.py:330–333` i testu `test_agent_assessment_db.py:549`. `PostgresReader.overview()` (`marketdata/_impl/read.py`) wykonuje 1 + 3 × 20 zapytań po kolei, każde do 5 s, bez wspólnego terminu (lekcja E11: „limit obejmuje każdy etap wywołania”) | Sprostowanie w `G9p.md`, `stan-pracy.md`, `lekcje.md` (przyczyną 60 s był łączny czas zapytań przeglądu); termin całego `overview()` (np. jak w backteście: pozostały czas jako `statement_timeout`) i test z wolnym źródłem, że przegląd kończy się ≤ limitu |
| D4  | drobna  | Czytnik ocen bez `connect_timeout` (jedyny czytnik API) | `store.py:344–350` vs `marketdata/_impl/read.py:308–313`, `agents/_impl/reader.py:76`, `backtest/_impl/data.py:239`; uwaga z recenzji kont E9 („poza zakresem”) nie została ani poprawiona, ani zapisana jako decyzja | `connect_timeout=5`; test opcji połączenia (jak `test_bt_data.py:94`) |
| D5  | drobna  | Kontrola języka: znak łączący, który w NFC skleja się z ostatnią literą w literę spoza alfabetu, ukrywa słowo; litera w kółku też | `problems("Kup\u0301 teraz") == []` i `problems("Ⓚup") == []` (mój skrypt na kodzie `HEAD`). Przyczyna: litery obce liczone na tekście przed NFC (`language.py:203`), a po NFC wyraz to „ku” + „ṕ”. Moduł (`language.py:18–21`) i `metody.md` twierdzą, że NFD/znaki łączące są zgłaszane. Pierwsza linia obrony (`Templates.conforms`, ścisły format pól) to blokuje dla tekstu z bazy, dlatego drobna | Litery obce liczyć na tekście po NFC (lepiej NFKC) i zgłaszać symbole kategorii `So` z mapowaniem NFKC na literę; przypadki „Kup\u0301 teraz” i „Ⓚup BTC” w `test_language_control_detects_decisions_and_imperatives` |
| D6  | drobna  | Przeżywające nierównoważne mutacje poza P1 i D1 (dane testów, w których mutacja nie zmienia wyniku) | W17: etykieta wzrostu przy zwrocie 0 (`walkforward.py:130`; wiersz liczy `y` sam zamiast `outcome_up` z Ledgera, w danych testów brak zwrotu 0). W18: `best_p` z `baseline_freq`, gdy najlepszy agent foldu nie ma prognozy (`walkforward.py:453`; w danych testów najlepszy agent ma prognozę w każdym wierszu). B01: walk-forward ocenia ryzyko z DQ „nieznany” zamiast „ok” (`walkforward.py:82`) — zmienia rozkład poziomów w raporcie, a test tabeli poziomów liczy wzorzec z tych samych ocen. B05: `baseline_50` kandydatem P1/P3 (`walkforward.py:428`; w fuzji bez skutku, bo logit 0,5 = 0, ale mógłby zostać „najlepszym agentem”). L11: bez końcówki „-aj” (przykłady testu z „-aj” są na liście form, np. „Zaczekaj”). S04: przy dwóch wersjach fuzji z tą samą chwilą odczyt bierze starszą (`store.py:283`; ponowne przypięcie w trakcie godziny). G04: CHECK kwantyli tylko na q05 i q95 (`v0007_oceny.py`; test ma tylko przypadek `{}`). Wyniki po szerszych zestawach: sekcja 4 | Każda z testem, który bez poprawki pada: wiersz ze zwrotem 0 (i `Row.y` z `outcome_up`); wiersze bez prognozy najlepszego agenta (`best_p is None`, wiersz poza decyzją); test raportu z oczekiwanym brakiem powodów DQ w walk-forward; `candidates_of` bez obu punktów odniesienia z danymi, w których `baseline_50` bije `baseline_freq`; „Uciekaj”/„Sprawdzaj” w przykładach; dwie oceny z tą samą chwilą i różną wersją fuzji; kwantyle bez `q25` w teście migracji |
| D7  | drobna  | Dokumentacja: nadinterpretacja i sprzeczność | `metody.md:515`: „średnie \|r24\| 2,53%, 3,50% i 3,52%, czyli wyższy poziom idzie w parze z większymi zmianami ceny” — między `podwyższone` a `wysokie` różnica 0,02 pkt proc. (w przebiegu dowodu 3,51% i 3,52%); `stan-pracy.md:148` („#150 … od 08.12.2026”) vs `stan-pracy.md:440` („#150 nie przed 6.12.2026”), choć drugi audyt (D7) miał to ujednolicić | „`niskie` wyraźnie niżej, `podwyższone` i `wysokie` praktycznie równe”; jedna data dla #150 |

### Obserwacje (bez ustalenia, do wiedzy właściciela i E12b)

- **O1. Niezgoda na żywo częstsza niż w walk-forward.** O 11:00 UTC 05.12 `niezgoda_wysoka`
  w 8 z 20 ocen (40%) wobec 8,8% w walk-forward; o 12:00 rozkład poziomów 13/5/2. `ml_forecaster`
  dawał `p_up` = 0,6 w 8 z 20 par (w walk-forward koszyk 0,6–0,7 to 1,1% prognoz), Historyczny
  do 0,83. Próg JS (0,0144 bitu) pochodzi z rozgrzewki 2024 i z prognoz ML z walidacji foldów
  (model rozwojowy), a na żywo działa model produkcyjny. To zgodne z P5/P6, ale udział powodów
  na żywo nie jest nigdzie monitorowany ani opisany; jedna–dwie obserwacje to za mało na wniosek.
- **O2. Jakość ML na żywo (otwarte z E8).** Ledger rozlicza `ml_forecaster` (700 prognoz,
  0 nierozliczalnych), ale `live_all_hours`: ECE 0,36, pokrycie q05–q95 58%, q25–q75 20%;
  przykład BTC 11:00 UTC: mediana 24 h +5,65%, q05 −3,4%. Próba jest mała i silnie skorelowana
  (ok. 35 godzin jednego okresu rynku, kolejne godziny tych samych par), więc nie wyciągam wniosku o modelu; dla E9 nie ma to wpływu na kwantyle
  oceny (decyduje Ryzyko), ma na niezgodę (O1).
- **O3. „Zwrot” w podpowiedzi `scenariusze` i `var_wysoki` to zwrot logarytmiczny**, pokazany
  jako procent (−10,3% log ≈ −9,8% prosty, +10,5% log ≈ +11,1% prosty). Do rozstrzygnięcia
  w E12b przy stożku scenariuszy (opis albo przeliczenie), nie błąd E9.

## 3. Ocena punktów 1–26

| Pkt | Ocena | Dowód |
| --- | ----- | ----- |
| 1 | usterka (P1, D1) | Zakres 1–6 jest w kodzie: wejście bez wag zerowych i bez punktów odniesienia (`walkforward.py:427–428`, `assessment.py:232–247`); regresja logistyczna bez wyrazu wolnego, w ∈ [0; 10] + kalibracja izotoniczna z obcięciem [0,01; 0,99] (`core.py:61–125`); reguła awaryjna „ściśle gorsza” (`walkforward.py:484–493`, test `test_fallback_triggers_only_when_fusion_worse`, moja W13 wykryta); niezgoda i kwantyle (`core.py:142–189`); ryzyko z YAML (`risk.yaml`, wersja 1); szablony z kontrolą języka; zapis + `assessment.updated` v2 + `/assessment` + przegląd. P3 ujednolicone z P1: `best_agent` wśród wybranych z progiem 0,001, bez wybranych `baseline_freq` (`walkforward.py:167–180`; testy `test_rule_p1_*`, `test_rule_p3_best_agent`; moje W03, W10, W14 wykryte). UTC w raporcie (`report.py:54`; moja X02). Decyzje 04.12: wiek ≤ 2 h (`http_api/assessment.py:41–48`; moje P03, P04, P06), przypięcie `f-a5ec2c6470f1e695` zostaje (na staging ta wersja), nazwy agentów w E12b (karta E12, `roadmapa.md:1358`). Usterki: adnotacja nie obejmuje agentów wyłączonych (P1); korekta conformal na żywo bez testu (D1). |
| 2 | OK (z uwagą) | Decyzje asystenta z okresu „nie pytaj tylko rób” i trybu autonomii są zapisane w `G9p.md` (sekcje „Audyt E9”, „Drugi audyt E9”) i w karcie E9, a błędnie przypisana decyzja (D8 drugiego audytu) jest sprostowana (`G9p.md:59–62`). Rozszerzenie względem dosłownego P8 (worker ma też SELECT na całym `assessments` i na `instruments`) jest opisane w recenzji kont (U4) i w `G9p.md`, ale nie jest nazwane „decyzją asystenta”. #183 (zmiana zapytań, brak ponowienia po `QueryCanceled`) to poprawki techniczne bez zmiany zakresu; ich uzasadnienie zawiera błędną diagnozę (D3). Nie znalazłem niezapisanego odstępstwa od zakresu, progów, kontraktów ani uprawnień. |
| 3 | OK | `git grep` w `services/platform/src`: `fusion_weights` tylko w migracji 0001; brak `readiness`, `/radar`, Hedge, Shapley, stanu `weto`; brak plików wzorcowych; warunek Briera nieblokujący (`decide` wybiera metodę, raport opisuje). |
| 4 | OK (z P1) | Każde kryterium ma check w `gates/G9p.yaml` i testy, które padają po osłabieniu (moje mutacje: matematyka C01–C08, właściwości C01/C02/C08, tabela ryzyka R01–R05, świeżość A01/A02, szablony L04–L07/L13, raport X02). Interpretacja P2 („ta sama strona” na rdzeniu przed kalibracją) zapisana w karcie E9 i w docstringu testu; uczciwa, bo kalibracja izotoniczna jest niemalejąca, a `test_final_in_bounds_and_monotone` pilnuje wyniku końcowego. Luka: kryterium adnotacji dla agenta wyłączonego (P1). |
| 5 | OK | Każda warstwa osobno i każda moja mutacja warstwy wykryta: wejście P1 tylko z wyników znanych w T (W04: przeciek jednego dnia), wagi na części uczącej (W09), kalibracja na fragmencie kalibracji (W02), korekta conformal na fragmencie (W08), klimatologia i wagi kwantyli z części uczącej (W07, W16), progi tylko z rozgrzewki (W05, W06), dopasowanie co 91 dni (W11), wiersze tylko z 00:00 UTC (W12), ML tylko z walidacji foldów i zbioru zamkniętego modelu rozwojowego (X01), w workerze ocena tylko z dowodów chwili (A01 + testy bazy). Przerwa 24 h (W01) jest **równoważna** dla wierszy dziennych z horyzontem 24 h (`r.day + 24 h ≤ cal_start` ⇔ `r.day < cal_start`); test `expected_parts` zapisuje ją jako `<`, co jest poprawne, ale „purging 24 h” w dokumentacji to w praktyce rozłączność dni. Prognozy E7 z parametrami foldów: w E9 sprawdzana tylko etykieta `source == "walk_forward"` (`test_e7_input_from_walk_forward_only`); samo dopasowanie per fold pilnują testy G7p (`agents-walkforward-test`). |
| 6 | OK | Moje wzorce innym kodem (skrypt poza repo, kod z `HEAD` w osobnym katalogu): wagi `fit_pool` vs własna metoda Newtona na wszystkich zbiorach aktywnych (w ≥ 0, bez wyrazu wolnego), 20 losowań: max różnica 1,36e-10; kalibracja vs własny PAV z remisami: 0,0; dolna mediana ważona vs definicja (2000 losowań, remisy, wagi 98,1/98,3): zgodna; korekta conformal vs pętla ⌈(n+1)(1−α)⌉: 0,0 (i błąd przy za małej próbie); `decide` vs Brier na wspólnych wierszach z brakami: 0,0. Na żywo (ETH 11:00 UTC): rozrzut 0,0816840658448191 i JS 0,019938471839384908 = `statistics.pstdev` i moja JS co do ostatniej cyfry; kwantyle oceny = kwantyle agenta Ryzyko + offsety z `params.json`. `iso_y` = 0,4672897196 = 2000/4280 (częstość wzrostów fragmentu kalibracji). |
| 7 | OK | `test_fusion_properties.py`: losowe zbiory agentów (1–5) i wagi w [0; 10] (`assume`: obecna waga ≥ 1e-3), więc nie zawsze jeden agent ani waga 0; agent z wagą 0 i spoza wag; walk-forward z niewybranym agentem (`test_unselected_agent_has_no_effect_on_walk_forward`); wynik końcowy w [0,01; 0,99] i niemalejący. Mutacje C01, C02, C08 wykryte. |
| 8 | OK | Na staging metoda `best_agent`, `source_agent` `baseline_freq` w 20/20 ocenach (11:00 i 12:00 UTC); raport i `G9p.md` mówią to wprost (reguła awaryjna, podpowiedź `metoda_czestosc`). ML, Trend i Historyczny nie wchodzą do kierunku ani do najlepszego agenta; do kwantyli ML wchodzi zgodnie z P6, ale przy wagach 98,1 < 98,3 dolna mediana ważona dwóch agentów zawsze daje kwantyl Ryzyka (sprawdzone na BTC i ETH); do niezgody wchodzą wszyscy bez punktów odniesienia zgodnie z P6 (A03 wykryta). Obserwacja O1. |
| 9 | OK | Tabela ręczna (24 przypadki) i 320 kombinacji wobec reguł zapisanych w teście; granice („równe progowi = nie powyżej”, R03 wykryta); poziomy (R02, R04, R05), DQ = najgorszy status (R06, test bazy), panika = `crisis` agenta Reżim (`assessment.py:238–239`), progi z rozgrzewki (W05). Raport podaje częstość i średnie oraz najniższe r24 per poziom (log 47427204566, sekcja 6), wersja reguł w ocenie (`rules_version` 1 w API). Interpretacja tych liczb w `metody.md`: D7. |
| 10 | usterka (D5) | Test słownikowy obejmuje 16 szablonów i ich wypełnienie przykładowymi wartościami; pola mają ścisły format (liczby, symbol, nazwy agentów), więc warianty po podstawieniu są ograniczone. Moje mutacje szablonów „…, więc kup teraz.”, „; zamknij pozycję.”, „Wejdź” w środku zdania, „SPRZEDAJ:”, „Rozważcie” wykryte (L04–L07, L13). Ręcznie na kodzie `HEAD` wykryte m.in.: „KUP TERAZ.”, „kupuj”, „WEJDZ”, „Ｋup”, U+200B/U+200D/U+2060/U+00AD w słowie, cyrylica, „𝐊up”, „Sprzedaj” z U+0307. Przechodzi: „Kup” + U+0301 i „Ⓚup” (D5) oraz formy spoza list opisane w module („Zbądź”, „Odpuść”, „Rzuć”, „Zarób”, „Bierz”, „Stop”, „Hodl”, „K up”); moja L14 („zbądź część aktywów”) przeżyła zgodnie z zapisanym ograniczeniem P7. |
| 11 | OK | `disclaimer` w 20/20 odpowiedziach `/assessment` i w przeglądzie na staging, tekst = baner E12a (`test_disclaimer_equals_gui_banner`); moje P01, P02 wykryte. Przy braku oceny (404) i błędzie (503) odpowiedź to problem RFC 9457 bez oceny (wymóg dotyczy odpowiedzi z oceną); przegląd ma `disclaimer` zawsze, także bez ocen. `assessment.updated` v2 nie ma `disclaimer` — zgodnie z P9 (nie jest kolumną, API dokłada je z jednego źródła). Wygasła ocena nie jest pokazywana jako aktualna (P03, P04, P06 wykryte). Adnotacja „Ocena bez agenta …” z nazwą techniczną (decyzja właściciela: mapowanie w E12b). |
| 12 | OK | `test_migration_0007.py` (G2, w CI): w górę na pustej tabeli, ograniczenia, `p_up` NULL przyjmowane, w dół z danymi odmawia (decyzja właściciela), w dół i w górę na pustej; lokalnie 1 passed. Moje G01–G04 w sekcji 4. Dla `assessments` „w dół z danymi” to jawna odmowa (decyzja z 03.12.2026), nie przeniesienie danych. |
| 13 | OK | v1 i v2 w `packages/contracts/events/`; `test_payload_conforms_to_contract` (Hypothesis, ładunek workera vs schemat v2); test bazy „odczyt API = zdarzenie”. |
| 14 | OK | `openapi.json`: `/v1/assets/{asset_id}/assessment` z 200/404/422/503, `Assessment.required` z `disclaimer`, `MarketOverview.required` = `items`, `disclaimer`; `api.ts` ma `disclaimer` i `missing_agents`; zgodność pilnuje `export_openapi.py --check` (Makefile:250, w CI). Schemathesis z czytnikiem ocen (`test_api_schemathesis.py:39`); testu 501 dla oceny już nie ma, F-09 zaktualizowane. |
| 15 | OK | `cache.py:139–144` podbija `ver:overview` po każdym zdarzeniu z obu strumieni; test `test_assessment_updated_invalidates_overview_only`; moja P07 w sekcji 4. |
| 16 | OK | `/v1/agents/ml_forecaster/metrics` na staging: `walk_forward` N 21 320, Brier 0,25142, ECE 0,03274 = `agents/config/ml_walkforward.json` (`source` „ml-report 47205605249”, `data_hash` `a7f02669…`); różnica względem G8p opisana (P10) w raporcie (sekcja 9) i `G9p.md`. API nie pokazuje ID przebiegu ani hasha (jak blok E7); są w pliku. |
| 17 | OK | `fusion/config/params.json`: `data_hash`, `run` „ml-report 47205605249”, `version` = skrót treści (`FusionParams.loads` odrzuca niezgodność; `test_params_roundtrip_and_version_tamper`); na staging wszystkie oceny mają `fusion_version` `f-a5ec2c6470f1e695`; worker czyta przypięty plik (`load_params`). |
| 17a | usterka (D2, D3, D4) | Przegląd dwukrokowy poprawny: `test_api_overview_plan_db.py` (plan ≤ 2 fragmenty, wartości dla pary z nieaktualnymi świecami) przechodzi lokalnie; moje O01–O03 w sekcji 4; pomiar po #183 zapisany. Ale: `statement_timeout` czytnika ocen niczego nie zmienił na staging (rola miała 5 s), przegląd nie ma terminu całego wywołania (D3), czytnik ocen nie ma `connect_timeout` (D4) i czyta całą historię ocen (D2). |
| 18 | OK (z D4 poza uprawnieniami) | `ensure-writer-role.sh:66`: INSERT na 19 kolumnach, bez UPDATE/DELETE; `dq_status`, `instruments` tylko SELECT; `ensure-api-role.sh:53–54`: SELECT na `assessments`. Testy na Timescale pg17 lokalnie: writer (bez ingest) 58 passed, api 54 passed, z przypadkami negatywnymi (`UPDATE/DELETE assessments` → `InsufficientPrivilege`). U1–U3 z recenzji poprawione z testami (sprawdzone w kodzie i testach), U4 zapisane, U5 decyzja właściciela; uwaga recenzenta o `connect_timeout` niepoprawiona (D4). Moje K01–K04 w sekcji 4. „Jak obejść?”: przejęty worker nadal może dopisać ocenę z chwilą do 5 min w przyszłość albo poprawną strukturalnie ocenę z fałszywymi liczbami zgodnymi z regułami (np. `p_up` i poziom) — opisane w recenzji jako ryzyko szczątkowe, ograniczone do treści zgodnej z szablonami. |
| 19 | OK | Job `fusion-report`: `permissions: {}`, bez `environment`, sekretów i tokenu, `persist-credentials: false`, akcje przypięte do SHA, uv przypięty; parquet z artefaktu jest tylko czytany przez polars (nie wykonywany). Job `dane` bez zmian w E9 (`git diff 7de9c68 HEAD -- .github/workflows/ml-report.yml`). Test `test_fusion_report_job_has_no_secrets_token_or_permissions`; moje X03, X04 w sekcji 4. |
| 20 | OK | Zgody w repo: przebiegi `ml-report` („tak na ml-report” 03.12 i 04.12; czwarty: „daje zgody jeżeli nie kosztuje”, `G9p.md:7–8`, już w trybie autonomii z 04.12), recenzent kont (P8), audyty (P11, prośba właściciela), decyzje po raportach. Zmiany na serwerze (migracja 0007, konta) szły przez `deploy-staging` po scaleniu, zgodnie z trybem; `terraform apply` Grafany wykonał właściciel (plan Free, #192). Nie znalazłem działania wymagającego osobnej zgody zrobionego tylko na podstawie ogólnego „daje zgody na wszystko”. |
| 21 | OK | Moje uruchomienie `gate_guard.verify_mixed` i `verify_ci` (pobieranie przez `gh api`): `[]` i `[]`. `fusion-report` 47427204566 (`workflow_dispatch`, `main`, sukces, job 21:18–22:19 UTC) na `3c24c35` = commit części CI. Po dowodzie #184, #185, #192 zmieniły dokumentację i pulpit; E11 zmieniło `http_api/app.py` i `schemas.py`, ale bramka G9p na `2902b1a` jest zielona. `gate_guard.main --labels E11`, `E12b`, `E9` (`--ref origin/main`) → kod 0, każda zależność „zaliczona (dowód sprawdzony)”. |
| 22 | OK | `ci.yml` 47506783211 na `2902b1a`: wszystkie joby zielone poza G12p (oczekiwane, E12b nie zrobiony); G9p na Ubuntu i macOS-15 zielona; `ci-ok` zielone; `deploy-staging` 47506783180 zielone. |
| 23 | usterka | Wróciły: „zestaw mutacji budującego jako dowód pokrycia” (A05, A06, W17, W18 przeżyły mimo „14 z 14” i „5 z 5” w `G9p.md`); „dane testu, w których mutacja nie zmienia wyniku” (W17: brak zwrotu 0, W18: brak wierszy bez najlepszego agenta, A05: nigdy dwóch brakujących agentów); lekcja z #183 o zapytaniach bez granic czasu nie zastosowana do czytnika ocen (D2); diagnoza bez sprawdzenia konfiguracji roli (D3). Nie wróciły: chwile poza UTC, `cmd \| grep -q` z `pipefail`, narzędzia tylko GNU, `docker compose run` bez `</dev/null` (E9 nie dodał takich skryptów), ✅ bez dowodu. |
| 24 | patrz sekcja 4 | |
| 25 | OK (z obserwacjami) | Staging 05.12.2026: przegląd o 11:52 UTC: 20 par z oceną `as_of` 11:00Z; o 12:05:56 UTC 20 par z 12:00Z, czyli co godzinę i `as_of` = ostatnia pełna godzina (opóźnienie ok. 6 min); `disclaimer` w przeglądzie i w 20/20 `/assessment`; dowody oceny BTC = 7 dowodów z tej samej chwili (`/evidence`); `missing_agents` puste (adnotacji nie da się dziś zaobserwować). Poziomy o 11:00: 6 niskie, 8 podwyższone, 6 wysokie (powody: `niezgoda_wysoka` 8, `var_wysoki` 6, `panika` 3); o 12:00: 13/5/2. Ledger ML: `live_all_hours.n` 700, `live.n` 40, 0 nierozliczalnych (320 w zapisie z 04.12 ok. 17:28 UTC, więc +380 ≈ 20 par × 19 h bez luk); dowody ML z 11:00 UTC dla 20/20 par, artefakt `abd4ae06f92a38d3`. Dokumentacja nie twierdzi więcej niż dowód, poza D3. Obserwacje O1–O3. |
| 26 | usterka (D3, D7) | Statusy ✅ w tabeli „Kolejność prac” i karcie E9, `testy.md` 3a („Zaliczona”), README/README.pl, `metody.md` §6, `fundamenty.md` 0.3, `wymagania.yaml` (F-15, F-16, F-37 z `work_gate: G9p`; F-09 zaktualizowane), `api.md` 5a, `praca/README.md`, `lekcje.md` E9 — spójne. Zgłoszenia #139, #140 i PR-y Dependabota #145, #146, #148, #149, #150 otwarte zgodnie z zapisem (API). Sprzeczne daty #150 i nieprawdziwa diagnoza w trzech plikach (D3, D7). `start-nowej-rozmowy.md`, „Ograniczenia”: aktualne dla E9 (Docker przez `dockerd`, `api.goatcash.app` osiągalne, logi jobów tak, artefakty nie); drobiazg poza E9: punkt „po scaleniu innego PR właściciel robi `gh pr update-branch`” nie uwzględnia samodzielnego scalania od 04.12.2026. |

## 4. Mutacje (własny zestaw audytora)

Zestaw własny, niezależny od zestawów budującego i poprzednich audytorów (część mutacji
pokrywa się z nimi tematycznie, wtedy dla porównania). Każda mutacja: jedna zmiana tekstu
w kopii roboczej, uruchomione tylko testy, które mogą ją złapać (najpierw zawężony zestaw,
przy przeżyciu szerszy), przywrócenie pliku sprawdzone SHA-256. Kod 5 pytest („brak testów”)
liczony osobno — nie wystąpił. Zestawy: FAST = `tests/fusion` + `tests/api/test_api_assessment.py`
(bez 3 wolnych testów CLI); REPORT = `test_fusion_report.py` (z CLI od świec); DB =
`-m db tests/agents/test_agent_assessment_db.py`; PLAN = `-m db test_api_overview_plan_db.py`;
APIDB = `-m db test_api_db.py`; MARKET = `test_api_market.py` + `test_api_assessment.py` +
`test_api_cache.py`; CACHE = `test_api_cache.py`; MIG = `-m migration test_migration_0007.py`;
ROLEW/ROLEA = testy skryptów kont (Timescale); WF = `scripts/tests/test_workflows.py`;
ALLAPI = `tests/api` + `tests/test_http_api.py`; AGENTS = `tests/agents` (bez bazy).
Harness i wyniki: poza repo (`/tmp/claude-0/s/363654803867/scratchpad/mut/`).

| ID | Plik | Mutacja | Wynik (zestaw: test, który złapał) |
| --- | --- | --- | --- |
| W01 | `walkforward.py` | część ucząca bez przerwy 24 h przed kalibracją | równoważna (wiersze dzienne, horyzont 24 h) |
| W02 | `walkforward.py` | kalibracja izotoniczna na wszystkich wierszach znanych w T (także uczących) | wykryta (FAST: `test_layer3_calibration_and_conformal_on_calibration_fragment_only`) |
| W03 | `walkforward.py` | P1 bez progu 0,001 (każda dodatnia przewaga) | wykryta (FAST: `test_rule_p1_margin_and_minimum[0.0009-30-False]`) |
| W04 | `walkforward.py` | known(): wynik dnia T-24h..T traktowany jako znany (przeciek 1 dnia) | wykryta (FAST: `test_layer1_boundary_row_known_exactly_at_t`) |
| W05 | `walkforward.py` | progi VaR i niezgody z całych danych, nie z rozgrzewki | wykryta (FAST: `test_layer5_thresholds_from_warmup_only`) |
| W06 | `walkforward.py` | próg VaR = 95. percentyl zamiast 90. | wykryta (FAST: `test_thresholds_are_90th_percentile_by_hand`) |
| W07 | `walkforward.py` | klimatologia także z fragmentu kalibracji | wykryta (FAST: `test_layer4_climatology_and_quantile_weights_from_training_part`) |
| W08 | `walkforward.py` | korekta conformal na części uczącej zamiast na fragmencie kalibracji | wykryta (FAST: `test_layer3_calibration_and_conformal_on_calibration_fragment_only`) |
| W09 | `walkforward.py` | wagi rdzenia uczone także na fragmencie kalibracji | wykryta (FAST: `test_layer2_weights_fitted_on_training_part_only`) |
| W10 | `walkforward.py` | P3: najgorszy zamiast najlepszego wśród wybranych | wykryta (FAST: `test_layer1_selection_ignores_future_oracle`) |
| W11 | `walkforward.py` | bez ponownego dopasowania co 91 dni (jeden fold) | wykryta (FAST: `test_expanding_window_every_fold_learns_from_first_day`) |
| W12 | `walkforward.py` | wiersze także z prognoz spoza 00:00 UTC | wykryta (FAST: `test_build_rows_rules`) |
| W13 | `walkforward.py` | reguła awaryjna także przy równym Brierze | wykryta (FAST: `test_fallback_triggers_only_when_fusion_worse`) |
| W14 | `walkforward.py` | P1 bez minimum 30 wierszy | wykryta (FAST: `test_rule_p1_margin_and_minimum[0.0011-29-False]`) |
| W15 | `walkforward.py` | waga kwantyli dodatnia także dla agenta nie lepszego od klimatologii | wykryta (FAST: `test_quantile_weight_zero_when_not_better_than_climatology`) |
| W16 | `walkforward.py` | wagi kwantyli także z fragmentu kalibracji | wykryta (FAST: `test_layer4_climatology_and_quantile_weights_from_training_part`) |
| W17 | `walkforward.py` | etykieta wzrostu przy zwrocie 0 | **przeżyła** (FAST, REPORT, DB, ALLAPI) |
| W18 | `walkforward.py` | best_p z baseline_freq, gdy najlepszy agent nie ma prognozy (zamiast None) | **przeżyła** (FAST, REPORT, DB, ALLAPI) |
| C01 | `core.py` | wagi ujemne dopuszczone w optymalizacji (potem obcięte) | wykryta (FAST: `test_fit_respects_non_negativity_kkt`) |
| C02 | `core.py` | wyraz wolny 0,01 w rdzeniu | wykryta (FAST: `test_pool_matches_exact_fraction[ps0-weights0]`) |
| C03 | `core.py` | górna zamiast dolnej mediany ważonej | wykryta (FAST: `test_weighted_median_hand_values`) |
| C04 | `core.py` | kwantyle po korekcie bez sortowania | wykryta (FAST: `test_median_quantiles_and_offsets_hand`) |
| C05 | `core.py` | rozrzut: odchylenie z próby zamiast populacyjnego | wykryta (FAST: `test_live_disagreement_ignores_baselines_and_matches_walk_forward`) |
| C06 | `core.py` | JS w natach zamiast bitów | wykryta (FAST: `test_live_disagreement_ignores_baselines_and_matches_walk_forward`) |
| C07 | `core.py` | inne obcięcie logitu | wykryta (FAST: `test_logit_clipped_at_edges`) |
| C08 | `core.py` | wynik bez obcięcia do [0,01; 0,99] | wykryta (FAST: `test_calibration_matches_sklearn_isotonic_and_clip`) |
| A01 | `assessment.py` | ocena przyjmuje dowody starsze niż chwila oceny | wykryta (FAST: `test_stale_regime_evidence_is_not_used`) |
| A02 | `assessment.py` | reguła awaryjna bez aktualnego dowodu najlepszego: p_up z baseline_freq | wykryta (FAST: `test_best_agent_method_uses_only_fresh_best`) |
| A03 | `assessment.py` | niezgoda z baseline_freq | wykryta (FAST: `test_live_disagreement_ignores_baselines_and_matches_walk_forward`) |
| A04 | `assessment.py` | VaR z q25 zamiast q05 | wykryta (FAST: `test_live_var_is_minus_q05_of_risk_agent`) |
| A05 | `assessment.py` | adnotacja tylko o pierwszym brakującym agencie | **przeżyła** (FAST, DB, ALLAPI, AGENTS, REPORT) |
| A06 | `assessment.py` | kwantyle oceny na żywo bez korekty conformal | **przeżyła** (FAST, DB, ALLAPI, AGENTS, REPORT) |
| A07 | `assessment.py` | brak adnotacji o brakującym agencie ML | wykryta (FAST: `test_best_agent_method_uses_only_fresh_best`) |
| A08 | `job.py` | status DQ nie trafia do oceny ryzyka (zawsze nieznany) | wykryta (DB: `test_dq_status_from_database_reaches_risk`) |
| R01 | `risk.yaml` | DQ down nie jest powodem krytycznym | wykryta (FAST: `test_dq_status_reaches_risk_and_warning`) |
| R02 | `risk.yaml` | jeden powód krytyczny nie daje wysokie | wykryta (FAST: `test_dq_status_reaches_risk_and_warning`) |
| R03 | `risk.py` | „powyżej progu” włącznie z progiem | wykryta (FAST: `test_table_of_cases[ok-trend_up-0.06-0.03-niskie-codes1]`) |
| R04 | `risk.yaml` | dwa zwykłe powody nie dają wysokie | wykryta (FAST: `test_table_of_cases[ok-range-0.07-0.04-wysokie-codes13]`) |
| R05 | `risk.yaml` | brak reżimu jako powód krytyczny | wykryta (FAST: `test_table_of_cases[ok-None-0.03-0.01-podwyższone-codes8]`) |
| R06 | `read.py` | status DQ pary = najlepszy zamiast najgorszego | wykryta (DB: `test_dq_status_from_database_reaches_risk`) |
| L01 | `language.py` | lista bez przedrostka wejd | wykryta (FAST: `test_language_control_detects_decisions_and_imperatives[Wejdź`) |
| L02 | `language.py` | przedrostki decyzyjne bez porównania bez polskich znaków | wykryta (FAST: `test_language_control_detects_decisions_and_imperatives[Wejsc`) |
| L03 | `language.py` | wykrzyknik dozwolony | wykryta (FAST: `test_language_control_detects_decisions_and_imperatives[Rynek`) |
| L04 | `messages.yaml` | szablon scenariusze: „kup teraz” w środku zdania | wykryta (FAST: odmowa wczytania szablonów przy imporcie (TemplateError)) |
| L05 | `messages.yaml` | szablon metoda_czestosc: „zamknij pozycję” | wykryta (FAST: odmowa wczytania szablonów przy imporcie (TemplateError)) |
| L06 | `messages.yaml` | szablon blisko_rzutu_moneta: „Wejdź” w środku zdania | wykryta (FAST: odmowa wczytania szablonów przy imporcie (TemplateError)) |
| L07 | `messages.yaml` | szablon panika: „SPRZEDAJ” wielkimi literami | wykryta (FAST: odmowa wczytania szablonów przy imporcie (TemplateError)) |
| L08 | `messages.py` | tekst z bazy bez kontroli języka | wykryta (FAST: `test_message_from_database_must_be_rendered_template[brak_agenta-podpowiedź`) |
| L09 | `messages.py` | pole agent bez ścisłego formatu | wykryta (FAST: `test_message_from_database_must_be_rendered_template[brak_agenta-podpowiedź`) |
| L10 | `messages.py` | wypełniony komunikat bez kontroli języka | wykryta (FAST: `test_rendering_rejects_values_with_decision_words`) |
| L11 | `language.py` | bez końcówki -aj | **przeżyła** (FAST, ALLAPI, REPORT) |
| L12 | `language.py` | formy rozkazujące bez porównania bez znaków | wykryta (FAST: `test_language_control_detects_decisions_and_imperatives[Sprawdz`) |
| L13 | `messages.yaml` | „Rozważcie” (forma -cie) w szablonie | wykryta (FAST: odmowa wczytania szablonów przy imporcie (TemplateError)) |
| L14 | `messages.yaml` | „zbądź” (słowo decyzyjne spoza list) w szablonie | zgodna z zapisanym ograniczeniem P7 (forma spoza list) |
| P01 | `assessment.py` | odpowiedź /assessment bez informacji o braku porady | wykryta (FAST: `test_latest_fusion_assessment_with_reasons_and_disclaimer`) |
| P02 | `market.py` | przegląd rynku bez informacji o braku porady | wykryta (MARKET: `test_overview_contains_assessment_summary_and_disclaimer`) |
| P03 | `assessment.py` | bez kontroli wieku oceny | wykryta (FAST: `test_only_current_assessment_is_shown[7201-False]`) |
| P04 | `assessment.py` | wiek oceny do 3 h | wykryta (FAST: `test_only_current_assessment_is_shown[7201-False]`) |
| P05 | `assessment.py` | API bez kontroli adnotacji o brakujących agentach | wykryta (FAST: `test_risk_from_database_must_follow_rules[brak_adnotacji]`) |
| P06 | `assessment.py` | przegląd bez kontroli oceny (wiek, szablony, ryzyko) | wykryta (FAST: `test_assessment_with_foreign_message_is_not_shown`) |
| P07 | `cache.py` | assessment.updated nie unieważnia przeglądu | wykryta (CACHE: `test_assessment_updated_invalidates_overview_only`) |
| S01 | `store.py` | odczyt bez odrzucenia ocen z przyszłości | wykryta (DB: `test_future_assessment_does_not_hide_real_ones`) |
| S02 | `store.py` | odczyt bez filtra horyzontu | wykryta (DB: `test_reader_returns_event_payload`) |
| S03 | `store.py` | czytnik ocen bez statement_timeout | wykryta (DB: `test_assessment_reader_has_statement_timeout_without_retry`) |
| S04 | `store.py` | przy dwóch wersjach fuzji z tą samą chwilą: starsza ocena | **przeżyła** (DB, APIDB, ALLAPI, AGENTS) |
| O01 | `read.py` | okno przeglądu bez dolnej granicy | wykryta (PLAN: `test_overview_reads_only_recent_chunks`) |
| O02 | `read.py` | pierwsza zamiast ostatniej świecy | wykryta (PLAN: `test_overview_values_last_24h_also_for_stale_pair`) |
| O03 | `read.py` | okno 23 h zamiast 24 h (wolumen i zmiana 24 h) | wykryta (PLAN: `test_overview_values_last_24h_also_for_stale_pair`) |
| G01 | `v0007_oceny.py` | bez unikalnego klucza ocen | wykryta (MIG: `test_0007_up_constraints_down_and_refusals`) |
| G02 | `v0007_oceny.py` | migracja w dół bez wymogu pustej tabeli | wykryta (MIG: `test_0007_up_constraints_down_and_refusals`) |
| G03 | `v0007_oceny.py` | p_up dalej NOT NULL | wykryta (MIG: `test_0007_up_constraints_down_and_refusals`) |
| G04 | `v0007_oceny.py` | CHECK kwantyli tylko q05 i q95 | **przeżyła** (MIG, DB, APIDB) |
| K01 | `ensure-writer-role.sh` | worker: INSERT na całej tabeli assessments (bez listy kolumn) | wykryta (ROLEW: `test_grants_are_exactly_the_list[worker]`) |
| K02 | `ensure-writer-role.sh` | worker: DELETE na assessments | wykryta (ROLEW: skrypt przerwany asercją (ERROR w przygotowaniu test_grants_are_exactly_the_list[worker])) |
| K03 | `ensure-writer-role.sh` | worker bez SELECT na dq_status | wykryta (ROLEW: `test_grants_are_exactly_the_list[worker]`) |
| K04 | `ensure-api-role.sh` | api: INSERT na assessments | wykryta (ROLEA: skrypt przerwany asercją (ERROR w przygotowaniu test_account_attributes_and_session)) |
| X01 | `__main__.py` | ML w zbiorze zamkniętym z modelu produkcyjnego (artefakt) zamiast rozwojowego | wykryta (REPORT: `test_ml_input_only_out_of_sample`) |
| X02 | `report.py` | chwile w raporcie bez UTC | wykryta (REPORT: `test_report_times_are_utc`) |
| X03 | `ml-report.yml` | fusion-report z uprawnieniem contents: read | wykryta (WF: `test_fusion_report_job_has_no_secrets_token_or_permissions`) |
| X04 | `ml-report.yml` | fusion-report z sekretem w env | wykryta (WF: `test_fusion_report_job_has_no_secrets_token_or_permissions`) |
| B01 | `walkforward.py` | walk-forward: status DQ historyczny = nieznany (każda ocena z powodem dq_nieznana) | **przeżyła** (FAST, REPORT) |
| B02 | `__main__.py` | worker: pusta lista oczekiwanych agentów (żadnej adnotacji o brakującym agencie) | **przeżyła** (AGENTS, DB) |
| B03 | `assessment.py` | reguła awaryjna z baseline_freq opisana jako „agent baseline_freq” zamiast częstości | wykryta (FAST: `test_reference_fallback_message`) |
| B04 | `core.py` | niezgoda liczona już dla jednego agenta (0 zamiast braku) | wykryta (FAST: `test_disagreement_hand_values`) |
| B05 | `walkforward.py` | baseline_50 kandydatem do fuzji (P1: punkty odniesienia nie są wejściem) | **przeżyła** (FAST, REPORT) |
| B06 | `read.py` | nieznany status DQ instrumentu traktowany jak ok | równoważna (CHECK statusu w `dq_status`, v0001) |

**Podsumowanie: 86 mutacji; 73 wykryte; 3 równoważne albo zgodne z zapisanym ograniczeniem
(W01, B06, L14); 10 nierównoważnych przeżyło (W17, W18, A05, A06, L11, S04, G04, B01, B02,
B05) → 73 z 83 nierównoważnych wykrytych (88%).** Kod 5 („brak testów”) nie wystąpił. Jeden
błąd uruchomienia (zła ścieżka w zestawie ALLAPI, kod 4) wykryłem i powtórzyłem te mutacje
poprawionym zestawem; kod 4 nie był liczony jako wykrycie. Pierwsza wersja K01 (niepoprawna
składnia w liście uprawnień) została zastąpiona wersją „INSERT bez listy kolumn” i ta jest
w tabeli. Po wszystkich mutacjach `git status` czysty, każdy plik przywrócony (SHA-256).

**Porównanie.** `G9p.md` podaje zestawy budującego: PR #177 48/48, #178 19/19, po pierwszym
audycie 29/30 (1 równoważna), po drugim 14/14, a #183 5/5. Moje mutacje z tych samych obszarów
potwierdzają część z nich (warstwy walk-forward W02–W16, przegląd rynku O01–O03,
`statement_timeout` S03, wiek oceny P03/P04, konta K01–K04, workflow X03/X04 — wszystko
wykryte), ale 10 nierównoważnych przeżyło w miejscach, których te zestawy nie dotykały: ścieżka
oceny na żywo (A05, A06), okablowanie workera (B02), wejście DQ w walk-forward (B01), dane testów
bez przypadków brzegowych (W17, W18, S04, G04) i lista końcówek (L11). Pierwszy audyt: 68 mutacji,
48 z 66 nierównoważnych; drugi: 54 mutacje, 46 z 53; ten: 86, 73 z 83. W obszarach przeżywających mutacji drugiego audytu
(wiek oceny, kontrola adnotacji w API, porównanie bez polskich znaków, warstwy walk-forward)
moje mutacje P03, P04, P05, L02, L12 i W02–W16 są wykrywane. Wniosek jak w lekcjach E7–E9:
liczba „N/N” budującego mówi tylko o jego zestawie.

## 5. Sprawdzone i w porządku

- Dowód G9p: `verify_mixed` = `[]`, `verify_ci` = `[]` (moje uruchomienie na `origin/main`
  `2902b1a`); `fusion-report` 47427204566 na `3c24c35`, `workflow_dispatch`, sukces; log joba
  pobrany przez `gh api …/jobs/145371231080/logs`: 9 sekcji, Brier 0,2507 vs 0,2498, reguła
  awaryjna TAK, ECE 0,0280, pokrycie q05–q95 89,9%, progi 10,31% i 0,01440, poziomy
  66,0/8,0/25,9%, ML N 21 340, Brier 0,2514, ECE 0,0321 — zgodne z `G9p.md`.
- Odblokowanie E11 i E12b przez `gate_guard` (kod 0) uczciwe: wszystkie zależności z dowodem.
- CI `main` (`2902b1a`, 47506783211): zielone poza G12p; G9p na Ubuntu i macOS; `deploy-staging`
  47506783180 zielone.
- Testy lokalnie: `tests/fusion` + `tests/api/test_api_assessment.py` 253 passed; baza ocen
  i plan przeglądu (`-m db`) 19 passed; migracja 0007 1 passed; konta writer 58 passed, api
  54 passed (Timescale pg17).
- Matematyka vs moje niezależne wzorce (Newton na zbiorach aktywnych 1,36e-10; PAV; mediana
  ważona; CQR; Brier decyzji) i wartości na żywo (rozrzut, JS, kwantyle ETH/BTC) — zgodne.
- Warstwy bez zaglądania w przyszłość: każda moja mutacja warstwy wykryta (W02–W16, X01, A01).
- Reguły ryzyka: 24 przypadki ręczne + 320 kombinacji; R01–R06 wykryte.
- Kontrola języka: wszystkie formy z polecenia audytu („Kup teraz”, „Sprzedaj”, „Wejdź”,
  „Zamknij pozycję”, forma rozkazująca w środku zdania, wielkie litery, bez polskich znaków,
  NFD przez U+0307, znaki niewidoczne, pełna szerokość, cyrylica) wykryte.
- `disclaimer` w 100% odpowiedzi z oceną na staging (20/20 + przegląd) i w testach (P01, P02).
- Wiek oceny ≤ 2 h, kontrola oceny w przeglądzie, odrzucenie ocen z przyszłości, filtr
  horyzontu, limit czasu czytnika: mutacje P03, P04, P06, S01, S02, S03 wykryte (sekcja 4).
- Przypięte parametry = parametry, których używa staging (`f-a5ec2c6470f1e695`), blok ML = plik.
- Job `fusion-report` bez sekretów i uprawnień; job `dane` bez zmian w E9.
- Brak rzeczy z „Dokończenia w ścieżce produktu” w kodzie.
- Ciągłość ocen co godzinę (11:00 → 12:00 UTC, 20 par) i ciągłość dowodów oraz rozliczeń ML.

## 6. NIESPRAWDZONE

- **Oceny co godzinę przez dłuższy czas i brak luk w tabeli `assessments`** — publiczne API
  pokazuje tylko ostatnią ocenę; widziałem dwie kolejne godziny. Komenda dla właściciela
  (sprawdzona w sesji na jednym obiegu; macOS bash 3.2, `curl` + `jq`, bez sekretów):

  ```sh
  cd ~/Documents/Millosz/crypto_app
  for i in 1 2 3 4 5 6; do date -u +%H:%M:%S; curl -sS -m 30 https://api.goatcash.app/v1/market/overview | jq -r '[.items[].assessment.as_of] | group_by(.) | map("\(.[0]) \(length)") | .[]'; sleep 3600; done
  ```

  Oczekiwany wynik: co godzinę jedna linia `2026-12-…T<HH>:00:00Z 20`, `HH` rośnie o 1 (po
  ok. 6 min od pełnej godziny). STOP: wklej wynik.
- **Adnotacja „Ocena bez agenta …” na staging** — dziś wszyscy agenci mają dowód; da się
  zobaczyć dopiero przy braku dowodu (albo po poprawce P1 testem).
- **Reguły DQ na żywo** — wszystkie pary `ok`; reguły DQ sprawdzone tylko tabelą przypadków
  i testem bazy (jak zapisano w `G9p.md`).
- **Czas zapytania czytnika ocen na serwerze staging (ARM, zimny cache)** — zmierzyłem tylko
  lokalnie na danych syntetycznych (D2); na staging oceny powstają od 04.12.2026 ok. 00:45 UTC
  (ok. 1,5 doby, ok. 700 wierszy), więc problem nie jest jeszcze widoczny.
- **Pełne `pytest` i `make gate G=9p` w sesji** — nie uruchamiałem całości (CI na `main`
  zielone); uruchomiłem zestawy E9 wymienione wyżej.
- **Artefakty przebiegów** (`params.json` z przebiegu) — proxy sesji blokuje pobieranie;
  porównałem treść z logiem joba.

## 7. Stan kopii roboczej i procesów

- `git status --short` w kopii audytora: pusty (HEAD `2902b1a` = `origin/main`); każda mutacja
  przywrócona i sprawdzona SHA-256; `.venv` z `uv sync --frozen` jest ignorowany przez git.
- Kontenery testcontainers zatrzymane (`docker ps -a` pusty), procesy pytest i harness
  zakończone, `dockerd` uruchomiony na czas audytu zatrzymany.
- Nic nie wypchnięte, żadnych PR, komentarzy ani zmian w repozytorium i ustawieniach;
  na staging tylko zapytania `GET`.
- Pliki robocze audytora (poza repo): `/tmp/claude-0/s/363654803867/scratchpad/` (harness
  i wyniki mutacji w `mut/`, pomiar zapytania ocen `perf_assess.py`, wzorce `indep.py`,
  kontrola języka `lang.py`).
