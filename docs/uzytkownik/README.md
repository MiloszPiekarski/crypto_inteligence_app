# Dokumentacja użytkownika GoatCash (E16-7, wersja robocza)

Źródło treści dla stron pomocy w panelu (pozycja G-16 listy gotowości
`docs/produkcja/gotowosc.md`). Tekst jest pisany dla użytkownika, nie dla zespołu: bez nazw
plików, bez żargonu bez objaśnienia. Strony w panelu powstają z tych plików w uzgodnieniu
z rozmową interfejsu (07), według `docs/frontend-kinowy/spojnosc.md`.

| Plik                               | Strona w panelu (propozycja) | Treść                                                  |
| ---------------------------------- | ---------------------------- | ------------------------------------------------------ |
| [jak-czytac.md](jak-czytac.md)     | „Jak czytać wyniki”          | prognozy, przedziały, plan transakcji, „Brak sygnału”  |
| [metodologia.md](metodologia.md)   | „Jak to działa”              | dane, agenci, fuzja, sprawdzanie na historii i na żywo |
| [ograniczenia.md](ograniczenia.md) | „Ograniczenia”               | czego GoatCash nie wie i nie robi                      |
| [faq.md](faq.md)                   | „Pytania”                    | najczęstsze pytania                                    |
| [slownik.md](slownik.md)           | „Słownik”                    | pojęcia z panelu, prostym językiem                     |

Zasady treści (`CLAUDE.md`, ADR-0011, ADR-0012):

- „To nie jest porada inwestycyjna” zostaje na każdej stronie (stopka panelu);
- „kup / sprzedaj” pochodzi wyłącznie z silnika sygnałów; modele językowe nie wydają rekomendacji;
- jedyne liczby nazywane „pewnością” to: skalibrowana szansa sygnału (≥ 60%) i pewność
  przewagi w Mózgu AI (≥ 95%); żadnej „pewności” w okolicy 50%;
- wyniki pokazujemy uczciwie, także gdy przewagi nie ma.
