# Raport kroku S10a (decyzja S27): granice dotknięcia, 30 dni i pewność zależna od wahań

**Stan: wyniki z 15.12.2026, sesja lokalna asystenta, po niezależnej recenzji
(`docs/recenzje/sygnaly-e19-recenzja-s10a.md`).** Prośba właściciela: wyższe, ale prawdziwe
procenty pewności. Kierunku ceny nie da się przewidzieć z wysoką pewnością (S0, S7), więc S10
rozszerza prognozy, które da się sprawdzić: pasma conformal z S8 dostają granice dotknięcia
„w ciągu H ani razu nie spadnie poniżej X / nie wzrośnie powyżej Y” i horyzont 30 dni,
a pewność jest mierzona osobno dla wahań niższych, zwykłych i wyższych niż w ostatnich 30 dniach.

## Metoda (`ml/sygnaly/pasma_conformal.py`)

- Przypadki: każda para (20) i decyzja co 6 h (00, 06, 12, 18 UTC; produkcja liczy o dowolnej
  godzinie), z = ln(C_(t+H) / C_t) / (σ_EWMA · √H), z_min i z_max z dołków i szczytów świec
  1 h w (t, t + H] w tej samej skali. σ_EWMA jak w `simulate` (λ = 0,94, zwroty przez lukę
  pominięte).
- Koszyk wahań r = σ_EWMA / mediana σ dobowej z 30 dni (znane w chwili decyzji): pięć koszyków
  < 0,75; 0,75–0,9; 0,9–1,15; 1,15–1,5; ≥ 1,5. σ_EWMA wraca do średniej, więc bez koszyków
  pasmo 90% na 24 h trafiało w 85% przy wahaniach niższych niż zwykle i w 94% przy wyższych
  (recenzja, B2): średnia z całego testu nie była prawdziwa w danej chwili. Przy trzech
  koszykach na skrajach nadal spadało (r < 0,75: 87%; ponowna recenzja, W1), więc pięć.
- Walk-forward od 2024-01-01: kwantyle dla chwili t tylko z przypadków tego samego koszyka,
  których wynik był znany przed t (ostatnie 730 dni). Kwantyle produkcyjne tą samą procedurą
  w chwili końca danych (recenzja, B1: wcześniej, także w S8, brane z ogona ramki ułożonej
  według par, czyli z 11 par i całej historii).
- Przypadki nakładają się (co 6 h, horyzont do 30 dni, skorelowane pary), więc oprócz pokrycia:
  pokrycie w każdym roku, liczba miesięcy i dolna granica 95% przedziału z bootstrapu bloków
  3 miesięcy (recenzja, W2).

**Reguła pokazywania (decyzja S27, po recenzji):** prognoza trafia na stronę tylko, gdy
w bieżącym koszyku wahań trafiała najwyżej 1 pkt proc. rzadziej, niż obiecuje, w każdym roku
najwyżej 5 pkt proc. rzadziej, a dolna granica przedziału jest najwyżej 2 pkt proc. poniżej
obietnicy; brak pomiaru = nie pokazujemy (`goatcash.signals.api.reliable`). Liczbę pominiętych
API podaje wprost, strona też.

## Wyniki (świece 20 par do 04.12.2026, test od 2024-01-01)

**24 godziny** (pokrycie / najgorszy rok / dolna granica przedziału; ✓ = pokazywane; kolumny: r = σ teraz / mediana σ z 30 dni)

| Prognoza               | r < 0,75             | r 0,75–0,9           | r 0,9–1,15           | r 1,15–1,5           | r ≥ 1,5              |
| ---------------------- | -------------------- | -------------------- | -------------------- | -------------------- | -------------------- |
| pasmo 80%              | 78,2 / 77,3 / 76,4 ✗ | 79,4 / 78,5 / 78,0 ✓ | 79,5 / 78,9 / 78,5 ✓ | 80,3 / 79,2 / 79,4 ✓ | 79,0 / 76,7 / 76,9 ✗ |
| pasmo 90%              | 89,5 / 88,6 / 88,1 ✓ | 89,6 / 89,2 / 89,1 ✓ | 89,6 / 88,9 / 88,9 ✓ | 90,1 / 89,2 / 89,1 ✓ | 89,4 / 88,2 / 88,0 ✓ |
| pasmo 95%              | 94,8 / 94,0 / 93,8 ✓ | 95,2 / 94,8 / 94,9 ✓ | 95,0 / 94,4 / 94,5 ✓ | 94,9 / 94,7 / 94,0 ✓ | 94,7 / 93,8 / 93,8 ✓ |
| za H nie niżej niż 90% | 89,3 / 88,9 / 87,4 ✗ | 89,5 / 89,2 / 88,5 ✓ | 89,1 / 88,0 / 88,2 ✓ | 89,0 / 88,1 / 87,3 ✗ | 89,1 / 86,5 / 86,7 ✗ |
| za H nie niżej niż 95% | 95,0 / 93,8 / 93,6 ✓ | 94,8 / 94,5 / 94,0 ✓ | 94,6 / 93,9 / 93,8 ✓ | 94,2 / 93,4 / 92,6 ✗ | 94,4 / 92,7 / 92,7 ✗ |
| za H nie wyżej niż 90% | 88,9 / 88,4 / 87,5 ✗ | 89,9 / 89,3 / 88,2 ✓ | 90,4 / 89,9 / 89,2 ✓ | 91,3 / 90,7 / 90,0 ✓ | 90,0 / 86,9 / 86,8 ✗ |
| za H nie wyżej niż 95% | 94,6 / 94,4 / 93,8 ✓ | 94,8 / 94,5 / 93,8 ✓ | 95,0 / 94,9 / 94,2 ✓ | 95,8 / 95,7 / 94,9 ✓ | 95,0 / 93,5 / 93,2 ✓ |
| ani razu poniżej 90%   | 90,2 / 89,7 / 88,2 ✓ | 90,3 / 89,7 / 88,9 ✓ | 90,2 / 89,9 / 88,8 ✓ | 89,9 / 89,1 / 87,6 ✗ | 89,2 / 88,5 / 87,1 ✗ |
| ani razu poniżej 95%   | 95,5 / 94,8 / 94,2 ✓ | 95,4 / 94,7 / 94,4 ✓ | 95,3 / 95,1 / 94,4 ✓ | 94,6 / 93,2 / 92,5 ✗ | 94,4 / 93,2 / 92,7 ✗ |
| ani razu powyżej 90%   | 89,5 / 89,1 / 88,0 ✓ | 90,0 / 89,1 / 88,7 ✓ | 90,3 / 88,5 / 89,0 ✓ | 91,5 / 89,9 / 90,1 ✓ | 90,5 / 88,0 / 87,2 ✗ |
| ani razu powyżej 95%   | 94,9 / 94,1 / 94,0 ✓ | 95,0 / 94,4 / 94,1 ✓ | 95,1 / 93,9 / 94,1 ✓ | 96,0 / 95,0 / 95,0 ✓ | 95,2 / 93,9 / 93,2 ✓ |

Przypadki: r < 0,75: 15159, r 0,75–0,9: 15762, r 0,9–1,15: 24948, r 1,15–1,5: 16705, r ≥ 1,5: 12862; 36 miesięcy testu.

**7 dni** (pokrycie / najgorszy rok / dolna granica przedziału; ✓ = pokazywane; kolumny: r = σ teraz / mediana σ z 30 dni)

| Prognoza               | r < 0,75             | r 0,75–0,9           | r 0,9–1,15           | r 1,15–1,5           | r ≥ 1,5              |
| ---------------------- | -------------------- | -------------------- | -------------------- | -------------------- | -------------------- |
| pasmo 80%              | 81,8 / 79,2 / 78,1 ✓ | 80,4 / 77,4 / 78,2 ✓ | 80,2 / 78,2 / 78,2 ✓ | 78,7 / 77,9 / 76,2 ✗ | 79,3 / 76,9 / 76,6 ✗ |
| pasmo 90%              | 91,4 / 87,2 / 89,2 ✓ | 90,4 / 89,7 / 88,8 ✓ | 90,0 / 89,2 / 88,1 ✓ | 88,7 / 87,2 / 86,4 ✗ | 89,0 / 86,9 / 86,6 ✗ |
| pasmo 95%              | 95,6 / 92,1 / 94,0 ✓ | 95,1 / 93,7 / 93,7 ✓ | 94,6 / 93,9 / 93,2 ✓ | 93,9 / 93,1 / 92,2 ✗ | 94,4 / 93,0 / 92,5 ✗ |
| za H nie niżej niż 90% | 91,2 / 87,6 / 86,8 ✗ | 90,1 / 87,5 / 87,1 ✗ | 88,3 / 87,0 / 85,0 ✗ | 86,4 / 84,0 / 81,8 ✗ | 87,5 / 82,2 / 83,0 ✗ |
| za H nie niżej niż 95% | 96,2 / 93,1 / 94,1 ✓ | 95,2 / 93,8 / 93,2 ✓ | 93,9 / 93,2 / 91,5 ✗ | 92,7 / 91,2 / 89,3 ✗ | 93,4 / 89,3 / 90,1 ✗ |
| za H nie wyżej niż 90% | 90,6 / 89,1 / 87,1 ✗ | 90,3 / 89,9 / 87,2 ✗ | 91,9 / 90,2 / 88,5 ✓ | 92,3 / 88,9 / 88,5 ✓ | 91,8 / 86,2 / 87,2 ✗ |
| za H nie wyżej niż 95% | 95,2 / 94,1 / 93,1 ✓ | 95,2 / 94,2 / 92,7 ✗ | 96,1 / 94,3 / 93,6 ✓ | 96,0 / 94,3 / 93,6 ✓ | 95,6 / 91,9 / 92,5 ✗ |
| ani razu poniżej 90%   | 92,1 / 89,6 / 87,7 ✗ | 90,4 / 86,3 / 87,0 ✗ | 89,0 / 86,5 / 85,7 ✗ | 87,5 / 87,0 / 83,1 ✗ | 88,6 / 84,2 / 83,8 ✗ |
| ani razu poniżej 95%   | 96,7 / 93,9 / 94,6 ✓ | 95,3 / 92,8 / 92,8 ✗ | 94,0 / 92,5 / 91,6 ✗ | 93,5 / 93,0 / 90,5 ✗ | 94,6 / 90,4 / 90,6 ✗ |
| ani razu powyżej 90%   | 91,3 / 90,3 / 88,4 ✓ | 91,2 / 89,3 / 88,1 ✓ | 92,0 / 88,6 / 88,4 ✓ | 92,1 / 90,4 / 88,1 ✓ | 91,5 / 86,8 / 86,5 ✗ |
| ani razu powyżej 95%   | 95,4 / 93,7 / 93,5 ✓ | 95,7 / 93,4 / 93,0 ✓ | 96,1 / 93,4 / 93,4 ✓ | 96,0 / 94,7 / 93,5 ✓ | 95,3 / 91,9 / 92,0 ✗ |

Przypadki: r < 0,75: 15075, r 0,75–0,9: 15623, r 0,9–1,15: 24765, r 1,15–1,5: 16656, r ≥ 1,5: 12813; 35 miesięcy testu.

**30 dni** (pokrycie / najgorszy rok / dolna granica przedziału; ✓ = pokazywane; kolumny: r = σ teraz / mediana σ z 30 dni)

| Prognoza               | r < 0,75             | r 0,75–0,9           | r 0,9–1,15           | r 1,15–1,5           | r ≥ 1,5              |
| ---------------------- | -------------------- | -------------------- | -------------------- | -------------------- | -------------------- |
| pasmo 80%              | 79,8 / 67,5 / 73,4 ✗ | 78,5 / 68,4 / 72,4 ✗ | 76,3 / 69,1 / 71,7 ✗ | 73,4 / 67,0 / 69,0 ✗ | 74,4 / 72,2 / 70,9 ✗ |
| pasmo 90%              | 89,4 / 80,5 / 85,4 ✗ | 87,4 / 79,7 / 83,5 ✗ | 86,0 / 80,2 / 82,1 ✗ | 84,1 / 79,6 / 79,8 ✗ | 85,2 / 82,4 / 82,1 ✗ |
| pasmo 95%              | 94,2 / 88,6 / 91,3 ✗ | 92,5 / 88,1 / 89,9 ✗ | 92,0 / 88,4 / 88,7 ✗ | 90,5 / 87,9 / 86,4 ✗ | 91,3 / 88,5 / 88,7 ✗ |
| za H nie niżej niż 90% | 89,2 / 81,9 / 82,3 ✗ | 86,6 / 80,6 / 79,3 ✗ | 84,1 / 79,5 / 77,3 ✗ | 82,0 / 76,7 / 74,4 ✗ | 82,9 / 79,9 / 76,2 ✗ |
| za H nie niżej niż 95% | 94,5 / 89,6 / 91,1 ✗ | 92,0 / 87,4 / 87,7 ✗ | 90,1 / 85,6 / 85,1 ✗ | 88,7 / 83,1 / 83,0 ✗ | 89,7 / 85,5 / 84,9 ✗ |
| za H nie wyżej niż 90% | 90,7 / 85,6 / 84,2 ✗ | 91,8 / 87,8 / 85,9 ✗ | 92,2 / 88,5 / 86,2 ✗ | 91,4 / 86,0 / 84,6 ✗ | 91,5 / 86,6 / 84,3 ✗ |
| za H nie wyżej niż 95% | 94,9 / 90,8 / 90,5 ✗ | 95,4 / 92,3 / 91,0 ✗ | 95,9 / 93,5 / 91,9 ✗ | 95,4 / 90,6 / 90,4 ✗ | 95,5 / 91,6 / 90,9 ✗ |
| ani razu poniżej 90%   | 91,5 / 88,0 / 87,0 ✗ | 88,9 / 84,5 / 83,8 ✗ | 86,3 / 83,7 / 81,0 ✗ | 83,3 / 81,2 / 76,3 ✗ | 84,4 / 81,1 / 77,2 ✗ |
| ani razu poniżej 95%   | 95,6 / 93,9 / 92,0 ✗ | 94,4 / 92,8 / 90,9 ✗ | 92,9 / 91,4 / 89,1 ✗ | 90,7 / 90,0 / 86,2 ✗ | 91,3 / 87,7 / 86,2 ✗ |
| ani razu powyżej 90%   | 90,5 / 83,9 / 83,9 ✗ | 90,9 / 85,2 / 83,8 ✗ | 91,6 / 87,6 / 84,9 ✗ | 90,9 / 86,0 / 83,8 ✗ | 90,7 / 84,7 / 83,1 ✗ |
| ani razu powyżej 95%   | 94,6 / 89,2 / 89,4 ✗ | 95,2 / 90,8 / 90,1 ✗ | 95,7 / 93,1 / 91,6 ✗ | 95,2 / 91,1 / 90,9 ✗ | 95,2 / 91,0 / 90,5 ✗ |

Przypadki: r < 0,75: 14942, r 0,75–0,9: 15442, r 0,9–1,15: 24252, r 1,15–1,5: 16030, r ≥ 1,5: 12334; 35 miesięcy testu.

## Wnioski

- **24 godziny:** przechodzi 8, 11, 11, 7 i 4 z 11 prognoz (od wahań dużo niższych do
  dużo wyższych niż zwykle); przy wysokich wahaniach odpadają dna i granice dotknięcia w dół
  (spadki po okresach dużych wahań są głębsze).
- **7 dni:** 8, 6, 7, 4 i 0 z 11; przy wahaniach dużo wyższych niż zwykle żadna prognoza
  na 7 dni nie trzymała pewności.
- **30 dni:** nie przechodzi nic. Najgorszy rok jest 5–20 pkt proc. poniżej obietnicy
  (2026: rynek spadkowy), a 35 miesięcy testu to za mało niezależnych przypadków, żeby
  obiecywać 90–95% na miesiąc. Strona mówi to wprost zamiast pokazywać liczby.
- **Pasma z S8 były częściowo zbyt pewne siebie:** w pojedynczym stanie wahań (np. 7 dni przy
  wahaniach 1,15–1,5 mediany pasmo 90% → 88,7%) i przez kwantyle z niepełnego wycinka danych (B1).
  Po S10a pokazujemy mniej liczb, ale każda trzymała pewność w warunkach takich jak teraz.

**Warianty sprawdzone dla 30 dni przed recenzją (bez poprawy):** σ z odchylenia zwrotów z 30
i 90 dni zamiast σ_EWMA, okno kalibracji 365 zamiast 730 dni; najgorszy rok pasma 90% spadał
we wszystkich wariantach (77,8–81,4% wobec 82,5%).

**Ograniczenie (ponowna recenzja, D3):** prognozy do pokazania wybieramy na tym samym teście,
którego pokrycie podajemy, a granice koszyków dobrano po obejrzeniu danych. Dolna granica
przedziału i warunek każdego roku ograniczają ten efekt, ale go nie usuwają; pełne
rozwiązanie to sprawdzenie na nowych miesiącach (dziennik na żywo).

## Co widzi użytkownik

Na stronie waluty nad wykresem przyszłości (24 h albo 7 dni): „Prognozy liczone od …”, opis wahań
teraz („Wahania teraz: … mediany z ostatnich 30 dni”), potem tylko sprawdzone prognozy, np. „Z 95% pewnością za 24 godziny nie będzie niżej niż X (w teście
przy podobnych wahaniach trafiało w …%, w najgorszym roku w …%)” i „W ciągu
24 godzin z 95% pewnością cena ani razu nie spadnie poniżej Y (…)”, prognoza wahań i zdanie
„Pozostałe prognozy na ten horyzont (N) pomijamy: przy wahaniach … w teście trafiały rzadziej,
niż obiecywały”. Pod spodem „Na 30 dni”: obecnie zdanie, że żadna prognoza nie trzymała
pewności. „Ani razu” liczone z dołków i szczytów świec 1 h (także krótkie knoty).

## Następny krok

S10b: prognoza fundingu w kolejnym rozliczeniu (przedział i znak) z tą samą regułą; wymaga
odczytu `funding_rates` przez konto api (zmiana uprawnień, niezależna recenzja). Wstępnie
(Bybit od 2024 r.): funding dodatni w 73% rozliczeń, po dodatnim dodatni w 84%.

# Krok S10b (decyzja S27): funding w kolejnym rozliczeniu

**Stan: wyniki z 15.12.2026.** Prognoza z danych znanych w chwili ostatniego rozliczenia
(`ml/sygnaly/funding_prognoza.py`, funding Bybit z publicznego API, 20 par, 2022–12.2026):
przedział „z 90 / 95% pewnością następna stawka od A do B” (conformal na zmianie stawki)
i znak („dodatnia: płacą kupujący kontrakt”), osobno w koszykach stawki ostatniej: `ujemny`
(< 0), `niski` (0 – 0,01%), `bazowy` (= 0,01%, stawka bazowa Bybit), `wysoki` (> 0,01%).
Walk-forward od 2024-01-01 według rozliczeń (tylko odstępy 8 h); kalibracja z ostatnich 90 dni; reguła S27 jak
w S10a (pokrycie −1 pkt proc., każdy rok −5, dolna granica przedziału −2); znak tylko przy
obietnicy ≥ 60% i według pomiaru dokładnie tego poziomu obietnicy (średnia trafność ukrywała,
że wyższe obietnice trafiały rzadziej: przy stawce bazowej obietnica 85% → 79%, 90% → 87%
z oknem 730 dni).

| Stan stawki | Prognoza             | Pokrycie | Najgorszy rok | Dolna granica | Przypadki | Reguła |
| ----------- | -------------------- | -------- | ------------- | ------------- | --------- | ------ |
| ujemny      | przedział 90%        | 90,4     | 89,6          | 89,7          | 16799     | ✓      |
| ujemny      | przedział 95%        | 95,2     | 94,3          | 94,8          | 16799     | ✓      |
| ujemny      | znak, obietnica 50%  | 53,6     | 52,6          | 52,2          | 7014      | ✗      |
| ujemny      | znak, obietnica 55%  | 56,2     | 52,4          | 53,6          | 6355      | ✗      |
| ujemny      | znak, obietnica 60%  | 57,5     | 56,1          | 55,9          | 3430      | ✗      |
| niski       | przedział 90%        | 90,0     | 89,3          | 89,2          | 18768     | ✓      |
| niski       | przedział 95%        | 94,9     | 94,4          | 94,3          | 18768     | ✓      |
| niski       | znak, obietnica 55%  | 63,8     | 63,8          | 63,8          | 669       | ✗      |
| niski       | znak, obietnica 60%  | 64,1     | 63,4          | 63,5          | 3496      | ✓      |
| niski       | znak, obietnica 65%  | 68,2     | 63,8          | 63,8          | 2220      | ✓      |
| niski       | znak, obietnica 70%  | 71,9     | 71,4          | 69,5          | 7085      | ✓      |
| niski       | znak, obietnica 75%  | 72,6     | 65,9          | 68,0          | 3021      | ✗      |
| niski       | znak, obietnica 80%  | 78,2     | 77,6          | 74,4          | 2209      | ✗      |
| bazowy      | przedział 90%        | 92,3     | 91,0          | 90,5          | 24346     | ✓      |
| bazowy      | przedział 95%        | 95,7     | 94,7          | 94,8          | 24346     | ✓      |
| bazowy      | znak, obietnica 70%  | 80,7     | 80,7          | 79,8          | 471       | ✓      |
| bazowy      | znak, obietnica 75%  | 77,5     | 77,3          | 76,2          | 2320      | ✓      |
| bazowy      | znak, obietnica 80%  | 83,5     | 62,3          | 74,5          | 1044      | ✗      |
| bazowy      | znak, obietnica 85%  | 87,8     | 82,8          | 80,5          | 3597      | ✗      |
| bazowy      | znak, obietnica 90%  | 92,0     | 90,4          | 84,9          | 5202      | ✗      |
| bazowy      | znak, obietnica 95%  | 96,2     | 93,8          | 94,2          | 11712     | ✓      |
| wysoki      | przedział 90%        | 88,2     | 71,4          | 83,9          | 3704      | ✗      |
| wysoki      | przedział 95%        | 93,4     | 78,6          | 91,5          | 3704      | ✗      |
| wysoki      | znak, obietnica 95%  | 99,9     | 99,9          | 99,9          | 1747      | ✓      |
| wysoki      | znak, obietnica 100% | 100,0    | 100,0         | 99,9          | 1957      | ✓      |

Stan na koniec danych (tylko raport; produkcja liczy kalibrację na żywo, zob. niżej): znak
w stanie niskim 65%, bazowym 80%, ujemnym 55%.

**Po niezależnej recenzji (`docs/recenzje/sygnaly-e19-recenzja-s10b.md`):**

- **Kalibracja na żywo (B1).** Zamrożone kwantyle z 15.12.2026 traciły pewność po 1–3
  miesiącach (symulacja recenzenta: przy stawce bazowej przedział 95% → 93,0% po 30–90 dniach,
  91,4% po pół roku). API liczy więc kwantyle zmiany i częstość dodatniej stawki z
  `funding_rates` z ostatnich 90 dni wszystkich par, dokładnie procedurą testu (test: wynik
  produkcji = `final_config` skryptu na tych samych danych), co 10 min; z konfiguracji bierze
  tylko pomiar procedury. Bez pełnych 90 dni rozliczeń w bazie prognozy nie ma; ingest raz na
  uruchomienie uzupełnia funding wstecz do 120 dni (wcześniej przy pierwszym przebiegu 30 dni).
- **Tylko interwał 8 h (W1):** w danych testu od 2024 r. wszystkie rozliczenia są co 8 h; przy
  1, 2 i 4 h (inna stawka bazowa) prognozy nie ma. Kalibracja też tylko z odstępów 8 h.
- **Powód braku znaku (W2):** `sign_omitted` = obietnica poniżej 60% albo poziom obietnicy,
  który nie trzymał pewności w teście; strona mówi, który.
- **Obietnica najwyżej 95% (W3):** „100% pewności” nie podajemy; błąd prognozy fundingu nie
  psuje wykresu przyszłości.
- **Wybór okna (W4):** na samym 2023 r. (przed okresem testu) okna 90 i 180 dni dają tyle samo
  prognoz spełniających regułę (11), 365 dni mniej (9); zostaje 90 dni. Liczba na stronie
  zawiera jednak optymizm wyboru prognoz na tym samym teście (jak w S10a).
- **Po minięciu rozliczenia (D1)** prognozy nie ma, dopóki nowe rozliczenie nie trafi do bazy.

Na stronie: przedziały 90 i 95% w stanach ujemny, niski i bazowy; znak tylko na poziomie
obietnicy, który w teście trzymał pewność (np. w stanie bazowym 75% → 77,5%, 95% → 96,2%;
80% odpada przez rok 2025: 62,3%); w stanie wysokim przedziały nie trzymały pewności (88,2%
i 93,4%), a znak 95% tak (99,95%). Kalibracja jest zakotwiczona w chwili ostatniego
rozliczenia (jak w teście) i wymaga pełnych 90 dni dla każdej pary.
**Ograniczenia:** prognoza tylko w chwili ostatniego
rozliczenia, bez bieżącej premii w trakcie interwału (dokładniejsza prognoza przed samym
rozliczeniem wymaga odczytu `premium_index` przez api, poza S10b); dane produkcyjne z ingestu
Bybit (`funding_rates`), sprawdzenie na historii z publicznego API.

**Uprawnienia:** konto `goatcash_api` dostaje SELECT na `funding_rates` (hypertabla, także
skompresowane chunki; `ensure-api-role.sh`, test na Postgresie z Timescale).
