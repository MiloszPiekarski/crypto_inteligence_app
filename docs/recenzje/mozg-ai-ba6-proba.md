# Recenzja: płatna próba analityka newsów (BA6, ADR-0014 BA-26)

Niezależny recenzent (osobny agent), 30.12.2026, commit `88289421` na gałęzi roboczej. Zakres: workflow `news-eval`
z kluczem modelu, uruchamiacz `news_trial.py`, zestaw 100 prawdziwych tytułów, nazwa „Ether”.

Werdykt: scalenia nic nie blokuje, jeden przebieg nie przekroczy 0,50 USD; punkty 1–4 poprawić przed próbą.

| Nr  | Ustalenie                                                                                     | Co zrobiono                                                                                          |
| --- | --------------------------------------------------------------------------------------------- | ---------------------------------------------------------------------------------------------------- |
| 1   | w grudniu próba nie ruszy (`llm-eval` już płacił), w styczniu konkuruje z `llm-eval`          | zapisane w ADR, stanie i runbooku; kolejność do ustalenia z rozmową 05                               |
| 2   | „najwyżej 2,0 USD” nieprawdziwe; `llm-eval` można ponowić i zapłacić drugi raz                | zdanie poprawione, luka opisana; `llm-eval.yml` należy do rozmowy 05, więc bez zmian z naszej strony |
| 3   | przerwany przebieg tracił wszystkie zapłacone odpowiedzi                                      | zapis po każdym tytule, limit 45 min i 10 awarii, raport także po nieoczekiwanym błędzie             |
| 4   | „Save to shut down after exploit” sprzeczne z zestawem 1                                      | zasada spisana w zestawie przed próbą                                                                |
| 5   | „Ether.fi” liczone jako Ethereum                                                              | wykluczone, z testem                                                                                 |
| 6   | testy nie pilnowały `filter=all`, daty, `cancel-in-progress` ani progów                       | atrapa GitHuba filtruje jak prawdziwa, progi przypięte                                               |
| D   | przełom miesiąca, mylący komunikat, tytuły bez odpowiedzi nienazwane w raporcie, pusty zestaw | poprawione, z testami                                                                                |

Sprawdzone i w porządku: rezerwacja kosztu przed każdym zapytaniem, klucz tylko w jednym kroku, brak powtórek
między zestawami, liczby w dokumentacji. Otwarte: uruchomić może każdy z prawem zapisu do repozytorium, więc „tak”
właściciela jest zasadą, a nie blokadą. Recenzja nie jest zgodą właściciela.

Poprawki sprawdził autor: testy i 16 mutacji, wszystkie wykryte. Drugiej rundy recenzji nie było.
