# Recenzja: kopia odpowiedzi w procesie (E15), gałąź `claude/E6-cache-lokalny`

Recenzję wykonał niezależny recenzent (osobny agent) 30.12.2026. Zakres: `git diff origin/main...HEAD`
(commit 855b36f6, `http_api/cache.py`, `tests/api/test_api_cache_local.py`). Recenzent nie zmieniał
repozytorium. Powód recenzji: cache całych odpowiedzi nie może podać danych jednego użytkownika
innemu (tryb ścieżki produktu, pkt 5).

## Werdykt

Brak uwag krytycznych (K) i ważnych (D), 4 uwagi drobne (N). Recenzent przeszedł 58 testów
(`test_api_cache_local.py`, `test_api_cache.py`).

Sprawdzone i w porządku:

- **Endpointy publiczne:** trzy krótko buforowane endpointy (`analysis.py` ocena i perspektywa,
  `signals.py` sygnał aktywa) nie zależą od konta, nagłówków ani ciasteczek.
- **Middleware i nagłówki:** `ResponseCache` jest najbardziej wewnętrznym middleware, więc CORS,
  nagłówki bezpieczeństwa i ReadLimit działają także przy trafieniu.
- **Co trafia do cache:** tylko 200 z `application/json`. HEAD i ścieżki z ukośnikiem na końcu
  omijają cache.
- **Wersje i wyścigi:** wersje lokalne są czytane przed liczeniem. `_bump` następuje po `INCR`,
  więc przepisanie z Valkey do kopii w procesie nie tworzy wpisu starszego od klucza.
- **Ponowne połączenie i słuchacz:** połączenie słuchacza podbija `GLOBAL`. Niezdrowy słuchacz
  jest sprawdzany przed odczytem kopii.
- **Wątki i pamięć:** jeden wątek zapisuje wersje, a `LocalResponses` ma blokadę. Limity pamięci
  są ograniczone.

## Uwagi i odpowiedź autora

| Nr    | Uwaga recenzenta                                                                                                                                                                                                                    | Odpowiedź (commit po recenzji)                                                                                                                                                                                                                                          |
| ----- | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| N1    | `sorted(query)` łączy `?horizon=1d&horizon=4h` i odwrotną kolejność pod jednym kluczem, a aplikacja bierze ostatnią wartość. Problem istniał już wcześniej dla `timeframe`.                                                         | Poprawione. `_canonical` sortuje stabilnie po nazwie, więc powtórzenia zostają w kolejności z adresu (Valkey i kopia w procesie). Test `test_repeated_parameter_order_is_a_different_entry`; mutacja „pełne sortowanie” go łamie.                                       |
| N2    | Kopia w procesie zależy od słuchacza własnego procesu, a nie od wersji w Valkey podbitych przez drugi proces.                                                                                                                       | Opisane w docstringu `cache.py`. Słuchacz widzi zdarzenie najpóźniej po `STALE_AFTER_S`, a w przeciwnym razie jest niezdrowy i cache jest omijany.                                                                                                                      |
| N3    | Sygnał wygasły (`entry_valid_until`) albo rozliczony bez nowego zdarzenia bywa jeszcze do 15 s pokazany jako aktywny, z `next_check` sprzed tej chwili. Endpoint czyta tylko `http_api`, nie czytają go ani bot papierowy, ani E14. | Przyjęte jako kompromis 15 s, dopisane wprost w docstringu `cache.py` i w decyzji w `docs/produkt/stan/02.md`.                                                                                                                                                          |
| N4    | Inny zapis UUID (36 znaków, myślniki w innych miejscach) przechodził przez wyrażenie regularne, a `candle.closed` nie unieważniał takiego klucza. Problem istniał już wcześniej w Valkey.                                           | Poprawione. `CACHED`, `SHORT` i `ASSET_IN_PATH` przyjmują tylko kanoniczny UUID, a inne zapisy omijają cache. Test `test_non_canonical_uuid_bypasses_cache`; mutacja „dawne wyrażenie” go łamie.                                                                        |
| Testy | Brak testu wyścigu dla krótkich endpointów i sprawdzenia rozmiaru po pominięciu za dużego wpisu.                                                                                                                                    | Dodane: `test_short_race_response_computed_before_event_is_never_served` i asercja `size` w `test_local_responses_bounds`. Testu „wygasły sygnał znika po 15 s” nie dodaję, bo pokrywa go test TTL krótkiej kopii (`test_short_ttl_and_assessment_updated_invalidate`). |
