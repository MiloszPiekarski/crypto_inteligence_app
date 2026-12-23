# Runbook: awaria giełdy przy otwartych pozycjach bota

E15-9 (bramka G15). **Stan 20.12.2026: bota jeszcze nie ma.** Etap E14 to kroki M6–M7
Mózgu AI (ADR-0012); `goatcash/bot_core/` i `services/executor/` są szkieletami, a schemat
`bot.*` (pozycje, intencje zleceń, zlecenia, wyłączniki) istnieje od migracji 0001
(`services/platform/src/goatcash/migrations/versions/v0001_schemat_poczatkowy.py`). Bot pracuje
wyłącznie w trybie papierowym i na testnecie, dopóki właściciel jawnie nie zdecyduje inaczej
(`CLAUDE.md`, „Tryb ścieżki produktu”, pkt 6).

Ten runbook ma dwie części: procedurę (obowiązuje od pierwszego uruchomienia bota, także
papierowego) i **wymagania dla kroku M7**, bez których procedury nie da się wykonać. Rozmowa 09
sprawdza je przy domknięciu G15 (G15 wymaga G14b); rozmowa Mózgu AI dostaje je jako wniosek
(`docs/produkt/stan/09.md`).

## Objawy

- giełda nie odpowiada (timeouty, 5xx), odrzuca zlecenia albo ogłasza przerwę techniczną;
- WebSocket konta milczy, a REST zwraca błędy; stan zleceń nieznany;
- skok ceny albo zamrożona cena tylko na tej giełdzie (`docs/runbooks/bledne-dane-gieldy.md`);
- alert na Telegram: uruchomienie wyłącznika, odrzucone zlecenie, rozbieżność pozycji.

## Zasady (niezmienne)

1. **Ochrona pozycji leży na giełdzie, nie w naszym procesie:** każda otwarta pozycja ma
   stop-loss złożony na giełdzie w chwili otwarcia (`docs/dokumentacja/mozg-ai.md`, tabela
   ryzyk: „stop-lossy złożone na giełdzie, działają nawet przy awarii systemu”).
2. **Przy niepewności nic nowego:** stan giełdy inny niż zdrowy = żadnych nowych pozycji
   i żadnych zmian wielkości; tylko zamknięcia i obrona istniejących.
3. **Prawdziwe zlecenia uruchamia wyłącznie właściciel** (ADR-0011 pkt 5). Asystent nie
   składa, nie anuluje i nie zamyka zleceń na koncie z prawdziwymi środkami.

## Działania

1. **Wyłącznik:** włączyć `bot.kill_switches` w zakresie `global` (albo `bot` dla jednej
   konfiguracji) z powodem i autorem. Wyłącznik blokuje nowe intencje zleceń; nie zamyka
   pozycji.
2. **Stan pozycji z dwóch stron:** porównać `bot.positions` z saldem i otwartymi zleceniami
   na giełdzie (strona WWW albo aplikacja giełdy, gdy API nie działa). Zlecenia
   w stanie `pending` po naszej stronie mogły zostać wykonane: rozstrzyga giełda
   (`client_order_id` jest unikalny, więc ponowienie nie zdubluje zlecenia).
3. **Stop-lossy na miejscu:** dla każdej pozycji sprawdzić na giełdzie, że zlecenie
   ochronne istnieje. Brak stop-lossa przy niedostępnym API: właściciel ustawia go ręcznie
   na stronie giełdy albo zamyka pozycję (decyzja właściciela, nie asystenta).
4. **Awaria przedłuża się (> 1 h) albo giełda wstrzymuje wypłaty:** właściciel decyduje
   o zamknięciu pozycji na tej giełdzie po jej powrocie; zapis w dzienniku zdarzeń bota.
5. **Po powrocie giełdy:** uzgodnienie (rekoncyliacja) pozycji, zleceń i wypełnień
   z giełdą przed wyłączeniem wyłącznika; wyłącznik zdejmuje właściciel.

## Sprawdzenie po działaniach

- `bot.positions` = stan konta na giełdzie (ilość i średnia cena) dla każdej pary;
- 0 zleceń w stanie `pending` starszych niż 5 min;
- dziennik `bot.bot_events` ma wpis o wyłączniku (kto, kiedy, dlaczego) i o jego zdjęciu.

## Wymagania dla kroku M7 (do sprawdzenia przy G15)

| Nr  | Wymaganie                                                                                                               | Test, który to pokaże (M7, bramka G14b)                             |
| --- | ----------------------------------------------------------------------------------------------------------------------- | ------------------------------------------------------------------- |
| B1  | Stop-loss składany na giełdzie razem z otwarciem pozycji (zlecenie warunkowe albo OCO), nie pilnowany przez nasz proces | testnet: pozycja bez stop-lossa na giełdzie = 0 przypadków          |
| B2  | Wyłącznik (`bot.kill_switches`) blokuje nowe intencje zleceń w ≤ 1 s, bez restartu                                      | test integracyjny: intencja po włączeniu wyłącznika odrzucona       |
| B3  | Automatyczny wyłącznik przy N kolejnych błędach giełdy albo braku danych konta > 60 s                                   | Toxiproxy: zerwane połączenie z giełdą → wyłącznik włączony         |
| B4  | Rekoncyliacja pozycji, zleceń i wypełnień z giełdą po każdym ponownym połączeniu, zanim przyjdzie nowa intencja         | testnet: rozbieżność wstrzyknięta → wykryta i zgłoszona na Telegram |
| B5  | Idempotentne zlecenia (`client_order_id`), ponowienie po timeoucie nie dubluje zlecenia                                 | atrapa giełdy: timeout po przyjęciu zlecenia → jedno zlecenie       |
| B6  | Stan danych pary inny niż `ok` (DQ) blokuje nowe pozycje na tej parze                                                   | test jednostkowy strażnika ryzyka                                   |
| B7  | Klucze giełdy bez prawa wypłat, odrzucane przy dodaniu (F-30)                                                           | G14b                                                                |
