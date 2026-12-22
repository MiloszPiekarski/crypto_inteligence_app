# Runbook: przeciążenie serwera

E15-9 (bramka G15). Serwer staging to jedna VM Oracle A1 (2 OCPU arm64, 12 GB RAM,
`infra/terraform/oci/compute.tf`, ADR-0007), na której działają wszystkie usługi (`infra/compose/staging/compose.yaml`): baza,
Valkey, api, web, worker, ingest, stream, Caddy i obserwowalność.

## Objawy

- alert Grafany „CPU > 90% przez 15 min” albo „API /v1/health niedostępne (Synthetic
  Monitoring)” (`infra/terraform/observability/main.tf`);
- wolny panel, odpowiedzi 5xx albo 429 częściej niż zwykle;
- opóźnione oceny (świeżość analizy NF-01: ≤ 3 min po zamknięciu świecy).

## Diagnoza (bez logowania na serwer)

1. **Co obciąża:** dashboard „GoatCash staging” w Grafanie (CPU, RAM i dysk serwera
   z node-exporter, eksportery Postgres i Valkey) i czas zdarzenia względem pełnej godziny: cogodzinny przebieg
   workera (`features.ready` → dowody, oceny, narracje) podnosi CPU na ok. 3 min/h
   (`docs/produkt/koordynacja.md`, „Tydzień pomiaru G20a”).
2. **Ruch z zewnątrz czy praca wewnętrzna:** liczba żądań i kody odpowiedzi w logach Caddy
   i api (`staging-logs.yml`); udział 429 (limity odczytu i zapisów działają) i adresów.
3. **Trwające przebiegi CI na serwerze:** `gh api 'repos/MiloszPiekarski/crypto_inteligence_app/actions/runs?status=in_progress'`
   (raporty `*-report.yml`, wdrożenie `deploy-staging.yml`, odtworzenie kopii).

## Działania

1. **Ruch z zewnątrz (nadużycie):** limity API działają per IP i per konto
   (`services/platform/src/goatcash/http_api/readlimit.py`, `auth.py`); gdy to nie wystarcza,
   reguła w Cloudflare (właściciel, konsola: Security → WAF → Rate limiting, plan darmowy)
   albo blokada adresu. Endpointy kosztowne (backtest, czat, generator) mają własne limity
   i limit równoległości.
2. **Praca wewnętrzna (worker, raporty):** zatrzymać ręczne raporty i ponowić je poza
   godziną szczytu; nie uruchamiać dwóch ciężkich raportów naraz (`koordynacja.md`, „CI
   i wdrożenie”). Rozłożenie przebiegu workera w czasie: właściciel kodu workera.
3. **Pamięć:** usługi z limitem `mem_limit` (web 512 MB, stream 768 MB, stream-history
   512 MB, stream-compact 1 GB) są zabijane przy przekroczeniu i restartowane przez Dockera;
   powtarzające się restarty = wyciek (test wytrzymałościowy 24 h k6, E15-5). Pozostałe
   usługi nie mają limitu: ustalenie do tabeli degradacji (`docs/bezpieczenstwo/degradacja.md`).
4. **Dysk > 80%** (osobny alert): retencja danych i kopii (`docs/runbooks/odtworzenie-z-kopii.md`).
5. **Trwałe przeciążenie:** decyzja właściciela o większej maszynie albo podziale usług
   (koszt: twardy stop; E16, decyzja hostingowa).

## Sprawdzenie po działaniach

- CPU p95 serwera < 70% w godzinie (próg G20a), p95 API ≤ 300 ms z cache (NF-02);
- `curl -s https://api.goatcash.app/v1/health` zwraca `ok`;
- alert zamknięty w Grafanie.

## Czego nie robić

- nie zwiększać limitów API ani nie wyłączać ich „na chwilę”;
- nie uruchamiać testów obciążeniowych na stagingu bez okna uzgodnionego z rozmową 01
  (serwer dzielą Mózg AI i ścieżka sygnałów).
