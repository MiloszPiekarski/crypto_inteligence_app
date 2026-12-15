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
- Koszyk wahań r = σ_EWMA / mediana σ dobowej z 30 dni (znane w chwili decyzji): `niskie`
  r < 0,9, `zwykłe` 0,9–1,15, `wysokie` ≥ 1,15. σ_EWMA wraca do średniej, więc bez koszyków
  pasmo 90% na 24 h trafiało w 85% przy wahaniach niższych niż zwykle i w 94% przy wyższych
  (recenzja, B2): średnia z całego testu nie była prawdziwa w danej chwili.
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

**24 godziny** (pokrycie / najgorszy rok / dolna granica przedziału; ✓ = pokazywane)

| Prognoza | niskie wahania | zwykłe | wysokie |
| --- | --- | --- | --- |
| pasmo 80% | 79,1 / 78,0 / 77,6 ✗ | 79,5 / 78,9 / 78,5 ✓ | 79,8 / 78,8 / 78,9 ✓ |
| pasmo 90% | 89,7 / 88,9 / 88,8 ✓ | 89,6 / 88,9 / 88,9 ✓ | 89,8 / 89,0 / 89,1 ✓ |
| pasmo 95% | 95,1 / 94,5 / 94,5 ✓ | 95,0 / 94,4 / 94,5 ✓ | 94,8 / 94,5 / 94,2 ✓ |
| za H nie niżej niż 90% | 89,6 / 89,1 / 88,2 ✓ | 89,1 / 88,0 / 88,2 ✓ | 88,9 / 87,7 / 87,4 ✗ |
| za H nie niżej niż 95% | 95,0 / 94,3 / 93,9 ✓ | 94,6 / 93,9 / 93,8 ✓ | 94,2 / 93,3 / 93,0 ✗ |
| za H nie wyżej niż 90% | 89,5 / 88,9 / 88,0 ✗ | 90,4 / 89,9 / 89,2 ✓ | 90,8 / 89,2 / 88,8 ✓ |
| za H nie wyżej niż 95% | 94,7 / 94,5 / 94,0 ✓ | 95,0 / 94,9 / 94,2 ✓ | 95,5 / 94,8 / 94,2 ✓ |
| ani razu poniżej 90% | 90,4 / 89,5 / 88,7 ✓ | 90,2 / 89,9 / 88,8 ✓ | 89,6 / 88,9 / 87,8 ✗ |
| ani razu poniżej 95% | 95,6 / 95,5 / 94,5 ✓ | 95,3 / 95,1 / 94,4 ✓ | 94,6 / 93,8 / 92,9 ✗ |
| ani razu powyżej 90% | 89,7 / 89,2 / 88,5 ✓ | 90,3 / 88,5 / 89,0 ✓ | 91,1 / 90,2 / 89,1 ✓ |
| ani razu powyżej 95% | 95,1 / 94,4 / 94,2 ✓ | 95,1 / 93,9 / 94,1 ✓ | 95,7 / 95,1 / 94,4 ✓ |

Przypadki: niskie 30921, zwykłe 24948, wysokie 29567; 36 miesięcy testu.

**7 dni** (pokrycie / najgorszy rok / dolna granica przedziału; ✓ = pokazywane)

| Prognoza | niskie wahania | zwykłe | wysokie |
| --- | --- | --- | --- |
| pasmo 80% | 81,5 / 80,4 / 79,0 ✓ | 80,2 / 78,2 / 78,2 ✓ | 78,8 / 78,3 / 76,7 ✗ |
| pasmo 90% | 91,2 / 88,8 / 89,6 ✓ | 90,0 / 89,2 / 88,1 ✓ | 88,9 / 87,8 / 86,9 ✗ |
| pasmo 95% | 95,7 / 92,8 / 94,3 ✓ | 94,6 / 93,9 / 93,2 ✓ | 94,1 / 93,4 / 92,5 ✗ |
| za H nie niżej niż 90% | 90,8 / 89,3 / 87,1 ✗ | 88,3 / 87,0 / 85,0 ✗ | 86,9 / 84,5 / 82,6 ✗ |
| za H nie niżej niż 95% | 95,9 / 94,4 / 94,0 ✓ | 93,9 / 93,2 / 91,5 ✗ | 93,0 / 91,2 / 89,9 ✗ |
| za H nie wyżej niż 90% | 90,8 / 90,0 / 87,8 ✗ | 91,9 / 90,2 / 88,5 ✓ | 91,9 / 87,5 / 88,0 ✗ |
| za H nie wyżej niż 95% | 95,3 / 94,4 / 93,2 ✓ | 96,1 / 94,3 / 93,6 ✓ | 95,9 / 93,6 / 93,4 ✓ |
| ani razu poniżej 90% | 91,4 / 89,0 / 87,4 ✗ | 89,0 / 86,5 / 85,7 ✗ | 87,7 / 86,2 / 83,4 ✗ |
| ani razu poniżej 95% | 96,2 / 95,3 / 94,1 ✓ | 94,0 / 92,5 / 91,6 ✗ | 93,8 / 92,2 / 90,8 ✗ |
| ani razu powyżej 90% | 91,4 / 90,1 / 88,6 ✓ | 92,0 / 88,6 / 88,4 ✓ | 91,8 / 88,9 / 87,7 ✗ |
| ani razu powyżej 95% | 95,5 / 93,7 / 93,5 ✓ | 96,1 / 93,4 / 93,4 ✓ | 95,7 / 93,5 / 93,0 ✓ |

Przypadki: niskie 30698, zwykłe 24765, wysokie 29469; 35 miesięcy testu.

**30 dni** (pokrycie / najgorszy rok / dolna granica przedziału; ✓ = pokazywane)

| Prognoza | niskie wahania | zwykłe | wysokie |
| --- | --- | --- | --- |
| pasmo 80% | 79,7 / 68,2 / 73,2 ✗ | 76,3 / 69,1 / 71,7 ✗ | 73,8 / 69,6 / 70,4 ✗ |
| pasmo 90% | 88,7 / 80,6 / 85,0 ✗ | 86,0 / 80,2 / 82,1 ✗ | 84,6 / 81,2 / 81,2 ✗ |
| pasmo 95% | 94,2 / 89,5 / 91,9 ✗ | 92,0 / 88,4 / 88,7 ✗ | 90,9 / 88,4 / 87,8 ✗ |
| za H nie niżej niż 90% | 88,3 / 81,4 / 81,3 ✗ | 84,1 / 79,5 / 77,3 ✗ | 82,6 / 78,7 / 75,7 ✗ |
| za H nie niżej niż 95% | 93,5 / 89,0 / 90,0 ✗ | 90,1 / 85,6 / 85,1 ✗ | 89,2 / 84,9 / 84,2 ✗ |
| za H nie wyżej niż 90% | 91,4 / 86,8 / 85,2 ✗ | 92,2 / 88,5 / 86,2 ✗ | 91,2 / 86,2 / 84,4 ✗ |
| za H nie wyżej niż 95% | 95,2 / 91,6 / 90,9 ✗ | 95,9 / 93,5 / 91,9 ✗ | 95,4 / 91,3 / 90,8 ✗ |
| ani razu poniżej 90% | 90,7 / 87,0 / 85,9 ✗ | 86,3 / 83,7 / 81,0 ✗ | 83,9 / 81,8 / 77,0 ✗ |
| ani razu poniżej 95% | 95,3 / 93,2 / 92,0 ✗ | 92,9 / 91,4 / 89,1 ✗ | 90,9 / 90,1 / 86,5 ✗ |
| ani razu powyżej 90% | 90,8 / 84,9 / 84,4 ✗ | 91,6 / 87,6 / 84,9 ✗ | 91,0 / 86,0 / 84,4 ✗ |
| ani razu powyżej 95% | 95,0 / 90,3 / 90,2 ✗ | 95,7 / 93,1 / 91,6 ✗ | 95,2 / 91,4 / 91,3 ✗ |

Przypadki: niskie 30384, zwykłe 24252, wysokie 28364; 35 miesięcy testu.

## Wnioski

- **24 godziny:** przechodzi 9 z 11 prognoz przy wahaniach niskich, 11 przy zwykłych
  i 7 przy wysokich; przy wysokich odpadają dna i granice dotknięcia w dół (spadki po
  okresach dużych wahań są głębsze).
- **7 dni:** 8 z 11 przy niskich wahaniach, 7 przy zwykłych (pasma i granice w górę) i 2
  przy wysokich (tylko granice w górę 95%).
- **30 dni:** nie przechodzi nic. Najgorszy rok jest 5–20 pkt proc. poniżej obietnicy
  (2026: rynek spadkowy), a 35 miesięcy testu to za mało niezależnych przypadków, żeby
  obiecywać 90–95% na miesiąc. Strona mówi to wprost zamiast pokazywać liczby.
- **Pasma z S8 były częściowo zbyt pewne siebie:** w pojedynczym stanie wahań (np. 7 dni przy
  wysokich wahaniach pasmo 90% → 88,9%) i przez kwantyle z niepełnego wycinka danych (B1).
  Po S10a pokazujemy mniej liczb, ale każda trzymała pewność w warunkach takich jak teraz.

**Warianty sprawdzone dla 30 dni przed recenzją (bez poprawy):** σ z odchylenia zwrotów z 30
i 90 dni zamiast σ_EWMA, okno kalibracji 365 zamiast 730 dni; najgorszy rok pasma 90% spadał
we wszystkich wariantach (77,8–81,4% wobec 82,5%).

## Co widzi użytkownik

Na stronie waluty nad wykresem przyszłości (24 h albo 7 dni): „Prognozy liczone od …”, potem
tylko sprawdzone prognozy, np. „Z 95% pewnością za 24 godziny nie będzie niżej niż X (w teście
przy podobnych wahaniach trafiało w 95,0% przypadków, w najgorszym roku w 94,3%)” i „W ciągu
24 godzin z 95% pewnością cena ani razu nie spadnie poniżej Y (…)”, prognoza wahań i zdanie
„Pozostałe prognozy na ten horyzont (N) pomijamy: przy wahaniach … w teście trafiały rzadziej,
niż obiecywały”. Pod spodem „Na 30 dni”: obecnie zdanie, że żadna prognoza nie trzymała
pewności. „Ani razu” liczone z dołków i szczytów świec 1 h (także krótkie knoty).

## Następny krok

S10b: prognoza fundingu w kolejnym rozliczeniu (przedział i znak) z tą samą regułą; wymaga
odczytu `funding_rates` przez konto api (zmiana uprawnień, niezależna recenzja). Wstępnie
(Bybit od 2024 r.): funding dodatni w 73% rozliczeń, po dodatnim dodatni w 84%.
