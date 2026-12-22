# Jak czytać wyniki GoatCash

GoatCash pokazuje trzy rodzaje wyników. Każdy odpowiada na inne pytanie i każdy jest
sprawdzany później z tym, co naprawdę stało się z ceną.

## 1. Prognoza na 24 godziny (strony aktywów)

- **Szansa wzrostu** to prawdopodobieństwo, że cena za 24 h będzie wyższa niż teraz. 50%
  oznacza „nie wiadomo”. Na 24 h przewaga nad rzutem monetą jest zwykle mała i pokazujemy ją
  taką, jaka jest.
- **Przedział 90%** („9 na 10”) to zakres, w którym według modelu cena znajdzie się za 24 h
  w 9 przypadkach na 10. Szeroki przedział oznacza dużą niepewność, nie błąd.
- **„Dlaczego?”** pokazuje, które dane najbardziej przesunęły prognozę w górę albo w dół. To
  wyjaśnienie modelu, nie przyczyna ruchu ceny.
- **Opis rynku** (narracja) streszcza słowami liczby z tej samej strony. Nie dodaje nowych
  faktów i nie mówi, co zrobić.

## 2. Plan transakcji (zakładka „Sygnały”)

Plan pojawia się tylko wtedy, gdy jednocześnie:

- skalibrowana szansa, że cena dojdzie do celu przed stopem, wynosi **co najmniej 60%**;
- oczekiwany wynik **po kosztach** (prowizja i poślizg) jest dodatni.

Wtedy plan podaje: kierunek (**kup** albo **sprzedaj**), cenę wejścia, cel, stop, czas
ważności i warunek unieważnienia. Ilość liczy się z Twojego kapitału i ryzyka na transakcję
(ustawienia w „Moim koncie”).

W pozostałych przypadkach strona pokazuje **„Brak sygnału”**. To nie awaria: model mówi, że nie
ma przewagi, która przetrwałaby koszty. „Brak sygnału” jest najczęstszym i uczciwym wynikiem.

Każdy sygnał jest zapisywany przed faktem i rozliczany: czy doszedł do celu, do stopu, czy
wygasł, i jaki był wynik po kosztach. Historia trafności typu sygnału jest faktem z przeszłości,
nie obietnicą.

## 3. Mózg AI (karty decyzji)

Karta klasy A albo B pojawia się tylko wtedy, gdy **pewność przewagi wynosi co najmniej 95%**:
dolna granica oczekiwanego wyniku po kosztach (z wielu losowań danych, których model nie
widział) jest powyżej zera. „Pewność” na karcie znaczy „jak bardzo jesteśmy pewni, że ta
strategia ma przewagę”, a nie „jaka jest szansa, że ta jedna transakcja wyjdzie”.

Trafność pojedynczych transakcji pokazujemy osobno, jako fakt historyczny, razem ze średnią
wygraną i średnią stratą. Strategia z trafnością 45% może być dobra, jeśli wygrane są wyraźnie
większe niż straty.

## Trafność modeli (zakładka „Trafność modeli”)

Tu widać, jak modele wypadły na prognozach już rozliczonych: na historii (test „krocząco”,
model nie widział danych, na których jest sprawdzany) i na żywo. Jeśli model nie jest lepszy od
prostego zgadywania, piszemy to wprost.

> To nie jest porada inwestycyjna. Decyzje i ich skutki należą do Ciebie.
