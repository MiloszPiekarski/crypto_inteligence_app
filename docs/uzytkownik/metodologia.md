# Jak działa GoatCash

## Dane

- Ceny, wolumeny i arkusz zleceń z giełd OKX i Bybit (świece od 1 minuty), dane kontraktów
  (funding, otwarte pozycje, likwidacje), wskaźniki makro i nastroju rynku.
- Każda wartość ma czas powstania na giełdzie i czas odebrania; kontrola jakości odrzuca dziury,
  duplikaty i absurdalne ceny, a brakujące minuty uzupełnia z historii giełdy.

## Agenci i fuzja

- Kilka niezależnych modeli („agentów”) ocenia rynek inaczej: model zmienności (GARCH), model
  stanów rynku (HMM), metoda najbliższych podobnych sytuacji z historii (k-NN), regresja
  logistyczna i model uczenia maszynowego. Każdy podaje szansę wzrostu i przedział.
- Fuzja łączy ich oceny z wagami wynikającymi z tego, jak dobrze każdy był skalibrowany
  w przeszłości. Agent, który przestał być wiarygodny, traci wagę.

## Sprawdzanie

- **Na historii:** test krocząco (walk-forward). Model uczy się na przeszłości i jest sprawdzany
  wyłącznie na okresie, którego nie widział. Żadna wartość z przyszłości nie trafia do obliczeń
  (testy „brak zaglądania w przyszłość”).
- **Na żywo:** każda prognoza i każdy sygnał są zapisywane przed faktem (Ledger) i rozliczane po
  czasie. Wyników nie da się poprawić po fakcie.
- **Kalibracja:** gdy model mówi „70%”, takie zdarzenia powinny zachodzić w około 70% przypadków.
  Mierzymy to (Brier, ECE) i pokazujemy na stronie „Trafność modeli”.

## Modele językowe

Modele językowe piszą opisy rynku i odpowiadają na pytania w czacie, opierając się wyłącznie na
liczbach z GoatCash. Walidator odrzuca odpowiedź, w której pojawia się liczba spoza tych danych;
wtedy pokazujemy szablon bez modelu. „Kup / sprzedaj” pochodzi wyłącznie z silnika sygnałów.

> To nie jest porada inwestycyjna.
