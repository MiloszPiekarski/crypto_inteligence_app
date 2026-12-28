# Utrzymanie GoatCash (E17): rytm operacyjny i raport miesięczny

Karta E17 w roadmapie („Rytm operacyjny”), wymaganie F-34 („1 raport na każdy miesiąc
utrzymania”, `docs/wymagania.yaml`), inwentaryzacja E17-1…E17-8. E17 to tryb ciągły: każda nowa
funkcja przechodzi ADR → implementacja → testy → mini-bramka. Raporty miesięczne trafiają do
`docs/utrzymanie/raporty/RRRR-MM.md` według [szablonu](raport-miesieczny-szablon.md).

Stan na 21.12.2026 (rozmowa 10). Legenda: ✅ działa automatycznie z dowodem w repo, ⏳ częściowo,
⬜ brak. Produkcji jeszcze nie ma (ADR-0015 czeka na decyzję), więc wszystko poniżej dotyczy
stagingu; produkcja dostaje te same mechanizmy w PR-ach E16.

## Codziennie (automatycznie)

| Czynność                           | Jak                                                                                                            | Stan |
| ---------------------------------- | -------------------------------------------------------------------------------------------------------------- | ---- |
| Kopie bazy                         | pgBackRest: pełna w niedzielę 02:30 UTC, przyrostowa codziennie, WAL ciągle (timery z roli Ansible `goatcash`) | ✅   |
| Testy kontraktowe zewnętrznych API | rozmowa 03 (E4-14, E17-2, PR #431)                                                                             | ⏳   |
| Kontrola kosztów LLM               | dzienne limity w bramce LLM (`budgets_usd_per_day`: narrator 0,05, czat 0,07, generator 0,03 USD)              | ✅   |
| Monitoring syntetyczny             | Grafana Synthetic Monitoring `/v1/health` co 60 s, Better Stack co 180 s; logowanie i strona aktywa: ⬜        | ⏳   |

## Co tydzień

| Czynność                             | Jak                                                        | Stan |
| ------------------------------------ | ---------------------------------------------------------- | ---- |
| Test odtworzenia kopii               | `restore-test.yml`, poniedziałek 04:17 UTC                 | ✅   |
| Skan z zewnątrz (porty, Lynis)       | `external-scan.yml`, poniedziałek 05:41 UTC                | ✅   |
| Aktualizacje zależności              | Dependabot, przegląd codzienny 08:17 UTC, reguła 2 tygodni | ✅   |
| Retrening i promocja modeli, ablacje | Mózg AI (M6) / ⬜ raport ablacji                           | ⏳   |
| Przegląd alertów i błędów Sentry     | Sentry na koncie projektu (E0-2) jeszcze nie działa        | ⬜   |

## Co miesiąc

| Czynność                                             | Jak                                                                                                        | Stan |
| ---------------------------------------------------- | ---------------------------------------------------------------------------------------------------------- | ---- |
| Przegląd kosztów i limitów dostawców                 | raport miesięczny, sekcja „Koszty” (dane podaje właściciel)                                                | ⬜   |
| Przegląd wersji modeli LLM i komunikatów o wycofaniu | raport miesięczny, sekcja „Modele językowe”                                                                | ⬜   |
| Raport Ledgera dla użytkowników                      | po starcie produkcji (E16); dane z rejestru prognoz i sygnałów (endpointu dla użytkowników jeszcze nie ma) | ⬜   |

## Co kwartał

| Czynność                         | Jak                                                       | Stan |
| -------------------------------- | --------------------------------------------------------- | ---- |
| Ćwiczenie DR                     | runbook `docs/runbooks/wymiana-serwera.md`, raport w E15  | ⬜   |
| Rotacja sekretów                 | runbook `docs/runbooks/rotacja-sekretow.md` (co 12 mies.) | ⏳   |
| Przegląd ASVS dla nowych funkcji | lista ASVS z E15 (rozmowa 09)                             | ⬜   |
| Przegląd ADR                     | lista ADR ze statusem „proponowana” albo przestarzałe     | ⬜   |

## Kto co robi

- Asystent przygotowuje raport miesięczny z tego, co widać w repo i w CI (przebiegi,
  zgłoszenia, statusy bramek), i oznacza pola, które uzupełnia właściciel.
- Właściciel podaje koszty z konsol dostawców (Oracle, Cloudflare, dostawca produkcji, LLM)
  i zatwierdza zmiany planów i limitów (twardy stop kosztowy).
