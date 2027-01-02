# GoatCash: komendy deweloperskie (E1.8). `make help` pokazuje listę.
SHELL := /bin/bash
.DEFAULT_GOAL := help
G ?=

.PHONY: signals-engine-test signals-db-test signals-api-test web-signals-test derivatives-test derivatives-alerts-unit-test alerts-test ansible-test help install tools dev lint audit fmt typecheck imports test db-migration-test image-migration-test iac-lint compose-staging-test backup-restore-test marketdata-normalization-test marketdata-dq-test marketdata-resilience-test marketdata-logic-test marketdata-db-test features-reference-test features-pit-test features-gaps-test features-determinism-test features-db-test features-perf-test api-schema-test api-security-test api-data-test api-db-test api-cache-test api-migration-test event-schemas-test agents-properties-test agents-contract-test agents-pit-test agents-reference-test ledger-reference-test agents-walkforward-test agents-db-test ml-determinism-test ml-leakage-test ml-signal-noise-test ml-reference-test ml-forecaster-test ml-report-test ml-export-db-test fusion-math-test fusion-properties-test fusion-risk-test fusion-freshness-test fusion-templates-test fusion-walkforward-test fusion-report-test fusion-db-test backtest-reference-test backtest-metrics-test backtest-lookahead-test backtest-stops-test backtest-signal-test backtest-performance-test backtest-api-test backtest-db-test backtest-coverage-test evidence-test gui-tokens-check gui-spec-check gui-mockups-check gui-wireframes web-component-test web-e2e-test web-a11y-test web-disclaimer-test web-api-types-test user-test-report-check openapi-lint openapi requirements-check build secrets-scan doctor gate shap-additivity-test shap-reference-test shap-determinism-test shap-pit-test shap-evidence-test auth-schema-drift auth-jwt-test auth-owner-test auth-limits-test auth-account-delete-test auth-e2e-test llm-validator-test llm-narrator-eval-test llm-chat-eval-test llm-generator-eval-test llm-injection-test llm-resilience-test llm-db-test llm-language-test llm-failover-test llm-narrations-500-test llm-news-classifier-test llm-quality-test events-study-test events-memory-test events-verifier-test events-calibration-test events-extraction-test events-persons-test events-latency-test web-ai-component-test web-ai-e2e-test web-ai-a11y-test web-ai-disclaimer-csp-test web-ai-mockups-check web-kino-e2e-test web-kino-no-webgl-test web-kino-motion-test web-kino-phone-test web-kino-data-test web-kino-assets-test web-kino-tokens-check web-kino-consistency-test backtest-dsl-reference-test backtest-dsl-api-test backtest-performance-g11-test backtest-overfit-test

help: ## Lista komend
	@grep -E '^[a-zA-Z_-]+:.*?## ' $(MAKEFILE_LIST) | awk 'BEGIN {FS = ":.*?## "}; {printf "  \033[36m%-14s\033[0m %s\n", $$1, $$2}'

install: ## Instaluje zależności Python i Node oraz hooki pre-commit
	uv sync --frozen
	pnpm install --frozen-lockfile
	uv run pre-commit install

dev: ## Uruchamia frontend w trybie developerskim (backend dochodzi w E3/E6)
	pnpm --filter @goatcash/web dev

lint: ## Lint i format (ruff, Biome)
	uv run ruff check .
	uv run ruff format --check .
	pnpm lint

tools: ## Narzędzia bramek w wersjach z CI (przypięte, sumy SHA-256) do .tools/bin
	./scripts/ci/install-tools.sh .tools

audit: ## Statyczna kontrola: shellcheck, hadolint, actionlint, zizmor
	./scripts/audit.sh

fmt: ## Automatyczne formatowanie
	uv run ruff check --fix .
	uv run ruff format .
	pnpm format

typecheck: ## Typy: pyright (strict) i tsc
	uv run pyright
	pnpm typecheck

imports: ## Granice modułów (import-linter)
	uv run lint-imports

test: ## Testy jednostkowe z pokryciem
	uv run pytest -n auto --cov --cov-report=term --cov-report=xml
	pnpm test

db-migration-test: ## Migracje w obie strony na czystym Postgresie z Timescale (Docker; bramka G2)
	mkdir -p reports/gates
	uv run pytest -m migration --junitxml=reports/gates/migration-junit.xml services/platform/tests/migrations

iac-lint: ## Terraform (fmt, validate, tflint), trivy config, ansible-lint; autotest na wzorcach (G3)
	./scripts/iac-lint.sh

compose-staging-test: ## Compose staging: wdrożenie, test dymny, kopia, rollback na zepsutym obrazie (Docker; G3)
	./scripts/compose_staging_test.sh

backup-restore-test: ## pgBackRest: pełna+przyrostowa+WAL, odtworzenie i PITR, sumy wszystkich tabel (Docker; G3, F-02)
	./scripts/backup_restore_test.sh

.PHONY: production-config-test production-readiness-check
production-config-test: ## Produkcja: render z plików stagingu, adresy testu dymnego, deploy-production.yml (bez sieci i sekretów; G16)
	uv run pytest --no-cov scripts/tests/test_production.py scripts/tests/test_check_readiness.py

production-readiness-check: ## Lista gotowości G16 odhaczona w 100% z dowodami (docs/produkcja/gotowosc.md; G16)
	uv run --frozen python scripts/check_readiness.py

ansible-test: ## Ansible site.yml na kontenerze Ubuntu 24.04 z systemd: 2 przebiegi, stan serwera (Docker; G3)
	./scripts/ansible_test.sh

image-migration-test: ## Obraz platformy uruchamia migracje na Postgresie z Timescale (Docker; bramka G3)
	uv run pytest -m image services/platform/tests/image

marketdata-normalization-test: ## Normalizacja na nagranych odpowiedziach OKX i Bybit, kasety obu giełd (G4p)
	uv run pytest --no-cov -m "fixtures_complete or not (db or migration or image)" services/platform/tests/marketdata/test_normalization.py

marketdata-dq-test: ## DQ: 200 wstrzykniętych błędów, fałszywe alarmy, reguły z wartościami referencyjnymi (G4p)
	uv run pytest --no-cov -s services/platform/tests/marketdata/test_dq_injection.py services/platform/tests/marketdata/test_dq_rules.py

marketdata-resilience-test: ## 429, błąd sieci, przerwanie i wznowienie, awarie TCP i przerwa 10 min (G4p, G4)
	uv run pytest --no-cov services/platform/tests/marketdata/test_resilience.py services/platform/tests/marketdata/test_network_faults.py

marketdata-logic-test: ## Luki, kompletność, cena referencyjna, candle.closed, raport danych (G4p)
	uv run pytest --no-cov services/platform/tests/marketdata/test_gaps_refprice_events.py services/platform/tests/marketdata/test_ingest.py

marketdata-g4-test: ## Test kontraktowy API, weryfikacja z giełdą, limit zapytań, dane makro (G4)
	uv run pytest --no-cov services/platform/tests/marketdata/test_contract.py services/platform/tests/marketdata/test_verify.py services/platform/tests/marketdata/test_ratelimit.py services/platform/tests/marketdata/test_macro.py services/platform/tests/marketdata/test_runtime.py

marketdata-universe-g4: ## Uniwersum zgodne z kryterium G4: ≥ 150 par i 4 giełdy (G4)
	uv run python -c "from goatcash.marketdata.api import SOURCES, load_universe as l; u = l(); n, g = len(set(u.symbols)), set(u.exchanges); print(f'uniwersum: {n} par, giełdy {sorted(g)}'); raise SystemExit(0 if n >= 150 and len(g) >= 4 and g <= set(SOURCES) else 1)"

marketdata-db-test: ## marketdata na Postgresie z Timescale i Valkey w kontenerach, konto goatcash_ingest z jawnymi uprawnieniami (Docker; G4p)
	uv run pytest --no-cov -m db services/platform/tests/marketdata/test_pgstore.py
	uv run pytest --no-cov -m db services/platform/tests/marketdata/test_read_timeout_db.py
	uv run pytest --no-cov -m db services/platform/tests/marketdata/test_writer_role_script.py -k "not worker"

features-reference-test: ## Cechy fs-1p vs TA-Lib, czysty Python i przykłady ręczne, dane syntetyczne i prawdziwe (G5p)
	uv run pytest --no-cov services/platform/tests/features/test_reference.py

features-pit-test: ## Brak zaglądania w przyszłość: 1000 losowych chwil, replay known_at, mutacje (G5p, F-07)
	uv run pytest --no-cov services/platform/tests/features/test_point_in_time.py services/platform/tests/features/test_view.py

features-gaps-test: ## Braki danych: NaN + status, bez interpolacji, DQ E4, mutacja wypełniania luk (G5p)
	uv run pytest --no-cov services/platform/tests/features/test_gaps.py

features-determinism-test: ## Dwa pełne przeliczenia historii bit w bit, wersja zbioru cech (G5p, F-08)
	uv run pytest --no-cov services/platform/tests/features/test_determinism.py

features-db-test: ## Cechy w Postgresie z Timescale i Valkey: zapis bit w bit, outbox, konsument (Docker; G5p)
	uv run pytest --no-cov -m db services/platform/tests/features/test_feature_db.py

features-perf-test: ## Cykl fs-1 dla 150 par <= 60 s, okno zakotwiczone, odczyt z oknem = pełny (Docker; E5-5)
	uv run pytest --no-cov -m db -s services/platform/tests/features/test_feature_perf_db.py

api-schema-test: ## Schemathesis: API v1 zgodne z OpenAPI, 0 odpowiedzi niezgodnych, 0 błędów 5xx (G6p, F-09)
	uv run pytest --no-cov services/platform/tests/api/test_api_schemathesis.py

api-security-test: ## Nagłówki bezpieczeństwa na każdej odpowiedzi i CORS tylko dla app.goatcash.app (G6p)
	uv run pytest --no-cov services/platform/tests/api/test_api_security.py

api-data-test: ## Endpointy rynkowe: świece = candles_ref, 4h/1d vs niezależne przeliczenie, paginacja, błędy (G6p)
	uv run pytest --no-cov services/platform/tests/api/test_api_market.py services/platform/tests/test_http_api.py

api-db-test: ## API na Postgresie z Timescale i Valkey: baza = pamięć, prawdziwy ensure-api-role.sh, Schemathesis, cache XREAD, miejsca strumienia dla kilku procesów (Docker; G6p)
	uv run pytest --no-cov -m db services/platform/tests/api/test_api_db.py services/platform/tests/api/test_api_overview_plan_db.py services/platform/tests/api/test_api_role_script.py services/platform/tests/api/test_api_cache_valkey.py services/platform/tests/api/test_api_stream_ws_valkey.py

api-cache-test: ## Cache Valkey (atrapa): trafienie, unieważnianie po candle.closed, wyścig, brak Valkey, TTL (G6p)
	uv run pytest --no-cov services/platform/tests/api/test_api_cache.py

api-migration-test: ## Migracja 0005 w górę i w dół z danymi, bez utraty danych (Docker; G6p)
	uv run pytest --no-cov -m migration services/platform/tests/migrations/test_migration_0005.py

event-schemas-test: ## JSON Schema zdarzeń: poprawne przykłady przechodzą, błędne odrzucone (G2)
	uv run pytest packages/contracts/tests/test_event_schemas.py

agents-properties-test: ## Agenci: właściwości na danych syntetycznych (trend, skok zmienności, reżim, analogie; od G7: OU, poziomy, punkty odniesienia, DQ) (G7p, G7)
	uv run pytest --no-cov services/platform/tests/agents/test_agent_properties.py services/platform/tests/agents/test_agent_properties_e7.py

.PHONY: agents-kalman-ou-test agents-performance-test agents-derivatives-test

.PHONY: fusion-ablation-test fusion-golden-test fusion-g9-condition

fusion-ablation-test: ## Fuzja: ablacje i udział Shapleya agentów (efektywność, wzór ręczny, sygnał vs szum) (G9)
	uv run pytest --no-cov services/platform/tests/fusion/test_fusion_ablation.py

fusion-golden-test: ## Fuzja: 1000 ocen wzorcowych (golden files), zmiana = przepisanie z uzasadnieniem w PR (G9)
	uv run pytest --no-cov services/platform/tests/fusion/test_fusion_golden.py

fusion-g9-condition: ## Fuzja: przypięte parametry mają metodę fusion (Brier fuzji ≤ najlepszy agent), warunek G9
	GOATCASH_G9_CONDITION=1 uv run pytest --no-cov services/platform/tests/fusion/test_fusion_g9_condition.py

.PHONY: ml-horizons-test ml-inference-test

ml-horizons-test: ## ML: horyzonty 4 h i 7 d (etykiety, purging, artefakt, agenci) (G8)
	uv run pytest --no-cov services/platform/tests/ml/test_ml_horizons.py -k "not inference"

ml-inference-test: ## ML: inferencja z SHAP, 150 par × 3 horyzonty ≤ 10 s (G8)
	uv run pytest --no-cov -s services/platform/tests/ml/test_ml_horizons.py -k inference

agents-kalman-ou-test: ## Agenci: filtr Kalmana i Ornstein-Uhlenbeck na szeregach syntetycznych (κ ±10%, zbieżność, statsmodels) (G7)
	uv run pytest --no-cov services/platform/tests/agents/test_agent_kalman_ou.py

agents-derivatives-test: ## Agent Derivatives (funding, OI, przegrzanie) i raport ciągłości 14 dni (G7)
	uv run pytest --no-cov services/platform/tests/agents/test_agent_derivatives.py services/platform/tests/agents/test_agent_continuity.py

agents-performance-test: ## Agenci: wszyscy dla 150 par (2 lata historii) ≤ 60 s od features.ready (G7)
	GOATCASH_PERF_TEST=1 uv run pytest --no-cov -s services/platform/tests/agents/test_agent_performance.py

agents-contract-test: ## Dowody agentów zgodne z Evidence v1, evidence.published v2, rejestr YAML, tylko MarketView (G7p, F-12)
	uv run pytest --no-cov services/platform/tests/agents/test_agent_contract.py packages/contracts/tests/test_event_schemas.py

agents-pit-test: ## Agenci: replay na danych obciętych do t = dowód z pełnych danych, mutacje (G7p)
	uv run pytest --no-cov services/platform/tests/agents/test_agent_pit.py

agents-reference-test: ## Agenci: GARCH/EWMA vs arch, HMM vs ręczny forward i statsmodels, regresja, kNN vs sklearn (G7p)
	uv run pytest --no-cov services/platform/tests/agents/test_agent_reference.py services/platform/tests/agents/test_agent_outputs.py

ledger-reference-test: ## Forecast Ledger = ręczne przeliczenie 200 prognoz do 1e-12 i sklearn (G7p, F-13)
	uv run pytest --no-cov services/platform/tests/ledger/test_ledger_reference.py

agents-walkforward-test: ## Kalibracja walk-forward i raport Brier/ECE vs punkty odniesienia (kasety E4) (G7p)
	uv run pytest --no-cov services/platform/tests/agents/test_agent_walkforward.py

agents-db-test: ## Dowody, worker i Evaluator na Postgresie z Timescale, konto goatcash_worker z jawnymi uprawnieniami (Docker; G7p)
	uv run pytest --no-cov -m db services/platform/tests/agents/test_agent_db.py services/platform/tests/agents/test_agent_latest_db.py
	uv run pytest --no-cov -m db services/platform/tests/marketdata/test_writer_role_script.py -k "not ingest"

ml-determinism-test: ## ML: dwa treningi z tym samym hashem danych i seedem = identyczne predykcje (G8p, F-14)
	uv run pytest --no-cov services/platform/tests/ml/test_ml_determinism.py

ml-leakage-test: ## ML: cecha-pułapka odrzucona, etykieta po horyzoncie, purging, embargo, zbiór zamknięty, przepływ danych w treningu (G8p)
	uv run pytest --no-cov services/platform/tests/ml/test_ml_leakage.py services/platform/tests/ml/test_ml_splits.py services/platform/tests/ml/test_ml_pipeline_flow.py

ml-signal-noise-test: ## ML: AUC > 0,6 na sygnale, AUC w [0,45; 0,55] na szumie (G8p)
	uv run pytest --no-cov -s services/platform/tests/ml/test_ml_signal_noise.py

ml-reference-test: ## ML: metryki, kalibracja izotoniczna, CQR vs sklearn i rachunek ręczny; właściwości (G8p)
	uv run pytest --no-cov services/platform/tests/ml/test_ml_reference.py

ml-forecaster-test: ## ML: ml_forecaster w rejestrze E7, Evidence v1, replay, artefakt, install-model.sh (G8p)
	uv run pytest --no-cov services/platform/tests/ml/test_ml_forecaster.py services/platform/tests/ml/test_ml_registry.py services/platform/tests/ml/test_ml_install_model.py

ml-report-test: ## ML: raport walk-forward kompletny, porównanie z Ledgerem i agentami E7, CLI (G8p)
	uv run pytest --no-cov services/platform/tests/ml/test_ml_report.py services/platform/tests/ml/test_ml_compare.py

ml-export-db-test: ## ML: eksport świec z Postgresa z Timescale, sesja tylko do odczytu (Docker; G8p)
	uv run pytest --no-cov -m db services/platform/tests/ml/test_ml_export_db.py

fusion-math-test: ## Fuzja: matematyka zgodna z ręcznym przeliczeniem do 1e-9 (Fraction, Decimal, sklearn, scipy) (G9p)
	uv run pytest --no-cov services/platform/tests/fusion/test_fusion_math.py

fusion-properties-test: ## Fuzja: zgodni agenci → ta sama strona, waga 0 bez wpływu, wynik w [0, 1] (Hypothesis) (G9p)
	uv run pytest --no-cov services/platform/tests/fusion/test_fusion_properties.py

fusion-risk-test: ## Ocena ryzyka: tabela przypadków reguł 100% zgodna, wszystkie kombinacje (G9p, F-16)
	uv run pytest --no-cov services/platform/tests/fusion/test_fusion_risk.py

fusion-freshness-test: ## Ocena: brak dowodu agenta → adnotacja, nigdy nieaktualny dowód; informacja o braku porady (G9p)
	uv run pytest --no-cov services/platform/tests/fusion/test_fusion_assessment.py services/platform/tests/fusion/test_fusion_store.py

fusion-templates-test: ## Komunikaty: 0 szablonów z trybem rozkazującym albo słowami decyzyjnymi; informacja o braku porady w 100% odpowiedzi API z oceną (G9p, F-37)
	uv run pytest --no-cov services/platform/tests/fusion/test_fusion_messages.py services/platform/tests/api/test_api_assessment.py

fusion-walkforward-test: ## Walk-forward fuzji: każda warstwa bez zaglądania w przyszłość, reguły P1, P3, reguła awaryjna (G9p)
	uv run pytest --no-cov services/platform/tests/fusion/test_fusion_walkforward.py

fusion-report-test: ## Raport Brier fuzji vs najlepszy agent, UTC, blok ML, CLI od świec (G9p, F-15)
	uv run pytest --no-cov services/platform/tests/fusion/test_fusion_report.py

fusion-db-test: ## Oceny na Postgresie z Timescale: worker kontem goatcash_worker, assessment.updated v2, tylko dowody z chwili oceny, DQ, odczyt API (plan z dolną granicą czasu) (Docker; G9p)
	uv run pytest --no-cov -m db services/platform/tests/agents/test_agent_assessment_db.py services/platform/tests/fusion/test_fusion_reader_db.py

signals-engine-test: ## Sygnały: etykieta trzech barier, strateg, strażnik, rozliczenie, model, sygnał i szum, brak zaglądania w przyszłość, ścieżki (G19a)
	uv run pytest --no-cov services/platform/tests/signals

signals-db-test: ## Sygnały: Ledger na Postgresie (200 rozliczeń, idempotencja, zapis po fakcie), dziennik carry (S9), migracje 0010 i 0012, konta worker i api (G19a)
	uv run pytest --no-cov -m "db or migration" services/platform/tests/signals/test_signals_store_db.py services/platform/tests/signals/test_signals_carry_db.py services/platform/tests/migrations/test_migration_0012.py services/platform/tests/migrations/test_migration_0010.py services/platform/tests/marketdata/test_writer_role_script.py services/platform/tests/api/test_api_role_script.py

signals-api-test: ## Sygnały: API sygnałów i ścieżek przyszłości, Schemathesis, disclaimer (G19a)
	uv run pytest --no-cov services/platform/tests/api/test_api_signals.py services/platform/tests/api/test_api_future.py services/platform/tests/api/test_api_schemathesis.py

# Mózg AI, krok M1 (E20a, ADR-0012): bramka G20a (testy.md 3c); część na serwerze: dowód
# z workflow stream-report.yml (raport 7 dni z --require-pass, blok evidence w gates/G20a.yaml).
.PHONY: stream-adapters-test stream-dq-test stream-archive-test stream-history-test stream-news-test brain-status-test
stream-adapters-test: ## Mózg AI M1: adaptery WebSocket OKX i Bybit na kasetach ze staging, arkusz z migawki i zmian = niezależne odtworzenie (Hypothesis), minuty (G20a)
	uv run pytest --no-cov services/platform/tests/stream/test_stream_parse.py services/platform/tests/stream/test_stream_cassette.py services/platform/tests/stream/test_stream_book_minute.py

stream-dq-test: ## Mózg AI M1: kontrola jakości wykrywa 100% wstrzykniętych dziur, duplikatów, absurdalnych cen, opóźnień > 30 s (≥ 200 przypadków Hypothesis), ponowne łączenie (G20a)
	uv run pytest --no-cov services/platform/tests/stream/test_stream_dq_transport.py

stream-archive-test: ## Mózg AI M1: archiwum surowe, proces stream, dzienne tabele Parquet = potok na żywo (te same świece i cechy), pliki stanu (G20a)
	uv run pytest --no-cov services/platform/tests/stream/test_stream_runner.py services/platform/tests/stream/test_stream_compact.py services/platform/tests/stream/test_stream_status.py

stream-history-test: ## Mózg AI M1: historia 1 min z REST (OKX, Bybit, kontrakty kwartalne), funding i OI (M45), pełne likwidacje OKX z REST (M50), raport 7 dni: dziury uzupełnione z REST, WS = REST 1e-9, progi (G20a)
	uv run pytest --no-cov services/platform/tests/stream/test_stream_history.py services/platform/tests/stream/test_stream_derivs_history.py services/platform/tests/stream/test_stream_liq_rest.py services/platform/tests/stream/test_stream_report.py

stream-news-test: ## Mózg AI M1: ingest RSS i ogłoszeń giełd bez LLM, 100% pól na kasetach (G20a)
	uv run pytest --no-cov services/platform/tests/stream/test_stream_news.py

brain-status-test: ## Mózg AI M1: GET /v1/brain/data-status z plików stanu (wrogie pliki, tylko https), zakładka /mozg (Vitest) (G20a, M39)
	uv run pytest --no-cov services/platform/tests/api/test_api_brain.py
	pnpm --filter @goatcash/web exec vitest run lib/mozg.test.ts

# Mózg AI, krok M2 (E20b, ADR-0012): bramka G20b (testy.md 3c); część na serwerze: dowód
# z workflow lab-report.yml (raport strategii odniesienia na historii, gates/G20b.yaml).
.PHONY: lab-ledger-test lab-replay-test lab-features-test lab-stats-test
lab-ledger-test: ## Mózg AI M2: księga Decimal i prowizje, model wypełnień, silnik zdarzeniowy (≥ 20 scenariuszy ręcznych, Hypothesis) (G20b)
	uv run pytest --no-cov services/platform/tests/bot_core services/platform/tests/backtest/test_minute_fills.py services/platform/tests/backtest/test_minute_engine.py

lab-replay-test: ## Mózg AI M2: kaseta ze staging = backtest (te same zlecenia i wypełnienia) (G20b)
	uv run pytest --no-cov services/platform/tests/backtest/test_minute_replay.py

lab-features-test: ## Mózg AI M2: cechy minutowe fm-1 (referencja 1e-9, bez zaglądania w przyszłość), znikające zlecenia ≥ 90% przy ≤ 5% (G20b)
	uv run pytest --no-cov services/platform/tests/features/test_minute_features.py services/platform/tests/features/test_vanishing.py

lab-stats-test: ## Mózg AI M2: rejestr prób, DSR i PBO niezależnie, Monte Carlo, strategie odniesienia, raport laboratorium (G20b)
	uv run pytest --no-cov services/platform/tests/backtest/test_lab_stats.py services/platform/tests/backtest/test_lab_registry_baselines.py services/platform/tests/backtest/test_lab_report.py

# Mózg AI, krok M3 (E20c, ADR-0012): bramka G20c (testy.md 3c); część na serwerze: dowód
# z workflow brain-frozen.yml (raport zamrożonego okresu, gates/G20c.yaml).
.PHONY: brain-labels-test brain-components-test brain-signal-test brain-study-test
brain-labels-test: ## Mózg AI M3: etykiety w R = silnik M2 świeca po świecy, skanery, epizody (G20c)
	uv run pytest --no-cov services/platform/tests/brain/test_labels_scanners.py

brain-components-test: ## Mózg AI M3: zespół, ACI/EnbPI, kalibracja, Venn-Abers, nowość, dowód, meta-labeling, klasy (G20c)
	uv run pytest --no-cov services/platform/tests/brain/test_ensemble.py services/platform/tests/brain/test_evidence_novelty.py services/platform/tests/brain/test_calibration_classes.py services/platform/tests/brain/test_windows_enbpi.py

brain-signal-test: ## Mózg AI M3: szum bez kart A/B na 300 przebiegach, przewaga wykryta w ≥ 80% (zasada 8, G20c)
	uv run pytest --no-cov services/platform/tests/brain/test_signal_and_noise.py

brain-study-test: ## Mózg AI M3: okna z embargiem, cechy w chwili decyzji, badanie rodziny, zamrożony okres (G20c)
	uv run pytest --no-cov services/platform/tests/brain/test_study.py services/platform/tests/brain/test_cli.py

# Mózg AI, krok M4 (E21a, ADR-0014): bramka G21a (testy.md 3c); część na serwerze: dowody
# z workflow brain-regime.yml i brain-crash.yml (gates/G21a.yaml).
.PHONY: brain-guard-test brain-class-test brain-decision-test brain-live-test brain-store-test brain-desk-test brain-critic-test brain-idea-test brain-imports-test
brain-guard-test: ## Mózg AI M4: strażnik ryzyka i limity (równo na limicie i ponad, 1000 losowych ciągów kart i cen, zatrzaski, 24 h) (G21a)
	uv run pytest --no-cov services/platform/tests/bot_core/test_guard.py services/platform/tests/bot_core/test_guard_sequences.py services/platform/tests/bot_core/test_limits.py

brain-class-test: ## Mózg AI M4: klasa A/B tylko dla rodziny po części ekonomicznej G20c (G21a)
	uv run pytest --no-cov services/platform/tests/brain/test_proven.py

brain-decision-test: ## Mózg AI M4: silnik decyzji, wzorzec 400 cykli, kontrakt JSON karty, łańcuch dziennika, detektor reżimu (G21a)
	uv run pytest --no-cov services/platform/tests/brain/test_decision_engine.py services/platform/tests/brain/test_ledger.py services/platform/tests/brain/test_regime.py

brain-live-test: ## Mózg AI M4: dane z giełd co minutę, okazje jak w laboratorium, pętla, pomiar detektora na historii (G21a)
	uv run pytest --no-cov services/platform/tests/brain/test_feed.py services/platform/tests/brain/test_live.py services/platform/tests/brain/test_service.py services/platform/tests/brain/test_regime_cli.py

brain-desk-test: ## Mózg AI BA4: biurko papierowe w cieniu jak w laboratorium, koszty ×2 co do grosza, strażnik w sztucznych krachach (G21a)
	uv run pytest --no-cov services/platform/tests/brain/test_desk.py services/platform/tests/brain/test_results.py services/platform/tests/brain/test_crash.py services/platform/tests/brain/test_crash_live.py services/platform/tests/brain/test_plans.py

brain-critic-test: ## Mózg AI BA5: krytyk: wstrzyknięta przyczyna strat, szum, prawdziwa poprawka, granice prób (G21a)
	uv run pytest --no-cov services/platform/tests/brain/test_critic.py

brain-idea-test: ## Mózg AI BA7: pomysł na koncie papierowym, zlecenia godzina po godzinie = zlecenia backtestu (G21a)
	uv run pytest --no-cov services/platform/tests/backtest/test_bt_paper.py services/platform/tests/api/test_api_paper.py

brain-imports-test: ## Mózg AI M4: strażnik ryzyka nie zależy od modeli ani od Mózgu AI (import-linter) (G21a)
	uv run lint-imports

brain-store-test: ## Mózg AI M4: dziennik w bazie, 100 losowych decyzji policzonych od nowa, porównaj i zamień, tylko dopisywanie, polecenie replay, konto goatcash_brain (Docker) (G21a)
	uv run pytest --no-cov -m migration services/platform/tests/migrations/test_migration_0031.py
	uv run pytest --no-cov -m db services/platform/tests/brain/test_brain_role_db.py services/platform/tests/brain/test_replay_db.py

.PHONY: brain-owner-test
brain-owner-test: ## Mózg AI BA8: prośby z panelu, „zatrzymaj” przed cyklem, wznowienie tylko na serwerze, konta bazy (Docker) (G21b)
	uv run pytest --no-cov -m db services/platform/tests/brain/test_owner_db.py

.PHONY: brain-screen-test
brain-screen-test: ## Mózg AI BA8: liczby na ekranie jak w dzienniku, tylko administrator, prośby (Docker) (G21b)
	uv run pytest --no-cov services/platform/tests/api/test_api_brain_desk.py
	uv run pytest --no-cov -m db services/platform/tests/brain/test_screen_db.py

.PHONY: web-brain-desk-test
web-brain-desk-test: ## Mózg AI BA8: ekran biurka w przeglądarce (administrator, prośby, stany, 390 px, axe) i teksty (G21b)
	rm -rf apps/web/e2e/.out/teksty
	pnpm --filter @goatcash/web exec vitest run lib/biurko.test.ts
	$(PLAYWRIGHT) e2e/biurko.spec.ts
	uv run python scripts/web_text_check.py --biurko

# Mózg AI, krok M5 (E21b, ADR-0014 D3): część bramki G21b.
.PHONY: brain-team-test
brain-team-test: ## Mózg AI BA6: agenci liczący dowody, kontrakt głosów, plik minut, dziennik bez zmian (G21b)
	uv run pytest --no-cov services/platform/tests/brain/test_team.py services/platform/tests/brain/test_service.py services/platform/tests/stream/test_stream_status.py

.PHONY: onchain-decode-test onchain-operators-test onchain-impact-test onchain-score-test onchain-scan-test onchain-api-test

onchain-decode-test: ## Skaner Solana: dekodery kont (krzywa pump.fun, pula PumpSwap, SPL), base58, PDA i krzywa ed25519, publiczny interfejs (G18)
	uv run pytest --no-cov services/platform/tests/onchain/test_onchain_decode.py services/platform/tests/onchain/test_onchain_api.py

onchain-operators-test: ## Skaner Solana: operatorzy na syntetycznych grafach (Hypothesis: wszystkie grupy, 0 fałszywych połączeń), giełdy nie sklejają portfeli (G18)
	uv run pytest --no-cov services/platform/tests/onchain/test_onchain_operators.py

onchain-impact-test: ## Skaner Solana: wzór wpływu sprzedaży = symulacja puli x*y=k (różnica < 1e-9) (G18)
	uv run pytest --no-cov services/platform/tests/onchain/test_onchain_impact.py

onchain-score-test: ## Skaner Solana: ocena 0-100 z jawnymi wagami, flagi, skan niepełny nigdy czysty, AUC, ECE, Platt, raport z regułą twórcy (G18)
	uv run pytest --no-cov services/platform/tests/onchain/test_onchain_score.py services/platform/tests/onchain/test_onchain_calibration.py

onchain-scan-test: ## Skaner Solana: skan na atrapie sieci, strumień PumpPortal z kasety, odporność (429, zerwanie, brak sieci), budżet kredytów <= 80% (G18)
	uv run pytest --no-cov services/platform/tests/onchain/test_onchain_scan.py services/platform/tests/onchain/test_onchain_stream.py services/platform/tests/onchain/test_onchain_rpc.py

onchain-api-test: ## Skaner Solana: API skanu (logowanie, 503 bez klucza, limit dzienny 429, cache), serwis skanów, dowód OnChainRisk ze schematem, porównanie z eksploratorem, Telegram, CLI (G18)
	uv run pytest --no-cov services/platform/tests/onchain/test_onchain_service.py services/platform/tests/api/test_api_onchain.py

web-signals-test: ## Sygnały w panelu: logika planu i kalkulatora (Vitest), atrapa API zgodna z OpenAPI (G19b)
	pnpm --filter @goatcash/web exec vitest run lib/sygnaly.test.ts components/PlanTransakcji.test.tsx lib/kino/trasy.test.ts test/spojnosc-kina.test.ts
	uv run python scripts/web_fixtures_check.py

derivatives-test: ## Derywaty: stronicowanie Bybit i OKX, zapis od ostatniej wartości, Postgres, cechy point-in-time (G19c)
	uv run pytest --no-cov -m "db or not db" services/platform/tests/marketdata/test_derivatives.py services/platform/tests/signals/test_signals_model.py -k "derivative or bybit or okx or job or postgres"

derivatives-alerts-unit-test: ## Derywaty i powiadomienia bez bazy (adaptery na atrapie API, cechy point-in-time, kolejka w pamięci; G19c także na macOS)
	uv run pytest --no-cov services/platform/tests/marketdata/test_derivatives.py services/platform/tests/alerts/test_alerts_notify.py

alerts-test: ## Powiadomienia: podwójne zdarzenie i restart = jedno powiadomienie, token poza błędami, kolejka na Postgresie, migracja 0011 (G19c)
	uv run pytest --no-cov -m "db or migration or not db" services/platform/tests/alerts/test_alerts_notify.py services/platform/tests/migrations/test_migration_0011.py

# E13 (rozmowa 08 ścieżki produktu): alerty użytkowników, bramka G13 (gates/G13.yaml)
.PHONY: alerts-rules-test alerts-delivery-test alerts-db-test alerts-flood-test alerts-latency-test

alerts-rules-test: ## Alerty E13: tabela przypadków każdego typu reguły z histerezą, właściwości ewaluatora (G13)
	uv run pytest --no-cov services/platform/tests/alerts/test_alerts_rules.py

alerts-delivery-test: ## Alerty E13: dokładnie raz w pamięci (podwójne zdarzenie, awaria workera, test właściwości), awaria kanału, kanały na atrapie HTTP (G13, F-27)
	uv run pytest --no-cov services/platform/tests/alerts/test_alerts_delivery.py services/platform/tests/alerts/test_alerts_telegram.py

alerts-db-test: ## Alerty E13 na Postgresie: dokładnie raz przy dwóch workerach i restarcie w trakcie wysyłki, wyłączenie kanału, migracja 0026 (G13, F-27)
	uv run pytest --no-cov -m "db or migration" services/platform/tests/alerts/test_alerts_db.py services/platform/tests/migrations/test_migration_0026.py services/platform/tests/migrations/test_migration_0028.py

alerts-flood-test: ## Alerty E13: zalew (krach: 150 aktywów zmienia reżim naraz), grupowanie, limit na godzinę, ciche godziny, podsumowanie dzienne, alerty systemowe (G13)
	uv run pytest --no-cov services/platform/tests/alerts/test_alerts_guard.py

alerts-latency-test: ## Alerty E13 na Postgresie kontem goatcash_alerts: 1000 reguł, strumień ocen, p95 od oceny do wysłania ≤ 60 s, 0 duplikatów i 0 zgubionych; uprawnienia konta (G13, F-27)
	uv run pytest --no-cov -s -m db services/platform/tests/alerts/test_alerts_role_db.py

backtest-reference-test: ## Backtest: 3 strategie referencyjne = niezależne przeliczenie (TA-Lib, Fraction), EMA = EMA cech (G11p, F-22)
	uv run pytest --no-cov services/platform/tests/backtest/test_bt_reference.py -k "not touching and not gap_through"

backtest-metrics-test: ## Backtest: metryki = wzory na znanych seriach do 1e-6 (ręcznie, Fraction, statistics, numpy) (G11p)
	uv run pytest --no-cov services/platform/tests/backtest/test_bt_metrics.py

backtest-lookahead-test: ## Backtest: strategie-pułapki → LookAheadError w 100% przypadków, bufor = MarketView(as_of) (G11p, F-23)
	uv run pytest --no-cov services/platform/tests/backtest/test_bt_lookahead.py services/platform/tests/backtest/test_bt_context.py

backtest-stops-test: ## Backtest: świeca dotykająca SL i TP = SL, luka przez SL, TP (G11p)
	uv run pytest --no-cov services/platform/tests/backtest/test_bt_reference.py -k "touching or gap_through"

backtest-signal-test: ## Backtest: strategia oceny E9 tylko z ocen znanych w chwili decyzji; walidacja konfiguracji (G11p)
	uv run pytest --no-cov services/platform/tests/backtest/test_bt_assessment.py services/platform/tests/backtest/test_bt_config.py

backtest-performance-test: ## Backtest: 1 aktywo, 1 h, 3 lata ≤ 10 s (G11p)
	uv run pytest --no-cov -s services/platform/tests/backtest/test_bt_performance.py

backtest-api-test: ## POST /v1/backtests: wynik = silnik, krzywa, uwagi opisowe, limity (zakres, 2 naraz, czas, 4096 B), CORS POST (G11p)
	uv run pytest --no-cov services/platform/tests/api/test_api_backtests.py services/platform/tests/api/test_api_security.py services/platform/tests/backtest/test_bt_data.py

backtest-db-test: ## Backtest na Postgresie z Timescale: baza = pamięć, plan bez fragmentów spoza zakresu, konto tylko do odczytu (Docker; G11p)
	uv run pytest --no-cov -m db services/platform/tests/backtest/test_bt_data_db.py

backtest-coverage-test: ## Backtest: pokrycie modułu ≥ 95% (testy.md, definicja ukończenia) (G11p)
	uv run pytest --cov=goatcash.backtest --cov-report=term-missing --cov-fail-under=95 -p no:cacheprovider services/platform/tests/backtest

backtest-dsl-reference-test: ## Backtest: pełny DSL (RSI, stały SL/TP, rebalans, short, trailing, czas, wielkość, limity) = niezależne przeliczenie (G11, F-22)
	uv run pytest --no-cov services/platform/tests/backtest/test_bt_dsl.py

backtest-dsl-api-test: ## API backtestu z pełnym DSL: bloki = silnik, szablony, reżimy, CSV, cache, fuzzing DSL bez 500 (G11)
	uv run pytest --no-cov services/platform/tests/api/test_api_backtests_dsl.py

backtest-performance-g11-test: ## Backtest: 1 aktywo, 1 h, 5 lat ≤ 10 s, 5 strategii referencyjnych i wszystkie bloki DSL (G11)
	uv run pytest --no-cov -s services/platform/tests/backtest/test_bt_performance_g11.py

learning-labels-test: ## Learning: etykiety trzech barier tylko z danych po wejściu, cecha-pułapka z przyszłości odrzucona (G11a)
	uv run pytest --no-cov services/platform/tests/learning/test_learning_labels.py

learning-loop-test: ## Learning: bandyta (≥ 80% najlepszej po 500 rundach), strojenie ±20% powtarzalne, powrót polityki w ≤ 1 cykl z alertem, filtr z przewagą albo wyłączony (G11a, F-24)
	uv run pytest --no-cov services/platform/tests/learning/test_learning_loop.py

learning-imports-test: ## Learning: kontrakty import-linter (tylko przez api; bez zapisu ryzyka i zleceń, także pośrednio) (G11a, F-24)
	uv run lint-imports

learning-db-test: ## Learning: trade_outcomes tylko do dopisywania; rola uczenia pisze wyłącznie do niej, zapis limitu ryzyka = odmowa bazy; proces uczenia kontem z ensure-writer-role.sh (Docker; G11a, F-24)
	uv run pytest --no-cov -m migration services/platform/tests/migrations/test_migration_0030_wyniki.py
	uv run pytest --no-cov -m db services/platform/tests/learning/test_learning_collector_db.py

learning-coverage-test: ## Learning: pokrycie modułu ≥ 95% (G11a)
	uv run pytest --cov=goatcash.learning --cov-report=term-missing --cov-fail-under=95 -p no:cacheprovider services/platform/tests/learning

backtest-overfit-test: ## Backtest: DSR < 0,95 oznacza 20/20 strategii szumowych i 0/5 referencyjnych, PBO szumu > 0,5, z przewagą < 0,5, kalibracja na 500 ziarnach (F-36; G11)
	uv run pytest --no-cov services/platform/tests/backtest/test_bt_overfit.py

evidence-test: ## Kontrakt Evidence v1: poprawne przykłady przechodzą, błędne odrzucone (G2)
	uv run pytest packages/contracts/tests/test_evidence_schema.py

gui-tokens-check: ## Tokeny design systemu: kontrast WCAG AA, wzrost/spadek rozróżnialne przy daltonizmie, znak inny niż kolor (G12p, E12a)
	uv run pytest --no-cov scripts/tests/test_design_tokens.py
	uv run python scripts/design_tokens.py

gui-spec-check: ## Projekt GUI w repo: persony, 4 zadania, widoki ze stanami, baner porady, komponenty, makiety lo-fi (G12p, E12a, F-38)
	uv run pytest --no-cov scripts/tests/test_check_gui.py
	uv run python scripts/check_gui.py --spec

gui-mockups-check: ## Eksport makiet z Figma Free: lo-fi i hi-fi PNG każdego widoku i stanu, design system PDF, link do Figmy (G12p, E12a)
	uv run python scripts/check_gui.py --eksport

gui-wireframes: ## Regeneruje makiety niskiej wierności SVG w docs/praca/gui/lofi/
	uv run python scripts/gui_wireframes.py

# Sprawdzenia G12p z zakresu E12b (panel wyników, apps/web). Testy Playwright działają na
# wersji produkcyjnej panelu (next build) i atrapie API z odpowiedziami zgodnymi z OpenAPI
# (apps/web/e2e/atrapa.mjs); Chromium: `pnpm --filter @goatcash/web exec playwright install chromium`.
# Wyniki (error-context.md, zrzut i ślad przy błędzie: sieć i DOM w czasie) w osobnym
# katalogu na cel: następny cel bramki nie czyści wyników poprzedniego, a CI wysyła je jako
# artefakt (E12d, PR #238: błąd tylko na macOS w CI, lokalnie nie do odtworzenia).
PLAYWRIGHT = pnpm --filter @goatcash/web exec playwright test --trace retain-on-failure --output e2e/.out/wyniki/$@

web-component-test: ## Vitest komponentów z danymi brzegowymi; tokeny i wektory formatowania zgodne ze źródłem (G12p)
	uv run python scripts/web_tokens.py --check
	uv run python scripts/web_format_vectors.py --check
	pnpm --filter @goatcash/web test

web-e2e-test: ## Playwright (Chromium): 4 zadania kluczowe, backtest i stany widoków; atrapa zgodna z OpenAPI; język tekstów (G12p, F-25)
	uv run pytest --no-cov scripts/tests/test_web_checks.py
	uv run python scripts/web_fixtures_check.py
	rm -rf apps/web/e2e/.out/teksty
	$(PLAYWRIGHT) e2e/zadania.spec.ts e2e/stany.spec.ts
	uv run python scripts/web_text_check.py

web-a11y-test: ## axe: 0 naruszeń critical i serious na każdym widoku i stanie (G12p, NF-06)
	$(PLAYWRIGHT) e2e/dostepnosc.spec.ts

web-disclaimer-test: ## informacja „to nie jest porada inwestycyjna” na 100% widoków; nagłówki bezpieczeństwa i CSP (G12p, F-37)
	$(PLAYWRIGHT) e2e/porada.spec.ts

web-api-types-test: ## apps/web używa typów klienta z OpenAPI, tsc bez błędów (G12p)
	uv run pytest --no-cov scripts/tests/test_web_checks.py
	pnpm --filter @goatcash/contracts exec openapi-typescript openapi/openapi.json --output src/api.ts --check
	uv run python scripts/web_types_check.py
	pnpm --filter @goatcash/web typecheck

# Rozszerzenie ścieżki pracy 07.12.2026 (ADR-0008 „Zmiany”): cele bramek G8p2, G6p2, G10p
# i G12p2 są czerwone („NIE ZROBIONE”), dopóki PR danej części (A–E, E12c) nie zastąpi ich
# prawdziwym testem (jak w E12a/E12b).
shap-additivity-test: ## [A] suma SHAP + wartość bazowa = wynik modelu na ≥ 1000 prognozach (G8p2, F-40)
	uv run pytest --no-cov services/platform/tests/ml/test_ml_shap.py -k additiv

shap-reference-test: ## [A] SHAP vs dokładne wartości Shapleya z definicji i ręczne przeliczenie (G8p2)
	uv run pytest --no-cov services/platform/tests/ml/test_ml_shap.py -k "exact_shapley or single_tree or production_like"

shap-determinism-test: ## [A] SHAP deterministyczny przy tym samym seedzie (G8p2)
	uv run pytest --no-cov services/platform/tests/ml/test_ml_shap.py -k identical_shap

shap-pit-test: ## [A] SHAP point-in-time (G8p2)
	uv run pytest --no-cov services/platform/tests/ml/test_ml_shap.py -k "truncated or future_change"

shap-evidence-test: ## [A] top 5 SHAP w facts ml_forecaster, endpoint wyjaśnienia (G8p2, F-40)
	uv run pytest --no-cov services/platform/tests/ml/test_ml_shap.py services/platform/tests/api/test_api_explanation.py -k "evidence_facts or top_ranking or nan_feature or explanation or facts_give or stale or other_asset"

auth-schema-drift: ## [B] getMigrations Better Auth po alembic upgrade head: pusty wynik (Docker; G6p2, ADR-0004)
	uv run python scripts/auth_schema_drift.py

auth-jwt-test: ## Testy JWT z ADR-0004 na API: alg=none, HS256 kluczem publicznym, aud, iss, exp, nbf, kid, cache JWKS (G6p2, F-10)
	uv run pytest --no-cov services/platform/tests/api/test_api_auth_jwt.py

auth-owner-test: ## require_owner: 0 IDOR na każdej operacji konta z OpenAPI, mutacje require_owner wykryte (G6p2, F-10)
	uv run pytest --no-cov services/platform/tests/api/test_api_account.py

auth-limits-test: ## Limity okna przesuwnego na prawdziwym Valkey: 429 z RateLimit-Policy, RateLimit, Retry-After (Docker; G6p2, F-11)
	uv run pytest --no-cov -m db services/platform/tests/api/test_api_ratelimit.py

auth-account-delete-test: ## Konta goatcash_users i goatcash_panel ze skryptu, SQL roli właściciela (staging-admin), 0 IDOR na Postgresie, usunięcie konta kasuje 100% danych (Docker; G6p2, F-10)
	uv run pytest --no-cov -m db services/platform/tests/api/test_api_account_db.py services/platform/tests/api/test_panel_role_db.py services/platform/tests/api/test_staging_admin_db.py

.PHONY: auth-roles-test api-readlimit-test api-k6-test api-zap-test sbom-test asvs-check runbooks-test degradation-test load-smoke-test
auth-roles-test: ## Role i panel administratora (0 zasobów admina dla user i pro_tester, mutacje require_role), profil, zgody, audyt, macierz autoryzacji, komunikaty 422 po polsku (G6, F-10)
	uv run pytest --no-cov services/platform/tests/api/test_api_admin.py services/platform/tests/api/test_api_messages.py

api-readlimit-test: ## Limit odczytu na całym API: RateLimit-* na każdym GET, 429 z Retry-After, IPv6 /64 i /48, bez limitu w sieci wewnętrznej (G6, F-11)
	uv run pytest --no-cov services/platform/tests/api/test_api_readlimit.py

api-k6-test: ## k6 z prawdziwym Valkey: odczyt, zapisy konta i backtest; 429 z RateLimit-* i Retry-After po przekroczeniu (Docker; G6, F-11)
	./scripts/api_k6_test.sh

asvs-check: ## [E15] lista ASVS L2: rozdziały V1–V14, istniejące dowody, 0 otwartych ustaleń wysokich i krytycznych (G15, NF-05)
	uv run -q --frozen python scripts/asvs_check.py

runbooks-test: ## [E15] runbooki incydentów: komplet, sekcje, istniejące ścieżki (G15, E15-9)
	uv run -q --frozen pytest -q scripts/tests/test_runbooks.py

degradation-test: ## [E15] degradacja: Valkey i Postgres za Toxiproxy (odmowa, opóźnienie, wiszenie, zerwanie, powrót) zgodnie z tabelą degradacji (G15, E15-6)
	uv run pytest --no-cov -m db services/platform/tests/api/test_odpornosc_valkey.py services/platform/tests/api/test_odpornosc_postgres.py

load-smoke-test: ## [E15] k6 profil smoke (tests/k6/beta10.js) na lokalnym API: progi NF-02, 0×5xx, 0×429; skrypt profilu beta × 10 (G15, E15-5)
	./scripts/load_smoke_test.sh

sbom-test: ## [E15] SBOM źródeł (Syft, CycloneDX): 100% pakietów uv.lock i zależności apps/web, bez katalogów narzędzi (G15)
	uv run -q --frozen python scripts/sbom.py repo

api-zap-test: ## OWASP ZAP (skan API z OpenAPI, bez logowania i z tokenem) na lokalnej instancji: 0 alertów wysokich (Docker; G6)
	./scripts/api_zap_test.sh

auth-e2e-test: ## [E12c] Playwright logowania z atrapą OIDC i „Moje konto” z atrapą poczty (G6p2, F-10)
	pnpm --filter @goatcash/web test lib/auth.test.ts lib/oidc.test.ts test/trasy-auth.test.ts
	rm -f apps/web/e2e/.out/zgodnosc-jwt.json
	$(PLAYWRIGHT) e2e/logowanie.spec.ts e2e/konto.spec.ts
	uv run python scripts/auth_token_check.py

llm-validator-test: ## [C] walidator liczb, nazw aktywów i zakazanych sformułowań (G10p, F-18)
	uv run pytest --no-cov services/platform/tests/llm/test_llm_validator.py

llm-narrator-eval-test: ## [C] Narrator i Adwokat na ≥ 200 ocenach (nagrane odpowiedzi; G10p, F-18)
	uv run pytest --no-cov services/platform/tests/llm/test_llm_narrator_eval.py services/platform/tests/llm/test_llm_job.py services/platform/tests/api/test_api_narrative.py

llm-chat-eval-test: ## [D] czat na ≥ 100 pytaniach i 60 prawdziwych (nagrane odpowiedzi), walidacja zdaniami, POST /v1/chat (G10p, F-41, ADR-0009 (40))
	uv run pytest --no-cov services/platform/tests/llm/test_llm_chat_eval.py services/platform/tests/llm/test_llm_chat_v2.py services/platform/tests/llm/test_llm_chat_prune.py services/platform/tests/llm/test_llm_price_history.py services/platform/tests/api/test_api_chat.py

llm-generator-eval-test: ## [E] generator na ≥ 50 zdaniach (nagrane odpowiedzi), JSON E11, POST /v1/strategy-drafts (G10p, F-42)
	uv run pytest --no-cov services/platform/tests/llm/test_llm_generator_eval.py services/platform/tests/llm/test_llm_generator_props.py services/platform/tests/api/test_api_generator.py

llm-injection-test: ## [E] zbiór ataków wstrzykiwania poleceń: Narrator, Adwokat, czat i generator (G10p, F-41)
	uv run pytest --no-cov services/platform/tests/llm/test_llm_injection.py services/platform/tests/llm/test_llm_chat_injection.py services/platform/tests/llm/test_llm_generator_injection.py

llm-resilience-test: ## [C] awaria dostawcy, budżet, wyłącznik → szablon (G10p, F-20)
	uv run pytest --no-cov services/platform/tests/llm/test_llm_resilience.py services/platform/tests/llm/test_llm_provider.py services/platform/tests/llm/test_llm_real_eval.py

llm-failover-test: ## [C] awaria dostawcy głównego → model zapasowy → szablon; adapter zgodny z OpenAI (G10, F-20)
	uv run pytest --no-cov services/platform/tests/llm/test_llm_failover.py services/platform/tests/llm/test_llm_openai_compat.py

llm-narrations-500-test: ## [C] 500 narracji przez walidator (G10, F-18; jeszcze nie zrobione)
	@echo "G10: zbiór 500 narracji jeszcze nie powstał (rozmowa 05, PR 2; docs/produkt/stan/05.md)" >&2; exit 1

llm-news-classifier-test: ## [C] klasyfikator newsów ≥ FinBERT + 5 pp. (G10, F-19; jeszcze nie zrobione)
	@echo "G10: klasyfikator newsów i zbiór 300 nagłówków jeszcze nie powstały (docs/produkt/stan/05.md)" >&2; exit 1

llm-quality-test: ## [C] jakość narracji modelem innej rodziny i 50 ręcznie (G10, F-18; czeka na budżet W3)
	@echo "G10: ocena jakości wymaga płatnych wywołań; czeka na budżet LLM właściciela (W3)" >&2; exit 1

events-study-test: ## [C] event study zgodne z niezależnym przeliczeniem do 1e-9 (G10a, F-21)
	uv run pytest --no-cov services/platform/tests/events/test_events_study.py

events-memory-test: ## [C] pamięć zdarzeń bez wycieku, rozkład reakcji, faza reakcji (G10a, F-21)
	uv run pytest --no-cov services/platform/tests/events/test_events_memory.py services/platform/tests/events/test_events_reaction.py

events-verifier-test: ## [C] weryfikator: 0 fałszywych potwierdzonych na 100 przypadkach, wiarygodność źródeł (G10a, F-21)
	uv run pytest --no-cov services/platform/tests/events/test_events_verifier.py services/platform/tests/events/test_events_exposure.py

events-calibration-test: ## [C] kalibracja prognoz reakcji walk-forward (G10a, F-21; jeszcze nie zrobione)
	@echo "G10a: kalibracja prognoz reakcji wymaga bazy historycznych zdarzeń (M5); docs/produkt/stan/05.md" >&2; exit 1

events-extraction-test: ## [C] ekstraktor LLM na 300 zdarzeniach (G10a, F-21; czeka na budżet W3)
	@echo "G10a: ekstraktor LLM i zbiór 300 zdarzeń czekają na budżet LLM właściciela (W3)" >&2; exit 1

events-persons-test: ## [C] zasady wobec osób na 50 zdarzeniach i przegląd ręczny (G10a, F-21)
	uv run pytest --no-cov services/platform/tests/events/test_events_persons.py
	@grep -q '^Przegląd ręczny: zaliczony' docs/gates/G10a-osoby.md || { echo "G10a: przegląd ręczny 50 kart (docs/gates/G10a-osoby.md) czeka na właściciela" >&2; exit 1; }

events-latency-test: ## [C] opóźnienie p95 ≤ 5 min (G10a, F-21; staging, jeszcze nie zrobione)
	@echo "G10a: pomiar opóźnienia wymaga potoku zdarzeń na stagingu (po M5 i tygodniu pomiaru G20a)" >&2; exit 1

llm-db-test: ## [C] narracje kontem goatcash_worker na Postgresie, budżet i wyłącznik w Valkey (Docker; G10p, F-20)
	uv run pytest --no-cov -m db services/platform/tests/llm/test_llm_guard_valkey.py services/platform/tests/agents/test_agent_assessment_db.py -k "guard or valkey or reservation or settle or breaker or narrat"

llm-language-test: ## [C] 0 słów decyzyjnych w promptach i tekstach (G10p, F-37)
	uv run pytest --no-cov services/platform/tests/llm/test_llm_language.py

web-ai-component-test: ## [E12c] Vitest nowych komponentów (G12p2)
	uv run python scripts/web_ai_fixtures.py --check
	pnpm --filter @goatcash/web test components/ai.test.tsx lib/ai.test.ts

web-ai-e2e-test: ## [E12c] Playwright nowych widoków w 4 stanach i stanów „Moje konto” (G12p2, F-43)
	uv run python scripts/web_ai_fixtures.py --check
	uv run python scripts/web_fixtures_check.py
	rm -rf apps/web/e2e/.out/teksty
	$(PLAYWRIGHT) e2e/ai.spec.ts e2e/konto.spec.ts e2e/stany-konta.spec.ts
	uv run python scripts/web_text_check.py --ai

web-ai-a11y-test: ## [E12c] axe nowych widoków (G12p2, NF-06)
	AI_AXE=1 $(PLAYWRIGHT) e2e/ai.spec.ts

web-ai-disclaimer-csp-test: ## [E12c] baner porady na 100% widoków, CSP z Google OAuth (G12p2, F-37)
	$(PLAYWRIGHT) e2e/porada.spec.ts
	$(PLAYWRIGHT) e2e/logowanie.spec.ts -g "CSP"

web-ai-mockups-check: ## [E12c] makiety nowych widoków w docs/praca/gui/ (G12p2, F-43)
	uv run python scripts/web_ai_mockups_check.py

# Etap E12d (frontend kinowy „Grań”, ADR-0010): cele bramki G12p3 są czerwone
# („NIE ZROBIONE”), dopóki PR zamiany (PR 2 E12d) nie zastąpi ich prawdziwym testem.
web-kino-e2e-test: ## [E12d] Playwright: intro, przejścia, grań, fokus, wstecz, przebudowa stołu i przyrządu, lina agentów bez nachodzenia (G12p3, F-44)
	rm -rf apps/web/e2e/.out/teksty
	$(PLAYWRIGHT) e2e/kino.spec.ts e2e/lina.spec.ts e2e/kino-skaner.spec.ts
	uv run python scripts/web_text_check.py --kino

web-kino-no-webgl-test: ## [E12d] te same zadania bez WebGL (zapas CSS, SVG, ECharts), bez błędów w konsoli (G12p3)
	$(PLAYWRIGHT) e2e/kino-bez-webgl.spec.ts

web-kino-motion-test: ## [E12d] „ogranicz ruch” i przełącznik animacji: bez lotu cząstek, przejście ≤ 1 s, fokus na h1 (G12p3)
	$(PLAYWRIGHT) e2e/kino-ruch.spec.ts

web-kino-phone-test: ## [E12d] 390×844: każdy widok i stan bez przewijania w poziomie (G12p3)
	$(PLAYWRIGHT) e2e/kino-telefon.spec.ts

web-kino-data-test: ## [E12d] liczby sceny = liczby API, wartości referencyjne i testy właściwości (G12p3, F-44)
	pnpm --filter @goatcash/web test lib/kino/uklad.test.ts
	$(PLAYWRIGHT) e2e/kino-dane.spec.ts

web-kino-assets-test: ## [E12d] obrazy public/kino ≤ 1 MB, budżet JS pierwszego wczytania, brak zasobów obcych (G12p3)
	$(PLAYWRIGHT) e2e/kino-zasoby.spec.ts

web-kino-tokens-check: ## [E12d] kolory sceny w źródle tokenów, kontrast WCAG AA (G12p3, NF-06)
	uv run python scripts/kino_tokens.py
	uv run pytest --no-cov scripts/tests/test_kino_tokens.py

web-kino-consistency-test: ## [E12d] spójność: każda strona panelu jest zakładką sceny (docs/frontend-kinowy/spojnosc.md; G12p3)
	pnpm --filter @goatcash/web test test/spojnosc-kina.test.ts lib/kino/trasy.test.ts

# Pełna bramka G12 (rozmowa produktu 07, E12-7…E12-10): przeglądarki Firefox, WebKit i telefony
# (projekty Playwright włączane przez E2E_PRZEGLADARKI=1; przeglądarki: `pnpm --filter
# @goatcash/web exec playwright install chromium firefox webkit`), PWA, regresja wizualna
# (wzorce dla Linuksa) i Lighthouse ≥ 90 (gates/G12.yaml).
.PHONY: web-browsers-e2e-test web-pwa-test web-visual-test web-visual-update web-lighthouse-test web-animations-test web-kino-scena-test

web-browsers-e2e-test: ## [E12] zadania kluczowe, axe i PWA w Chromium, Firefox, WebKit, Pixel 7 i iPhone 15 (G12, E12-8)
	E2E_PRZEGLADARKI=1 $(PLAYWRIGHT) e2e/zadania.spec.ts e2e/dostepnosc.spec.ts e2e/pwa.spec.ts

web-pwa-test: ## [E12] PWA: manifest z ikonami, service worker, strona „Brak połączenia” bez sieci (G12, E12-7)
	$(PLAYWRIGHT) e2e/pwa.spec.ts

web-visual-test: ## [E12] regresja wizualna: 6 zakładek na 1440×900 i 390×844 względem wzorców (G12, E12-9)
	$(PLAYWRIGHT) e2e/wizualne.spec.ts

web-visual-update: ## [E12] nowe wzorce regresji wizualnej po świadomej zmianie wyglądu (Linux; zrzuty do opisu PR)
	$(PLAYWRIGHT) e2e/wizualne.spec.ts --update-snapshots=all

web-theme-test: ## [E12] tryb jasny i ciemny: arkusz jasny aktualny, tokeny jasne (kontrast, ΔE2000), przełącznik bez JS, axe w trybie jasnym na każdym widoku (G12, E12-6)
	cd apps/web && node scripts/motyw-jasny.mjs --check
	uv run python scripts/kino_tokens.py
	$(PLAYWRIGHT) e2e/motyw.spec.ts

web-quant-test: ## [E12] persona quant: tryb zaawansowany strony aktywa (przełącznik bez JS, 403 z obcego źródła, surowe liczby z regułami prezentacji, CSV i JSON, axe i telefon w każdym stanie) (G12, E12-2)
	pnpm --filter @goatcash/web test lib/quant.test.ts components/SuroweLiczby.test.tsx
	$(PLAYWRIGHT) e2e/tryb.spec.ts

web-animations-test: ## [E12] animacje wejścia ≤ 1,5 s, w pętli tylko szkielet i koza reżimu, przełącznik „Animacje” wyłącza wszystko (G12, D6 z audytu E12b)
	$(PLAYWRIGHT) e2e/animacje.spec.ts

web-kino-scena-test: ## [E12] scena: renderer bez GPU = tryb bez WebGL (E12-10); bez kozy nad granią (P20) (G12)
	$(PLAYWRIGHT) e2e/kino-bez-gpu.spec.ts e2e/kino-bez-kozy.spec.ts

web-lighthouse-test: ## [E12] Lighthouse ≥ 90 (wydajność, dostępność, dobre praktyki, SEO) na 7 zakładkach, telefon i komputer (G12, E12-10)
	$(PLAYWRIGHT) e2e/lighthouse.spec.ts


user-test-report-check: ## [produkt] raport testu z 3 osobami (4 zadania + SUS) w docs/praca/test-uzytkownikow.md (poza G12p od 05.12.2026)
	uv run pytest --no-cov scripts/tests/test_web_checks.py
	uv run python scripts/user_test_report.py

openapi-lint: ## OpenAPI zgodne z aplikacją, Spectral bez błędów i ostrzeżeń, klient TS aktualny (G2)
	uv run python scripts/export_openapi.py --check
	pnpm --filter @goatcash/contracts lint:openapi
	pnpm --filter @goatcash/contracts exec openapi-typescript openapi/openapi.json --output src/api.ts --check
	pnpm --filter @goatcash/contracts typecheck

openapi: ## Regeneruje specyfikację OpenAPI i klienta TS po zmianie API
	uv run python scripts/export_openapi.py
	pnpm --filter @goatcash/contracts generate

requirements-check: ## Wymagania F-xx i NF-xx kompletne: ID, etap, bramka, mierzalny próg (G2)
	uv run python scripts/check_requirements.py

build: ## Build frontendu
	pnpm build

secrets-scan: ## gitleaks na całej historii repozytorium
	gitleaks git --config .gitleaks.toml --redact --verbose .

doctor: ## Gotowość komputera i dostęp do usług (bramka G0)
	./scripts/doctor.sh

gate: ## Bramka jakości z gates/G<nr>.yaml: make gate G=<nr>, raport w reports/gates/
	@test -n "$(G)" || (echo "Użycie: make gate G=<nr>, np. make gate G=1" && exit 2)
	uv run --frozen python scripts/gate.py $(G)
