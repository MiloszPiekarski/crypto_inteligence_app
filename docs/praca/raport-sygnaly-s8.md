# Raport kroku S8 (decyzja S25): carry z limitem, dłuższe horyzonty, pewne prognozy

**Stan: wyniki z 15.12.2026, sesja lokalna asystenta.** Prośba właściciela: „wyszkolić modele,
żeby pewność była wysoka i nie fałszywa” na stronie sygnałów i na stronie każdego aktywa.
Pewność kierunku nie może być wysoka tam, gdzie w danych nie ma informacji (S0, S7), więc S8
szuka wysokiej i prawdziwej pewności tam, gdzie da się ją uzyskać: (1) transakcja z przyczyną
ekonomiczną (carry: funding i basis), (2) dłuższe horyzonty, (3) prognozy wielkości, które
da się przewidzieć (zakres ceny, dolna granica, wahania), skalibrowane conformal.

**Odpowiedź:** (1) **carry zleceniami z limitem przechodzi strażnika** na Binance i na Bybit
(giełda bota), z wysoką trafnością i pewnością zgodną z rzeczywistością; (2) kierunek ceny na
14–30 dni nadal bez przewagi; (3) pasma ceny conformal mają pokrycie równe obiecanej pewności
(90% → 89,7%), a prognoza wahań trafia w 62–65% przypadków.

## 1. Carry: kup spot, sprzedaj kontrakt wieczysty (rynek neutralny)

Wynik transakcji = suma fundingu rozliczonego w czasie trzymania + zmiana basis (premii
kontraktu) − koszty czterech stron. Model (LightGBM, walk-forward od 2023-01-01 z embargiem,
kalibracja izotoniczna i dolna granica Wilsona) przewiduje, czy wynik po kosztach będzie
dodatni; sygnały wybrane polityką z produkcji (jedna transakcja na parę, najwyżej 3 naraz),
strażnik S8/S20. Koszty: zlecenia rynkowe 0,15% na stronę (S6) albo z limitem (maker):
spot 0,1% i kontrakt 0,02% na stronę, bez poślizgu (0,24% za cztery strony).

Cechy w wariancie „proste”: tylko funding (ostatni, 1 dzień, 7 dni, z-score), premia
(bieżąca, 24 h, z-score, zmiana), rangi przekrojowe fundingu i premii, funding BTC, zmienność
i zwroty 24 h i 7 dni: dane dostępne na żywo z jednej giełdy.

| Dane, cechy             | Wariant           | AUC       | Sygnały | Trafność / pewność | Wynik na transakcję | Miesiące > 0 | t       | Strażnik |
| ----------------------- | ----------------- | --------- | ------- | ------------------ | ------------------- | ------------ | ------- | -------- |
| Binance, wszystkie (71) | 7 dni, limit      | 0,965     | 152     | 76% / 80%          | +0,15%              | 20/26        | 6,5     | ✅       |
| Binance, wszystkie      | 30 dni, limit     | 0,768     | 141     | 84% / 84%          | +0,41%              | 35/45        | 6,3     | ✅       |
| Binance, proste (15)    | 7 dni, limit      | 0,969     | 156     | 85% / 81%          | +0,18%              | 22/25        | 8,4     | ✅       |
| Binance, proste         | 30 dni, limit     | 0,809     | 141     | 82% / 86%          | +0,39%              | 35/45        | 6,6     | ✅       |
| **Bybit, proste**       | **7 dni, limit**  | **0,969** | **161** | **88% / 84%**      | **+0,19%**          | **24/27**    | **8,9** | ✅       |
| **Bybit, proste**       | **30 dni, limit** | **0,796** | **134** | **83% / 87%**      | **+0,49%**          | **36/44**    | **8,0** | ✅       |
| Bybit, proste           | 7 dni, rynkowe    | 0,766     | 2       | —                  | —                   | —            | —       | ❌       |
| Bybit, proste           | 30 dni, rynkowe   | 0,825     | 86      | 69% / 82%          | +0,26%              | 19/28        | 3,0     | ❌       |

Próg 0,60 z dolną granicą Wilsona; na progach 0,65–0,75 Bybit 7 dni: 88–91% trafności przy
85–89% pewności. **Reguła bez modelu** („zawsze carry na 7 dni”) traci: 15% trafności, −0,13%
na transakcję; przewagę daje model, który wybiera chwile wysokiego i trwałego fundingu
(funding jest silnie przewidywalny, AUC ~0,97 dla „czy po kosztach na plusie”). Brak
zaglądania w przyszłość w cechach sprawdza test `tests/signals/test_signals_s7_research.py`
(funding od chwili rozliczenia, premia od zamknięcia świecy).

**Ograniczenia (uczciwie):** zysk jest mały: +0,19% na 7 dni na nominał jednej nogi, czyli
ok. +0,1% na zaangażowany kapitał (spot i depozyt kontraktu), kilka procent rocznie;
wynik zakłada wypełnienie zleceń z limitem w ciągu godziny po decyzji, bez poślizgu i bez
kosztu kapitału; krótka noga kontraktu wymaga depozytu i niesie ryzyko likwidacji przy
gwałtownym wzroście (przy dźwigni 1× praktycznie zerowe); funding na Bybit rozliczany co 8 h
(dla części par co 4 h, liczone z historii rozliczeń).

## 2. Dłuższe horyzonty (14 i 30 dni)

Trzy bariery na 14 i 30 dni (long i short) i ranking przekrojowy na 14 i 30 dni, decyzja raz
na dobę, wszystkie cechy S7 (`binance-wszystkie-cechy.json`): AUC 0,49–0,53; trzy bariery
trafiają 23–41% przy pewności 69–73%. Ranking 14 dni „lepsza od rynku” formalnie spełnia progi
strażnika (32 sygnały, 66% / 66%, +3,6%, 7 z 10 miesięcy), ale przy t = 1,25 to wynik
nieistotny statystycznie; nie traktujemy go jako przewagi (wymaga też krótkiej sprzedaży
koszyka).

## 3. Pewne prognozy na stronie aktywa (conformal)

`ml/sygnaly/pasma_conformal.py`: zwrot standaryzowany z = ln(C_{t+H}/C_t) / (σ_EWMA · √H),
pasmo = cena · e^(q · σ_EWMA · √H), kwantyle q z przypadków wszystkich par, których wynik był
znany przed chwilą decyzji (ostatnie 730 dni). Sprawdzenie walk-forward od 2024-01-01
(`docs/praca/raport-sygnaly/pasma-conformal.json`), 21 359 (24 h) i 21 233 (7 dni) przypadków:

| Prognoza             | Obiecana pewność | Pokrycie 24 h | Pokrycie 7 dni |
| -------------------- | ---------------- | ------------- | -------------- |
| cena w paśmie        | 80%              | 79,6%         | 80,3%          |
| cena w paśmie        | 90%              | 89,7%         | 90,5%          |
| cena w paśmie        | 95%              | 94,9%         | 95,1%          |
| nie spadnie poniżej  | 90% / 95%        | 89,5% / 94,7% | 89,2% / 94,8%  |
| nie wzrośnie powyżej | 90% / 95%        | 90,1% / 95,0% | 91,1% / 95,7%  |

Bootstrap z 30 dni (dotychczasowy wykres) trafiał w 87% i 85% przy obiecanych 90%. Prognoza
wahań „w kolejnej dobie większe niż zwykle” (σ_EWMA wobec mediany σ dobowej z 30 dni):
trafność 63,6% (62,2%, gdy „większe”, 65,1%, gdy „mniejsze”; częstość „większe” 49%).
Strona aktywa pokazuje te prognozy na górze wykresu przyszłości, każdą z jej zmierzonym
pokryciem (pole `confident` w `GET /v1/assets/{id}/future`).

## 4. Decyzja (decyzja asystenta, zgoda ogólna właściciela 15.12.2026; decyzja S25)

1. **Carry zleceniami z limitem na Bybit staje się typem sygnału** (krok S9): ingest premii
   Bybit, model carry z artefaktem, kandydaci w workerze, rozliczenie w Ledgerze (funding
   i basis), karta „Plan carry” na stronie i w `/sygnaly`; typ startuje jako `testowy`
   (strażnik: potwierdzenie po 30 rozliczonych na żywo). Prawdziwe zlecenia składa wyłącznie
   właściciel (E14).
2. Pasma conformal i prognoza wahań na stronie aktywa od S8.
3. Kierunek ceny (trzy bariery, ranking) bez zmian: wyłączony.

## 5. Krok S9: carry jako typ sygnału (potok produkcyjny)

Model produkcyjny powstaje poleceniem `python -m goatcash.signals carry` (funding i premia
Bybit, świece staging), tymi samymi funkcjami cech i etykiety co worker
(`goatcash.signals._impl.carry`), z polityką jak na żywo (decyzja co 8 h, jedna transakcja na
parę, najwyżej 3 naraz) i walk-forward od 2024-01-01 z embargiem. Różnice wobec badania
(sekcja 1): krótszy okres oceny (2024–2026 zamiast 2023–2026, mniej okresów wysokiego
fundingu) i kalibracja: zwykła izotoniczna obiecywała ok. 9 pkt proc. za dużo (77% trafności
przy 86% pewności; strażnik: `pewnosc_zawyzona`), więc carry używa ostrożnej kalibracji
(dolna granica Wilsona każdego bloku, ta sama metoda co w S7) i mniejszego modelu (150 drzew,
15 liści; artefakt 268 KB w repo, SHA-256 przypięty w `config/carry/carry.json`):

| Próg       | Sygnały | Trafność  | Pewność | Wynik na transakcję | Miesiące > 0 |
| ---------- | ------- | --------- | ------- | ------------------- | ------------ |
| 0,60 (typ) | 54      | **85,2%** | 81,7%   | +0,13%              | 12/14        |
| 0,70       | 45      | 88,9%     | 87,2%   | +0,18%              | 10/12        |

AUC 0,973; pełny wynik: `docs/praca/raport-sygnaly-s8/carry-produkcja.json`. Strażnik: status
`testowy` (warunki walk-forward spełnione; `potwierdzony` dopiero po 30 rozliczonych na żywo
z trafnością ≥ 60% i nie niższą niż pewność − 5 pp).

### Świeżość przewagi (recenzja S9, B1): typ wyłączony

Niezależna recenzja (`docs/recenzje/sygnaly-e19-recenzja-s9.md`, B1) pokazała, że model
produkcyjny (dopasowany na całych danych, kalibrowany na ostatnich 20% czasu) ma najwyższą
pewność po kalibracji **3,7%**: nigdy nie da sygnału ≥ 60%, choć strona pisała, że carry
„czeka na moment”. Przyczyna jest w danych, nie w kodzie: wynik walk-forward (polityka jak na
żywo, próg 0,60) według lat:

| Rok                        | Sygnały | Trafność | Wynik na transakcję |
| -------------------------- | ------- | -------- | ------------------- |
| 2024                       | 36      | 91,7%    | +0,19%              |
| 2025                       | 18      | 72,2%    | +0,02%              |
| ostatnie 12 miesięcy testu | 0       | —        | —                   |

Funding na Bybit od 2025 r. jest bliski zera, więc okna carry przestały się opłacać po
kosztach; wynik 54 / 85% pochodzi głównie z 2024 r. Strażnik dostał kryterium świeżości
(decyzja S26): typ carry działa tylko, gdy także w ostatnich 365 dniach testu miał co najmniej
10 sygnałów z trafnością ≥ 60% i wynikiem po kosztach > 0. Teraz tak nie jest, więc typ jest
**`wyłączony`** z powodem `brak_przewagi_w_ostatnim_roku`, worker nie wydaje sygnałów carry,
a strona pokazuje status, powód i wynik według lat (bez obietnicy, że sygnał „czeka”). Typ
wróci dopiero po ponownym treningu (`python -m goatcash.signals carry`), który pokaże przewagę
w ostatnim roku.

Przed ewentualnym włączeniem zostaje do sprawdzenia (recenzja S9, W3): wariant z wejściem
opóźnionym o godzinę i z basis liczonym z cen Bybit kontrakt / spot zamiast indeksu premii,
żeby wykluczyć przewagę pozorną z krótkich skoków premii w chwili decyzji. Zmiana rang
przekrojowych przy brakach danych (D6) wejdzie razem z tym treningiem, bo zmienia cechy
względem przypiętego modelu.
