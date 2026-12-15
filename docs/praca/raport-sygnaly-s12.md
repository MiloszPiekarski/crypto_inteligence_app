# Raport kroku S12a (decyzja S27): kup spot, sprzedaj kontrakt kwartalny, trzymaj do wygaśnięcia

**Stan: wyniki z 15.12.2026, sesja lokalna asystenta.** Transakcja z zyskiem znanym przy wejściu:
kupujesz 1 BTC (ETH) na spot i sprzedajesz 1 BTC (ETH) kontraktu z datą wygaśnięcia. Ruch ceny
się znosi, a w dniu wygaśnięcia kontrakt rozlicza się po cenie spot, więc zysk to premia
kontraktu przy wejściu minus koszty.

## Dane i metoda

- Archiwum Binance (data.binance.vision, bez klucza): świece 1 h kontraktów kwartalnych USDT-M
  `BTCUSDT_YYMMDD` i `ETHUSDT_YYMMDD` od 2021 r. i spot; oficjalne ceny rozliczenia
  (`/futures/data/delivery-price`); minutowe świece spot w dniu wygaśnięcia
  (`ml/sygnaly/dane_kwartalne.py`).
- **Rozliczenie:** o 08:00 UTC po średniej z ostatnich 30 minut. Sprawdzone na 36 kontraktach:
  średnia minutowych zamknięć spot 07:30–08:00 różni się od ceny rozliczenia średnio o 0,14%
  (najwięcej 0,66%); inne godziny dają 0,4–1,6%. Ostatnie zamknięcie świecy kontraktu to
  ostatnia transakcja, nie cena rozliczenia (różnica do 1,5%), a pole `deliveryTime` w API to
  data dnia, nie godzina; oba błędy wyszły w pierwszym przebiegu i są poprawione.
- **Wejście** codziennie o 00:00 UTC w kontrakt z 14–120 dniami do wygaśnięcia; **wyjście:**
  kontrakt rozliczony przez giełdę, spot sprzedany w równych częściach 07:30–08:00 UTC.
- Wynik zrealizowany = (S_wyjście − S_wejście + F_wejście − R) / S_wejście − koszty; koszty jak
  w carry (zlecenia z limitem, 0,24% za cztery strony). Premia w skali roku = (premia − koszty)
  · 365 / dni do wygaśnięcia (`ml/sygnaly/kwartalne_eksperyment.py`).

## Wyniki (BTC i ETH, 3484 wejść z 36 kontraktów, 2021–2026)

| Premia po kosztach w skali roku | Wejścia | Dni z takim wejściem | Wynik > 0 | Średni wynik do wygaśnięcia | Najgorszy |
| ------------------------------- | ------- | -------------------- | --------- | --------------------------- | --------- |
| ≥ 0%                            | 2889    | 89,1%                | 97,0%     | 1,13%                       | -0,68%    |
| ≥ 3%                            | 2026    | 65,4%                | 99,5%     | 1,50%                       | -0,31%    |
| ≥ 5%                            | 1368    | 43,1%                | 100,0%    | 1,87%                       | 0,02%     |
| ≥ 8%                            | 747     | 22,8%                | 100,0%    | 2,44%                       | 0,27%     |
| ≥ 10%                           | 525     | 16,0%                | 100,0%    | 2,88%                       | 0,40%     |

Różnica wyniku zrealizowanego od wyliczonego przy wejściu: średnio -0,05 pkt
proc., 1. percentyl -0,79, 99. percentyl 0,54 (rozjazd średniej
spot z ceną rozliczenia). BTC i ETH osobno przy progu 5%: po 100% z zyskiem (728 i 640 wejść,
najgorsze +0,02% i +0,06%); wejścia z progiem 5% pochodzą z 26 z 36 kontraktów (wejścia w tym
samym kontrakcie są zależne, więc niezależnych przypadków jest kilkadziesiąt, nie ponad tysiąc).

| Rok  | Wejścia | Mediana premii po kosztach (rocznie) | Dni ≥ 5% | Dni ≥ 10% |
| ---- | ------- | ------------------------------------ | -------- | --------- |
| 2021 | 14      | 9,8%                                 | 100,0%   | 42,9%     |
| 2022 | 660     | -0,1%                                | 7,9%     | 0,0%      |
| 2023 | 752     | 3,7%                                 | 28,9%    | 4,3%      |
| 2024 | 852     | 10,2%                                | 92,4%    | 52,0%     |
| 2025 | 850     | 4,0%                                 | 35,1%    | 5,2%      |
| 2026 | 356     | 0,4%                                 | 0,0%     | 0,0%      |

**Depozyt:** krótka noga kontraktu w szczycie traciła do 121% wartości
wejścia (99. percentyl 93%), równoważone zyskiem spotu. Transakcja
wymaga konta, w którym spot zabezpiecza kontrakt (konto zunifikowane / portfelowe), albo
depozytu na kontrakcie bez dźwigni; inaczej grozi likwidacja krótkiej nogi przy silnym wzroście.

## Wnioski

- **Próg 5% rocznie po kosztach daje zysk w 100% wejść w teście** (najgorszy +0,02%), 3% w
  99,5%; przy dowolnej dodatniej premii 97% (drobną premię zjada rozjazd ceny wyjścia).
- **Sygnał zależy od rynku:** w 2024 r. premia ≥ 5% w 92% dni, w 2025 r. w 35%, w 2026 r.
  w żadnym (15.12.2026 BTC marzec 2027: ok. 1,4% rocznie po kosztach). Przez większość czasu
  strona pokaże „Brak sygnału” z aktualną premią, a plan pojawi się przy rozgrzanym rynku.
- **Decyzja (S28):** typ „kontrakt kwartalny” z progiem 5% rocznie po kosztach i 14–120 dniami
  do wygaśnięcia, tylko Binance (jedyna giełda sprawdzona na historii), BTC i ETH; plan
  wskazuje sprzedaż spotu w równych częściach 07:30–08:00 UTC w dniu wygaśnięcia.

## Wdrożenie (S12a)

- **Dane na żywo:** migracja 0013 (`futures_basis`: giełda, kontrakt, wygaśnięcie, świeca 1 h,
  spot, kontrakt), ingest co godzinę po derywatach (`marketdata/_impl/quarterly.py`):
  `exchangeInfo` (kontrakty `CURRENT_QUARTER` i `NEXT_QUARTER` BTC i ETH, `deliveryDate`),
  ostatnia zamknięta świeca 1 h kontraktu i spot; zapis bez nadpisywania; błąd Binance nie
  zatrzymuje świec ani derywatów. Uprawnienia: ingest INSERT kolumn, api SELECT.
- **Plan:** `signals/_impl/quarterly.py` (`quarterly_views`, konfiguracja `config/kwartalne.json`
  generowana przez `kwartalne_eksperyment.py --config`), pole `quarterly` w `GET /v1/signals`
  i `GET /v1/assets/{id}/signal`; panel „Kontrakty kwartalne” w `/sygnaly` i plan na stronie
  waluty: kroki (kup spot, sprzedaj kontrakt, jedna noga, nic do wygaśnięcia, sprzedaż spotu
  07:30–08:00 UTC), zysk znany przy wejściu i wynik testu; poniżej progu „brak sygnału”
  z aktualną premią i powodem. Bez świeżych cen (starszych niż 2 h) planu nie ma.
- **Poza zakresem S12a:** zapis sygnałów kwartalnych w dzienniku i powiadomienia (wynik jest
  wyznaczony przy wejściu; dziennik do rozważenia razem z S12b).
