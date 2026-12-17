# Raport S21: premia za zmienność w opcjach Deribit (sprzedaż put)

17.12.2026, ścieżka sygnałów E19, decyzje S39 i S40. Preregistracja:
`docs/praca/preregistracja-s21.md` (wersja 1 i „Wersja 2”), zapisana przed danymi i przed
kodem. Wynik maszynowy: `docs/praca/raport-sygnaly-s21/wynik.json`.

## Wynik w jednym zdaniu

**Żadna z 6 hipotez nie przechodzi. Brak sygnału.** Sprzedaż put tygodniowych BTC i ETH
wygrywa często (74–94% tygodni), ale po kosztach średnio nie zarabia: rzadkie duże straty
(do −27% zabezpieczenia w jednym tygodniu) zjadają małe, częste premie.

## Co się stało z wersją 1

- Wersja 1 to miesięczne put z łańcucha Tardis, lata 2019–2026.
- Nie wykonała się. Darmowy dostęp Tardis wpuścił 3 pliki, a potem zwrócił HTTP 429, kod 277: limit transferu danych, odmowa na ok. 30 dni.
- Z tych 3 plików nie policzono żadnego wyniku. Wersja 1 zostaje w rodzinie jako niewykonana: brak danych, bez wyniku.
- Wersję 2 zapisano przed pobraniem jej danych (decyzja S40). Opiera się na prawdziwych transakcjach z darmowego API historycznego Deribit, które sięga do 2024-11-21.

## Wersja 2: wyniki

Piątki od 2024-11-22 do 2026-12-04 (107 tygodni). Wejście: pierwsza transakcja „po bidzie”
w godzinie 08:00–09:00 UTC na put wygasający za tydzień z |Δ + δ| ≤ 0,05. Rozliczenie
ceną dostawy Deribit. Koszty jak w preregistracji. Wynik to zwrot od zabezpieczenia
gotówką na tydzień.

| Hipoteza | Aktywo, δ | n   | Trafność (Wilson 95%) | Średnia tydzień | Śr. wygrana | Śr. strata | Najgorszy tydzień  | p     | p Holm | p5      | 2025    | 2026    |
| -------- | --------- | --- | --------------------- | --------------- | ----------- | ---------- | ------------------ | ----- | ------ | ------- | ------- | ------- |
| O1v2     | BTC 0,10  | 107 | 93,5% (87,1–96,8)     | −0,214%         | +0,29%      | −7,42%     | 30.01.2026, −12,9% | 0,890 | 1,000  | −0,507% | −0,136% | −0,365% |
| O2v2     | BTC 0,25  | 106 | 82,1% (73,7–88,2)     | −0,198%         | +0,94%      | −5,40%     | 21.02.2025, −16,1% | 0,743 | 1,000  | −0,721% | −0,096% | −0,466% |
| O3v2     | BTC 0,40  | 103 | 73,8% (64,5–81,3)     | −0,139%         | +1,61%      | −5,06%     | 30.01.2026, −18,6% | 0,654 | 1,000  | −0,786% | +0,002% | −0,497% |
| O4v2     | ETH 0,10  | 105 | 90,5% (83,4–94,7)     | −0,148%         | +0,50%      | −6,28%     | 30.01.2026, −20,2% | 0,730 | 1,000  | −0,588% | −0,106% | −0,250% |
| O5v2     | ETH 0,25  | 103 | 80,6% (71,9–87,1)     | −0,164%         | +1,40%      | −6,66%     | 30.01.2026, −25,3% | 0,677 | 1,000  | −0,831% | −0,183% | −0,180% |
| O6v2     | ETH 0,40  | 95  | 78,9% (69,7–85,9)     | +0,220%         | +2,38%      | −7,88%     | 30.01.2026, −26,9% | 0,350 | 1,000  | −0,704% | +0,013% | +0,349% |

- **Kryteria:**
  - Trafność ≥ 60% i n ≥ 30 spełnia każda hipoteza.
  - p po Holmie < 0,05 i p5 > 0 (W1) nie spełnia żadna.
  - Warunek „2025 i 2026 > 0” spełnia tylko O6v2.
  - O6v2 jest jedyną hipotezą ze średnią dodatnią (+0,22% na tydzień), ale bez istotności: p = 0,35, a p5 jest ujemne (−0,70%).
- **Braki dotyczą głównie tygodni spadków** (recenzja, pkt 5). W 12 brakujących tygodniach O6v2 ETH spadał średnio o 5,2%, a we wszystkich tygodniach o 0,4%; w O3v2, O4v2 i O5v2 jest podobnie. Brak nie zagląda w przyszłość, bo zależy tylko od transakcji z okna, ale zawyża wynik. Po uzupełnieniu braków opcją o najbliższej delcie średnia O6v2 spada z +0,22% do −0,12%. Nawet gdy każdy brak liczyć jako najlepszy tydzień, O6v2 nie przechodzi (p = 0,088, p5 = −0,22%).
- **Okno to głównie bessa** (recenzja, pkt 9). Przeciętny tydzień BTC spadał o 0,51%, ETH o 0,40%, a BTC spadł z ok. 95 do 45 tys. USD. Wynik znaczy „brak przewagi w tym oknie przy sprzedaży po bid”, a nie „premia za zmienność nie istnieje”.
- **Braki:** tygodnie bez transakcji w tolerancji delty, wypisane w `wynik.json`: O1v2 0, O2v2 1, O3v2 4, O4v2 2, O5v2 4, O6v2 12.
- **Obraz premii:** premia istnieje „przed krachem”. Mediana tygodnia jest dodatnia w każdej hipotezie (+0,24% do +2,27%). Po usunięciu 3 najgorszych tygodni każda średnia jest dodatnia. Cały wynik rozstrzygają jednak właśnie te nieliczne tygodnie, m.in. spadek z końca stycznia 2026. To klasyczny profil „zbierania monet przed walcem”: wysoka trafność nic nie mówi o zysku. Dlatego kryterium W1 (dolna granica średniej) jest właściwe.

## Kontrole poprawności

- **Kolejność zapisów:** preregistracja wersji 1 (`21376b2`) i wersji 2 (`58c523a`) powstała przed danymi. Kod wersji 2 z testami (`91b51e3`) powstał przed uruchomieniem na danych.
- **Testy:** `services/platform/tests/signals/test_signals_s21v2_research.py` (6 testów) sprawdza:
  - okno piątków;
  - deltę względem niezależnego wzoru;
  - wybór wejścia: granice okna 08:00 i 09:00, strona `sell`, termin, typ, aktywo, tolerancja i remis;
  - brak zaglądania w przyszłość (późniejsze transakcje nie zmieniają wyboru);
  - wynik i koszty policzone ręcznie, braki i regułę zaliczenia.
- **Mutacje:** 13 mutacji kodu wersji 2 (z pobieraniem), wszystkie wyłapane. Jedna przeżyła w pierwszym podejściu (koniec okna włącznie), więc dopisano test.
- **Niezależne przeliczenie:** osobny kod (pandas, scipy, inne parsowanie nazw) przeliczył O1v2, O2v2, O5v2 i O6v2 z surowych plików. Wyszły te same tygodnie i różnica wyniku 0.
- **Dane:** SHA-256 każdego pliku transakcji jest w `wynik.json`. Surowe dane są poza repozytorium (`data/s21v2`, do odtworzenia skryptem `ml/sygnaly/dane_opcje_s21v2.py`). Okno API Deribit przesuwa się w czasie, więc sumy dokumentują dokładnie użyte dane.
- **Niezależna recenzja:** sekcja niżej.

## Zastrzeżenia

- Około 2 lat to jeden cykl rynku. Wynik nie mówi, jak strategia przeszłaby lata 2020–2022.
- Koszty są ostrożne: opłata 0,04% zamiast dzisiejszych 0,03% i zamiana na USD 0,1%. Wrażliwość na koszty opisuje recenzja.
- Sprzedaż jest zabezpieczona gotówką, bez dźwigni. Dźwignia nie poprawia znaku wyniku, tylko pogłębia straty.

## Co dalej (droga do sygnału, nie „nie da się”)

Wynik pokazuje, gdzie jest problem: nie w braku premii, tylko w ogonie strat. Kolejne
hipotezy muszą ten ogon ograniczyć i być testowane na danych, których jeszcze nie
widzieliśmy (te 107 tygodni jest już „zużyte”):

1. **Ograniczenie straty: sprzedaż spreadu put** (sprzedaj put, kup tańszy put niżej), gdzie maksymalna strata jest znana z góry. Do tego **warunek wejścia według premii**: sprzedaż tylko wtedy, gdy zmienność implikowana jest wyraźnie wyższa od zrealizowanej, z progiem z literatury, a nie z tych danych.
2. **Dane, których nie widzieliśmy:**
   - łańcuchy Tardis 2019–2024, gdy limit transferu się odnowi (ok. 16.01.2027, wersja 1 bez zmian plus nowe hipotezy, osobna preregistracja);
   - tryb cienia na żywo z publicznego API Deribit od teraz.
3. Do tego czasu strona pokazuje dla opcji **„Brak sygnału”**, zgodnie z warunkiem właściciela.

## Niezależna recenzja

`docs/recenzje/sygnaly-e19-recenzja-s21.md` (osobny agent, 17.12.2026). Recenzent przeliczył wszystkie 6 hipotez własnym kodem i wynik się zgadza. Werdykt: wniosek „Brak sygnału” jest poprawny i odporny. Nie zmieniają go:

- koszty zerowe ani aktualny cennik Deribit;
- sprzedaż po `mark_price`;
- inny wybór transakcji (ostatnia w oknie, najbliższa delta, bez transakcji blokowych).

Żaden z tych wariantów nie daje p5 > 0.

Recenzent wskazał błąd stronicowania w pobieraniu: kolejna strona zaczynała się od „+1 ms”, więc ginęły transakcje z tej samej milisekundy. Poprawka:

- błąd naprawiony, z testem;
- dane pobrane ponownie, odzyskano 25 transakcji;
- jedna z nich zmieniła wejście O1v2 z 29.08.2025 (średnia −0,2141% → −0,2139%);
- doprecyzowano remis w tej samej milisekundzie: wygrywa wcześniejszy `trade_seq`.

Wyniki w tabeli pochodzą z poprawionych danych.
