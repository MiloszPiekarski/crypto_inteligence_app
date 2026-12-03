# Raport walk-forward modelu ML, horyzont 24 h (E8, G8p)

**Stan: ✅ wyniki z przebiegu `ml-report.yml` 47093743896 na `main`** (commit `6a09523`,
03.12.2026, po poprawkach audytu E8, PR #174; dowód G8p: `docs/gates/G8p.passed.json`).
Poniżej raport z joba `ml-report` przepisany bez zmian z logu przebiegu (ten sam tekst co
zakładka Summary i `raport.md` w artefakcie przebiegu `ml-report`); na końcu komentarz
z interpretacją. Metody: `docs/praca/metody.md`, sekcja 5; bramka: `docs/gates/G8p.md`.

Uwaga: przed raportem job wypisał tylko postęp (686 878 wierszy, 10 foldów, ok. 29 min
walk-forward na 4 wątkach i 62 s modeli końcowych, potem walk-forward agentów E7 na tych
samych świecach, ok. 7 min). Eksport świec (job `dane`): 14 779 883 B, SHA-256 pliku
Parquet `5033ac1d658ad1988384dd39ff1c66f009797454b6ea4994a3bff28cacd93fdf` (ten sam po
stronie serwera i runnera). Poprzedni przebieg (46952483165, commit `6946cf4`, dane do
2026-12-02, artefakt `200e2fe1ac3240eb`): opis na końcu.

- Przebieg: ml-report 47093743896; commit: `6a09523e66922688ae963461c6b4faf713bc7695`.
- Granica danych (`until`): 2026-12-03 00:00 UTC; wszystkie chwile w UTC.
- Seed: 20261201; wątki LightGBM: 4.

## 1. Dane

- Pary (20): AAVE/USDT, ADA/USDT, APT/USDT, ATOM/USDT, AVAX/USDT, BCH/USDT, BTC/USDT, DOGE/USDT, DOT/USDT, ETC/USDT, ETH/USDT, FIL/USDT, LINK/USDT, LTC/USDT, NEAR/USDT, SOL/USDT, TRX/USDT, UNI/USDT, XLM/USDT, XRP/USDT.
- Wiersze z etykietą: 686878 (od 2023-01-01 01:00 UTC do 2026-12-02 00:00 UTC); rozwojowe: 599518, zbiór zamknięty: 86900.
- Odsetek wzrostów (y = 1): 49,2%.
- Hash świec (SHA-256, definicja jak `data_hash` E7): `a7f026698f42a6bf48a52e3a055bed4c1c68f5d38d9a46d79e8aff39a94b4b45`.
- Hash zbioru (cechy, etykiety, definicje): `db370a10360f6a8033321cead4a15f831e482cfe5d9c5b53f9829dbbb131a166`.
- Wersja `fs-1p`: `66ce07b92a443614`; cechy w modelu (19): ret_log_1h, ret_log_4h, ret_log_24h, ret_log_168h, vol_realized_24h, vol_parkinson_24h, atr_14_rel, rsi_14, macd_rel, macd_hist_rel, adx_14, ema_20_dist, ema_50_slope_24h, bb_pctb_20, bb_width_20, zscore_close_168h, donchian_pos_168h, volume_rel_168h, corr_btc_168h.
- Cechy odrzucone przez strażnika wycieku: brak.

## 2. Walidacja walk-forward

- Zbiór zamknięty od 2026-06-04 00:00 UTC (ostatnie 182 dni); nie bierze udziału w wyborze.
- Purging = horyzont 24 h; przerwa embarga 344 h (1,0% długości szeregu) między etykietami treningu a walidacją i fragmentem kalibracji.
- Foldy: 10 (walidacja co 91 dni, pierwszy trening ≥ 365 dni, okno rozszerzające); fragment kalibracji: ostatnie 20,0% czasu treningu.
- Wybrane parametry kierunku: `{'num_leaves': 63, 'learning_rate': 0.1, 'min_data_in_leaf': 1000}`; kwantyli: `{'num_leaves': 15, 'learning_rate': 0.03, 'min_data_in_leaf': 200}`.

| Fold | Walidacja (UTC)         | Uczenie | Kalibracja | Walidacja | Brier (00:00 UTC) | AUC   | ECE    | Pokrycie q10–q90 |
| ---- | ----------------------- | ------- | ---------- | --------- | ----------------- | ----- | ------ | ---------------- |
| 1    | 2024-01-02 – 2024-04-01 | 127300  | 33680      | 43680     | 0,2496            | 0,552 | 0,0563 | 77,4%            |
| 2    | 2024-04-02 – 2024-07-01 | 162240  | 42420      | 43680     | 0,2530            | 0,532 | 0,0765 | 78,2%            |
| 3    | 2024-07-02 – 2024-09-30 | 197180  | 51160      | 43680     | 0,2541            | 0,475 | 0,0658 | 76,8%            |
| 4    | 2024-10-01 – 2024-12-30 | 232120  | 59900      | 43680     | 0,2521            | 0,489 | 0,0483 | 78,8%            |
| 5    | 2024-12-31 – 2025-03-31 | 267060  | 68640      | 43680     | 0,2509            | 0,522 | 0,0465 | 76,7%            |
| 6    | 2025-04-01 – 2025-06-30 | 302020  | 77360      | 43680     | 0,2497            | 0,530 | 0,0188 | 83,5%            |
| 7    | 2025-07-01 – 2025-09-29 | 336960  | 86100      | 43680     | 0,2561            | 0,476 | 0,0866 | 80,9%            |
| 8    | 2025-09-30 – 2025-12-29 | 371900  | 94840      | 43678     | 0,2538            | 0,465 | 0,0815 | 79,6%            |
| 9    | 2025-12-30 – 2026-03-30 | 406840  | 103578     | 43680     | 0,2481            | 0,530 | 0,0759 | 79,9%            |
| 10   | 2026-03-31 – 2026-06-03 | 441780  | 112318     | 30740     | 0,2497            | 0,535 | 0,0158 | 87,8%            |

Siatka (średnia na walidacji foldów, wszystkie godziny):

| Kombinacja                                                            | log-loss (kierunek) | pinball (7 kwantyli) |
| --------------------------------------------------------------------- | ------------------- | -------------------- |
| `{'num_leaves': 15, 'learning_rate': 0.03, 'min_data_in_leaf': 200}`  | 0,69677             | 0,009331             |
| `{'num_leaves': 15, 'learning_rate': 0.03, 'min_data_in_leaf': 1000}` | 0,69612             | 0,009333             |
| `{'num_leaves': 15, 'learning_rate': 0.1, 'min_data_in_leaf': 200}`   | 0,69608             | 0,009420             |
| `{'num_leaves': 15, 'learning_rate': 0.1, 'min_data_in_leaf': 1000}`  | 0,69573             | 0,009423             |
| `{'num_leaves': 63, 'learning_rate': 0.03, 'min_data_in_leaf': 200}`  | 0,69627             | 0,009401             |
| `{'num_leaves': 63, 'learning_rate': 0.03, 'min_data_in_leaf': 1000}` | 0,69597             | 0,009413             |
| `{'num_leaves': 63, 'learning_rate': 0.1, 'min_data_in_leaf': 200}`   | 0,69592             | 0,009560             |
| `{'num_leaves': 63, 'learning_rate': 0.1, 'min_data_in_leaf': 1000}`  | 0,69567             | 0,009558             |

## 3. Zbiór zamknięty

### 00:00 UTC (metryki główne, prognozy bez nakładania)

| Prognoza                                           | N    | Brier  | log-loss | AUC   | ECE    |
| -------------------------------------------------- | ---- | ------ | -------- | ----- | ------ |
| ml_forecaster (LightGBM + izotoniczna)             | 3640 | 0,2497 | 0,6929   | 0,514 | 0,0169 |
| punkt odniesienia E8: stała 0,5                    | 3640 | 0,2500 | 0,6931   | 0,500 | 0,0253 |
| punkt odniesienia E8: częstość wzrostów w treningu | 3640 | 0,2498 | 0,6927   | 0,500 | 0,0205 |

| Kwantyle                                                 | N    | pinball (7) | pinball (5 z kontraktu) | pokrycie q10–q90 | q05–q95 | q25–q75 | średnia szerokość q10–q90 |
| -------------------------------------------------------- | ---- | ----------- | ----------------------- | ---------------- | ------- | ------- | ------------------------- |
| ml_forecaster (LightGBM + CQR)                           | 3640 | 0,00794     | 0,00850                 | 82,8%            | 91,0%   | 54,3%   | 0,0863                    |
| punkt odniesienia E8: klimatologia (kwantyle z treningu) | 3640 | 0,00825     | 0,00876                 | 83,4%            | 91,6%   | 56,1%   | 0,0900                    |

### wszystkie godziny (prognozy co godzinę nakładają się: efektywna liczba niezależnych prognoz ok. 24 razy mniejsza niż N)

| Prognoza                                           | N     | Brier  | log-loss | AUC   | ECE    |
| -------------------------------------------------- | ----- | ------ | -------- | ----- | ------ |
| ml_forecaster (LightGBM + izotoniczna)             | 86900 | 0,2495 | 0,6923   | 0,512 | 0,0135 |
| punkt odniesienia E8: stała 0,5                    | 86900 | 0,2500 | 0,6931   | 0,500 | 0,0280 |
| punkt odniesienia E8: częstość wzrostów w treningu | 86900 | 0,2498 | 0,6927   | 0,500 | 0,0232 |

| Kwantyle                                                 | N     | pinball (7) | pinball (5 z kontraktu) | pokrycie q10–q90 | q05–q95 | q25–q75 | średnia szerokość q10–q90 |
| -------------------------------------------------------- | ----- | ----------- | ----------------------- | ---------------- | ------- | ------- | ------------------------- |
| ml_forecaster (LightGBM + CQR)                           | 86900 | 0,00797     | 0,00857                 | 82,2%            | 91,5%   | 51,6%   | 0,0867                    |
| punkt odniesienia E8: klimatologia (kwantyle z treningu) | 86900 | 0,00829     | 0,00884                 | 82,8%            | 91,6%   | 54,2%   | 0,0900                    |

- Odsetek prognoz `p_up` > 0,5 (00:00 UTC): 0,4%; zgodność znaku `p_up` − 0,5 i mediany q50: 47,7% (model kierunku i kwantyli są osobne).

## 3a. Porównanie z agentami E7 i punktami odniesienia

Zbiór zamknięty (2026-06-04 00:00 UTC – 2026-12-03 00:00 UTC), prognozy z 00:00 UTC; świece te same co w walk-forward agentów E7 (hash `a7f026698f42a6bf48a52e3a055bed4c1c68f5d38d9a46d79e8aff39a94b4b45`). Metryki z Forecast Ledger E7 (`goatcash.ledger`), na wspólnych (aktyw, dzień) agenta i modelu. Agenci skalibrowani walk-forward E7 (parametry z danych znanych na początku foldu).

| Agent E7        | N    | Brier agenta | Brier modelu | log-loss agenta | log-loss modelu | ECE agenta | ECE modelu | AUC agenta | AUC modelu | pinball agenta | pinball modelu | pokrycie q05–q95 agent / model | pokrycie q25–q75 agent / model |
| --------------- | ---- | ------------ | ------------ | --------------- | --------------- | ---------- | ---------- | ---------- | ---------- | -------------- | -------------- | ------------------------------ | ------------------------------ |
| `baseline_50`   | 3640 | 0,2500       | 0,2497       | 0,6931          | 0,6929          | 0,0253     | 0,0169     | 0,500      | 0,514      | –              | 0,00850        | – / 91,0%                      | – / 54,3%                      |
| `baseline_freq` | 3640 | 0,2497       | 0,2497       | 0,6925          | 0,6929          | 0,0199     | 0,0169     | 0,513      | 0,514      | –              | 0,00850        | – / 91,0%                      | – / 54,3%                      |
| `historical`    | 3640 | 0,2584       | 0,2497       | 0,7114          | 0,6929          | 0,0672     | 0,0169     | 0,506      | 0,514      | 0,00879        | 0,00850        | 86,0% / 91,0%                  | 49,1% / 54,3%                  |
| `regime`        | 3640 | 0,2498       | 0,2497       | 0,6927          | 0,6929          | 0,0152     | 0,0169     | 0,470      | 0,514      | –              | 0,00850        | – / 91,0%                      | – / 54,3%                      |
| `risk`          | 3640 | –            | 0,2497       | –               | 0,6929          | –          | 0,0169     | –          | 0,514      | 0,00854        | 0,00850        | 89,3% / 91,0%                  | 51,8% / 54,3%                  |
| `trend`         | 3640 | 0,2500       | 0,2497       | 0,6931          | 0,6929          | 0,0218     | 0,0169     | 0,510      | 0,514      | –              | 0,00850        | – / 91,0%                      | – / 54,3%                      |

Wnioski (Brier, niższy = lepszy; przewaga od różnicy 0,001, bez testu istotności w ścieżce pracy):

- `baseline_50`: **brak przewagi modelu**: różnica 0,0003 poniżej progu 0,001 (0,2497 vs 0,2500, N = 3640).
- `baseline_freq`: **brak przewagi modelu** (0,2497 vs 0,2497, N = 3640).
- `historical`: model lepszy o 0,0087 (N = 3640).
- `regime`: **brak przewagi modelu**: różnica 0,0000 poniżej progu 0,001 (0,2497 vs 0,2498, N = 3640).
- `risk`: brak `p_up` (tylko kwantyle), porównanie pinball.
- `trend`: **brak przewagi modelu**: różnica 0,0002 poniżej progu 0,001 (0,2497 vs 0,2500, N = 3640).

## 4. Kalibracja

Koszyki ECE na zbiorze zamkniętym (00:00 UTC):

| Koszyk p   | N    | średnie p | częstość wzrostów |
| ---------- | ---- | --------- | ----------------- |
| [0,4; 0,5) | 3626 | 0,459     | 0,475             |
| [0,5; 0,6) | 11   | 0,513     | 0,636             |
| [0,8; 0,9) | 2    | 0,831     | 0,000             |
| [0,9; 1,0] | 1    | 0,910     | 0,000             |

ECE połączonych prognoz poza próbą (walidacja foldów i zbiór zamknięty, 00:00 UTC, N = 21320): 0,0327; status agenta: nie eksperymentalny (ECE > 0,05 = eksperymentalny, jak w E7).

## 5. Wnioski

- Kierunek: **brak przewagi** nad punktem odniesienia (różnica 0,0000 poniżej progu 0,001): Brier modelu 0,2497, najlepszy punkt odniesienia E8 0,2498. Wynik raportowany uczciwie; w fuzji (E9) agent bez przewagi nad punktem odniesienia dostaje wagę 0.
- Kalibracja: ECE połączonych prognoz poza próbą (foldy walk-forward i zbiór zamknięty, 00:00 UTC, N = 21320) 0,0327 ≤ 0,05 (reguła jak w E7); ECE na samym zbiorze zamkniętym 0,0169.
- Pokrycie q10–q90: 82,8% (w celu 75,0%–85,0%; nominalnie 80%).
- Kwantyle: pinball modelu 0,00794 niższy od klimatologii (0,00825).

## 6. Ograniczenia

- Punkty odniesienia E8 w sekcji 3 (stała 0,5, częstość wzrostów, klimatologia) są dodatkowe; porównanie z `baseline_50`, `baseline_freq` i agentami E7 na tych samych świecach i dniach: sekcja 3a (raport z `--compare-e7`).
- Etykiety godzinowe nakładają się (24 h): metryki główne na 00:00 UTC; korekta conformal zakłada wymienność danych, której szereg czasowy nie spełnia, więc pokrycie na zbiorze zamkniętym może odbiegać od nominalnego.
- Bez testu istotności różnic (Diebold-Mariano: ścieżka produktu); model oceniany na zbiorze zamkniętym jest uczony raz, na danych rozwojowych, bez retreningu w jego trakcie.
- Artefakt agenta `ml_forecaster` to inny model: te same wybrane parametry, ale uczony ponownie na wszystkich wierszach z etykietą znaną w `until` (także z okresu zbioru zamkniętego), z własnym fragmentem kalibracji na końcu historii. Metryki z sekcji 3 i 4 dotyczą modelu rozwojowego; kalibracja artefaktu nie ma oceny poza próbą (sprawdzi ją dopiero Ledger na prognozach na żywo).

Czas obliczeń: final_s 61,8 s, walk_forward_s 1729,8 s.

Artefakt `ml_forecaster`: `abd4ae06f92a38d3`, SHA-256 manifestu `abd4ae06f92a38d3fec2ff9a57fb0d4bca2e640732c5a12b388474650c2049b5`.

Przypięcie (`agents/config/ml_forecaster.json`, tylko po przeglądzie raportu):

```json
{
  "artifact_id": "abd4ae06f92a38d3",
  "manifest_sha256": "abd4ae06f92a38d3fec2ff9a57fb0d4bca2e640732c5a12b388474650c2049b5",
  "experimental": false
}
```

## Komentarz do wyników (03.12.2026)

- **Kierunek 24 h: brak przewagi.** Na zbiorze zamkniętym (00:00 UTC, N = 3640) Brier modelu
  0,2497 wobec 0,2500 stałej 0,5 i 0,2498 częstości wzrostów; AUC 0,514 (na wszystkich
  godzinach 0,512). Różnice poniżej progu 0,001 raport nazywa „bez różnicy” (bez testu
  istotności w ścieżce pracy). Wynik zgodny z E7 i z poprzednim przebiegiem: ani agenci, ani
  model nie biją prostych punktów odniesienia w kierunku 24 h na tych danych. Jedyna
  przewaga w Brierze: nad `historical` (0,0087), który sam jest gorszy od punktów odniesienia.
  W fuzji (E9) agent bez przewagi dostaje wagę 0.
- **Model kierunku jest prawie stały.** 99,6% prognoz `p_up` ≤ 0,5; 3626 z 3640 w koszyku
  [0,4; 0,5) ze średnim p 0,459 przy częstości wzrostów 0,475 w tym koszyku (sekcja 4).
  Kalibracja izotoniczna spłaszczyła sygnał do okolic częstości z fragmentu kalibracji;
  dobra kalibracja wynika tu z braku rozróżniania, a nie z trafności.
- **Status: nie eksperymentalny według reguły E7, z zastrzeżeniem.** ECE połączonych
  prognoz poza próbą (walidacja 10 foldów i zbiór zamknięty, 00:00 UTC, N = 21 320) 0,0327
  ≤ 0,05 (reguła jak w E7, decyzja właściciela 03.12.2026). W 6 z 10 foldów ECE przekracza
  0,05 (0,0563–0,0866): w połączonej próbie błędy kalibracji z różnych okresów częściowo się
  znoszą, więc reguła E7 jest łagodniejsza niż ocena foldów osobno. Przypięcie ma
  `experimental: false`, jak wyliczył kod; zastrzeżenie zapisane w `docs/gates/G8p.md`.
- **Kwantyle: niewielka przewaga nad klimatologią.** Pinball 0,00794 wobec 0,00825 (−3,8%),
  przedział q10–q90 węższy (0,0863 wobec 0,0900) przy pokryciu 82,8% (w celu 75–85%,
  nominalnie 80%); q05–q95 91,0% (nominalnie 90%), q25–q75 54,3% (nominalnie 50%). Na tle
  agentów E7: pinball modelu (5 kwantyli kontraktu) 0,00850 wobec 0,00854 `risk` i 0,00879
  `historical`. Pokrycie z zastrzeżeniem: CQR zakłada wymienność, której szereg czasowy nie
  spełnia (sekcja 6).
- **Stabilność w czasie.** AUC foldów od 0,465 do 0,552, ECE foldów od 0,016 do 0,087,
  pokrycie q10–q90 od 76,7% do 87,8%: zależność od okresu rynku większa niż różnice między
  kombinacjami siatki (log-loss 0,6957–0,6968). Foldy 1–9 są identyczne jak w przebiegu
  z 02.12.2026 (te same dane i kod modelu); fold 10 i zbiór zamknięty przesunięte o dobę.
- **Publikowany model to nie model oceniany:** artefakt `abd4ae06f92a38d3` ma te same
  parametry, ale jest uczony ponownie na wszystkich danych (także z okresu zbioru
  zamkniętego); kalibrację artefaktu sprawdzi Ledger na prognozach na żywo.
- **Ograniczenia:** jak w sekcji 6 raportu; dodatkowo jeden seed, jedna granica danych
  i 20 par.

## Poprzedni przebieg (02.12.2026)

Przebieg `ml-report.yml` 46952483165 na commicie `6946cf4` (przed poprawkami audytu E8),
dane do 2026-12-02: wyniki prawie takie same (Brier 0,2498, AUC 0,527, ECE zbioru
zamkniętego 0,0199, pinball 0,00796 wobec 0,00828, pokrycie q10–q90 82,8%), artefakt
`200e2fe1ac3240eb`, zainstalowany na staging 02.12.2026 (`ml-model.yml` 46977269556)
i przypięty z `experimental: true` do czasu tego przebiegu (ECE połączonej próby nie było
liczone; decyzja 03.12.2026). Pełny tekst tamtego raportu: historia tego pliku w git
(`git show 6a09523:docs/praca/raport-ml-24h.md`).
