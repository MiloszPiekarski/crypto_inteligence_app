# Modele AI/ML do prognozy stóp zwrotu i kierunku krypto (horyzont 1–7 dni), stan 2024–2026

Notatki badawcze, stan na 16.12.2026. Oznaczenia: **[autorzy]** = twierdzenie tylko autorów modelu,
**[niezależne]** = ewaluacja przez osoby trzecie, **[nierecenzowane]** = repozytorium, blog albo przegląd automatyczny.
Uwaga ogólna: większość prac z 2026 r. to preprinty arXiv (bez recenzji czasopisma).

## 1. Modele fundamentowe szeregów czasowych (Chronos/-Bolt/-2, TimesFM 2.5/3, Moirai 2, TiRex/-2, Toto/2, Sundial, Time-MoE, Lag-Llama) na danych finansowych

### Takeaway

Niezależne ewaluacje 2025–2026 są zgodne: modele fundamentowe ogólnego przeznaczenia, użyte zero-shot na **stopach zwrotu** (nie cenach), praktycznie nie pokonują prognozy „zero zwrotu / brak zmiany”, mają ujemne R² poza próbą i trafność kierunku ~50–51%; przewagi w rankingach są rzędu 10⁻³ i rzadko istotne statystycznie. Pomaga dopiero pretrening na danych finansowych (z ochroną przed przeciekiem), a i tak modele drzewiaste (CatBoost) pozostają najmocniejszym punktem odniesienia na R².

### Cited Findings

- **Rahimikia i in., „Re(Visiting) Time Series Foundation Models in Finance” (arXiv 2511.18578, XI 2025) [niezależne]:** dzienne nadwyżkowe stopy zwrotu 1990–2023, 94 kraje, ~2 mld obserwacji; test poza próbą 2001–2023 z oknem rozszerzanym; >18 mln obserwacji dla USA (~10 000 spółek); okna 5/21/252/512 dni, modele jednowymiarowe; benchmarki: OLS/Lasso/Ridge/EN/PCR, XGBoost/CatBoost/LightGBM, sieci NN — [arXiv](https://arxiv.org/html/2511.18578v1)
  - Benchmarki USA: średnie R² OLS −0,47%, CatBoost −0,10%; CatBoost (okno 512): R² −0,03%, trafność kierunku 51,16%, F1 0,49; Sharpe do 6,79 (bez kosztów transakcyjnych, portfel long-short) — [arXiv](https://arxiv.org/html/2511.18578v1)
  - Zero-shot: Chronos-large (okno 512) R² −1,37%, trafność nieco >51%; TimesFM-500M R² −2,80%, trafność <50%; long-short: Chronos-large 20,17% rocznie, TimesFM −1,47% — [arXiv](https://arxiv.org/html/2511.18578v1)
  - Dostrajanie (fine-tuning): „ograniczone zyski”, większość dostrojonych modeli się pogarsza (wyjątek Chronos-large, ale bez korzyści ekonomicznej) — [arXiv](https://arxiv.org/html/2511.18578v1)
  - Pretrening od zera na danych finansowych: Chronos-small R² (okno 512) z −1,27% do −0,59%, 36,84% rocznie, Sharpe 5,42; z danymi globalnymi + czynnikami + augmentacją syntetyczną: trafność kierunku 51,74% vs 51,16% CatBoost; Sharpe 6,78 vs 6,46 (CatBoost) — nadal gorsze od benchmarków na R², ale porównywalne lub lepsze portfelowo — [arXiv](https://arxiv.org/html/2511.18578v1)
  - Wniosek autorów: „Off-the-shelf TSFMs perform poorly”; potrzebny pretrening natywnie finansowy; modele zespołowe (drzewa) najpewniejszym benchmarkiem; 12 innych architektur TSFM dało podobne wyniki zero-shot — [arXiv](https://arxiv.org/html/2511.18578v1)
- **Noguer i Alonso, Franklin, „Pretrained TSFMs for Financial Return Forecasting” (arXiv 2606.27100, VI 2026) [niezależne]:** TimesFM-2.5, Moirai-2.0, Chronos, Chronos-2, TimeGPT zero-shot vs NBEATS/NHITS/PatchTST/iTransformer/KAN trenowane per spółka; 5 akcji USA (AAPL, AMZN, GOOG, JPM, META), dane dzienne 2014–02.2026, test od 22.08.2024, horyzont 20 dni, kontekst 512, 10 okien rolling-origin — [arXiv](https://arxiv.org/html/2606.27100)
  - TSFM wygrały 8/10 porównań (najlepsze średnie rangi: Moirai-2.0 i TimesFM-2.5), ale skill score względem błądzenia losowego rzędu 10⁻³; test Dieboldа–Mariano (HLN) istotny tylko w 2 przypadkach (Chronos/AMZN, Moirai-2.0/GOOG) — [arXiv](https://arxiv.org/html/2606.27100)
  - Wniosek autorów: TSFM to dobre „priory” przy małej ilości danych, nie źródło alfy; wysoka pozycja w rankingu ≠ ekonomicznie istotna przewidywalność — [arXiv](https://arxiv.org/html/2606.27100)
- **Upadhyay, „Do TSFMs Forecast Index-Futures Returns? A Preregistered Evaluation” (arXiv 2611.12141, XI 2026) [niezależne, preregistrowane]:** Chronos-Bolt, Chronos-2, TimesFM 2.5, Moirai 2.0, TiRex (+ Kronos osobno), kontrakty NQ i ES, horyzonty 5–120 min — [arXiv](https://arxiv.org/abs/2611.12141)
  - Na ślepym zbiorze testowym 0 ze 160 komórek (model × reprezentacja × horyzont × rynek) nie pokonało prognozy „brak zmiany”; test SPA Hansena p = 1,000; retrospektywnie 0/120 — [arXiv](https://arxiv.org/abs/2611.12141)
  - Zmiana reprezentacji wejścia (ceny, log-zwroty, zwroty standaryzowane zmiennością, zegar wolumenowy) zmienia skalę, nie trafność; prosta regresja grzbietowa radzi sobie tak samo; korelacja poziomów cen >0,9996 jest myląca; RankIC +0,35 odtwarza trywialna reguła powrotu do średniej (~95% wartości pod hipotezą zerową) — [arXiv](https://arxiv.org/abs/2611.12141)
  - Test „zasadzonego sygnału”: modele odzyskują część silnego sygnału przy 5 min, słabiej przy 30 min — wykrywają tylko silny, krótki sygnał — [arXiv](https://arxiv.org/abs/2611.12141)
- **Godzinowy Bitcoin, „From Forecast Error to Trading Outcomes…” (arXiv 2612.03609, XII 2026) [niezależne]:** 45 zamrożonych strumieni prognoz z 7 rodzin modeli, kalibracja 2017, test 65 646 godzin 2018–2025, wykonanie z opóźnieniem 1 min, koszt 10 pb — [arXiv](https://arxiv.org/abs/2612.03609)
  - Każda rodzina ma większy MAE (H1) niż „cena bez zmian”; wszystkie 7 procedur traci po kosztach (od ok. −47% do −6,8% skumulowanie) przy buy-and-hold BTC ≈ +918,6%; gotówka i prosta reguła odwrócenia (reversal) wypadają lepiej niż konta modelowe; przedziały bootstrapowe vs buy-and-hold obejmują zero — [arXiv](https://arxiv.org/abs/2612.03609)
  - (Strona abstraktu nie wymienia nazw modeli; z wyników wyszukiwania wynika, że bibliografia cytuje Chronos, Chronos-2 i TiRex — [arXiv PDF](https://arxiv.org/pdf/2612.03609))
- **Repozytorium tsfm-financial-forecasting [nierecenzowane]:** dostrajanie TimesFM, Chronos, Toto, Sundial, Lag-Llama na stopach zwrotu; wg opisu żaden model nie pokonuje prognozy 0% na MASE, Chronos-2 praktycznie remisuje z zerem — [GitHub](https://github.com/jasperlitty/tsfm-financial-forecasting)
- **Ogólne benchmarki (kontekst, nie finanse):** zestawienie GIFT-Eval (MASE) 2026: TimesFM 3.0 0,667, Granite PatchTST-FM r2 0,685, Toto 2.0 2.5B 0,696, TiRex-2 0,697, Chronos-2 0,698, TimesFM 2.5 0,705, TiRex 0,716, Moirai 2.0 small 0,728, Sundial base 0,750; Lag-Llama 1,228 (gorzej niż Seasonal Naive, oznaczony za przeciek danych testowych) — [presenc.ai (wtórne)](https://presenc.ai/research/best-open-weight-time-series-models-2026)
  - Ewaluacja kalibracji zero-shot (arXiv 2609.25788): TimesFM i Moirai często prowadzą w sMAPE, ale są zbyt pewne siebie na długich horyzontach; Chronos i TiRex dają lepiej skalibrowaną niepewność — [arXiv (via wyszukiwanie)](https://arxiv.org/html/2609.25788)
- **Przeciek / kontaminacja pretreningu:** Rahimikia i in. wprost wskazują, że publiczne modele mogą mieć look-ahead bias, jeśli dane pretreningowe nakładają się na okres testowy; dlatego co roku pretrenują własne modele tylko na danych dostępnych do danego roku — [arXiv](https://arxiv.org/html/2511.18578v1)
  - Chronos-2: dane treningowe to podzbiór Chronos Datasets (bez części testowych nakładających się z GIFT-Eval), podzbiór GIFT-Eval Pretrain i dane syntetyczne; karta modelu nie wymienia danych finansowych ani dat odcięcia — [Hugging Face](https://huggingface.co/amazon/chronos-2)
  - Lag-Llama oznaczony na liście GIFT-Eval za przeciek danych testowych — [presenc.ai](https://presenc.ai/research/best-open-weight-time-series-models-2026)

### Inferences

- Dla horyzontu 1–7 dni na kryptowalutach nie ma dowodu, że jakikolwiek ogólny TSFM zero-shot daje przewagę kierunkową nad „zero zwrotu”/momentum; wszystkie mocne niezależne badania (akcje dzienne, kontrakty śróddzienne, BTC godzinowy) dają wynik zerowy lub ujemny po kosztach. Oczekiwanie trafności kierunku ≥ 60% z TSFM na samych cenach nie ma oparcia w literaturze.
- TSFM mogą być użyteczne jako (a) prognoza zmienności/przedziałów (lepsza kalibracja Chronos/TiRex), (b) cecha wejściowa do GBDT, (c) „prior” przy krótkiej historii nowego aktywa — nie jako samodzielne źródło sygnału kup/sprzedaj.
- Ryzyko kontaminacji: dla publicznych checkpointów (Chronos, TimesFM, Moirai, Toto) nie znamy dokładnie, czy i do kiedy w pretreningu były szeregi finansowe/krypto; uczciwy test powinien zaczynać okres testowy po dacie wydania modelu (np. dla Chronos-2 po X 2025, TimesFM 2.5 po IX 2025).

### Gaps

- Nie znalazłem niezależnej ewaluacji TSFM na **dziennych** stopach zwrotu kryptowalut przy horyzoncie 1–7 dni (tylko BTC godzinowy i akcje/futures).
- Nie znalazłem informacji o „Chronos-3” — w źródłach występują Chronos, Chronos-Bolt, Chronos-2; prawdopodobnie nie istnieje (stan XII 2026), ale nie potwierdzono wprost.
- Brak źródła o składzie danych pretreningowych Moirai 2 / Toto 2 / TimesFM 2.5 pod kątem szeregów finansowych i dat odcięcia.
- Time-MoE: brak niezależnych wyników finansowych poza tym, że Kronos porównuje się do Time-MoE base (patrz sekcja 5).
- Pełny tekst arXiv 2611.12141 i 2612.03609 nie został przeczytany (tylko abstrakty) — szczegóły (np. które modele w BTC) niezweryfikowane.

## 2. Modele tabelaryczne: LightGBM/XGBoost/CatBoost vs TabPFN v2/2.5 (i nowsze) w finansach; licencja i dostęp TabPFN

### Takeaway

GBDT (LightGBM/CatBoost/XGBoost) pozostaje najmocniejszym i najpewniejszym punktem odniesienia w finansowych zadaniach predykcji zwrotów i w konkursach krypto; dla TabPFN nie znalazłem żadnego badania na stopach zwrotu. Potwierdzone: wagi TabPFN-2.5+ wymagają konta Prior Labs, akceptacji licencji i klucza API (`TABPFN_TOKEN`), a licencja wag 2.5 jest niekomercyjna/nieprodukcyjna; najnowszy TabPFN-4 jest tylko przez API.

### Cited Findings

- W badaniu Rahimikia i in. CatBoost jest najlepszym benchmarkiem na R² (−0,03% przy oknie 512; trafność 51,16%), TSFM nawet po pretreningu finansowym go nie przebijają na R²; autorzy: „ensemble models remain the most reliable benchmark” — [arXiv 2511.18578](https://arxiv.org/html/2511.18578v1)
- BTC godzinowy, walk-forward 27 foldów 2018–2026 (Bysik, Ślepaczuk, UW, arXiv 2606.00060): XGBoost najlepszy opisowo z cost-aware filtrem — 65,40% rocznie, Sharpe 1,09, 251 transakcji, maks. obsunięcie −67,42%; LSTM 49,41% (Sharpe 0,84); iTransformer 34,87% (Sharpe 0,64); buy-and-hold 56,30% (Sharpe 0,82); naiwny handel znakiem prognozy: 73,5% przed kosztami → −64% po kosztach (~10 600 transakcji) — [arXiv](https://arxiv.org/html/2606.00060v1)
  - Ale: żadna strategia nie pokonuje istotnie buy-and-hold na Sharpe (różnica 0,27, 95% CI [−0,46; 0,95]); przewaga XGBoost nad sieciami nieistotna statystycznie; cechy EGARCH bez stabilnego zysku — [arXiv](https://arxiv.org/html/2606.00060v1)
- G-Research Crypto Forecasting (Kaggle): cała pierwsza trójka użyła LightGBM; zwycięzcy przypisywali wygraną głównie inżynierii cech; metryka: ważona korelacja Pearsona; finałowa ocena 3 miesiące na żywych danych — [G-Research](https://www.gresearch.com/news/wrapping-up-the-g-research-crypto-forecasting-competition/)
- Blog [nierecenzowane]: transformer na 47 mln świec przegrał z LightGBM w predykcji kwantyli krypto — [DEV Community](https://dev.to/sleepyquant/i-trained-a-crypto-quantile-predictor-on-47m-klines-the-transformer-lost-to-lightgbm-1oem)
- TabPFN w finansach (pośrednio): V4FinBench (bankructwa firm) — LightGBM/CatBoost na szczycie, wczesny prototyp TabPFN mieszany; badanie AutoML na 25 zbiorach finansowych — TabPFN dobry w wieloklasowych, klasyczne frameworki stabilniejsze w binarnych; ogólne TabArena — TabPFN-3/3.5 i AutoGluon na szczycie, LightGBM w środku — [V4FinBench arXiv 2605.10896](https://arxiv.org/pdf/2605.10896), [TabPFN-3 report](https://arxiv.org/pdf/2605.13986), [TabPFN-3.5 report](https://arxiv.org/pdf/2609.17895), [TabArena](https://arxiv.org/pdf/2506.16791) (podsumowanie z wyników wyszukiwania; pełnych tekstów nie czytałem)
- **Dostęp do wag TabPFN (zweryfikowane w dokumentacji Prior Labs):** zalogowanie do konta Prior Labs, akceptacja licencji modelu w zakładce Licenses, utworzenie klucza w API keys; na serwerach/CI zmienna `TABPFN_TOKEN` (+ `TABPFN_NO_BROWSER=1`); pakiet sprawdza token i akceptację przy pobieraniu wag; tryb offline przez skopiowanie cache i `TABPFN_MODEL_CACHE_DIR` — [Prior Labs docs](https://docs.priorlabs.ai/models/accessing-model-weights)
  - „TabPFN-4 tylko przez API; lokalnie TabPFN-3.5 lub wcześniejsze” — [Prior Labs docs](https://docs.priorlabs.ai/models/accessing-model-weights)
  - Licencja wag TabPFN-2.5 (v1.1): wagi swobodnie dostępne do użytku niekomercyjnego i nieprodukcyjnego; hostowanie jako usługa/API dla innych (nawet darmowe), produkcja, wsparcie decyzji biznesowych wymagają licencji komercyjnej; kod TabPFN na Apache 2.0 — [HF LICENSE tabpfn_2_5](https://huggingface.co/Prior-Labs/tabpfn_2_5/blob/main/LICENSE) (z wyników wyszukiwania), [Prior Labs docs](https://docs.priorlabs.ai/how-to-access-gated-models)

### Inferences

- Dla GoatCash GBDT (LightGBM/CatBoost) na cechach (momentum, zmienność, funding, przepływy, kalendarz makro) to rekomendowany rdzeń; TabPFN nie ma dowodów przewagi na zwrotach, a jego licencja wag (2.5+) najpewniej wyklucza publiczny, darmowy serwis (`goatcash.app` hostowany dla innych = „hosted service”); użycie tylko przez właściciela na staging to szara strefa „non-production” — wymaga jawnej decyzji.
- Lekcja z 2606.00060: większość „zysku” z modelu daje warstwa wykonania (próg na koszt), a nie sam model; przewaga nad buy-and-hold w BTC jest statystycznie krucha.

### Gaps

- Brak jakiegokolwiek znalezionego badania TabPFN (v2/2.5/3) na stopach zwrotu akcji lub krypto ani TabPFN-TS na danych finansowych.
- Nie zweryfikowałem, czy wagi TabPFN v2 (Nature, I 2025) są nadal dostępne bez bramki ani ich dokładnej licencji (dokumentacja nie wspomina v2).
- Nie znalazłem oficjalnych opisów zwycięskich rozwiązań Kaggle (Meme Lord Capital) z wynikami; Jane Street 2024 i Optiver nie sprawdzone w tej sesji.

## 3. Głębokie modele sekwencyjne (PatchTST, iTransformer, TFT, N-BEATS/N-HiTS, TSMixer, Mamba) na zwrotach/kierunku krypto z walk-forward

### Takeaway

Przy rzetelnym walk-forward modele głębokie nie pokonują GBDT ani buy-and-hold na krypto; typowa trafność kierunku dla dziennych/godzinowych zwrotów to ~50–52%, a deklaracje 60–80% pochodzą zwykle z prac z przeciekiem lub bez kosztów.

### Cited Findings

- BTC godzinowy, 27 foldów walk-forward, strojenie Optuna w każdym foldzie: iTransformer najsłabszy (34,87%, Sharpe 0,64), LSTM 49,41% (0,84), XGBoost 65,40% (1,09); buy-and-hold 56,30% (0,82); różnice nieistotne statystycznie — [arXiv 2606.00060](https://arxiv.org/html/2606.00060v1)
- Akcje dzienne, 5 spółek, horyzont 20 dni: wytrenowane od zera NBEATS/NHITS/PatchTST/iTransformer/KAN przegrały z TSFM w 8/10 zadań (iTransformer wygrał oba zadania META), ale wszystkie przewagi nad błądzeniem losowym ~10⁻³ — [arXiv 2606.27100](https://arxiv.org/html/2606.27100)
- Benchmark akcji USA (46 spółek) [nierecenzowane]: PatchTST statystycznie nieodróżnialny od LightGBM na zmienności, najlepszy ridge — [GitHub xeij/transformers-stocks](https://github.com/xeij/transformers-stocks)
- Projekt prywatny [nierecenzowane]: LightGBM z 18 cechami, dzienny kierunek BTC walk-forward 48,9% vs 50,1% klasy większościowej — [GitHub](https://github.com/WErenJaeger/btc-forecasting)
- W pracy o „prawie potęgowym” Bitcoina: naiwne prognozy trudno pobić przy horyzontach krótszych niż kwartał — [arXiv 2605.21316](https://arxiv.org/pdf/2605.21316) (z wyników wyszukiwania)
- W ogromnym panelu akcji (Rahimikia) najlepsze modele mają trafność kierunku 51,2–51,7% — [arXiv 2511.18578](https://arxiv.org/html/2511.18578v1)
- Dla porównania: przy danych z arkusza zleceń (10 s) LightGBM osiąga AUC 0,77 [nierecenzowane] — sygnał istnieje na mikrostrukturze, nie na horyzoncie dni — [GitHub](https://github.com/vaproh/btc-orderbook-predictor)

### Inferences

- Realistyczna górna granica trafności kierunku dla 1–7 dni na płynnych krypto przy pełnym pokryciu to ~51–55%; wyższa pewność (≥60%) jest możliwa najwyżej na wąskim, wyselekcjonowanym podzbiorze sytuacji (abstencja), kosztem bardzo małej liczby sygnałów.
- TFT, TSMixer, Mamba: nie znalazłem rzetelnych ewaluacji walk-forward na krypto 2024–2026 — wiele publikacji z wysokimi trafnościami ma ryzyko przecieku (normalizacja na całym zbiorze, losowy podział).

### Gaps

- Brak źródeł z rzetelnym walk-forward dla TFT, TSMixer, Mamba, N-BEATS na dziennych zwrotach krypto.
- Pełna sekcja trafności kierunku w 2606.00060 nie została odczytana (tekst ucięty).

## 4. Zespoły/stacking i meta-labeling (López de Prado) — czy podnoszą precyzję na wybranym podzbiorze

### Takeaway

Idea meta-labelingu (drugi model decyduje, czy wziąć sygnał pierwszego, i ustala wielkość pozycji) jest dobrze ugruntowana koncepcyjnie, ale rzetelnych, recenzowanych dowodów na krypto prawie nie ma; jedyne znalezione liczby krypto pochodzą z bloga (trafność 51% → 55–56% przy pokryciu 40–50%, tylko na interwale dziennym). Mocniejszy dowód pośredni: filtr abstencji / próg na koszt podnosi wynik ekonomiczny (2606.00060), ale nie daje istotnej przewagi nad buy-and-hold.

### Cited Findings

- Meta-labeling: metoda pochodząca od López de Prado (2018), zaprojektowana, by poprawić precyzję bez utraty czułości (deklaracja celu, nie pomiar) — [Wikipedia](https://en.wikipedia.org/wiki/Meta-Labeling)
- Blog [nierecenzowane]: 10 kryptowalut, interwał dzienny — trafność rośnie z ~51% do ~55–56% przy wyższych progach meta-pewności, pokrycie spada do ~40–50% sygnałów; 1h i 4h dużo słabiej, część wyników ujemna; BTC dzienny największa poprawa, ale tylko ~60 próbek na fold — [DEV Community](https://dev.to/nydartrading/meta-labeling-filtering-bad-trades-before-they-happen-2jbn)
- BTC/ETH: filtr CUSUM + etykiety triple-barrier lepsze od zwykłych świec i predykcji następnej świecy (to etykietowanie, nie meta-labeling) — [Financial Innovation (Springer)](https://link.springer.com/article/10.1186/s40854-025-00866-w)
- Filtr „handluj tylko, gdy |prognoza| > λ·koszt” (λ = 2) zmienia wynik XGBoost z −64% do +65,4% rocznie, redukując liczbę transakcji z ~10 600 do 251; wpływ istotny statystycznie względem naiwnego wykonania, ale nie względem buy-and-hold — [arXiv 2606.00060](https://arxiv.org/html/2606.00060v1)
- Abstencja i adaptacja progów w BTC godzinowym (2612.03609) nie uratowały zamrożonych modeli: wszystkie procedury stratne po kosztach — [arXiv 2612.03609](https://arxiv.org/abs/2612.03609)
- Ostrzeżenie metodyczne: wybór progów na okresie testowym to forma dopasowania do testu (krytyka Kronosa) — [Pith review](https://pith.science/paper/2508.02739)

### Inferences

- Meta-labeling/abstencja to właściwe narzędzie do wymogu „sygnał tylko przy skalibrowanej pewności ≥ 60%”: przy kierunku ~51–52% na całości, precyzja ≥ 60% jest osiągalna tylko na małym podzbiorze, a liczba sygnałów będzie bardzo niska; trzeba raportować pokrycie i przedział ufności precyzji (przy kilkudziesięciu sygnałach CI jest szeroki).
- Progi i kalibrację należy wybierać wyłącznie na danych walidacyjnych wewnątrz walk-forward (zagnieżdżone), nigdy na teście.

### Gaps

- Nie znalazłem recenzowanej pracy z pomiarem precyzji meta-labelingu na krypto (np. prace Joubert / Hudson & Thames w JFDS nie zostały w tej sesji sprawdzone).
- Brak dowodów 2024–2026 dla stackingu TSFM + GBDT na krypto.

## 5. Kronos (2025) i inne modele fundamentowe specyficzne dla finansów

### Takeaway

Kronos (arXiv 2508.02739, MIT, wagi mini/small/base otwarte) to najbardziej znany otwarty model świec OHLCV; deklarowane duże zyski RankIC pochodzą od autorów i są zawyżone przez asymetryczne uśrednianie 10 próbek; niezależne prace pokazują słabe IC i brak przewagi nad „brak zmiany” na danych śróddziennych.

### Cited Findings

- [autorzy] Pretrening na >12 mld rekordów K-line z 45 giełd; RankIC prognozy cen +93% vs najlepszy TSFM (Time-MoE base) i +87% vs najlepszy model bez pretreningu (TimesNet); MAE zmienności −9%; wierność generatywna +22% — [arXiv](https://arxiv.org/abs/2508.02739), [Pith review](https://pith.science/paper/2508.02739)
- Modele: Kronos-mini 4,1M (kontekst 2048), small 24,7M (512), base 102,3M (512) — wagi otwarte na HF (NeoQuasar); large 499,2M — niepublikowany; licencja repozytorium MIT; demo BTC/USDT 24 h; autorzy: potok Qlib „not a production-ready quantitative trading system”; dostrajanie przez skrypty Qlib (dane dzienne) i `torchrun`; brak wymagań sprzętowych i opisu wnioskowania na CPU — [GitHub](https://github.com/shiyu-coder/Kronos), [HF Kronos-base](https://huggingface.co/NeoQuasar/Kronos-base)
- Przegląd Pith [nierecenzowane, maszynowe]: pretrening kończy się VI 2024, test od VII 2024 (przeciek etykiet nie jest głównym problemem); główne zarzuty: prognozy Kronosa to średnia z 10 losowych przebiegów (T = 0,6, top-p 0,9) vs pojedyncza prognoza baseline’ów, brak wyniku N = 1 (zysk może spaść do ~10–30%, szacunek recenzenta); parametry próbkowania strojone na okresie testowym; brak słupków błędu i testów istotności; werdykt „holds up, with conditions” — [Pith](https://pith.science/paper/2508.02739)
- KiT (arXiv 2609.34507) [konkurencyjni autorzy]: Kronos-base IC/RankIC 0,0090/0,0148 vs KiT 0,0372/0,0407; KiT lepszy od bazowego i dostrojonego Kronosa — [arXiv](https://arxiv.org/pdf/2609.34507) (z wyników wyszukiwania, pełnego tekstu nie czytałem)
- Preregistrowana ewaluacja na kontraktach NQ/ES uwzględniła Kronosa w osobnych eksperymentach; ogólny wynik pracy: żaden TSFM nie pokonał „brak zmiany” (0/160) — [arXiv 2611.12141](https://arxiv.org/abs/2611.12141)
- Praca 2607.26792 używa Kronosa jako modelu finansowego i podkreśla brak nakładania się obserwacji testowych z okresem pretreningu — [arXiv](https://arxiv.org/pdf/2607.26792) (z wyników wyszukiwania)
- FinText (Rahimikia i in.) — modele Chronos/TimesFM pretrenowane na zwrotach finansowych, rok po roku, opublikowane na FinText.ai i Hugging Face — [arXiv 2511.18578](https://arxiv.org/html/2511.18578v1)

### Inferences

- Kronos jest najmniejszym kosztem wejścia w „finansowy TSFM” (MIT, 4–100M parametrów, działa na CPU w PyTorch — ale CPU nieudokumentowane), lecz jego dane pretreningowe obejmują rynki krypto do VI 2024; uczciwy test na krypto musi zaczynać się po VI 2024. IC rzędu 0,01 (wg KiT) to sygnał zbyt słaby na pewność ≥ 60%.
- Modele FinText (pretrening rok po roku) to jedyna znaleziona rodzina z wbudowaną ochroną przed look-ahead bias — ale trenowane na akcjach, nie krypto.

### Gaps

- Brak niezależnej replikacji Kronosa na dziennych zwrotach krypto; brak wyników N = 1.
- Nie sprawdzono licencji wag Kronos na HF (repozytorium MIT) ani licencji modeli FinText.

## 6. Praktyka: co tanio uruchomić na jednym serwerze arm64 (Oracle A1, 4 rdzenie, 24 GB RAM) dla ~20 aktywów dziennie; licencje

### Takeaway

Dzienne wnioskowanie dla ~20 szeregów jest obliczeniowo trywialne dla GBDT i małych TSFM (Chronos-2 120M, Chronos-Bolt, TiRex 35M, Toto 2.0 4M/22M, Kronos-mini/small, Moirai 2 small 11,4M); ograniczeniem są licencje (Moirai 2 CC BY-NC, TimesFM 3.0 niekomercyjny, TabPFN 2.5+ niekomercyjny/nieprodukcyjny z bramką konta), a nie sprzęt.

### Cited Findings

- Chronos-2: Apache-2.0, ~120M parametrów, kontekst do 8192, horyzont do 1024, natywne kowarianty (przeszłe i znane przyszłe, rzeczywiste i kategoryczne), wnioskowanie GPU i CPU (>300 szeregów/s na A10G; brak liczb CPU); Chronos-Bolt kontekst 2048, horyzont 64, bez kowariantów przeszłych — [Hugging Face](https://huggingface.co/amazon/chronos-2)
- Zestawienie 2026 (wtórne): TimesFM 3.0 — licencja niekomercyjna, 331M (VIII 2026); TimesFM 2.5 — Apache 2.0, 200M (IX 2025); Toto 2.0 — Apache 2.0, rozmiary od 4M (16 MB, rekomendowany na CPU/edge) przez 22M (84 MB) do 2,5B (9,1 GB); TiRex-2 — Apache 2.0, 38,4M aktywnych (CPU lub CUDA); TiRex (V 2025) — NXAI Community License, 35M, CPU jako fallback; Moirai 2.0 small — CC BY-NC 4.0, 11,4M; Sundial base — Apache 2.0, 128M; Granite PatchTST-FM r2 — OpenMDW 1.0, 385M — [presenc.ai](https://presenc.ai/research/best-open-weight-time-series-models-2026)
  - Inne wtórne źródła potwierdzają: Moirai 2.0 CC BY-NC 4.0 (tylko badania), TimesFM 3.0 na „Google TimesFM Non-Commercial License” w odróżnieniu od Apache 2.0 dla 2.5; licencja NXAI dla pierwszego TiRex jest darmowa komercyjnie poniżej 100 mln EUR przychodu (jedno źródło) — [beri.net](https://www.beri.net/article/timesfm-vs-chronos-vs-moirai-time-series-foundation-model-licence-bigquery-sagemaker-cost-2026), [Daredata](https://www.daredata.ai/resources/blog/time-series-foundation-models), [microprediction/skaters #329](https://github.com/microprediction/skaters/issues/329)
- Kronos: MIT, mini 4,1M / small 24,7M / base 102,3M; brak dokumentacji CPU — [GitHub](https://github.com/shiyu-coder/Kronos)
- TabPFN: wagi 2.5+ za bramką konta i klucza API, licencja niekomercyjna/nieprodukcyjna; TabPFN-4 tylko API (dane wysyłane do zewnętrznego serwisu) — [Prior Labs docs](https://docs.priorlabs.ai/models/accessing-model-weights), [HF LICENSE](https://huggingface.co/Prior-Labs/tabpfn_2_5/blob/main/LICENSE)
- GBDT (LightGBM/XGBoost/CatBoost) — wygrał G-Research Crypto (top 3 LightGBM) i jest najmocniejszym benchmarkiem w panelu akcji — [G-Research](https://www.gresearch.com/news/wrapping-up-the-g-research-crypto-forecasting-competition/), [arXiv 2511.18578](https://arxiv.org/html/2511.18578v1)

### Inferences

- Rekomendacja praktyczna (wnioskowanie, nie wynik badań): rdzeń = LightGBM/CatBoost na cechach + kalibracja (izotoniczna/Platt) + meta-label/abstencja z progiem na koszty; TSFM (Chronos-2 lub TiRex-2/Toto 2.0, Apache 2.0) jako dostarczyciel cech (prognozy kwantyli, zmienności) i „wykresy przyszłości”, nie jako samodzielny sygnał. Unikać Moirai 2, TimesFM 3.0 i TabPFN 2.5+ w publicznym produkcie z powodu licencji.
- Rząd wielkości obliczeń: 20 szeregów × kontekst ≤ 2048 × 1 przebieg dziennie dla modeli 4–120M parametrów to sekundy–minuty na 4 rdzeniach ARM; 24 GB RAM wystarcza z zapasem nawet na Chronos-2 w FP32 (~0,5 GB wag). (Szacunek, nie zmierzony w źródłach.)
- Wydajność na arm64/Apple Silicon: wszystkie te modele to PyTorch; wsparcie MPS/arm64 nie jest opisane w kartach modeli — trzeba zmierzyć lokalnie.

### Gaps

- Brak zmierzonych czasów wnioskowania na CPU (arm64 lub x86) w kartach Chronos-2, TimesFM 2.5, TiRex, Toto, Kronos.
- Licencje TiRex-2, Toto 2.0, Sundial, TimesFM 3.0 potwierdzone tylko w źródłach wtórnych — nie odczytano kart HF bezpośrednio (tylko Chronos-2 zweryfikowany wprost).
- Chronos-Bolt (rozmiary, licencja) i Time-MoE nie zweryfikowane w tej sesji.
