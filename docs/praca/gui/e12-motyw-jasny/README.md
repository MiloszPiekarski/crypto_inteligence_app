# E12-6: tryb jasny

Zrzuty przy ciasteczku `motyw=jasny` (01.01.2027, Chromium sesji asystenta, wersja
produkcyjna z atrapą API, scenariusz `dane`, animacje wyłączone, baner porady zwinięty):
komputer 1440×900 i telefon 390×844, wszystkie zakładki sceny. Sprawdzone okiem, potem axe
w trybie jasnym na każdej zakładce w każdym stanie danych (`e2e/motyw.spec.ts`).

Zasada wyglądu: rama (nagłówek, nawigacja, stopka), tło strony, panele, karty, tabele
i formularze są jasne; ilustracje sal pod nagłówkiem, orbita strony startowej, etykiety giełd
i plan biura zostają ciemne („wyspy ciemne”: to obrazy nocnego kosmosu, a tekst na nich jest
jasny). Przejście z obrazu w jasną treść daje winieta (na starcie) albo krawędź pasa sali.
Przycisk główny na zakładkach: ciemny granat z białym tekstem (w ciemnym jasny lód z ciemnym);
na stronie startowej złoto marki, jak w ciemnym. Liczby w kartach i akcenty w ciemnym złocie
(#8A5A00, kontrast ≥ 4,5:1 na bieli).

- `<zakładka>-1440.jpg`, `<zakładka>-390.jpg`: pierwszy ekran zakładki (start, rynek, aktywa,
  laboratorium, sygnały, metody, mózg, zapytaj, skaner, alerty, konto, prywatność)
- `rynek-cala-1440.jpg`: cały Przegląd rynku (karty, mapa zmian, grań, tabela par)
- `start-cala-1440.jpg`: cała strona startowa (orbita z kartą notowań w ciemnym szkle, biuro
  agentów, sygnały, zapowiedzi zakładek ze złotymi przyciskami)
- `ciemny-rynek-1440.jpg`: ten sam ekran w trybie ciemnym (domyślnym) do porównania
