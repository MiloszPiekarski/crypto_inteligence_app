# Słownik pojęć

- **Agent** – osobny model oceniający rynek z jednej strony (np. model zmienności albo stanów rynku).
- **Brier** – średni błąd podanej szansy; 0 to ideał, 0,25 to poziom rzutu monetą. Niżej = lepiej.
- **Brak sygnału** – silnik nie widzi przewagi po kosztach; plan transakcji się nie pojawia.
- **Cel / stop** – cena, przy której plan zamyka pozycję z zyskiem (cel) albo ze stratą (stop).
- **ECE (błąd kalibracji)** – o ile podawane szanse różnią się od tego, jak często zdarzenia
  naprawdę zachodzą. Powyżej 0,05 agent jest oznaczany jako eksperymentalny.
- **Fuzja** – połączenie ocen agentów w jedną prognozę, z wagami według ich dotychczasowej
  trafności.
- **Funding** – okresowa opłata między długimi i krótkimi pozycjami na kontraktach bez terminu;
  pokazuje, która strona przeważa.
- **Kalibracja** – zgodność podawanych szans z rzeczywistością („70%” zdarza się w około 70%).
- **Ledger** – rejestr prognoz i sygnałów zapisywanych przed faktem i rozliczanych po czasie.
- **Likwidacja** – przymusowe zamknięcie pozycji z dźwignią przez giełdę.
- **Oczekiwany wynik po kosztach** – średni wynik transakcji tego typu po odjęciu prowizji
  i poślizgu, liczony w jednostkach ryzyka (R).
- **Otwarte pozycje (OI)** – łączna wartość otwartych kontraktów na giełdzie.
- **Pewność przewagi** – w Mózgu AI: jak pewni jesteśmy, że strategia ma dodatni oczekiwany
  wynik po kosztach; karta A/B wymaga co najmniej 95%.
- **Poślizg** – różnica między ceną z planu a ceną faktycznego wykonania zlecenia.
- **Przedział 90%** – zakres ceny, w którym według modelu cena znajdzie się w 9 na 10 przypadków.
- **R (jednostka ryzyka)** – kwota, którą tracisz, gdy transakcja dojdzie do stopu. Wynik 2R to
  zysk dwa razy większy niż ta kwota.
- **Test krocząco (walk-forward)** – sprawdzanie modelu wyłącznie na okresach, których nie widział
  przy uczeniu.
- **Tryb papierowy** – symulacja transakcji bez prawdziwych pieniędzy.
