# Raport walk-forward modelu ML, horyzont 24 h (E8, G8p)

**Stan: ✅ wyniki z przebiegu `ml-report.yml` 46952483165 na `main`** (commit `6946cf4`,
02.12.2026; dowód G8p: `docs/gates/G8p.passed.json`). Poniżej raport z joba `ml-report`
przepisany bez zmian z logu przebiegu (ten sam tekst co zakładka Summary i `raport.md`
w artefakcie przebiegu `ml-report`); na końcu komentarz z interpretacją. Metody:
`docs/praca/metody.md`, sekcja 5; bramka: `docs/gates/G8p.md`.

Uwaga: przed raportem job wypisał tylko postęp (686 398 wierszy, 10 foldów, ok. 49 min
walk-forward na 4 wątkach i 104 s modeli końcowych, potem walk-forward agentów E7 na tych
samych świecach). Eksport świec (job `dane`): 14 770 928 B, SHA-256 pliku Parquet
`6b60596a3119bb9d4961c7f8f07ecc6c729eef34b9d0f809113b209005214d21` (ten sam po stronie
serwera i runnera).

- Przebieg: ml-report 46952483165; commit: `6946cf4641262f0e72158b776d958108eb234ed3`.
- Granica danych (`until`): 2026-12-02 00:00 UTC; wszystkie chwile w UTC.
- Seed: 20261201; wątki LightGBM: 4.

## 1. Dane

- Pary (20): AAVE/USDT, ADA/USDT, APT/USDT, ATOM/USDT, AVAX/USDT, BCH/USDT, BTC/USDT, DOGE/USDT, DOT/USDT, ETC/USDT, ETH/USDT, FIL/USDT, LINK/USDT, LTC/USDT, NEAR/USDT, SOL/USDT, TRX/USDT, UNI/USDT, XLM/USDT, XRP/USDT.
- Wiersze z etykietą: 686398 (od 2023-01-01 01:00 UTC do 2026-12-01 00:00 UTC); rozwojowe: 599038, zbiór zamknięty: 86900.
- Odsetek wzrostów (y = 1): 49,2%.
- Hash świec (SHA-256, definicja jak `data_hash` E7): `57b53c63d29759b5bcb54552c933eb19e40d5c3c9838d206e4cc5b07be09104d`.
- Hash zbioru (cechy, etykiety, definicje): `251c76d9d773795a56155d7434631bb79de8a6756d7f5ddee84e55d338552245`.
- Wersja `fs-1p`: `66ce07b92a443614`; cechy w modelu (19): ret_log_1h, ret_log_4h, ret_log_24h, ret_log_168h, vol_realized_24h, vol_parkinson_24h, atr_14_rel, rsi_14, macd_rel, macd_hist_rel, adx_14, ema_20_dist, ema_50_slope_24h, bb_pctb_20, bb_width_20, zscore_close_168h, donchian_pos_168h, volume_rel_168h, corr_btc_168h.
- Cechy odrzucone przez strażnika wycieku: brak.

## 2. Walidacja walk-forward

- Zbiór zamknięty od 2026-06-03 00:00 UTC (ostatnie 182 dni); nie bierze udziału w wyborze.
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
| 10   | 2026-03-31 – 2026-06-02 | 441780  | 112318     | 30260     | 0,2497            | 0,537 | 0,0171 | 87,7%            |

Siatka (średnia na walidacji foldów, wszystkie godziny):

| Kombinacja                                                            | log-loss (kierunek) | pinball (7 kwantyli) |
| --------------------------------------------------------------------- | ------------------- | -------------------- |
| `{'num_leaves': 15, 'learning_rate': 0.03, 'min_data_in_leaf': 200}`  | 0,69681             | 0,009321             |
| `{'num_leaves': 15, 'learning_rate': 0.03, 'min_data_in_leaf': 1000}` | 0,69616             | 0,009324             |
| `{'num_leaves': 15, 'learning_rate': 0.1, 'min_data_in_leaf': 200}`   | 0,69613             | 0,009410             |
| `{'num_leaves': 15, 'learning_rate': 0.1, 'min_data_in_leaf': 1000}`  | 0,69578             | 0,009413             |
| `{'num_leaves': 63, 'learning_rate': 0.03, 'min_data_in_leaf': 200}`  | 0,69632             | 0,009391             |
| `{'num_leaves': 63, 'learning_rate': 0.03, 'min_data_in_leaf': 1000}` | 0,69602             | 0,009404             |
| `{'num_leaves': 63, 'learning_rate': 0.1, 'min_data_in_leaf': 200}`   | 0,69598             | 0,009551             |
| `{'num_leaves': 63, 'learning_rate': 0.1, 'min_data_in_leaf': 1000}`  | 0,69574             | 0,009548             |

## 3. Zbiór zamknięty

### 00:00 UTC (metryki główne, prognozy bez nakładania)

| Prognoza                                           | N    | Brier  | log-loss | AUC   | ECE    |
| -------------------------------------------------- | ---- | ------ | -------- | ----- | ------ |
| ml_forecaster (LightGBM + izotoniczna)             | 3640 | 0,2498 | 0,6931   | 0,527 | 0,0199 |
| punkt odniesienia E8: stała 0,5                    | 3640 | 0,2500 | 0,6931   | 0,500 | 0,0236 |
| punkt odniesienia E8: częstość wzrostów w treningu | 3640 | 0,2498 | 0,6927   | 0,500 | 0,0184 |

| Kwantyle                                                 | N    | pinball (7) | pinball (5 z kontraktu) | pokrycie q10–q90 | q05–q95 | q25–q75 | średnia szerokość q10–q90 |
| -------------------------------------------------------- | ---- | ----------- | ----------------------- | ---------------- | ------- | ------- | ------------------------- |
| ml_forecaster (LightGBM + CQR)                           | 3640 | 0,00796     | 0,00853                 | 82,8%            | 91,0%   | 54,2%   | 0,0868                    |
| punkt odniesienia E8: klimatologia (kwantyle z treningu) | 3640 | 0,00828     | 0,00878                 | 83,3%            | 91,5%   | 56,1%   | 0,0901                    |

### wszystkie godziny (prognozy co godzinę nakładają się: efektywna liczba niezależnych prognoz ok. 24 razy mniejsza niż N)

| Prognoza                                           | N     | Brier  | log-loss | AUC   | ECE    |
| -------------------------------------------------- | ----- | ------ | -------- | ----- | ------ |
| ml_forecaster (LightGBM + izotoniczna)             | 86900 | 0,2495 | 0,6924   | 0,511 | 0,0143 |
| punkt odniesienia E8: stała 0,5                    | 86900 | 0,2500 | 0,6931   | 0,500 | 0,0284 |
| punkt odniesienia E8: częstość wzrostów w treningu | 86900 | 0,2497 | 0,6926   | 0,500 | 0,0232 |

| Kwantyle                                                 | N     | pinball (7) | pinball (5 z kontraktu) | pokrycie q10–q90 | q05–q95 | q25–q75 | średnia szerokość q10–q90 |
| -------------------------------------------------------- | ----- | ----------- | ----------------------- | ---------------- | ------- | ------- | ------------------------- |
| ml_forecaster (LightGBM + CQR)                           | 86900 | 0,00803     | 0,00864                 | 82,1%            | 91,3%   | 51,4%   | 0,0871                    |
| punkt odniesienia E8: klimatologia (kwantyle z treningu) | 86900 | 0,00836     | 0,00891                 | 82,6%            | 91,4%   | 54,0%   | 0,0901                    |

- Odsetek prognoz `p_up` > 0,5 (00:00 UTC): 0,2%; zgodność znaku `p_up` − 0,5 i mediany q50: 47,9% (model kierunku i kwantyli są osobne).

## 3a. Porównanie z agentami E7 i punktami odniesienia

Zbiór zamknięty (2026-06-03 00:00 UTC – 2026-12-02 00:00 UTC), prognozy z 00:00 UTC; świece te same co w walk-forward agentów E7 (hash `57b53c63d29759b5bcb54552c933eb19e40d5c3c9838d206e4cc5b07be09104d`). Metryki z Forecast Ledger E7 (`goatcash.ledger`), na wspólnych (aktyw, dzień) agenta i modelu. Agenci skalibrowani walk-forward E7 (parametry z danych znanych na początku foldu).

| Agent E7        | N    | Brier agenta | Brier modelu | log-loss agenta | log-loss modelu | ECE agenta | ECE modelu | AUC agenta | AUC modelu | pinball agenta | pinball modelu | pokrycie q05–q95 agent / model | pokrycie q25–q75 agent / model |
| --------------- | ---- | ------------ | ------------ | --------------- | --------------- | ---------- | ---------- | ---------- | ---------- | -------------- | -------------- | ------------------------------ | ------------------------------ |
| `baseline_50`   | 3640 | 0,2500       | 0,2498       | 0,6931          | 0,6931          | 0,0236     | 0,0199     | 0,500      | 0,527      | –              | 0,00853        | – / 91,0%                      | – / 54,2%                      |
| `baseline_freq` | 3640 | 0,2497       | 0,2498       | 0,6926          | 0,6931          | 0,0183     | 0,0199     | 0,512      | 0,527      | –              | 0,00853        | – / 91,0%                      | – / 54,2%                      |
| `historical`    | 3640 | 0,2584       | 0,2498       | 0,7114          | 0,6931          | 0,0673     | 0,0199     | 0,506      | 0,527      | 0,00881        | 0,00853        | 86,0% / 91,0%                  | 49,1% / 54,2%                  |
| `regime`        | 3640 | 0,2498       | 0,2498       | 0,6927          | 0,6931          | 0,0136     | 0,0199     | 0,472      | 0,527      | –              | 0,00853        | – / 91,0%                      | – / 54,2%                      |
| `risk`          | 3640 | –            | 0,2498       | –               | 0,6931          | –          | 0,0199     | –          | 0,527      | 0,00857        | 0,00853        | 89,3% / 91,0%                  | 51,7% / 54,2%                  |
| `trend`         | 3640 | 0,2500       | 0,2498       | 0,6932          | 0,6931          | 0,0203     | 0,0199     | 0,509      | 0,527      | –              | 0,00853        | – / 91,0%                      | – / 54,2%                      |

Wnioski (Brier, niższy = lepszy; bez testu istotności w ścieżce pracy):

- `baseline_50`: model lepszy o 0,0002 (N = 3640).
- `baseline_freq`: **brak przewagi modelu** (0,2498 vs 0,2497, N = 3640).
- `historical`: model lepszy o 0,0086 (N = 3640).
- `regime`: **brak przewagi modelu** (0,2498 vs 0,2498, N = 3640).
- `risk`: brak `p_up` (tylko kwantyle), porównanie pinball.
- `trend`: model lepszy o 0,0002 (N = 3640).

## 4. Kalibracja

Koszyki ECE na zbiorze zamkniętym (00:00 UTC):

| Koszyk p   | N    | średnie p | częstość wzrostów |
| ---------- | ---- | --------- | ----------------- |
| [0,4; 0,5) | 3633 | 0,457     | 0,476             |
| [0,6; 0,7) | 4    | 0,619     | 0,750             |
| [0,8; 0,9) | 2    | 0,814     | 0,000             |
| [0,9; 1,0] | 1    | 0,935     | 0,000             |

## 5. Wnioski

- Kierunek: **brak przewagi** nad punktem odniesienia: Brier modelu 0,2498, najlepszy punkt odniesienia E8 0,2498. Wynik raportowany uczciwie; w fuzji (E9) agent gorszy od punktu odniesienia dostaje wagę 0.
- Kalibracja: ECE 0,0199 ≤ 0,05.
- Pokrycie q10–q90: 82,8% (w celu 75,0%–85,0%; nominalnie 80%).
- Kwantyle: pinball modelu 0,00796 niższy od klimatologii (0,00828).

## 6. Ograniczenia

- Punkty odniesienia E8 w sekcji 3 (stała 0,5, częstość wzrostów, klimatologia) są dodatkowe; porównanie z `baseline_50`, `baseline_freq` i agentami E7 na tych samych świecach i dniach: sekcja 3a (raport z `--compare-e7`).
- Etykiety godzinowe nakładają się (24 h): metryki główne na 00:00 UTC; korekta conformal zakłada wymienność danych, której szereg czasowy nie spełnia, więc pokrycie na zbiorze zamkniętym może odbiegać od nominalnego.
- Bez testu istotności różnic (Diebold-Mariano: ścieżka produktu) i bez retreningu w czasie zbioru zamkniętego (model uczony raz, na danych rozwojowych).

Czas obliczeń: final_s 103,8 s, walk_forward_s 2920,7 s.

Artefakt `ml_forecaster`: `200e2fe1ac3240eb` (manifest w artefakcie).

## Komentarz do wyników (02.12.2026)

- **Kierunek 24 h: brak przewagi.** Na zbiorze zamkniętym (00:00 UTC, N = 3640) Brier modelu
  0,2498 wobec 0,2500 stałej 0,5 i 0,2498 częstości wzrostów; AUC 0,527 (na wszystkich
  godzinach 0,511). Różnice rzędu 1e-4 są w granicach szumu (bez testu istotności w ścieżce
  pracy). Wynik zgodny z E7: żaden agent ani model nie bije prostych punktów odniesienia
  w kierunku 24 h na tych danych. W fuzji (E9) agent bez przewagi dostaje wagę 0.
- **Model kierunku jest prawie stały.** 99,8% prognoz `p_up` ≤ 0,5; 3633 z 3640 w koszyku
  [0,4; 0,5) ze średnim p 0,457 przy częstości wzrostów 0,476 w tym koszyku (sekcja 4);
  kalibracja izotoniczna spłaszczyła sygnał do okolic częstości z fragmentu kalibracji.
  ECE zbioru zamkniętego 0,0199, ale dobra kalibracja wynika tu z braku rozróżniania, a nie
  z trafności, a w 6 z 10 foldów ECE przekracza 0,05 (sekcja 2). Status agenta: patrz
  „Uzupełnienie po audycie” niżej (eksperymentalny).
- **Kwantyle: niewielka przewaga nad klimatologią.** Pinball 0,00796 wobec 0,00828 (−3,9%),
  przedział q10–q90 węższy (0,0868 wobec 0,0901) przy pokryciu 82,8% (w celu 75–85%,
  nominalnie 80%); q05–q95 91,0% (nominalnie 90%), q25–q75 54,2% (nominalnie 50%). Na tle
  agentów E7: pinball modelu niższy niż `historical` (0,00881) i `risk` (0,00857).
- **Stabilność w czasie.** AUC foldów od 0,465 do 0,552, ECE foldów od 0,017 do 0,087,
  pokrycie q10–q90 od 76,7% do 87,7%: zależność od okresu rynku większa niż różnice między
  kombinacjami siatki (log-loss 0,6957–0,6968).
- **Ograniczenia:** jak w sekcji 6 raportu; dodatkowo jeden przebieg (jeden seed, jedna
  granica danych) i 20 par.

## Uzupełnienie po audycie E8 (03.12.2026)

Raport wyżej (sekcje 1–6 i 3a) jest wynikiem przebiegu 46952483165 bez zmian. Niezależny
audyt (`docs/recenzje/E8-audyt.md`) i decyzje właściciela 03.12.2026 (`docs/gates/G8p.md`,
sekcja „Audyt E8”) zmieniają jego odczyt w trzech miejscach:

- **Status agenta: eksperymentalny.** Wniosek „ECE 0,0199 ≤ 0,05” w sekcji 5 dotyczy samego
  zbioru zamkniętego. E7 ocenia status na wszystkich prognozach walk-forward, a ECE modelu
  przekracza 0,05 w 6 z 10 foldów (0,0563, 0,0765, 0,0658, 0,0866, 0,0815, 0,0759); ECE
  połączonej próby dla tego przebiegu nie jest znane (kod raportu liczy je od audytu).
  Przypięcie ma `experimental: true`.
- **Przewaga w sekcji 3a:** „model lepszy o 0,0002” wobec `baseline_50` i `trend` to według
  reguły dodanej po audycie (próg 0,001, bez testu istotności) „bez różnicy”; przewaga nad
  `historical` (0,0086) zostaje.
- **Publikowany model to nie model z tego raportu:** artefakt `200e2fe1ac3240eb` ma te same
  parametry, ale jest uczony ponownie na wszystkich danych (także z okresu zbioru
  zamkniętego). Liczby z sekcji 3 i 4 dotyczą modelu rozwojowego; kalibrację artefaktu
  sprawdzi dopiero Ledger na prognozach na żywo.
