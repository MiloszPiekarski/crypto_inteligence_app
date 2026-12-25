# Pełny skan OWASP ZAP stagingu (E15, G15)

Narzędzie: job `zap-full-staging` w `.github/workflows/load-test-staging.yml` (PR #517), ZAP
2.17.1, z zewnątrz przez Cloudflare, 1 wątek, 300 ms przerwy między żądaniami.
`zap-api-scan.py` na OpenAPI `api.goatcash.app` i `zap-full-scan.py` (pająk 5 min) na
`app.goatcash.app`. Warunek workflow: 0 alertów wysokich.

## Przebieg 25.12.2026

[51759244140](https://github.com/MiloszPiekarski/crypto_inteligence_app/actions/runs/51759244140),
09:00–12:47 UTC. Odwiedzone adresy: API 175, panel 89. Wynik workflow: ❌ (1 alert wysoki).
W tym czasie wdrożyły się `b8d2737` (do 10:27) i `e6011a9` (do 12:37); odpowiedzi 502 z tych
minut odrzucamy (ustalenie z rozmową 01).

| Ważność | Alert (ZAP)                                                                                                                              | Gdzie                                      | Ocena                                                                                                                                                                                                                                                                                                                                      |
| ------- | ---------------------------------------------------------------------------------------------------------------------------------------- | ------------------------------------------ | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| Wysoki  | SQL Injection [40018], 1                                                                                                                 | `POST /v1/backtests`                       | **fałszywy**: dowodem ZAP jest odpowiedź 429 (limit backtestów na godzinę), czyli różnica 200/429, a nie skutek wstrzyknięcia; ciało ściśle typowane (`BacktestRequest`: UUID, znaczniki czasu, `strict` liczby, `extra="forbid"`), zapytania czytników parametryzowane (`%(id)s` w `marketdata/_impl/read.py`)                            |
| Średni  | Absence of Anti-CSRF Tokens [10202], 5                                                                                                   | `/konto`, `/laboratorium` (panel)          | **fałszywy dla tej architektury**: formularze wywołują Server Actions Next.js 16, które przyjmują tylko `POST` i odrzucają żądanie, gdy host z `Origin` różni się od `Host`/`X-Forwarded-Host` (dokumentacja Next.js, „Server Actions > Security”); ciasteczko sesji `__Secure-`, `HttpOnly`, `SameSite=Lax` (`apps/web/lib/auth.test.ts`) |
| Niski   | Strict-Transport-Security Header Not Set [10035], 5                                                                                      | 5 stron panelu                             | tylko odpowiedzi 502 z minut wdrożenia; odpowiedzi 200 mają HSTS. Brak nagłówka na odpowiedzi błędu Caddy do sprawdzenia i ewentualnie dodania w `handle_errors` (`infra/compose/staging/caddy/Caddyfile`)                                                                                                                                 |
| Niski   | Permissions Policy Header Not Set [10063], 12                                                                                            | `_next/static/*`                           | do poprawy w Caddy (nagłówek także dla plików statycznych)                                                                                                                                                                                                                                                                                 |
| Niski   | Cross-Origin-Resource-Policy [90004], 10                                                                                                 | API                                        | do rozważenia (`CORP: cross-origin` jawnie, API jest publiczne)                                                                                                                                                                                                                                                                            |
| Inf.    | Cross-Origin-Embedder-Policy [90004], Timestamp Disclosure [10096], Unexpected Content-Type [100001] (421 na adresach metadanych chmury) | API, panel                                 | bez działania: znaczniki czasu to dane rynkowe, 421 to odmowa Caddy dla nieznanej nazwy                                                                                                                                                                                                                                                    |
| Ostrz.  | Server Error [100000], 2                                                                                                                 | `GET /v1/alerts/unsubscribe?token=…` → 503 | według `http_api/alerts.py` 503 oznacza brak `GOATCASH_ALERTS_UNSUBSCRIBE_SECRET` na stagingu; zgłoszone rozmowie 01                                                                                                                                                                                                                       |

Artefakt `zap-full-staging` (raporty JSON i HTML, 90 dni) jest w przebiegu; z sesji w chmurze
nie da się go pobrać (magazyn artefaktów za proxy), ocena wyżej opiera się na logu joba i kodzie.

## Dalej

Bramka G15 wymaga zielonego przebiegu. Plan: lista fałszywych alarmów w repo (identyfikator
reguły, adres, uzasadnienie z odwołaniem do tej tabeli), którą sprawdza krok oceny w workflow,
z niezależnym recenzentem (kontrola bezpieczeństwa); `Permissions-Policy` dla plików
statycznych w Caddy; powtórka skanu.
