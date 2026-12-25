# Krytyk strat na prawdziwej historii (25.12.2026)

- **Przebieg:** [brain-critic 51696120725](https://github.com/MiloszPiekarski/crypto_inteligence_app/actions/runs/51696120725),
  obraz `sha-358c120b`, 20 kontraktów OKX, 13 minut. Zasady: ADR-0014, BA-15.
- **Wynik: żadna z 12 prób nie przeszła.** Krytyk nie znalazł zmiany jednej reguły, która poprawia którąś
  strategię na nowych danych. Próg jest bardzo ostry (p ≤ 0,001 i poprawa w każdym roku), więc brak poprawki nie dowodzi, że jej
  nie ma. Zgadza się to jednak z badaniami rodzin, które też nie znalazły przewagi.

| Strategia           | Próby | Najlepsza zmiana na nowych danych | p (próg 0,001) | Przyjęte |
| ------------------- | ----- | --------------------------------- | -------------- | -------- |
| wybicie, 1 h        | 2 z 5 | −0,001 R → +0,056 R               | 0,022          | brak     |
| powrót do średniej  | 5 z 5 | −0,148 R → −0,110 R               | 0,021          | brak     |
| ściśnięcie          | 5 z 5 | −0,062 R → −0,067 R               | 0,57           | brak     |
| opłaty finansowania | 0 z 5 | brak przyczyny                    | —              | brak     |

## Co z tego wynika

- **Powrót do średniej** traci najwięcej, gdy rynek stoi (niska zmienność), najpewniej dlatego, że ruch
  jest wtedy za mały, żeby pokryć koszty. Nawet bez tych transakcji strategia dalej traci.
- **Wybicie** wygląda lepiej bez wejść w części tygodnia (cecha `dow_cos`; próg
  odpowiada najpewniej niedzieli i poniedziałkowi, a sobota zostaje tylko przez zaokrąglenie), ale taki wynik zdarza się przypadkiem mniej więcej 2 razy na 100, a przy tylu próbach to za często.
  Tej reguły nie wolno włączyć ani sprawdzać drugi raz na tych samych danych.
- **Dwie strategie nie mają już prób na tej historii.** Nowe próby wymagałyby decyzji w ADR.

## Błąd krytyka, który wyszedł w tym przebiegu

Powtórki zużyły większość prób: z 12 prób naprawdę różnych pomysłów było około czterech.
Pięć prób w każdej z dwóch strategii poszło na ten sam pomysł pod pięcioma nazwami: `rv_1440`, `park_1440`,
`atr_rel_1440`, `atr_rel_240` i `rv_240` to różne miary niskiej zmienności. Test na sztucznych danych tego nie
pokazał. Poprawka: krytyk pomija regułę, która odrzuca w większości te same transakcje co już
sprawdzona (`same_trades`: wspólne jest więcej niż ⅔ mniejszej z obu grup, więc węższa albo szersza wersja
reguły to też powtórka). Obie próby wybicia (`dow_cos` i `dow_sin`) dotyczyły dnia tygodnia, ale odrzucały
inne dni, więc takiej pary krytyk nadal nie połączy. Na sztucznych cenach miary zmienności mają wspólną
część blisko dawnego progu, dlatego **przed następnym przebiegiem** trzeba policzyć pokrycie na
prawdziwych cechach, bez patrzenia na wyniki. Zużytych prób to nie przywraca.

## Pełny wynik

### m3-breakout-1h-limit: 11653 transakcji

- przyczyna: 766 z 1542 najgorszych strat w 2558 z 7710 transakcji; średnio -0.06 R wobec +0.08 R w pozostałych; nie wchodź, gdy dow_cos jest powyżej 0.62349
- próba 1 z 5 na nowych danych: -0.001 R → +0.056 R, transakcji 3904 → 2550, p = 0.022 przy progu 0.001: odrzucona
- przyczyna: 695 z 1542 najgorszych strat w 2695 z 7710 transakcji; średnio -0.04 R wobec +0.07 R w pozostałych; nie wchodź, gdy dow_sin jest powyżej 0.433884
- próba 2 z 5 na nowych danych: -0.001 R → +0.018 R, transakcji 3904 → 2655, p = 0.25 przy progu 0.001: odrzucona
- brak przyczyny: straty rozkładają się jak przypadek
- przyjęte reguły: brak

### m3-mean_reversion-1h-limit: 26172 transakcji

- przyczyna: 2771 z 3573 najgorszych strat w 5359 z 17864 transakcji; średnio -0.23 R wobec -0.14 R w pozostałych; nie wchodź, gdy rv_1440 jest poniżej 0.0324876
- próba 1 z 5 na nowych danych: -0.148 R → -0.116 R, transakcji 8276 → 5275, p = 0.079 przy progu 0.001: odrzucona
- przyczyna: 2758 z 3573 najgorszych strat w 5359 z 17864 transakcji; średnio -0.23 R wobec -0.14 R w pozostałych; nie wchodź, gdy park_1440 jest poniżej 0.000714647
- próba 2 z 5 na nowych danych: -0.148 R → -0.114 R, transakcji 8276 → 5550, p = 0.05 przy progu 0.001: odrzucona
- przyczyna: 2698 z 3573 najgorszych strat w 5359 z 17864 transakcji; średnio -0.22 R wobec -0.15 R w pozostałych; nie wchodź, gdy atr_rel_1440 jest poniżej 0.000888233
- próba 3 z 5 na nowych danych: -0.148 R → -0.123 R, transakcji 8276 → 5893, p = 0.057 przy progu 0.001: odrzucona
- przyczyna: 2665 z 3573 najgorszych strat w 5359 z 17864 transakcji; średnio -0.20 R wobec -0.16 R w pozostałych; nie wchodź, gdy atr_rel_240 jest poniżej 0.00120238
- próba 4 z 5 na nowych danych: -0.148 R → -0.110 R, transakcji 8276 → 5641, p = 0.021 przy progu 0.001: odrzucona
- przyczyna: 2604 z 3573 najgorszych strat w 5359 z 17864 transakcji; średnio -0.21 R wobec -0.15 R w pozostałych; nie wchodź, gdy rv_240 jest poniżej 0.016876
- próba 5 z 5 na nowych danych: -0.148 R → -0.111 R, transakcji 8276 → 5043, p = 0.084 przy progu 0.001: odrzucona
- wykorzystane 5 z 5 prób
- przyjęte reguły: brak

### m3-squeeze-1h-limit: 5999 transakcji

- przyczyna: 611 z 800 najgorszych strat w 1200 z 4000 transakcji; średnio -0.01 R wobec +0.02 R w pozostałych; nie wchodź, gdy rv_1440 jest poniżej 0.0263878
- próba 1 z 5 na nowych danych: -0.062 R → -0.073 R, transakcji 1991 → 1297, p = 0.61 przy progu 0.001: odrzucona
- przyczyna: 607 z 800 najgorszych strat w 1200 z 4000 transakcji; średnio -0.02 R wobec +0.02 R w pozostałych; nie wchodź, gdy park_1440 jest poniżej 0.00055833
- próba 2 z 5 na nowych danych: -0.062 R → -0.079 R, transakcji 1991 → 1356, p = 0.68 przy progu 0.001: odrzucona
- przyczyna: 604 z 800 najgorszych strat w 1200 z 4000 transakcji; średnio -0.02 R wobec +0.02 R w pozostałych; nie wchodź, gdy atr_rel_1440 jest poniżej 0.000734082
- próba 3 z 5 na nowych danych: -0.062 R → -0.075 R, transakcji 1991 → 1409, p = 0.66 przy progu 0.001: odrzucona
- przyczyna: 591 z 800 najgorszych strat w 1200 z 4000 transakcji; średnio -0.04 R wobec +0.03 R w pozostałych; nie wchodź, gdy atr_rel_240 jest poniżej 0.000853289
- próba 4 z 5 na nowych danych: -0.062 R → -0.067 R, transakcji 1991 → 1375, p = 0.57 przy progu 0.001: odrzucona
- przyczyna: 588 z 800 najgorszych strat w 1200 z 4000 transakcji; średnio -0.01 R wobec +0.02 R w pozostałych; nie wchodź, gdy rv_240 jest poniżej 0.0121017
- próba 5 z 5 na nowych danych: -0.062 R → -0.072 R, transakcji 1991 → 1235, p = 0.61 przy progu 0.001: odrzucona
- wykorzystane 5 z 5 prób
- przyjęte reguły: brak

### m3-carry-1h-limit: 1827 transakcji

- brak przyczyny: straty rozkładają się jak przypadek
- przyjęte reguły: brak
