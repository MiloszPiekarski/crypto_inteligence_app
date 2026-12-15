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

**Poprawka po niezależnej recenzji S11 (B1):** wiersze z wejściem +1 h i +2 h oraz na cenach
Bybit liczą osobne modele, uczone na etykiecie z opóźnionym wejściem, z własnym wyborem
sygnałów (35 zamiast 54). Nie odpowiadają więc na pytanie W3: czy sygnały modelu
produkcyjnego da się wykonać godzinę później. Właściwy pomiar (te same prognozy walk-forward,
ten sam wybór polityką, wynik przy wejściu +1 h; `goatcash.signals._impl.carry_train`, pole
`entry_1h` w `config/carry/carry.json`):

| Sygnały modelu produkcyjnego | Sygnały | Trafność | Wynik na transakcję | Miesiące > 0 | Według lat (sygnały / trafność / wynik)             |
| ---------------------------- | ------- | -------- | ------------------- | ------------ | --------------------------------------------------- |
| wejście w chwili decyzji     | 54      | 85,2%    | 0,13%               | 12/14        | 2024: 36 / 91,7% / 0,19%; 2025: 18 / 72,2% / 0,02%  |
| wejście godzinę później      | 54      | 74,1%    | 0,11%               | 8/14         | 2024: 36 / 83,3% / 0,17%; 2025: 18 / 55,6% / −0,03% |

## Wnioski

- **Przewaga z 2024 r. była w większości prawdziwa**: te same sygnały otwarte godzinę później
  trafiają w 2024 r. w 83% (zamiast 92%) z wynikiem 0,17% na transakcję. Część przewagi brała
  się jednak ze skoków indeksu premii w chwili decyzji: w 2025 r. przy wejściu godzinę później
  trafność spada do 56%, a w całym teście zysk jest tylko w 8 z 14 miesięcy (strażnik wymaga
  60% miesięcy). Modele uczone osobno na opóźnionym wejściu (tabela wyżej) dają 93–94%
  w 2024 r., ale to inne sygnały.
- **Przewagi teraz nie ma**: na cenach Bybit w 2025 r. 70% trafności i wynik bliski zera,
  w 2026 r. 8 sygnałów i 37,5%; w ostatnich 365 dniach 10 sygnałów i 40% trafności. Funding na
  Bybit od 2025 r. jest zbyt niski, żeby po kosztach 0,24% carry się opłacał. Typ zostaje
  `wyłączony` (kryterium świeżości S26 działa zgodnie z danymi).
- **Wniosek dla S11:** carry nie ma przewagi dziś, ale miał ją w okresie wysokiego fundingu.
  Sens ma więc mechanizm, który sam sprawdza świeżość przewagi na nowych danych i włącza typ,
  gdy wróci, zamiast ręcznego treningu: cotygodniowy trening tą samą procedurą.

## Mechanizm (decyzja S30)

- **Trening co tydzień w workerze** na danych z bazy: funding i premia Bybit od 2023-01-01
  (ingest uzupełnia je wstecz raz na uruchomienie procesu), świece 1 h `candles_ref`. Ta sama
  funkcja co polecenie w repo (`goatcash.signals._impl.carry_train.train_carry`; test
  `test_worker_trains_weekly_saves_and_reloads` porównuje oba wyniki). Wynik walk-forward
  i artefakt modelu trafiają do tabeli `carry_models`; wiersz się nie zmienia.
- **Warunek włączenia:** strażnik S8/S20 na całym teście, a w ostatnich 365 dniach testu co
  najmniej 10 sygnałów, trafność ≥ 60% i wynik po kosztach > 0, przy wejściu w chwili decyzji
  i dla tych samych sygnałów otwartych godzinę później (W3), plus strażnik całego testu przy
  takim wejściu. Model, którego ostatni udany trening był ponad 14 dni temu (albo z datą
  z przyszłości), wyłącza typ. Pierwszy trening po wdrożeniu: od razu, gdy w bazie nie ma
  jeszcze modelu i ingest uzupełnił historię.
- **Rangi przy brakach (D6):** para bez danych w chwili decyzji nie przesuwa rang
  przekrojowych pozostałych. Na pełnych danych staging wynik się nie zmienia (54 sygnały,
  85,2%; te same sygnały przy wejściu godzinę później 74,1%, zysk w 8 z 14 miesięcy; ostatni
  rok: 0 sygnałów), więc typ pozostaje `wyłączony`. Żeby się włączył, przewaga przy wejściu
  godzinę później musi wrócić także w całym teście (strażnik), nie tylko w ostatnim roku.
- **Basis z cen Bybit** (tabela wyżej) zostaje w badaniu: na żywo cechy i rozliczenie liczą się
  z indeksu premii, tak jak trening; osobny model na cenach Bybit dawał w 2024 r. podobny wynik.
