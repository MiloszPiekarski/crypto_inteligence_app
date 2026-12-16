# Krok S15 (decyzja S33): kierunek „kup / sprzedaj” z nowych źródeł i modeli AI

Data: 16.12.2026. Prośby właściciela: „„kup / sprzedaj, bo cena pójdzie w górę” – mamy to
zrobić i ma być wysoka pewność”, „mamy zrobić odpowiednie modele AI … wykorzystać topowe
rozwiązania”, „masz zrobić research … a następnie wszystko zaimplementować”. Warunek bez
zmian (ADR-0011, S7): sygnał tylko przy skalibrowanej pewności ≥ 60% i dodatnim wyniku po
kosztach, inaczej „Brak sygnału”.

**Wynik: brak sygnału kierunku, który uczciwie spełnia warunek.** Najbliższy kandydat
(short na 24 h, 20 par, wszystkie dane) przechodzi regułę liczoną po parach, ale nie po
dniach: 313 sygnałów to 53 różne dni, a dni z zyskiem 30 z 53. Trafia do trybu cienia
(zapis na żywo bez pokazywania), nie na stronę.

## Badanie (literatura 2024–2026)

Pełny raport: [`badanie-kierunek-ai.md`](badanie-kierunek-ai.md); notatki ze źródłami:
[`raport-sygnaly-s15/badanie/`](raport-sygnaly-s15/badanie/). Najważniejsze dla nas:

- rzetelne testy poza próbą dają dla kierunku BTC na 1–7 dni ok. 50–57%; wyniki powyżej 60%
  w publikacjach to zwykle przeciek (np. to samo zadanie: 72,4% z losowym podziałem i cechami
  z tego samego dnia, 50,5% uczciwie);
- modele bazowe szeregów czasowych (Chronos, TimesFM, Moirai, TiRex, Kronos) w niezależnych
  ocenach nie biją prognozy „bez zmiany”; agenci LLM w niezależnej weryfikacji przegrywają
  z „kup i trzymaj”, a ich wyniki sprzed daty odcięcia wiedzy są skażone pamięcią cen;
- najmocniejsze w uczciwych testach są drzewa (LightGBM, XGBoost, CatBoost);
- najlepiej udokumentowany sygnał to ranking przekrojowy (trend i momentum, kup najsilniejsze
  i sprzedaj najsłabsze), nie kierunek pojedynczej monety;
- żeby udowodnić trafność 60% przy dziesiątkach testowanych wariantów, potrzeba setek
  niezależnych transakcji; uczciwe dźwignie to preregistracja jednej hipotezy i dziennik na żywo.

## Dane (wszystkie darmowe, bez klucza)

| Źródło                             | Zakres            | Uwagi                                                                                                                                                |
| ---------------------------------- | ----------------- | ---------------------------------------------------------------------------------------------------------------------------------------------------- |
| Świece 1 h Binance (20 par)        | 2019 → 12.2026    | `data-api.binance.vision`; młodsze pary od notowania                                                                                                 |
| Coinbase 1 h BTC-USD, ETH-USD      | 2019 → 12.2026    | premia Coinbase wobec Binance                                                                                                                        |
| Coin Metrics Community (BTC, ETH)  | 2017 → 12.2026    | przepływy na i z giełd, podaż na giełdach, MVRV, adresy, opłaty, hashrate; dzień D znany ok. 03:00 UTC D+1, wartości historyczne mogą być poprawiane |
| DefiLlama, podaż stablecoinów      | 2017 → 12.2026    | zmiana 1, 7 i 30 dni                                                                                                                                 |
| Strach i chciwość (alternative.me) | 02.2018 → 12.2026 | wartość z 00:00 UTC                                                                                                                                  |

## Protokół (ustalony przed testem)

Decyzja raz dziennie o 06:00 UTC (on-chain z dnia D−1), wejście po otwarciu świecy 06:00,
koszty 2 × 0,15%. Dwie etykiety: `bariery` (cel przed stopem, jak silnik S5) i `kierunek`
(kup albo sprzedaj teraz, zamknij po H; trafienie = zysk po kosztach). Horyzonty 24, 72
i 168 h, long i short, trzy zestawy cech (cena; cena i przepływy; wszystko). LightGBM
walk-forward z ponownym treningiem co miesiąc i purgingiem, kalibracja izotoniczna na
ostatnich 20% treningu. Trening od 07.2019, wybór progu pewności 2023–2024, test od
01.2025. Zaliczenie: ≥ 60% trafień, zysk łącznie i w każdym roku, ≥ 30 sygnałów, dolna
granica Wilsona ≥ 50% z poprawką Bonferroniego na liczbę wariantów; po pierwszym przebiegu
dodane (ostrzejsze, jawnie): tylko sygnały bez nakładania, ≥ 6 miesięcy z sygnałami i zysk
w ≥ 60% z nich, a po przebiegu na 20 parach to samo liczone po dniach decyzji.

## Wyniki

| Przebieg                                              | Wariantów | Przechodzi         | Najbliżej                                                                                      |
| ----------------------------------------------------- | --------- | ------------------ | ---------------------------------------------------------------------------------------------- |
| LightGBM, BTC i ETH, etykieta `bariery`               | 18        | 0                  | bez sygnału: częstość bazowa 24–34%, model nie daje pewności ≥ 55% przy dodatnim wyniku        |
| LightGBM, BTC i ETH, `kierunek`                       | 18        | 0 (po zaostrzeniu) | short 7 dni: 44 sygnały, 81,8%, ale 20 bez nakładania w 7 epizodach, 42 z 44 w bessie 2026     |
| To samo z cechami rynkowymi z BTC                     | 18        | 0                  | short 7 dni: 32 bez nakładania, 71,9%; próg i liczba sygnałów zmieniają się między przebiegami |
| LightGBM, 20 par, `kierunek`, rodzina 100             | 18        | 0 (po dniach)      | short 24 h: 313 sygnałów, 65,2%, +1,16%; 53 dni, 30 z zyskiem, Wilson po dniach 35%            |
| Chronos-2 bez dotrenowania, 7 par, test od 21.10.2025 | 6         | 0                  | long 24 h: 157 sygnałów, 35,7%, −0,80%; w okresie wyboru 49–68% (przeuczenie na hossie)        |

Pliki: `raport-sygnaly-s15/lightgbm-btc-eth.json`, `lightgbm-btc-eth-rynek.json`,
`lightgbm-20-par.json`, `chronos2-zero-shot.json`, analiza kandydata `short-24h-analiza.txt`.

Kandydat short 24 h szczegółowo: częstość bazowa shortu w teście 47,8% (w okresie wyboru
45,1%); trafność rośnie z progiem (0,50: 53,9%, 0,55: 65,2%, 0,60: 67,2%), ale w okresie
wyboru przy tym samym progu tylko 51,0% (104 sygnały w 15 dniach); grudzień 2026: 17
sygnałów z jednego dnia, wszystkie trafione. To może być przewaga albo bessa 2026 r.;
rozstrzygnie dopiero dziennik na żywo.

TabPFN (model bazowy do danych tabelarycznych): wagi od wersji 2.5 wymagają konta Prior Labs,
akceptacji licencji i klucza, a licencja 2.5 nie dopuszcza użycia w publicznej usłudze;
nieuruchomiony (zakładanie kont i akceptacja regulaminów to decyzja właściciela). Chronos-3
jest w pakiecie `chronos-forecasting` 3.0, ale niesprawdzony (niezależnych ocen brak).

## Wnioski i dalsze kroki (decyzja S33)

1. Na stronie bez zmian: „Brak sygnału” dla kierunku. Prawdziwą wysoką pewność dają produkty
   niezależne od kierunku (carry kwartalne S12a, carry fundingu S9/S11, pasma S10a/S13,
   prognoza fundingu S10b), a od S14 każda z prognoz pasm jest sprawdzana na żywo.
2. Tryb cienia dla kierunku: preregistrowana hipoteza (ranking przekrojowy z literatury
   i kandydat short 24 h z tego kroku), zapis na żywo przed faktem, test sekwencyjny; ocena
   dopiero po ≥ 100 niezależnych dniach.
3. Kalibracja Venn-Abers albo Platt i wybór progu z gwarancją (Learn then Test) zamiast
   izotonicznej i wyboru najlepszego progu.
4. Kolektor wiadomości z własnym znacznikiem czasu i lokalny model sentymentu; uczciwy test
   możliwy dopiero na danych zebranych od teraz.

Skrypty: `ml/sygnaly/kierunek_s15.py` (LightGBM, oba warunki), `ml/sygnaly/chronos_s15.py`
i `ml/sygnaly/chronos_s15_ocena.py` (Chronos-2 w osobnym środowisku z torch).
