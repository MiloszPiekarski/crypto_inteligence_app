# Preregistracja S24: reguła carry S12a bez zmian na kontraktach terminowych Deribit

**Zapisane 18.12.2026, przed pobraniem cen kontraktów Deribit i przed jakimkolwiek wynikiem
(decyzja S44; decyzja asystenta, zgoda ogólna właściciela 13.12.2026, „dalej, nie
przerywaj”).** Przed zapisem sprawdzono tylko, że dane istnieją i są bezpłatne: lista
wygasłych kontraktów (`history.deribit.com`, `public/get_instruments?expired=true`), świece
1 h jednego kontraktu (BTC-25JUN21, 4059 świec), oficjalne ceny rozliczenia
(`public/get_delivery_prices`) i opłaty z `public/get_instruments` (18.12.2026: zlecenie
z limitem 0,015%, rynkowe 0,035%). Żadnej premii ani wyniku nie liczono.

## Po co

Jedyny typ „kup / sprzedaj” z wysoką i prawdziwą pewnością to carry kontraktów z datą
wygaśnięcia (S12a, decyzja S28): kup spot, sprzedaj kontrakt, trzymaj do wygaśnięcia; zysk
znany przy wejściu. Działa tylko na Binance (BTC, ETH, dwa kontrakty kwartalne naraz), a próg
5% rocznie ustalono na tych samych danych, na których go mierzono. S24 sprawdza dwie rzeczy:

1. czy ta sama reguła, bez żadnej zmiany progu i okna dni, daje zysk na **innej giełdzie
   i innych kontraktach** (pierwszy test poza danymi, na których ustalono próg);
2. ile **dodatkowych dni z sygnałem** daje Deribit (więcej terminów: tygodniowe, miesięczne,
   kwartalne do 9 miesięcy).

## Dane (bezpłatne, bez klucza)

- Kontrakty: wszystkie wygasłe kontrakty BTC i ETH z datą wygaśnięcia na Deribit (rozliczane
  w BTC/ETH, „odwrotne”), wygaśnięcie od 2021-01-15 do 2026-12-18; świece 1 h
  z `public/get_tradingview_chart_data` (`history.deribit.com`), cena zamknięcia i wolumen.
- Cena rozliczenia R: oficjalna cena dostawy indeksu `btc_usd` / `eth_usd` z dnia wygaśnięcia
  (`public/get_delivery_prices`, godzina 08:00 UTC).
- Spot: Binance `BTCUSDT`, `ETHUSDT` (świece 1 h i minutowe w dniu wygaśnięcia, archiwum
  data.binance.vision), te same funkcje co S12a (`ml/sygnaly/dane_kwartalne.py`).

## Reguła (bez zmian z S12a, poza mechaniką kontraktu odwrotnego i kosztami Deribit)

- Wejście codziennie na świecy 1 h o 00:00 UTC (zamknięcie świecy kontraktu i spotu z tej
  samej godziny, jak w S12a), w każdy kontrakt z **14–120 dniami** do wygaśnięcia.
- **Nowy warunek (ostrożniejszy):** wejście tylko, gdy świeca kontraktu ma wolumen > 0
  (zamknięcie bez obrotu to stara cena, po której nie da się wejść).
- Premia b = F / S − 1; zysk zamknięty przy wejściu = b − koszty; premia w skali roku
  = (b − koszty) · 365 / dni. **Sygnał przy premii w skali roku ≥ 5%** (próg S28, bez zmian).
- Mechanika kontraktu odwrotnego: kupujesz B = N / F BTC na spot i sprzedajesz kontrakt
  o wartości N USD; w dniu wygaśnięcia masz B + N(1/R − 1/F) = N / R BTC i sprzedajesz je
  w oknie rozliczenia po cenie P. **Wynik = (F / S) · (P / R) − 1 − koszty**, gdzie P to
  średnia minutowych zamknięć spot Binance z 07:30–08:00 UTC (sprzedaż w równych częściach).
- Koszty **0,24%**: spot 0,1% × 2 (jak S12a), kontrakt 0,015% zleceniem z limitem, opłata za
  rozliczenie 0,025% (stawki podstawowe z API 18.12.2026; opłata za rozliczenie według strony
  opłat Deribit; kontrakty tygodniowe jej nie mają, liczymy ją mimo to). Informacyjnie także
  0,30% (kontrakt zleceniem rynkowym i zapas na dawne stawki).

## Hipotezy i warunek zaliczenia

- **D1 (główna):** wejścia z sygnałem (premia ≥ 5% rocznie po kosztach 0,24%) dają wynik > 0.
  Wejścia w jeden kontrakt są od siebie zależne, więc warunek liczymy także na kontraktach.
  **Zalicza, gdy jednocześnie:** co najmniej 30 kontraktów z sygnałem; wynik > 0 w ≥ 99%
  wejść z sygnałem; najgorsze wejście ≥ −0,10%; średni wynik > 0 w każdym roku z co najmniej
  5 wejściami; i to samo przy kosztach 0,30% (najgorsze ≥ −0,16%).
- **D2 (opis, bez warunku):** w okresie wspólnym z S12a (wejścia 2021-02-04 – 2026-09-11)
  udział dni z sygnałem na Deribit, na Binance i na co najmniej jednej z giełd; dni z sygnałem
  tylko na Deribit; najwyższa premia w dniu na obu giełdach.
- **D3 (opis):** różnica P / R − 1 (sprzedaż spotu Binance wobec rozliczenia Deribit):
  średnia, 1. i 99. percentyl; strata krótkiej nogi w trakcie liczona w USD na wartości
  wejścia (dla porównania z S12a) oraz stan konta przy zabezpieczeniu w BTC (wzór: N / F_t BTC,
  zawsze dodatni; konto nie wymaga dopłat, jeśli spot leży na Deribit jako depozyt).

Jedna hipoteza z warunkiem (D1), więc bez korekty na liczbę prób. Raport podaje wyniki także
wtedy, gdy D1 nie przejdzie.

## Co z wynikiem

- **D1 przechodzi:** typ „kontrakt z datą wygaśnięcia” w aplikacji rozszerzamy o Deribit
  (ingest kontraktów na żywo, plan transakcji z mechaniką kontraktu odwrotnego) w osobnym
  kroku, po niezależnej recenzji (pieniądze). Prawdziwe zlecenia składa wyłącznie właściciel.
- **D1 nie przechodzi:** carry zostaje tylko na Binance, raport opisuje przyczynę (np.
  rozjazd rozliczenia albo kontrakty bez obrotu).
