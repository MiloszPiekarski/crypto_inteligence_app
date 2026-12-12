# Recenzja: budżet narratora 0,05 USD/dzień (ADR-0009 (45), audyt końcowy 12.12.2026)

- Zakres: `services/platform/src/goatcash/llm/config/models.yaml` (narrator 0,20 → 0,05),
  `test_llm_resilience.py::test_daily_budgets_fit_owner_limit`, ADR-0009 pkt 11 i (45),
  `docs/runbooks/logowanie-i-ai-staging.md`.
- Powód: logi `staging-logs` 48898615530 (11.12, 20:00–23:05): 46 × `fallback_budget`
  narratora i adwokata; koszt ze stagingiem do ok. 8,93 USD z limitu 10 USD.
- Recenzent: niezależny agent bez kontekstu rozmowy (warstwa LLM, `CLAUDE.md`, tryb pkt 5
  i 10), bez płatnych wywołań.

## Werdykt

Do poprawy tylko w tekście; kod, konfiguracja i test bez uwag. Sprawdzone: budżet narratora
nie jest dzielony per konto (narrator woła bramę bez `owner`), rezerwacja najgorszego
przypadku pary narrator i adwokat to ok. 8,3 tys. µUSD (budżet 50 tys. µUSD mieści kilka
narracji dziennie), `real_eval.py` nadpisuje budżety własnym limitem (`llm-eval` bez
wpływu), po wyczerpaniu budżetu szablon bez błędu (`test_budget_exceeded_gives_template_without_call`,
`tests/api/test_api_narrative.py`). Testy: `tests/llm` 1677 zaliczonych.

| ustalenie                                                                                                                  | waga          | obsługa                                                                                      |
| -------------------------------------------------------------------------------------------------------------------------- | ------------- | -------------------------------------------------------------------------------------------- |
| ADR (45): „a nie mniej, jak zakładał wcześniejszy rachunek” nieprawdziwe (wcześniej też górna granica, ale tylko do 10.12) | średnia       | zdanie poprawione                                                                            |
| ADR (45) bez informacji, że zmiana odsuwa przekroczenie limitu, a nie wyklucza (ok. 7 dób) i co zatrzymuje wydatki         | średnia       | dopisane (kredyty przedpłacone, decyzja właściciela)                                         |
| odnośnik do listy decyzji w raporcie audytu, której jeszcze nie ma                                                         | niska         | lista powstaje w PR dokumentacji audytu; odnośnik zostaje ogólny („raport audytu końcowego”) |
| „codziennie” przy logach z jednego wieczoru                                                                                | niska         | „wyczerpał budżet (11.12)” w ADR, `models.yaml` i teście                                     |
| trzy różne daty zmiany                                                                                                     | niska         | „od wdrożenia po scaleniu, 12.12.2026” wszędzie                                              |
| ADR pkt 11 bez odsyłacza                                                                                                   | niska         | dopisany odsyłacz do (45)                                                                    |
| runbook „ok. 4,5 USD/mies.” sugeruje długie działanie                                                                      | niska         | „najwyżej ok. 7 dób w najgorszym razie”                                                      |
| test tylko z górną granicą                                                                                                 | sugestia      | dolna granica 0,02 USD w teście                                                              |
| koszt 8,62 USD w `G10p.md`, `stan-pracy.md`, raporcie audytu; limit `llm-eval` 1 USD i kredyty 5/10 USD w runbooku         | poza zakresem | PR dokumentacji audytu końcowego                                                             |
