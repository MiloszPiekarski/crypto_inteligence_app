# Raport kroku S11 (decyzja S27): carry przy realnym wejściu i na prawdziwych cenach Bybit

**Stan: wyniki z 15.12.2026, sesja lokalna asystenta.** Uwaga W3 z recenzji S9: przewaga carry
mogła brać się z krótkich skoków indeksu premii w chwili decyzji, których nie da się wykonać
(wejście następuje później, zleceniami z limitem, na spot i kontrakcie Bybit). Sprawdzenie tymi
samymi funkcjami co produkcja (`ml/sygnaly/carry_opoznienie.py`: cechy, etykieta, polityka,
walk-forward z ostrożną kalibracją, strażnik), z dwiema zmianami: (1) wejście `delay` godzin po
decyzji (premia przy wejściu ze świecy zamkniętej w chwili wejścia, funding w (wejście,
wyjście], wyjście 168 h po wejściu); (2) premia z prawdziwych cen Bybit (zamknięcie kontraktu
/ zamknięcie spot − 1, świece 1 h z publicznego API, `ml/sygnaly/dane_bybit_ceny.py`) zamiast
indeksu premii. Funding Bybit, świece staging, 20 par, test od 2024-01-01.

| Wariant                     | Sygnały | Trafność / pewność | Wynik na transakcję | Miesiące > 0 | Według lat (sygnały / trafność / wynik)                                     | Ostatnie 365 dni |
| --------------------------- | ------- | ------------------ | ------------------- | ------------ | --------------------------------------------------------------------------- | ---------------- |
| indeks premii, wejście +0 h | 54      | 85,2% / 81,7%      | 0,13%               | 12/14        | 2024: 36 / 91,7% / 0,19%; 2025: 18 / 72,2% / 0,02%                          | 0                |
| indeks premii, wejście +1 h | 35      | 91,4% / 82,7%      | 0,21%               | 6/7          | 2024: 31 / 93,5% / 0,22%; 2025: 4 / 75,0% / 0,14%                           | 0                |
| indeks premii, wejście +2 h | 39      | 79,5% / 81,2%      | 0,16%               | 6/8          | 2024: 35 / 80,0% / 0,18%; 2025: 4 / 75,0% / -0,05%                          | 0                |
| ceny Bybit, wejście +0 h    | 118     | 76,3% / 79,1%      | 0,09%               | 17/24        | 2024: 44 / 93,2% / 0,17%; 2025: 66 / 69,7% / 0,03%; 2026: 8 / 37,5% / 0,06% | 10 / 40,0%       |
| ceny Bybit, wejście +1 h    | 43      | 83,7% / 81,3%      | 0,16%               | 8/12         | 2024: 30 / 93,3% / 0,21%; 2025: 13 / 61,5% / 0,07%                          | 0                |

Pełne wyniki: `docs/praca/raport-sygnaly-s11/`.

## Wnioski

- **Przewaga z 2024 r. była prawdziwa**: także przy wejściu godzinę po decyzji i na prawdziwych
  cenach Bybit trafność w 2024 r. wynosi 93% (indeks premii z wejściem +1 h: 31 sygnałów, 94%).
  Nie wynikała ze skoków indeksu w chwili decyzji.
- **Przewagi teraz nie ma**: na cenach Bybit w 2025 r. 70% trafności i wynik bliski zera,
  w 2026 r. 8 sygnałów i 37,5%; w ostatnich 365 dniach 10 sygnałów i 40% trafności. Funding na
  Bybit od 2025 r. jest zbyt niski, żeby po kosztach 0,24% carry się opłacał. Typ zostaje
  `wyłączony` (kryterium świeżości S26 działa zgodnie z danymi).
- **Wniosek dla S11:** carry nie ma przewagi dziś, ale miał ją w okresie wysokiego fundingu.
  Sens ma więc mechanizm, który sam sprawdza świeżość przewagi na nowych danych i włącza typ,
  gdy wróci, zamiast ręcznego treningu: cotygodniowy trening tą samą procedurą.
