# Preregistracja S22: kierunek z indeksu zmienności opcji Deribit (DVOL), decyzja S41

Zapisane 17.12.2026, **przed** pobraniem wartości DVOL i przed kodem. Wcześniej sprawdziłem
wyłącznie, że publiczne API Deribit (`public/get_volatility_index_data`) zwraca dzienne
świece DVOL BTC i ETH od 2021 r. Wypisałem tylko liczbę świec i daty pierwszych, bez wartości.

Dowodem chwili zapisu jest commit z tym plikiem. Poprzedza on commit z kodem
`ml/sygnaly/s22_dvol.py` i commit z raportem. Po zobaczeniu wyników nie zmieniamy
parametrów, okien, kosztów ani kryteriów. Każda zmiana to nowa rodzina z nową datą,
a ta rodzina zostaje w rejestrze prób.

## Skąd ten krok

Prośba właściciela 17.12.2026: „dalej, nie przerywaj”. Decyzja asystenta, zgoda ogólna
właściciela 13.12.2026.

S15, S19 i S21 nie dały przewagi na cenach, przepływach, danych dziennych ani na sprzedaży
opcji. S21 pokazał, że w opcjach jest premia za ryzyko, ale sprzedaż put ma ogon strat.
S22 sprawdza drugą stronę tej samej informacji. Pytanie brzmi, czy cena zmienności w opcjach
mówi coś o kierunku spot w następnym tygodniu.

Dane DVOL są dla nas nowe: nie użyliśmy ich w żadnym wcześniejszym badaniu. Ceny BTC i ETH
z lat 2022–2026 były już używane w S15 i S19. Korekta Holma działa tylko w obrębie tej
rodziny, a rejestr wszystkich prób programu jest w raportach S15, S19 i S21.

**Przyczyna ekonomiczna:**

- **Premia za ryzyko wariancji** (wysoka zmienność implikowana wobec zrealizowanej): na
  rynku akcji przewiduje wyższe zwroty w kolejnych tygodniach i miesiącach (Bollerslev,
  Tauchen, Zhou, 2009, _Review of Financial Studies_). Inwestorzy płacą dużo za ochronę,
  a kto ryzyko przejmuje, dostaje za to wynagrodzenie.
- **Nagły skok zmienności implikowanej** to panika. Hipoteza przeciwna zakłada, że po
  panice cena częściej odbija, bo płynność dają ci, którzy kupują od zmuszonych do sprzedaży.

Dowody dla krypto są niejednoznaczne, dlatego to jest test, a nie przekonanie.

## Dane i chwila decyzji

- **DVOL:** Deribit `public/get_volatility_index_data`, `currency` = BTC albo ETH,
  `resolution` = `1D`, od 2021-01-01 do 2026-12-17. Świeca dnia d ma znacznik d 00:00 UTC.
  Jej zamknięcie (`close`, w punktach procentowych rocznie) to wartość DVOL dnia d.
  Pobranie: `ml/sygnaly/dane_dvol_s22.py`, plik `dvol_<WALUTA>.json` z SHA-256.
- **Świece:** `bn_BTCUSDT.json` i `bn_ETHUSDT.json` z katalogu S15 (Binance spot, 1 h, do
  16.12.2026 11:00 UTC) na siatce godzinowej, jak w S19.
- **Decyzja** codziennie o 00:00 UTC dnia D, tylko z danych dostępnych przed D 00:00:
  - DVOL ze świec dni ≤ D − 1;
  - świece Binance zamknięte do D 00:00, czyli otwarte najpóźniej o D − 1 23:00.
- **Zmienność zrealizowana RV30 na dzień D − 1:** pierwiastek z (8760 × średnia kwadratów
  godzinowych zwrotów logarytmicznych z zamknięć) z 720 świec otwartych od (D − 30) 00:00 do
  (D − 1) 23:00. Potrzeba co najmniej 600 zwrotów; inaczej brak wartości.
  Zwrot godzinowy = ln(c_t / c_{t−1}) dla kolejnych godzin siatki; zwrot z brakiem pomijamy.
- **Premia VRP na dzień D − 1:** DVOL(D − 1) / 100 − RV30(D − 1).
- **Skok strachu SKOK na dzień D − 1:** DVOL(D − 1) / DVOL(D − 8) − 1.
- **Próg:** wartość z dnia D − 1 musi być ściśle większa niż 80. percentyl (`numpy.quantile`,
  interpolacja liniowa) tej samej wielkości z 365 poprzednich dni, D − 366 … D − 2.
  Potrzeba co najmniej 300 wartości z tego okna; inaczej brak decyzji.
- **Wejście** po otwarciu świecy D 01:00 UTC (godzina opóźnienia, jak H2 i H3), **wyjście**
  po zamknięciu świecy otwartej o D + 7 dni 00:00 UTC. To ten sam przepis co w S19:
  decyzja w świecy i, wejście `o[i + 1]`, wyjście `c[i + 168]`.
- **Koszt:** 0,30% za całą transakcję (wejście i wyjście), jak w S19 i w trybie cienia.
  Wynik obserwacji = zwrot long − 0,003.
- **Bez nakładania:** po decyzji z transakcją następna najwcześniej po 7 dniach, czyli przy
  decyzji D + 7 dni 00:00.
- **Brak świecy wejścia albo wyjścia:** brak obserwacji (decyzja przepada i nie blokuje
  następnych dni).

## Hipotezy (rodzina m = 4)

| Nr  | Waluta (DVOL, RV, transakcja) | Warunek z dnia D − 1             | Transakcja        |
| --- | ----------------------------- | -------------------------------- | ----------------- |
| V1  | BTC                           | VRP w górnym kwintylu z 365 dni  | long BTC na 7 dni |
| V2  | ETH                           | VRP w górnym kwintylu z 365 dni  | long ETH na 7 dni |
| V3  | BTC                           | SKOK w górnym kwintylu z 365 dni | long BTC na 7 dni |
| V4  | ETH                           | SKOK w górnym kwintylu z 365 dni | long ETH na 7 dni |

Wszystkie parametry są stałe: kwintyl, 365 dni, 7 dni, 30 dni RV, 7 dni SKOK, koszt.
Nie wybieramy ich na danych. Nie ma okresu wyboru, więc cały dostępny okres jest testem:
od pierwszej możliwej decyzji (gdy jest 300 wartości w oknie) do ostatniego wyjścia
≤ 16.12.2026 11:00 UTC.

## Statystyka i warunek zaliczenia

- **Bootstrap stacjonarny** (Politis i Romano, średni blok 5 obserwacji, B = 10 000,
  ziarno 22). Funkcja jest ta sama co w S19 (`bootstrap_means`).
- **p jednostronne:** H0 to średni wynik ≤ 0, jak w S19.
- **p5:** 5. percentyl średnich z bootstrapu (zasada W1).
- **Holm** na m = 4.
- **Hipoteza przechodzi tylko, gdy jednocześnie:**
  - n ≥ 30;
  - p Holma < 0,05;
  - p5 > 0;
  - trafność (wynik > 0) ≥ 60%;
  - średni wynik > 0 w każdym roku kalendarzowym z co najmniej 5 obserwacjami (rok liczony
    według dnia decyzji).

  Lata z mniej niż 5 obserwacjami raportujemy, ale nie wchodzą do warunku.

## Co się stanie z wynikiem

- **Hipoteza przechodzi:** trafia do trybu cienia (osobna preregistracja trybu cienia, jak
  S20) i nie staje się od razu sygnałem. Sygnałem zostanie dopiero po potwierdzeniu na żywo,
  decyzji właściciela i niezależnej recenzji (ADR-0011, zasady S16).
- **Żadna nie przechodzi:** „Brak sygnału”. Wynik raportujemy uczciwie, z liczbami każdej
  hipotezy, w `docs/praca/raport-sygnaly-s22.md` i w sekcji „Co sprawdziliśmy” na `/sygnaly`.

## Kontrole poprawności (przed raportem)

- Test braku zaglądania w przyszłość: zmiana DVOL albo świec od dnia D w górę nie zmienia
  decyzji z dnia D.
- RV30, VRP, SKOK i percentyl policzone ręcznie na małym przykładzie.
- Niezależne przeliczenie wszystkich czterech hipotez osobnym skryptem (pandas), zgodne co
  do obserwacji.
- Mutacje warunków brzegowych: próg `>` zamiast `≥`, okno 365, dzień D − 1, wejście 01:00.
