# Raport kroku S12a (decyzja S28): kup spot, sprzedaj kontrakt kwartalny, trzymaj do wygaśnięcia

**Stan: wyniki z 15.12.2026, sesja lokalna asystenta, po niezależnej recenzji
(`docs/recenzje/sygnaly-e19-recenzja-s12a.md`).** Transakcja z zyskiem znanym przy wejściu:
kupujesz 1 BTC (ETH) na spot i sprzedajesz 1 BTC (ETH) kontraktu z datą wygaśnięcia. Ruch ceny
się znosi, a w dniu wygaśnięcia kontrakt rozlicza się po średniej indeksu (kilka giełd), więc
zysk to premia kontraktu przy wejściu minus koszty.

## Dane i metoda

- Archiwum Binance (data.binance.vision, bez klucza): świece 1 h kontraktów kwartalnych USDT-M
  `BTCUSDT_YYMMDD` i `ETHUSDT_YYMMDD` od 2021 r. i spot, minutowe świece spot w dniu wygaśnięcia
  (`ml/sygnaly/dane_kwartalne.py`).
- **Rozliczenie** o 08:00 UTC po średniej indeksu z okna: **60 min (07:00–08:00) do kontraktów
  z IX 2024, 30 min (07:30–08:00) od XII 2024** (zmiana Binance z XI 2024; sprawdzone na
  `indexPriceKlines`: właściwe okno różni się od oficjalnej ceny rozliczenia najwyżej o 0,07%,
  drugie o 0,1–0,66%). Cena rozliczenia oficjalna z `/futures/data/delivery-price` (API zwraca
  tylko ostatnie 18 rozliczeń na parę: 36 kontraktów), dla 10 starszych zastępcza: średnia
  indeksu z okna (46 kontraktów razem). Pierwsza wersja raportu brała stałe 30 min, ostatnią
  transakcję zamiast ceny rozliczenia i błędną godzinę `deliveryTime`; poprawione.
- **Wyjście:** kontrakt rozliczony przez giełdę, spot sprzedany w równych częściach w oknie
  rozliczenia (średnia minutowych zamknięć spot Binance; od ceny rozliczenia różniła się średnio
  o 0,01%, najwięcej o 0,08%).
- **Koszty 0,27%:** spot 0,1% × 2, kontrakt 0,02% zleceniem z limitem i 0,05% opłaty za
  rozliczenie (pobierana jak taker; recenzja B2; stawki podstawowe Binance, do potwierdzenia
  w tabeli opłat konta).
- **Wejście** codziennie o 00:00 UTC w kontrakt z 14–120 dniami do wygaśnięcia; produkcja liczy
  dni od zamknięcia świecy o każdej godzinie (różnica 1/24 dnia, bez znaczenia). Wynik
  zrealizowany = (S_wyjście − S_wejście + F_wejście − R) / S_wejście − koszty; premia w skali
  roku = (premia − koszty) · 365 / dni (`ml/sygnaly/kwartalne_eksperyment.py`).

## Wyniki (BTC i ETH, 4283 wejść z 46 kontraktów, wejścia 2021-02-04 – 2026-09-11)

| Premia po kosztach w skali roku | Wejścia | Dni z takim wejściem | Wynik > 0 | Średni wynik do wygaśnięcia | Najgorszy |
| ------------------------------- | ------- | -------------------- | --------- | --------------------------- | --------- |
| ≥ 0%                            | 3570    | 90,4%                | 99,3%     | 1,37%                       | -0,02%    |
| ≥ 3%                            | 2474    | 65,1%                | 100,0%    | 1,85%                       | 0,13%     |
| ≥ 5%                            | 1764    | 45,6%                | 100,0%    | 2,30%                       | 0,20%     |
| ≥ 8%                            | 1076    | 27,4%                | 100,0%    | 2,99%                       | 0,43%     |
| ≥ 10%                           | 826     | 20,8%                | 100,0%    | 3,43%                       | 0,43%     |

Różnica wyniku zrealizowanego od wyliczonego przy wejściu: 1. percentyl -0,03 pkt
proc., 99. percentyl 0,11. Przy progu 5% wejścia pochodzą z 34
kontraktów; wejścia w jednym kontrakcie są od siebie zależne, więc niezależnych przypadków jest
kilkadziesiąt, nie ponad tysiąc. **Próg 5% ustalono na tych samych danych**, na których go
mierzymy (przebiegu poza próbą nie ma; przy progu 3% także 100%).

| Rok  | Wejścia | Mediana premii po kosztach (rocznie) | Dni ≥ 5% | Dni ≥ 10% |
| ---- | ------- | ------------------------------------ | -------- | --------- |
| 2021 | 601     | 12,0%                                | 74,9%    | 55,2%     |
| 2022 | 660     | -0,3%                                | 7,1%     | 0,0%      |
| 2023 | 752     | 3,5%                                 | 27,3%    | 3,7%      |
| 2024 | 852     | 10,0%                                | 91,2%    | 50,2%     |
| 2025 | 850     | 3,8%                                 | 33,5%    | 4,5%      |
| 2026 | 568     | 0,5%                                 | 0,0%     | 0,0%      |

**Depozyt (recenzja B3):** krótka noga w trakcie traciła przy sygnałach z progiem 5% nawet
176% wartości wejścia (99. percentyl 115%; dolne
oszacowanie z zamknięć godzinowych, likwidacja liczy się od ceny znacznikowej i szczytów).
Depozyt 1× nie chroni przed likwidacją. Plan wymaga konta, w którym spot zabezpiecza kontrakt
(Portfolio Margin, jeśli konto je ma), albo depozytu co najmniej 2,5× wartości kontraktu
z dopłatą, gdy strata krótkiej nogi przekroczy 100% wartości wejścia. Zysk w skali roku jest liczony od wartości jednej nogi, nie od całego kapitału.

## Wnioski

- **Próg 5% rocznie po kosztach: zysk w 100% wejść** (średnio 2,30%, najgorszy
  +0,20%); przy dowolnej dodatniej premii 99,3%.
- **Sygnał zależy od rynku:** w 2024 r. premia ≥ 5% w większości dni, w 2026 r. w żadnym
  (15.12.2026 BTC marzec 2027: ok. 1,4% rocznie po kosztach), więc zwykle strona pokaże
  „brak sygnału” z aktualną premią.
- **Decyzja (S28):** typ „kontrakt kwartalny” z progiem 5%, 14–120 dni, Binance, BTC i ETH.

## Wdrożenie (S12a)

- **Dane na żywo:** migracja 0013 (`futures_basis`), ingest co godzinę po derywatach
  (`marketdata/_impl/quarterly.py`): kontrakty `CURRENT_QUARTER` i `NEXT_QUARTER` z
  `exchangeInfo` (`deliveryDate` = 08:00 UTC, sprawdzone na żywo), ostatnia zamknięta świeca
  kontraktu i spot; zapis bez nadpisywania (ingest: tylko INSERT kolumn); błąd jednego kontraktu
  nie zatrzymuje pozostałych, błąd Binance nie zatrzymuje świec ani derywatów.
- **Plan:** `signals/_impl/quarterly.py`, pole `quarterly` w `GET /v1/signals`
  i `GET /v1/assets/{id}/signal` (z progiem, zakresem dni, kosztami, wynikiem testu
  i najgorszym ruchem krótkiej nogi), panel w `/sygnaly` i plan na stronie BTC/ETH (kroki,
  depozyt, godzina cen); poniżej progu „brak sygnału” z premią i powodem.
- **Do sprawdzenia po wdrożeniu (recenzja W3):** dostęp serwera staging do publicznego API
  Binance (Binance nie był dotąd w ingeście): `GET https://api.goatcash.app/v1/signals` musi
  zwrócić niepustą listę `quarterly` w ciągu 2 h od wdrożenia; inaczej strona pokazuje „brak
  świeżych cen”, a log ingest błąd Binance.
- **Poza zakresem S12a:** dziennik sygnałów kwartalnych i powiadomienia.
