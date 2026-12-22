# Runbook: błędne dane z giełdy

E15-9 (bramka G15). Dotyczy świec i danych pochodnych z OKX i Bybit (`goatcash.marketdata`,
`goatcash.stream`), od których zależą cechy, oceny, sygnały E19 i Mózg AI.

## Objawy

- skok ceny jednej giełdy, którego druga nie potwierdza (knot, cena 0, zamrożona cena);
- panel: stan danych `degraded`, `stale` albo `down` przy aktywie (tabela przeglądu,
  `apps/web/components/TabelaPrzegladu.tsx`), brak świeżej oceny;
- „Brak sygnału” dla wszystkich par naraz po zdarzeniu na jednej giełdzie.

## Jak działa ochrona (stan kodu)

Kontrola jakości (`services/platform/src/goatcash/marketdata/_impl/dq.py`; minutowa:
`services/platform/src/goatcash/stream/_impl/dq.py`):

- **odrzucenie** (świeca nie trafia do bazy): cena ≤ 0, niespójne OHLC, wolumen < 0, duplikat;
- **oznaczenie** (świeca zostaje, ale nie liczy się do ceny referencyjnej ani statystyk):
  odchylenie od drugiej giełdy > 3%, skok > 8 odchyleń standardowych bez potwierdzenia;
- **nieaktualność:** brak świecy 1 h dłużej niż 2 h po zamknięciu (`dq_status`).

Cena referencyjna (`candles_ref`) łączy obie giełdy, więc błąd jednej zwykle nie przechodzi
dalej. Zdarzenia zapisują się w `dq_events` (rodzaj, giełda, czas).

## Diagnoza

1. Które giełdy i pary: zdarzenia DQ z ostatnich 24 h. Bez logowania na serwer:
   `staging-logs.yml` (linie `stream` i `ingest`) albo `data-report.yml` (raport danych).
2. Czy błąd jest po stronie giełdy (porównanie z jej stroną statusu i drugim źródłem), czy
   naszej (parsowanie, strefa czasu, zmiana formatu API: codzienny test kontraktowy E4-14,
   po scaleniu PR rozmowy 03).
3. Czy błędne świece weszły do ceny referencyjnej: wersje świec (`candles_ref_versions`).

## Działania

1. **Błąd po stronie giełdy, wykryty przez DQ:** nic nie robić poza obserwacją; świece
   oznaczone nie wpływają na ocenę. Gdy trwa > 2 h, druga giełda wystarcza (stan `degraded`).
2. **Błąd przeszedł kontrolę (świeca w cenie referencyjnej):** zgłoszenie z etykietą `E4`
   (rozmowa 03) z przykładem świecy; test w `services/platform/tests/marketdata/`
   odtwarzający przypadek; poprawka reguły DQ; ponowne przeliczenie od pierwszej złej
   świecy przez wersje świec (nowa wersja, stara zostaje do audytu).
3. **Zmiana formatu API giełdy:** test kontraktowy pada; adapter poprawia rozmowa 03.
   Do poprawki świece tej giełdy są odrzucane albo oznaczane przez DQ, a cena referencyjna
   opiera się na drugiej giełdzie (`degraded`). Przełącznika „wyłącz giełdę” w konfiguracji
   dziś nie ma (`marketdata/config/universe.toml`: stała para `primary`/`secondary`);
   zapisane jako wniosek dla rozmowy 03 w `docs/produkt/stan/09.md`.
4. **Bot (od M7):** przy stanie innym niż `ok` dla pary bot nie otwiera nowych pozycji
   (`docs/runbooks/awaria-gieldy-bot.md`).

## Sprawdzenie po działaniach

- `dq_status` dla pary wraca do `ok`;
- ocena i sygnał przeliczone po nowej wersji świec (godzina następnej świecy);
- test odtwarzający przypadek zielony w CI.
