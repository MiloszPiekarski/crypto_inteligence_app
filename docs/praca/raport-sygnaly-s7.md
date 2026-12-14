# Raport kroku S7 „przewaga 2” (decyzja S22)

**Stan: wyniki z 14.12.2026, sesja lokalna asystenta.** Pytanie z decyzji S22: czy nowe,
darmowe źródła informacji, strategie z przyczyną ekonomiczną i mocniejsze metody (Optuna,
model bazowy Chronos, meta-labeling) dają typ sygnału, który przechodzi strażnika przewagi
(S8, S20; warunek właściciela „bez wyników typu 50% pewności”). Wyniki są raportowane
uczciwie, także gdy przewagi nie ma.

**Odpowiedź: nie.** Żaden z 28 wariantów (4 rodziny, horyzonty 24 h – 30 dni, long i short,
z cechami Chronos i bez, z Optuną i bez) nie przechodzi strażnika. Nowe dane poprawiają model
nieznacznie (AUC model trzech barier 24 h: 0,54 w S0 → 0,56–0,57), ale „pewność” z kalibracji
nie przenosi się na kolejne kwartały: przy pewności 65–85% trafność poza próbą wynosi zwykle
25–55%. Strona dalej pokazuje „Brak sygnału”.

## 1. Dane (wszystkie darmowe, bez klucza)

`ml/sygnaly/dane_s7.py`, 20 par z USDT, kontrakty wieczyste USD-M Binance, od 2022-01 do
2026-11 (prawie 5 lat, z rynkiem spadkowym 2022; S0 miał dane od 2023):

| Źródło                                        | Co                                                                                                          | Liczba wierszy  |
| --------------------------------------------- | ----------------------------------------------------------------------------------------------------------- | --------------- |
| data.binance.vision, `klines` 1 h             | OHLC, wolumen, liczba transakcji, **wolumen agresorów kupujących** (przepływ zleceń)                        | 853 774         |
| data.binance.vision, `premiumIndexKlines` 1 h | **basis** kontraktu względem indeksu spot                                                                   | 853 390         |
| data.binance.vision, `fundingRate`            | funding przy każdym rozliczeniu                                                                             | 106 903         |
| data.binance.vision, `metrics` 5 min          | **open interest**, proporcja kont long/short, proporcja największych traderów, proporcja wolumenu agresorów | 10 251 775      |
| Deribit, `get_volatility_index_data` 1 h      | **DVOL** (zmienność implikowana z opcji) BTC i ETH                                                          | 86 820          |
| Chronos-Bolt small (Amazon, open source)      | prognoza kwantyli 24 h i 7 dni z samej historii ceny, co 4 h                                                | 203 414 prognoz |

## 2. Metoda

`ml/sygnaly/eksperyment_s7.py` (opis w nagłówku), Chronos: `ml/sygnaly/chronos_s7.py`.

- **Cechy (65, z Chronos 71), point-in-time:** decyzja na zamknięciu świecy; metryki 5 min od
  pomiaru + 5 min, funding od rozliczenia, DVOL od zamknięcia świecy, Chronos z kontekstem
  kończącym się w chwili decyzji. Brak zaglądania w przyszłość sprawdza test
  `tests/signals/test_signals_s7_research.py` (cechy z danych obciętych w chwili `t` są
  identyczne jak z pełnych danych dla każdej decyzji ≤ `t`, trzy punkty cięcia).
- **Etykieta:** trzy bariery z `goatcash.signals.api.label` (ta sama funkcja co w produkcji,
  koszty 0,3% na transakcję); carry: funding + zmiana basis − koszty czterech stron (0,6%);
  ranking: zwrot względem średniej 20 par − koszty czterech stron (para i koszyk).
- **Walidacja:** walk-forward co 91 dni od 2023-01-01 (16 foldów, 4 lata poza próbą), trening
  tylko na etykietach znanych 24 h przed foldem, kalibracja izotoniczna na ostatnich 20% czasu
  treningu; wariant konserwatywny: dolna granica Wilsona (90%) każdego bloku kalibracji.
- **Polityka sygnałów jak w produkcji:** jedna transakcja na parę naraz, najwyżej 3 naraz.
- **Optuna:** 12 prób w każdym foldzie, wyłącznie na danych treningowych (dopasowanie na 80%,
  log-loss na ostatnich 20%; walidacja foldu i kalibracja nie biorą udziału).
- **Strażnik (S8, S20):** n ≥ 30, trafność ≥ 60% i ≥ średnia pewność − 5 pp, wynik netto > 0,
  ≥ 6 miesięcy z sygnałami i wynik dodatni w ≥ 60% z nich.

## 3. Rodziny strategii i wyniki

Pełne liczby (wszystkie progi 0,60–0,75, obie kalibracje, reguła bez modelu):
`docs/praca/raport-sygnaly-s7/bazowy.json` (bez Chronos), `chronos.json` (z Chronos, także
carry 30 dni), `optuna.json` (Optuna + Chronos, 5 najlepszych wariantów). W tabeli: AUC poza
próbą i najlepszy próg (największy średni wynik netto przy n ≥ 30) w przebiegu z Chronos;
„trafność / pewność” to odsetek sukcesów i średnia skalibrowana pewność wybranych sygnałów.

| Rodzina i wariant                                | AUC           | Sygnały   | Trafność / pewność   | Wynik netto na transakcję                                     | Miesiące > 0 | Strażnik |
| ------------------------------------------------ | ------------- | --------- | -------------------- | ------------------------------------------------------------- | ------------ | -------- |
| Trzy bariery 24 h, k = 1, long                   | 0,561         | 34        | 47% / 99%            | +0,42%                                                        | 4/5          | ❌       |
| Trzy bariery 24 h, k = 1, short                  | 0,541         | < 30      | —                    | —                                                             | —            | ❌       |
| Trzy bariery 48 h, long / short                  | 0,540 / 0,521 | 142 / 175 | 25% / 64%, 35% / 77% | −0,85%, −0,30%                                                | 1/9, 7/19    | ❌       |
| Trzy bariery 7 dni, long / short                 | 0,499 / 0,531 | 108 / 34  | 32% / 83%, 41% / 75% | −0,48%, +0,02%                                                | 10/17, 4/7   | ❌       |
| Trzy bariery 24 h, k = 0,5, long / short         | 0,504 / 0,502 | 293 / 369 | 49% / 74%, 53% / 80% | −0,28%, −0,06%                                                | 7/16, 6/12   | ❌       |
| Kaskada likwidacji → odbicie long (24 h – 7 dni) | 0,49–0,54     | 37–422    | 37–50% / 67–90%      | −1,3% … −0,3%                                                 | ≤ 10/22      | ❌       |
| Kaskada shortów → cofnięcie short                | 0,48–0,51     | ≤ 30      | —                    | ujemny                                                        | —            | ❌       |
| Przegrzanie kontraktów → short 24 h              | 0,566         | 293       | 44% / 71%            | +0,36%                                                        | 11/14        | ❌       |
| Przegrzanie kontraktów → short 48 h              | 0,570         | 70        | 49% / 77%            | +0,65%                                                        | 8/11         | ❌       |
| Wyprzedanie → long 7 dni                         | 0,563         | 41        | 41% / 78%            | +0,31%                                                        | 10/18        | ❌       |
| Carry 7 dni (kup spot, sprzedaj kontrakt)        | 0,811         | < 30      | —                    | koszty > funding w 97% okien                                  | —            | ❌       |
| **Carry 30 dni**                                 | **0,754**     | 67        | 58% / 89%            | +0,27% na nominał jednej nogi (ok. +0,14% na kapitał obu nóg) | 13/23        | ❌       |
| Ranking 7 dni, „lepsza od rynku”                 | 0,526         | 32        | 50% / 82%            | +1,60%                                                        | 7/11         | ❌       |
| Ranking 7 dni, „gorsza od rynku”                 | 0,539         | 173       | **63%** / 67%        | −0,17%                                                        | 16/32        | ❌       |

Liczby z przebiegu po poprawkach z audytu 14.12.2026 (decyzja S24): wybór sygnałów jak
w produkcji także przy kilku kandydatach w tej samej godzinie (pierwszeństwo wyższej pewności),
miesiące kalendarzowe UTC, luka przez stop = wyjście po otwarciu. Wniosek się nie zmienił.

**Optuna + Chronos** (`optuna.json`, próg 0,60 z dolną granicą Wilsona) nie zmienia obrazu: trzy bariery 24 h long AUC 0,568
(52 sygnały, 44% / 68%, +0,19%, 2 z 4 miesięcy), short 0,559 (172 sygnały, 24% / 73%,
−0,88%), przegrzanie 48 h 0,569 (55 sygnałów, 40% / 65%, −0,30%), ranking long 0,533 (45, 49% /
66%), short 0,542 (74 sygnały, 58% / 69%, −1,41%).

**Reguły bez modelu** (każde zdarzenie, polityka z produkcji) mają ujemny średni wynik we
wszystkich rodzinach poza „wyprzedanie → long 7 dni” (+0,21%, 23 z 41 miesięcy, trafność 36%)
i trzema barierami short 7 dni (+0,13%, 26 z 47 miesięcy, trafność 34%); oba daleko od 60%.

## 4. Wnioski

1. **Nowe informacje są, ale słabe.** Przepływ zleceń, open interest, proporcje long/short,
   basis i DVOL podnoszą AUC o 1–3 punkty w horyzontach 24–48 h. Chronos (model bazowy) i
   Optuna nie dokładają nic ponad to (różnice ±0,01 AUC, w obie strony).
2. **Pewność modelu nie trzyma się w czasie.** Najwyższe prognozy w kolejnym kwartale trafiają
   znacznie rzadziej, niż obiecuje kalibracja z poprzedniego (np. 47% przy 99%, 29% przy 74%).
   Dolna granica Wilsona tego nie naprawia, bo przyczyną nie jest mała próba, lecz zmiana
   reżimu rynku. Strażnik (trafność ≥ pewność − 5 pp) słusznie wyłącza takie typy.
3. **Jedyny trwały sygnał to przewidywalność fundingu** (AUC carry 0,75–0,81): model dobrze
   wie, kiedy funding będzie wysoki. Przy kosztach z S6 (0,15% na stronę, cztery strony)
   zysk z carry jest jednak mały: 30 dni → +0,27% średnio na nominał jednej nogi (kapitał to
   spot i depozyt kontraktu, czyli ok. +0,14% na zaangażowany kapitał), 58% trafności przy
   pewności 89%, 13 z 23 miesięcy.
   Carry z kosztami zleceń z limitem (maker) mógłby przejść, ale to zmiana założenia S6
   i nowy typ zlecenia (dwie nogi: spot i kontrakt), więc wymaga decyzji właściciela i
   osobnego eksperymentu z modelem wykonania zleceń z limitem; nie liczono go tutaj, żeby nie
   dopasowywać kosztów do wyniku.
4. **Ranking „gorsza od rynku” 7 dni ma 63% trafności przy pewności 67%** (173 sygnały, jedyny
   wariant z kalibracją w granicy 5 pkt proc.), ale po kosztach czterech stron wynik jest
   ujemny (−0,17%) i dodatni tylko w 16 z 32 miesięcy: przewaga względna jest mniejsza niż
   koszt zabezpieczenia koszykiem.

## 5. Decyzja (decyzja asystenta, zgoda ogólna właściciela 13.12.2026; decyzja S23)

1. **Wszystkie typy sygnałów zostają `wyłączone`;** strona pokazuje „Brak sygnału”. Progu
   0,60 i warunków strażnika nie obniżamy (warunek właściciela, S21).
2. **Do silnika nie trafia żaden nowy typ.** Cechy S7 nie są dodawane do produkcyjnego modelu
   sygnałów, bo nie dają typu, który przechodzi strażnika (dodatkowa złożoność ingestu bez
   zmiany wyniku dla użytkownika).
3. **Możliwe kolejne kroki (każdy wymaga decyzji właściciela):**
   (a) carry z wykonaniem zleceniami z limitem (koszt maker) jako osobny typ „dwie nogi”,
   eksperyment z realistycznym modelem wypełnienia zleceń; (b) płatne dane on-chain
   (przepływy na giełdy: Glassnode, CryptoQuant) albo newsy w czasie rzeczywistym (X API) po
   sprawdzeniu ceny; (c) dłuższe horyzonty (tygodnie – miesiące), gdzie w literaturze
   utrzymują się efekty momentum przekrojowego, kosztem rzadszych sygnałów.
