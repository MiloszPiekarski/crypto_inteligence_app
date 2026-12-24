# GoatCash

<p align="center">
  <img src="assets/goatcash-logo.png" alt="GoatCash logo" width="280" />
</p>

[Polska wersja: README.pl.md](README.pl.md)

An open crypto market intelligence platform: analytical agents, forecasts settled in a
Forecast Ledger, calibration and self-learning within hard limits, and, in later stages, a
trading bot with gradually increasing autonomy.

> **Status:** stages **E0–E12** are complete in the thesis track; in the product track (ADR-0013) full gates G6 (18.12.2026), G19a, G19b, G19c, G20a and G20b (24.12.2026) have passed, none of the other G4–G18 yet (thesis track: gates G0–G3 and thesis gates G4p, G5p, G6p, G7p, G8p, G9p, G11p and G12p passed, extension gates G6p2, G8p2, G12p2 and G12p3 passed, G10p passed on `0ce6e41` and ⚠️ on current `main` (see below);
> E10 (except the part in the 07.12.2026 extension), E10a and E11a are deferred to the product track:
> accounts and tools; repository, CI and secrets; architecture, data model and contracts;
> staging infrastructure rebuildable from scratch, with backups and alerts; market data: 1 h
> candles from OKX and Bybit for 20 pairs since 2023-01-01, data quality checks, gap detector
> and reference price, ingested hourly on staging; point-in-time feature store: 19 `fs-1p`
> features in Polars behind `MarketView(as_of)`, verified against TA-Lib and an independent
> implementation, with no look-ahead on 1000 random moments and bit-identical
> recomputation; read-only API v1: assets, reference-price candles in 1 h, 4 h and 1 d,
> market overview, RFC 9457 errors, security headers and CORS, Valkey cache invalidated on
> `candle.closed`, conforming to OpenAPI under Schemathesis; analytical agents: Trend
> (logistic regression), Risk and volatility (own GARCH(1,1) and EWMA), Regime (own 5-state
> HMM), Historical (k nearest neighbours) and two baselines, publishing `Evidence` v1 on
> staging, with a Forecast Ledger that records forecasts before the fact and scores them
> (Brier, log-loss, pinball, coverage, ECE), walk-forward calibrated on 2024–2026 staging data
> and reported honestly: no agent beats the baselines on 24 h direction; a LightGBM model (calibrated 24 h direction and
> seven conformalised return quantiles) trained walk-forward with purging and an embargo gap,
> a leakage guard and a no-pickle artifact pinned by SHA-256, evaluated on a 6-month holdout of
> staging data: no edge in direction (Brier 0.2497 = baseline), q10–q90 coverage 82.8%;
> a fusion module combining the agents (logistic regression on their forecasts with isotonic
> calibration, walk-forward, with a fallback rule: no agent beats the base rate of up moves, so
> the combined assessment equals that rate), agent disagreement, assessment quantiles with
> conformal correction (q05–q95 coverage 89.9%), a rule-based risk assessment (YAML: data
> quality, panic regime, VaR and disagreement thresholds) and template-based warnings and hints
> without an LLM, descriptive only and always with a "this is not investment advice" notice;
> assessments are written hourly on staging with an `assessment.updated` event and served by
> `/v1/assets/{id}/assessment` and the market overview; an event-driven backtesting engine on
> `MarketView(as_of)` (decision at candle close, execution at the next open, stop-loss before
> take-profit) with 3 strategies (buy and hold, EMA crossover with fixed SL/TP, combined
> assessment threshold), costs (fee and slippage) and metrics (CAGR, Sharpe, Sortino, max
> drawdown, win rate, profit factor, exposure), matching an independent recomputation, with no
> access to future data, served by `POST /v1/backtests` with limits). From E4 on, stages are delivered in the **engineering-thesis track**
> (reduced scope, thesis gates `G<nr>p`), and the full product (E0–E18 roadmap) follows after
> the thesis defense (ADR-0008). GUI design (E12a): personas, 4 key tasks, mini design
> system with colorblind-safe tokens, Figma Free mockups of every view and state in
> `docs/praca/gui/`. Results dashboard (E12b) at `https://app.goatcash.app` (staging):
> market overview, asset page (price chart with indicators from the API, agent cards, risk
> with reasons, 24 h scenario cone), strategy lab (backtest) and methods page (calibration,
> Brier over time, comparison with baselines), in Polish, with the “not investment advice”
> notice on every view; checked with Vitest, Playwright (4 key tasks and the backtest), axe
> and checks of the notice and of the wording. The 3-person user test is deferred to the
> product track (owner decision 05.12.2026). Stages 1–9 of the work order are complete; on
> 07–10.12.2026 the thesis track was **extended** with visible AI and sign-in (ADR-0008
> “Zmiany”, ADR-0009): SHAP “why?”, Google sign-in, Narrator and devil's advocate, the
> “Ask the market” chat and a strategy generator (gates G8p2, G6p2, G10p, G12p2). SHAP
> “why?”, Google sign-in with the account and the new dashboard views are done (G8p2, G6p2
> and G12p2 passed 07.12.2026); since 08.12.2026 the staging deployment has Google sign-in
> and the AI features on the model enabled (`docs/runbooks/logowanie-i-ai-staging.md`).
> Since 07.12.2026 the dashboard is the cinematic “Grań” scene (ADR-0010, stage E12d, gate
> G12p3 passed): the same addresses, data only from the API, a fallback without WebGL,
> reduced motion and a phone layout; G12p, G12p2 and G6p2 pass again on the new routes.
> G10p (Narrator, devil's advocate, chat and strategy generator) passed 08.12.2026 with mixed
> proof: recorded answers in CI and one evaluation on the real model (cost 0.55 USD,
> `docs/gates/G10p.md`), again on 11.12.2026 on `0ce6e41`; after generator v4 (`5d3b425`,
> `llm-eval` 48814822908) ⚠️: chat 90.4% < 95% on the 60-question set and one violation
> in a generator draft (fix ADR-0009 (44)); the next run waits for the owner's decision. Work order: **thesis track complete** (every row ✅, rows 12–13 with the ⚠️ above); the rest of
> the roadmap follows in the product track. Since 16.12.2026 the **product track** is active (ADR-0013):
> full gates G4–G18, conversations 02–11 per `docs/produkt/koordynacja.md`, remaining work in
> `docs/produkt/inwentaryzacja.md`; the version described in the thesis is `4564d2e`.
> Every stage ends with
> a quality gate that is checked automatically. Current state: `docs/stan-pracy.md`.

> **Signals track (since 2026-12-13, ADR-0011):** the app is to give a concrete trade plan
> per coin (buy / sell, entry, stop, targets, when to close, size) and future price charts,
> but only with calibrated confidence ≥ 60% and a positive expected result after costs;
> otherwise "No signal". Stage E19 (gates G19a–G19c), order in the roadmap (section
> "Ścieżka sygnałów"), edge experiment results: `docs/praca/raport-sygnaly.md`.

## Layout

```
apps/web/              Next.js (frontend)
services/platform/     Python package `goatcash` (api, worker, ingest, scheduler)
services/executor/     trading bot executor (separate image, separate secrets)
packages/contracts/    OpenAPI, event JSON Schemas, Evidence contract, TS client
ml/                    training and notebooks (no data)
prompts/               versioned LLM prompts
infra/terraform/       Oracle, Cloudflare (from E3)
infra/ansible/         server configuration (from E3)
infra/compose/         Docker Compose for dev, staging, prod (from E3)
infra/secrets/         *.enc.yaml files encrypted with SOPS + age
docs/adr/              architecture decision records (ADR-0001…0006)
docs/architektura/     threat model (STRIDE) and C4 diagrams
docs/wymagania.yaml    functional and non-functional requirements
docs/gates/            quality gate reports
tests/e2e/             Playwright (from E12)
.github/workflows/     CI/CD
```

## Getting started (macOS)

`make doctor` checks the required tools (gate G0). Then:

```bash
make install     # uv sync + pnpm install + pre-commit hooks
make lint        # ruff + Biome
make typecheck   # pyright (strict) + tsc
make imports     # module boundaries (import-linter)
make test        # pytest with coverage + vitest
make gate G=1    # automated checks of a gate (G=1, G=2, ...), report in reports/gates/
```

Contracts and database (gate G2; migrations need Docker Desktop running):

```bash
make db-migration-test   # Alembic upgrade/downgrade on Postgres 17 + TimescaleDB
make event-schemas-test  # event JSON Schemas: valid examples pass, invalid are rejected
make evidence-test       # Evidence v1 contract
make openapi-lint        # OpenAPI matches the app, Spectral, TS client up to date
make openapi             # regenerate OpenAPI and the TS client after an API change
make requirements-check  # every requirement has an ID, stage, gate and measurable target
```

Staging infrastructure (gate G3; Docker tests need Docker Desktop):

```bash
make tools                 # Terraform, tflint, trivy, sops (pinned versions, SHA-256 sums)
make iac-lint              # Terraform, trivy, OCI network policy, ansible-lint
make compose-staging-test  # staging stack: deploy, smoke test, rollback, database restore
make backup-restore-test   # pgBackRest: backup, restore, PITR, checksums of every table
./scripts/g3_rebuild.sh    # rebuild staging from scratch (cloud keys, report < 30 min)
```

GitHub Actions workflows run against the real infrastructure: `deploy-staging` (every
commit on `main`), `ansible-staging`, `backup-now`, `restore-test` and `external-scan`
(weekly), `alert-drill`. Runbooks: `docs/runbooks/` (Polish).

## Security

The repository only contains what could be printed on the front page of a newspaper.
Secrets are either encrypted with SOPS or kept outside the repo; `SECURITY.md` describes
the five layers of protection and how to report a vulnerability privately.

## License

[GNU AGPL-3.0](LICENSE): anyone who offers a modified version as a network service must
publish its source code.

Project documentation (roadmap, decisions, quality gates) is written in Polish.
