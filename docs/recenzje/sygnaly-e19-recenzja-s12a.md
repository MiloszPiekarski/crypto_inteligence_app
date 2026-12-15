# Recenzja niezależna: S12a kontrakty kwartalne

Data: 15.12.2026. Recenzent: osobny agent, tylko odczyt, z własnymi skryptami na danych
eksperymentu, publicznym API Binance (`indexPriceKlines`, `exchangeInfo`, `delivery-price`)
i testami na Postgresie. Zakres: `git diff origin/main 93b33ff` (gałąź
`claude/E19-S12-kwartalne`), w tym nowe uprawnienia kont ingest (zapis) i api (odczyt)
do `futures_basis`.

## Werdykt recenzenta

**Zmiany wymagane:** pomysł się broni (po poprawie modelu rozliczenia wynik jest pewniejszy),
ale 3 liczby lub zdania pokazywane właścicielowi były nieprawdziwe (B1–B3). Uprawnienia,
zapytania, migracja, brak zaglądania w przyszłość i zgodność produkcji z eksperymentem bez
zastrzeżeń; `deliveryDate` z `exchangeInfo` to 08:00 UTC (sprawdzone na żywo).

## Ustalenia i poprawki (asystent, zgoda ogólna właściciela 15.12.2026)

| Ustalenie                                                                                                    | Stan                        | Co zrobiono                                                                                                                                                                                                            |
| ------------------------------------------------------------------------------------------------------------ | --------------------------- | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| B1: zły model rozliczenia dla 28 z 36 kontraktów (do IX 2024 średnia indeksu z 60 min, od XII 2024 z 30 min) | poprawione                  | Okno zależne od daty (`window_min`), wyjście ze spotu ze średniej tego okna; różnica od ceny rozliczenia najwyżej 0,08% (było 0,66%), 1. percentyl błędu −0,03 pkt (było −0,79); konfiguracja, raport, S28 od nowa.    |
| B2: koszty bez opłaty za rozliczenie                                                                         | poprawione                  | Koszty 0,27% (spot 0,1% × 2, kontrakt 0,02% z limitem + 0,05% rozliczenie); w raporcie zastrzeżenie, że stawki trzeba potwierdzić w tabeli opłat konta.                                                                |
| B3: „depozyt bez dźwigni” nie chroni przed likwidacją (krótka noga do 176%)                                  | poprawione                  | Plan: tylko konto, w którym spot zabezpiecza kontrakt, albo depozyt ≥ 2× wartości z dopłatą; zmierzony najgorszy ruch w API (`test_worst_short`) i na stronie; zysk w skali roku opisany jako od wartości jednej nogi. |
| W1: 10 kontraktów poza API cen rozliczenia, okres opisany jako „2021–2026”                                   | poprawione                  | Ceny zastępcze z indeksu (46 kontraktów), rzeczywisty okres wejść w raporcie i konfiguracji.                                                                                                                           |
| W2: „rozlicza się po cenie spot”                                                                             | poprawione                  | „po średniej indeksu (kilka giełd)” z zmierzoną różnicą sprzedaży spotu (≤ 0,08%).                                                                                                                                     |
| W3: dostęp serwera do Binance niesprawdzony                                                                  | do sprawdzenia po wdrożeniu | Sonda `marketdata-probe` uruchamia kod z obrazu serwera, który nie zna Binance; sprawdzenie po wdrożeniu: niepusta lista `quarterly` w `GET https://api.goatcash.app/v1/signals` (raport, roadmapa ⚠️).                |
| W4: próg ustalony na tych samych danych                                                                      | zapisane                    | Zdanie w raporcie i w kodzie (`SIGNAL_THRESHOLD`).                                                                                                                                                                     |
| D1: błąd jednego kontraktu przerywał cały przebieg                                                           | poprawione                  | `try` na kontrakt, błędy w `failed`, test.                                                                                                                                                                             |
| D2: ingest z SELECT na `futures_basis`                                                                       | poprawione                  | Tylko INSERT kolumn; test, że SELECT jest odrzucony.                                                                                                                                                                   |
| D3: liczba zapisów zawyżona przy konflikcie                                                                  | poprawione                  | `cur.rowcount`, test konfliktu (0).                                                                                                                                                                                    |
| D4: plan bez godziny cen                                                                                     | poprawione                  | „ceny z HH:MM” w kroku 1.                                                                                                                                                                                              |
| D5: 14 i 120 na sztywno w stronie                                                                            | poprawione                  | `min_days`, `max_days` w API.                                                                                                                                                                                          |
| D6: dni liczone od początku świecy w teście                                                                  | zapisane                    | Zdanie w raporcie (różnica 1/24 dnia).                                                                                                                                                                                 |
| D7: najgorszy ruch z zamknięć godzinowych                                                                    | zapisane                    | Nazwany w raporcie i w API „dolne oszacowanie”.                                                                                                                                                                        |
| D8: strona BTC/ETH bez komunikatu przy braku cen                                                             | poprawione                  | „Kontrakty kwartalne BTC: brak świeżych cen z Binance”.                                                                                                                                                                |

## Ponowna recenzja (commit e26a0ce)

Werdykt: **można scalać**; B1–B3, W1, W2, D1–D5 i D8 naprawione naprawdę (wynik i konfiguracja
odtworzone bajt w bajt, okno rozliczenia potwierdzone na kontrakcie 241227, zapis kontem bez
SELECT sprawdzony na osobnym Postgresie, najgorszy ruch na szczytach świec 178%). W3 opisane
uczciwie (S12a bez ✅ do czasu wyniku sprawdzenia po wdrożeniu). Drobiazgi:

| Ustalenie                                                                    | Stan       | Co zrobiono                                                                                                                                                                |
| ---------------------------------------------------------------------------- | ---------- | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| D9: margines „2×” cienki wobec ruchu 178%                                    | poprawione | Depozyt ≥ 2,5× z dopłatą, gdy strata krótkiej nogi przekroczy 100%; „Portfolio Margin, jeśli twoje konto je ma”.                                                           |
| D10: test najgorszego ruchu z `or`                                           | poprawione | `worst_short_max` w wyniku przy progu; test równości bez `or`; test różnicy wyjścia.                                                                                       |
| D11: 0,08% na sztywno, nieprecyzyjne zdanie, brak testu zapisu kontem ingest | poprawione | `test_exit_gap` w API i na stronie; „z ostatnich 30 minut; w tym oknie sprzedajesz spot”; test zapisu kontem ingest zapytaniem produkcyjnym (konflikt: 0, bez nadpisania). |
