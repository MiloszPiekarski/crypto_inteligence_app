# Raport S22: kierunek z indeksu zmienności opcji Deribit (DVOL), decyzja S41

Badanie zapisane przed danymi: `docs/praca/preregistracja-s22.md`, commit `6ed6525`. Ten commit
poprzedza pobranie wartości DVOL i kod. Kod: `ml/sygnaly/dane_dvol_s22.py`
(pobranie) i `ml/sygnaly/s22_dvol.py` (badanie). Pełny wynik z każdą obserwacją jest
w `docs/praca/raport-sygnaly-s22/wynik.json`.

**Wynik: 0 z 4 hipotez przechodzi, więc „Brak sygnału”.** Decyzje, kiedy opcje wyceniają
dużo strachu albo gdy strach nagle rośnie, trafiały w 46–51% przypadków, czyli tyle co bez
żadnej informacji. Żadna z czterech hipotez nie zbliża się do warunku (najniższe p Holma to
0,86).

## Dane

- **DVOL:** Deribit `public/get_volatility_index_data`, BTC i ETH, świece dzienne od
  24.03.2021 do 17.12.2026, po 2095 dni, bez luk.
  - Sprawdzenie chwili: zamknięcie świecy dnia d równa się zamknięciu świecy godzinowej
    z d 23:00 (sprawdzone dla 10.06.2025 i 03.11.2026). Wartość z dnia D − 1 jest więc znana
    o D 00:00.
  - Sumy SHA-256 są w `data/s22/sha256.json` (katalog lokalny, poza repo).
- **Świece:** Binance BTCUSDT i ETHUSDT, 1 h, do 16.12.2026 11:00 UTC, z katalogu S15.
- **Okres:** pierwsza decyzja 26.01.2022 (skok) albo 10.05.2022 (VRP; potrzeba 300 dni
  historii premii), ostatnie wyjście przed 16.12.2026 11:00 UTC. Cały okres jest testem,
  bo parametry są stałe z preregistracji.

## Wynik

Koszt 0,30% za transakcję, long na 7 dni, bez nakładania. Bootstrap stacjonarny (blok 5,
B 10 000, ziarno 22), Holm na m = 4.

| Hipoteza                    | n   | Trafność (Wilson 95%) | Średnio po kosztach | Średnia wygrana / strata | p     | p Holma | 5. percentyl |
| --------------------------- | --- | --------------------- | ------------------- | ------------------------ | ----- | ------- | ------------ |
| V1 VRP BTC → long BTC       | 67  | 46,3% (35–58%)        | −0,02%              | +6,26% / −5,43%          | 0,521 | 1,0     | −2,11%       |
| V2 VRP ETH → long ETH       | 74  | 45,9% (35–57%)        | −0,05%              | +7,99% / −6,89%          | 0,512 | 1,0     | −1,90%       |
| V3 skok DVOL BTC → long BTC | 94  | 51,1% (41–61%)        | +0,66%              | +6,08% / −5,00%          | 0,215 | 0,86    | −0,71%       |
| V4 skok DVOL ETH → long ETH | 92  | 46,7% (37–57%)        | +0,37%              | +8,01% / −6,33%          | 0,357 | 1,0     | −1,30%       |

Średni wynik według lat, w nawiasie liczba obserwacji:

| Hipoteza | 2022        | 2023        | 2024        | 2025        | 2026        |
| -------- | ----------- | ----------- | ----------- | ----------- | ----------- |
| V1       | −5,24% (12) | +3,96% (14) | +2,99% (16) | +0,24% (10) | −2,94% (15) |
| V2       | −5,53% (12) | +4,12% (9)  | +3,12% (16) | +0,31% (13) | −1,19% (24) |
| V3       | −1,53% (20) | +4,22% (21) | +3,62% (15) | −0,82% (18) | −1,80% (20) |
| V4       | −2,55% (17) | +0,92% (24) | +7,75% (14) | +0,06% (18) | −2,83% (19) |

Wszystkie hipotezy zarabiają w latach wzrostów, 2023 i 2024, i tracą w spadkowych 2022
i 2026. Wynik idzie za trendem rynku, a nie za informacją z opcji: long na 7 dni zarabia,
gdy rynek rośnie, niezależnie od DVOL. Warunek preregistracji odrzuca to z kilku powodów
naraz:

- trafność jest poniżej 60%;
- p Holma jest daleko od 0,05;
- 5. percentyl jest ujemny;
- w niektórych latach średni wynik jest ujemny.

## Kontrole

- **Testy poprawności:** `services/platform/tests/signals/test_signals_s22_research.py`,
  8 testów.
  - RV30, VRP i skok policzone ręcznie.
  - Próg ściśle powyżej percentyla i co najmniej 300 wartości.
  - Decyzja czyta dokładnie dzień D − 1 i okno D − 366 … D − 2.
  - Brak zaglądania w przyszłość: zmiana DVOL i świec od dnia D nie zmienia decyzji.
  - Wejście, wyjście, koszt i brak nakładania liczone ręcznie.
  - Warunek zaliczenia, także dla lat z mniej niż 5 obserwacjami.
- **Mutacje:** 10 mutacji warunków brzegowych, wszystkie wykryte przez testy.
  - Sprawdzone mutacje:
    - `≥` zamiast `>`;
    - okno D − 365 … D − 1;
    - cecha z dnia D;
    - wejście o 00:00;
    - bez kosztu;
    - z nakładaniem;
    - bez minimum 300;
    - RV z godziną po dniu;
    - bez warunku trafności;
    - lata z mniej niż 5 obserwacjami liczone do warunku.
  - Mutacja okna początkowo przeżyła, więc dopisany został test dni czytanych przez decyzję.
- **Niezależne przeliczenie:** osobny skrypt w pandas (rolling, bez kodu S22) dał te same
  dni decyzji i te same wyniki co do cyfry dla V1–V4 (największa różnica 0).

## Zastrzeżenia

- Ceny BTC i ETH z lat 2022–2026 były już używane w S15 i S19. Nowe są tylko dane DVOL.
  Holm działa w obrębie tej rodziny.
- Okres obejmuje jeden pełny cykl rynku: spadki 2022, wzrosty 2023–2024, spadki 2026. Przy
  1–2 decyzjach na miesiąc moc testu jest ograniczona, ale trafność 46–51% nie wskazuje
  ukrytej przewagi.
- Nie sprawdzaliśmy innych progów, okien ani horyzontów. Byłyby nową rodziną z korektą na
  liczbę prób, a ten wynik nie daje powodu, żeby ich szukać.

## Co dalej (droga do sygnału)

1. Informacja z opcji o **kierunku** (DVOL) nie działa w tej postaci. Opcje mają przewagę po
   stronie **premii** (S21: trafność 74–94%), ale z ogonem strat. Właściwym kierunkiem jest
   ograniczenie tego ogona, czyli spread put z warunkiem premii, testowany na danych, których
   jeszcze nie widzieliśmy (łańcuchy Tardis 2019–2024 po odnowieniu limitu ok. 16.01.2027).
2. Trzej kandydaci kierunku zostają w trybie cienia na żywo (H1, H2, H3).
3. Strona pokazuje „Brak sygnału” dla kierunku z opcji. Wynik S22 trafia do sekcji „Co
   sprawdziliśmy” na `/sygnaly`.
