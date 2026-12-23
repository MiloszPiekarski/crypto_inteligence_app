# Raport S27b: „jutro spokojniej czy burzliwiej” (Q1, decyzja S47)

Preregistracja: `docs/praca/preregistracja-s27b.md` (commit `33ea771`, zgłoszenie GitHub #405
z SHA-256 pliku, założone przed kodem i danymi). Kod: `ml/sygnaly/s27b_wahania.py`, testy
`services/platform/tests/signals/test_signals_s27b_research.py` (8, w tym brak zaglądania
w przyszłość; 2 z 2 mutacji wykryte). Dane: świece 1 h Binance spot, 20 par, 2020-01-01 –
2026-12-18 (odczyt 20.12.2026). Wynik maszynowy: `docs/praca/raport-sygnaly-s27b/wynik.json`.

## Werdykt: przechodzi („spokojniej” i „burzliwiej”)

Twierdzenie „jutro (dzień UTC) zakres ceny będzie mniejszy / większy niż dziś”, wypowiadane tylko
przy wyraźnej prognozie modelu HAR (|prognoza − dziś| ≥ 0,20 w logarytmie zakresu), trafiało w teście
2024-01-01 – 2026-12-17 w **81%** przypadków, w każdym roku co najmniej 78,6%, przy wypowiedzi
w 55% par-dni. Stopa bazowa (zawsze to samo zdanie) to 49–51%. To **prognoza wahań, nie kierunku
ceny**: mówi, czy jutro będzie spokojniej, a nie czy cena wzrośnie.

**Zastrzeżenie (ujawnione w preregistracji):** okres testu był wcześniej częściowo oglądany
(research i audyt liczyły pokrewne warianty). Dlatego wynik historyczny nie jest dowodem
ostatecznym: „potwierdzone” dopiero po ≥ 100 dniach decyzji na żywo (zapis ≤ 00:15 UTC, SPRT).

**Errata wykonania (jawnie):** preregistracja podaje koniec testu „2026-12-18 (dni t)”, ale dane
kończą się świecą 2026-12-18 23:00, więc dla dnia t = 18.12 nie ma dnia t+1. Ostatni dzień t
w teście to 2026-12-17 (reguła „brak zakresu jutra = pudło” dotyczy dziur wewnątrz danych, nie
końca danych). Nic innego nie odbiega od preregistracji.

## Wybór progu (2021–2023)

Najmniejsze m z siatki, przy którym 5. percentyl bootstrapu blokowego ≥ 78%: **m = 0,20**.

| m    | twierdzenia | trafność | 5. percentyl | pokrycie |
| ---- | ----------- | -------- | ------------ | -------- |
| 0.05 | 16122       | 73,8%    | 72,7%        | 88%      |
| 0.10 | 13926       | 76,6%    | 75,4%        | 76%      |
| 0.15 | 11927       | 78,9%    | 77,6%        | 65%      |
| 0.20 | 9961        | 81,1%    | 79,7%        | 54%      |
| 0.25 | 8163        | 83,2%    | 81,8%        | 45%      |
| 0.30 | 6526        | 85,3%    | 83,9%        | 36%      |
| 0.35 | 5089        | 87,2%    | 85,7%        | 28%      |
| 0.40 | 3963        | 88,7%    | 87,1%        | 22%      |
| 0.45 | 3083        | 89,9%    | 88,3%        | 17%      |
| 0.50 | 2334        | 91,3%    | 89,5%        | 13%      |
| 0.55 | 1762        | 92,0%    | 89,9%        | 10%      |
| 0.60 | 1310        | 92,4%    | 90,1%        | 7%       |

## Test (2024-01-01 – 2026-12-17)

| twierdzenie | n    | trafność | 5. percentyl | stopa bazowa | 2024 / 2025 / 2026    | mediana zakres jutro / dziś | zalicza |
| ----------- | ---- | -------- | ------------ | ------------ | --------------------- | --------------------------- | ------- |
| spokojniej  | 5374 | 81,1%    | 78,9%        | 51,0%        | 80,9% / 83,2% / 78,9% | 0,63×                       | ✅      |
| burzliwiej  | 6634 | 80,2%    | 78,6%        | 49,0%        | 81,2% / 80,8% / 78,6% | 1,45×                       | ✅      |

Warunki preregistracji: trafność ≥ 78% ✅, H0 (p ≤ 0,75) odrzucona po Holmie (42 hipotezy) ✅,
5. percentyl ≥ 0,75 ✅, każdy rok ≥ 72% ✅, ≥ 10 pkt nad stopą bazową ✅, pokrycie ≥ 25% (55%) ✅.
Po dniu szoku (zakres dnia w górnym decylu pary): 85,5% (n = 1890).

## Przypisanie: model czy reguła

Reguła porównawcza (średnia z 30 dni + dzień tygodnia) w żadnym progu nie osiągnęła w okresie
wyboru 5. percentyla 78% (najwyżej 75,7%), więc nie ma progu
do porównania w teście. Przy podobnym pokryciu (54–56%) model miał w okresie wyboru 81,1%, reguła
76,3%. Prognozę przypisujemy modelowi (statystyczny model wahań HAR, nie „AI”).

| m (reguła) | twierdzenia | trafność | 5. percentyl | pokrycie |
| ---------- | ----------- | -------- | ------------ | -------- |
| 0.05       | 16937       | 69,9%    | 68,3%        | 92%      |
| 0.10       | 15486       | 71,1%    | 69,4%        | 85%      |
| 0.15       | 14087       | 72,8%    | 71,0%        | 77%      |
| 0.20       | 12728       | 74,2%    | 72,2%        | 70%      |
| 0.25       | 11479       | 75,3%    | 73,2%        | 63%      |
| 0.30       | 10231       | 76,3%    | 74,1%        | 56%      |
| 0.35       | 9102        | 77,5%    | 75,1%        | 50%      |
| 0.40       | 8076        | 78,2%    | 75,6%        | 44%      |
| 0.45       | 7135        | 78,5%    | 75,7%        | 39%      |
| 0.50       | 6257        | 78,7%    | 75,6%        | 34%      |
| 0.55       | 5519        | 78,6%    | 75,2%        | 30%      |
| 0.60       | 4809        | 78,1%    | 74,4%        | 26%      |

## Pary (test; ✅ = para pokazuje to twierdzenie na stronie)

Para pokazuje twierdzenie, gdy jej trafność ≥ 78%, jej hipoteza przechodzi po Holmie i pokrycie
≥ 25%. Pozostałe pary: przy tej parze strona mówi „dziś bez prognozy wahań” (bez liczby).

| para | spokojniej          | burzliwiej          | pokrycie |
| ---- | ------------------- | ------------------- | -------- |
| BTC  | 82,3% (n = 249, ✅) | 83,5% (n = 394, ✅) | 59%      |
| ETH  | 85,3% (n = 265, ✅) | 84,0% (n = 344, ✅) | 56%      |
| SOL  | 82,2% (n = 281, ✅) | 82,6% (n = 311, ✅) | 55%      |
| XRP  | 78,6% (n = 276)     | 79,5% (n = 370)     | 60%      |
| DOGE | 75,0% (n = 268)     | 78,6% (n = 323)     | 55%      |
| ADA  | 83,2% (n = 268, ✅) | 79,9% (n = 319)     | 54%      |
| LTC  | 80,4% (n = 255)     | 76,1% (n = 355)     | 56%      |
| LINK | 85,1% (n = 281, ✅) | 80,8% (n = 308)     | 54%      |
| DOT  | 78,3% (n = 267)     | 80,8% (n = 317, ✅) | 54%      |
| AVAX | 82,7% (n = 271, ✅) | 83,3% (n = 311, ✅) | 54%      |
| TRX  | 83,8% (n = 191, ✅) | 72,9% (n = 468)     | 61%      |
| BCH  | 80,1% (n = 271)     | 78,0% (n = 354)     | 58%      |
| ATOM | 82,5% (n = 257, ✅) | 81,1% (n = 322, ✅) | 54%      |
| XLM  | 77,7% (n = 264)     | 79,8% (n = 336)     | 55%      |
| UNI  | 81,0% (n = 284, ✅) | 81,8% (n = 302)     | 54%      |
| ETC  | 80,2% (n = 258)     | 77,3% (n = 326)     | 54%      |
| FIL  | 79,3% (n = 290)     | 81,3% (n = 310)     | 55%      |
| NEAR | 80,4% (n = 286)     | 85,3% (n = 273, ✅) | 52%      |
| AAVE | 81,6% (n = 304, ✅) | 81,1% (n = 297)     | 56%      |
| APT  | 82,6% (n = 288, ✅) | 80,3% (n = 294)     | 54%      |

## Na żywo w aplikacji (S27b, wdrożenie)

- Dziennik `volatility_ledger` (migracja 0025): decyzja dla 20 par zapisana przed faktem (baza
  odrzuca zapis po 00:15 UTC dnia prognozy), rozliczenie po końcu dnia, niezmienne po
  rozliczeniu. Worker (`signals/_impl/volatility.py`) liczy zakres i cechy tą samą funkcją co
  badanie (test zgodności na tych samych świecach), ze świec Binance `ext_klines`.
- `GET /v1/assets/{id}/volatility` i panel „Jutro spokojniej czy burzliwiej?” na stronie waluty:
  twierdzenie tylko dla par i stron z ✅, z wynikiem tej pary w teście, wielkością efektu
  i wynikiem na żywo; inaczej powód bez liczby.
- **Dopasowanie co 30 dni na żywo (S27f, 21.12.2026; zamyka wcześniejsze odstępstwo):** plik typu
  `signals/config/wahania.json` (dopasowany na danych do 18.12.2026) obowiązuje do dnia
  dopasowania + 30, potem worker co 30 dni dopasowuje model HAR na świecach `ext_klines` z bazy
  (`fit_coef`, ta sama metoda co `fit` w skrypcie badania; test zgodności z polars do 1e-9)
  i zapisuje decyzje z wersją `s27b-<dzień dopasowania>`, jak w preregistracji. Gdy dopasowanie
  się nie uda, zostaje poprzedni model, a po 45 dniach bez nowego prognoza się wyłącza („model
  nieaktualny”; API liczy wiek modelu z wersji decyzji w dzienniku). Wcześniej (do S27f):
  na żywo współczynniki pochodziły z pliku typu
  `signals/config/wahania.json`, dopasowanego na danych do 18.12.2026 (`ml/sygnaly/s27b_wahania.py
  ocen --config`), a nie z ponownego dopasowania co 30 dni w workerze. Plik starszy niż 45 dni
  wyłącza prognozę („model nieaktualny”), więc odświeżenie co miesiąc jest obowiązkowe:
  `s27b_wahania.py odswiez --dir … --config … --koniec RRRR-MM-DD` zmienia tylko współczynniki,
  datę dopasowania i wersję; wynik testu, pary z zaliczeniem i początek pracy na żywo
  (`live_from_day`) zostają, więc strażnik liczy dalej (recenzja S27b, W2). Wynik testu dotyczy
  procedury z ponownymi dopasowaniami, nie tych konkretnych współczynników (recenzja D9).
- **Decyzja niezapisana do 00:15** (świece spóźnione, awaria): po końcu dnia worker liczy ją
  z tych samych świec i zapisuje jako `late`; twierdzenie liczy się jak pudło (preregistracja:
  „później: void, pudło”), abstencja bez wpływu. Dni sprzed pierwszego wpisu w dzienniku się nie
  liczą (recenzja S27b, W1).
- Chwile zapisu i rozliczenia ustawia baza z `clock_timestamp()`, więc długa transakcja otwarta
  przed 00:15 nie zapisze decyzji po fakcie (recenzja S27b, W4).
- Strażnik: quasi-SPRT po dniach (H0 p = trafność testu ok. 80,6%, H1 p = 75%). Dzień to jedna
  obserwacja, więc przy wyniku jak w teście „potwierdzone” wymaga ok. 330 dni, a wyłączenie przy
  trafności 75% ok. 315 dni; w praktyce szybciej działa próg 72% po 30 dniach (recenzja D5).
  „Potwierdzone” nie zapada z mocą wsteczną (recenzja S27b, B1).

## Co dalej (z preregistracji)

1. Prognoza na stronie waluty dla par i twierdzeń z ✅: trafność tej pary w teście z n, mediana
   zmiany zakresu, wynik na żywo k/n, dopisek „prognoza wahań, nie kierunku ceny”; przy
   abstencji „dziś bez prognozy wahań”.
2. Dziennik na żywo (decyzja ≤ 00:15 UTC, te same świece Binance i ta sama funkcja), strażnik
   (SPRT H1 p = 0,75; trafność na żywo z ≥ 30 dni < 72% → twierdzenie znika), „potwierdzone” po
   ≥ 100 dniach decyzji.
