# Praca inżynierska: mapa „rozdział → dokumenty i dowody w repo”

Temat: **Aplikacja webowa do analizy rynku kryptowalut z wykorzystaniem systemu
wieloagentowego** (EN: _A web application for cryptocurrency market analysis using
a multi-agent system_). Zakres pracy dosłownie i tabela „wymóg → etap → dowód”:
[`fundamenty.md`, sekcja 0](../dokumentacja/fundamenty.md#0-zakres-pracy-inżynierskiej).
Decyzja o dwóch ścieżkach: [ADR-0008](../adr/0008-dwie-sciezki.md).

Ten plik pokazuje, skąd brać treść i dowody do każdego rozdziału. Kolumna „Stan” jest
aktualizowana przy domknięciu etapu (✅ tylko z dowodem, ⚠️ dowód niepełny, ⏳ w toku, ⬜ nie rozpoczęto).

| Rozdział pracy (propozycja)                                                        | Dokumenty w repo                                                                                                                                                        | Dowody                                                                                     | Stan |
| ---------------------------------------------------------------------------------- | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------ | ---- |
| 1. Wstęp, cel i zakres                                                             | `fundamenty.md` sekcja 0; `roadmapa.md` „Kolejność prac”                                                                                                                | –                                                                                          | ✅   |
| 2. Analiza dziedziny i rozwiązań istniejących                                      | `fundamenty.md` sekcje 1–3 (decyzje, dane rynkowe, dostawcy)                                                                                                            | –                                                                                          | ⏳   |
| 3. Wymagania funkcjonalne i niefunkcjonalne                                        | `docs/wymagania.yaml` (pole `track: praca`), roadmapa E2 „Wymagania niefunkcjonalne”                                                                                    | `make requirements-check` (bramka G2)                                                      | ✅   |
| 4. Architektura aplikacji                                                          | `fundamenty.md` sekcja 2; `docs/architektura/c4.md`; `docs/architektura/stride.md`; ADR-0001…0009; API v1: [`api.md`](api.md)                                           | G2, G3, G6p (`docs/gates/G2.md`, `G3.md`, `G6p.md`: API v1)                                | ✅   |
| 5. Model danych                                                                    | roadmapa E2 „Model danych”; ADR-0002; migracje `services/platform/src/goatcash/migrations`; kontrakty `packages/contracts` (zdarzenia, `Evidence` v1, OpenAPI)          | G2, G6p (migracje w obie strony z danymi, schematy)                                        | ✅   |
| 6. Infrastruktura i wdrożenie                                                      | ADR-0007; `infra/`; runbooki `docs/runbooks/`                                                                                                                           | G3 (odtworzenie < 30 min, kopie, alerty)                                                   | ✅   |
| 7. Pozyskiwanie i jakość danych                                                    | roadmapa E4 (ścieżka pracy); moduł `marketdata`                                                                                                                         | G4p (`docs/gates/G4p.md`): DQ, raport luk i kompletności                                   | ✅   |
| 8. Metody analizy danych                                                           | [`metody.md`](metody.md) (wskaźniki, agenci, HMM, GARCH, kNN, LightGBM, fuzja, ocena ryzyka, metryki)                                                                   | G5p, G7p, G8p, G9p, G11p (zaliczone)                                                       | ✅   |
| 9. System wieloagentowy                                                            | roadmapa E7 i E9 (ścieżka pracy); moduły `agents`, `ledger`, `fusion`                                                                                                   | G7p (agenci, Ledger), G9p (`docs/gates/G9p.md`: fuzja, ryzyko, podpowiedzi); zaliczone     | ✅   |
| 10. Modele uczenia maszynowego i ich ocena                                         | roadmapa E8 (ścieżka pracy); moduł `ml`; raport walk-forward w `docs/praca/`                                                                                            | G8p (`docs/gates/G8p.md`): odtwarzalność, brak wycieku, raport                             | ✅   |
| 10a. Wyjaśnienie prognozy (SHAP), rozszerzenie 07.12.2026                          | roadmapa E8 „Rozszerzenie 07.12.2026”; [`metody.md`](metody.md), sekcja 8                                                                                               | G8p2 (`docs/gates/G8p2.md`, `G8p2.passed.json`)                                            | ✅   |
| 10b. Agenci językowi: Narrator, Adwokat, czat, generator (rozszerzenie 07.12.2026) | ADR-0009; roadmapa E10 „Ścieżka pracy inżynierskiej”, E11 „Rozszerzenie 07.12.2026”; moduł `llm`; [`metody.md`](metody.md), sekcje 9–11                                 | G10p (`docs/gates/G10p.md`): walidator, ewaluacje, ataki, koszt                            | ⚠️   |
| 11. Moduł testowania strategii                                                     | roadmapa E11 (ścieżka pracy); moduł `backtest`                                                                                                                          | G11p (`docs/gates/G11p.md`): zgodność z przeliczeniem, pułapka                             | ✅   |
| 12. Projekt graficznego interfejsu użytkownika                                     | roadmapa E12a; makiety i design system w `docs/praca/gui/`                                                                                                              | G12p (makiety w repo)                                                                      | ✅   |
| 13. Implementacja prototypu                                                        | `services/platform` (API v1: [`api.md`](api.md)), `apps/web`; `CONTRIBUTING.md`; CI `.github/workflows/ci.yml`                                                          | przebiegi CI na `main`, wdrożenie `app.goatcash.app` (G12p, `docs/gates/G12p.passed.json`) | ✅   |
| 13a. Konta użytkowników (rozszerzenie 07.12.2026)                                  | ADR-0004 „Zmiany”; roadmapa E6 „Rozszerzenie 07.12.2026”; `stride.md` (rozszerzenie)                                                                                    | G6p2 (`docs/gates/G6p2.md`): JWT, IDOR, limity, usunięcie konta                            | ✅   |
| 14. Testy: poprawność modułów analitycznych                                        | `testy.md` (sekcje 1, 2 i 3a); testy w `services/platform/tests`                                                                                                        | raporty bramek pracy `docs/gates/G<nr>p.md` i `G<nr>p.passed.json`                         | ⏳   |
| 15. Testy: prezentacja wyników użytkownikowi                                       | `testy.md` sekcja 3a (G12p); `docs/gates/G12p.md` (Vitest, Playwright, axe, baner porady, język); test z 3 osobami ⏸ produkt (decyzja właściciela 05.12.2026, ADR-0008) | G12p (`docs/gates/G12p.passed.json`), G12p2 (`G12p2.passed.json`: widoki AI i konta)       | ✅   |
| 16. Podsumowanie, ograniczenia i dalszy rozwój                                     | ADR-0008 (co przechodzi do produktu); podsekcje „Dokończenie w ścieżce produktu” w roadmapie                                                                            | –                                                                                          | ⬜   |

## Pliki tego katalogu

- [`metody.md`](metody.md): opis zastosowanych metod analizy danych; uzupełniany przy
  domknięciu E5, E7, E8, E9 i E11, a sekcje 8–11 przy domknięciu G8p2 i G10p (8 ✅; 9–11 ⚠️ do uruchomienia na prawdziwym modelu) (wzory, założenia, ograniczenia, wyniki z raportów bramek).
- [`api.md`](api.md): API v1 tylko do odczytu (E6): rola w systemie, decyzje D1–D5
  z uzasadnieniem, bezpieczeństwo, cache, testy i wyniki G6p, co przechodzi do produktu.
- `gui/` (E12a): persony, zadania kluczowe, architektura informacji, specyfikacja ekranów
  i komponentów, mini design system, makiety lo-fi (SVG) i eksport z Figma Free
  (`gui/eksport/`: PNG lo-fi i hi-fi, PDF design systemu), link do pliku w Figmie.
- `test-uzytkownikow.md` (E12b): scenariusz i kwestionariusz SUS testu z 3 osobami. Wyników
  nie ma: decyzja właściciela 05.12.2026 „nie robimy test z 3 osobami” (ADR-0008); test
  nie jest częścią G12p, wraca w ścieżce produktu.
- Raporty walk-forward (E7, E8, E9): wyniki względem punktów odniesienia, opisane uczciwie,
  także gdy model nie ma przewagi. E7: `docs/gates/G7p.md` (raport kalibracji agentów na
  danych staging) i `services/platform/src/goatcash/agents/config/walkforward.json`. E8:
  [`raport-ml-24h.md`](raport-ml-24h.md) (wyniki z `ml-report.yml` 47093743896 na `main`,
  03.12.2026, po audycie E8: brak przewagi w kierunku, pokrycie q10–q90 82,8%).
  E9: `docs/gates/G9p.md` (raport fuzji z `ml-report.yml` 47205605249, job `fusion-report`,
  03.12.2026: żaden agent bez przewagi nad częstością wzrostów, reguła awaryjna, kwantyle
  oceny z pokryciem q05–q95 89,9%, poziomy ryzyka) i `metody.md`, sekcja 6.
