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

| Ważność | Alert (ZAP)                                                                                                                              | Gdzie                                      | Ocena                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                      |
| ------- | ---------------------------------------------------------------------------------------------------------------------------------------- | ------------------------------------------ | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| Wysoki  | SQL Injection [40018], 1                                                                                                                 | `POST /v1/backtests`                       | **fałszywy**: dowodem ZAP jest odpowiedź 429 (limit backtestów na godzinę), czyli różnica 200/429, a nie skutek wstrzyknięcia; ciało ściśle typowane (`BacktestRequest`: UUID, znaczniki czasu, `strict` liczby, `extra="forbid"`), zapytania czytników parametryzowane (`%(id)s` w `marketdata/_impl/read.py`)                                                                                                                                                                                                                                                                                                                            |
| Średni  | Absence of Anti-CSRF Tokens [10202], 5                                                                                                   | `/konto`, `/laboratorium` (panel)          | **fałszywy dla tej architektury**: formularze wywołują Server Actions Next.js 16, które przyjmują tylko `POST` i odrzucają żądanie, gdy host z `Origin` różni się od `Host`/`X-Forwarded-Host` (dokumentacja Next.js, „Server Actions > Security”); ciasteczko sesji `__Secure-`, `HttpOnly`, `SameSite=Lax` (`apps/web/lib/auth.test.ts`); sprawdzenie na stagingu 25.12.2026: `POST /konto` z nagłówkiem `Next-Action` (nieistniejąca akcja) i `Origin: https://app.goatcash.app` daje 409 „Server Action unavailable”, a to samo z `Origin: https://evil.example` daje 500 przed wyszukaniem akcji (odrzucenie żądania z obcego źródła) |
| Niski   | Strict-Transport-Security Header Not Set [10035], 5                                                                                      | 5 stron panelu                             | tylko odpowiedzi 502 z minut wdrożenia; odpowiedzi 200 mają HSTS. Brak nagłówka na odpowiedzi błędu Caddy do sprawdzenia i ewentualnie dodania w `handle_errors` (`infra/compose/staging/caddy/Caddyfile`)                                                                                                                                                                                                                                                                                                                                                                                                                                 |
| Niski   | Permissions Policy Header Not Set [10063], 12                                                                                            | `_next/static/*`                           | do poprawy w Caddy (nagłówek także dla plików statycznych)                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                 |
| Niski   | Cross-Origin-Resource-Policy [90004], 10                                                                                                 | API                                        | do rozważenia (`CORP: cross-origin` jawnie, API jest publiczne)                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                            |
| Inf.    | Cross-Origin-Embedder-Policy [90004], Timestamp Disclosure [10096], Unexpected Content-Type [100001] (421 na adresach metadanych chmury) | API, panel                                 | bez działania: znaczniki czasu to dane rynkowe, 421 to odmowa Caddy dla nieznanej nazwy                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                    |
| Ostrz.  | Server Error [100000], 2                                                                                                                 | `GET /v1/alerts/unsubscribe?token=…` → 503 | **znane, zamierzone** (rozmowa 08): bez sekretu `GOATCASH_ALERTS_UNSUBSCRIBE_SECRET` nie da się sprawdzić tokenu, więc kontrakt to Problem 503 z `Retry-After: 300` (test `test_unsubscribe_without_secret_is_503`); fałszywe 200 dałoby link wyglądający na działający. Znika po dodaniu przez właściciela sekcji SOPS `alerts` (`docs/runbooks/alerty-staging.md`)                                                                                                                                                                                                                                                                       |

Artefakt `zap-full-staging` (raporty JSON i HTML, 90 dni) jest w przebiegu; z sesji w chmurze
nie da się go pobrać (magazyn artefaktów za proxy), ocena wyżej opiera się na logu joba i kodzie.

## Przebieg 26.12.2026 (ocena `scripts/zap_ocena.py`, PR #537) ✅

[51974683413](https://github.com/MiloszPiekarski/crypto_inteligence_app/actions/runs/51974683413),
16:22–20:17 UTC, staging `46ef4a7`, lista fałszywych alarmów pusta. Odwiedzone adresy: API 179,
panel 87. Wynik: **PASS, 0 alertów wysokich** (ani na liście, ani poza nią).

- SQL Injection [40018] na `POST /v1/backtests` się nie powtórzył: to potwierdza ocenę
  z 25.12 (alert zależny od chwili, w której limit backtestów zwraca 429), więc wpisu na listę
  fałszywych alarmów nie dodajemy.
- Średni: Absence of Anti-CSRF Tokens [10202], 5 z 5 wystąpień, tylko formularze Server Actions
  na `/konto` i `/laboratorium` (ocena jak wyżej: kontrola Origin sprawdzona na stagingu,
  `SameSite=Lax`).
- Niskie: Permissions-Policy na plikach `_next/static` [10063], Cross-Origin-Resource-Policy
  w API i Cross-Origin-Embedder-Policy [90004], Timestamp Disclosure [10096].
- Ostrzeżenie: 503 na `/v1/alerts/unsubscribe` (znane, sekcja SOPS `alerts` u właściciela).

To jest dowód pełnego ZAP do bramki G15 (pozycja „pełny ZAP” w bloku dowodów).

## Odtworzenie lokalne alertu 40018

Ten sam ZAP 2.17.1 z tymi samymi regułami na lokalnym API (dane testowe), tylko lokalna witryna
(`-O` i `--add-host`): z limitami jak na stagingu i bez limitów 40018 PASS, 0 alertów wysokich
(szczegóły i zgłoszony błąd pierwszej próby: `docs/recenzje/E15-pr4.md`).

## Lista fałszywych alarmów

`tests/zap/falszywe-alarmy.json`, ocena w `scripts/zap_ocena.py` (PR #537, recenzja E15-pr4):
wpis = reguła, metoda, dokładny adres i parametr, test-dowód w repo, data ważności ≤ 120 dni.
Wpis przeterminowany psuje test `scripts/tests/test_zap_ocena.py` w CI każdego PR (świadomie,
recenzja R9: wymusza ponowną ocenę). Wpis 40018 wraca po przebiegu, który wypisze parametr.

## Dalej

Zielony przebieg jest (26.12.2026, wyżej), a lista fałszywych alarmów i jej ocena są w repo (PR #537).
Zostaje drobiazg spoza bramki: `Permissions-Policy` dla plików statycznych w Caddy (plik wspólny,
zgłoszone rozmowie 01).
