# Raport kroku S24 (decyzja S44): reguła carry S12a bez zmian na kontraktach Deribit

**Stan: wyniki z 18.12.2026, sesja lokalna asystenta.** Preregistracja zapisana i wypchnięta
przed pobraniem cen (`docs/praca/preregistracja-s24.md`, commit `d051cf1`). Kod:
`ml/sygnaly/dane_deribit_terminowe.py` (dane), `ml/sygnaly/s24_deribit.py` (test), testy
poprawności `services/platform/tests/signals/test_signals_s24_research.py`. Pełny wynik:
`docs/praca/raport-sygnaly-s24/wynik.json`.

**Werdykt: D1 przechodzi.** Reguła z S12a (premia po kosztach ≥ 5% rocznie, 14–120 dni do
wygaśnięcia, wejście o 00:00 UTC), przeniesiona bez zmiany progu na inną giełdę i inne
kontrakty, dała **zysk w 100% z 3172 wejść w 96 kontraktach** (najgorsze +0,13%, średnio
+1,89% do wygaśnięcia). To pierwszy test tej reguły poza danymi, na których ustalono próg.
**Nie zmienia to dzisiejszej odpowiedzi:** w 2026 r. premia była ≥ 5% rocznie w 1 z 508 dni
(Binance: w żadnym), więc strona dalej pokazuje „brak sygnału” z aktualną premią.

> **Uzupełnienie po audycie 19.12.2026** (`docs/recenzje/sygnaly-e19-audyt-3.md`, B3; decyzja
> S46): 3172 wejścia nie są niezależne. Wejścia w jednym kontrakcie rozliczają się razem,
> a kontrakty BTC i ETH tego samego dnia: **niezależnych dat rozliczenia jest 54** (policzone
> na tych samych danych: 96 kontraktów, 54 daty wygaśnięcia). „100%” to kontrola wykonania
> arbitrażu (zysk wynika z ceny przy wejściu), nie miara przewidywania. Zwrot w skali roku jest
> liczony od jednej nogi; na Deribit to cały kapitał (depozytem jest kupiona waluta), na Binance
> kapitał to ok. 3,5× nogi (spot plus depozyt 2,5×). Test nie obejmuje ryzyka giełdy, podatku ani
> dostępności dla klienta z danego kraju; aplikacja mówi to przy planie (`kwartalneRyzyko`).

## Dane

- 1032 wygasłe kontrakty BTC i ETH z datą wygaśnięcia na Deribit (wygaśnięcie 15.01.2021 –
  18.12.2026: 426 dziennych, 468 tygodniowych, 138 miesięcznych i kwartalnych), świece 1 h
  z wolumenem (`history.deribit.com`, bez klucza).
- Oficjalne ceny rozliczenia indeksu `btc_usd` i `eth_usd` z dnia wygaśnięcia
  (`public/get_delivery_prices`).
- Spot Binance (świece 1 h; minutowe z 07:30–08:00 UTC w dniu wygaśnięcia), funkcje S12a.
- Wejścia: 9447 (184 kontrakty) od 27.11.2020 do 27.11.2026. Bez wejść z 1–4.12.2026 (brak
  miesięcznego archiwum spot za grudzień) i bez kontraktów z 18.12.2026 (brak minut spot
  z dzisiaj); żaden z nich nie miałby sygnału (od 25.10.2026 najwyższa premia po kosztach
  to 2,3% rocznie).

## Wyniki

### D1: wejścia z sygnałem (premia ≥ 5% rocznie po kosztach 0,24%)

| Aktywo | Wejścia | Kontrakty | Dni  | Wynik > 0 | Średnio | Najgorsze | Przy kosztach 0,30%: > 0 / najgorsze |
| ------ | ------- | --------- | ---- | --------- | ------- | --------- | ------------------------------------ |
| BTC    | 1747    | 52        | 1028 | 100%      | +1,82%  | +0,13%    | 100% / +0,07%                        |
| ETH    | 1425    | 44        | 857  | 100%      | +1,99%  | +0,14%    | 100% / +0,08%                        |
| Razem  | 3172    | 96        | 1053 | 100%      | +1,89%  | +0,13%    | 100% / +0,07%                        |

| Rok  | Wejścia | Kontrakty | Wynik > 0 | Średnio | Najgorsze |
| ---- | ------- | --------- | --------- | ------- | --------- |
| 2020 | 70      | 2         | 100%      | +3,28%  | +1,77%    |
| 2021 | 973     | 24        | 100%      | +2,39%  | +0,14%    |
| 2022 | 38      | 10        | 100%      | +1,01%  | +0,37%    |
| 2023 | 311     | 20        | 100%      | +1,34%  | +0,13%    |
| 2024 | 1281    | 30        | 100%      | +1,87%  | +0,22%    |
| 2025 | 495     | 23        | 100%      | +1,21%  | +0,16%    |
| 2026 | 4       | 3         | 100%      | +0,80%  | +0,30%    |

Warunek zaliczenia z preregistracji (≥ 30 kontraktów, ≥ 99% wejść z zyskiem, najgorsze
≥ −0,10%, średnia > 0 w każdym roku z ≥ 5 wejściami, to samo przy kosztach 0,30%): **spełniony**
dla BTC, ETH i razem. Sygnały dały tylko kontrakty miesięczne i kwartalne (3171 wejść)
i jeden tygodniowy; tygodniowe prawie nigdy nie mają 14 dni do wygaśnięcia z obrotem.

### D2: ile dni z sygnałem dokłada Deribit (wejścia 4.02.2021 – 11.09.2026, BTC i ETH)

| Rok   | Dni  | Deribit | Binance | Co najmniej jedna |
| ----- | ---- | ------- | ------- | ----------------- |
| 2021  | 662  | 82,5%   | 68,0%   | 86,9%             |
| 2022  | 730  | 4,1%    | 6,4%    | 7,4%              |
| 2023  | 730  | 23,8%   | 25,3%   | 28,2%             |
| 2024  | 732  | 93,6%   | 94,1%   | 96,2%             |
| 2025  | 730  | 42,3%   | 39,0%   | 46,7%             |
| 2026  | 508  | 0,2%    | 0,0%    | 0,2%              |
| Razem | 4092 | 42,6%   | 40,5%   | 46,0%             |

Dni z sygnałem tylko na Deribit: 225, tylko na Binance: 136. Najwyższa premia dnia jest na
obu giełdach prawie taka sama (różnica Deribit − Binance: mediana −0,14 pkt proc. rocznie,
10. i 90. percentyl −2,7 i +2,3), bo arbitraż łączy rynki. Deribit dokłada głównie dni
w hossie (2021) i dłuższe terminy, a **nie rozwiązuje okresów bez premii** (2022, 2026).

### D3: wyjście i depozyt

- Sprzedaż spotu Binance w 07:30–08:00 UTC wobec oficjalnego rozliczenia Deribit (P / R − 1,
  184 kontrakty): średnio +0,03%, 1. percentyl −0,09%, 99. percentyl +0,16%, najwięcej
  0,18%. Okno pasuje do sposobu rozliczenia Deribit.
- **Depozyt:** liczona w USD strata krótkiej nogi w trakcie sięgała 307% wartości wejścia
  (ETH-26MAR21, wejście 28.11.2020), ale na Deribit kontrakt jest rozliczany w BTC/ETH: jeśli kupione BTC leżą na
  Deribit jako depozyt, stan konta to N / F_t BTC, zawsze dodatni i zawsze równy wartości
  pozycji. Strata kontraktu jest pokryta wzrostem wartości depozytu, więc konto nie wymaga
  dopłat (na Binance USDT-M plan wymaga depozytu ≥ 2,5× z dopłatą). To wynika ze wzoru,
  nie z danych; test `test_mechanika_odwrotna_symulacja_przeplywow` sprawdza przepływy.

## Kontrole

- Testy poprawności (9): wynik kontraktu odwrotnego liczony ręcznie, niezależna symulacja
  przepływów (B = N / F BTC i krótki kontrakt N USD dają N / R BTC), wejście tylko na świecy
  00:00 i tylko z obrotem, okno 14–120 dni, brak wejść bez rozliczenia, warunek D1 (także
  trafność ≥ 99% przy najgorszym wejściu poniżej progu), liczenie dni D2.
- Mutacje: 14 z 15 wykrytych. Przeżywa usunięcie warunku „najgorsze ≥ −0,10%”, bo jest
  równoważny sprawdzanemu warunkowi przy kosztach 0,30% (te same wejścia przesunięte o stałe
  0,06 pkt proc.); mutacja równoważna.
- Pierwsza wersja testu symulacji miała odwrócony znak zysku krótkiej pozycji; test padł,
  błąd był w teście, nie w kodzie ani w preregistracji.

## Ograniczenia (uczciwie)

- **Zysk jest prawie mechaniczny:** premia zamknięta przy wejściu realizuje się, jeśli
  pozycja dotrwa do wygaśnięcia, a rozliczenie i sprzedaż spotu się zgadzają. Test sprawdza
  te dwa założenia na prawdziwych danych, ale nie „przewidywanie” ceny.
- Cena wejścia to zamknięcie świecy 1 h (ostatnia transakcja), nie cena ofert. Spread
  kontraktów miesięcznych Deribit to zwykle setne części procenta; koszty informacyjne 0,30%
  zostawiają na to 0,06 pkt proc., a najgorsze wejście miało wtedy +0,07%.
- Opłaty z 18.12.2026 (stawka podstawowa z API `public/get_instruments`; opłata za
  rozliczenie 0,025% dla kontraktów BTC/ETH, tygodniowe 0%, według
  [strony opłat Deribit](https://support.deribit.com/hc/en-us/articles/25944746248989-Fees),
  sprawdzone 19.12.2026); dawne stawki Deribit były inne (np. 0,05% przy zleceniu rynkowym),
  stąd wariant 0,30%.
- Rozliczenie w dniu wygaśnięcia: średnia indeksu Deribit z 07:30–08:00 UTC (próbka co 4 s;
  [strona rozliczenia Deribit](https://support.deribit.com/hc/en-us/articles/29734325712413-Settlement),
  sprawdzone 19.12.2026), więc okno sprzedaży spotu odpowiada sposobowi rozliczenia.
- Spot z Binance: zakup na Binance i przeniesienie BTC na Deribit kosztuje opłatę za wypłatę;
  spot na Deribit (BTC_USDC, 0,02% / 0,05%) ma mniejszą płynność. Nie sprawdzaliśmy
  kontraktów powyżej 120 dni (to byłaby nowa reguła).

## Wyjście w aplikacji (S25, po niezależnej recenzji)

Recenzja S25 (`docs/recenzje/sygnaly-e19-recenzja-s25.md`) wykazała, że wyjście z S24 (sprzedaż
całej waluty w oknie 07:30–08:00) na Deribit jest niewykonalne w domyślnym koncie: kupiona waluta
jest depozytem kontraktu do 08:00 (depozyt początkowy kontraktów BTC i ETH: 4% wartości pozycji),
a opłaty w BTC dają ujemną resztę. Zmierzone na tych samych danych (kontrakty miesięczne
i kwartalne, `wynik.json`):

| Wyjście                                        | Wejścia | Wynik > 0 | Średnio | Najgorsze | Przy kosztach 0,30% najgorsze | D1         |
| ---------------------------------------------- | ------- | --------- | ------- | --------- | ----------------------------- | ---------- |
| całość w oknie 07:30–08:00 (S24)               | 3171    | 100%      | +1,89%  | +0,13%    | +0,07%                        | przechodzi |
| całość po rozliczeniu, 08:05–08:35             | 3171    | 96,75%    | +1,98%  | −2,69%    | −2,75%                        | nie        |
| **95% w oknie, 5% po rozliczeniu (aplikacja)** | 3171    | 100%      | +1,90%  | +0,08%    | +0,02%                        | przechodzi |

Po rozliczeniu pozycja jest 30 minut bez zabezpieczenia (spot wobec ceny rozliczenia do ±3%),
więc całość po rozliczeniu odpada. Wyjście 95/5 trzyma depozyt powyżej 4% i ma 5% narażenia po
rozliczeniu; różnica od ceny rozliczenia najwyżej 0,21%. Sprzedaż na Deribit (nie na Binance)
i cała kolejność nie były wykonane na żywo: plan każe przejść ją najpierw na testnecie.

## Decyzja i dalej (S44)

- D1 przechodzi, więc zgodnie z preregistracją typ „kontrakt z datą wygaśnięcia” rozszerzamy
  o Deribit w **osobnym kroku** (ingest kontraktów miesięcznych i kwartalnych na żywo, plan
  transakcji z mechaniką kontraktu odwrotnego i depozytem w BTC, wynik testu S24 na stronie),
  po niezależnej recenzji (pieniądze). Prawdziwe zlecenia składa wyłącznie właściciel.
- Dzisiejsza odpowiedź się nie zmienia: 18.12.2026 Binance marzec 2027 daje ok. 2,2% rocznie
  po kosztach, a Deribit wrzesień 2027 ok. 3,4% rocznie przed kosztami (i poza oknem
  120 dni), więc sygnału nie ma.
