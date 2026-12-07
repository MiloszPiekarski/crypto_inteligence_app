# Bramka pracy G9p (E9, ścieżka pracy inżynierskiej): raport

- **Status:** ZALICZONA 04.12.2026; dowód odświeżony 05.12.2026 po #194 (poprawki trzeciego
  audytu E9; zmiany w `goatcash.fusion`). Dowód mixed [`G9p.passed.json`](G9p.passed.json):
  job „8 bramka G9p (ubuntu-latest)” w przebiegu `ci.yml` 47540268415 na `main` `e7046fe`
  (po #194) + zielony job `fusion-report` w przebiegu `ml-report.yml` 47540276714 na tym samym
  commicie (zgoda właściciela 05.12.2026: „daje zgody”; Actions w repozytorium publicznym,
  0 zł); `verify_mixed` z `scripts/gate_guard.py` na tym dowodzie i `origin/main`: `[]`.
  Poprzednie dowody: CI 47427158173 i `ml-report.yml` 47427204566 na `3c24c35` (po #183);
  CI 47360795939 i `ml-report.yml` 47365733941 na `fd9e0e8` (po #181); CI 47309957144
  i `ml-report.yml` 47310207631 na `6945762` (po #179).
- **PR-y etapu** (podział zaakceptowany 03.12.2026): #177 (moduł `fusion`, raport, job
  `fusion-report`, bramka; `8158a3e`), #178 (przypięcie parametrów, migracja 0007,
  `assessment.updated` v2, worker, API, konta bazy; `b76e11f`), PR 3 `claude/E9-domkniecie`
  (#179: poprawki audytu, G9p w `ci-ok`, dokumentacja zamknięcia; `6945762`), dowód #180
  (`37a5f39`), poprawki drugiego audytu #181 (`fd9e0e8`), dowód #182 (`9756756`), przegląd
  rynku bez skanu całej historii i limit czasu czytnika ocen #183 (`3c24c35`).
- **Kryteria (`testy.md`, sekcja 3a, wiersz G9p; ADR-0008):** matematyka fuzji zgodna
  z ręcznym przeliczeniem do 1e-9; właściwości (zgodni agenci → wynik po tej samej stronie,
  agent z wagą 0 bez wpływu, wynik w [0, 1]); tabela przypadków reguł oceny ryzyka 100%
  zgodna; brak dowodu agenta → ocena z adnotacją, nigdy z nieaktualnym dowodem; raport Brier
  fuzji vs najlepszy agent (reguła awaryjna, gdy fuzja gorsza); 0 szablonów z trybem
  rozkazującym albo słowami decyzyjnymi. Wymagania F-09, F-15, F-16 i F-37
  (`docs/wymagania.yaml`).
- **Definicja automatu:** [`gates/G9p.yaml`](../../gates/G9p.yaml), uruchomienie
  `make gate G=9p`; w CI job „8 bramka G9p” w `gate-next` od PR #177, w macierzy `gate`
  (`ci-ok`) od PR 3.
- **Wszystkie chwile w UTC** (decyzja właściciela P12).

## Dowód (G9p.passed.json)

| Część   | Przebieg                                                                                                          | Commit    | Wynik                                                                                                     |
| ------- | ----------------------------------------------------------------------------------------------------------------- | --------- | --------------------------------------------------------------------------------------------------------- |
| CI      | [`ci.yml` 47540268415](https://github.com/MiloszPiekarski/crypto_inteligence_app/actions/runs/47540268415)        | `e7046fe` | „8 bramka G9p (ubuntu-latest)” zielony (także macOS), `ci-ok` zielone                                     |
| staging | [`ml-report.yml` 47540276714](https://github.com/MiloszPiekarski/crypto_inteligence_app/actions/runs/47540276714) | `e7046fe` | job `fusion-report` zielony (63 min): raport kompletny (9 sekcji, zastrzeżenia P4 i P10), reguła awaryjna |

**Piąty przebieg (47540276714, 05.12.2026, kod po #194)**: nowsza migawka danych (granica
2026-12-05 00:00 UTC, o dzień dłuższa; 14 060 ocenianych wierszy zamiast 14 040), te same
wnioski: Brier fuzji 0,2507 wobec 0,2498 `baseline_freq`, reguła awaryjna; ECE fuzji 0,0272
(poprzednio 0,0280), pokrycie q05–q95 89,8% (89,9%), próg VaR 10,30% (10,31%), ML ECE
0,0322 (0,0321). Różnice wynikają z jednego dnia danych więcej, nie ze zmian kodu (#194 nie
zmienia liczb walk-forward na tych samych danych: etykieta z `outcome_up` = dawne
`ret > 0`); wersja parametrów `f-e1d63d6047e43472` różni się od przypiętej danymi i wersją
kodu, przypięcie `f-a5ec2c6470f1e695` bez zmian (decyzja właściciela 04.12.2026).
Sprawdzenie staging po wdrożeniu #194 (`deploy-staging` 47540268392 zielony; asystent z sesji
05.12.2026 ok. 17:12 UTC): `/v1/market/overview` 200 w 0,24–0,58 s (5 wywołań), 20 par
z oceną `as_of` 17:00 UTC i `disclaimer`; `/v1/assets/{id}/assessment` 200 w 0,24–0,79 s,
`missing_agents` puste. Punkt NIESPRAWDZONE z trzeciego audytu (czasy na staging) ✅.

**Czwarty przebieg (47427204566, 04.12.2026, kod po #183)**: ta sama migawka danych (artefakt
`ml-candles`, hash świec `fafb8520…5448`) i te same liczby co trzeci (Brier fuzji 0,2507
wobec 0,2498, reguła awaryjna, ECE fuzji 0,0280, pokrycie q05–q95 89,9%, progi VaR 10,31%
i JS 0,01440, ML N = 21 340, Brier 0,2514, ECE 0,0321); wersja parametrów
`f-7998675db45f7e22` różni się tylko wersją kodu, przypięcie bez zmian.

**Trzeci przebieg (47365733941, 04.12.2026, kod po drugim audycie)**: ta sama migawka danych
co drugi (granica 2026-12-04 00:00 UTC, hash świec `fafb8520…5448`) i te same liczby
(Brier fuzji 0,2507 wobec 0,2498, reguła awaryjna, ECE fuzji 0,0280, pokrycie q05–q95 89,9%,
progi VaR 10,31% i JS 0,01440, `wysokie` 25,9%, ML N = 21 340, Brier 0,2514, ECE 0,0321);
wersja parametrów `f-007051a68d4ec84b` różni się od `f-a629…` tylko wersją kodu
(`code_version`), przypięcie bez zmian (decyzja właściciela 04.12.2026).

**Drugi przebieg (04.12.2026, granica danych 2026-12-04 00:00 UTC, hash świec
`fafb8520…5448`; kod po poprawkach audytu) potwierdza pierwszy:** 21 340 wierszy poza
próbą, 14 040 ocenianych; w żadnym z 8 foldów żaden agent nie przekracza progu przewagi
(przewagi te same co niżej, do czwartego miejsca), Brier fuzji 0,2507 wobec 0,2498
`baseline_freq` → reguła awaryjna; ECE fuzji 0,0280; pinball kwantyli 0,00949 wobec 0,00967
klimatologii, pokrycie q05–q95 89,9%, q25–q75 50,9%; progi ryzyka VaR 10,31%, JS 0,01440;
poziomy `niskie` 66,0%, `podwyższone` 8,0%, `wysokie` 25,9%; ML w walk-forward N = 21 340,
Brier 0,2514, ECE 0,0321. Parametry produkcyjne z tego przebiegu (wersja
`f-a629f7c51d9f052d`) różnią się od przypiętych (`f-a5ec2c6470f1e695`, przebieg 47205605249)
tylko o dzień danych (ta sama metoda i agent, progi 10,31% wobec 10,30%, wagi kwantyli 98,4
i 98,2 wobec 98,3 i 98,1), więc **przypięcie zostaje bez zmian**. Najpierw była to
interpretacja asystenta (zapisana błędnie jako decyzja właściciela z 03.12.2026, drugi audyt
E9, D8); **decyzja właściciela 04.12.2026: „przypięcie zostaje”**. Ponowne przypięcie bez
zmiany wyniku tylko zmieniłoby wersję ocen na staging. Liczby w sekcji niżej pochodzą z pierwszego przebiegu (podstawa przypięcia).

## Wynik na danych staging (przebieg `ml-report.yml` 47205605249, job `fusion-report`)

Przebieg na `main` `8158a3e` (03.12.2026, zgoda właściciela: „tak na ml-report”), job
`fusion-report` 65 min (w tym walk-forward ML i agentów E7 na tej samej migawce świec), hash
świec `a7f02669…4b45`, granica danych 2026-12-03 00:00 UTC. Pełny raport (9 sekcji) w logu
i podsumowaniu joba; liczby niżej przepisane z raportu.

- **Dane:** 21 320 wierszy (aktyw, dzień o 00:00 UTC) z prognozami poza próbą, 20 par,
  2024-01-02 – 2026-12-02; agenci z `p_up`: `baseline_50`, `baseline_freq`, `historical`,
  `ml_forecaster`, `regime`, `trend`; z kwantylami: `historical`, `ml_forecaster`, `risk`.
  Rozgrzewka do 2025-01-01 00:00 UTC; ocenianych wierszy 14 020 w 8 foldach po 91 dni.
- **Wybór agentów (P1):** w żadnym foldzie żaden agent nie przekroczył progu przewagi 0,001
  nad `baseline_freq`. Przewaga (Brier `baseline_freq` − Brier agenta) w foldach: `regime`
  od −0,0001 do +0,0001, `trend` od −0,0006 do −0,0003, `ml_forecaster` od −0,0022 do
  −0,0013, `historical` od −0,0084 do −0,0068. Fuzja = sama kalibracja (częstość wzrostów
  z fragmentu kalibracji), najlepszy agent (P3) = `baseline_freq` w każdym foldzie.
- **Brier (sekcja 3 raportu, N = 14 020):** fuzja 0,2507, najlepszy agent (walk-forward)
  0,2498 → **reguła awaryjna: TAK**, ocena łączna = `baseline_freq`. Pozostali: `baseline_50`
  0,2500, `regime` 0,2499, `trend` 0,2503, `ml_forecaster` 0,2510, `historical` 0,2569.
  Przyczyna: stała kalibracji z ostatnich 20% dni jest gorszym oszacowaniem częstości
  wzrostów niż częstość z całej historii znanej w T.
- **Kalibracja oceny łącznej (fuzja):** ECE 0,0286 (≤ 0,05), log-loss 0,6946; 74,0% ocen
  w przedziale 45–55%. Liczby dotyczą fuzji; na żywo działa reguła awaryjna, więc ocena
  kierunku = `baseline_freq` (częstość wzrostów aktywa z historii, Brier 0,2498).
- **Kwantyle oceny:** pinball 0,00949 wobec 0,00967 klimatologii foldu (−1,9%); pokrycie
  q05–q95 89,9% (nominalnie 90%), q25–q75 50,9% (50%). Wagi 1/pinball: `historical` 0 we
  wszystkich foldach (nie lepszy od klimatologii), `ml_forecaster` i `risk` prawie równe
  (ok. 91–104).
- **Ocena ryzyka:** progi z rozgrzewki (2024-01-02 – 2025-01-01 00:00 UTC, 7300 wierszy,
  90. percentyl): VaR 95% 10,30%, niezgoda JS 0,01440 bitu. Poziomy: `niskie` 66,0%
  (średnie |r24| 2,53%), `podwyższone` 8,1% (3,50%), `wysokie` 25,9% (3,52%). Powody:
  `panika` 3553, `niezgoda_wysoka` 1229, `var_wysoki` 685, braki danych po 1. Reguły DQ
  w walk-forward nieocenione (historyczne statusy DQ nie są zapisane; sprawdza je tabela
  przypadków).
- **Niezgoda:** 14 019 ocen z co najmniej 2 agentami z `p_up`; średni rozrzut 3,63 pkt proc.,
  średnia JS 0,00547 bitu, powyżej progu 8,8%.
- **Parametry produkcyjne** (sekcja 8): wersja fuzji `f-a5ec2c6470f1e695`, metoda
  `best_agent`, najlepszy agent `baseline_freq`, wagi `{}`, progi jak wyżej, wagi kwantyli
  `ml_forecaster` 98,1 i `risk` 98,3; przypięte bez zmian w `fusion/config/params.json`
  (PR #178, decyzja właściciela 03.12.2026).
- **Zastrzeżenie P4:** hiperparametry modelu ML wybrano na tych samych foldach walidacji
  (siatka 8 kombinacji), z których pochodzą jego prognozy poza próbą, co lekko zawyża wyniki
  ML (zdanie w sekcjach 1 i 9 raportu od PR domknięcia; przebieg 47205605249 go jeszcze nie
  miał, drugi przebieg ma).
- **Model ML w walk-forward** (sekcja 9, blok `walk_forward` w
  `/v1/agents/ml_forecaster/metrics`, plik `agents/config/ml_walkforward.json`): N = 21 320,
  Brier 0,2514 (`baseline_freq` 0,2499), ECE 0,0327, pinball 0,00983, pokrycie q05–q95 90,2%,
  q25–q75 50,3%. Liczby nieco inne niż w raporcie G8p (zbiór zamknięty, N = 3640, Brier
  0,2497): tu połączona próba poza próbą od 2024 (P10).

**Wniosek (uczciwie):** łączenie agentów, z których żaden nie ma przewagi w kierunku 24 h,
nie tworzy przewagi; ocena łączna kierunku to częstość wzrostów z historii, a podpowiedź
mówi to użytkownikowi wprost („Żaden agent nie przewidywał kierunku w 24 h lepiej niż
częstość wzrostów z historii …”). Wartość dodana oceny E9 to opis ryzyka (poziom i powody),
zakres scenariuszy (kwantyle z pokryciem bliskim nominalnemu) i jawna niezgoda agentów.
Panika w 25% ocenianych dni (poziom `wysokie` w 26% ocen): definicja bez zmian (decyzja
właściciela po raporcie: zmiana po obejrzeniu wyników byłaby dopasowaniem reguły do danych,
na których raportujemy). Zastrzeżenie P4: hiperparametry ML wybrano na tych samych foldach
(8 kombinacji), co lekko zawyża wyniki ML.

## Decyzje właściciela 03.12.2026

Pełny zapis: karta E9 w `docs/dokumentacja/roadmapa.md`. Skrót: (P1) wejście fuzji: Brier
niższy od `baseline_freq` o ≥ 0,001 przy ≥ 30 wierszach, bez agenta = sama kalibracja;
(P2) rdzeń: regresja logistyczna na logitach bez wyrazu wolnego, wagi ≥ 0, kalibracja
izotoniczna na ostatnich 20% dni, właściwości na rdzeniu; (P3) najlepszy agent tą samą
regułą, bez agenta z przewagą = `baseline_freq`, fuzja „gorsza” = ściśle większy Brier;
(P4) job `fusion-report`, prognozy poza próbą, dowód mixed; (P5) reguły ryzyka i progi
z rozgrzewki; (P6) niezgoda i kwantyle; (P7) test słownikowy bez analizatora
morfologicznego; (P8) konta bazy z recenzentem; (P9) migracja 0007 i kontrakty v2;
(P10) blok `walk_forward` ML; (P11) audyt; (P12) wszystkie chwile w UTC. Po raporcie:
przypięcie bez zmian, reguła paniki bez zmian, migracja 0007 w dół na pustej tabeli.

## Co powstało (moduł `goatcash.fusion`, interfejs `goatcash.fusion.api`)

| Plik (`services/platform/src/goatcash/fusion/`) | Zawartość                                                                                                                                                                            |
| ----------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| `_impl/core.py`                                 | rdzeń (pula logarytmiczna, dopasowanie L-BFGS-B z wagami w [0; 10]), kalibracja izotoniczna, niezgoda (rozrzut, JS w bitach), dolna mediana ważona, korekta conformal                |
| `_impl/walkforward.py`                          | wiersze (aktyw, dzień) z rozliczeń Ledgera, reguły P1 i P3, foldy (rozgrzewka 365 dni, co 91 dni), 6 warstw ochrony, progi ryzyka, decyzja o regule awaryjnej, parametry produkcyjne |
| `_impl/risk.py`, `config/risk.yaml`             | reguły oceny ryzyka (wersja 1): 9 reguł, poziomy `niskie`, `podwyższone`, `wysokie` + powody                                                                                         |
| `_impl/language.py`                             | kontrola języka: słowa decyzyjne i porady, formy i końcówki trybu rozkazującego z wyjątkami, wykrzyknik                                                                              |
| `_impl/messages.py`, `config/messages.yaml`     | 16 szablonów (ostrzeżenia = kody reguł, podpowiedzi), informacja o braku porady, liczby po polsku, `conforms` (tekst z bazy = wypełniony szablon)                                    |
| `_impl/assessment.py`                           | `FusionParams` (wersja = skrót SHA-256 treści), ocena aktywa tylko z aktualnych dowodów, kierunek (`fusion` albo `best_agent`), kwantyle, ryzyko, komunikaty                         |
| `_impl/store.py`, `_impl/job.py`                | zapis oceny i `assessment.updated` v2 w jednej transakcji (outbox, idempotencja), odczyt dla API, zadanie oceny w workerze                                                           |
| `_impl/report.py`, `__main__.py`                | raport Markdown (9 sekcji, UTC), `python -m goatcash.fusion report` od świec (kod 1 przy niepełnym raporcie)                                                                         |
| `config/params.json`                            | przypięte parametry fuzji z przebiegu 47205605249                                                                                                                                    |

Poza modułem: migracja 0007 (`assessments` z parą, metodą, ryzykiem, komunikatami, niezgodą,
brakującymi agentami, wersjami i kluczem idempotencji), kontrakt `assessment.updated` v2
z przykładami, worker (`agents`: ocena po dowodach pary i chwili, status DQ z bazy,
przekaźnik outbox z `assessment.updated`), API (`/v1/assets/{id}/assessment`, skrót oceny
i `disclaimer` w `/v1/market/overview`, unieważnianie cache po `assessment.updated`, blok
`walk_forward` w `/v1/agents/ml_forecaster/metrics`), OpenAPI i klient TS, konta bazy
(`goatcash_worker`: INSERT na 19 kolumnach `assessments` i SELECT na `assessments`,
`dq_status`, `instruments`; `goatcash_api`: SELECT na `assessments`; niezależna recenzja
`docs/recenzje/E9-recenzja-konta-ocen.md`), job `fusion-report` w `ml-report.yml`,
`gates/G9p.yaml`, cele `make fusion-*-test`.

## Sprawdzenia (gates/G9p.yaml)

| Sprawdzenie         | Testy                                                         | Co dokładnie                                                                                                                                                                                                                                                                                                                                                                                                           |
| ------------------- | ------------------------------------------------------------- | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `fusion-math`       | `tests/fusion/test_fusion_math.py`                            | rdzeń w ułamkach dokładnych (`Fraction`) i `Decimal` (50 cyfr) do 1e-9; wagi vs `LogisticRegression` (scikit-learn) i warunki KKT (w ≥ 0); kalibracja vs `IsotonicRegression`; niezgoda vs `statistics.pstdev` i `scipy.spatial.distance.jensenshannon`; mediana ważona vs definicja; korekta conformal                                                                                                                |
| `fusion-properties` | `test_fusion_properties.py`                                   | Hypothesis: zgodni agenci → rdzeń po tej samej stronie 0,5; agent z wagą 0 bez wpływu (także w walk-forward); wynik w [0, 1] i niemalejący względem rdzenia                                                                                                                                                                                                                                                            |
| `risk-rules`        | `test_fusion_risk.py`                                         | tabela przypadków pisana ręcznie; wszystkie 320 kombinacji wejść vs reguły zapisane niezależnie w teście; granice progów (równy = nie powyżej); walidacja `risk.yaml`                                                                                                                                                                                                                                                  |
| `freshness`         | `test_fusion_assessment.py`, `test_fusion_store.py`           | brak dowodu agenta → ocena z adnotacją; dowód z innej chwili pomijany (Hypothesis: ocena z pełnej listy = ocena z samych aktualnych); informacja o braku porady w 100% ocen; ładunek zgodny ze schematem v2                                                                                                                                                                                                            |
| `templates`         | `test_fusion_messages.py`, `tests/api/test_api_assessment.py` | 0 szablonów ze słowami decyzyjnymi albo trybem rozkazującym (słownik testu niezależny od modułu); kontrola języka: przykłady złe wykryte (także znaki niewidoczne i obce litery), opisowe przepuszczone; baner = makiety E12a; API: `disclaimer` w 100% odpowiedzi z oceną, tekst z bazy tylko jako szablon z polami w ścisłym formacie, powody ryzyka = reguły z wagą i poziomem                                      |
| `walk-forward`      | `test_fusion_walkforward.py`                                  | osobny test każdej warstwy (wybór agentów, wagi, kalibracja, kwantyle, progi ryzyka, ocena dnia, parametry produkcyjne w granicy danych; atrapy zapisują wiersze uczące, „wyrocznia” zna wynik od dnia T); reguły P1 i P3 z granicami; reguła awaryjna (`decide`, `best_p` agenta foldu); CQR, klimatologia i wagi kwantyli liczone w teście                                                                           |
| `report`            | `test_fusion_report.py`                                       | 9 sekcji, decyzja zgodna z liczbami, chwile w UTC, usunięcie sekcji wykryte; metryki = Ledger E7; blok ML; CLI od świec: ML tylko poza próbą                                                                                                                                                                                                                                                                           |
| `assessment-db`     | `tests/agents/test_agent_assessment_db.py`                    | Postgres z Timescale (testcontainers): worker kontem `goatcash_worker` z prawdziwego skryptu, `assessment.updated` v2 zgodne ze schematem, idempotencja, ocena wskazuje tylko dowody ze swojej chwili, najgorszy status DQ z bazy, odczyt API = zdarzenie, przypięte parametry produkcyjne do kontroli API, błąd oceny nie blokuje dowodów, połączenia oceny odtwarzane po zerwaniu; na macOS pominięte (brak Dockera) |

Testy poza bramką (w `ci-ok`): migracja 0007 (`tests/migrations/test_migration_0007.py`),
kontrakt (`test_event_schemas.py`), Schemathesis z `/assessment`, cache, konta bazy
(`test_api_role_script.py`, `test_writer_role_script.py`), worker (`test_worker_cli.py`).

## Mutacje

Zestaw budującego (nie niezależny): PR #177 **48 z 48 wykrytych** (po poprawce testu logitu:
M02 przeżyła pierwszy przebieg), PR #178 **19 z 19** (filtr przyszłego `as_of`, kontrola
szablonów, pomijanie złego wiersza, odporność przeglądu, `disclaimer` w ocenie i przeglądzie,
cache, identyfikatory dowodów przy duplikacie, CHECK kwantyli i migracja w dół,
`source_agent`, publikacja `assessment.updated`, najgorszy status DQ, blok ML, uprawnienia
kont); recenzent kont: 16 własnych. Kod 5 pytest („brak testów”) nie był liczony jako
wykrycie. Niezależny zestaw audytora (68 mutacji) i mutacje po poprawkach: sekcja „Audyt E9”.

## Audyt E9 (04.12.2026)

Niezależny audyt (osobny agent bez kontekstu budowy, decyzja P11) na `main` `b76e11f`; pełny
raport: [`docs/recenzje/E9-audyt.md`](../recenzje/E9-audyt.md). Werdykt **DO POPRAWY**:
kryteria G9p spełnione, liczby raportu i przypięte parametry poprawne (porównane z logiem
przebiegu 47205605249), ale część warstw walk-forward i definicji wejść ryzyka bez testu,
który pada po ich osłabieniu (68 mutacji audytora: 48 z 66 nierównoważnych wykrytych), oraz
luki w kontroli prezentacji. Właściciel 04.12.2026: „nie pytaj tylko rób”; wszystko
poprawione w PR domknięcia.

| Ustalenie                                                          | Co zrobiono                                                                                                                                                                                                                                                                                                                                                                                                                                                         | Test, który bez poprawki pada (mutacja audytora albo nowa)                                                                                                                                                                                                                                               |
| ------------------------------------------------------------------ | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| P1a parametry produkcyjne w chwili granicy danych                  | test: `production` = `fit_at(wiersze, until)`, liczba wierszy części uczącej liczona w teście, chwila późniejsza niż ostatni fold                                                                                                                                                                                                                                                                                                                                   | `test_production_params_fitted_at_data_cutoff` (M21)                                                                                                                                                                                                                                                     |
| P1b `best_p` z agenta P3 foldu                                     | dane, w których P3 wybiera agenta innego niż `baseline_freq`; Brier decyzji z `row.p[najlepszy agent foldu]` liczony w teście                                                                                                                                                                                                                                                                                                                                       | `test_best_p_is_forecast_of_fold_best_agent` (M22)                                                                                                                                                                                                                                                       |
| P1c waga 0 kwantyli agenta nie lepszego od klimatologii            | agent „dobry” i „zły” (klimatologia przesunięta), pinball i klimatologia liczone w teście                                                                                                                                                                                                                                                                                                                                                                           | `test_quantile_weight_zero_when_not_better_than_climatology` (M17)                                                                                                                                                                                                                                       |
| P1d, P1e korekta conformal na kwantylach oceny, α 0,5 i 0,1        | statystyka pozycyjna liczona pętlą na 9 wierszach, klimatologia celowo inna niż kwantyle agenta                                                                                                                                                                                                                                                                                                                                                                     | `test_conformal_offsets_by_hand_on_assessment_quantiles` (M64, M65)                                                                                                                                                                                                                                      |
| P1f poziomy klimatologii; ⌈20%⌉ dni kalibracji                     | percentyl liczony pętlą na poziomach kontraktu; 251 dni → 51 dni kalibracji                                                                                                                                                                                                                                                                                                                                                                                         | `test_climatology_levels_are_contract_quantiles` (M24), `test_split_known_calibration_days_round_up` (M67)                                                                                                                                                                                               |
| P2 definicje wejść ryzyka (VaR, niezgoda) na żywo i w walk-forward | jedna definicja w kodzie (`risk_var`: −q05 agenta Ryzyko; `agents_disagreement`: bez punktów odniesienia), używana przez ocenę na żywo i progi z rozgrzewki; testy z wartościami liczonymi w teście i test zgodności obu dróg                                                                                                                                                                                                                                       | `test_live_var_is_minus_q05_of_risk_agent` (M28), `test_live_disagreement_ignores_baselines_and_matches_walk_forward` (M29, M66), `test_row_disagreement_ignores_baselines_by_hand`                                                                                                                      |
| D1 błąd oceny nie blokuje workera; zerwane połączenia oceny        | test na Postgresie z zapisem rzucającym wyjątek (dowody wszystkich par zapisane, błędy policzone); połączenia zadania oceny (zapis i status DQ) odtwarzane po `OperationalError`/`InterfaceError` z jednym ponowieniem (`Reconnecting`; zapis idempotentny, więc ponowienie nie dubluje)                                                                                                                                                                            | `test_assessment_error_does_not_block_worker` (M52), `test_assessment_connections_recover_after_disconnect` (`pg_terminate_backend`; mutacja: bez odtwarzania)                                                                                                                                           |
| D2 powody ryzyka z bazy                                            | API pokazuje ocenę tylko, gdy każdy powód jest regułą `risk.yaml` z jej wagą, ma ostrzeżenie o tym samym kodzie (i odwrotnie), powody się nie powtarzają, a poziom = `level_of(powody)`; opis powodu tylko z komunikatu                                                                                                                                                                                                                                             | `test_risk_from_database_must_follow_rules` (6 przypadków: obcy kod, zły poziom, zła waga, ostrzeżenie bez powodu, powód bez ostrzeżenia, powtórzenie; M51 i 4 nowe mutacje)                                                                                                                             |
| D3 kontrola języka                                                 | listy rozszerzone (zakup, dokup, odsprzeda, wyprzeda, nabyć, pozbyć, wyjść, shortować, buy, sell, hold; bądź, miej, zwróć, zmień, zostaw, patrz, licz, skup, przyjrzyj …; końcówki -yj), znaki niewidoczne (Unicode Cf) zgłaszane i usuwane przed analizą, litery spoza alfabetu zgłaszane; pola szablonów w ścisłym formacie (`FIELD_PATTERNS`: symbol, nazwy agentów, liczby), pole bez formatu odrzucane przy wczytaniu; ograniczenie opisane dokładnie w module | wszystkie przykłady audytu w `test_language_control_detects_decisions_and_imperatives` (M38 „Sprzedać teraz.”), `test_invisible_and_foreign_characters_flagged_and_stripped`, przypadki pól w `test_message_from_database_must_be_rendered_template`, `test_loading_rejects_field_without_strict_format` |
| D4 zastrzeżenia P4 i P10                                           | zdanie P4 w sekcji 1 i 9 raportu, zdanie P10 w sekcji 9 (stałe w `report.py`) i w tym raporcie                                                                                                                                                                                                                                                                                                                                                                      | `test_report_states_p4_and_p10_caveats` (mutacja: zdanie usunięte z sekcji 1)                                                                                                                                                                                                                            |
| D5 granice                                                         | testy: przewaga równa progowi wchodzi; 45% i 55% to „blisko rzutu monetą”; `p_up` 1,5, −0,1, NaN, ∞ odrzucone; migracja w dół przywraca `p_up NOT NULL` i usuwa ograniczenia i indeks 0007; status DQ pary dla ok + stale, degraded + stale, ok + degraded, stale + down                                                                                                                                                                                            | `test_rule_p1_advantage_exactly_at_margin_is_selected` (M09), `test_coin_flip_hint_on_closed_interval` (M32), `test_p_up_outside_unit_interval_rejected` (M68), test migracji 0007 (M56), `test_pair_dq_status_is_worst_of_exchanges` (M54)                                                              |
| D6 dokumentacja i powtarzalność                                    | stan staging po PR #178 (sekcja niżej, `stan-pracy.md`), komentarz czasu joba (65 min), wersja uv przypięta w jobach `ml-report` i `fusion-report` (0.13.9, jak obraz) z testem                                                                                                                                                                                                                                                                                     | `test_report_jobs_pin_uv_version` (mutacja: bez `version`)                                                                                                                                                                                                                                               |
| uwaga: kwantyle na żywo                                            | zapis niżej („Uproszczenia”): przy wagach 98,3 (`risk`) i 98,1 (`ml_forecaster`) dolna mediana ważona dwóch agentów wybiera agenta o większej wadze, więc kwantyle oceny = kwantyle agenta Ryzyko + korekta conformal (ML tylko bez dowodu Ryzyka)                                                                                                                                                                                                                  | –                                                                                                                                                                                                                                                                                                        |
| uwaga: test bazy tylko metodą `fusion`                             | test workera kontem `goatcash_worker` z przypiętymi parametrami produkcyjnymi (`best_agent`, `baseline_freq`) aż do kontroli w API                                                                                                                                                                                                                                                                                                                                  | `test_pinned_production_params_end_to_end`                                                                                                                                                                                                                                                               |
| uwaga: ECE sekcji 4 dotyczy fuzji                                  | opis w „Wyniku” wyżej: ECE 0,0286 to fuzja (nieużywana na żywo); na żywo ocena = `baseline_freq`, którego kalibracja to częstość wzrostów z historii                                                                                                                                                                                                                                                                                                                | –                                                                                                                                                                                                                                                                                                        |
| uwaga: status DQ z chwili przetwarzania                            | zapis w „Uproszczeniach”: ocena zaległej godziny (po restarcie workera) dostaje status DQ z chwili przetwarzania                                                                                                                                                                                                                                                                                                                                                    | –                                                                                                                                                                                                                                                                                                        |

### Mutacje po poprawkach (04.12.2026)

Każda mutacja: jedna zmiana, zestaw testów modułu (szybki: `tests/fusion` i
`tests/api/test_api_assessment.py`; bazy: `-m db test_agent_assessment_db.py`; migracji:
`-m migration test_migration_0007.py`; workflow: `scripts/tests/test_workflows.py`),
przywrócenie sprawdzone SHA-256; kod 5 („brak testów”) nie wystąpił. **30 mutacji: 29
wykrytych, 1 równoważna.** Wszystkie 18 przeżywających mutacji audytora (M09, M17, M21, M22,
M24, M28, M29, M32, M38, M51, M52, M54, M56, M64, M65, M66, M67, M68) są wykrywane; nowe
mutacje poprawek: znak niewidoczny bez zgłoszenia i bez usunięcia, bez kontroli liter, pola
szablonów bez formatu, kontrola poziomu, wagi, ostrzeżeń i powtórzeń w API wyłączona,
odtwarzanie połączenia wyłączone, zastrzeżenie P4 usunięte, uv bez wersji (11 wykrytych).
Równoważna: tekst powodu z wartością zastępczą („Kup teraz”) zamiast komunikatu, bo po
kontroli D2 każdy powód ma komunikat o tym samym kodzie (gałąź nieosiągalna).

## Drugi audyt E9 (04.12.2026)

Drugi niezależny audyt (prośba właściciela 04.12.2026, osobny agent bez kontekstu budowy i bez
wniosków budującego) na `main` `37a5f39`; pełny raport:
[`docs/recenzje/E9-audyt-2.md`](../recenzje/E9-audyt-2.md). Werdykt **DO POPRAWY**: G9p zostaje
zaliczona (kryteria, matematyka do ok. 1e-10, przypięcie i dowód sprawdzone), ale 54 mutacje
audytora: 46 wykrytych, 7 nierównoważnych przeżyło (raport bramki podawał „29 z 30” –
trzecia powtórka lekcji o mutacjach budującego). Ustalenia przedstawione właścicielowi przed
poprawkami; **decyzja właściciela 04.12.2026: „akceptuję wszystko według rekomendacji,
przypięcie zostaje”**. Poprawki w PR `claude/E9-poprawki-audytu-2`.

| Ustalenie                                                                | Co zrobiono                                                                                                                                                                                                                                                                                                                                                                                              | Test, który bez poprawki pada (mutacja)                                                                                                                                                                                     |
| ------------------------------------------------------------------------ | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| P1 wybór najnowszej oceny bez testu, stara ocena pokazywana jako bieżąca | test na Postgresie: dwie oceny ETH zapisane w kolejności T, T − 1 h, odczyt zwraca T (także `latest_all`); API pokazuje tylko ocenę aktualną: `as_of` nie starsze niż 2 h względem zegara aplikacji (decyzja właściciela), inaczej 404 „Brak aktualnej oceny …” i null w przeglądzie; zegar w `create_app` (testy podają stały)                                                                          | `test_reader_returns_newest_assessment_regardless_of_insert_order` (A46), `test_only_current_assessment_is_shown` (0 s i 2 h pokazana, 2 h + 1 s i doba nie; mutacje: bez kontroli wieku, próg 24 h, przegląd bez kontroli) |
| D1 okno rozszerzające (P4)                                               | test na 600 dniach: każdy fold i parametry produkcyjne dopasowane na wszystkich wierszach znanych w T od pierwszego dnia, liczba wierszy rośnie                                                                                                                                                                                                                                                          | `test_expanding_window_every_fold_learns_from_first_day` (A49: okno przesuwne 365 dni)                                                                                                                                      |
| D2 Brier P1 na wspólnych wierszach                                       | dane z wierszami tylko `baseline_freq` (z bardzo złą prognozą); wzorzec liczony w teście; na wszystkich wierszach agent dostałby fałszywą przewagę                                                                                                                                                                                                                                                       | `test_rule_p1_brier_on_common_rows_only` (A37)                                                                                                                                                                              |
| D3 kierunek fuzji bez ważonego agenta w walk-forward                     | `Fitted` z wagą `trend`, wiersz bez `trend`: kierunek None, wiersz poza decyzją                                                                                                                                                                                                                                                                                                                          | `test_walk_forward_direction_none_without_weighted_agent` (A44)                                                                                                                                                             |
| D4 tabela poziomów ryzyka w raporcie                                     | N, udział, średnie \|r24\| i najniższy r24 liczone w teście z ocen walk-forward                                                                                                                                                                                                                                                                                                                          | `test_risk_level_table_values_by_hand` (A47: zwrot ze znakiem)                                                                                                                                                              |
| D5 kontrola języka bez polskich znaków i NFD                             | normalizacja NFC, zgłaszanie znaków łączących (kategoria M), każdy wyraz porównywany z listami także po usunięciu polskich znaków (moduł i niezależny słownik testu); przykłady: „Sprawdz”, „Badz ostrozny”, „Zwroc uwage”, NFD „Sprawdź” i „Należy”, „Zamknąć teraz.”, „Wejsc”; szablon z „sprawdz wyniki” odrzucany przy wczytaniu; ograniczenie dopisane w module („rzuć”, „odpuść”, „K u p”, „stop”) | `test_language_control_detects_decisions_and_imperatives` (A14, mutacje: bez porównania bez znaków, bez NFC), `test_template_without_polish_characters_rejected` (A12)                                                      |
| D6 stan staging                                                          | sprawdzenie właściciela 04.12.2026 ok. 13:10 UTC (sekcja „Stan na staging”): oceny co godzinę, 75% `wysokie` = panika                                                                                                                                                                                                                                                                                    | dokumentacja; dowód: wyniki komend                                                                                                                                                                                          |
| D7 nieaktualne opisy, test uv                                            | docstring Schemathesis (ocena w teście, nie 501); test: wersja uv w jobach `ml-report` i `fusion-report` = wersja w `services/platform/Dockerfile`; jedna lista Dependabota w `stan-pracy.md` (#150 = 4.34.2; #144, #147, #151 scalone)                                                                                                                                                                  | `test_report_jobs_pin_uv_version` (mutacja: uv w obrazie 0.13.12)                                                                                                                                                           |
| D8 przypięcie po drugim przebiegu                                        | **decyzja właściciela 04.12.2026**: przypięcie z przebiegu 47205605249 (`f-a5ec2c6470f1e695`) zostaje (wcześniej zapisane jako decyzja z 03.12, co było interpretacją asystenta)                                                                                                                                                                                                                         | –                                                                                                                                                                                                                           |
| D9 nazwy agentów i adnotacje                                             | API sprawdza, że adnotacje „Ocena bez agenta …” = dokładnie `missing_agents`; nazwy agentów w podpowiedziach (`historical` zamiast „Historyczny”): **ścieżka E12b** (karta E12, mapowanie nazw na etykiety interfejsu; zmiana szablonów teraz podbiłaby ich wersję i ukryła zapisane oceny)                                                                                                              | `test_risk_from_database_must_follow_rules[brak_adnotacji]`, `[adnotacja_bez_braku]` (mutacja: bez kontroli adnotacji)                                                                                                      |

### Mutacje po poprawkach drugiego audytu (04.12.2026)

**14 mutacji, 14 wykrytych** (kod 5 nie wystąpił; przywrócenie sprawdzone SHA-256): 7
przeżywających mutacji audytora (A12, A14, A37, A44, A46, A47, A49) i 7 nowych (kontrola
wieku wyłączona, próg 24 h, przegląd bez kontroli wieku, bez kontroli adnotacji, bez
porównania bez polskich znaków, bez normalizacji NFC – wykryta dopiero po dodaniu przykładu
„Należy” w NFD, uv w obrazie inny niż w workflow). A30 (VaR jako abs(q05)) audytor uznał za
praktycznie równoważną (q05 agenta Ryzyko jest ujemne), bez zmiany. Zastrzeżenie (lekcja E7,
E8, E9): to dalej zestaw budującego, nie dowód pełnego pokrycia.

## Trzeci audyt E9 (05.12.2026)

Trzeci niezależny audyt (prośba właściciela 05.12.2026: „chcę porządnego i sprawdzenia całego
E9. Nie zakładaj, że jest dobrze”; osobny agent bez kontekstu budowy) na `main` `2902b1a`;
pełny raport: [`docs/recenzje/E9-audyt-3.md`](../recenzje/E9-audyt-3.md). Werdykt **DO
POPRAWY, G9p zostaje zaliczona**: kryteria, matematyka (do 1,4e-10), dowód i przypięcie
sprawdzone; 1 poważne ustalenie (P1) i 7 drobnych (D1–D7), 86 mutacji audytora: 73 z 83
nierównoważnych wykrytych (10 przeżyło). Właściciel dał zgodę z góry („daje zgody”); decyzje
poprawek (zakres oczekiwanych agentów, wariant dolnej granicy czytnika, termin przeglądu 10 s)
podjął zlecający według rekomendacji audytu. Poprawki w PR `claude/E9-poprawki-audytu-3`.
**Liczby raportu fuzji i przypięte parametry (`params.json`) bez zmian**: etykieta wiersza
walk-forward z Ledgera (`outcome_up`) jest identyczna z dotychczasową (`zwrot > 0`) dla
wszystkich danych, a pozostałe zmiany dotyczą oceny na żywo, API i testów.

| Ustalenie                                                                           | Co zmienione (plik)                                                                                                                                                                                                                                                                                                                                                                                                         | Test, który bez poprawki pada (mutacja)                                                                                                                                                                                                                                                                                                                                                         |
| ----------------------------------------------------------------------------------- | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| P1 agent wyłączony przy starcie bez adnotacji; brak testu dla ≥ 2 brakujących       | `AgentSet.expected()` (`agents/_impl/registry.py`): aktywni w kolejności rejestru + wyłączeni posortowani; `assessment_job` (`agents/__main__.py`) dostaje `AgentSet` i sam liczy `expected_agents` (konstrukcja bez połączenia z bazą); test bazy workera z tą samą listą                                                                                                                                                  | `test_expected_agents_include_agents_disabled_at_start`, `test_assessment_job_expects_disabled_agents`, `test_worker_passes_agent_set_to_assessment_job`, `test_assessment_with_disabled_ml_agent_has_annotation` (`missing_agents == ('ml_forecaster',)`), `test_two_missing_agents_two_annotations_and_api_shows_assessment` (A05, B02, mutacje: tylko aktywni, `expected()` bez wyłączonych) |
| D1 korekta conformal na żywo bez testu                                              | tylko test                                                                                                                                                                                                                                                                                                                                                                                                                  | `test_live_quantiles_are_weighted_median_plus_conformal_offsets_by_hand` (mediana ważona trzech agentów, ujemna korekta q25–q75 odwraca q25 i q75, sortowanie; klimatologia z korektą) (A06)                                                                                                                                                                                                    |
| D2 czytnik ocen bez dolnej granicy czasu                                            | `fusion/_impl/store.py`: `latest`/`latest_all(…, since=…)` (wymagany argument), zapytanie po aktywach z podzapytaniem `LATERAL … ORDER BY as_of DESC, assessment_id DESC LIMIT 1` i `as_of >= since` (indeks `assessments_asset_as_of`); API podaje `since = zegar − 2 h` (`MAX_AGE`), kontrola `is_current` zostaje; czytnik w pamięci z tym samym filtrem                                                                 | `test_fusion_reader_db.py` (w `make fusion-db-test`): plan na roku ocen 20 par co godzinę (175 200 wierszy) czyta 42 wiersze ocen, tylko `Index Scan`; wartości (ocena starsza niż `since` niewidoczna, ocena z przyszłości pomijana) (mutacje: bez `since`, stare zapytanie)                                                                                                                   |
| D3 błędna diagnoza „czytnik ocen bez limitu”; przegląd bez terminu całego wywołania | sprostowanie w tym raporcie („Stan na staging”), `stan-pracy.md`, `lekcje.md`, docstringach `store.py` i testu bazy; `PostgresReader.overview()` (`marketdata/_impl/read.py`): wspólny termin 10 s, każde zapytanie z `statement_timeout` = pozostały czas (najwyżej 5 s, zmiana i powrót pod blokadą czytnika), po terminie `QueryCanceled` (503 w API)                                                                    | `test_overview_has_common_deadline`, `test_overview_deadline_gives_503`, `test_overview_restores_query_limit_after_shortened_queries` (`make api-db-test`; mutacje: bez terminu, bez skrócenia limitu, bez powrotu do 5 s)                                                                                                                                                                      |
| D4 czytnik ocen bez `connect_timeout`                                               | `connect_timeout=5` w `PostgresAssessmentReader.from_url`                                                                                                                                                                                                                                                                                                                                                                   | `test_assessment_reader_connection_options` (mutacja: bez `connect_timeout`)                                                                                                                                                                                                                                                                                                                    |
| D5 kontrola języka: „Kup” + U+0301, „Ⓚup”                                           | `fusion/_impl/language.py`: wyrazy i litery po NFKC (znaki Cf usuwane przed normalizacją), litery spoza alfabetu przed normalizacją i po niej; symbol So dający literę wykrywany przez NFKC jako część słowa (pierwsza wersja zgłaszała każdy taki symbol i blokowała teksty panelu E12b: „™”, „ⓘ”; Playwright w CI #194 to wykrył); opis w module i `metody.md` (sekcja 6)                                                 | przypadki w `test_language_control_detects_decisions_and_imperatives`, `test_language_control_normalizes_nfkc_and_flags_letter_symbols` (mutacje: NFC zamiast NFKC, litery tylko przed normalizacją; „™” i „ⓘ” przechodzą)                                                                                                                                                                      |
| D6 W17 zwrot 0                                                                      | `walkforward.py`: etykieta wiersza = `outcome_up` z Ledgera                                                                                                                                                                                                                                                                                                                                                                 | `test_row_label_is_ledger_outcome_also_for_zero_return` (W17)                                                                                                                                                                                                                                                                                                                                   |
| D6 W18 brak prognozy najlepszego agenta                                             | tylko test                                                                                                                                                                                                                                                                                                                                                                                                                  | `test_row_without_fold_best_agent_has_no_best_p` (W18)                                                                                                                                                                                                                                                                                                                                          |
| D6 B01 DQ w walk-forward                                                            | tylko test (zapis: wejście DQ „ok”, bez powodów DQ)                                                                                                                                                                                                                                                                                                                                                                         | `test_walk_forward_risk_has_no_dq_reasons` (B01)                                                                                                                                                                                                                                                                                                                                                |
| D6 B05 punkty odniesienia jako kandydaci                                            | tylko test                                                                                                                                                                                                                                                                                                                                                                                                                  | `test_baselines_are_never_fusion_candidates` (`baseline_50` bije `baseline_freq` o 0,56) (B05)                                                                                                                                                                                                                                                                                                  |
| D6 L11 końcówka -aj                                                                 | tylko test („Uciekaj”, „Sprawdzaj”)                                                                                                                                                                                                                                                                                                                                                                                         | `test_language_control_detects_decisions_and_imperatives` (L11)                                                                                                                                                                                                                                                                                                                                 |
| D6 S04 dwie wersje fuzji z tą samą chwilą                                           | rozstrzygnięcie bez zmian (`assessment_id DESC`: kolumna IDENTITY, rosnąca z kolejnością zapisu), opisane w zapytaniu                                                                                                                                                                                                                                                                                                       | `test_reader_values_with_lower_time_bound` (`f-nowa` zapisana później wygrywa) (S04)                                                                                                                                                                                                                                                                                                            |
| D6 G04 CHECK kwantyli                                                               | migracja 0007 bez zmian: CHECK obejmuje wszystkie 5 kluczy (`?&`), brakowało testu                                                                                                                                                                                                                                                                                                                                          | `test_0007_up_constraints_down_and_refusals`: kwantyle bez każdego z kluczy po kolei odrzucone, komplet przyjęty (G04, mutacja: CHECK bez `q25`)                                                                                                                                                                                                                                                |
| D7 nadinterpretacja, daty #150                                                      | `metody.md`: „`niskie` wyraźnie niżej, `podwyższone` i `wysokie` praktycznie równe”; `stan-pracy.md`: #150 od 08.12.2026 w obu miejscach                                                                                                                                                                                                                                                                                    | –                                                                                                                                                                                                                                                                                                                                                                                               |
| O1, O2                                                                              | `stan-pracy.md`, E9: do obserwacji (niezgoda na żywo częstsza, jakość ML na żywo)                                                                                                                                                                                                                                                                                                                                           | –                                                                                                                                                                                                                                                                                                                                                                                               |
| O3                                                                                  | karta E12 (`roadmapa.md`, „Przekazane z E9”): procenty i kwantyle to zwroty logarytmiczne; zrealizowane w E12b #201 (decyzja D13: `simple_return`/`simple_loss` w `fusion/_impl/assessment.py`, komunikaty w zwrocie prostym, reguły i kwantyle API w logarytmicznym; test `test_messages_show_simple_returns_not_log_returns`); liczby walk-forward bez zmian, dowód G9p ważny (`verify_mixed` na `main` 05.12.2026: `[]`) | –                                                                                                                                                                                                                                                                                                                                                                                               |

### Mutacje po poprawkach trzeciego audytu (05.12.2026)

Każda mutacja: jedna zmiana, zestaw testów modułu, kod wyjścia pytest 1 = wykryta (kod 5 nie
wystąpił), przywrócenie sprawdzone SHA-256. **23 mutacje: 22 wykryte, 1 równoważna.**
Wszystkie 10 przeżywających mutacji audytora (W17, W18, A05, A06, L11, S04, G04, B01, B02,
B05) są wykrywane, B02 w wersji na nowym kodzie (pusta lista oczekiwanych i lista samych
aktywnych). Nowe: `expected()` bez wyłączonych; NFC zamiast NFKC, litery obce tylko przed
normalizacją, bez symboli So (dwie z nich przeżyły pierwszy przebieg i są wykrywane po
dopisaniu `test_language_control_normalizes_nfkc_and_flags_letter_symbols`); bez `since`,
stare zapytanie; bez `connect_timeout`; przegląd bez terminu, bez skrócenia limitu, bez
powrotu do 5 s (ta przeżyła pierwszy przebieg: po `QueryCanceled` połączenie jest i tak
odtwarzane; wykrywa ją test przeglądu ze skróconym limitem, który kończy się w terminie);
CHECK bez `q25`. Równoważna: stare zapytanie `DISTINCT ON` z samą dolną granicą `since`
(wariant poprawki proponowany przez audytora; plan także czyta kilkadziesiąt wierszy ocen
przez indeks). Zastrzeżenie (lekcje E7–E9): to dalej zestaw budującego, nie dowód pełnego
pokrycia.

## Stan na staging

- **PR #177** (`8158a3e`): CI 47199899583 i `deploy-staging` 47199900201 zielone (moduł
  `fusion` w obrazie, bez zmian w działaniu staging).
- **PR #178** (`b76e11f`, scalony 04.12.2026 00:01 UTC): CI 47232633111 zielone (`ci-ok`;
  G9p w `gate-next`: Ubuntu 8 PASS + brak raportu, macOS 7 PASS + 1 SKIP + brak raportu),
  `deploy-staging` 47232633187 zielone (00:43 UTC): obraz `sha-b76e11f…`, migracje (0007:
  wniosek z kroku kont, który nadał uprawnienia do kolumn dodanych w 0007; log nie wypisuje
  wersji Alembica), skrypty kont `goatcash_api`, `goatcash_ingest` i `goatcash_worker`
  „gotowe” (asercje uprawnień przeszły), worker, api i ingest `Healthy`, test dymny
  i test dymny z internetu OK.
- **Oceny przez publiczne API** (sprawdzenie właściciela 04.12.2026 ok. 09:10 UTC, komendy
  `curl` + `jq` od asystenta): `/v1/market/overview` ma 20 par, wszystkie z oceną z tej samej
  chwili (`as_of` 2026-12-04T09:00:00Z), `disclaimer` „To nie jest porada inwestycyjna. …”,
  poziomy ryzyka: 5 `niskie`, 15 `wysokie`; `/v1/assets/{BTC}/assessment`: metoda
  `best_agent`, `source_agent` `baseline_freq`, `p_up` 0,519, wersja fuzji
  `f-a5ec2c6470f1e695`, 7 dowodów, brak brakujących agentów, kwantyle q05 −8,5% i q95 +8,7%,
  poziom `niskie` bez powodów (VaR 8,5% poniżej progu 10,3%), trzy podpowiedzi opisowe
  (metoda: częstość wzrostów; „blisko rzutu monetą” przy 52%; zakres scenariuszy),
  `disclaimer`; `/v1/agents/ml_forecaster/metrics`: blok `walk_forward` = przypięty
  (N 21 320, Brier 0,2514, ECE 0,0327).
- **Rozliczenie prognoz `ml_forecaster` w Ledgerze** (otwarte z E8, ta sama komenda):
  `live_all_hours.n` = 160, `live.n` (00:00 UTC) = 20, `live_unsettleable` = 0, czyli Ledger
  rozlicza prognozy modelu na żywo. Rozliczone prognozy pochodzą jeszcze z artefaktu
  `200e2fe1ac3240eb` (dowody od 02.12.2026 23:00 UTC); prognozy przypiętego teraz
  `abd4ae06f92a38d3` rozliczają się od 04.12.2026 ok. 15:10 UTC (ta sama droga, bez osobnego
  sprawdzenia).
- **Drugie sprawdzenie właściciela** (04.12.2026 ok. 13:10 UTC, komendy z drugiego audytu E9):
  przegląd rynku: 20 par z oceną, jedno `as_of` 2026-12-04T13:00:00Z = bieżąca pełna godzina
  (w pierwszym sprawdzeniu 09:00 UTC, więc oceny przesuwają się co godzinę), `disclaimer`
  „To nie jest porada inwestycyjna. …”, `best_agent` = 20, poziomy: 5 `niskie`, 15 `wysokie`,
  reżimy: `crisis` 15, `high_volatility` 4, `range` 1. **Każda z 15 ocen `wysokie` ma jedyny
  powód `panika`** (reżim `crisis` agenta Reżim), więc 75% wobec 26% w walk-forward to obecny
  stan rynku według agenta Reżim, nie błąd reguł. Ocena każdej pary: `best_agent/baseline_freq`,
  `f-a5ec2c6470f1e695`, 7 dowodów, brak brakujących agentów, adnotacje zgodne, `disclaimer`
  w 20/20. BTC: dowody oceny = dowody 1d z tej samej chwili (7 agentów, 13:00 UTC). Ledger:
  `live_all_hours.n` 240 (o 80 więcej niż ok. 09:10 UTC, czyli 20 par × 4 godziny bez luki),
  `live.n` 20, 0 nierozliczalnych; dowód ML BTC z 13:00 UTC z artefaktu `abd4ae06f92a38d3`.
  Obserwacja: pierwsze wywołanie `/v1/market/overview` w tej serii przekroczyło limit 30 s
  (`curl` kod 28), kolejne odpowiadały od razu; przyczyna wyjaśniona niżej („Opóźnienia API
  na początku godziny”), bez wpływu na G9p.
- **Opóźnienia API na początku godziny** (pomiary właściciela 04.12.2026): o 16:05 UTC
  przegląd rynku przerwany po 60 s (dwa razy), ocena, świece i dowody ok. 4,4 s,
  `/v1/health` 0,12 s; pętla co 10 s od 16:59 UTC: od ok. 17:00:07 do 17:08:30 UTC przegląd
  kończył się przekroczeniem czasu albo 503. **Przyczyna (sprawdzona planem zapytania):**
  zapytanie przeglądu z zależnym podzapytaniem `max(ts)` czytało dla każdej pary wszystkie
  tygodniowe fragmenty `candles_ref` od 2023 r. (lokalnie 157 fragmentów, 0,22 s na parę
  przy ciepłym cache); po pełnej godzinie, z zimnym cache i cyklem godzinowym w tle,
  przekraczało limit 5 s. Poprawka (#183, `3c24c35`): czas ostatniej świecy
  z najnowszego fragmentu, potem okno 24 h ze stałymi granicami (1 fragment), przegląd 2 par
  0,037 s; czytnik ocen dostał `statement_timeout` 5 s w opcjach połączenia (zapis „wcześniej
  bez limitu” był błędny: rola `goatcash_api` ma 5 s od E6; sprostowanie w sekcji „Trzeci
  audyt E9”, D3). Testy planu
  zapytania i statystyk Postgresa, mutacje 5 z 5 wykryte. Hipoteza o obciążeniu samym
  cyklem godzinowym odrzucona (CPU i iowait niskie w Grafanie). Po wdrożeniu (`deploy-staging`
  47427158120, zielony 21:47 UTC) pomiar właściciela 22:08:18–22:22:43 UTC co 10 s: 84 z 84
  odpowiedzi przeglądu 200, najdłużej 1,70 s (pierwsze wywołanie), poza tym do 0,29 s
  (jeden skok 1,45 s); `/v1/health` 84 z 84 w 0,09–0,21 s; ten pomiar zaczął się jednak po
  oknie, w którym wcześniej były błędy (ok. :00–:08). **Pomiar asystenta z sesji (host
  `api.goatcash.app` dodany do środowiska 04.12.2026) 22:58:01–23:15:08 UTC co 10 s, przez
  pełną godzinę 23:00:** 96 z 96 odpowiedzi przeglądu 200 i 96 z 96 `/v1/health` 200;
  w oknie 23:00–23:08 50 wywołań, najdłużej 0,93 s; średnio 0,37 s. Brak 503 po pełnej
  godzinie potwierdzony ✅ (przed poprawką w tym oknie ok. 8 min błędów). Poza kryteriami
  G9p.
- **PR #179** (`6945762`): CI 47309957144 i `deploy-staging` 47309957157 zielone (poprawki
  workera i API na staging; bez migracji i zmian uprawnień).

## Bezpieczeństwo

- Job `fusion-report` bez sekretów, tokenu i uprawnień (`permissions: {}`), na migawce świec
  z joba `dane` (eksport kontem tylko do odczytu); test statyczny
  `test_fusion_report_job_has_no_secrets_token_or_permissions`.
- Konta bazy z jawnymi uprawnieniami do kolumn (worker) i tabel (api), asercje w skryptach
  przerywają wdrożenie przy nadmiarze; niezależna recenzja P8 (`ZATWIERDZAM Z UWAGAMI`,
  0 ważnych, U1–U3 poprawione z testami, U4 komentarz, U5 decyzja właściciela).
- API pokazuje tekst z bazy tylko jako wypełniony szablon tej wersji (przejęty worker nie
  wyświetli dowolnego tekstu), zły wiersz albo błąd odczytu ocen nie psuje przeglądu rynku,
  ocena z przyszłym `as_of` nie zasłania prawdziwych.

## Lekcje

Przeniesione do `docs/lekcje.md`, sekcja E9.

## Uproszczenia ścieżki pracy i ograniczenia

- Kryterium „Brier fuzji ≤ najlepszy agent” nie blokuje (ścieżka pracy); raport opisuje
  regułę awaryjną. Reguła awaryjna wybiera jedną metodę dla całego okresu (bez wag per reżim).
- Jeden horyzont (24 h), jedno kwotowanie (USDT), oceny co godzinę z dowodów pełnej godziny.
- Progi ryzyka z jednego roku rozgrzewki (2024); reguły DQ w walk-forward nieocenione
  (historyczne statusy DQ nie są zapisane), sprawdzone tabelą przypadków.
- Kontrola języka oparta na listach słów, form i końcówek (bez analizatora morfologicznego,
  P7): forma spoza list przejdzie kontrolę; drugi, niezależny słownik w teście zmniejsza to
  ryzyko, ale go nie usuwa.
- Hiperparametry ML wybrane na tych samych foldach (P4).
- CQR zakłada wymienność, której szereg czasowy nie spełnia (pokrycie raportowane, nie
  gwarantowane).
- Kwantyle oceny na żywo przy przypiętych wagach (`risk` 98,3, `ml_forecaster` 98,1, `historical`
  0): dolna mediana ważona dwóch agentów wybiera agenta o większej wadze, więc kwantyle oceny
  = kwantyle agenta Ryzyko + korekta conformal; model ML wpływa na nie tylko, gdy brakuje
  aktualnego dowodu Ryzyka (audyt E9, uwaga). To poprawna matematyka mediany, nie mieszanie.
- Status DQ pary jest czytany w chwili przetwarzania zdarzenia: ocena zaległej godziny (np. po
  restarcie workera) dostaje status bieżący, nie z tamtej godziny (historia statusów DQ nie
  jest zapisywana).

## Przechodzi do ścieżki produktu (pełna G9)

Wagi Hedge per reżim, Indeks Gotowości 0–100, Radar okazji (`/v1/radar`,
`/v1/market/readiness`), ablacje i udział Shapleya, weto dla bota (stan `weto`) i reguła
zdarzeń z E10a, 1000 ocen wzorcowych (golden files), warunek „Brier fuzji ≤ najlepszy agent”
jako blokujący, Narrator (E10) zamiast szablonów.
