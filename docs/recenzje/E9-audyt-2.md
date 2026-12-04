# Drugi niezależny audyt E9: fuzja, ocena ryzyka, komunikaty, bramka G9p (werdykt: DO POPRAWY)

- **Kiedy:** 04.12.2026 (ok. 12:20–13:40 UTC), po zamknięciu E9 (stan `main` = `37a5f39`,
  po #177, #178, #179, #180). Drugi audyt na prośbę właściciela 04.12.2026 („chcę drugiego,
  porządnego i NIEZALEŻNEGO sprawdzenia całego E9”; zgoda: „tak, ok. 45–60 min”).
- **Źródło:** raport końcowy osobnego agenta bez kontekstu budowy E9 i bez wniosków
  budującego (dostał prompt właściciela i listę plików), przeniesiony bez zmian treści;
  pliki robocze audytora (kopia `git worktree`, skrypty mutacji) nie zostały zachowane.
- **Co z tym zrobiono:** ustalenia przedstawione właścicielowi z rekomendacjami przed
  poprawkami (prośba właściciela 04.12.2026: ogólne „nie pytaj tylko rób” tego nie obejmuje);
  obsługa ustaleń: PR `claude/E9-poprawki-audytu-2` i `docs/gates/G9p.md`, sekcja
  „Drugi audyt E9”.

- **Data:** 04.12.2026 (ok. 12:20–13:40 UTC). **Stan audytowany:** `origin/main` = `37a5f39`
  (PR #177 `8158a3e`, #178 `b76e11f`, #179 `6945762`, #180 `37a5f39`), kopia `git worktree`
  w trybie detached; po audycie `git status` czysty.
- **Audytor:** osobny agent, nie budował E9 i nie robił poprawek po pierwszym audycie. Repozytorium
  tylko do odczytu; testy, mutacje i jeden tymczasowy test (usunięty) w kopii roboczej. Do GitHuba
  tylko odczyt (`gh api`).
- **Zakres:** punkty 1–26 zlecenia. Środowisko: Docker uruchomiony w sesji (Timescale pg17
  z testcontainers), `uv run --frozen`, `gh api` (REST). Publiczne API staging z sesji
  niedostępne (punkt 25: komendy dla właściciela).

## 1. Werdykt: DO POPRAWY

Kryteria G9p z `testy.md` 3a są spełnione i sprawdzane testami. Matematyka zgadza się z moimi
niezależnymi obliczeniami do ~1e-10. Przypięte `fusion/config/params.json`
i `agents/config/ml_walkforward.json` są obiektami JSON identycznymi z blokami w logu joba
`fusion-report` przebiegu 47205605249. Dowód `G9p.passed.json` przechodzi `verify_mixed`
i `verify_ci` (`[]`), a `gate_guard.py --labels E11` daje `rc=0`. CI i `deploy-staging` na
`37a5f39` są zielone. Z dokumentacji nic nie wskazuje na przewagę, której nie ma. Do E9 nie
weszło nic z „Dokończenia w ścieżce produktu”. Tego wyniku nie zmieniam: **nie ma powodu cofać
G9p ani blokować E11.**

Mimo to werdykt to **DO POPRAWY**, a nie GOTOWE, z trzech powodów. To trzecia powtórka tego samego
wzorca, przed którym ostrzegają lekcje E7, E8 i E9.

1. **Wybór „najnowszej oceny” nie ma żadnego testu** (P1, poważna). Mutacja „najstarsza ocena
   zamiast najnowszej” (`store.py:283`, `as_of DESC` → `ASC`) przeżyła wszystkie testy bazy:
   `test_agent_assessment_db.py`, cały `tests/agents -m db` i `tests/api/test_api_db.py -m db`.
   Do tego API nie sprawdza wieku oceny. `/v1/assets/{id}/assessment` („Bieżąca ocena aktywa”)
   i `/v1/market/overview` pokazują ostatnią zapisaną ocenę, nawet sprzed doby. Zasada E12a
   „nigdy wygasły … jako aktualny” na poziomie oceny nie jest więc ani pilnowana, ani zapisana
   jako zadanie E12b.
2. **Część decyzji P1 i P4 jest sprawdzana na danych, na których mutacja nic nie zmienia**
   (lekcja E8 o „siatce 2 kombinacji”). Dotyczy to okna rozszerzającego (A49: testy na
   360–400 dniach, a okno 365 dni obejmuje całą historię), Briera na „wspólnych (aktyw, dzień)”
   (A37) i braku kierunku fuzji bez ważnego ważonego agenta w walk-forward (A44). Dane
   syntetyczne mają każdego agenta w każdym wierszu.
3. **Kontrolę języka i test słownikowy da się obejść** formami bez polskich znaków („Sprawdz”,
   „Badz ostrozny”, „Zwroc uwage”) i zapisem NFD („Sprawdź” z U+0301). Szablon z „sprawdz”
   przeszedł całą bramkę (A12). Ograniczenie opisane w module tego przypadku nie wymienia.

Mutacje audytora: **54, wykryte 46, przeżyło 8, w tym 1 praktycznie równoważna (A30)**, czyli
**46 z 53 nierównoważnych**. Kod 5 („brak testów”) nie wystąpił. Wszystkie 7 przeżywających
dotyczy kodu, który dziś działa poprawnie. Liczby w raporcie i parametry produkcyjne się nie
zmieniają.

## 2. Ocena punktów 1–26

| #   | Ocena                        | Dowód (skrót)                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                     |
| --- | ---------------------------- | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| 1   | OK, z drobnymi lukami testów | Zakres 1–6 i P1–P12 w kodzie. P1: `walkforward.py:167-173`, test `test_rule_p1_*` (A01 wykryta). P2: `core.py:71-93` bez wyrazu wolnego, wagi w [0, 10] (A08, A09 wykryte). P3 ujednolicone z P1: `best_agent` `walkforward.py:176-180` (A36 wykryta), „gorsza” = ściśle `>` (`decide`, M20 z pierwszego audytu). P4: rozgrzewka 365 i co 91 dni (A50 wykryta), ale okno rozszerzające bez testu (A49, D1). P5 i P6: `risk.yaml`, `risk_var`, `agents_disagreement` (A27, A28, A31 wykryte). P12: raport w UTC. Luki: D1, D2, D3.                                                                                                                                                                                 |
| 2   | drobna usterka               | Decyzje z okresu „nie pytaj tylko rób” zapisane w `G9p.md` (sekcja „Audyt E9”) i w karcie E9: `Reconnecting` z jednym ponowieniem, kontrola ryzyka i szablonów w API, `FIELD_PATTERNS`, rozszerzone listy słów, przypięcie uv 0.13.9 także w jobie G8p `ml-report`, SELECT workera na `assessments` (U4). Bez jawnej akceptacji: „przypięcie bez zmian” po drugim przebiegu (dowód G9p = 47310207631, parametry = 47205605249 na kodzie `8158a3e`) opisano jako decyzję właściciela z 03.12, która dotyczyła pierwszego raportu (D8). Sprawdziłem: #179 zmienił w `walkforward.py` i `assessment.py` tylko refaktor `risk_var` i `agents_disagreement`, bez zmiany obliczeń. Wszystko mieści się w ścieżce pracy. |
| 3   | OK                           | `git grep` (fusion_weights, readiness, radar, shapley, hedge, weto) w `src`, OpenAPI i `infra`: tylko `CREATE TABLE fusion_weights` w migracji 0001, nikt jej nie używa. OpenAPI: 9 ścieżek, bez `/v1/radar` i `/v1/market/readiness`. Warunek „Brier ≤” nie blokuje (raport opisuje regułę awaryjną).                                                                                                                                                                                                                                                                                                                                                                                                            |
| 4   | OK                           | Każde kryterium ma test, który pada po mutacji: matematyka (A08, A09, A35, A39), właściwości (Hypothesis, punkt 7), tabela ryzyka (A27, A28), świeżość i adnotacja (A06, A07, A48, A52, A53), raport z regułą awaryjną (A10), szablony (A11, A13). Interpretacja „ta sama strona na rdzeniu przed kalibracją” jest zapisana w P2 i uczciwa: kalibracja izotoniczna przy częstości ≠ 0,5 może przesunąć wynik przez 0,5. Wynik końcowy: [0,01; 0,99] i monotoniczność (`test_final_in_bounds_and_monotone`).                                                                                                                                                                                                       |
| 5   | OK (każda warstwa osobno)    | Wejście P1/P3 tylko z wyników znanych w T: A02 wykryta (`test_layer1_selection_ignores_future_oracle`). Kalibracja na ocenianych dniach: A03 wykryta. Bez przerwy 24 h: A04 wykryta. Progi z całych danych: A05 wykryta. Klimatologia z kalibracji: A38 wykryta. Produkcja przed granicą: A42 wykryta. Wiersze spoza 00:00 UTC: A43 wykryta. Worker, ocena ze starszego dowodu: A06 wykryta, inny horyzont: A48 wykryta. ML tylko poza próbą: M61 pierwszego audytu (`test_ml_input_only_out_of_sample`). Prognozy E7 z parametrami foldu: `__main__.py:115-125` (`run_walk_forward`). Okno rozszerzające: brak testu (D1).                                                                                       |
| 6   | OK                           | Moje wzorce (skrypt audytora, nie kod modułu): wagi vs sklearn `LogisticRegression(fit_intercept=False, C=∞)`, max różnica 8e-11. Rozwiązanie na brzegu (agent szkodliwy): moduł (1,07376; 0,0) = sklearn na samej kolumnie z0 1,07376 (KKT). Pula w=(2,1), p=(0,7; 0,4) = 0,784 jak σ(2·ln(7/3)+ln(2/3)). Izotoniczna vs sklearn z obcięciem: różnica 0,0. JS dla (0,2; 0,5; 0,9): 0,2664837 = wzór, rozrzut 0,2867442 = pstdev. CQR α 0,5 i 0,1 na 9 wierszach: 0,005 i 0,015 = statystyka pozycyjna liczona ręcznie. Pinball = wzór ręczny. Mediana ważona przy wagach przypiętych (98,26 i 98,11): zawsze kwantyle Ryzyka, zgodnie z definicją.                                                               |
| 7   | OK                           | `test_fusion_properties.py`: do 5 agentów, wagi w [0, 10], `assume(present > 1e-3)`, więc testy nie są trywialne (nie sprowadzają się do „zawsze waga 0” ani jednego agenta). Agent z wagą 0 i agent spoza wag bez wpływu. Wynik w [0, 1]. Monotoniczność rdzenia i kalibracji. Walk-forward z odwróconym agentem bez przewagi: oceny fuzji bez zmian.                                                                                                                                                                                                                                                                                                                                                            |
| 8   | OK                           | Przy danych staging nikt nie przechodzi P1 (log 47310207631, sekcja 2: przewagi od −0,0084 do +0,0001). Fuzja = sama kalibracja, Brier 0,2507 > 0,2498, więc `best_agent` = `baseline_freq`. Na żywo `p_up` = częstość z historii, a podpowiedź `metoda_czestosc` mówi to wprost. ML, Trend i Historyczny wchodzą tylko tam, gdzie pozwalają decyzje: w niezgodę (P6: „niezależnie od wag”) i w kwantyle (P6). Przy wagach przypiętych kwantyle na żywo = kwantyle Ryzyka + CQR, co opisuje `G9p.md`. Do „najlepszego agenta” nie wchodzą.                                                                                                                                                                        |
| 9   | OK                           | `risk.yaml` = P5 (krytyczne: `stale`/`down` i panika; zwykłe: pozostałe). Tabela ręczna i 320 kombinacji vs reguły zapisane w teście. A27 i A28 wykryte. Panika = `regime_view` agenta Reżim: na żywo `REGIME_AGENT`; w walk-forward `Row.regime` = `regime_view` agenta `regime` (`agents/_impl/walkforward.py`, `_evaluate_day`). DQ = najgorszy status (A29 wykryta). Raport podaje częstość poziomów i średnie abs(r24), ale wartości abs(r24) nie są testowane (A47, D4). Wersja reguł trafia do oceny (`rules_version`).                                                                                                                                                                                    |
| 10  | drobna usterka               | Wykryte: „KUP TERAZ”, „Sprzedaj”, „Wejdź”, „Zamknij pozycję”, „rozważ zakup” w środku zdania, „Kupno”, „zakupy”, „wejście”, znaki Cf, cyrylica, litery pełnej szerokości. Przechodzą: „Sprawdz”, „Badz ostrozny”, „Zwroc uwage”, „Sprawdź” w NFD, „Odpuść”, „Pozostań”, „Zabierz”, „Wypłać”, „Bierz”, „Siedź”, „Stop”, „K u p”. Szablon z „sprawdz” przechodzi bramkę (A12), a A14 przeżyła. Patrz D5.                                                                                                                                                                                                                                                                                                            |
| 11  | usterka (poważna, P1)        | `disclaimer` w każdej odpowiedzi z oceną: `Assessment.disclaimer` i `MarketOverview.disclaimer` wymagane w OpenAPI (A16, A17 wykryte). 404 „brak oceny” nie ma oceny, więc F-37 go nie obejmuje. `assessment.updated` v2 nie ma `disclaimer`, a P9 tego nie wymaga. Adnotacja „Ocena bez agenta …”: A07 wykryta. Nie spełnia makiety G8 („nigdy wygasły … jako aktualny”): API pokazuje ocenę dowolnie starą jako bieżącą (P1). Podpowiedzi mają techniczne nazwy agentów zamiast nazw z makiety (D9).                                                                                                                                                                                                            |
| 12  | OK                           | `test_0007_up_constraints_down_and_refusals`: unikalność (A23 wykryta), `p_up` NULL przyjmowane (A24 wykryta), CHECK-i, w dół i w górę tylko na pustej tabeli z jawnym błędem przy danych (decyzja 3), schemat 0006 przywrócony.                                                                                                                                                                                                                                                                                                                                                                                                                                                                                  |
| 13  | OK                           | `assessment.updated.v1.schema.json` bez zmian (`git diff 4835b25 37a5f39`: pusto). v2 ma `additionalProperties: false`, 19 wymaganych pól = `store.payload`. `test_payload_conforms_to_contract` i test bazy walidują ładunek schematem.                                                                                                                                                                                                                                                                                                                                                                                                                                                                          |
| 14  | OK, drobna usterka           | OpenAPI i `api.ts` mają `Assessment` i `disclaimer`. `test_covers_all_e6_e7_and_e9_operations`: `getAssessment` w Schemathesis. `test_http_api.py`: zamiast 501 jest 503 bez danych. F-09 zaktualizowane. Docstring `test_api_schemathesis.py:12` dalej mówi „wyłączona jest tylko ocena E9, która celowo zwraca 501” (D7).                                                                                                                                                                                                                                                                                                                                                                                       |
| 15  | OK                           | A18 (bez strumienia `ev:assessment.updated`) i A19 (przegląd unieważniany tylko przez świece) wykryte przez `test_assessment_updated_invalidates_overview_only`.                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                  |
| 16  | OK                           | `ml_walkforward.json` = JSON z logu 47205605249 (porównanie obiektów: równe), `source` „ml-report 47205605249”, `data_hash`, okres w UTC. Różnica wobec G8p (N 21 320 vs 3640, Brier 0,2514 vs 0,2497) opisana w `G9p.md` i w raporcie (zdanie P10). API pokazuje blok i `walk_forward_period`; ID przebiegu i hash są w pliku, nie w odpowiedzi (P10 wymaga ich w pliku).                                                                                                                                                                                                                                                                                                                                        |
| 17  | OK                           | `params.json` = blok JSON z logu 47205605249 (równe), wersja `f-a5ec2c6470f1e695` = skrót treści (`test_params_roundtrip_and_version_tamper`). Worker czyta dokładnie ten plik (`store.load_params`). Staging pokazuje tę wersję (sprawdzenie właściciela w `G9p.md`).                                                                                                                                                                                                                                                                                                                                                                                                                                            |
| 18  | OK                           | Testy kont na Timescale pg17: `test_writer_role_script.py -k "not ingest"` 58 passed, `test_api_role_script.py` 54 passed. Mutacje A20, A21, A22 wykryte. A21 łapie sama asercja skryptu („nadmiarowe uprawnienia”), sprawdziłem w logu. „Jak obejść?”: mój test tymczasowy (blok asercji ze skryptu, każdy przypadek osobno) odrzuca INSERT na całej `assessments`, INSERT(`assessment_id`, `created_at`), UPDATE(`risk_level`), DELETE, TRUNCATE i UPDATE(`status`) na `dq_status`: 6 z 6. Recenzja kont: U1 test `test_future_assessment_does_not_hide_real_ones`, U2 i U3 testy API i `parse_row`, U4 komentarz, U5 decyzja i test migracji.                                                                  |
| 19  | OK, drobna usterka           | `fusion-report`: `permissions: {}`, `persist-credentials: false`, bez sekretów i środowiska. Parquet jest danymi, nie kodem. Akcje przypięte do SHA, wszystkie 4 SHA były w repo przed E9. W jobie `dane` zmieniono tylko komentarz nagłówka. Testy A25 i A26 wykryte. `test_report_jobs_pin_uv_version` sprawdza tylko format wersji, a nie zgodność z obrazem (komentarz: „ta sama co w obrazie”); Dependabot #146 (uv 0.13.12 w Dockerfile) rozjedzie je bez czerwonego testu (D7).                                                                                                                                                                                                                            |
| 20  | OK                           | Zgody w repo: pierwszy `ml-report` („tak na ml-report”, `G9p.md:47`), drugi (04.12, `G9p.md:6`), recenzent kont (P8), audyt (P11), decyzje po raporcie. Ogólne „daje zgody na wszystko” objęło drugi `ml-report` (eksport tylko do odczytu, darmowe runnery repozytorium publicznego) i poprawki. Nie było nic kosztownego, nieodwracalnego ani pierwszego uruchomienia workflow na serwerze.                                                                                                                                                                                                                                                                                                                     |
| 21  | OK                           | `verify_mixed('G9p', …, 'origin/main')` → `[]`, `verify_ci` → `[]`. `fusion-report` 47310207631 i CI 47309957144 na tym samym `6945762`. #180 zmienił tylko README, dokumentację i `test_readme_status.py`, więc niczego nie unieważnił. `gate_guard.py --labels E11 --ref origin/main`: G5p i G9p „zaliczona (dowód sprawdzony)”, `rc=0`. Uwaga D8.                                                                                                                                                                                                                                                                                                                                                              |
| 22  | OK                           | CI 47330436928 na `37a5f39`: `ci-ok` success, G9p ubuntu i macOS success, czerwona tylko G12p (oczekiwane). `deploy-staging` 47330436626 success: konta „gotowe”, api Healthy. Log G9p w dowodzie: ubuntu 9 PASS, macOS 8 PASS + 1 SKIP (baza).                                                                                                                                                                                                                                                                                                                                                                                                                                                                   |
| 23  | drobna usterka               | Wróciły dwie lekcje. Lekcja E8 „test na danych, w których wynik się nie zmienia”: A37, A44, A49 (dane syntetyczne pełne i krótsze niż okno). Lekcja „N/N mutacji budującego to nie pokrycie”: G9p.md podaje 29 z 30, a ja znalazłem 7 nierównoważnych przeżywających. Nie wróciły: UTC (raport), GNU-only i `cmd \| grep -q` w zmianach `.sh`/`.yml` E9 (grep diffu: pusto), `urllib` (komendy w dokumentach z `curl`), `docker compose run` bez stdin.                                                                                                                                                                                                                                                           |
| 24  | patrz sekcja 4               | 54 mutacje, 46 wykrytych, 7 nierównoważnych przeżyło, 1 praktycznie równoważna.                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                   |
| 25  | NIESPRAWDZONE (API) + drobna | API z sesji niedostępne. Dokumenty podają jedno sprawdzenie właściciela (04.12 ok. 09:10 UTC): 20 par, `as_of` 09:00 UTC, 5 `niskie` i 15 `wysokie`. To 75% `wysokie` wobec 26% w walk-forward, bez rozbicia powodów i bez komentarza. „Ciągłość publikacji ML” oparta na dwóch godzinach (21:00 i 23:00 UTC 03.12). Rozliczanie artefaktu `abd4ae06` jest jawnie niesprawdzone (uczciwie). Komendy w sekcji 7 (D6).                                                                                                                                                                                                                                                                                              |
| 26  | drobna usterka               | Statusy ✅ z dowodami są spójne: tabela „Kolejność prac”, karta E9, `testy.md` 3a „Zaliczona”, README i README.pl „E0–E9”, `praca/README.md`, `metody.md` §6, `fundamenty.md` 0.3, `wymagania.yaml` F-09, F-15, F-16, F-37, `api.md` 5a, lekcje E9. Zgłoszenia przez `gh api`: otwarte #139, #140, #60, #61, #62 i Dependabot #145, #146, #148, #149, #150, zgodnie ze `stan-pracy.md`. Drobne nieaktualności: #150 to Schemathesis 4.34.2, a nie 4.34.0; sprzeczne zdania o #147 i #151 („można scalić” vs „nie są otwarte”); docstring Schemathesis (D7).                                                                                                                                                       |

## 3. Ustalenia

| ID  | Ważność | Co                                                                                                                                                                                                                                                                                                                                                                                              | Dowód                                                                                                                                                                                                                                                                                                                                                                                            | Poprawka + test, który bez niej padnie                                                                                                                                                                                                                                                                                                                                                                                 |
| --- | ------- | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| P1  | poważna | Odczyt „bieżącej” oceny bez testu wyboru najnowszej i bez kontroli wieku. API i przegląd pokazują ostatnią zapisaną ocenę, nawet gdy worker nie liczy ocen od dawna. Zasada makiety G8 i G9p („nigdy wygasły … jako aktualny”) na poziomie oceny nie jest pilnowana ani przekazana E12b.                                                                                                        | A46 (`store.py:283`: `a.as_of DESC` → `ASC`) przeżyła FAST, `-m db test_agent_assessment_db.py`, cały `tests/agents -m db` (185 s) i `tests/api/test_api_db.py -m db`. Jedyny test z dwiema ocenami (`test_future_assessment_does_not_hide_real_ones`) ma jedną prawdziwą ocenę i jedną z przyszłości. `analysis.py:130-146` i `market.py:170-184` nie sprawdzają `as_of` wobec bieżącej chwili. | Test na Postgresie: dwie oceny BTC (`as_of` T−1 h i T, wstawione w kolejności T, potem T−1 h). `latest` i `latest_all` zwracają T. Wariant API (`test_api_db`) też. Do tego decyzja właściciela: (a) API oznacza albo odrzuca ocenę starszą niż np. 2 h (pole `stale` albo 404 z powodem, test z zegarem), albo (b) jawny zapis w karcie E12b i `api.md`, że wiek ocenia interfejs po `as_of`, z testem widoku w E12b. |
| D1  | drobna  | Okno rozszerzające (P4) bez testu.                                                                                                                                                                                                                                                                                                                                                              | A49 (`walkforward.py:536`: okno 365 dni) przeżyła FAST + REPORT. Testy na 360 i 400 dniach, więc okno 365 dni obejmuje całą historię. Na danych staging (fold 8 od 2026-09-30, historia od 2024-01-02) wynik byłby inny.                                                                                                                                                                         | Test z atrapą `fit_at` (albo `known`) na ≥ 600 dniach (rozgrzewka 120): w każdym foldzie część ucząca zaczyna się od pierwszego dnia danych, a liczba wierszy rośnie z foldem.                                                                                                                                                                                                                                         |
| D2  | drobna  | Brier P1 na „wspólnych (aktyw, dzień)” bez testu.                                                                                                                                                                                                                                                                                                                                               | A37 (`walkforward.py:162`: Brier `baseline_freq` na wszystkich jego wierszach) przeżyła FAST + REPORT. `fu_helpers.synthetic_settlements` daje każdego agenta w każdym wierszu. Na danych staging N różni się (np. `historical` 14 573 vs 14 580).                                                                                                                                               | Dane z brakami agenta (np. `trend` bez prognozy w dniach, w których `baseline_freq` trafia) i wzorzec `AgentStat` liczony w teście tylko na wspólnych wierszach. Wybór P1 ma się różnić między wersjami.                                                                                                                                                                                                               |
| D3  | drobna  | W walk-forward kierunek fuzji przy braku dowodu ważonego agenta (null) bez testu. Na żywo ten sam przypadek ma test (M27).                                                                                                                                                                                                                                                                      | A44 (`walkforward.py:286-288`) przeżyła FAST + REPORT. Dane pełne. Dziś bez skutku (wagi puste).                                                                                                                                                                                                                                                                                                 | Test `score`/`Fitted.direction` z wagą > 0 dla agenta i wierszem bez jego `p_up` → `fused is None`, wiersz poza `decide`.                                                                                                                                                                                                                                                                                              |
| D4  | drobna  | Wartości tabeli poziomów ryzyka w raporcie (średnie abs(r24), najniższy r24) bez testu. To na nich opiera się zdanie „wyższy poziom idzie w parze z większymi zmianami ceny” w `metody.md`.                                                                                                                                                                                                     | A47 (`report.py:250`: zwrot ze znakiem zamiast abs) przeżyła FAST + REPORT. `test_report_complete_and_decision_consistent` sprawdza sekcje i decyzję, nie liczby z sekcji 6.                                                                                                                                                                                                                     | Test raportu na małym `FusionResult`: wiersz tabeli poziomu ma N, udział, średnie abs(r24) i minimum policzone w teście z `scored`.                                                                                                                                                                                                                                                                                    |
| D5  | drobna  | Kontrola języka i test słownikowy nie widzą form bez diakrytyków ani rozkładu NFD (znaki łączące U+0300–U+036F nie są ani Cf, ani „literą spoza alfabetu”, a wyraz się rozpada). Ograniczenie w `language.py:22-29` tego nie wymienia. Brakuje też przykładu na sam przedrostek `zamkn`.                                                                                                        | `problems()` na HEAD: „Sprawdz zmiennosc.”, „Badz ostrozny.”, „Zwroc uwage na ryzyko.”, NFD „Sprawdź dane.” → `[]`. A12 (szablon `dq_obnizona` z „sprawdz wyniki”) przeszła całą bramkę. A14 (bez `zamkn`) przeżyła, bo „Zamknij” łapie -ij, a „Zamknąć teraz.” bez przedrostka przechodzi.                                                                                                      | W `problems`: `unicodedata.normalize("NFC")` przed analizą i zgłaszanie znaków kategorii M. Porównanie wyrazu po usunięciu diakrytyków (ą→a …) z listami form i przedrostków (też w słowniku testu). Przykłady w teście: „Sprawdz”, „Badz”, „Zwroc uwage”, NFD „Sprawdź”, „Zamknąć teraz.”. Dopisać ograniczenie do modułu i `metody.md`.                                                                              |
| D6  | drobna  | Stan staging słabiej udokumentowany, niż sugeruje tekst. 75% `wysokie` (15/20) wobec 26% w walk-forward bez powodów i bez komentarza. „Ciągłość publikacji ML sprawdzona” na dwóch godzinach. Brak potwierdzenia, że oceny powstają co godzinę (jedna obserwacja).                                                                                                                              | `stan-pracy.md:62-67`, `G9p.md:224-239`.                                                                                                                                                                                                                                                                                                                                                         | Komendy z sekcji 7 (dwa odczyty w odstępie ≥ 1 h, rozkład powodów, przyrost `live_all_hours.n` o 20/h), wynik zapisany w `stan-pracy.md` i `G9p.md`. Jeśli `wysokie` wynika z paniki, jedno zdanie o tym.                                                                                                                                                                                                              |
| D7  | drobna  | Nieaktualne opisy i słaby test przypięcia uv.                                                                                                                                                                                                                                                                                                                                                   | `test_api_schemathesis.py:11-13` (ocena E9 „celowo zwraca 501”, a test ją obejmuje). `test_workflows.py:374-381` sprawdza tylko format wersji, a komentarz `ml-report.yml:139-140` mówi „ta sama co w obrazie” (Dockerfile `uv:0.13.9`, a Dependabot #146 podnosi do 0.13.12). `stan-pracy.md`: #150 „4.34.0” (API: 4.34.2), sprzeczne zdania o #147 i #151.                                     | Poprawić docstring. Test: wersja `setup-uv` w obu jobach = wersja z `FROM ghcr.io/astral-sh/uv:<v>` w `services/platform/Dockerfile` (pada po scaleniu #146 bez zmiany workflow). Uporządkować wpisy Dependabota.                                                                                                                                                                                                      |
| D8  | drobna  | Przypięte parametry pochodzą z innego przebiegu (47205605249, kod `8158a3e`) niż dowód G9p (47310207631, `6945762`). Decyzję „bez ponownego przypięcia” po drugim przebiegu zapisano jako decyzję właściciela z 03.12 (`G9p.md:41-42`), choć to interpretacja asystenta z 04.12. Różnica merytorycznie bez znaczenia: #179 nie zmienił obliczeń, a progi i wagi różnią się na czwartym miejscu. | `G9p.md:38-43`, `git diff b76e11f 6945762` (tylko refaktor `risk_var` i `agents_disagreement`).                                                                                                                                                                                                                                                                                                  | Jedno zdanie w karcie E9: „po drugim przebiegu asystent nie przepiął (wersja `f-a629…` różni się o dzień danych); do akceptacji właściciela”. Albo potwierdzenie właściciela z datą.                                                                                                                                                                                                                                   |
| D9  | drobna  | Podpowiedzi pokazują techniczne nazwy agentów („Ocena łączna pochodzi od agenta baseline_freq”, „Ocena bez agenta historical”), a makieta E12a: „Ocena bez agenta Historycznego (brak dowodu)”. API nie sprawdza też zgodności `missing_agents` ↔ komunikaty `brak_agenta` (przejęty worker może pominąć adnotację).                                                                            | `messages.yaml` (`metoda_agent`, `brak_agenta`), `ekrany.md:96`. `http_api/assessment.py:93-103` sprawdza szablony i powody ryzyka, nie adnotacje.                                                                                                                                                                                                                                               | Zapis w zadaniach E12b: mapowanie nazw agentów na etykiety interfejsu. W `checked_assessment`: zbiór agentów z komunikatów `brak_agenta` = `missing_agents` (test jak `test_risk_from_database_must_follow_rules`).                                                                                                                                                                                                    |

## 4. Mutacje audytora (niezależny zestaw)

Uprząż: jedna zmiana na mutację (asercja: dokładnie jedno wystąpienie tekstu), potem zestawy
testów po kolei do pierwszego czerwonego, po każdej mutacji `git checkout -- <plik>`
i sprawdzenie treści (po całości `git status` czysty).

- FAST = `tests/fusion` bez raportu + `tests/api/test_api_assessment.py`, z `-x`.
- REPORT = `test_fusion_report.py` (CLI od świec).
- DB = `-m db tests/agents/test_agent_assessment_db.py`.
- MIG = `-m migration test_migration_0007.py`.
- WROLE = `-m db test_writer_role_script.py -k "not ingest"`.
- AROLE = `-m db test_api_role_script.py`.
- CACHE = `test_api_cache.py`.
- WF = `scripts/tests/test_workflows.py`.
- A46 dodatkowo: cały `tests/agents -m db` i `tests/api/test_api_db.py -m db`.

Kod 5 nie wystąpił.

| ID  | Plik                         | Zmiana                                                                         | Wynik                             | Test wykrywający / uwaga                                                                                    |
| --- | ---------------------------- | ------------------------------------------------------------------------------ | --------------------------------- | ----------------------------------------------------------------------------------------------------------- |
| A01 | `walkforward.py`             | wejście bez progu 0,001 (przewaga > 0)                                         | wykryta                           | test_rule_p1_margin_and_minimum[0.0009-30-False]                                                            |
| A02 | `walkforward.py`             | statystyki wejścia (P1/P3) na całej historii zamiast znanych w T               | wykryta                           | test_layer1_selection_ignores_future_oracle                                                                 |
| A03 | `walkforward.py`             | podział uczenie/kalibracja na całej historii (kalibracja na ocenianych dniach) | wykryta                           | test_layer2_weights_fitted_on_training_part_only                                                            |
| A04 | `walkforward.py`             | część ucząca bez przerwy 24 h przed kalibracją                                 | wykryta                           | test_layer2_weights_fitted_on_training_part_only                                                            |
| A05 | `walkforward.py`             | progi VaR/niezgody z całych danych (nie tylko z rozgrzewki)                    | wykryta                           | test_layer5_thresholds_from_warmup_only                                                                     |
| A06 | `fusion/_impl/assessment.py` | ocena przyjmuje dowód starszy niż chwila oceny                                 | wykryta                           | test_stale_regime_evidence_is_not_used                                                                      |
| A07 | `fusion/_impl/assessment.py` | brak adnotacji „Ocena bez agenta …”                                            | wykryta                           | test_stale_regime_evidence_is_not_used                                                                      |
| A08 | `core.py`                    | wyraz wolny w regresji (dopasowany i odrzucony)                                | wykryta                           | test_fit_matches_sklearn_without_intercept[0]                                                               |
| A09 | `core.py`                    | waga ujemna dopuszczona (granice i obcięcie)                                   | wykryta                           | test_fit_respects_non_negativity_kkt                                                                        |
| A10 | `walkforward.py`             | reguła awaryjna bez porównania (zawsze fuzja)                                  | wykryta                           | test_fallback_decision_matches_independent_brier                                                            |
| A11 | `messages.yaml`              | „kup teraz” w szablonie podpowiedzi                                            | wykryta                           | wczytanie szablonów (TemplateError przy imporcie): cały zestaw pada                                         |
| A12 | `messages.yaml`              | „sprawdz” (bez polskich znaków) w środku zdania ostrzeżenia                    | przeżyła                          | FAST rc 0: ani `problems()`, ani słownik testu nie znają formy (D5)                                         |
| A13 | `messages.yaml`              | „Zamknij pozycję.” w ostrzeżeniu                                               | wykryta                           | wczytanie szablonów (TemplateError przy imporcie): cały zestaw pada                                         |
| A14 | `language.py`                | bez przedrostka `zamkn`                                                        | przeżyła                          | FAST rc 0: „Zamknij” łapie -ij, a „Zamknąć teraz.” przechodzi; brak przykładu (D5)                          |
| A15 | `language.py`                | bez zamiany na małe litery                                                     | wykryta                           | test_language_control_detects_decisions_and_imperatives[Kup BTC teraz.]                                     |
| A16 | `market.py`                  | przegląd rynku z pustym `disclaimer`                                           | wykryta                           | test_overview_contains_assessment_summary_and_disclaimer                                                    |
| A17 | `http_api/assessment.py`     | `disclaimer` bez „To nie jest porada inwestycyjna.”                            | wykryta                           | test_latest_fusion_assessment_with_reasons_and_disclaimer                                                   |
| A18 | `cache.py`                   | `ev:assessment.updated` nie jest słuchany                                      | wykryta                           | test_assessment_updated_invalidates_overview_only                                                           |
| A19 | `cache.py`                   | przegląd unieważniany tylko przez `candle.closed`                              | wykryta                           | test_assessment_updated_invalidates_overview_only                                                           |
| A20 | `ensure-writer-role.sh`      | INSERT na całej tabeli `assessments` (worker)                                  | wykryta                           | test_grants_are_exactly_the_list[worker]                                                                    |
| A21 | `ensure-api-role.sh`         | `goatcash_api` z INSERT na `assessments`                                       | wykryta                           | asercja skryptu („nadmiarowe uprawnienia”), setup `test_api_role_script`                                    |
| A22 | `ensure-writer-role.sh`      | worker bez SELECT na `dq_status`                                               | wykryta                           | test_grants_are_exactly_the_list[worker]                                                                    |
| A23 | `v0007_oceny.py`             | indeks klucza bez UNIQUE                                                       | wykryta                           | test_0007_up_constraints_down_and_refusals                                                                  |
| A24 | `v0007_oceny.py`             | `p_up` zostaje NOT NULL                                                        | wykryta                           | test_0007_up_constraints_down_and_refusals                                                                  |
| A25 | `ml-report.yml`              | `fusion-report` z `contents: read`                                             | wykryta                           | test_fusion_report_job_has_no_secrets_token_or_permissions                                                  |
| A26 | `ml-report.yml`              | `fusion-report` z `secrets.GITHUB_TOKEN` w env                                 | wykryta                           | test_fusion_report_job_has_no_secrets_token_or_permissions                                                  |
| A27 | `risk.yaml`                  | panika jako powód zwykły                                                       | wykryta                           | test_table_of_cases[ok-crisis-0.03-0.01-wysokie-codes7]                                                     |
| A28 | `risk.yaml`                  | `wysokie` dopiero od 3 powodów zwykłych                                        | wykryta                           | test_table_of_cases[ok-range-0.07-0.04-wysokie-codes13]                                                     |
| A29 | `marketdata/_impl/read.py`   | kolejność DQ: `degraded` gorszy od `stale`                                     | wykryta                           | test_pair_dq_status_is_worst_of_exchanges[statuses1-stale] (DB)                                             |
| A30 | `fusion/_impl/assessment.py` | VaR = abs(q05) zamiast −q05                                                    | przeżyła (praktycznie równoważna) | różnica tylko przy q05 > 0; agent Ryzyko daje q05 < 0, a abs(q05) > progu 10,3% przy q05 > 0 jest nierealne |
| A31 | `fusion/_impl/assessment.py` | niezgoda z `baseline_freq` (pomija tylko `baseline_50`)                        | wykryta                           | test_live_disagreement_ignores_baselines_and_matches_walk_forward                                           |
| A32 | `fusion/_impl/assessment.py` | „blisko rzutu monetą” dla 40–60%                                               | wykryta                           | test_coin_flip_hint_on_closed_interval[0.4499-False]                                                        |
| A33 | `http_api/assessment.py`     | API nie sprawdza podpowiedzi z bazy                                            | wykryta                           | test_assessment_with_foreign_message_is_not_shown                                                           |
| A34 | `walkforward.py`             | waga kwantyli 1/pinball² zamiast 1/pinball                                     | wykryta                           | test_quantile_weight_zero_when_not_better_than_climatology                                                  |
| A35 | `core.py`                    | korekta conformal: górna granica w złą stronę                                  | wykryta                           | test_median_quantiles_and_offsets_hand                                                                      |
| A36 | `walkforward.py`             | bez agenta z przewagą najlepszy = `baseline_50`                                | wykryta                           | test_rule_p3_best_agent                                                                                     |
| A37 | `walkforward.py`             | Brier `baseline_freq` na wszystkich jego wierszach, nie na wspólnych           | przeżyła                          | FAST + REPORT rc 0: dane syntetyczne pełne (D2)                                                             |
| A38 | `walkforward.py`             | klimatologia z fragmentu kalibracji                                            | wykryta                           | test_layer4_climatology_and_quantile_weights_from_training_part                                             |
| A39 | `core.py`                    | mediana kwantyli bez wag (wagi 1)                                              | wykryta                           | test_median_quantiles_and_offsets_hand                                                                      |
| A40 | `fusion/_impl/job.py`        | status DQ pary z zamienionymi base/quote                                       | wykryta                           | test_dq_status_from_database_reaches_risk (DB)                                                              |
| A41 | `walkforward.py`             | próg ryzyka: 95. percentyl zamiast 90.                                         | wykryta                           | test_defaults_match_owner_decisions                                                                         |
| A42 | `walkforward.py`             | parametry produkcyjne o dzień przed granicą danych                             | wykryta                           | test_production_params_fitted_at_data_cutoff                                                                |
| A43 | `walkforward.py`             | wiersze fuzji także z chwil innych niż 00:00 UTC                               | wykryta                           | test_build_rows_rules                                                                                       |
| A44 | `walkforward.py`             | kierunek fuzji bez aktualnego ważonego agenta (zamiast None)                   | przeżyła                          | FAST + REPORT rc 0: dane pełne; dziś bez skutku (D3)                                                        |
| A45 | `http_api/assessment.py`     | bez kontroli poziom = `level_of(powody)`                                       | wykryta                           | test_risk_from_database_must_follow_rules[zly_poziom]                                                       |
| A46 | `fusion/_impl/store.py`      | odczyt: najstarsza ocena zamiast najnowszej                                    | przeżyła                          | FAST, DB, cały `tests/agents -m db`, `tests/api/test_api_db.py -m db`: rc 0 (P1)                            |
| A47 | `fusion/_impl/report.py`     | raport: średni zwrot ze znakiem zamiast abs(r24) per poziom                    | przeżyła                          | FAST + REPORT rc 0 (D4)                                                                                     |
| A48 | `fusion/_impl/assessment.py` | ocena przyjmuje dowód innego horyzontu                                         | wykryta                           | test_other_horizon_and_future_evidence_ignored                                                              |
| A49 | `walkforward.py`             | okno przesuwne 365 dni zamiast rozszerzającego                                 | przeżyła                          | FAST + REPORT rc 0: dane testów krótsze niż okno (D1)                                                       |
| A50 | `walkforward.py`             | ponowne dopasowanie co 90 dni                                                  | wykryta                           | test_defaults_match_owner_decisions                                                                         |
| A51 | `walkforward.py`             | fragment kalibracji 25% dni                                                    | wykryta                           | test_layer2_weights_fitted_on_training_part_only                                                            |
| A52 | `fusion/_impl/assessment.py` | kwantyle na żywo z klimatologii, gdy brak dowodu ważonego agenta               | wykryta                           | test_stale_risk_quantiles_not_used_for_var_or_quantiles                                                     |
| A53 | `fusion/_impl/assessment.py` | `best_agent` bez dowodu najlepszego → `p_up` z `baseline_50`                   | wykryta                           | test_best_agent_method_uses_only_fresh_best                                                                 |
| A54 | `language.py`                | bez zakazu wykrzyknika                                                         | wykryta                           | test_language_control_detects_decisions_and_imperatives[Rynek rośnie!]                                      |

Wynik: **54 mutacje, 46 wykrytych, 8 przeżyło, 1 praktycznie równoważna (A30) → 46 z 53
nierównoważnych.**

**Porównanie z `G9p.md` i pierwszym audytem.** `G9p.md` podaje „30 mutacji: 29 wykrytych,
1 równoważna” po poprawkach. Pierwszy audyt: 48 z 66. Ten zestaw jest inny: pokrywa się z nimi
tylko w kilku miejscach, a większość mutacji audytor zapisał od nowa. Pokazuje on, że poprawki
po pierwszym audycie zamknęły warstwy look-ahead wskazane przez poprzedni zestaw (A02–A05,
A38, A42, A43 wykryte). Przetrwały jednak:

- odczyt oceny w bazie (A46),
- reguły P1 i P4 na danych, na których mutacja nic nie zmienia (A37, A44, A49),
- liczby raportu (A47),
- kontrola języka (A12, A14).

Wynik „N/N” zestawu budującego znów nie był dowodem pokrycia.

## 5. Sprawdzone i w porządku

- Testy lokalne na `37a5f39` (Timescale pg17):
  - `tests/fusion` + `test_api_assessment.py`: 232 passed;
  - `-m db test_agent_assessment_db.py`: 14 passed;
  - `-m migration test_migration_0007.py`: 1 passed;
  - `-m db test_writer_role_script.py -k "not ingest"`: 58 passed;
  - `-m db test_api_role_script.py`: 54 passed.
- Niezależne wzorce matematyki: punkt 6 (różnice ≤ 8e-11).
- Przypięcie: `params.json` i `ml_walkforward.json` równe JSON-om z logu 47205605249 (porównanie
  obiektów). Liczby z `G9p.md` (sekcja „Drugi przebieg”) zgodne z logiem joba `fusion-report`
  47310207631 (14 040 ocenianych, Brier 0,2507 vs 0,2498, ECE 0,0280, pokrycie 89,9%, VaR
  10,31%, JS 0,01440, poziomy 66,0/8,0/25,9%).
- Dowód: `verify_mixed` i `verify_ci` → `[]`; `gate_guard --labels E11` → `rc=0`; joby G9p
  (ubuntu 9 PASS, macOS 8 PASS + 1 SKIP) w przebiegu dowodu; `ci-ok` i obie macierze G9p
  zielone na `37a5f39`.
- Bezpieczeństwo:
  - job `fusion-report` bez uprawnień i sekretów;
  - SHA akcji sprzed E9;
  - asercje kont odrzucają 6 z 6 moich prób obejścia (tymczasowy test, usunięty);
  - konto api łapie nadmiar sama asercja skryptu;
  - recenzja kont U1–U5 obsłużona.
- Kontrakty: v1 bez zmian; v2 = ładunek workera; OpenAPI i TS z `disclaimer`; Schemathesis
  z `getAssessment`.
- Zakres: brak funkcji produktu; `fusion_weights` nieużywana.
- `docs/start-nowej-rozmowy.md`: sekcja ograniczeń zaktualizowana (Docker przez `dockerd`,
  ghcr.io zablokowane, `curl` + `jq`, `gate-guard` i 502).
- Zgłoszenia i Dependabot zgodne ze stanem z API (poza drobiazgami z D7).

## 6. NIESPRAWDZONE

- Publiczne API staging: `curl` z sesji → 000. Nie sprawdziłem:
  - stanu ocen, ich rozkładu, `as_of`, adnotacji i ciągłości;
  - rozliczania `ml_forecaster` z artefaktu `abd4ae06`.

  Komendy dla właściciela w sekcji 7.
- `make audit`: narzędzie sesji odrzuciło wywołanie (`make` uruchamia git poza kontrolą
  izolacji worktree). Zastępczo: zielone joby lint/audit w CI 47330436928.
- `pre-commit run --all-files` i `make gate G=1` (sonda SOPS wymaga klucza właściciela)
  lokalnie: nieuruchomione; CI na `main` zielone.
- Bramka G9p na macOS lokalnie: tylko log CI.
- Czy oceny powstają co godzinę dla każdej pary: z repozytorium i logów wdrożenia nie da się
  tego ustalić (log `deploy-staging` nie zawiera linii workera z ocenami).

## 7. Komendy dla właściciela (punkt 25)

Każdy blok osobno. Wyrażenia `jq` sprawdziłem na przykładowym JSON o kształcie z OpenAPI
(`jq` 1.7). Komendy nie wypisują sekretów i działają w bash 3.2 i z narzędziami BSD. Wklej
wynik, nic nie zmieniaj.

**Krok 1. Przegląd rynku: pary, oceny, `as_of`, informacja o braku porady, rozkład ryzyka.**
Uruchom ok. 10 minut po pełnej godzinie.

```bash
cd ~/Documents/Millosz/crypto_app
API=https://api.goatcash.app/v1
HOUR=$(date -u +%Y-%m-%dT%H:00:00Z)
curl -sS --max-time 30 "$API/market/overview" | jq -r --arg hour "$HOUR" '
"pary: \(.items|length), z oceną: \([.items[]|select(.assessment!=null)]|length)",
"disclaimer z „To nie jest porada inwestycyjna”: \(.disclaimer|startswith("To nie jest porada inwestycyjna."))",
"as_of ocen: \([.items[].assessment|select(.!=null)|.as_of]|unique|join(", ")) (oczekiwane: \($hour))",
"poziomy ryzyka: \([.items[].assessment|select(.!=null)|.risk_level]|group_by(.)|map("\(.[0])=\(length)")|join(", "))",
"metody: \([.items[].assessment|select(.!=null)|.method]|group_by(.)|map("\(.[0])=\(length)")|join(", "))",
"reżimy: \([.items[].assessment|select(.!=null)|.regime // "brak"]|group_by(.)|map("\(.[0])=\(length)")|join(", "))",
"bez oceny: \([.items[]|select(.assessment==null)|.asset.symbol]|join(", "))"'
```

Oczekiwany wynik:

- `pary: 20, z oceną: 20`;
- `disclaimer …: true`;
- jedno `as_of` równe bieżącej pełnej godzinie UTC (do kilku minut po pełnej godzinie może
  być jeszcze poprzednia);
- `metody: best_agent=20`;
- `bez oceny:` puste.

Zapisz poziomy i reżimy. Uruchom ten sam blok drugi raz po ≥ 1 h: `as_of` musi przesunąć się
o pełne godziny, a wszystkie 20 par mają mieć nowe `as_of`.

**STOP: wklej oba wyniki.**

**Krok 2. Ocena każdej pary: metoda, wersja fuzji, powody ryzyka, adnotacje o brakujących
agentach, informacja o braku porady.**

```bash
cd ~/Documents/Millosz/crypto_app
API=https://api.goatcash.app/v1
for id in $(curl -sS --max-time 30 "$API/market/overview" | jq -r '.items[].asset.id'); do
  curl -sS --max-time 30 "$API/assets/$id/assessment" | jq -r '"\(.asset) \(.as_of) \(.method)/\(.source_agent) p_up=\(.p_up) \(.fusion_version) ryzyko=\(.risk.level) [\([.risk.reasons[].code]|join(","))] brak=[\(.missing_agents|join(","))] adnotacje=\(([.messages[]|select(.id=="brak_agenta")]|length) == (.missing_agents|length)) dowody=\(.evidence_ids|length) porada=\(.disclaimer|startswith("To nie jest porada inwestycyjna."))"'
done
```

Oczekiwany wynik: 20 wierszy. Każdy ma:

- `best_agent/baseline_freq`;
- `f-a5ec2c6470f1e695`;
- `adnotacje=true` i `porada=true`;
- `p_up` liczbowe (null tylko z `brak=[baseline_freq]`);
- powody zgodne z poziomem: `wysokie` = `panika`, `dq_niedostepne` albo ≥ 2 inne.

Dla 15 par `wysokie` z 04.12 sprawdź, czy powodem jest `panika`. Jeśli tak, wyjaśnia to 75%
`wysokie` wobec 26% w historii.

**STOP: wklej wynik.**

**Krok 3. Dowody oceny BTC = dowody 1d z tej samej chwili. Agent bez aktualnego dowodu musi
mieć adnotację.**

```bash
cd ~/Documents/Millosz/crypto_app
API=https://api.goatcash.app/v1
ID=$(curl -sS --max-time 30 "$API/market/overview" | jq -r '.items[]|select(.asset.symbol=="BTC")|.asset.id')
AS=$(curl -sS --max-time 30 "$API/assets/$ID/assessment")
curl -sS --max-time 30 "$API/assets/$ID/evidence?horizon=1d" | jq -r --argjson x "$AS" '
"dowody 1d: \([.items[]|"\(.agent.name)@\(.as_of)"]|join(" "))",
"ocena as_of: \($x.as_of)",
"dowody oceny = dowody 1d z tą samą chwilą: \(([.items[]|select(.as_of==$x.as_of)|.evidence_id]|sort) == ($x.evidence_ids|sort))",
"agenci bez dowodu z chwili oceny: \([.items[]|select(.as_of!=$x.as_of)|.agent.name]|join(", "))",
"brakujący w ocenie: \($x.missing_agents|join(", "))"'
```

Oczekiwany wynik:

- `dowody oceny = …: true`;
- lista „agenci bez dowodu z chwili oceny” równa liście „brakujący w ocenie” (obie zwykle
  puste).

Jeśli między odczytami minęła pełna godzina, powtórz krok.

**STOP: wklej wynik.**

**Krok 4. Ledger: rozliczanie `ml_forecaster` i ciągłość publikacji (otwarte z E8).**

```bash
cd ~/Documents/Millosz/crypto_app
API=https://api.goatcash.app/v1
curl -sS --max-time 30 "$API/agents/ml_forecaster/metrics" | jq -r '"ml_forecaster: live_all_hours.n=\(.live_all_hours.n) live.n=\(.live.n) nierozliczalne=\(.live_unsettleable) walk_forward.n=\(.walk_forward.n) brier=\(.walk_forward.brier) okres=\(.walk_forward_period)"'
ID=$(curl -sS --max-time 30 "$API/market/overview" | jq -r '.items[]|select(.asset.symbol=="BTC")|.asset.id')
curl -sS --max-time 30 "$API/assets/$ID/evidence?horizon=1d" | jq -r '.items[]|select(.agent.name=="ml_forecaster")|"ML BTC: \(.as_of) \(.model_version)"'
```

Oczekiwany wynik:

- `nierozliczalne=0`;
- `walk_forward.n=21320`, `brier=0.2514…`;
- `ML BTC:` z bieżącą pełną godziną i `abd4ae06f92a38d3`.

Po ≥ 1 h uruchom blok drugi raz: przy ciągłej publikacji `live_all_hours.n` rośnie o 20 na
każdą godzinę (20 par), a `nierozliczalne` zostaje 0. Od 04.12 ok. 15:10 UTC rozliczają się
już prognozy `abd4ae06`.

**STOP: wklej oba wyniki.**
