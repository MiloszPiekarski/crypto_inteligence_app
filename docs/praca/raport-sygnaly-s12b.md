# Raport kroku S12b (decyzja S29): różnica fundingu między giełdami — brak przewagi

**Stan: wyniki z 15.12.2026, sesja lokalna asystenta.** Transakcja: sprzedaj kontrakt wieczysty
na giełdzie z wyższym fundingiem, kup ten sam kontrakt na giełdzie z niższym, na tę samą ilość.
Ruch ceny się znosi; zarabiasz różnicę fundingu, a płacisz koszty (4 strony zleceniami z limitem,
0,08%) i zmianę różnicy cen kontraktów między giełdami.

## Dane

Bybit i Binance: funding i świece 1 h kontraktów USDT, 20 par, od 2022 r. (`dane_s7.py`,
`dane_bybit_carry.py`, `dane_bybit_ceny.py`); ocena od 2024-01-01. OKX (druga giełda bota)
nie jest w teście: jego publiczna historia fundingu sięga ok. 3 miesięcy.

## Reguła (`ml/sygnaly/roznica_fundingu.py`)

W chwili rozliczenia t: średnia różnica fundingu Bybit − Binance z ostatnich 7 dni wyznacza
kierunek (krótka noga tam, gdzie funding wyższy); trzymanie 1 albo 7 dni; wynik = różnica
fundingu w czasie trzymania + zmiana różnicy cen kontraktów − 0,08%. Sygnał, gdy oczekiwany
przychód (średnia różnica · liczba rozliczeń) przewyższa koszty co najmniej „próg” razy.

| Trzymanie | Próg | Wejścia | Wynik > 0 | Średni wynik | 1. percentyl ruchu cen | Według lat (wejścia / wynik > 0)                     | Ostatnie 365 dni |
| --------- | ---- | ------- | --------- | ------------ | ---------------------- | ---------------------------------------------------- | ---------------- |
| 1 dzień   | 1,0× | 119     | 7,6%      | -0,090%      | -0,51%                 | 2025: 100 / 5%; 2024: 19 / 21%                       | 0                |
| 7 dni     | 1,0× | 14041   | 39,0%     | -0,014%      | -0,11%                 | 2024: 5914 / 44%; 2025: 4580 / 37%; 2026: 3547 / 34% | 3974 / 36%       |
| 7 dni     | 1,5× | 7087    | 47,2%     | 0,007%       | -0,11%                 | 2024: 3546 / 50%; 2025: 2263 / 43%; 2026: 1278 / 45% | 1445 / 46%       |
| 7 dni     | 2,0× | 4108    | 51,6%     | 0,022%       | -0,11%                 | 2024: 2342 / 54%; 2025: 1204 / 44%; 2026: 562 / 56%  | 636 / 56%        |
| 7 dni     | 3,0× | 1692    | 52,4%     | 0,025%       | -0,13%                 | 2024: 1069 / 56%; 2025: 491 / 40%; 2026: 132 / 67%   | 161 / 66%        |

## Model (`ml/sygnaly/roznica_fundingu_model.py`)

LightGBM na cechach różnicy fundingu (średnie z 1, 3, 9, 21 i 63 rozliczeń, odchylenie,
poziomy na obu giełdach), cel: różnica w kolejnych 7 dniach po kosztach > 0 (sam funding, bez
wahań cen), foldy roczne z embargiem.

| Rok  | Przypadki | AUC    | Dodatnie | Wynik > 0 w najwyżej ocenianych 10% | Średni wynik w nich |
| ---- | --------- | ------ | -------- | ----------------------------------- | ------------------- |
| 2024 | 21960     | 0,7552 | 19,8%    | 60,8%                               | 0,049%              |
| 2025 | 21900     | 0,7579 | 16,0%    | 47,6%                               | -0,003%             |
| 2026 | 19620     | 0,7391 | 13,7%    | 37,8%                               | -0,016%             |

## Wnioski (decyzja S29)

- **Brak przewagi.** Reguła na 7 dni trafia w 39–52% przypadków ze średnim wynikiem od −0,014%
  do +0,025% na tydzień (na 1 dzień: 8% z 119 wejść). Przy progu 3× w 2026 r. 67% (132 wejścia),
  ale w 2025 r. 40%: wynik niestabilny między latami, nie przewaga. Model rozróżnia przypadki
  (AUC ok. 0,75, bo większość jest stratna), ale jego najlepsze 10% trafia w 61% (2024), 48%
  (2025) i 38% (2026) z wynikiem bliskim zera. Różnica fundingu między dużymi giełdami jest
  mała i szybko wraca do zera (arbitraż), a koszty czterech stron ją zjadają.
- Typ nie trafia na stronę (warunek S27: trafność ≥ 60%, wynik > 0, każdy rok). Ewentualny
  powrót: przy dodaniu OKX z dłuższą historią albo gdy różnice wzrosną (np. w okresach
  skrajnego fundingu na jednej giełdzie); skrypty zostają w repo.
