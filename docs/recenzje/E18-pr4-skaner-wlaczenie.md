# Recenzja bezpieczeństwa: E18, PR 4, włączenie skanera Solana kluczem z SOPS

Niezależny recenzent (osobny agent, „Tryb ścieżki produktu”, pkt 5: sekrety), 28.12.2026,
gałąź `claude/E18-skaner-wlaczenie` na `195daf58`. Wynik: 0 krytycznych, 0 ważnych,
3 drobne. Wszystkie trzy poprawione w tym samym PR.

## Sprawdzone bez zastrzeżeń

- **Wyciek sekretu:** komunikaty `deploy.sh` bez wartości; transport RPC ukrywa adres
  w `repr`, wyjątki klienta HTTP zamieniane na nazwę typu; logi serwisu i API bez adresu;
  odpowiedzi 503, 429 i 422 bez adresu; brak instrumentacji OTel klienta HTTP (adres nie trafia
  do śladów); komenda z runbooka wypisuje tylko nazwy kluczy i `True`/`False`.
- **Wstrzyknięcie:** adres nie trafia do `.env` ani do pliku compose (deploy.sh zapisuje tylko
  `COMPOSE_FILE`); wyrażenie wyklucza `$`, spacje i cudzysłowy, więc Compose nie podstawi
  zmiennej z wartości; nowe linie odrzuca wcześniej `goatcash-render-env`.
- **Najmniejsze uprawnienia:** klucz i sieć `solana-egress` tylko dla api; sieć bez innych
  usług (wzorzec `ai-egress`, ADR-0009 „Zmiany”, R5); suma sieci przy kilku nakładkach
  sprawdzona w teście Compose.
- **Wyłączenie:** `solana` w sekcjach opcjonalnych `goatcash-render-env`, test jednostkowy
  i test Compose padłyby bez tej zmiany.

## Odpowiedzi i poprawki

| Ustalenie                                                                                               | Działanie                                                                                                                                                                                                                          | Gdzie                                      | Test                                                                                      |
| ------------------------------------------------------------------------------------------------------- | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ------------------------------------------ | ----------------------------------------------------------------------------------------- |
| D1: runbook, wyłączenie bez sprawdzenia w logach (stara wersja `goatcash-render-env` nie usuwa pliku)   | poprawione: krok 4 wymaga obu linii w logu (`usunięto … env/solana.env` i `skaner Solana: wyłączony`), STOP i `ansible-staging`, gdy pierwszej brak                                                                                | `docs/runbooks/skaner-solana.md`           | `test_runbooks.py` (ścieżki i indeks)                                                     |
| D2: nakładka włączała się bez logowania, choć skan jest tylko dla zalogowanych (zbędne wyjście i klucz) | poprawione: warunek `compose.login.yaml` jak przy poczcie konta; komunikat „wymaga logowania”                                                                                                                                      | `infra/compose/staging/deploy.sh`, runbook | `test_deploy_enables_overlays_only_with_complete_secrets`, `compose_staging_test.sh` (1i) |
| D3: brak testu samego wyrażenia regularnego (tylko porównanie tekstu)                                   | poprawione: test parametryczny wyciąga wyrażenie z `deploy.sh` i sprawdza je w bashu na 3 dobrych adresach (Helius, QuickNode, Alchemy) i 15 złych (`http`, `$`, spacja, `#`, cudzysłowy, `@`, port, IP, nowa linia, `;`, `` ` ``) | `scripts/tests/test_workflows.py`          | `test_deploy_solana_rpc_regex`                                                            |

Pełnego testu Compose recenzent nie uruchamiał (wymaga obrazów); biegnie w CI (G3).
