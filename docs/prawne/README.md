# Teksty prawne GoatCash (E16-8): WERSJA ROBOCZA

**Status: wersja robocza przygotowana przez asystenta, bez analizy prawnej.** Karta E16, zakres
prac 8: „teksty prawne w wersji roboczej (regulamin, polityka prywatności, informacja o ryzyku);
analiza prawna przed GA zgodnie z decyzją właściciela o odłożeniu jej na później”. Przed
publicznym startem (GA) teksty przegląda prawnik albo właściciel świadomie decyduje inaczej
(pozycja G-17 listy gotowości, `docs/produkcja/gotowosc.md`).

| Plik                                                                   | Stan                                                                |
| ---------------------------------------------------------------------- | ------------------------------------------------------------------- |
| [regulamin.md](regulamin.md)                                           | wersja robocza; brakuje danych usługodawcy (uzupełnia właściciel)   |
| [informacja-o-ryzyku.md](informacja-o-ryzyku.md)                       | wersja robocza                                                      |
| [polityka-prywatnosci-produkcja.md](polityka-prywatnosci-produkcja.md) | lista zmian w obecnej polityce (`/prywatnosc`) przed betą produkcji |

Miejsca do uzupełnienia przez właściciela są oznaczone `[DO UZUPEŁNIENIA: …]`. Asystent nie
wpisuje danych osobowych właściciela do repozytorium.

Ograniczenia tej wersji: nie jest oceniona pod kątem przepisów o usługach finansowych (MiFID II,
MiCA), konsumenckich ani RODO przez prawnika. Dotyczy zwłaszcza wyświetlania planów transakcji
(„kup / sprzedaj”) publicznie: dziś `app.goatcash.app` jest tylko dla właściciela (ADR-0011),
a udostępnienie innym osobom wymaga tej analizy.
