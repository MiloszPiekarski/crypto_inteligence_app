# Obraz platformy (api/worker/ingest/scheduler). Build z katalogu głównego repo:
#   docker build -f services/platform/Dockerfile .
# Wieloplatformowy: linux/arm64 (Oracle A1) i linux/amd64 (CI, executor).
FROM ghcr.io/astral-sh/uv:0.13.13@sha256:b22461f453ec935bce4a4c3f81f6a0b108868936a28d19ba268187a561bb27af AS uv

FROM python:3.12-slim@sha256:5b5fe805d367f8f5a359ded6ab2652b7f9a206453ee6ee789c0045ba6ec15016 AS build
COPY --from=uv /uv /usr/local/bin/uv
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy UV_PYTHON_DOWNLOADS=never
WORKDIR /app
COPY pyproject.toml uv.lock ./
COPY services/platform/pyproject.toml services/platform/pyproject.toml
COPY services/executor/pyproject.toml services/executor/pyproject.toml
COPY services/platform/src services/platform/src
COPY services/executor/src services/executor/src
RUN uv sync --frozen --no-dev --package goatcash-platform --no-editable

FROM python:3.12-slim@sha256:5b5fe805d367f8f5a359ded6ab2652b7f9a206453ee6ee789c0045ba6ec15016 AS runtime
# E8: LightGBM (agent ml_forecaster) ładuje OpenMP z systemu (libgomp.so.1; koło z PyPI go
# nie zawiera). Wersja przypięta (hadolint DL3008) do wydania Debiana 13 z obrazu bazowego;
# gdy zniknie z archiwum, budowa obrazu pada jawnie. Test obrazu: `import lightgbm`
# (make image-migration-test, bramka G3).
RUN apt-get update \
    && apt-get install -y --no-install-recommends libgomp1=14.2.0-19 \
    && rm -rf /var/lib/apt/lists/*
RUN useradd --create-home --uid 10001 goatcash
# E20a (krok M1, decyzja M30): punkt montowania archiwum strumienia; nowy wolumen nazwany
# dziedziczy właściciela z obrazu, więc proces bez roota może do niego pisać. /data/parquet:
# tabele dzienne z archiwum (usługa stream-compact, decyzja M38), osobny wolumen. /data/status:
# pliki stanu zbierania dla panelu „Mózg AI” (decyzja M39), api ma je tylko do odczytu.
# /data/metrics: chwila ostatniego cyklu mózgu dla node-exportera (E21a, alert w Grafanie).
# /data/lab: rejestr prób laboratorium (krok M2, decyzja M48; workflow lab-report).
RUN mkdir -p /data/stream /data/parquet /data/status /data/lab /data/metrics \
    && chown goatcash:goatcash /data/stream /data/parquet /data/status /data/lab /data/metrics
COPY --from=build --chown=goatcash:goatcash /app/.venv /app/.venv
# Konfiguracja Alembic: migracje uruchamiane z obrazu (`alembic upgrade head` w /app) przy
# wdrożeniu (deploy-staging.yml, E3). Skrypty migracji są w pakiecie goatcash.migrations.
COPY --chown=goatcash:goatcash services/platform/alembic.ini /app/alembic.ini
ENV PATH="/app/.venv/bin:${PATH}" PYTHONUNBUFFERED=1
USER goatcash
WORKDIR /app
EXPOSE 8000
# Domyślnie wypisuje wersję; proces api uruchamia Compose (infra/compose/staging/compose.yaml):
#   uvicorn --factory goatcash.http_api.app:create_app --host 0.0.0.0 --port 8000
CMD ["python", "-m", "goatcash"]
