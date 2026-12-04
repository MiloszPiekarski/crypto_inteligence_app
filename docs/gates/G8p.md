# Bramka pracy G8p (E8, ścieżka pracy inżynierskiej): raport

- **Status:** ZALICZONA 02.12.2026. Kod, testy i CI w PR #164 (scalony jako `6946cf4`,
  jeden PR na etap, decyzja właściciela 01.12.2026); dowód mixed
  [`G8p.passed.json`](G8p.passed.json): job „8 bramka G8p (ubuntu-latest)” w przebiegu
  `ci.yml` 46924572580 na `main` + zielony przebieg `ml-report.yml` 46952483165 na `main`
  (raport `docs/praca/raport-ml-24h.md`). Dowód odświeżony 03.12.2026 po poprawkach audytu
  (PR #174, `main` `6a09523`): CI 47086157573 + `ml-report.yml` 47093743896, oba na
  `6a09523` (tabela „Dowód” niżej).
- **Audyt 03.12.2026:** niezależny audyt całego E8 (`docs/recenzje/E8-audyt.md`), werdykt
  DO POPRAWY: dowód ważny, liczby bez zmian, ale 6 warstw ochrony przed zaglądaniem
  w przyszłość bez testu, status agenta liczony inaczej niż w E7 i nieaktualny stan staging
  w dokumentacji. Poprawki i decyzje: sekcja „Audyt E8 (03.12.2026)” niżej; dowód
  odświeżony po scaleniu poprawek (kod objęty G8p się zmienił), z nowym przebiegiem
  `ml-report.yml` (zgoda właściciela 03.12.2026: „tak na ml-report”).
- **Kryteria (`testy.md`, sekcja 3a, wiersz G8p; ADR-0008):** dwa treningi z tym samym hashem
  danych i seedem dają identyczne predykcje; cecha-pułapka z przyszłym zwrotem wykryta
  i odrzucona; na danych z wbudowanym sygnałem AUC > 0,6, na szumie AUC w [0,45; 0,55];
  kompletny raport walk-forward 24 h względem punktów odniesienia, z ECE i pokryciem q10–q90
  (cel 75–85%, wynik raportowany uczciwie). Wymaganie F-14 (`work_target` w
  `docs/wymagania.yaml`; decyzja właściciela 01.12.2026: bez nowego F-xx).
- **Definicja automatu:** [`gates/G8p.yaml`](../../gates/G8p.yaml), uruchomienie
  `make gate G=8p`; w CI job „8 bramka G8p” w macierzy `gate` (`ci-ok`) od PR #164.
- **Dowód (mixed, jak G4p):** zielony job „8 bramka G8p (ubuntu-latest)” w przebiegu `ci.yml`
  na `main` + zielony job `ml-report` w przebiegu `ml-report.yml` na `main` (blok `evidence`
  w `G8p.yaml`; job pada, gdy raport jest niekompletny).

## Dowód (G8p.passed.json)

| Część   | Przebieg                                                                                                          | Commit    | Wynik                                                                                  |
| ------- | ----------------------------------------------------------------------------------------------------------------- | --------- | -------------------------------------------------------------------------------------- |
| CI      | [`ci.yml` 47086157573](https://github.com/MiloszPiekarski/crypto_inteligence_app/actions/runs/47086157573)        | `6a09523` | „8 bramka G8p (ubuntu-latest)” zielony, `ci-ok` zielone                                |
| staging | [`ml-report.yml` 47093743896](https://github.com/MiloszPiekarski/crypto_inteligence_app/actions/runs/47093743896) | `6a09523` | job `ml-report` zielony: raport kompletny (6 sekcji + 3a), artefakt `abd4ae06f92a38d3` |

`verify_mixed` z `scripts/gate_guard.py` na tym dowodzie i `origin/main`: `[]` (03.12.2026).
Poprzedni dowód (02.12.2026, przed poprawkami audytu): CI 46924572580 i `ml-report.yml`
46952483165 na `6946cf4`, artefakt `200e2fe1ac3240eb`.

### Wynik na danych staging (03.12.2026, skrót; pełny raport: `docs/praca/raport-ml-24h.md`)

- Dane: 20 par od 2023-01-01 do granicy 2026-12-03 00:00 UTC, 686 878 wierszy z etykietą
  (599 518 rozwojowych, 86 900 w zbiorze zamkniętym od 2026-06-04); hash świec
  `a7f02669…4b45`; strażnik wycieku nie odrzucił żadnej cechy; 10 foldów.
- Kierunek (zbiór zamknięty, 00:00 UTC, N = 3640): Brier 0,2497 (stała 0,5: 0,2500;
  częstość wzrostów: 0,2498), AUC 0,514 → **brak przewagi** (różnica poniżej progu 0,001);
  99,6% prognoz `p_up` ≤ 0,5 (model prawie stały).
- Kalibracja: ECE połączonych prognoz poza próbą (foldy i zbiór zamknięty, N = 21 320)
  0,0327 ≤ 0,05 → **nie eksperymentalny według reguły E7**; zastrzeżenie: ECE > 0,05 w 6
  z 10 foldów (0,0563–0,0866), w połączonej próbie błędy z różnych okresów częściowo się
  znoszą. ECE samego zbioru zamkniętego 0,0169.
- Kwantyle: pinball 0,00794 wobec 0,00825 klimatologii (−3,8%); **pokrycie q10–q90 82,8%**
  (cel 75–85%), q05–q95 91,0%, q25–q75 54,3%.
- Agenci E7 na tych samych świecach i dniach: model lepszy od `historical` (Brier o 0,0087),
  bez różnicy (poniżej progu 0,001) wobec pozostałych; pinball (5 kwantyli kontraktu)
  0,00850 wobec 0,00854 `risk` i 0,00879 `historical`.
- Czas: walk-forward 1730 s, modele końcowe 62 s, job `ml-report` 37 min (limit 120 min).
- Artefakt `abd4ae06f92a38d3` (SHA-256 manifestu
  `abd4ae06f92a38d3fec2ff9a57fb0d4bca2e640732c5a12b388474650c2049b5` z raportu przebiegu),
  przypięty w PR z tym dowodem z `experimental: false` (wynik reguły; decyzja 1 z 03.12.2026:
  „następny przebieg liczy status sam”). Instalacja na staging (03.12.2026, zgoda właściciela: „scalone, daje zgode”): po
  wdrożeniu przypięcia (`deploy-staging` 47114197297, `main` `7de9c68`) `ml-model.yml`
  47119157823: `ml-check` z pełnym SHA-256 przed instalacją, na wolumenie i z przypięciem
  obrazu, worker zrestartowany z artefaktem `abd4ae06f92a38d3`. Sprawdzenie właściciela przez
  publiczne API 03.12.2026 ok. 15:20 UTC: dowody `ml_forecaster` dla BTC, ETH, SOL i XRP
  z `as_of` 2026-12-03T15:00:00Z, `model_version` i `facts.artifact_id` = `abd4ae06f92a38d3`,
  kwantyle zgodne z `facts` (q05 ≤ q10 ≤ q25, q75 ≤ q90 ≤ q95), `p_up` 0,493–0,505.
  Poprzedni artefakt `200e2fe1ac3240eb` zostaje na wolumenie (skrypt niczego nie usuwa;
  wycofanie = przypięcie poprzedniego artefaktu). Ciągłość publikacji (sprawdzenia
  właściciela w rozmowie E9, publiczne API, cztery pary): dowody `ml_forecaster` z `as_of`
  2026-12-03T21:00:00Z (sprawdzenie 21:37 UTC) i 2026-12-03T23:00:00Z (23:21 UTC), artefakt
  `abd4ae06f92a38d3`, kwantyle zgodne z `facts`; API pokazuje tylko ostatni dowód, więc
  pojedyncze godziny między sprawdzeniami pokaże dopiero Ledger. Rozliczenie prognoz modelu
  w Ledgerze: NIESPRAWDZONE (najwcześniej 24 h po pierwszym dowodzie, od 04.12.2026 ok.
  14:10 UTC; wynik w `docs/gates/G9p.md`, sekcja „Stan na staging”).

## Decyzje właściciela 01.12.2026

Pełny zapis: karta E8 w `docs/dokumentacja/roadmapa.md` („Decyzje właściciela 01.12.2026”).
Skrót: (1) 7 kwantyli w modelu, 5 kwantyli kontraktu w `Evidence`, q10 i q90 w `facts`;
(2) cechy `fs-1p` liczone modułem `features` ze świec ze staging zamiast `feature_values`
(odstępstwo od punktu 2 karty); (3) workflow `ml-report.yml`, raport ze staging w PR z dowodem
po scaleniu (odstępstwo), przed podpisem propozycja niezależnego recenzenta części
z sekretami; (4) `libgomp1` w obrazie, `libomp` na macOS; (5) publikacja na staging po G7p;
(6) embargo jako przerwa między treningiem a walidacją, metryki główne na 00:00 UTC, ECE >
0,05 = eksperymentalny; (7) jeden PR na etap (odstępstwo od trybu pkt 4); (8) rozpoznanie
OKX tylko do strojenia; (9) F-14 bez zmian.

## Co powstało (moduł `goatcash.ml`, interfejs `goatcash.ml.api`)

| Plik (`services/platform/src/goatcash/ml/`) | Zawartość                                                                                                                                                          |
| ------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| `_impl/labels.py`                           | etykiety 24 h z `candles_ref`: r = ln(c(t + 24 h)/c(t)), y = r > 0; znane w t + 24 h                                                                               |
| `_impl/dataset.py`                          | zbiór z cech `fs-1p` (`pair_frame` w `MarketView(U)`), hash świec i zbioru, strażnik wycieku (3 warstwy)                                                           |
| `_impl/splits.py`                           | walk-forward: zbiór zamknięty (182 dni), foldy 91 dni od 365 dni, okno rozszerzające, purging 24 h, przerwa embarga 1%, fragment kalibracji 20%                    |
| `_impl/models.py`                           | LightGBM kierunku + kalibracja izotoniczna, 7 modeli kwantyli + CQR (50%, 80%, 90%) + porządkowanie, determinizm                                                   |
| `_impl/pipeline.py`                         | siatka 8 kombinacji, wybór po log-loss i pinball na walidacji, model rozwojowy → zbiór zamknięty, model produkcyjny, punkty odniesienia E8 (tymczasowe)            |
| `_impl/metrics.py`                          | AUC, Brier, log-loss (ε jak E7), ECE (koszyki jak E7), pinball, pokrycie                                                                                           |
| `_impl/artifact.py`                         | artefakt: pliki tekstowe LightGBM + manifest (hashe, seed, commit, wersje, parametry, progi izotoniczne, poprawki CQR, SHA-256 plików); bez pickle                 |
| `_impl/forecaster.py`                       | agent `ml_forecaster`: `run(view, pair)` → `Evidence` v1 (`p_up`, q05–q95, q10/q90 w `facts`), UUIDv7                                                              |
| `_impl/report.py`                           | raport Markdown (6 sekcji, chwile w UTC), wnioski z jawnym „brak przewagi”                                                                                         |
| `_impl/export.py`, `__main__.py`            | `python -m goatcash.ml export-candles` (sesja tylko do odczytu) i `train` (trening skryptem: zbiór, walk-forward, artefakt, raport; kod 1 przy niepełnym raporcie) |

Poza modułem: `gates/G8p.yaml`, cele `make ml-*-test`, „8p” w `gate-next` (`ci.yml`), krok
`brew install libomp` w jobach macOS, `libgomp1` w `services/platform/Dockerfile` (test
`test_image_loads_lightgbm_with_openmp` w G3), workflow `.github/workflows/ml-report.yml`
(test statyczny `test_ml_report_exports_readonly_and_trains_without_secrets`), zależności
lightgbm 4.7.0 (18.07.2026), numpy, scipy i scikit-learn w zakresach jak E7.

## Sprawdzenia (gates/G8p.yaml)

| Sprawdzenie    | Testy (`services/platform/tests/ml/`)     | Co dokładnie                                                                                                                                                                                                                                                                                                                                                          |
| -------------- | ----------------------------------------- | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `determinism`  | `test_ml_determinism.py`                  | dwa treningi na tych samych danych (ten sam hash świec i zbioru) i seedzie: predykcje foldów i zbioru zamkniętego identyczne bit w bit (SHA-256), pliki artefaktu bajt w bajt i ten sam ID; trening w osobnym procesie = ten sam skrót; inny seed = inne predykcje                                                                                                    |
| `leakage`      | `test_ml_leakage.py`, `test_ml_splits.py` | pułapka z przyszłym zwrotem w 3 wariantach, każdy odrzucony przez inną warstwę (z mutacją wyłączającą warstwę); cecha „spóźniona” tylko przez kontrolę dat; model bez pułapki AUC ≈ 0,5; zmiana świec w zbiorze zamkniętym nie zmienia wyniku foldów ani wyboru; purging, przerwa, zbiór zamknięty (Hypothesis, 150 przykładów)                                       |
| `signal-noise` | `test_ml_signal_noise.py`                 | pełny potok od świec, 3 serie na przypadek: sygnał (momentum 24 h) AUC > 0,6 poza próbą i na zbiorze zamkniętym; szum AUC w [0,45; 0,55] poza próbą (foldy + zbiór zamknięty)                                                                                                                                                                                         |
| `reference`    | `test_ml_reference.py`                    | etykiety vs `Decimal`; AUC vs definicja na ułamkach (Hypothesis, remisy) i `roc_auc_score`; Brier vs `Fraction` i sklearn; log-loss; ECE vs rachunek ręczny; pinball vs `mean_pinball_loss`; izotoniczna vs sklearn i własne PAV; CQR (porządek statystyk, gwarancja na kalibracji, pokrycie na danych wymiennych); kalibracja na osobnym fragmencie; obcięcie `p_up` |
| `forecaster`   | `test_ml_forecaster.py`                   | 150 dowodów (połowa w środku godziny) zgodnych z JSON Schema `Evidence` v1 z kontrolą formatów; schemat odrzuca zepsute dowody; 200 chwil replay na danych obciętych do t = dowód z pełnych danych; zmiana przyszłości bez wpływu; brak ostatniej świecy = brak dowodu; artefakt: zmieniony plik, manifest, brak pliku = odmowa                                       |
| `report`       | `test_ml_report.py`                       | raport kompletny (6 sekcji, foldy, punkty odniesienia, ECE, pokrycie q10–q90, chwile w UTC); usunięcie sekcji wykryte; „brak przewagi” przy modelu gorszym od punktu odniesienia; flaga ECE; eksport → Parquet → hash świec bez zmian; `python -m goatcash.ml train` od pliku do artefaktu i raportu                                                                  |

### Wyniki lokalne (sesja w chmurze, 01.12.2026, przed otwarciem PR)

- `make gate G=8p` (commit `73a4335`): **8 PASS, 0 FAIL, 0 SKIP**; `export-db` lokalnie na
  Postgresie 16 bez Timescale (minimalny schemat `assets`, `instruments`, `candles_ref` i rola
  `goatcash_readonly`, przez `GOATCASH_TEST_DB_URL`), w CI na obrazie z Timescale po
  `alembic upgrade head`.
- `make gate G=8p` po liście „Po G7p” i poprawkach recenzji (02.12.2026, kod jak `f1462c0`):
  **8 PASS, 0 FAIL, 0 SKIP**; `export-db` lokalnie na Postgresie 16 bez Timescale
  (minimalny schemat, `GOATCASH_TEST_DB_URL`), w CI na obrazie z Timescale po
  `alembic upgrade head`.
- `signal-noise` (wypisane w logu bramki): sygnał AUC poza próbą 0,714 / 0,670 / 0,702
  (zbiór zamknięty 0,732 / 0,699 / 0,702), szum AUC 0,508 / 0,503 / 0,489 (3 serie, ok. 21 tys.
  prognoz poza próbą każda). Dane syntetyczne (`ml_helpers.momentum_bars`), nie rynkowe.
- Pełne `pytest` z pokryciem: 842 passed, 1 failed przed poprawką
  `test_purging_embargo_and_holdout` (Hypothesis znalazł fold bez wierszy uczących przy
  długim embargu: poprawka w `splits.plan`, test przypadku i mutacja wykryta); pokrycie
  85,86% (próg 80%). `pyright` 0 błędów, `lint-imports` 14/14, `pre-commit` kod 0,
  `GH_TOKEN= GITHUB_TOKEN= make audit` kod 0, `make requirements-check` OK.
- CI PR #164, przebieg `ci.yml` 46573940755 (commit `db7c7ed`): `ci-ok` zielone; job
  „8 bramka G8p (ubuntu-latest)” 8 PASS, 0 FAIL (`export-db` na Postgresie 17 z Timescale);
  „8 bramka G8p (macos-15)” 7 PASS, 1 SKIP (`export-db`: brak Dockera), `libomp` 23.1.6
  z Homebrew; obrazy amd64 i arm64 z Trivy zielone (`libgomp1` 14.2.0-19 = kandydat Debiana
  w obrazie bazowym); G3 z `test_image_loads_lightgbm_with_openmp` zielona. Czerwone zgodnie
  z oczekiwaniem: `gate-guard` (brak dowodu G7p na `main`) i G12p w `gate-next` (E12b).
- Rozpoznanie na świecach OKX z sesji (decyzja 8): tylko strojenie, żadnych liczb wynikowych.
  Pełna konfiguracja (10 foldów, 8 kombinacji, 300 drzew, 4 wątki) liczy się ok. 38 min
  i zajmuje ok. 1,2 GB RAM, a walk-forward agentów E7 do porównania (`--compare-e7`) ok. 11 min
  i 0,9 GB, więc job `ml-report` (ok. 50 min) ma limit 120 min. Czas rośnie wielokrotnie,
  gdy na tej samej maszynie działa równolegle inny LightGBM (nadsubskrypcja wątków OpenMP),
  stąd osobny runner. Raport z rozpoznania miał wszystkie sekcje, a strażnik wycieku nie
  odrzucił żadnej cechy `fs-1p` (sprawdzenie działania, nie wynik).

## Mutacje

**Sprostowanie (audyt 03.12.2026):** liczby „29 z 30” i „31 z 32” niżej dotyczą zestawów
mutacji wybranych przez budującego. Niezależny zestaw audytora (42 mutacje) przed poprawkami:
22 wykryte, 18 przeżyło, 2 bez testów lokalnie. Po poprawkach wszystkie wykryte (tabela
w sekcji „Audyt E8 (03.12.2026)”). Jak w audycie E7: „N/N mutacji” opisuje tylko wybrany
zestaw.

Skrypt w sesji asystenta (01.12.2026) wprowadza po kolei zmianę w kodzie `goatcash.ml`,
uruchamia właściwe testy (muszą paść) i przywraca plik. **29 z 30 wykrytych, 1 równoważna**
(opis niżej). Do tego mutacje wbudowane w testy (warstwy strażnika wyłączane przez
`monkeypatch`, zepsute dowody odrzucane przez schemat, odwrócone prognozy → „brak przewagi”).

| Mutacja                                                      | Test, który pada                                                                                                                                      |
| ------------------------------------------------------------ | ----------------------------------------------------------------------------------------------------------------------------------------------------- |
| etykieta 23 h zamiast 24 h                                   | `test_labels_match_hand_computed_log_returns`                                                                                                         |
| kierunek r ≥ 0 zamiast r > 0                                 | `test_direction_is_strictly_positive_return`                                                                                                          |
| purging wyłączony                                            | `test_purging_embargo_and_holdout` (Hypothesis)                                                                                                       |
| embargo = 0                                                  | `test_embargo_is_one_percent_of_history`                                                                                                              |
| brak przerwy między uczeniem a kalibracją                    | `test_purging_embargo_and_holdout`                                                                                                                    |
| wiersze rozwojowe bez purgingu na granicy zbioru zamkniętego | `test_purging_embargo_and_holdout`                                                                                                                    |
| walidacja foldów sięga w zbiór zamknięty                     | `test_holdout_never_influences_selection`                                                                                                             |
| kontrola dat wyłączona                                       | `test_declared_trap_rejected_by_date_control`                                                                                                         |
| test obcięcia bez chwil                                      | `test_declared_trap_rejected_by_date_control`                                                                                                         |
| test obcięcia nie porównuje wartości                         | `test_declared_trap_rejected_by_date_control`                                                                                                         |
| strażnik statystyczny wyłączony                              | `test_column_trap_rejected_by_statistical_guard`                                                                                                      |
| kalibracja izotoniczna na danych uczących                    | `test_isotonic_fitted_on_calibration_fragment_only`                                                                                                   |
| brak obcięcia `p_up`                                         | `test_p_up_clipped_to_avoid_certainty`                                                                                                                |
| CQR: k o 1 za mały                                           | `test_conformal_offset_is_order_statistic`                                                                                                            |
| CQR: zły znak poprawki dolnej granicy                        | `test_adjusted_quantiles_are_non_decreasing`                                                                                                          |
| brak porządkowania kwantyli                                  | `test_adjusted_quantiles_are_non_decreasing`                                                                                                          |
| seed ignorowany (stały)                                      | `test_different_seed_changes_model`                                                                                                                   |
| SHA-256 pliku artefaktu nie sprawdzany                       | `test_tampered_model_file_refused`                                                                                                                    |
| oczekiwane ID artefaktu nie sprawdzane                       | `test_tampered_manifest_refused_with_expected_id`                                                                                                     |
| dowód bez świecy w ostatniej godzinie                        | `test_missing_last_candle_gives_no_evidence`                                                                                                          |
| kwantyle kontraktu z zamienionych kolumn (q25 ↔ q75)         | `test_evidence_matches_contract_v1`                                                                                                                   |
| AUC bez rang średnich przy remisach                          | `test_auc_equals_definition_with_ties` (Hypothesis)                                                                                                   |
| ECE: granica koszyka z lewej                                 | `test_ece_hand_example`                                                                                                                               |
| log-loss bez obcięcia ε jak w E7                             | `test_brier_log_loss_against_fractions_and_sklearn`                                                                                                   |
| wniosek raportu zawsze „przewaga”                            | `test_noise_report_says_no_advantage_honestly`                                                                                                        |
| raport bez sekcji kalibracji                                 | `test_report_is_complete`                                                                                                                             |
| próg ECE „eksperymentalny” odwrócony                         | `test_noise_report_says_no_advantage_honestly`                                                                                                        |
| eksport bez sesji tylko do odczytu                           | `test_export_session_is_read_only` (Postgres)                                                                                                         |
| eksport bez granicy `--until`                                | `test_export_command_matches_memory` (Postgres)                                                                                                       |
| **równoważna:** zbiór bez warunku `as_of + 24 h ≤ until`     | żaden: warunek jest drugą linią obrony, bo `MarketView(until)` i tak nie pokazuje świec zamkniętych po `until` (etykieta wtedy NaN, wiersz odrzucony) |

Mutacje, które w pierwszym przebiegu przeżyły, i co zmieniłem:

- „seed ignorowany” ustawiał stałe tylko 2 z 4 ziaren (pozostałe dalej zależały od `seed`),
  więc mutacja była za słaba; z całym `seed` stałym test pada.
- „q25 ↔ q75” zamieniało naraz klucz i kolumnę (wynik identyczny, mutacja równoważna);
  zamiana samych kolumn pada na kontrakcie (kwantyle niemalejące).
- „SHA-256 nie sprawdzany”: test zmieniał liczbę w pliku tak, że zmieniała się długość, a plik
  LightGBM ma rozmiary bloków drzew, więc bez sprawdzenia hasha parser przerywał proces
  (wykrycie przez awarię, nie przez asercję). Test zmienia teraz jedną cyfrę bez zmiany
  długości: bez sprawdzenia hasha model wczytałby się po cichu, test pada na asercji.

### Mutacje kodu listy „Po G7p” i poprawek recenzji (02.12.2026)

Ten sam sposób (kopia repo w sesji asystenta, zmiana, właściwe testy muszą paść, przywrócenie):
**32 mutacje: 31 wykrytych, 1 równoważna w testach**. Pierwszy przebieg (przed poprawkami
recenzji) zostawił 3 przy życiu (walidacja ID w `load_ml_artifact`, cechy spoza fs-1p, kod
wyjścia `ml-check`), a mutacja eksportu tylko do odczytu nic nie sprawdziła, bo test bazy był
odznaczony (`-m "not db"`, kod pytest 5); drugi przebieg 7 przy życiu (wymóg pełnego SHA-256
w konfiguracji: mutacja źle napisana, priorytet `and`/`or`; zawężony `except`, obcięcie
`--id`, typy manifestu maskowane przez `except Exception` wyżej, dowiązanie zamiast pliku,
zła nazwa przy dobrej liczbie plików, `read` bez limitu). Dopisane testy i powtórka: wszystkie
wykryte poza ostatnią. Trzeci przebieg (pełny, z nazwą pierwszego padającego testu) dał
wynik z tabeli.

| Mutacja                                                       | Test, który pada                                                                              |
| ------------------------------------------------------------- | --------------------------------------------------------------------------------------------- |
| konfiguracja: identyfikator bez walidacji                     | `test_config_rejects_malformed_id`                                                            |
| konfiguracja: `manifest_sha256` niewymagany                   | `test_config_requires_full_manifest_sha256[brak-sha]`                                         |
| konfiguracja: SHA-256 nie musi zaczynać się od identyfikatora | `test_config_requires_full_manifest_sha256[sha-innego-manifestu]`                             |
| `load_ml_artifact`: identyfikator bez walidacji               | `test_load_rejects_malformed_id`                                                              |
| `load_ml_artifact`: bez oczekiwanego skrótu                   | `test_tampered_artifact_disables_agent`                                                       |
| `load_ml_artifact`: 16 znaków mimo pełnego SHA-256            | `test_full_sha256_pin`                                                                        |
| `load_ml_artifact`: brak przypięcia nie wyłącza               | `test_disabled_without_pin`                                                                   |
| `load_ml_artifact`: wyjątek parsera przepuszczony             | `test_malformed_manifest_disables_agent_not_worker[glebokie-zagniezdzenie]`                   |
| `build_agents`: agent ML bez artefaktu nie wyłączony          | `test_disabled_without_pin`                                                                   |
| agent: `model_version` stały                                  | `test_enabled_with_pinned_artifact`                                                           |
| agent: cechy spoza fs-1p dozwolone                            | `test_agent_rejects_features_outside_fs1p`                                                    |
| agent: cechy w złej kolejności                                | `test_agent_equals_ml_inference`                                                              |
| `ml-check`: zawsze kod 0                                      | `test_ml_check_exit_codes`                                                                    |
| `ml-check`: `--id` 64 znaki obcięte do 16                     | `test_ml_check_exit_codes`                                                                    |
| `load`: typ manifestu niesprawdzany                           | `test_manifest_not_an_object_refused`                                                         |
| `load`: `files` niesprawdzane                                 | `test_manifest_files_not_a_mapping_refused`                                                   |
| `load`: pełny SHA-256 porównany tylko na 16 znakach           | `test_full_sha256_pin`                                                                        |
| `install-model.sh`: SHA-256 bez walidacji                     | `test_rejects_bad_sha256`                                                                     |
| `install-model.sh`: dowiązania dozwolone                      | `test_rejects_unexpected_archive[dowiazanie-zamiast-pliku]`                                   |
| `install-model.sh`: bez kontroli nazw                         | `test_rejects_unexpected_archive[zla-nazwa]`                                                  |
| `install-model.sh`: bez kontroli liczby plików                | `test_rejects_unexpected_archive[obcy-plik]`                                                  |
| `install-model.sh`: bez limitu rozmiaru                       | `test_rejects_oversized_archive`                                                              |
| `install-model.sh`: bez weryfikacji przed `mv`                | `test_installs_after_check_and_restarts_when_pinned[nazwy]`                                   |
| `install-model.sh`: weryfikacja tylko 16 znaków               | `test_installs_after_check_and_restarts_when_pinned`                                          |
| `install-model.sh`: restart bez porównania przypięcia         | `test_other_pin_no_restart` (od audytu 03.12.2026: `test_other_pin_refused_before_unpacking`) |
| `install-model.sh`: restart bez `ml-check` przypiętego        | `test_pinned_check_failure_is_an_error`                                                       |
| `install-model.sh`: bez sprzątania katalogu tymczasowego      | `test_installs_after_check_and_restarts_when_pinned[nazwy]`                                   |
| `install-model.sh`: bez kontroli zamontowanego artefaktu      | `test_installs_after_check_and_restarts_when_pinned`                                          |
| `install-model.sh`: bez opróżnienia stdin (SIGPIPE u nadawcy) | `test_existing_artifact_drains_stdin_no_sigpipe`                                              |
| eksport: sesja zapisywalna                                    | `test_export_session_is_read_only` (Postgres, `-m db`)                                        |
| `/v1/agents`: agent ML zawsze `active`                        | `test_agents_registry_and_status`                                                             |
| **równoważna w testach:** `read` pierwszej linii bez `-n 65`  | żaden: różnica tylko w pamięci przy linii dłuższej niż 32 MiB z testu                         |

## Bezpieczeństwo (`ml-report.yml`, `ml-model.yml`, `install-model.sh`, worker)

- **`ml-report.yml`:** sekrety staging (Tailscale OIDC, klucz SSH wdrożeń) tylko w jobie `dane`
  ze środowiskiem `staging` (tylko `main`); polecenie zdalne stałe (bez wyrażeń); eksport
  w jednorazowym kontenerze `worker` (`compose run --rm --no-deps`) kontem `goatcash_worker`
  w sesji `default_transaction_read_only=on` (jak raport E7; bez `SET ROLE`, bez
  `goatcash_readonly`); klucz usuwany po kroku. Job `ml-report` (kod z `main`, trening, raport,
  porównanie z E7): bez środowiska, bez sekretów, `permissions: {}`,
  `persist-credentials: false`; dane przekazane artefaktem przebiegu (publiczne dane rynkowe).
- **`ml-model.yml`** (po recenzji, 02.12.2026): tylko ręcznie, dwa joby. Job `weryfikacja`
  (bez środowiska i sekretów; `contents: read`, `actions: read`): `uv sync`, przypięty pełny
  SHA-256 manifestu z repo (`agents/config/ml_forecaster.json` na `main`), artefakt
  z udanego przebiegu `ml-report.yml` na `main` zweryfikowany `ml-check` (pełny SHA-256
  manifestu przed plikami modelu, potem SHA-256 plików), tar tylko 9 oczekiwanych plików i jego
  SHA-256 jako wyjście joba. Job `model` (środowisko `staging`, tylko `id-token: write`): bez
  checkoutu, bez `uv` i bez Pythona; tar z tego przebiegu sprawdzony skrótem z joba 1 przed
  kluczem SSH; polecenie zdalne stałe (`install-model.sh`, SHA-256 manifestu pierwszą linią
  stdin, sprawdzany wyrażeniem regularnym po obu stronach); grupa współbieżności
  `staging-server` wspólna z `deploy-staging.yml`.
- **`install-model.sh`:** pierwsza linia czytana najwyżej do 65 znaków (tylko 64 znaki hex);
  od audytu 03.12.2026 odmowa (kod 3), gdy obraz nie przypina tego pełnego SHA-256, zanim
  cokolwiek zostanie rozpakowane i sprawdzone parserem LightGBM (wywołania `docker compose
  run` z `</dev/null`, żeby nie zjadły archiwum); archiwum najwyżej 256 MiB (sprawdzane przed rozpakowaniem); dokładnie 9 oczekiwanych plików
  zwykłych (każda nazwa osobno i liczba plików; bez katalogów, dowiązań, `../`, ścieżek
  absolutnych i nazw ze spacją); druga weryfikacja pełnym SHA-256 w jednorazowym kontenerze
  worker (ten sam obraz); atomowe `mv -T`; istniejący artefakt bez zmian (strumień
  odczytany do końca, bez SIGPIPE u nadawcy); restart workera, gdy przypięty artefakt
  przechodzi `ml-check` na zamontowanym wolumenie; katalog tymczasowy usuwany przy błędzie.
- **Worker:** artefakt tylko do odczytu (`/models/ml_forecaster`), bez pickle; przypięcie =
  identyfikator i pełny SHA-256 manifestu (wymagany, gdy jest identyfikator); manifest
  sprawdzany przed parserem LightGBM; podmieniony, brakujący albo zniekształcony artefakt
  (także zły typ JSON, głębokie zagnieżdżenie) = tylko agent `ml_forecaster` wyłączony
  z powodem w logu, worker z agentami E7 działa dalej.

### Niezależna recenzja części z sekretami (02.12.2026)

Zgoda właściciela 01.12.2026. Osobny agent (bez wniosków asystenta, tylko kod i pytania)
przejrzał `ml-report.yml`, `ml-model.yml`, `install-model.sh`, montowanie w Compose, rolę
Ansible, wczytywanie artefaktu, `ml-check` i eksport tylko do odczytu; sprawdził złośliwe
archiwa na prawdziwym skrypcie (GNU tar 1.35), shellcheck, actionlint, zizmor i gitleaks.
Wynik: nic krytycznego; brak drogi wycieku sekretów, wstrzyknięcia poleceń i path traversal;
worker nie wczyta innego modelu niż przypięty. Ustalenia i co z nimi zrobiłem:

| #   | Waga   | Ustalenie                                                                                                                                                                 | Działanie                                                                                                                                                                    |
| --- | ------ | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| 1   | ważne  | `ml-model.yml`: `uv sync` i kod Pythona w tym samym jobie co klucz SSH wdrożeń (klucz bez `restrict`, `deploy` w grupie docker)                                           | podział na joby `weryfikacja` (bez sekretów) i `model` (bez checkoutu, uv i Pythona; tar sprawdzony skrótem); test statyczny w `test_workflows.py`                           |
| 2   | drobne | ponowna instalacja tego samego artefaktu: skrypt nie czyta stdin, nadawca dostaje SIGPIPE (czerwony przebieg)                                                             | `cat >/dev/null` w gałęzi „już jest”; test z 16 MiB strumieniem i `pipefail`                                                                                                 |
| 3   | drobne | restart workera nie powiązany z instalowanym artefaktem; każdy błąd `ml-check` przypiętego brany za „nie przypięty”                                                       | restart tylko, gdy obraz przypina ten sam pełny SHA-256; błąd `ml-check` przypiętego = błąd skryptu; komunikat z przypiętym skrótem; testy                                   |
| 4   | drobne | manifest o złym typie (np. `[]`) albo głęboko zagnieżdżony: niezłapany wyjątek zatrzymuje cały worker                                                                     | `load` sprawdza typy i skrót przed plikami modelu; `load_ml_artifact` nigdy nie rzuca (agent wyłączony z powodem); testy dla 4 postaci manifestu                             |
| 5   | drobne | lista plików porównywana jako napis (plik o nazwie ze spacją przechodził do `ml-check`)                                                                                   | każda nazwa osobno (`-f`) i liczba plików (`-print0`); test „nazwa ze spacją”                                                                                                |
| 6   | drobne | brak limitu rozmiaru wejścia (dysk `/srv` wspólny z Postgresem)                                                                                                           | `read -n 65`, archiwum najwyżej 256 MiB przed rozpakowaniem, w CI tar tylko 9 plików; testy                                                                                  |
| 7   | drobne | `mv` bez `-T`; `ml-model` i `deploy-staging` mogły działać równocześnie (restart w trakcie wdrożenia)                                                                     | `mv -T`; wspólna grupa współbieżności `staging-server` (job `model` i `deploy-staging.yml`)                                                                                  |
| 8   | uwaga  | identyfikator to 64 bity SHA-256 i jedyna kotwica zaufania (drugi przeciwobraz ok. 2^64)                                                                                  | przypięcie pełnego `manifest_sha256` (64 znaki) w `ml_forecaster.json`, wymagane przy identyfikatorze; używane przez worker, `ml-check`, `ml-model.yml` i `install-model.sh` |
| 9   | uwaga  | sesja tylko do odczytu to pas bezpieczeństwa, nie granica uprawnień (konto `goatcash_worker` pisze do tabel agentów; zapis `candles_ref` i dane użytkowników niedostępne) | bez zmian: decyzja jak w E7 (karta E8, pkt 3); twarda granica (osobne konto z SELECT) w ścieżce produktu                                                                     |
| 10  | uwaga  | artefakty przebiegów i logi publicznego repo widoczne dla zalogowanych (dane rynkowe, `ingested_at`; bez sekretów i danych użytkowników)                                  | bez zmian, zapisane tutaj                                                                                                                                                    |
| 11  | uwaga  | kolejność wdrożenia: compose przed Ansible = katalog modeli utworzony przez Dockera jako root                                                                             | rola Ansible ustawia właściciela `deploy` (także na istniejącym katalogu); kolejność w punkcie 8 listy niżej: `ansible-staging` przed `ml-model`; komentarz w `compose.yaml` |
| 12  | uwaga  | komentarz w `compose.yaml` mówił o SHA-256 plików w `ml_forecaster.json`                                                                                                  | poprawiony                                                                                                                                                                   |

Niesprawdzone przez recenzenta (brak dostępu): ustawienia środowiska `staging` w GitHubie
(polityka gałęzi, poziom sekretów), polityka OIDC w Tailscale, zachowanie na serwerze. Te same
ustawienia obsługują już `deploy-staging.yml` i `agents-report.yml` (G3, G7p).

## Lista „Po G7p” (tylko to, co wymaga E7)

Stan 02.12.2026: G7p zaliczona (`docs/gates/G7p.passed.json`; `gate_guard.py --labels E8 --ref
origin/main`: „E8 wymaga G7p: zaliczona (dowód sprawdzony)”), na `main` #161, #165, #168, #170,
#169.

1. ✅ Scalenie `main`: `a9933a5` (#161), `83b3a3d` (#163), `5a3c3f0` (#165, #166, #167, #168,
   #169, #170); konflikty bez utraty zmian E7 (testy E7 w pełnym `pytest` i w G7p).
2. ✅ `MlForecasterAgent` (rodzaj `ml`) w module `agents`: podklasa `Agent`, `Evidence`
   (Pydantic, walidacja jak u agentów E7), wpis w `agents.yaml` (wersja 0.1.0, skrót
   hiperparametrów zamrożony w teście E7), przypięty identyfikator artefaktu w
   `agents/config/ml_forecaster.json` (identyfikator i pełny SHA-256 manifestu; `null` = agent
   wyłączony z powodem; od PR z dowodem: `200e2fe1ac3240eb`),
   `build_agents(..., ml_artifact=...)`, `/v1/agents` ze statusem z przypięcia (opis pól
   w OpenAPI). Rdzeń inferencji w `goatcash.ml` (`predict_one`); test równości agenta E7
   i inferencji `ml` na cechach z `features_at`.
3. ✅ Metryki z Ledgera (01.12.2026): Brier, log-loss i ECE liczą funkcje `ledger.api`; test
   zgodności z `compute_metrics`.
4. ✅ Porównanie z `baseline_50`, `baseline_freq` i agentami E7 (01.12.2026): `train
   --compare-e7`, sekcja 3a raportu.
5. ✅ `ml-report.yml`: eksport w jednorazowym kontenerze `worker` kontem `goatcash_worker`
   w sesji tylko do odczytu (wzorzec `agents-report.yml`); test eksportu na Postgresie
   z kontem z prawem zapisu (zapis odrzucony przez sesję; mutacja bez sesji tylko do odczytu
   wykryta).
6. ✅ Publikacja przez workera: worker ładuje przypięty artefakt z wolumenu
   (`GOATCASH_ML_ARTIFACT_DIR`, `load_ml_artifact`, polecenie `python -m goatcash.agents
   ml-check`); katalog `models/ml_forecaster` w roli Ansible `goatcash` (test w `ansible-test`);
   montowanie w Compose tylko do odczytu (test `test_worker_mounts_models_read_only` od audytu
   03.12.2026); workflow `ml-model.yml` i `install-model.sh`; test
   bazy E7 `test_worker_publishes_ml_forecaster_from_artifact` (worker zapisuje dowód ML
   równy dowodowi w pamięci); test Compose (G3): agent wyłączony z powodem bez artefaktu,
   `install-model.sh` w prawdziwym obrazie (od audytu 03.12.2026: odmowa, gdy obraz nie
   przypina artefaktu; z obrazem przypinającym artefakt testowy zmieniony artefakt
   odrzucony, poprawny zainstalowany i worker zrestartowany). Na staging: punkt 8.
7. ✅ G8p w macierzy `gate` (`ci-ok`), `gate-next` = `["12p"]`; `gate-guard` zielony po G7p
   (sprawdzenie w CI tego PR); komendy podpisu z pełnym SHA po recenzji i zielonym CI.
8. ✅ Po scaleniu (02.12.2026, za zgodą właściciela „tak na 1 i 2”): `deploy-staging.yml`
   46924572817 (automatycznie po scaleniu; worker zdrowy, test dymny OK, `ml_forecaster`
   wyłączony z powodem: brak przypięcia); `ansible-staging.yml` 46951671502 (`failed=0`;
   katalogi `models` i `models/ml_forecaster` zmienione na właściciela `deploy`, czyli
   wcześniej utworzone przez Dockera, jak przewidział recenzent, ustalenie 11);
   `ml-report.yml` 46952483165 (raport, artefakt `200e2fe1ac3240eb`); PR z dowodem (ten:
   raport, `G8p.passed.json`, statusy ✅, lekcje). Przypięcie artefaktu w
   `ml_forecaster.json` w tym samym PR: `200e2fe1ac3240eb`, pełny SHA-256 manifestu
   `200e2fe1ac3240eba800fb39c82376f9dfc76694eb71662906a6463172193654` (podał właściciel:
   `unzip -p ml-report.zip artifact/manifest.json | shasum -a 256` z artefaktu przebiegu
   46952483165; przedrostek zgodny z identyfikatorem w raporcie), `experimental: false`
   (ECE 0,0199; od audytu 03.12.2026 `true`, decyzja niżej). `ml-model.yml` 46977269556
   (pierwsze uruchomienie, zgoda właściciela 02.12.2026: „scalone, tak na ml-model.yml”):
   job `weryfikacja` wybrał artefakt przebiegu 46952483165 i sprawdził go pełnym SHA-256
   przypięcia, job `model` zainstalował go na serwerze (`ml-check` z pełnym SHA-256 przed
   i po instalacji oraz z przypięciem obrazu), worker zrestartowany z log-em „agent
   ml_forecaster z artefaktem 200e2fe1ac3240eb”. Sprawdzenie właściciela przez publiczne
   API (02.12.2026): `/v1/agents` → `ml_forecaster` `active`, `model_version`
   `200e2fe1ac3240eb`; `/v1/assets/{BTC}/evidence` → dowody 7 agentów, w tym
   `ml_forecaster`, z `as_of` 2026-12-02T23:00:00Z (pierwsza godzina po restarcie workera
   o 22:06 UTC). Metryki Ledgera 03.12.2026 ok. 02:30 UTC: `n = 0` (oczekiwane: rozliczenie
   po 24 h). Poza bramką (G8p nie wymaga publikacji na staging).

## Audyt E8 (03.12.2026)

Niezależny audyt (osobny agent bez kontekstu budowy, zgoda właściciela 03.12.2026) na `main`
`4d5a9fd`; pełny raport: [`docs/recenzje/E8-audyt.md`](../recenzje/E8-audyt.md). Decyzja
właściciela 03.12.2026: wszystkie ustalenia naprawić, z rekomendacjami jak niżej („naprawiamy
wszystko … daje zgody”). Poprawki w PR #174.

| Ustalenie                                                                            | Co zrobiono                                                                                                                                                                                                                                           | Test, który bez poprawki pada (mutacja audytora albo nowa)                                                                                                                                                                                                                              |
| ------------------------------------------------------------------------------------ | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| P1a wybór hiperparametrów tylko na walidacji                                         | atrapy modeli w `test_ml_pipeline_flow.py`: na walidacji wygrywa kombinacja 0, na zbiorze zamkniętym 1                                                                                                                                                | `test_selection_uses_validation_only` (M10, wybór kwantyli M10q)                                                                                                                                                                                                                        |
| P1b CQR na fragmencie kalibracji                                                     | wzorzec liczony pętlą (statystyka pozycyjna), zwroty kalibracji przesunięte o 0,05                                                                                                                                                                    | `test_cqr_offsets_fitted_on_calibration_fragment_only` (M13)                                                                                                                                                                                                                            |
| P1c zbiór zamknięty oceniany modelem rozwojowym                                      | atrapy zapisują maski treningu; model oceniany = `final_dev`, nie produkcyjny                                                                                                                                                                         | `test_holdout_scored_by_model_trained_on_development_rows` (M43)                                                                                                                                                                                                                        |
| P1d przerwa embarga przed zbiorem zamkniętym i przed kalibracją modelu produkcyjnego | warunki w teście właściwości podziałów                                                                                                                                                                                                                | `test_purging_embargo_and_holdout` (M07, M08)                                                                                                                                                                                                                                           |
| P1e punkty odniesienia tylko z treningu                                              | częstość i klimatologia liczone w teście z masek treningu foldów i `final_dev`                                                                                                                                                                        | `test_references_from_training_rows_only` (M11, M10ref)                                                                                                                                                                                                                                 |
| P1f warstwa 3 strażnika tylko na danych rozwojowych                                  | atrapa `screen_leaks` zapisuje maskę                                                                                                                                                                                                                  | `test_leak_screen_sees_development_rows_only` (M09)                                                                                                                                                                                                                                     |
| P2 status agenta i model publikowany                                                 | raport liczy ECE połączonych prognoz poza próbą (walidacja foldów i zbiór zamknięty, 00:00 UTC), jak E7, i z niego status; zdanie o modelu produkcyjnym w „Ograniczeniach” raportu i w `metody.md`; przypięcie `experimental: true` (decyzja 1 niżej) | `test_experimental_flag_uses_out_of_sample_ece_like_e7` (wzorzec ECE liczony ręcznie; mutacje: flaga z samego zbioru zamkniętego, próba wszystkich godzin)                                                                                                                              |
| P3 stan staging i zgoda                                                              | punkt 8 listy „Po G7p” wyżej, `stan-pracy.md`                                                                                                                                                                                                         | dokumentacja; kontrola: komendy dla właściciela                                                                                                                                                                                                                                         |
| D1 ⌈1%⌉, wartości domyślne, zakres hasha                                             | testy sufitu (24 001 h → 241 h), `SplitConfig()` = decyzje, hash zmienia się po zmianie cechy, zwrotu, kierunku, definicji etykiety, wersji fs-1p, `until` i kolejności cech; kierunek `y` dopisany do hasha zbioru                                   | `test_embargo_is_one_percent_of_history` (M01), `test_default_split_matches_owner_decisions` (M02, M03), `test_dataset_hash_covers_features_labels_and_definitions` (M22, M23, bez `y`)                                                                                                 |
| D2 granica warstwy 3                                                                 | opis w „Uproszczeniach” niżej i w `metody.md`; test pułapki ujemnej i test dokumentujący granicę (zwrot następnej godziny przechodzi warstwę 3)                                                                                                       | `test_negative_trap_rejected_by_statistical_guard` (M20), `test_weak_leak_passes_statistical_guard`                                                                                                                                                                                     |
| D3 `/v1/agents` bez wyniku modelu                                                    | opis w `agents.yaml`: brak przewagi w kierunku, kwantyle, status eksperymentalny; blok `walk_forward` dla ML w `/v1/agents/{name}/metrics`: E9 (decyzja 2)                                                                                            | `test_ml_description_states_result_honestly`                                                                                                                                                                                                                                            |
| D4 przewaga bez marginesu                                                            | `BRIER_MARGIN` = 0,001 w raporcie i porównaniu z E7 („bez różnicy” poniżej progu, bez testu istotności)                                                                                                                                               | `test_advantage_requires_margin`, `test_compare_advantage_requires_margin` (próg 0, porównanie bez progu)                                                                                                                                                                               |
| D5 kontrole bez testu                                                                | testy statyczne: wolumen modeli `:ro` tylko w workerze, `sha256sum -c` tara bez wyjątków, `StrictHostKeyChecking accept-new`, brak tokena w jobie trenującym                                                                                          | `test_worker_mounts_models_read_only` (M38), `test_ml_model_installs_only_pinned_verified_artifact` (M40, M42), `test_ml_report_training_job_has_no_token` (M41)                                                                                                                        |
| D6 minimum cech                                                                      | ⌈n/2⌉ cech wystarcza, o jedną mniej nie                                                                                                                                                                                                               | `test_at_least_half_of_features_required` (M26, próg 0,6)                                                                                                                                                                                                                               |
| D7 `manifest_sha256`                                                                 | raport z `train` podaje pełny SHA-256 manifestu i gotowe przypięcie JSON (ze statusem z ECE poza próbą)                                                                                                                                               | `test_cli_train_end_to_end` (16 znaków zamiast pełnego SHA)                                                                                                                                                                                                                             |
| uwaga: `install-model.sh` przyjmował skrót spoza przypięcia                          | odmowa (kod 3) przed rozpakowaniem, gdy obraz nie przypina tego SHA-256; `</dev/null` przy `docker compose run`; krótka niezależna recenzja (zgoda właściciela 03.12.2026): `docs/recenzje/E8-recenzja-install-model.md`                              | `test_other_pin_refused_before_unpacking` (atrapy `tar` i `mktemp`: nic nie rozpakowane), `test_other_pin_refused_also_for_existing_artifact`, `test_refusal_drains_stdin_no_sigpipe`, `test_pin_read_failure_drains_stdin`, test Compose (G3) z obrazem przypinającym artefakt testowy |
| uwaga: `accept-new`                                                                  | decyzja 3                                                                                                                                                                                                                                             | test D5                                                                                                                                                                                                                                                                                 |
| uwaga: szum na samym zbiorze zamkniętym do 0,577                                     | zapis w „Uproszczeniach”                                                                                                                                                                                                                              | –                                                                                                                                                                                                                                                                                       |

**Decyzje właściciela 03.12.2026 (zapis jawny, rekomendacje zaakceptowane):**

1. **Status `ml_forecaster`: eksperymentalny.** Reguła jak w E7 (ECE wszystkich prognoz
   poza próbą) daje się policzyć dopiero kodem z tego PR; dla artefaktu `200e2fe1ac3240eb`
   (przebieg 46952483165) ECE połączonej próby jest **NIEZNANE** (raport podaje ECE foldów
   i zbioru zamkniętego, a połączone ECE nie wynika z nich wprost). Ponieważ ECE przekracza
   0,05 w 6 z 10 foldów (0,0563, 0,0765, 0,0658, 0,0866, 0,0815, 0,0759), przypięcie ma
   `experimental: true`; bez ponownego treningu i nowego artefaktu. Następny przebieg
   `ml-report.yml` liczy status sam. Wykonane 03.12.2026: przebieg 47093743896 (kod po
   poprawkach) dał ECE połączonej próby 0,0327, więc nowy artefakt `abd4ae06f92a38d3` jest
   przypięty z `experimental: false`; zastrzeżenie (6 z 10 foldów > 0,05) jest w raporcie,
   w opisie agenta w `/v1/agents` i w `metody.md`.
2. **Wynik walk-forward modelu ML w `/v1/agents/{name}/metrics`** (blok `walk_forward`) w E9,
   razem z prezentacją wyników (testy prezentacji obowiązkowe od E9); do tego czasu opis
   agenta w `/v1/agents` podaje wynik słowami.
3. **`StrictHostKeyChecking accept-new`** w `ml-model.yml` (i `deploy-staging.yml`): na
   świeżym runnerze to przyjęcie klucza hosta przy pierwszym połączeniu; tożsamość serwera
   zapewnia Tailscale (węzeł `goatcash-staging` w sieci tailnet, OIDC). Zostaje, test pilnuje,
   żeby weryfikacja nie została wyłączona (`no`, `/dev/null`).
4. **Kolejność wdrożenia modelu jest teraz wymuszona:** najpierw PR z przypięciem
   i `deploy-staging`, potem `ml-model.yml` (inaczej odmowa `install-model.sh`).

Skutki zmian dla dowodu i liczb: hash zbioru obejmuje od teraz także kierunek `y`, więc hash
zbioru w manifeście artefaktu `200e2fe1ac3240eb` (`251c76d9…`, starsza definicja) nie
będzie równy hashowi tego samego zbioru liczonemu nowym kodem; artefakt i jego SHA-256 bez
zmian. W raporcie z 02.12.2026 (sekcja 3a) „model lepszy o 0,0002” wobec `baseline_50`
i `trend` jest według nowej reguły „bez różnicy”; przewaga nad `historical` (0,0086)
zostaje. Liczby raportu się nie zmieniają.

### Mutacje po poprawkach (03.12.2026)

Kopia pliku zmieniana skryptem w sesji asystenta (jedna zmiana, właściwe testy, przywrócenie
i sprawdzenie bajt w bajt); mutacje audytora odtworzone w tych samych miejscach, do tego
mutacje z recenzji `install-model.sh` (M16, M17, R1). **37 z 37 wykrytych.**

| Mutacja                                                             | Wynik   | Test, który pada                                           |
| ------------------------------------------------------------------- | ------- | ---------------------------------------------------------- |
| M01 embargo `floor` zamiast `ceil`                                  | wykryta | `test_embargo_is_one_percent_of_history`                   |
| M02 domyślne embargo 0                                              | wykryta | `test_default_split_matches_owner_decisions`               |
| M03 zbiór zamknięty 90 dni                                          | wykryta | `test_default_split_matches_owner_decisions`               |
| M07 model rozwojowy bez przerwy przed zbiorem zamkniętym            | wykryta | `test_purging_embargo_and_holdout`                         |
| M08 model produkcyjny: kalibracja bez przerwy                       | wykryta | `test_purging_embargo_and_holdout`                         |
| M09 warstwa 3 strażnika na wszystkich wierszach                     | wykryta | `test_leak_screen_sees_development_rows_only`              |
| M10 wybór kierunku po log-loss na zbiorze zamkniętym                | wykryta | `test_selection_uses_validation_only`                      |
| M10q wybór kwantyli po pinball na zbiorze zamkniętym                | wykryta | `test_selection_uses_validation_only`                      |
| M10ref punkty odniesienia zbioru zamkniętego z modelu produkcyjnego | wykryta | `test_references_from_training_rows_only`                  |
| M11 punkty odniesienia ze wszystkich wierszy                        | wykryta | `test_references_from_training_rows_only`                  |
| M13 CQR na danych uczących                                          | wykryta | `test_cqr_offsets_fitted_on_calibration_fragment_only`     |
| M20 strażnik jednostronny                                           | wykryta | `test_negative_trap_rejected_by_statistical_guard`         |
| M22 hash bez zwrotu                                                 | wykryta | `test_dataset_hash_covers_features_labels_and_definitions` |
| M22y hash bez kierunku                                              | wykryta | jak wyżej                                                  |
| M23 hash bez definicji etykiety i wersji fs-1p                      | wykryta | jak wyżej                                                  |
| M26 minimum cech 0                                                  | wykryta | `test_at_least_half_of_features_required`                  |
| M26b minimum cech 0,6                                               | wykryta | jak wyżej                                                  |
| M33 eksport bez sesji tylko do odczytu (Postgres, `-m db`)          | wykryta | `test_export_session_is_read_only`                         |
| M34 eksport świec po `--until` (Postgres, `-m db`)                  | wykryta | `test_export_command_matches_memory`                       |
| M38 wolumen modeli bez `:ro`                                        | wykryta | `test_worker_mounts_models_read_only`                      |
| M40 `StrictHostKeyChecking no`                                      | wykryta | `test_ml_model_installs_only_pinned_verified_artifact`     |
| M41 token w jobie trenującym                                        | wykryta | `test_ml_report_training_job_has_no_token`                 |
| M42 `sha256sum -c - \|\| true`                                      | wykryta | `test_ml_model_installs_only_pinned_verified_artifact`     |
| M43 zbiór zamknięty oceniany modelem produkcyjnym                   | wykryta | `test_holdout_scored_by_model_trained_on_development_rows` |
| P2a status zawsze „nie eksperymentalny”                             | wykryta | `test_experimental_flag_uses_out_of_sample_ece_like_e7`    |
| P2b status z samego zbioru zamkniętego                              | wykryta | jak wyżej                                                  |
| P2c próba ze wszystkich godzin zamiast 00:00 UTC                    | wykryta | jak wyżej                                                  |
| D4a próg przewagi 0                                                 | wykryta | `test_advantage_requires_margin`                           |
| D4b porównanie z E7 bez progu                                       | wykryta | `test_compare_advantage_requires_margin`                   |
| D7 raport z 16 znakami zamiast pełnego SHA-256                      | wykryta | `test_cli_train_end_to_end`                                |
| I1 `install-model.sh` bez odmowy przy innym przypięciu              | wykryta | `test_other_pin_refused_before_unpacking`                  |
| I2 odczyt przypięcia bez `</dev/null` (archiwum zjedzone)           | wykryta | `test_installs_after_check_and_restarts_when_pinned`       |
| I3 odmowa bez opróżnienia stdin (SIGPIPE nadawcy)                   | wykryta | `test_refusal_drains_stdin_no_sigpipe`                     |
| I4 kontrola przypięcia wyłączona                                    | wykryta | `test_other_pin_refused_before_unpacking`                  |
| M16 (recenzja) kontrola przypięcia za rozpakowaniem                 | wykryta | `test_other_pin_refused_before_unpacking`                  |
| M17 (recenzja) kontrola tylko przy nowej instalacji                 | wykryta | `test_other_pin_refused_also_for_existing_artifact`        |
| R1 błąd odczytu przypięcia bez opróżnienia stdin                    | wykryta | `test_pin_read_failure_drains_stdin`                       |

## Lekcje

Przeniesione do `docs/lekcje.md`, sekcja E8 (02.12.2026).

## Uproszczenia ścieżki pracy i ograniczenia

- Jeden horyzont (24 h), jeden model dla panelu 20 par, stała siatka 8 kombinacji (bez Optuny).
- Punkty odniesienia E8 do G7p są tymczasowe (stała 0,5, częstość wzrostów w treningu,
  klimatologia kwantyli).
- Etykiety godzinowe nakładają się; metryki główne na 00:00 UTC. CQR zakłada wymienność,
  której szereg czasowy nie spełnia (pokrycie raportowane, nie gwarantowane).
- Determinizm sprawdzony na jednej platformie i stałej liczbie wątków; zgodność bit w bit
  między x86_64 (runner) i arm64 (serwer) NIESPRAWDZONA (dlatego artefakt powstaje raz
  i jest kopiowany, a nie trenowany ponownie na serwerze).
- Strażnik statystyczny (warstwa 3) to heurystyka z progiem AUC 0,8; prawdziwa cecha
  o takiej sile też zostałaby odrzucona (na danych rynkowych nierealne, opisane w raporcie).
  Łapie tylko wyciek silny (AUC poza [0,2; 0,8]): w eksperymencie audytu 03.12.2026
  przechodziły pułapki o AUC 0,58–0,74 (zwrot następnej godziny, zwrot 6 h, przesunięte
  i zaszumione przyszłe zwroty). Wyciek częściowy łapią tylko warstwy 1 i 2, czyli dostawca
  cechy liczący z `MarketView` i uczciwie podający dostępność (test
  `test_weak_leak_passes_statistical_guard` dokumentuje tę granicę).
- Kryterium szumu (AUC w [0,45; 0,55]) dotyczy połączonych prognoz poza próbą; na samym
  zbiorze zamkniętym szum daje do 0,577 (ziarno 8, audyt), czego kryterium nie wymaga.
- Artefakt agenta to model uczony ponownie na wszystkich danych (także z okresu zbioru
  zamkniętego); jego kalibracja nie ma oceny poza próbą, sprawdzi ją Ledger na żywo.

## Przechodzi do ścieżki produktu (pełna G8)

Horyzonty 4 h i 7 d, MLflow (rejestr, `challenger`/`champion`, artefakty na R2), Optuna
(100 prób), SHAP w `facts`, Anomaly Agent, tryb cienia 14 dni i promocja (Diebold-Mariano),
monitoring dryfu (PSI), cotygodniowy retrening na A1, wydajność inferencji 150 par × 3
horyzonty ≤ 10 s.
